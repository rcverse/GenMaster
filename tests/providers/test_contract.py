"""The per-format parameter contract: registry completeness and the one validator.

Every registered format declares a disposition for every curated control, and every
generation field is classified as curated or pass-through. validate_configuration is
the single credential-free gate that authoring and planning route through; it never
reads the environment or builds a client.
"""

from __future__ import annotations

import pytest

from genmaster.errors import GenerationConfigError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.contract import (
    CURATED_CONTROL_FIELDS,
    DEMOTED_GENERATION_KEYS,
    EXECUTION_FIELDS,
    IDENTITY_FIELDS,
    PASS_THROUGH_FIELDS,
)
from genmaster.providers.registry import FORMATS, validate_configuration


def test_every_registered_format_decides_every_curated_control() -> None:
    assert sorted(FORMATS) == ["gemini", "openai-chat", "openai-responses"]
    for api_format, contract in FORMATS.items():
        assert contract.api_format == api_format
        assert sorted(contract.dispositions) == sorted(CURATED_CONTROL_FIELDS)
        for field, disposition in contract.dispositions.items():
            if disposition.handled:
                assert disposition.remedy is None, (api_format, field)
            else:
                assert disposition.remedy, (api_format, field)


def test_every_generation_field_is_classified_exactly_once() -> None:
    buckets = [
        set(IDENTITY_FIELDS),
        set(EXECUTION_FIELDS),
        set(CURATED_CONTROL_FIELDS),
        set(PASS_THROUGH_FIELDS),
    ]
    assert set().union(*buckets) == set(RecipeGenerationConfig.model_fields)
    for index, bucket in enumerate(buckets):
        for other in buckets[index + 1 :]:
            assert not bucket & other
    # The demoted seed/cache keys are gone from the model entirely; the recipe YAML
    # audit names them from raw keys with the moved-to-extra_body remedy, and the
    # lenient historical reader tolerates them via pydantic's extra="ignore".
    assert not set(DEMOTED_GENERATION_KEYS) & set(RecipeGenerationConfig.model_fields)


def test_handled_configuration_passes_for_each_format() -> None:
    validate_configuration(
        RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="gemini",
            max_output_tokens=100,
            thinking_level="low",
            media_resolution="ultra_high",
        ),
        structured_output=False,
        schema_mode="schema-in-request",
    )
    validate_configuration(
        RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-responses",
            model="gpt-5.6",
            max_output_tokens=100,
            thinking_level="low",
            strict_schema=True,
        ),
        structured_output=True,
        schema_mode="schema-in-request",
    )
    validate_configuration(
        RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat",
            model="example-model",
            max_output_tokens=100,
            strict_schema=True,
            base_url="http://127.0.0.1:8080/v1",
        ),
        structured_output=True,
        schema_mode="schema-in-request",
    )


@pytest.mark.parametrize("api_format", ["openai-responses", "openai-chat"])
def test_media_resolution_is_refused_on_the_openai_formats(api_format: str) -> None:
    with pytest.raises(GenerationConfigError, match="media_resolution") as exc_info:
        validate_configuration(
            RecipeGenerationConfig(
                api_key_env="GEMINI_API_KEY",
                api_format=api_format,  # type: ignore[arg-type]
                model="gpt-5.6",
                media_resolution="high",
            ),
            structured_output=False,
            schema_mode="schema-in-request",
        )

    message = str(exc_info.value)
    # The refusal states there is no pass-through route for this control.
    assert "extra_body" in message


def test_strict_schema_is_refused_on_gemini() -> None:
    with pytest.raises(GenerationConfigError, match="strict_schema") as exc_info:
        validate_configuration(
            RecipeGenerationConfig(
                api_key_env="GEMINI_API_KEY",
                api_format="gemini", strict_schema=True),
            structured_output=True,
            schema_mode="schema-in-request",
        )

    assert "Gemini" in str(exc_info.value)


def test_compatible_accepts_thinking_level() -> None:
    validate_configuration(
        RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", thinking_level="low"),
        structured_output=False,
        schema_mode="schema-in-request",
    )


