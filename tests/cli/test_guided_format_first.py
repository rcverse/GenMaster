"""Guided recipe authoring asks the API format first and offers only handled controls."""

from __future__ import annotations

from pathlib import Path

import pytest

from genmaster.cli.context import InvocationContext, OutputFormat

pytestmark = pytest.mark.usefixtures("any_file_will_do")


def _context(tmp_path: Path) -> InvocationContext:
    return InvocationContext(tmp_path / "genmaster", OutputFormat.HUMAN, False)


def _collect(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    api_format: str,
    *,
    structured: bool = False,
):
    """Drive collect_recipe_request with a recording mock interaction layer."""

    from genmaster.app import recipes
    from genmaster.cli.guided import recipe as guided_recipe

    form = recipes.RecipeFormContext("demo", ["title"], [], None)
    calls: dict[str, list] = {"select_one": [], "confirm": [], "input_text": [], "input_number": []}

    def select_one(message, choices, **kwargs):
        calls["select_one"].append((message, [(choice.value, choice.label) for choice in choices]))
        if message == "API format":
            return api_format
        default = kwargs.get("default")
        return default if default is not None else choices[0].value

    def confirm(message, **kwargs):
        calls["confirm"].append(message)
        if message in {"Customize generation settings?", "Save this recipe?"}:
            return True
        if message == "Structured output?":
            return structured
        return False

    monkeypatch.setattr(guided_recipe.interaction, "select_one", select_one)
    monkeypatch.setattr(guided_recipe.interaction, "confirm", confirm)
    monkeypatch.setattr(
        guided_recipe.interaction, "select_prompt_file", lambda *a, **k: Path("system.txt")
    )
    monkeypatch.setattr(
        guided_recipe.interaction, "select_schema_file", lambda *a, **k: Path("schema.json")
    )
    monkeypatch.setattr(guided_recipe.interaction, "choose_csv_fields", lambda *a, **k: ["title"])
    monkeypatch.setattr(guided_recipe.interaction, "select_many", lambda *a, **k: [])
    monkeypatch.setattr(
        guided_recipe.interaction,
        "input_text",
        lambda message, *a, **k: calls["input_text"].append(message) or (k.get("default") or ""),
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "input_number",
        lambda message, *a, **k: calls["input_number"].append(message) or k["default"],
    )
    monkeypatch.setattr(guided_recipe, "render_recipe_request_review", lambda *a, **k: None)

    request = guided_recipe.collect_recipe_request(_context(tmp_path), "demo", "summary", form=form)
    return request, calls


def test_guided_create_asks_api_format_before_other_generation_questions(
    tmp_path, monkeypatch
) -> None:
    request, calls = _collect(tmp_path, monkeypatch, "gemini")

    messages = [message for message, _ in calls["select_one"]]
    assert messages.index("API format") < messages.index("Thinking level")
    assert request is not None and request.definition.api_format == "gemini"


def test_guided_create_never_prompts_for_seed_or_cache(tmp_path, monkeypatch) -> None:
    _request, calls = _collect(tmp_path, monkeypatch, "gemini")

    prompted = [message for message, _ in calls["select_one"]]
    prompted += calls["confirm"]
    prompted += calls["input_text"]
    prompted += calls["input_number"]
    assert not any("seed" in message.lower() for message in prompted)
    assert not any("cache" in message.lower() for message in prompted)


def test_guided_create_offers_only_controls_the_format_handles(tmp_path, monkeypatch) -> None:
    request, calls = _collect(tmp_path, monkeypatch, "openai-responses")

    offered = {message: choices for message, choices in calls["select_one"]}
    assert "Media resolution" not in offered
    assert "Thinking level" in offered
    # Omission is labeled, not a literal "None" value.
    assert offered["Thinking level"][0] == ("", "Use model default")
    assert request is not None and request.definition.thinking_level is None
    assert request.definition.media_resolution is None


def test_guided_create_offers_ultra_high_media_resolution_on_gemini(
    tmp_path, monkeypatch
) -> None:
    _request, calls = _collect(tmp_path, monkeypatch, "gemini")

    offered = {message: choices for message, choices in calls["select_one"]}
    assert "Media resolution" in offered
    assert "ultra_high" in [value for value, _ in offered["Media resolution"]]
    assert offered["Media resolution"][0] == ("", "Use model default")


def test_guided_create_offers_thinking_on_openai_compatible(tmp_path, monkeypatch) -> None:
    """Contract v2: compatible handles thinking (reasoning_effort), so it is offered."""

    _request, calls = _collect(tmp_path, monkeypatch, "openai-chat")

    offered = {message: choices for message, choices in calls["select_one"]}
    assert "Thinking level" in offered
    assert offered["Thinking level"][0] == ("", "Use model default")
    assert "Media resolution" not in offered


