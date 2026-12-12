"""Preflight is credential resolution only: configuration validity belongs to the
authoring/planning validator (tests/providers/test_contract.py), and dispatch is gated
on the run's persisted parameter contract version."""

from __future__ import annotations

import pytest

from genmaster.errors import MissingApiKeyError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.preflight import ensure_generation_preflight


def test_preflight_fails_only_when_the_credential_is_missing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    generation = RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", )

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(MissingApiKeyError) as exc_info:
        ensure_generation_preflight(
            generation=generation, env_path=None, operation="start a run"
        )
    assert exc_info.value.env_var == "GEMINI_API_KEY"
    assert "start a run" in str(exc_info.value)

    monkeypatch.setenv("GEMINI_API_KEY", "key")
    ensure_generation_preflight(
        generation=generation,
        env_path=None,
        operation="start a run",
    )


def test_preflight_honors_a_recipe_specific_env_var(monkeypatch: pytest.MonkeyPatch) -> None:
    generation = RecipeGenerationConfig(
        api_format="openai-chat",
        model="example-model",
        api_key_env="ACME_KEY",
    )

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("ACME_KEY", raising=False)
    with pytest.raises(MissingApiKeyError) as exc_info:
        ensure_generation_preflight(
            generation=generation, env_path=None, operation="start a run"
        )
    assert exc_info.value.env_var == "ACME_KEY"

    monkeypatch.setenv("ACME_KEY", "key")
    ensure_generation_preflight(
        generation=generation,
        env_path=None,
        operation="start a run",
    )


def test_preflight_does_not_recheck_configuration(monkeypatch: pytest.MonkeyPatch) -> None:
    """A config the authoring validator refuses still passes credential preflight: the
    checks live in validate_configuration (authoring/planning) and the contract gate
    (dispatch), not here."""
    generation = RecipeGenerationConfig(
        api_format="openai-responses",
        model="gpt-5.6",
        base_url="https://proxy.example.test/v1",
        api_key_env="GENMASTER_PREFLIGHT_DUMMY",
    )

    monkeypatch.delenv("GENMASTER_PREFLIGHT_DUMMY", raising=False)
    with pytest.raises(MissingApiKeyError):
        ensure_generation_preflight(
            generation=generation, env_path=None, operation="start a run"
        )

    monkeypatch.setenv("GENMASTER_PREFLIGHT_DUMMY", "key")
    ensure_generation_preflight(
        generation=generation,
        env_path=None,
        operation="start a run",
    )
