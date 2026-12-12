"""Gemini Interactions extras: composition, ownership and lifecycle refusals."""

from __future__ import annotations

import copy
from typing import Any

import pytest

from genmaster.errors import GenerationConfigError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers import registry
from genmaster.providers.extra_body import validate_extra_body_for_format
from genmaster.providers.models import ProviderRequest
from genmaster.types import SchemaMode


def _validate(
    extras: dict[str, Any],
    *,
    thinking_set: bool = False,
    budget_set: bool = False,
    structured_output: bool = False,
    schema_mode: SchemaMode = "schema-in-request",
) -> None:
    validate_extra_body_for_format(
        "gemini",
        extras,
        thinking_set=thinking_set,
        budget_set=budget_set,
        structured_output=structured_output,
        schema_mode=schema_mode,
    )


def _request(**overrides: Any) -> ProviderRequest:
    values: dict[str, Any] = {
        "job_id": "0001",
        "schema_mode": "schema-in-request",
        "request_text": "row text",
        "structured_output": False,
        "schema": None,
        "system_instruction": None,
        "file_parts": (),
    }
    values.update(overrides)
    return ProviderRequest(**values)


def _generation(**overrides: Any) -> RecipeGenerationConfig:
    return RecipeGenerationConfig(
        api_format="gemini", model="stub-gemini", **overrides)


def test_gemini_prepares_native_residual_and_composed_extras_without_mutation() -> None:
    operator_extras = {
        "generation_config": {
            "temperature": 0.2,
            "stop_sequences": ["END"],
        },
        "service_tier": "flex",
        "labels": {"purpose": "s6"},
        "vendor_option": {"mode": "fast"},
    }
    original_extras = copy.deepcopy(operator_extras)
    generation = _generation(
        thinking_level="low",
        max_output_tokens=64,
        extra_body=copy.deepcopy(operator_extras),
    )

    prepared = registry.prepare_request(_request(extra_body=operator_extras), generation)

    assert prepared.parameters == {
        "service_tier": "flex",
        "extra_body": {
            "generation_config": {
                "temperature": 0.2,
                "stop_sequences": ["END"],
                "max_output_tokens": 64,
                "thinking_level": "low",
            },
            "labels": {"purpose": "s6"},
            "vendor_option": {"mode": "fast"},
        },
    }
    assert operator_extras == original_extras
    assert generation.extra_body == original_extras
    composed = prepared.parameters["extra_body"]["generation_config"]
    assert composed is not operator_extras["generation_config"]
    composed["temperature"] = 9.9
    assert operator_extras["generation_config"]["temperature"] == 0.2


def test_gemini_native_curated_spellings_are_allowed_when_the_shortcuts_are_unset() -> None:
    prepared = registry.prepare_request(
        _request(
            extra_body={
                "generation_config": {
                    "thinking_level": "high",
                    "max_output_tokens": 32,
                }
            }
        ),
        _generation(),
    )

    assert prepared.parameters == {
        "extra_body": {
            "generation_config": {
                "thinking_level": "high",
                "max_output_tokens": 32,
            }
        }
    }


@pytest.mark.parametrize(
    ("child", "curated", "thinking_set", "budget_set"),
    [
        ("thinking_level", "generation.thinking_level", True, False),
        ("max_output_tokens", "generation.max_output_tokens", False, True),
    ],
)
def test_equal_value_curated_collisions_refuse_at_the_child_path(
    child: str, curated: str, thinking_set: bool, budget_set: bool
) -> None:
    value: Any = "low" if child == "thinking_level" else 64
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate(
            {"generation_config": {child: value}},
            thinking_set=thinking_set,
            budget_set=budget_set,
        )

    message = str(exc_info.value)
    assert f"generation_config.{child}" in message
    assert curated in message
    assert "even when" in message


@pytest.mark.parametrize("value", [None, "low", 5, ["temperature"]])
def test_generation_config_must_be_an_object(value: object) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate({"generation_config": value})

    message = str(exc_info.value)
    assert "generation_config" in message
    assert "object" in message


@pytest.mark.parametrize("key", ["model", "input", "system_instruction", "store"])
def test_owned_interaction_fields_are_refused(key: str) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate({key: "operator-supplied"})

    assert key in str(exc_info.value)


def test_response_format_is_owned_in_schema_request_mode() -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate(
            {"response_format": [{"type": "text", "mime_type": "application/json"}]},
            structured_output=True,
            schema_mode="schema-in-request",
        )

    message = str(exc_info.value)
    assert "response_format" in message
    assert "structured output" in message


