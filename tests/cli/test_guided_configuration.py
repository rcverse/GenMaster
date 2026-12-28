from __future__ import annotations

from io import StringIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from rich.console import Console

from genmaster.app.recipes import RecipeDefinition
from genmaster.cli.context import InvocationContext, OutputFormat


def test_project_configure_help_describes_the_named_key_variable() -> None:
    from typer.testing import CliRunner

    from genmaster.cli.app import app

    result = CliRunner().invoke(app, ["project", "configure", "--help"])
    assert result.exit_code == 0, result.stdout
    help_text = " ".join(result.stdout.split())
    assert "API-key variable named by its recipe" in help_text
    assert "else GEMINI_API_KEY" not in help_text


def test_logging_choices_are_all_saveable(tmp_path, monkeypatch) -> None:
    from types import SimpleNamespace

    from genmaster.cli.guided import configure
    from genmaster.project.models import LoggingConfig
    from genmaster.project.service import _validate_log_level

    monkeypatch.setattr(configure, "_fields", lambda choices: {"console_level", "file_level"})

    def choose(label, current, levels):
        for level in levels:
            assert _validate_log_level(level, label=label) == level
        return current

    monkeypatch.setattr(configure, "_known", choose)
    configure._project_logging(
        SimpleNamespace(workspace_root=tmp_path),
        SimpleNamespace(project_name="demo", config=SimpleNamespace(logging=LoggingConfig())),
    )



def _context(tmp_path: Path) -> InvocationContext:
    return InvocationContext(tmp_path / "genmaster", OutputFormat.HUMAN, False)


def test_project_logging_prompts_only_selected_fields(tmp_path, monkeypatch) -> None:
    from genmaster.app import projects
    from genmaster.cli.guided import configure
    from genmaster.project.models import ProjectConfig, ProjectSection

    view = projects.ProjectView(
        "demo",
        tmp_path / "genmaster/projects/demo",
        ProjectConfig(project=ProjectSection(name="demo")),
        [],
        [],
        [],
        [],
    )
    monkeypatch.setattr(configure, "_fields", lambda values: {"console_level"})
    monkeypatch.setattr(configure, "_known", lambda *args: "WARNING")
    monkeypatch.setattr(
        configure.interaction,
        "input_text",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("text prompted")),
    )

    request, _changes = configure._project_logging(_context(tmp_path), view)

    assert request.console_level == "WARNING"
    assert request.file_level is projects.UNSET
    assert request.file_path is projects.UNSET


def test_project_defaults_can_clear_without_touching_siblings(tmp_path, monkeypatch) -> None:
    from genmaster.app import projects, recipes
    from genmaster.cli.guided import configure
    from genmaster.project.models import ProjectConfig, ProjectSection

    view = projects.ProjectView(
        "demo",
        tmp_path / "genmaster/projects/demo",
        ProjectConfig(project=ProjectSection(name="demo", default_recipe="summary")),
        ["summary"],
        [],
        [],
        [],
    )
    form = recipes.RecipeFormContext("demo", ["title"], [], None)
    monkeypatch.setattr(configure, "_fields", lambda values: {"default_recipe"})
    monkeypatch.setattr(configure, "_optional_known", lambda *args: None)

    request, _changes = configure._project_defaults(_context(tmp_path), view, form)

    assert request.default_recipe is None
    assert request.default_sample_set is projects.UNSET
    assert request.recipe_field is projects.UNSET


def test_project_export_uses_known_source_columns(tmp_path, monkeypatch) -> None:
    from genmaster.app import projects, recipes
    from genmaster.cli.guided import configure
    from genmaster.project.models import ProjectConfig, ProjectSection

    view = projects.ProjectView(
        "demo",
        tmp_path / "genmaster/projects/demo",
        ProjectConfig(project=ProjectSection(name="demo")),
        [],
        [],
        [],
        [],
    )
    form = recipes.RecipeFormContext("demo", ["title", "body"], [], None)
    monkeypatch.setattr(configure, "_fields", lambda values: {"source_columns"})
    monkeypatch.setattr(configure.interaction, "select_many", lambda *args, **kwargs: ["title"])
    monkeypatch.setattr(
        configure.interaction,
        "input_text",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("text prompted")),
    )

    request, _changes = configure._project_export(_context(tmp_path), view, form)

    assert request.source_columns == ["title"]
    assert request.generated_columns is projects.UNSET


