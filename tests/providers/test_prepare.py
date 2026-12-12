"""Preparation: one prepared object feeds both evidence and dispatch.

Each format's prepare function translates the curated controls (budget, thinking,
media resolution, strict schema) and the resolved extras into the effective native
parameters exactly as the connector sends them. These tests pin the v2 mappings —
open-string thinking values pass verbatim (a literal "none" included) — and the
isolation rules that keep one row's preparation from touching another row or the
frozen recipe.
"""

from pathlib import Path
from typing import Any

import pytest

from genmaster.errors import GenerationConfigError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers import registry
from genmaster.providers.models import (
    GenerationFilePart,
    PreparedAttachment,
    PreparedRequest,
    ProviderRequest,
)
from genmaster.types import ApiFormat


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


def _part(tmp_path: Path, name: str, mime_type: str) -> GenerationFilePart:
    path = tmp_path / name
    path.write_bytes(b"bytes")
    return GenerationFilePart(path=path, mime_type=mime_type, display_name=name, sha256="abc")


def _generation(api_format: ApiFormat, **overrides: Any) -> RecipeGenerationConfig:
    return RecipeGenerationConfig(
        api_format=api_format, model="test-model", **overrides)


SCHEMA = {"type": "object", "properties": {"answer": {"type": "string"}}}


def test_prepared_request_is_frozen() -> None:
    prepared = PreparedRequest(request=_request(), parameters={}, attachments=())
    with pytest.raises(AttributeError):
        prepared.parameters = {"max_output_tokens": 1}  # type: ignore[misc]


def test_every_registered_format_supplies_preparation() -> None:
    for api_format, contract in registry.FORMATS.items():
        assert callable(contract.prepare_request), api_format
    # Batch preparation exists only where a batch builder exists: gemini.
    assert registry.FORMATS["gemini"].prepare_batch_request is not None
    assert registry.FORMATS["openai-responses"].prepare_batch_request is None
    assert registry.FORMATS["openai-chat"].prepare_batch_request is None


def test_registry_prepare_dispatches_on_the_api_format() -> None:
    prepared = registry.prepare_request(
        _request(), _generation("openai-responses", max_output_tokens=64)
    )
    assert prepared.parameters == {"max_output_tokens": 64}


def test_registry_prepare_rejects_an_unknown_format() -> None:
    unknown = _generation("gemini").model_copy(update={"api_format": "unknown"})
    with pytest.raises(GenerationConfigError, match="Unsupported api_format"):
        registry.prepare_request(_request(), unknown)


def test_batch_preparation_is_refused_for_formats_without_a_batch_builder() -> None:
    for api_format in ("openai-responses", "openai-chat"):
        with pytest.raises(GenerationConfigError, match="batch"):
            registry.prepare_batch_request(_request(), _generation(api_format))


# --- openai (Responses) -------------------------------------------------------


def test_openai_prepare_maps_curated_controls_schema_and_extras() -> None:
    prepared = registry.prepare_request(
        _request(
            structured_output=True,
            schema=SCHEMA,
            extra_body={"service_tier": "flex", "prompt_cache_key": "cache-a"},
        ),
        _generation(
            "openai-responses", max_output_tokens=512, thinking_level="high", strict_schema=True
        ),
    )

    assert prepared.parameters == {
        "max_output_tokens": 512,
        "reasoning": {"effort": "high"},
        "text": {
            "format": {
                "type": "json_schema",
                "name": "genmaster_output",
                "schema": SCHEMA,
                "strict": True,
            }
        },
        # Cache knobs are pass-through extras in v2: consumed into real parameters.
        "prompt_cache_key": "cache-a",
        "extra_body": {"service_tier": "flex"},
    }


def test_openai_prepare_composes_curated_children_into_operator_containers() -> None:
    """v2 composition: an operator's partial text/reasoning objects gain GenMaster's
    curated children instead of being erased or forwarded twice."""

    prepared = registry.prepare_request(
        _request(
            structured_output=True,
            schema=SCHEMA,
            extra_body={
                "text": {"verbosity": "low"},
                "reasoning": {"summary": "auto"},
                "vendor_option": {"mode": "fast"},
            },
        ),
        _generation("openai-responses", thinking_level="high"),
    )

    assert prepared.parameters == {
        "reasoning": {"summary": "auto", "effort": "high"},
        "text": {
            "verbosity": "low",
            "format": {"type": "json_schema", "name": "genmaster_output", "schema": SCHEMA},
        },
        "extra_body": {"vendor_option": {"mode": "fast"}},
    }