@pytest.mark.parametrize(
    ("shape", "structured_output", "schema_mode"),
    [
        ({"type": "text", "mime_type": "application/json"}, False, "schema-in-request"),
        ([{"type": "text", "mime_type": "application/json"}], False, "schema-in-request"),
        ({"type": "text", "mime_type": "application/json"}, True, "schema-in-prompt"),
        ([{"type": "text", "mime_type": "application/json"}], True, "schema-in-prompt"),
    ],
)
def test_schema_free_text_json_response_format_is_admitted(
    shape: object, structured_output: bool, schema_mode: SchemaMode
) -> None:
    extras = {"response_format": shape}
    _validate(
        extras,
        structured_output=structured_output,
        schema_mode=schema_mode,
    )
    prepared = registry.prepare_request(
        _request(
            structured_output=structured_output,
            schema_mode=schema_mode,
            schema={"type": "object"} if structured_output else None,
            extra_body=extras,
        ),
        _generation(),
    )

    assert prepared.parameters == {"extra_body": {"response_format": shape}}


@pytest.mark.parametrize("schema_mode", ["schema-in-request", "schema-in-prompt"])
def test_schema_through_extras_is_refused_in_every_mode(schema_mode: SchemaMode) -> None:
    schema = {"type": "object"}
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate(
            {
                "response_format": [
                    {
                        "type": "text",
                        "mime_type": "application/json",
                        "schema": schema,
                    }
                ]
            },
            structured_output=True,
            schema_mode=schema_mode,
        )

    assert "schema" in str(exc_info.value)


@pytest.mark.parametrize(
    "shape",
    [
        {"type": "text", "mime_type": "text/plain"},
        {"type": "image", "mime_type": "image/png"},
        [
            {"type": "text", "mime_type": "application/json"},
            {"type": "image", "mime_type": "image/png"},
        ],
        [{"type": "text"}],
        "application/json",
    ],
)
def test_unsupported_response_format_shapes_are_refused(shape: object) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate({"response_format": shape})

    assert "response_format" in str(exc_info.value)


def test_the_legacy_response_mime_type_route_is_refused() -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate({"response_mime_type": "application/json"})

    message = str(exc_info.value)
    assert "response_mime_type" in message
    assert "response_format" in message


@pytest.mark.parametrize(
    "key",
    [
        "agent",
        "agent_config",
        "previous_interaction_id",
        "environment",
        "cached_content",
        "webhook_config",
    ],
)
def test_external_lifecycle_and_state_fields_are_refused(key: str) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate({key: "external-state"})

    assert key in str(exc_info.value)


def test_tools_are_refused() -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate({"tools": []})

    assert "tools" in str(exc_info.value)


@pytest.mark.parametrize(
    "key", ["tool_choice", "image_config", "speech_config", "video_config"]
)
def test_unsupported_generation_config_modes_are_refused(key: str) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate({"generation_config": {key: {}}})

    assert f"generation_config.{key}" in str(exc_info.value)


@pytest.mark.parametrize("key", ["stream", "background"])
def test_streaming_and_background_accept_only_literal_false(key: str) -> None:
    _validate({key: False})
    for value in (None, True, 0, 1, "false"):
        with pytest.raises(GenerationConfigError) as exc_info:
            _validate({key: value})
        assert key in str(exc_info.value)


def test_response_modalities_accept_only_exact_text_mode() -> None:
    _validate({"response_modalities": ["text"]})
    for value in ("text", [], ["image"], ["text", "audio"], [None]):
        with pytest.raises(GenerationConfigError) as exc_info:
            _validate({"response_modalities": value})
        assert "response_modalities" in str(exc_info.value)


def test_unknown_nested_vendor_objects_stay_opaque() -> None:
    _validate(
        {
            "vendor_option": {
                "model": "other",
                "stream": True,
                "tools": [{"type": "function"}],
                "extra_headers": {"X-Test": "opaque"},
            }
        }
    )


def test_batch_preparation_refuses_effective_extras() -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        registry.prepare_batch_request(
            _request(extra_body={"generation_config": {"temperature": 0.2}}),
            _generation(),
        )

    message = str(exc_info.value)
    assert "generation.extra_body" in message
    assert "batch" in message.lower()


def test_gemini_strict_schema_stays_refused() -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        registry.validate_configuration(
            _generation(strict_schema=True),
            structured_output=True,
            schema_mode="schema-in-request",
        )

    assert "strict_schema" in str(exc_info.value)