def test_recipe_schema_preserves_unselected_fields(tmp_path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.cli.guided import recipe as guided_recipe
    from genmaster.project.models import (
        RecipeConfig,
        RecipeInputConfig,
        RecipePromptConfig,
        RecipeSection,
    )

    view = recipes.RecipeView(
        "demo",
        "summary",
        tmp_path / "genmaster/projects/demo/recipes/summary",
        RecipeConfig(
            recipe=RecipeSection(name="summary"),
            input=RecipeInputConfig(selected_fields=["title"]),
            prompt=RecipePromptConfig(mode="default", system_prompt_file="system.txt"),
        ),
        ["system.txt"],
    )
    form = recipes.RecipeFormContext("demo", ["title"], [], view)
    monkeypatch.setattr(
        guided_recipe, "_selected_recipe_fields", lambda values: {"structured_output"}
    )
    monkeypatch.setattr(guided_recipe, "_boolean", lambda *args: False)

    request, _changes = guided_recipe._recipe_section_request(_context(tmp_path), form, "schema")

    assert request.structured_output is False
    assert request.schema_path is recipes.UNSET
    assert request.strict_schema is recipes.UNSET


def test_recipe_generation_preserves_zero(monkeypatch) -> None:
    from genmaster.cli.guided import recipe as guided_recipe
    from genmaster.project.models import RecipeGenerationConfig

    monkeypatch.setattr(guided_recipe, "_selected_recipe_fields", lambda values: {"retry_count"})
    monkeypatch.setattr(
        guided_recipe.interaction,
        "input_number",
        lambda *args, **kwargs: 0,
    )

    updates, _changes = guided_recipe._generation_updates(RecipeGenerationConfig(
        api_key_env="GEMINI_API_KEY",
        retry_count=2))

    assert updates == {"retry_count": 0}


def test_recipe_generation_api_format_choices_include_openai(monkeypatch) -> None:
    from genmaster.cli.guided import recipe as guided_recipe
    from genmaster.project.models import RecipeGenerationConfig

    monkeypatch.setattr(guided_recipe, "_selected_recipe_fields", lambda values: {"api_format"})
    offered: list[list[str]] = []

    def select_one(message, choices, **kwargs):
        offered.append([choice.value for choice in choices])
        if message == "API format":
            return "openai-responses"
        return "keep"

    monkeypatch.setattr(guided_recipe.interaction, "select_one", select_one)
    monkeypatch.setattr(guided_recipe.interaction, "input_text", lambda *a, **k: "example-model")

    updates, _changes = guided_recipe._generation_updates(RecipeGenerationConfig(
        api_key_env="GEMINI_API_KEY",
        ))

    assert offered[0] == ["gemini", "openai-responses", "openai-chat"]
    assert updates == {"api_format": "openai-responses", "model": "example-model",
                       "api_key_env": "GEMINI_API_KEY"}


@pytest.mark.usefixtures("any_file_will_do")
def test_collect_recipe_request_offers_openai_api_format(tmp_path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.cli.guided import recipe as guided_recipe

    form = recipes.RecipeFormContext("demo", ["title"], [], None)
    offered: dict[str, list[str]] = {}

    def select_one(message, choices, **kwargs):
        offered[message] = [choice.value for choice in choices]
        return kwargs.get("default") or offered[message][0]

    def confirm(message, **kwargs):
        return message in {"Customize generation settings?", "Save this recipe?"}

    monkeypatch.setattr(guided_recipe.interaction, "select_one", select_one)
    monkeypatch.setattr(guided_recipe.interaction, "confirm", confirm)
    monkeypatch.setattr(
        guided_recipe.interaction, "select_prompt_file", lambda *args, **kwargs: Path("system.txt")
    )
    monkeypatch.setattr(
        guided_recipe.interaction, "choose_csv_fields", lambda *args, **kwargs: ["title"]
    )
    monkeypatch.setattr(guided_recipe.interaction, "select_many", lambda *args, **kwargs: [])
    monkeypatch.setattr(
        guided_recipe.interaction, "input_text", lambda *args, **kwargs: kwargs.get("default") or ""
    )
    monkeypatch.setattr(
        guided_recipe.interaction, "input_number", lambda *args, **kwargs: kwargs["default"]
    )
    monkeypatch.setattr(guided_recipe, "render_recipe_request_review", lambda *args: None)

    request = guided_recipe.collect_recipe_request(_context(tmp_path), "demo", "summary", form=form)

    assert request is not None
    assert offered["API format"] == ["gemini", "openai-responses", "openai-chat"]


def test_optional_generation_number_uses_numeric_control(monkeypatch) -> None:
    from genmaster.cli.guided import recipe as guided_recipe

    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *args, **kwargs: "change")
    monkeypatch.setattr(guided_recipe.interaction, "input_number", lambda *args, **kwargs: 512)

    assert guided_recipe._prompt_optional_number("Max output tokens", None, minimum=1) == 512


def test_recipe_prompt_prompts_only_selected_fields(tmp_path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.cli.guided import recipe as guided_recipe
    from genmaster.project.models import (
        RecipeConfig,
        RecipeInputConfig,
        RecipePromptConfig,
        RecipeSection,
    )

    view = recipes.RecipeView(
        "demo",
        "summary",
        tmp_path / "genmaster/projects/demo/recipes/summary",
        RecipeConfig(
            recipe=RecipeSection(name="summary"),
            input=RecipeInputConfig(selected_fields=["title"]),
            prompt=RecipePromptConfig(mode="default", system_prompt_file="system.txt"),
        ),
        ["system.txt"],
    )
    form = recipes.RecipeFormContext("demo", ["title", "body"], [], view)
    monkeypatch.setattr(
        guided_recipe, "_selected_recipe_fields", lambda values: {"selected_fields"}
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "choose_csv_fields",
        lambda *args, **kwargs: ["body"],
    )

    request, _changes = guided_recipe._recipe_section_request(_context(tmp_path), form, "prompt")

    assert request.selected_fields == ["body"]
    assert request.prompt_mode is recipes.UNSET
    assert request.prompt_paths is recipes.UNSET


def test_api_key_cancellation_does_not_mutate(tmp_path, monkeypatch) -> None:
    from genmaster.app import projects
    from genmaster.cli.guided import configure
    from genmaster.project.models import ProjectConfig, ProjectSection

    view = projects.ProjectView(
        "demo",
        tmp_path / "genmaster/projects/demo",
        ProjectConfig(project=ProjectSection(name="demo", default_recipe="summary")),
        ["summary"],
        [],
        [],
        [],
    )
    status = projects.ApiKeyStatus(
        "GEMINI_API_KEY", False, None, None, tmp_path / "genmaster/projects/demo/.env"
    )
    monkeypatch.setattr(configure.projects, "load_api_key_status", lambda *args: status)
    monkeypatch.setattr(configure.interaction, "select_one", lambda *args, **kwargs: "store")
    monkeypatch.setattr(configure.interaction, "input_secret", lambda *args, **kwargs: "secret")
    monkeypatch.setattr(configure.interaction, "approve", lambda *args, **kwargs: False)
    monkeypatch.setattr(
        configure.projects,
        "store_project_api_key",
        lambda *args: (_ for _ in ()).throw(AssertionError("key stored")),
    )

    configure._configure_api_key(_context(tmp_path), view)


def test_recipe_configure_creates_missing_recipe(tmp_path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.app.errors import RECIPE_NOT_FOUND, AppError
    from genmaster.cli.guided import recipe as guided_recipe

    context = _context(tmp_path)
    form = recipes.RecipeFormContext("demo", ["title"], [], None)
    calls = iter([AppError(RECIPE_NOT_FOUND, "missing"), form])

    def load(*_args):
        value = next(calls)
        if isinstance(value, AppError):
            raise value
        return value

    request = recipes.CreateRecipeRequest(
        workspace_root=context.workspace_root,
        project_name="demo",
        recipe_name="summary",
        definition=RecipeDefinition(
                       api_key_env="GEMINI_API_KEY",
            prompt_mode="default",
            prompt_paths=[Path("system.txt")],
            selected_fields=["title"],
            attachment_path_fields=[],
        ),
    )
    created: list[recipes.CreateRecipeRequest] = []
    saved = SimpleNamespace(recipe_name="summary", project_name="demo")
    monkeypatch.setattr(guided_recipe.recipes, "load_recipe_form_context", load)
    monkeypatch.setattr(guided_recipe, "collect_recipe_request", lambda *args, **kwargs: request)
    monkeypatch.setattr(
        guided_recipe.recipes,
        "create_recipe",
        lambda value: created.append(value) or saved,
    )
    monkeypatch.setattr(guided_recipe, "render_result", lambda *args, **kwargs: None)

    guided_recipe.configure_recipe(context, "demo", "summary")

    assert created == [request]


def test_recipe_configure_updates_existing_recipe(tmp_path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.cli.guided import recipe as guided_recipe
    from genmaster.project.models import (
        RecipeConfig,
        RecipeInputConfig,
        RecipePromptConfig,
        RecipeSection,
    )

    context = _context(tmp_path)
    view = recipes.RecipeView(
        "demo",
        "summary",
        tmp_path / "genmaster/projects/demo/recipes/summary",
        RecipeConfig(
            recipe=RecipeSection(name="summary"),
            input=RecipeInputConfig(selected_fields=["title"]),
            prompt=RecipePromptConfig(mode="default", system_prompt_file="system.txt"),
        ),
        ["system.txt"],
    )
    form = recipes.RecipeFormContext("demo", ["title"], [], view)
    request = recipes.UpdateRecipeRequest(
        context.workspace_root, "demo", "summary", retry_count=0
    )
    updated: list[recipes.UpdateRecipeRequest] = []
    monkeypatch.setattr(guided_recipe.recipes, "load_recipe_form_context", lambda *args: form)
    monkeypatch.setattr(guided_recipe, "render_result", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        guided_recipe.interaction,
        "select_one",
        lambda *args, **kwargs: "generation",
    )
    monkeypatch.setattr(
        guided_recipe,
        "_recipe_section_request",
        lambda *args: (request, {"Retry count": (2, 0)}),
    )
    monkeypatch.setattr(guided_recipe.interaction, "confirm", lambda *args, **kwargs: True)
    monkeypatch.setattr(
        guided_recipe.recipes,
        "update_recipe",
        lambda value: updated.append(value) or view,
    )

    guided_recipe.configure_recipe(context, "demo", "summary")

    assert updated == [request]


@pytest.mark.parametrize("width", [80, 120])
def test_configuration_review_capture_keeps_facts_at_width(monkeypatch, width: int) -> None:
    from genmaster.cli import colours, page
    from genmaster.cli.views import render_changes

    stream = StringIO()
    monkeypatch.setattr(
        page, "_console",
        Console(file=stream, width=width, color_system=None, theme=colours.BASIC),
    )
    render_changes({"Model": ("old-model", "new-model")}, kind="Model")

    output = stream.getvalue()
    assert "old-model → new-model" in output
    assert max(map(len, output.splitlines())) <= width


def test_guided_section_edit_keeps_a_yaml_authored_options_field(tmp_path, monkeypatch) -> None:
    """The guided editor names only the fields it changes, so a hand-edited YAML value
    must survive an unrelated section save."""

    from genmaster.app.projects import CreateProjectRequest, create_project
    from genmaster.app.recipes import CreateRecipeRequest, create_recipe
    from genmaster.cli.guided import recipe as guided_recipe
    from genmaster.project.service import load_recipe_config

    workspace = tmp_path / "genmaster"
    source = tmp_path / "external/source.csv"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("title,body,request_options\nA,One,\n", encoding="utf-8")
    prompt = tmp_path / "external/system.txt"
    prompt.write_text("Summarize.", encoding="utf-8")
    create_project(CreateProjectRequest(workspace, "demo", data_path=source))
    create_recipe(
        CreateRecipeRequest(
            workspace_root=workspace,
            project_name="demo",
            recipe_name="summary",
            definition=RecipeDefinition(
                           api_key_env="GEMINI_API_KEY",
                api_format="openai-chat",
                model="example-model",
                provider_options_field="request_options",
                prompt_mode="default",
                prompt_paths=[prompt],
                selected_fields=["title"],
                attachment_path_fields=[],
            ),
        )
    )

    context = _context(tmp_path)
    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "generation")
    monkeypatch.setattr(
        guided_recipe, "_selected_recipe_fields", lambda values: {"retry_count"}
    )
    monkeypatch.setattr(
        guided_recipe.interaction, "input_number", lambda *a, **k: 3
    )
    monkeypatch.setattr(guided_recipe.interaction, "confirm", lambda *a, **k: True)
    monkeypatch.setattr(guided_recipe, "render_result", lambda *a, **k: None)

    guided_recipe.configure_recipe(context, "demo", "summary")

    saved = load_recipe_config(workspace / "projects/demo", "summary")
    assert saved.input.provider_options_field == "request_options"
    assert saved.generation.api_format == "openai-chat"
    assert saved.generation.retry_count == 3


def _options_workspace(tmp_path: Path, *, provider_options_field: str | None = None) -> Path:
    from genmaster.app.projects import CreateProjectRequest, create_project
    from genmaster.app.recipes import CreateRecipeRequest, create_recipe

    source = tmp_path / "external/source.csv"
    source.parent.mkdir(parents=True, exist_ok=True)
    source.write_text("title,body,request_options\nA,One,\n", encoding="utf-8")
    prompt = tmp_path / "external/system.txt"
    prompt.write_text("Summarize.", encoding="utf-8")
    workspace = tmp_path / "genmaster"
    create_project(CreateProjectRequest(workspace, "demo", data_path=source))
    create_recipe(
        CreateRecipeRequest(
            workspace_root=workspace,
            project_name="demo",
            recipe_name="summary",
            definition=RecipeDefinition(
                           api_key_env="GEMINI_API_KEY",
                api_format="openai-chat",
                model="example-model",
                provider_options_field=provider_options_field,
                prompt_mode="default",
                prompt_paths=[prompt],
                selected_fields=["title"],
                attachment_path_fields=[],
            ),
        )
    )
    return workspace


@pytest.mark.usefixtures("any_file_will_do")
def test_guided_create_offers_the_options_column_with_a_none_choice(
    tmp_path, monkeypatch
) -> None:
    from genmaster.app import recipes
    from genmaster.cli.guided import recipe as guided_recipe

    form = recipes.RecipeFormContext("demo", ["title", "request_options"], [], None)
    offered: dict[str, list[tuple[str, str]]] = {}

    def select_one(message, choices, **kwargs):
        offered[message] = [(choice.value, choice.label) for choice in choices]
        if message == "Extra settings column":
            return "request_options"
        if message == "API format":
            return "openai-chat"
        return kwargs.get("default") or choices[0].value

    def confirm(message, **kwargs):
        return message in {"Customize generation settings?", "Save this recipe?"}

    monkeypatch.setattr(guided_recipe.interaction, "select_one", select_one)
    monkeypatch.setattr(guided_recipe.interaction, "confirm", confirm)
    monkeypatch.setattr(
        guided_recipe.interaction, "select_prompt_file", lambda *a, **k: Path("system.txt")
    )
    monkeypatch.setattr(
        guided_recipe.interaction, "choose_csv_fields", lambda *a, **k: ["title"]
    )
    monkeypatch.setattr(guided_recipe.interaction, "select_many", lambda *a, **k: [])
    monkeypatch.setattr(
        guided_recipe.interaction, "input_text", lambda *a, **k: k.get("default") or ""
    )
    monkeypatch.setattr(
        guided_recipe.interaction, "input_number", lambda *a, **k: k["default"]
    )
    monkeypatch.setattr(guided_recipe, "render_recipe_request_review", lambda *a, **k: None)

    request = guided_recipe.collect_recipe_request(
        _context(tmp_path), "demo", "summary", form=form
    )

    assert request is not None
    assert offered["Extra settings column"] == [
        ("", "None"),
        ("title", "title"),
        ("request_options", "request_options"),
    ]
    assert request.definition.provider_options_field == "request_options"


def test_guided_edit_selects_and_clears_the_options_column(tmp_path, monkeypatch) -> None:
    from genmaster.cli.guided import recipe as guided_recipe
    from genmaster.project.service import load_recipe_config

    workspace = _options_workspace(tmp_path)
    answers = {
        "Which part do you want to change?": "prompt",
        "Extra settings column": "request_options",
    }
    defaults: list[object] = []

    def select_one(message, choices, **kwargs):
        if message == "Extra settings column":
            defaults.append(kwargs.get("default"))
        return answers[message]

    monkeypatch.setattr(guided_recipe.interaction, "select_one", select_one)
    monkeypatch.setattr(
        guided_recipe,
        "_selected_recipe_fields",
        lambda values: {"provider_options_field"},
    )
    monkeypatch.setattr(guided_recipe.interaction, "confirm", lambda *a, **k: True)
    monkeypatch.setattr(guided_recipe, "render_result", lambda *a, **k: None)

    guided_recipe.configure_recipe(_context(tmp_path), "demo", "summary")

    recipe_root = workspace / "projects/demo"
    assert (
        load_recipe_config(recipe_root, "summary").input.provider_options_field
        == "request_options"
    )

    answers["Extra settings column"] = ""
    guided_recipe.configure_recipe(_context(tmp_path), "demo", "summary")

    # The saved column is preselected in both edits, so "none" is a deliberate choice.
    assert defaults == ["", "request_options"]
    assert load_recipe_config(recipe_root, "summary").input.provider_options_field is None


def test_guided_edit_cancellation_keeps_the_options_column(tmp_path, monkeypatch) -> None:
    from genmaster.cli.guided import recipe as guided_recipe
    from genmaster.project.service import load_recipe_config

    workspace = _options_workspace(tmp_path, provider_options_field="request_options")
    answers = {"Which part do you want to change?": "prompt", "Extra settings column": ""}
    monkeypatch.setattr(
        guided_recipe.interaction, "select_one", lambda message, *a, **k: answers[message]
    )
    monkeypatch.setattr(
        guided_recipe,
        "_selected_recipe_fields",
        lambda values: {"provider_options_field"},
    )
    monkeypatch.setattr(guided_recipe.interaction, "confirm", lambda *a, **k: False)
    monkeypatch.setattr(guided_recipe, "render_result", lambda *a, **k: None)

    guided_recipe.configure_recipe(_context(tmp_path), "demo", "summary")

    assert (
        load_recipe_config(workspace / "projects/demo", "summary").input.provider_options_field
        == "request_options"
    )


def _project_view(tmp_path: Path, *, config=None, recipes=None, sample_sets=None):
    from genmaster.app import projects
    from genmaster.project.models import ProjectConfig, ProjectSection

    return projects.ProjectView(
        "demo",
        tmp_path / "genmaster/projects/demo",
        config or ProjectConfig(project=ProjectSection(name="demo")),
        recipes or [],
        sample_sets or [],
        [],
        [],
    )


def test_configure_project_saves_a_logging_change(tmp_path, monkeypatch) -> None:
    from genmaster.app import projects
    from genmaster.cli.guided import configure

    saved: list[projects.UpdateProjectRequest] = []
    monkeypatch.setattr(configure.projects, "show_project", lambda *args: _project_view(tmp_path))
    monkeypatch.setattr(configure.recipes, "load_recipe_form_context", lambda *args: None)
    monkeypatch.setattr(configure.interaction, "select_many", lambda *a, **k: ["file_path"])
    monkeypatch.setattr(
        configure.interaction, "input_text", lambda *a, **k: "logs/custom.log"
    )
    monkeypatch.setattr(configure.interaction, "confirm", lambda *a, **k: True)
    monkeypatch.setattr(configure, "render_result", lambda *a, **k: None)
    monkeypatch.setattr(
        configure.projects, "update_project", lambda request: saved.append(request) or object()
    )

    configure.configure_project(_context(tmp_path), "demo", section="logging")

    assert len(saved) == 1
    assert saved[0].file_path == "logs/custom.log"
    assert saved[0].console_level is projects.UNSET


def test_configure_project_declined_save_writes_nothing(tmp_path, monkeypatch) -> None:
    from genmaster.cli.guided import configure

    monkeypatch.setattr(configure.projects, "show_project", lambda *args: _project_view(tmp_path))
    monkeypatch.setattr(configure.recipes, "load_recipe_form_context", lambda *args: None)
    monkeypatch.setattr(configure.interaction, "select_many", lambda *a, **k: ["file_path"])
    monkeypatch.setattr(
        configure.interaction, "input_text", lambda *a, **k: "logs/custom.log"
    )
    monkeypatch.setattr(configure.interaction, "confirm", lambda *a, **k: False)
    monkeypatch.setattr(configure, "render_result", lambda *a, **k: None)
    monkeypatch.setattr(
        configure.projects, "update_project", lambda *a: pytest.fail("saved after decline")
    )

    configure.configure_project(_context(tmp_path), "demo", section="logging")


def test_configure_project_without_selected_fields_noops(tmp_path, monkeypatch) -> None:
    from genmaster.cli.guided import configure

    monkeypatch.setattr(configure.projects, "show_project", lambda *args: _project_view(tmp_path))
    monkeypatch.setattr(configure.recipes, "load_recipe_form_context", lambda *args: None)
    monkeypatch.setattr(configure.interaction, "select_many", lambda *a, **k: [])
    monkeypatch.setattr(
        configure.projects, "update_project", lambda *a: pytest.fail("saved without changes")
    )

    configure.configure_project(_context(tmp_path), "demo", section="logging")


def test_project_defaults_updates_sample_set_and_recipe_column(tmp_path, monkeypatch) -> None:
    from genmaster.app import projects, recipes
    from genmaster.cli.guided import configure

    view = _project_view(tmp_path, recipes=["summary"], sample_sets=["smoke"])
    form = recipes.RecipeFormContext("demo", ["title", "request_options"], [], None)
    monkeypatch.setattr(
        configure, "_fields", lambda values: {"default_sample_set", "recipe_field"}
    )
    answers = {
        "Default sample set: keep, change or clear it?": "change",
        "Default sample set": "smoke",
        "Recipe column: keep, change or clear it?": "change",
        "Recipe column": "request_options",
    }
    monkeypatch.setattr(
        configure.interaction, "select_one", lambda message, *a, **k: answers[message]
    )

    request, _changes = configure._project_defaults(_context(tmp_path), view, form)

    assert request.default_sample_set == "smoke"
    assert request.recipe_field == "request_options"
    assert request.default_recipe is projects.UNSET


def test_optional_known_keep_change_and_clear(monkeypatch) -> None:
    from genmaster.cli.guided import configure

    monkeypatch.setattr(configure.interaction, "select_one", lambda *a, **k: "keep")
    assert configure._optional_known("Default recipe", "summary", ["summary"]) == "summary"
    monkeypatch.setattr(configure.interaction, "select_one", lambda *a, **k: "clear")
    assert configure._optional_known("Default recipe", "summary", ["summary"]) is None
    answers = iter(["change", "other"])
    monkeypatch.setattr(
        configure.interaction, "select_one", lambda *a, **k: next(answers)
    )
    assert configure._optional_known("Default recipe", "summary", ["summary", "other"]) == "other"


def test_project_export_parses_csv_list_fields(tmp_path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.cli.guided import configure

    form = recipes.RecipeFormContext("demo", ["title"], [], None)
    monkeypatch.setattr(
        configure, "_fields", lambda values: {"generated_columns", "column_order"}
    )
    answers = {
        "Which generated columns, with commas between them?": "summary, score ,",
        "In which order, with commas between them?": "score, summary",
    }
    monkeypatch.setattr(
        configure.interaction, "input_text", lambda message, *a, **k: answers[message]
    )

    request, _changes = configure._project_export(_context(tmp_path), _project_view(tmp_path), form)

    assert request.generated_columns == ["summary", "score"]
    assert request.column_order == ["score", "summary"]


def test_project_export_display_name_accepts_an_unlisted_column(tmp_path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.cli.guided import configure

    form = recipes.RecipeFormContext("demo", ["title"], [], None)
    monkeypatch.setattr(configure, "_fields", lambda values: {"display_names"})
    monkeypatch.setattr(
        configure.interaction, "select_one", lambda *a, **k: "__other__"
    )
    answers = {
        "What is the column called?": "score", "What should the export call it?": "Score"
    }
    monkeypatch.setattr(
        configure.interaction, "input_text", lambda message, *a, **k: answers[message]
    )

    request, _changes = configure._project_export(_context(tmp_path), _project_view(tmp_path), form)

    assert request.display_names == {"score": "Score"}


def test_api_key_section_without_recipes_warns_and_returns(tmp_path, monkeypatch) -> None:
    from genmaster.cli.guided import configure

    monkeypatch.setattr(
        configure.projects,
        "load_api_key_status",
        lambda *args: pytest.fail("status loaded without recipes"),
    )

    configure._configure_api_key(_context(tmp_path), _project_view(tmp_path))


def test_api_key_blank_input_stores_nothing(tmp_path, monkeypatch) -> None:
    from genmaster.app import projects
    from genmaster.cli.guided import configure
    from genmaster.project.models import ProjectConfig, ProjectSection

    view = _project_view(
        tmp_path,
        config=ProjectConfig(project=ProjectSection(name="demo", default_recipe="summary")),
        recipes=["summary"],
    )
    status = projects.ApiKeyStatus(
        "GEMINI_API_KEY", False, None, None, tmp_path / "genmaster/projects/demo/.env"
    )
    monkeypatch.setattr(configure.projects, "load_api_key_status", lambda *args: status)
    monkeypatch.setattr(configure.interaction, "select_one", lambda *a, **k: "store")
    monkeypatch.setattr(configure.interaction, "input_secret", lambda *args, **kwargs: "   ")
    monkeypatch.setattr(configure, "render_result", lambda *a, **k: None)
    monkeypatch.setattr(
        configure.projects,
        "store_project_api_key",
        lambda *args: pytest.fail("stored a blank key"),
    )

    configure._configure_api_key(_context(tmp_path), view)


def test_api_key_remove_confirmed_calls_removal(tmp_path, monkeypatch) -> None:
    from genmaster.app import projects
    from genmaster.cli.guided import configure
    from genmaster.project.models import ProjectConfig, ProjectSection

    view = _project_view(
        tmp_path,
        config=ProjectConfig(project=ProjectSection(name="demo", default_recipe="summary")),
        recipes=["summary"],
    )
    status = projects.ApiKeyStatus(
        "GEMINI_API_KEY", True, "project", "c3ret", tmp_path / "genmaster/projects/demo/.env"
    )
    monkeypatch.setattr(configure.projects, "load_api_key_status", lambda *args: status)
    monkeypatch.setattr(configure.interaction, "select_one", lambda *a, **k: "remove")
    monkeypatch.setattr(configure.interaction, "approve", lambda *a, **k: True)
    monkeypatch.setattr(configure, "render_result", lambda *a, **k: None)
    removed: list[tuple[object, ...]] = []
    monkeypatch.setattr(
        configure.projects,
        "remove_project_api_key",
        lambda *args: removed.append(args) or status,
    )

    configure._configure_api_key(_context(tmp_path), view)

    assert len(removed) == 1
    assert removed[0][2] == "GEMINI_API_KEY"


def test_recipe_boolean_control_maps_on_and_off(monkeypatch) -> None:
    from genmaster.cli.guided import recipe as guided_recipe

    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "on")
    assert guided_recipe._boolean("Structured output", False) is True
    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "off")
    assert guided_recipe._boolean("Structured output", True) is False


def test_recipe_optional_number_keep_change_and_clear(monkeypatch) -> None:
    from genmaster.cli.guided import recipe as guided_recipe

    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "keep")
    assert guided_recipe._optional_number("Max output tokens", 100) == 100
    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "clear")
    assert guided_recipe._optional_number("Max output tokens", 100) is None
    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "change")
    monkeypatch.setattr(guided_recipe.interaction, "input_number", lambda *a, **k: 512)
    assert guided_recipe._optional_number("Max output tokens", 100) == 512