def test_openai_prepare_lands_extras_effort_when_curated_thinking_is_unset() -> None:
    prepared = registry.prepare_request(
        _request(extra_body={"reasoning": {"effort": "none"}}),
        _generation("openai-responses"),
    )

    assert prepared.parameters == {"reasoning": {"effort": "none"}}


def test_openai_prepare_consumes_recognized_natives_out_of_extra_body() -> None:
    """Native cache key/options and a native budget (curated unset) become real
    parameters; only residual unknowns stay in extra_body."""

    prepared = registry.prepare_request(
        _request(
            extra_body={
                "max_output_tokens": 1024,
                "prompt_cache_key": "docs",
                "prompt_cache_options": {"ttl": "30m"},
                "service_tier": "flex",
            }
        ),
        _generation("openai-responses"),
    )

    assert prepared.parameters == {
        "max_output_tokens": 1024,
        "prompt_cache_key": "docs",
        "prompt_cache_options": {"ttl": "30m"},
        "extra_body": {"service_tier": "flex"},
    }


def test_openai_prepare_refuses_a_colliding_extras_effort() -> None:
    """Prepare re-runs the ownership rules on the resolved extras: a collision that
    somehow reached dispatch fails instead of sending two effort decisions."""

    with pytest.raises(GenerationConfigError, match="thinking_level"):
        registry.prepare_request(
            _request(extra_body={"reasoning": {"effort": "none"}}),
            _generation("openai-responses", thinking_level="high"),
        )


def test_openai_prepare_refuses_a_scalar_known_container() -> None:
    with pytest.raises(GenerationConfigError, match="text"):
        registry.prepare_request(
            _request(extra_body={"text": "low"}),
            _generation("openai-responses"),
        )


def test_openai_prepare_omits_everything_unset() -> None:
    prepared = registry.prepare_request(_request(), _generation("openai-responses"))

    assert prepared.parameters == {}
    assert prepared.attachments == ()


def test_openai_prepare_sends_strict_only_when_the_operator_asked() -> None:
    prepared = registry.prepare_request(
        _request(structured_output=True, schema=SCHEMA),
        _generation("openai-responses"),
    )

    assert "strict" not in prepared.parameters["text"]["format"]


def test_openai_prepare_ignores_media_resolution(tmp_path: Path) -> None:
    """The openai format never maps media_resolution: no Responses field exists."""

    prepared = registry.prepare_request(
        _request(file_parts=(_part(tmp_path, "chart.png", "image/png"),)),
        _generation("openai-responses", media_resolution="high"),
    )

    assert prepared.parameters == {}
    assert prepared.attachments == (
        PreparedAttachment(
            part=prepared.request.file_parts[0], wire_type="image", resolution=None
        ),
    )


# --- openai-chat (Chat Completions) ----------------------------------------------


def test_compatible_prepare_maps_budget_schema_strict_and_extras() -> None:
    prepared = registry.prepare_request(
        _request(
            structured_output=True,
            schema=SCHEMA,
            extra_body={"temperature": 0.2},
        ),
        _generation("openai-chat", max_output_tokens=512, strict_schema=True),
    )

    assert prepared.parameters == {
        "max_tokens": 512,
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "genmaster_output",
                "schema": SCHEMA,
                "strict": True,
            },
        },
        "extra_body": {"temperature": 0.2},
    }


def test_compatible_prepare_consumes_native_extras() -> None:
    """Seed, one native budget spelling, extras effort (curated unset), cache knobs and
    a documented response_format mode become real parameters; unknowns stay residual."""

    prepared = registry.prepare_request(
        _request(
            extra_body={
                "seed": 42,
                "max_completion_tokens": 640,
                "reasoning_effort": "none",
                "prompt_cache_key": "docs",
                "response_format": {"type": "json_object"},
                "vendor_option": True,
            }
        ),
        _generation("openai-chat"),
    )

    assert prepared.parameters == {
        "seed": 42,
        "max_completion_tokens": 640,
        "reasoning_effort": "none",
        "prompt_cache_key": "docs",
        "response_format": {"type": "json_object"},
        "extra_body": {"vendor_option": True},
    }


