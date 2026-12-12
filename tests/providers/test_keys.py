from pathlib import Path

import pytest

from genmaster.errors import GenerationConfigError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.keys import (
    configured_api_key_env,
    describe_api_key_source,
    resolve_provider_api_key,
    suggested_api_key_env,
)


def test_suggested_api_key_env_names_the_format_convention() -> None:
    assert suggested_api_key_env("gemini") == "GEMINI_API_KEY"
    assert suggested_api_key_env("openai-responses") == "OPENAI_API_KEY"
    assert suggested_api_key_env("openai-chat") == "OPENAI_API_KEY"


def test_configured_api_key_env_uses_recipe_override() -> None:
    config = RecipeGenerationConfig(
        api_format="openai-chat",
        api_key_env="DEEPSEEK_API_KEY",
    )

    assert configured_api_key_env(config) == "DEEPSEEK_API_KEY"


def test_resolve_provider_api_key_prefers_explicit_key(tmp_path: Path, monkeypatch) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("GEMINI_API_KEY=from-file\n", encoding="utf-8")
    monkeypatch.setenv("GEMINI_API_KEY", "from-process")
    config = RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", api_format="gemini")

    assert resolve_provider_api_key(
        config,
        env_path=env_path,
        explicit_api_key="from-argument",
    ) == "from-argument"


def test_resolve_provider_api_key_uses_custom_project_env(tmp_path: Path, monkeypatch) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("DEEPSEEK_API_KEY=from-file\n", encoding="utf-8")
    monkeypatch.delenv("DEEPSEEK_API_KEY", raising=False)
    config = RecipeGenerationConfig(
        api_format="openai-chat",
        api_key_env="DEEPSEEK_API_KEY",
    )

    assert resolve_provider_api_key(config, env_path=env_path) == "from-file"


def test_resolve_provider_api_key_prefers_project_env_over_process(
    tmp_path: Path, monkeypatch
) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("GEMINI_API_KEY=from-file\n", encoding="utf-8")
    monkeypatch.setenv("GEMINI_API_KEY", "from-process")
    config = RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", api_format="gemini")

    assert resolve_provider_api_key(config, env_path=env_path) == "from-file"


def test_resolve_provider_api_key_falls_back_to_process_env(tmp_path: Path, monkeypatch) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("OTHER_VAR=unrelated\n", encoding="utf-8")
    monkeypatch.setenv("GEMINI_API_KEY", "from-process")
    config = RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", api_format="gemini")

    assert resolve_provider_api_key(config, env_path=env_path) == "from-process"


def test_describe_api_key_source_reports_project_env_with_fingerprint(
    tmp_path: Path, monkeypatch
) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("GEMINI_API_KEY=sk-secret-value-3x9f\n", encoding="utf-8")
    monkeypatch.setenv("GEMINI_API_KEY", "sk-shell-value-zzzz")
    config = RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", api_format="gemini")

    source, fingerprint = describe_api_key_source(config, env_path=env_path)

    assert source == "project .env"
    assert fingerprint == "3x9f"
    assert "sk-secret-value-3x9f" not in (source or "") + (fingerprint or "")


def test_describe_api_key_source_reports_process_environment(
    tmp_path: Path, monkeypatch
) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("OTHER_VAR=unrelated\n", encoding="utf-8")
    monkeypatch.setenv("GEMINI_API_KEY", "sk-shell-value-ab12")
    config = RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", api_format="gemini")

    source, fingerprint = describe_api_key_source(config, env_path=env_path)

    assert source == "process environment"
    assert fingerprint == "ab12"


def test_describe_api_key_source_reports_none_when_unset(tmp_path: Path, monkeypatch) -> None:
    env_path = tmp_path / ".env"
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    config = RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", api_format="gemini")

    source, fingerprint = describe_api_key_source(config, env_path=env_path)

    assert source is None
    assert fingerprint is None


def test_configured_api_key_env_refuses_an_unnamed_variable() -> None:
    config = RecipeGenerationConfig(api_format="gemini")

    with pytest.raises(GenerationConfigError, match="api_key_env"):
        configured_api_key_env(config)