def test_recipe_optional_open_control_paths(monkeypatch) -> None:
    from genmaster.cli.guided import recipe as guided_recipe

    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "keep")
    assert guided_recipe._optional_open_control("Thinking level", "low", ("low",)) == "low"
    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "clear")
    assert guided_recipe._optional_open_control("Thinking level", "low", ("low",)) is None

    answers = {"Thinking level: keep, change or clear it?": "change", "Thinking level": "high"}
    monkeypatch.setattr(
        guided_recipe.interaction, "select_one", lambda message, *a, **k: answers[message]
    )
    assert guided_recipe._optional_open_control("Thinking level", "low", ("low", "high")) == "high"

    answers["Thinking level"] = guided_recipe._CUSTOM_VALUE
    monkeypatch.setattr(guided_recipe.interaction, "input_text", lambda *a, **k: "custom")
    assert (
        guided_recipe._optional_open_control("Thinking level", "low", ("low",)) == "custom"
    )


def test_recipe_open_control_value_omission_suggestion_and_custom(monkeypatch) -> None:
    from genmaster.cli.guided import recipe as guided_recipe

    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "")
    assert (
        guided_recipe._select_open_control_value("Thinking level", ("low",), current=None)
        is None
    )
    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "low")
    assert (
        guided_recipe._select_open_control_value("Thinking level", ("low",), current=None)
        == "low"
    )
    monkeypatch.setattr(
        guided_recipe.interaction, "select_one", lambda *a, **k: guided_recipe._CUSTOM_VALUE
    )
    monkeypatch.setattr(guided_recipe.interaction, "input_text", lambda *a, **k: "custom")
    assert (
        guided_recipe._select_open_control_value("Thinking level", ("low",), current="low")
        == "custom"
    )


