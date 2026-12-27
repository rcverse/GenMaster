"""Format changes require intentional endpoint and credential-source choices."""

import json

import pytest
from typer.testing import CliRunner

from genmaster.cli.commands.recipe import recipe_app
from genmaster.project.service import (
    RecipeUpsertRequest,
    create_or_update_recipe,
    load_recipe_config,
)
from genmaster.runs.service import RunCreateRequest, create_run
from genmaster.runs.storage import RunStorage
from tests.cli.test_authoring_contract import _context, _project

URL = "https://vendor.example.test/v1"
KEY_VAR = "REVIEW_DUMMY_KEY"


@pytest.fixture
def configured(tmp_path):
    project = _project(tmp_path)
    result = CliRunner().invoke(recipe_app, [
        "update", "demo", "summary", "--api-format", "openai-chat",
        "--model", "vendor-model", "--base-url", URL, "--api-key-env", KEY_VAR,
    ], obj=_context(tmp_path))
    assert result.exit_code == 0, result.stdout
    return project


def _assets(project):
    return {p.name: p.read_bytes() for p in (project / "recipes/summary").iterdir() if p.is_file()}


@pytest.mark.parametrize("flags,missing", [
    ([], ["--base-url", "--clear-base-url", "--api-key-env"]),
    (["--clear-base-url"], ["--api-key-env"]),
    (["--api-key-env", "KEY"], ["--base-url", "--clear-base-url"]),
])
def test_atomic_switch_refuses_omitted_routing_choices_before_asset_writes(
    tmp_path, configured, flags, missing
):
    before = _assets(configured)
    prompt = tmp_path / "replacement.txt"
    prompt.write_text("New prompt must not be copied on refusal.")
    result = CliRunner().invoke(recipe_app, [
        "update", "demo", "summary", "--api-format", "gemini", "--model", "gemini-test",
        "--prompt-instructions", str(prompt), *flags,
    ], obj=_context(tmp_path))
    assert result.exit_code == 1, result.stdout
    message = json.loads(result.stdout)["data"]["message"]
    assert all(flag in message for flag in missing)
    assert _assets(configured) == before


def test_project_service_also_requires_explicit_routing_choices(tmp_path, configured):
    before = _assets(configured)
    with pytest.raises(ValueError, match="--base-url"):
        create_or_update_recipe(configured, RecipeUpsertRequest(
            recipe_name="summary", prompt_mode="default",
            prompt_paths=[tmp_path / "external/system.txt"], selected_fields=["title"],
            api_format="gemini", model="gemini-test",
            api_key_env="GEMINI_API_KEY",
        ))
    assert _assets(configured) == before


@pytest.mark.parametrize("action", ["keep", "replace", "clear"])
def test_atomic_explicit_routing_choices_reach_client_without_changing_frozen_run(
    tmp_path, configured, monkeypatch, action
):
    from google import genai

    from genmaster.providers.gemini import DEFAULT_BASE_URL, GeminiConnector
    from genmaster.providers.registry import build_provider_connector

    root = create_run(RunCreateRequest(configured, "summary", "production", "original", None))
    frozen = RunStorage(root).recipe_config_file("summary").read_bytes()
    url, key_var = (URL, KEY_VAR) if action == "keep" else (
        ("https://proxy.example.test", "NEW_DUMMY_KEY") if action == "replace" else (None, KEY_VAR)
    )
    flags = (["--base-url", url, "--api-key-env", key_var] if url is not None else
             ["--clear-base-url", "--api-key-env", key_var])
    result = CliRunner().invoke(recipe_app, [
        "update", "demo", "summary", "--api-format", "gemini", "--model", "gemini-test", *flags,
    ], obj=_context(tmp_path))
    assert result.exit_code == 0, result.stdout
    saved = load_recipe_config(configured, "summary").generation
    assert saved.base_url == url and saved.api_key_env == key_var
    assert RunStorage(root).recipe_config_file("summary").read_bytes() == frozen
    assert not RunStorage(root).snapshot().attempts
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-default-key")
    monkeypatch.setenv(KEY_VAR, "dummy-old-key")
    monkeypatch.setenv("NEW_DUMMY_KEY", "dummy-new-key")
    captured = []
    sentinel = object()

    def client(**kwargs):
        captured.append(kwargs)
        return sentinel

    monkeypatch.setattr(genai, "Client", client)
    connector = build_provider_connector(saved, env_path=configured / ".env")
    assert isinstance(connector, GeminiConnector)
    assert connector.client is sentinel
    assert captured[0]["http_options"].base_url == (url or DEFAULT_BASE_URL)
    assert captured[0]["api_key"] == {
        "keep": "dummy-old-key", "replace": "dummy-new-key", "clear": "dummy-old-key"
    }[action]


