from pathlib import Path

from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.registry import build_provider_connector


def test_registry_builds_gemini_connector(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "key")
    connector = build_provider_connector(
        RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", api_format="gemini"),
        env_path=None,
    )

    assert connector.api_format == "gemini"


def test_registry_builds_openai_connector(monkeypatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "key")
    connector = build_provider_connector(
        RecipeGenerationConfig(
            api_key_env="OPENAI_API_KEY",
            api_format="openai-responses", model="gpt-5.6"),
        env_path=None,
    )

    assert connector.api_format == "openai-responses"


def test_registry_rejects_unknown_format_by_value(tmp_path: Path) -> None:
    class _Config:
        api_format = "unknown"
        api_key_env = None

    try:
        build_provider_connector(_Config(), env_path=tmp_path / ".env")  # type: ignore[arg-type]
    except ValueError as error:
        assert "Unsupported api_format" in str(error)
    else:
        raise AssertionError("expected ValueError")