@pytest.mark.usefixtures("any_file_will_do")
def test_recipe_optional_schema_path_keep_change_and_clear(monkeypatch, tmp_path) -> None:
    from genmaster.cli.guided import recipe as guided_recipe

    current = tmp_path / "schema.json"
    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "keep")
    assert guided_recipe._optional_path("Schema file", current) == current
    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "clear")
    assert guided_recipe._optional_path("Schema file", current) is None
    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "change")
    monkeypatch.setattr(
        guided_recipe.interaction, "select_schema_file", lambda *a, **k: current
    )
    assert guided_recipe._optional_path("Schema file", None) == current


def test_existing_schema_path_requires_a_schema_file(tmp_path) -> None:
    from types import SimpleNamespace

    from genmaster.cli.guided import recipe as guided_recipe

    view = SimpleNamespace(
        config=SimpleNamespace(schema_config=SimpleNamespace(schema_file=None)),
        recipe_root=tmp_path,
    )
    with pytest.raises(ValueError, match="no schema file"):
        guided_recipe._existing_schema_path(view)  # type: ignore[arg-type]

    view.config.schema_config.schema_file = "schema.json"
    assert guided_recipe._existing_schema_path(view) == tmp_path / "schema.json"  # type: ignore[arg-type]


def test_recipe_prompt_section_edits_attachment_columns(tmp_path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.cli.guided import recipe as guided_recipe
    from genmaster.project.models import (
        RecipeConfig,
        RecipeInputConfig,
        RecipePromptConfig,
        RecipeSection,
    )

    view = recipes.RecipeView(
        "demo",
        "summary",
        tmp_path / "genmaster/projects/demo/recipes/summary",
        RecipeConfig(
            recipe=RecipeSection(name="summary"),
            input=RecipeInputConfig(selected_fields=["title"]),
            prompt=RecipePromptConfig(mode="default", system_prompt_file="system.txt"),
        ),
        ["system.txt"],
    )
    form = recipes.RecipeFormContext("demo", ["title", "attachment"], [], view)
    monkeypatch.setattr(
        guided_recipe, "_selected_recipe_fields", lambda values: {"attachment_path_fields"}
    )
    monkeypatch.setattr(guided_recipe.interaction, "select_many", lambda *a, **k: ["attachment"])

    request, _changes = guided_recipe._recipe_section_request(_context(tmp_path), form, "prompt")

    assert request.attachment_path_fields == ["attachment"]
    assert request.selected_fields is recipes.UNSET


def test_recipe_schema_section_edits_schema_file_and_strict_flag(tmp_path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.cli.guided import recipe as guided_recipe
    from genmaster.project.models import (
        RecipeConfig,
        RecipeInputConfig,
        RecipePromptConfig,
        RecipeSection,
    )

    view = recipes.RecipeView(
        "demo",
        "summary",
        tmp_path / "genmaster/projects/demo/recipes/summary",
        RecipeConfig(
            recipe=RecipeSection(name="summary"),
            input=RecipeInputConfig(selected_fields=["title"]),
            prompt=RecipePromptConfig(mode="default", system_prompt_file="system.txt"),
        ),
        ["system.txt"],
    )
    form = recipes.RecipeFormContext("demo", ["title"], [], view)
    monkeypatch.setattr(
        guided_recipe, "_selected_recipe_fields", lambda values: {"schema_path", "strict_schema"}
    )
    monkeypatch.setattr(guided_recipe, "_optional_path", lambda *a, **k: Path("schema.json"))
    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "on")

    request, _changes = guided_recipe._recipe_section_request(_context(tmp_path), form, "schema")

    assert request.schema_path == Path("schema.json")
    assert request.strict_schema is True
    assert request.structured_output is recipes.UNSET


def test_recipe_generation_thinking_level_uses_the_open_control(monkeypatch) -> None:
    from genmaster.cli.guided import recipe as guided_recipe
    from genmaster.project.models import RecipeGenerationConfig

    monkeypatch.setattr(
        guided_recipe, "_selected_recipe_fields", lambda values: {"thinking_level"}
    )
    answers = iter(["change", "low"])
    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: next(answers))

    updates, _changes = guided_recipe._generation_updates(
        RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", api_format="gemini")
    )

    assert updates == {"thinking_level": "low"}


