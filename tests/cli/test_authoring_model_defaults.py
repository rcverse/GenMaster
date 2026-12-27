"""Model choice follows authoring format changes, without changing frozen work."""

import json

import pytest
from typer.testing import CliRunner

from genmaster.cli.commands.recipe import recipe_app
from genmaster.cli.commands.run import run_app
from genmaster.project.service import load_recipe_config
from tests.cli.test_authoring_contract import _context, _create_args, _one_shot_args, _project


@pytest.mark.parametrize("api_format", ["openai-responses", "openai-chat"])
@pytest.mark.parametrize("route", ["recipe", "one-shot"])
def test_non_default_format_requires_model_before_writes(tmp_path, api_format, route):
    project = _project(tmp_path)
    target = recipe_app if route == "recipe" else run_app
    args = (_create_args(tmp_path, "new") if route == "recipe" else _one_shot_args(tmp_path))
    result = CliRunner().invoke(
        target, [*args, "--api-format", api_format], obj=_context(tmp_path)
    )
    assert result.exit_code == 1, result.stdout
    assert "--model" in json.loads(result.stdout)["data"]["message"]
    assert not (project / "recipes/new").exists()
    assert not (tmp_path / "genmaster/plans").exists()
    assert list((tmp_path / "genmaster/projects").iterdir()) == [project]


def test_format_update_requires_model_and_preserves_frozen_run(tmp_path):
    from genmaster.runs.service import RunCreateRequest, create_run
    from genmaster.runs.storage import RunStorage

    project = _project(tmp_path)
    root = create_run(RunCreateRequest(project, "summary", "production", "original", None))
    store = RunStorage(root)
    frozen = store.recipe_config_file("summary").read_bytes()
    recipe_file = project / "recipes/summary/recipe.yaml"
    original = recipe_file.read_bytes()
    result = CliRunner().invoke(
        recipe_app, ["update", "demo", "summary", "--api-format", "openai-responses"],
        obj=_context(tmp_path),
    )
    assert result.exit_code == 1, result.stdout
    assert "--model" in json.loads(result.stdout)["data"]["message"]
    assert recipe_file.read_bytes() == original
    result = CliRunner().invoke(
        recipe_app,
        [
            "update", "demo", "summary", "--api-format", "openai-responses",
            "--model", "operator-model", "--api-key-env", "OPENAI_API_KEY",
        ],
        obj=_context(tmp_path),
    )
    assert result.exit_code == 0, result.stdout
    assert load_recipe_config(project, "summary").generation.model == "operator-model"
    assert store.recipe_config_file("summary").read_bytes() == frozen
    assert not store.snapshot().attempts


@pytest.mark.parametrize("api_format", ["gemini", "openai-responses", "openai-chat"])
@pytest.mark.parametrize("route", ["recipe", "one-shot"])
def test_explicit_model_is_preserved(tmp_path, api_format, route):
    project = _project(tmp_path)
    target = recipe_app if route == "recipe" else run_app
    args = (_create_args(tmp_path, "new") if route == "recipe" else _one_shot_args(tmp_path))
    result = CliRunner().invoke(
        target, [*args, "--api-format", api_format, "--model", "operator-model"],
        obj=_context(tmp_path),
    )
    assert result.exit_code == 0, result.stdout
    if route == "recipe":
        assert load_recipe_config(project, "new").generation.model == "operator-model"
        # Repeating the same format does not need another model choice.
        edited = CliRunner().invoke(
            recipe_app, ["update", "demo", "new", "--api-format", api_format, "--concurrency", "2"],
            obj=_context(tmp_path),
        )
        assert edited.exit_code == 0, edited.stdout
        assert load_recipe_config(project, "new").generation.model == "operator-model"
    else:
        plan = json.loads(result.stdout.splitlines()[0])["data"]
        assert plan["generation"]["model"] == "operator-model"


def test_omitted_model_keeps_the_default_gemini_pair(tmp_path):
    project = _project(tmp_path)
    created = CliRunner().invoke(
        recipe_app, _create_args(tmp_path, "new"), obj=_context(tmp_path)
    )
    assert created.exit_code == 0, created.stdout
    generation = load_recipe_config(project, "new").generation
    preview = CliRunner().invoke(run_app, _one_shot_args(tmp_path), obj=_context(tmp_path))
    assert preview.exit_code == 0, preview.stdout
    plan = json.loads(preview.stdout.splitlines()[0])["data"]
    assert plan["generation"]["api_format"] == generation.api_format == "gemini"
    assert plan["generation"]["model"] == generation.model == "gemini-3.8-flash"


def test_guided_format_edit_collects_model_even_when_only_format_selected(tmp_path, monkeypatch):
    from genmaster.cli.guided import recipe

    project = _project(tmp_path)
    monkeypatch.setattr(recipe, "_selected_recipe_fields", lambda fields: {"api_format"})
    monkeypatch.setattr(recipe.interaction, "select_one", lambda label, *args, **kwargs:
                        "generation" if label == "Which part do you want to change?"
                        else "openai-responses")
    monkeypatch.setattr(recipe.interaction, "confirm", lambda *args, **kwargs: True)
    monkeypatch.setattr(recipe, "render_result", lambda *args, **kwargs: None)
    prompts = []

    def input_text(label, **kwargs):
        prompts.append((label, kwargs.get("default")))
        if label == "Model":
            return "operator-model"
        return kwargs.get("default", "")

    monkeypatch.setattr(recipe.interaction, "input_text", input_text)
    recipe.configure_recipe(_context(tmp_path), "demo", "summary")
    saved = load_recipe_config(project, "summary").generation
    assert saved.api_format == "openai-responses" and saved.model == "operator-model"
    assert ("Model", "") in prompts
    assert ("API key variable for openai-responses", "GEMINI_API_KEY") in prompts


@pytest.mark.usefixtures("any_file_will_do")
def test_guided_creation_does_not_offer_gemini_model_on_openai(tmp_path, monkeypatch):
    from genmaster.app import recipes
    from genmaster.cli.guided import recipe

    def select_one(label, choices, **kwargs):
        if label == "API format":
            return "openai-responses"
        return kwargs.get("default") or choices[0].value

    prompts = []

    def input_text(label, **kwargs):
        if label == "Model":
            prompts.append(kwargs.get("default"))
            return "operator-model"
        return kwargs.get("default") or ""

    monkeypatch.setattr(recipe.interaction, "select_one", select_one)
    monkeypatch.setattr(recipe.interaction, "confirm", lambda label, **kwargs:
                        label in {"Customize generation settings?", "Save this recipe?"})
    monkeypatch.setattr(recipe.interaction, "select_prompt_file", lambda *args, **kwargs:
                        tmp_path / "prompt.txt")
    monkeypatch.setattr(recipe.interaction, "choose_csv_fields", lambda *args, **kwargs: ["title"])
    monkeypatch.setattr(recipe.interaction, "select_many", lambda *args, **kwargs: [])
    monkeypatch.setattr(recipe.interaction, "input_text", input_text)
    monkeypatch.setattr(recipe.interaction, "input_number",
                        lambda *args, **kwargs: kwargs["default"])
    monkeypatch.setattr(recipe, "render_recipe_request_review", lambda *args: None)
    request = recipe.collect_recipe_request(
        _context(tmp_path), "demo", "new",
        form=recipes.RecipeFormContext("demo", ["title"], [], None),
    )
    assert prompts == [""]
    assert request is not None and request.definition.model == "operator-model"