def test_thinking_and_media_resolution_are_open_strings() -> None:
    """No closed set: any non-empty string is accepted verbatim, including a literal
    "none" (a real value, distinct from omission) and levels no enum knew."""

    for thinking in ("none", "xhigh", "minimal"):
        validate_configuration(
            RecipeGenerationConfig(
                api_key_env="GEMINI_API_KEY",
                api_format="openai-responses", model="gpt-5.6", thinking_level=thinking
            ),
            structured_output=False,
            schema_mode="schema-in-request",
        )
        validate_configuration(
            RecipeGenerationConfig(
                api_key_env="GEMINI_API_KEY",
                api_format="gemini", thinking_level=thinking),
            structured_output=False,
            schema_mode="schema-in-request",
        )
        validate_configuration(
            RecipeGenerationConfig(
                api_key_env="GEMINI_API_KEY",
                api_format="openai-chat", thinking_level=thinking),
            structured_output=False,
            schema_mode="schema-in-request",
        )
    validate_configuration(
        RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="gemini", media_resolution="extreme"),
        structured_output=False,
        schema_mode="schema-in-request",
    )


@pytest.mark.parametrize("field", ["thinking_level", "media_resolution"])
@pytest.mark.parametrize("value", ["", "   "])
def test_thinking_and_media_resolution_reject_empty_strings(field: str, value: str) -> None:
    """Omission sends nothing; an empty string is a configuration error, not omission."""

    with pytest.raises(ValueError, match=field):
        RecipeGenerationConfig(
            **{field: value})  # type: ignore[arg-type]


def test_strict_schema_requires_structured_output() -> None:
    with pytest.raises(GenerationConfigError, match="structured output"):
        validate_configuration(
            RecipeGenerationConfig(
                api_key_env="GEMINI_API_KEY",
                api_format="openai-responses", model="gpt-5.6", strict_schema=True
            ),
            structured_output=False,
            schema_mode="schema-in-request",
        )


def test_demoted_keys_are_tolerated_and_dropped_by_the_model() -> None:
    """Characterization pin: the demoted seed/cache keys are no longer model fields,
    so the lenient reader drops them (pydantic extra="ignore") instead of failing.
    That is exactly why the moved-to-extra_body remedy must fire at the raw-YAML audit
    (covered per key in tests/project/test_recipe_yaml_audit.py), not at the model."""

    config = RecipeGenerationConfig.model_validate(
        {"seed": 7, "cache_enabled": True, "cache_ttl_seconds": 1800}
    )

    for key in DEMOTED_GENERATION_KEYS:
        assert key not in RecipeGenerationConfig.model_fields
        assert not hasattr(config, key)


def test_openai_responses_accepts_custom_base_url() -> None:
    validate_configuration(
        RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-responses",
            model="gpt-5.6",
            base_url="https://proxy.example.test/v1",
        ),
        structured_output=False,
        schema_mode="schema-in-request",
    )


@pytest.mark.parametrize("api_format", ["openai-responses", "openai-chat"])
@pytest.mark.parametrize(
    "base_url",
    [
        "http://api.example.test/v1",
        "ftp://api.example.test/v1",
        "//api.example.test/v1",
        "https://user:password@api.example.test/v1",
        "https:///v1",
    ],
)
def test_openai_base_url_must_be_safe_and_absolute(api_format: str, base_url: str) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        validate_configuration(
            RecipeGenerationConfig(
                api_key_env="GEMINI_API_KEY",
                api_format=api_format, base_url=base_url),  # type: ignore[arg-type]
            structured_output=False,
            schema_mode="schema-in-request",
        )

    assert "password" not in str(exc_info.value)


def test_gemini_accepts_extras_on_normal_runs() -> None:
    validate_configuration(
        RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="gemini",
            extra_body={"generation_config": {"temperature": 0.2}},
        ),
        structured_output=False,
        schema_mode="schema-in-request",
    )


def test_extras_colliding_with_owned_parameters_are_refused() -> None:
    with pytest.raises(GenerationConfigError, match="model"):
        validate_configuration(
            RecipeGenerationConfig(
                api_key_env="GEMINI_API_KEY",
                api_format="openai-responses", model="gpt-5.6", extra_body={"model": "gpt-5.5"}
            ),
            structured_output=False,
            schema_mode="schema-in-request",
        )


def test_validation_needs_no_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)

    validate_configuration(
        RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            ), structured_output=False, schema_mode="schema-in-request",
    )


@pytest.mark.parametrize("api_format", ["gemini", "openai-responses", "openai-chat"])
def test_api_key_env_is_required_on_every_format(api_format: str) -> None:
    # No format assumes a key variable: the recipe names it, or admission refuses.
    with pytest.raises(GenerationConfigError, match="api_key_env") as exc_info:
        validate_configuration(
            RecipeGenerationConfig(
                api_format=api_format, model="some-model"),  # type: ignore[arg-type]
            structured_output=False,
            schema_mode="schema-in-request",
        )

    assert "--api-key-env" in str(exc_info.value)