def test_recipe_configure_reraises_non_missing_recipe_errors(tmp_path, monkeypatch) -> None:
    from genmaster.app.errors import AppError
    from genmaster.cli.guided import recipe as guided_recipe

    def load(*_args):
        raise AppError("storage_corrupt", "boom")

    monkeypatch.setattr(guided_recipe.recipes, "load_recipe_form_context", load)

    with pytest.raises(AppError, match="boom"):
        guided_recipe.configure_recipe(_context(tmp_path), "demo", "summary")


def test_recipe_configure_collect_cancellation_creates_nothing(tmp_path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.app.errors import RECIPE_NOT_FOUND, AppError
    from genmaster.cli.guided import recipe as guided_recipe

    form = recipes.RecipeFormContext("demo", ["title"], [], None)
    calls = iter([AppError(RECIPE_NOT_FOUND, "missing"), form])

    def load(*_args):
        value = next(calls)
        if isinstance(value, AppError):
            raise value
        return value

    monkeypatch.setattr(guided_recipe.recipes, "load_recipe_form_context", load)
    monkeypatch.setattr(guided_recipe, "collect_recipe_request", lambda *a, **k: None)
    monkeypatch.setattr(
        guided_recipe.recipes, "create_recipe", lambda *a: pytest.fail("created after cancel")
    )

    guided_recipe.configure_recipe(_context(tmp_path), "demo", "summary")


def test_recipe_configure_without_changes_saves_nothing(tmp_path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.cli.guided import recipe as guided_recipe
    from genmaster.project.models import (
        RecipeConfig,
        RecipeInputConfig,
        RecipePromptConfig,
        RecipeSection,
    )

    context = _context(tmp_path)
    view = recipes.RecipeView(
        "demo",
        "summary",
        tmp_path / "genmaster/projects/demo/recipes/summary",
        RecipeConfig(
            recipe=RecipeSection(name="summary"),
            input=RecipeInputConfig(selected_fields=["title"]),
            prompt=RecipePromptConfig(mode="default", system_prompt_file="system.txt"),
        ),
        ["system.txt"],
    )
    form = recipes.RecipeFormContext("demo", ["title"], [], view)
    request = recipes.UpdateRecipeRequest(context.workspace_root, "demo", "summary")
    monkeypatch.setattr(guided_recipe.recipes, "load_recipe_form_context", lambda *a: form)
    monkeypatch.setattr(guided_recipe, "render_result", lambda *a, **k: None)
    monkeypatch.setattr(guided_recipe.interaction, "select_one", lambda *a, **k: "generation")
    monkeypatch.setattr(guided_recipe, "_recipe_section_request", lambda *a: (request, {}))
    monkeypatch.setattr(
        guided_recipe.recipes, "update_recipe", lambda *a: pytest.fail("saved without changes")
    )

    guided_recipe.configure_recipe(context, "demo", "summary")


def test_configure_project_dispatches_the_api_key_section(tmp_path, monkeypatch) -> None:
    from genmaster.cli.guided import configure

    handled: list[object] = []
    monkeypatch.setattr(configure.projects, "show_project", lambda *args: _project_view(tmp_path))
    monkeypatch.setattr(configure, "render_result", lambda *a, **k: None)
    monkeypatch.setattr(
        configure, "_configure_api_key", lambda *args: handled.append(args) or None
    )

    configure.configure_project(_context(tmp_path), "demo", section="api-key")

    assert len(handled) == 1


def test_api_key_cancel_action_does_nothing(tmp_path, monkeypatch) -> None:
    from genmaster.app import projects
    from genmaster.cli.guided import configure
    from genmaster.project.models import ProjectConfig, ProjectSection

    view = _project_view(
        tmp_path,
        config=ProjectConfig(project=ProjectSection(name="demo", default_recipe="summary")),
        recipes=["summary"],
    )
    status = projects.ApiKeyStatus(
        "GEMINI_API_KEY", False, None, None, tmp_path / "genmaster/projects/demo/.env"
    )
    monkeypatch.setattr(configure.projects, "load_api_key_status", lambda *args: status)
    monkeypatch.setattr(configure.interaction, "select_one", lambda *a, **k: "cancel")
    monkeypatch.setattr(configure, "render_result", lambda *a, **k: None)
    monkeypatch.setattr(
        configure.interaction, "confirm", lambda *a, **k: pytest.fail("confirmed after cancel")
    )

    configure._configure_api_key(_context(tmp_path), view)


def test_api_key_store_confirmed_saves_the_key(tmp_path, monkeypatch) -> None:
    from genmaster.app import projects
    from genmaster.cli.guided import configure
    from genmaster.project.models import ProjectConfig, ProjectSection

    view = _project_view(
        tmp_path,
        config=ProjectConfig(project=ProjectSection(name="demo", default_recipe="summary")),
        recipes=["summary"],
    )
    status = projects.ApiKeyStatus(
        "GEMINI_API_KEY", False, None, None, tmp_path / "genmaster/projects/demo/.env"
    )
    monkeypatch.setattr(configure.projects, "load_api_key_status", lambda *args: status)
    monkeypatch.setattr(configure.interaction, "select_one", lambda *a, **k: "store")
    monkeypatch.setattr(configure.interaction, "input_secret", lambda *a, **k: "real-key-value")
    monkeypatch.setattr(configure.interaction, "approve", lambda *a, **k: True)
    monkeypatch.setattr(configure, "render_result", lambda *a, **k: None)
    stored: list[tuple[object, ...]] = []
    monkeypatch.setattr(
        configure.projects,
        "store_project_api_key",
        lambda *args: stored.append(args) or status,
    )

    configure._configure_api_key(_context(tmp_path), view)

    assert len(stored) == 1
    assert stored[0][2:] == ("GEMINI_API_KEY", "real-key-value")