def test_compatible_prepare_refuses_conflicting_budget_spellings() -> None:
    with pytest.raises(GenerationConfigError, match="max_tokens"):
        registry.prepare_request(
            _request(extra_body={"max_tokens": 256, "max_completion_tokens": 256}),
            _generation("openai-chat"),
        )


def test_compatible_prepare_refuses_extras_effort_when_curated_thinking_is_set() -> None:
    with pytest.raises(GenerationConfigError, match="reasoning_effort"):
        registry.prepare_request(
            _request(extra_body={"reasoning_effort": "low"}),
            _generation("openai-chat", thinking_level="low"),
        )


def test_compatible_prepare_maps_thinking_to_reasoning_effort() -> None:
    """Contract v2: thinking_level wires to the chat reasoning_effort parameter."""

    prepared = registry.prepare_request(
        _request(),
        _generation("openai-chat", thinking_level="low"),
    )

    assert prepared.parameters == {"reasoning_effort": "low"}


def test_compatible_prepare_still_omits_media_resolution() -> None:
    """media_resolution stays Gemini-only: preparation never maps it on this format."""

    prepared = registry.prepare_request(
        _request(),
        _generation("openai-chat", media_resolution="high"),
    )

    assert prepared.parameters == {}


@pytest.mark.parametrize("level", ["none", "xhigh"])
def test_thinking_level_is_an_open_string_sent_verbatim(level: str) -> None:
    """A literal "none" is a value (sent as "none"), and levels no closed enum knew
    pass through unnormalized on every format that handles thinking."""

    compatible = registry.prepare_request(
        _request(), _generation("openai-chat", thinking_level=level)
    )
    assert compatible.parameters == {"reasoning_effort": level}

    responses = registry.prepare_request(
        _request(), _generation("openai-responses", thinking_level=level)
    )
    assert responses.parameters == {"reasoning": {"effort": level}}

    gemini = registry.prepare_request(_request(), _generation("gemini", thinking_level=level))
    assert gemini.parameters == {"generation_config": {"thinking_level": level}}

    gemini_batch = registry.prepare_batch_request(
        _request(), _generation("gemini", thinking_level=level)
    )
    # The batch builder's uppercase spelling applies to arbitrary strings.
    assert gemini_batch.parameters == {
        "generation_config": {"thinking_config": {"thinking_level": level.upper()}}
    }


def test_omitted_thinking_sends_nothing() -> None:
    for api_format in ("gemini", "openai-responses", "openai-chat"):
        prepared = registry.prepare_request(_request(), _generation(api_format))
        assert "thinking_level" not in prepared.parameters.get("generation_config", {})
        assert "reasoning" not in prepared.parameters
        assert "reasoning_effort" not in prepared.parameters


# --- gemini (Interactions) -----------------------------------------------------


def test_gemini_prepare_maps_budget_thinking_and_schema() -> None:
    prepared = registry.prepare_request(
        _request(structured_output=True, schema=SCHEMA),
        _generation("gemini", max_output_tokens=512, thinking_level="low"),
    )

    assert prepared.parameters == {
        "generation_config": {
            "max_output_tokens": 512,
            "thinking_level": "low",
        },
        "response_format": [
            {"type": "text", "mime_type": "application/json", "schema": SCHEMA}
        ],
    }


def test_gemini_prepare_omits_an_empty_generation_config() -> None:
    prepared = registry.prepare_request(_request(), _generation("gemini"))

    assert prepared.parameters == {}


def test_gemini_prepare_forwards_residual_extras() -> None:
    """Unknown top-level vendor fields stay in the SDK body-merge mapping."""

    prepared = registry.prepare_request(
        _request(extra_body={"temperature": 0.2}),
        _generation("gemini"),
    )

    assert prepared.parameters == {"extra_body": {"temperature": 0.2}}


def test_gemini_prepare_plans_media_resolution_per_part(tmp_path: Path) -> None:
    image = _part(tmp_path, "chart.png", "image/png")
    video = _part(tmp_path, "clip.mp4", "video/mp4")
    document = _part(tmp_path, "report.pdf", "application/pdf")
    table = _part(tmp_path, "notes.csv", "text/csv")
    audio = _part(tmp_path, "recording.mp3", "audio/mpeg")

    prepared = registry.prepare_request(
        _request(file_parts=(image, video, document, table, audio)),
        _generation("gemini", media_resolution="ultra_high"),
    )

    # Image, video and PDF parts carry a resolution; other documents and audio do not.
    # The plan says where it applied.
    assert [
        (attachment.wire_type, attachment.resolution) for attachment in prepared.attachments
    ] == [
        ("image", "ultra_high"),
        ("video", "ultra_high"),
        ("document", "ultra_high"),
        ("document", None),
        ("audio", None),
    ]
    assert prepared.parameters == {}