def test_same_format_model_edit_preserves_route_without_reconfirmation(tmp_path, configured):
    result = CliRunner().invoke(recipe_app, [
        "update", "demo", "summary", "--api-format", "openai-chat", "--model", "new-model",
    ], obj=_context(tmp_path))
    assert result.exit_code == 0, result.stdout
    saved = load_recipe_config(configured, "summary").generation
    assert (saved.model, saved.base_url, saved.api_key_env) == ("new-model", URL, KEY_VAR)


@pytest.mark.parametrize("action", ["keep", "change", "clear", "cancel"])
def test_guided_format_switch_collects_each_existing_routing_choice(
    tmp_path, configured, monkeypatch, action
):
    import typer

    from genmaster.cli.guided import recipe

    before = _assets(configured)
    prompted = []
    monkeypatch.setattr(recipe, "_selected_recipe_fields", lambda fields: {"api_format"})
    monkeypatch.setattr(recipe, "render_result", lambda *args, **kwargs: None)
    monkeypatch.setattr(recipe.interaction, "confirm", lambda *args, **kwargs: True)

    def select(label, *args, **kwargs):
        if label == "Which part do you want to change?":
            return "generation"
        if label == "API format":
            return "gemini"
        prompted.append(label)
        if action == "cancel":
            raise typer.Exit()
        if action == "clear" and label.startswith("API key variable"):
            # The key variable has no Clear: a recipe always names one.
            return "keep"
        return action

    def text(label, **kwargs):
        return ("gemini-test" if label == "Model" else
                "https://proxy.example.test" if label.startswith("Base URL") else "NEW_DUMMY_KEY")

    monkeypatch.setattr(recipe.interaction, "select_one", select)
    monkeypatch.setattr(recipe.interaction, "input_text", text)
    if action == "cancel":
        with pytest.raises(typer.Exit):
            recipe.configure_recipe(_context(tmp_path), "demo", "summary")
        assert _assets(configured) == before
        return
    recipe.configure_recipe(_context(tmp_path), "demo", "summary")
    assert set(prompted) == {
        "Base URL for gemini: keep, change or clear it?",
        "API key variable for gemini: keep or change it?",
    }
    saved = load_recipe_config(configured, "summary").generation
    assert saved.api_format == "gemini"
    expected = {"keep": (URL, KEY_VAR), "change": ("https://proxy.example.test", "NEW_DUMMY_KEY"),
                "clear": (None, KEY_VAR)}
    assert (saved.base_url, saved.api_key_env) == expected[action]


def test_switch_to_openai_responses_keeps_explicit_endpoint_contract(tmp_path, configured):
    args = [
        "update", "demo", "summary", "--api-format", "openai-responses",
        "--model", "openai-test", "--api-key-env", KEY_VAR, "--base-url", URL,
    ]
    allowed = CliRunner().invoke(recipe_app, args, obj=_context(tmp_path))

    assert allowed.exit_code == 0, allowed.stdout
    saved = load_recipe_config(configured, "summary").generation
    assert saved.api_format == "openai-responses"
    assert saved.base_url == URL and saved.api_key_env == KEY_VAR
