from typing import Any, cast

import pytest
from pydantic import ValidationError

from genmaster.project.models import RecipeGenerationConfig


def test_generation_defaults_remain_gemini() -> None:
    config = RecipeGenerationConfig()

    assert config.api_format == "gemini"
    assert config.model == "gemini-3.8-flash"
    assert config.base_url is None
    assert config.api_key_env is None


@pytest.mark.parametrize("model", ["gemini-3-flash-preview", "gemini-2.5-flash"])
def test_generation_keeps_persisted_legacy_model_ids_valid(model: str) -> None:
    config = RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", model=model)

    assert config.model == model


def test_generation_accepts_openai_compatible_config() -> None:
    config = RecipeGenerationConfig(
        api_format="openai-chat",
        model="gpt-5.1",
        base_url="https://api.openai.com/v1",
        api_key_env="OPENAI_API_KEY",
    )

    assert config.api_format == "openai-chat"
    assert config.base_url == "https://api.openai.com/v1"
    assert config.api_key_env == "OPENAI_API_KEY"


def test_generation_accepts_openai_format_with_extra_body() -> None:
    config = RecipeGenerationConfig(
                 api_key_env="GEMINI_API_KEY",
        api_format="openai-responses",
        model="gpt-5.6",
        extra_body={"service_tier": "flex"},
    )

    assert config.api_format == "openai-responses"
    assert config.extra_body == {"service_tier": "flex"}


def test_generation_extra_body_defaults_to_empty() -> None:
    assert RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", ).extra_body == {}


def test_generation_rejects_unknown_api_format() -> None:
    try:
        RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", api_format=cast(Any, "poe"))
    except ValidationError as error:
        assert "api_format" in str(error)
    else:
        raise AssertionError("expected validation error")


def test_generation_rejects_invalid_numeric_settings() -> None:
    invalid_values: list[dict[str, Any]] = [
        {"max_output_tokens": 0},
        {"max_output_tokens": -10},
        {"concurrency": 0},
        {"concurrency": -1},
        {"retry_count": -1},
    ]

    for kwargs in invalid_values:
        try:
            RecipeGenerationConfig(**kwargs)
        except ValidationError:
            continue
        raise AssertionError(f"expected validation error for {kwargs}")


@pytest.mark.parametrize("plural", [None, [], ["front", "back"]])
def test_recipe_input_refuses_retired_singular_key(plural) -> None:
    """The retired key requires conversion, even beside a current plural value."""
    from genmaster.project.models import RecipeInputConfig

    raw = {"selected_fields": ["title"], "attachment_path_field": "attachment"}
    if plural is not None:
        raw["attachment_path_fields"] = plural
    with pytest.raises(ValueError, match="requires repository conversion"):
        RecipeInputConfig.model_validate(raw)