def test_gemini_prepare_without_media_resolution_plans_no_resolution(tmp_path: Path) -> None:
    prepared = registry.prepare_request(
        _request(file_parts=(_part(tmp_path, "chart.png", "image/png"),)),
        _generation("gemini"),
    )

    assert prepared.attachments[0].resolution is None
    assert prepared.attachments[0].wire_type == "image"


# --- gemini batch (generateContent shape) --------------------------------------


def test_gemini_batch_prepare_uses_the_generate_content_spelling() -> None:
    prepared = registry.prepare_batch_request(
        _request(structured_output=True, schema=SCHEMA),
        _generation("gemini", max_output_tokens=512, thinking_level="medium"),
    )

    # The batch wire shape nests thinking under thinking_config (uppercase) and puts
    # the response format inside generation_config — a different shape from sync.
    assert prepared.parameters == {
        "generation_config": {
            "max_output_tokens": 512,
            "thinking_config": {"thinking_level": "MEDIUM"},
            "response_format": {
                "text": {"mime_type": "APPLICATION_JSON", "schema": SCHEMA}
            },
        }
    }


def test_gemini_batch_prepare_omits_media_resolution(tmp_path: Path) -> None:
    """Batch is refused media_resolution upstream; even if a config carries one,
    the batch builder's parts never gain a resolution."""

    prepared = registry.prepare_batch_request(
        _request(file_parts=(_part(tmp_path, "chart.png", "image/png"),)),
        _generation("gemini", media_resolution="ultra_high"),
    )

    assert prepared.parameters == {}
    assert prepared.attachments[0].resolution is None


def test_gemini_batch_prepare_omits_an_empty_generation_config() -> None:
    prepared = registry.prepare_batch_request(_request(), _generation("gemini"))

    assert prepared.parameters == {}


# --- isolation ------------------------------------------------------------------


def test_preparing_one_row_cannot_mutate_another_row_or_the_frozen_recipe() -> None:
    generation = _generation(
        "openai-chat", extra_body={"vendor_option": {"mode": "balanced"}}
    )
    request_a = _request(job_id="0001", extra_body={"vendor_option": {"mode": "fast"}})
    request_b = _request(job_id="0002", extra_body={"vendor_option": {"mode": "slow"}})

    prepared_a = registry.prepare_request(request_a, generation)
    prepared_b = registry.prepare_request(request_b, generation)

    assert prepared_a.parameters["extra_body"] is not prepared_b.parameters["extra_body"]
    prepared_a.parameters["extra_body"]["vendor_option"]["mode"] = "mutated"
    prepared_a.parameters["extra_body"]["injected"] = True

    assert prepared_b.parameters == {"extra_body": {"vendor_option": {"mode": "slow"}}}
    assert request_a.extra_body == {"vendor_option": {"mode": "fast"}}
    assert request_b.extra_body == {"vendor_option": {"mode": "slow"}}
    assert generation.extra_body == {"vendor_option": {"mode": "balanced"}}


def test_preparation_does_not_alias_the_request_schema() -> None:
    """The schema dict is shared by every job in a run group, so preparation gives
    each row its own copy: mutating one row's parameters leaves the others alone."""

    schema = {"type": "object", "properties": {"answer": {"type": "string"}}}
    prepared = registry.prepare_request(
        _request(structured_output=True, schema=schema),
        _generation("openai-responses"),
    )

    prepared.parameters["text"]["format"]["schema"]["properties"]["answer"] = {
        "type": "integer"
    }

    assert schema == {"type": "object", "properties": {"answer": {"type": "string"}}}


def test_composed_containers_do_not_alias_the_resolved_extras() -> None:
    """Composition consumes operator containers into per-row copies: mutating the
    prepared parameters must not reach the request's resolved extras."""

    extras = {"text": {"verbosity": "low"}}
    prepared = registry.prepare_request(
        _request(structured_output=True, schema=SCHEMA, extra_body=extras),
        _generation("openai-responses"),
    )

    prepared.parameters["text"]["verbosity"] = "mutated"

    assert extras == {"text": {"verbosity": "low"}}