def test_guided_create_uses_the_formats_thinking_suggestions(tmp_path, monkeypatch) -> None:
    """Each format suggests its own effort strings; Gemini keeps its levels, the
    OpenAI formats suggest the reasoning effort strings including none."""

    _request, gemini_calls = _collect(tmp_path, monkeypatch, "gemini")
    _request, openai_calls = _collect(tmp_path, monkeypatch, "openai-responses")
    _request, compatible_calls = _collect(tmp_path, monkeypatch, "openai-chat")

    gemini_offered = [value for value, _ in dict(gemini_calls["select_one"])["Thinking level"]]
    openai_offered = [value for value, _ in dict(openai_calls["select_one"])["Thinking level"]]
    compatible_offered = [
        value for value, _ in dict(compatible_calls["select_one"])["Thinking level"]
    ]
    assert gemini_offered == ["", "minimal", "low", "medium", "high", "__custom_value__"]
    assert openai_offered == compatible_offered
    assert "none" in openai_offered
    assert "xhigh" in openai_offered


def test_guided_create_permits_a_custom_thinking_value(tmp_path, monkeypatch) -> None:
    """Suggestions are not a closed set: the custom entry takes free text."""

    from genmaster.app import recipes
    from genmaster.cli.guided import recipe as guided_recipe

    form = recipes.RecipeFormContext("demo", ["title"], [], None)

    def select_one(message, choices, **kwargs):
        if message == "API format":
            return "openai-responses"
        if message == "Thinking level":
            assert any(choice.value == "__custom_value__" for choice in choices)
            return "__custom_value__"
        default = kwargs.get("default")
        return default if default is not None else choices[0].value

    monkeypatch.setattr(guided_recipe.interaction, "select_one", select_one)
    monkeypatch.setattr(
        guided_recipe.interaction,
        "confirm",
        lambda message, **k: message in {"Customize generation settings?", "Save this recipe?"},
    )
    monkeypatch.setattr(
        guided_recipe.interaction, "select_prompt_file", lambda *a, **k: Path("system.txt")
    )
    monkeypatch.setattr(guided_recipe.interaction, "choose_csv_fields", lambda *a, **k: ["title"])
    monkeypatch.setattr(guided_recipe.interaction, "select_many", lambda *a, **k: [])
    monkeypatch.setattr(
        guided_recipe.interaction,
        "input_text",
        lambda message, *a, **k: (
            "ultra" if message == "Thinking level" else (k.get("default") or "")
        ),
    )
    monkeypatch.setattr(
        guided_recipe.interaction, "input_number", lambda message, *a, **k: k["default"]
    )
    monkeypatch.setattr(guided_recipe, "render_recipe_request_review", lambda *a, **k: None)

    request = guided_recipe.collect_recipe_request(_context(tmp_path), "demo", "summary", form=form)

    assert request is not None
    assert request.definition.thinking_level == "ultra"


def test_guided_create_skips_the_strict_prompt_on_gemini(tmp_path, monkeypatch) -> None:
    _request, calls = _collect(tmp_path, monkeypatch, "gemini", structured=True)

    assert "Request strict schema enforcement?" not in calls["confirm"]


def test_guided_create_asks_strict_when_the_format_handles_it(tmp_path, monkeypatch) -> None:
    _request, calls = _collect(tmp_path, monkeypatch, "openai-responses", structured=True)

    assert "Request strict schema enforcement?" in calls["confirm"]


def test_generation_section_edit_offers_only_handled_controls(monkeypatch) -> None:
    from genmaster.cli.guided import recipe as guided_recipe
    from genmaster.project.models import RecipeGenerationConfig

    captured: list[list[str]] = []
    monkeypatch.setattr(
        guided_recipe,
        "_selected_recipe_fields",
        lambda values: captured.append([value for value, _label in values]) or set(),
    )

    guided_recipe._generation_updates(RecipeGenerationConfig(
        api_key_env="GEMINI_API_KEY",
        api_format="gemini"))
    guided_recipe._generation_updates(
        RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-responses", model="gpt-5.6")
    )
    guided_recipe._generation_updates(
        RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="example-model")
    )

    gemini_fields, openai_fields, compatible_fields = captured
    for fields in (gemini_fields, openai_fields, compatible_fields):
        assert "seed" not in fields
        assert "cache_enabled" not in fields
        assert "cache_ttl_seconds" not in fields
    assert "media_resolution" in gemini_fields
    assert "media_resolution" not in openai_fields
    assert "media_resolution" not in compatible_fields
    assert "thinking_level" in gemini_fields
    assert "thinking_level" in openai_fields
    # Chat handles thinking (reasoning_effort), so it is offered.
    assert "thinking_level" in compatible_fields
    assert "base_url" in openai_fields
    assert "base_url" in gemini_fields
    assert "base_url" in compatible_fields
