from __future__ import annotations

from io import StringIO
from pathlib import Path

import pytest
import typer
from rich.console import Console

from genmaster.app.recipes import RecipeDefinition
from genmaster.cli.context import InvocationContext, OutputFormat


def _context(tmp_path: Path) -> InvocationContext:
    return InvocationContext(tmp_path / "genmaster", OutputFormat.HUMAN, False)


def _capture(monkeypatch: pytest.MonkeyPatch) -> StringIO:
    from genmaster.cli import present
    from genmaster.cli.present import CLI_THEME

    stream = StringIO()
    monkeypatch.setattr(
        present,
        "_CONSOLE",
        Console(file=stream, width=80, color_system=None, theme=CLI_THEME),
    )
    return stream


@pytest.mark.parametrize(
    ("source_kind", "data_name", "columns", "empty_source", "recursive"),
    [
        ("table", "source.csv", None, False, False),
        ("folder", "files", None, False, True),
        ("columns", None, ["title", "body"], False, False),
        ("empty", None, None, True, False),
    ],
)
def test_setup_creates_each_source_then_offers_optional_recipe(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    source_kind: str,
    data_name: str | None,
    columns: list[str] | None,
    empty_source: bool,
    recursive: bool,
) -> None:
    from genmaster.app import projects, recipes
    from genmaster.cli.guided import setup

    _capture(monkeypatch)
    created: list[projects.CreateProjectRequest] = []
    data_path = tmp_path / data_name if data_name else None
    monkeypatch.setattr(
        setup.interaction,
        "input_text",
        lambda message, **kwargs: "demo" if message == "Project name" else "title, body",
    )
    monkeypatch.setattr(setup.interaction, "select_one", lambda *args, **kwargs: source_kind)
    monkeypatch.setattr(setup.interaction, "select_table_file", lambda *args: data_path)
    monkeypatch.setattr(setup.interaction, "select_existing_folder", lambda *args: data_path)
    monkeypatch.setattr(
        setup.interaction,
        "confirm",
        lambda message, **kwargs: message == "Include subfolders?",
    )
    monkeypatch.setattr(
        setup.projects,
        "create_project",
        lambda request: created.append(request)
        or projects.ProjectResult("demo", tmp_path / "genmaster/projects/demo"),
    )
    form = recipes.RecipeFormContext("demo", ["id", "title"], [], None)
    monkeypatch.setattr(setup.recipes, "load_recipe_form_context", lambda *args: form)

    setup.run_setup(_context(tmp_path))

    assert created == [
        projects.CreateProjectRequest(
            workspace_root=tmp_path / "genmaster",
            project_name="demo",
            data_path=data_path,
            columns=columns,
            empty_source=empty_source,
            recursive=recursive,
        )
    ]


def test_setup_cancellation_before_project_creation_persists_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.cli.guided import setup

    stream = _capture(monkeypatch)
    monkeypatch.setattr(
        setup.interaction,
        "input_text",
        lambda *args, **kwargs: (_ for _ in ()).throw(typer.Exit(1)),
    )
    monkeypatch.setattr(
        setup.projects,
        "create_project",
        lambda request: (_ for _ in ()).throw(AssertionError("project created")),
    )

    with pytest.raises(typer.Exit):
        setup.run_setup(_context(tmp_path))

    assert "Nothing was saved" in stream.getvalue()


def test_setup_interrupted_during_key_entry_keeps_project_and_recipe_only(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import projects, recipes
    from genmaster.cli.guided import setup
    from genmaster.project.models import (
        RecipeConfig,
        RecipeGenerationConfig,
        RecipeInputConfig,
        RecipePromptConfig,
        RecipeSection,
    )

    stream = _capture(monkeypatch)
    context = _context(tmp_path)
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
    view = recipes.RecipeView(
        "demo",
        "summary",
        tmp_path / "genmaster/projects/demo/recipes/summary",
        RecipeConfig(
            recipe=RecipeSection(name="summary"),
            input=RecipeInputConfig(selected_fields=["title"]),
            prompt=RecipePromptConfig(mode="default", system_prompt_file="system.txt"),
            generation=RecipeGenerationConfig(api_key_env="GEMINI_API_KEY"),
        ),
        ["system.txt"],
    )
    answers = iter([True, True])
    monkeypatch.setattr(
        setup.interaction,
        "input_text",
        lambda message, **kwargs: "demo" if message == "Project name" else "summary",
    )
    monkeypatch.setattr(setup.interaction, "select_one", lambda *args, **kwargs: "empty")
    monkeypatch.setattr(setup.interaction, "confirm", lambda *args, **kwargs: next(answers))
    monkeypatch.setattr(
        setup.interaction,
        "input_secret",
        lambda *args: (_ for _ in ()).throw(typer.Exit(1)),
    )
    monkeypatch.setattr(
        setup.projects,
        "create_project",
        lambda request: projects.ProjectResult(
            "demo", tmp_path / "genmaster/projects/demo"
        ),
    )
    monkeypatch.setattr(
        setup.recipes,
        "load_recipe_form_context",
        lambda *args: recipes.RecipeFormContext("demo", ["id", "title"], [], None),
    )
    monkeypatch.setattr(setup, "collect_recipe_request", lambda *args, **kwargs: request)
    monkeypatch.setattr(setup.recipes, "create_recipe", lambda value: view)
    monkeypatch.setattr(
        setup.projects,
        "load_api_key_status",
        lambda *args: projects.ApiKeyStatus(
            "GEMINI_API_KEY",
            False,
            None,
            None,
            tmp_path / "genmaster/projects/demo/.env",
        ),
    )
    stored: list[str] = []
    monkeypatch.setattr(
        setup.projects,
        "store_project_api_key",
        lambda *args: stored.append("stored"),
    )

    with pytest.raises(typer.Exit):
        setup.run_setup(context)

    output = stream.getvalue()
    assert "Project" in output and "demo" in output
    assert "Recipe" in output and "summary" in output
    assert stored == []


def test_setup_uses_one_heading_and_exact_phase_copy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import projects, recipes
    from genmaster.cli.guided import setup

    stream = _capture(monkeypatch)
    monkeypatch.setattr(setup.interaction, "input_text", lambda *args, **kwargs: "demo")
    monkeypatch.setattr(setup.interaction, "select_one", lambda *args, **kwargs: "empty")
    monkeypatch.setattr(setup.interaction, "confirm", lambda *args, **kwargs: False)
    monkeypatch.setattr(
        setup.projects,
        "create_project",
        lambda request: projects.ProjectResult(
            "demo", tmp_path / "genmaster/projects/demo"
        ),
    )
    monkeypatch.setattr(
        setup.recipes,
        "load_recipe_form_context",
        lambda *args: recipes.RecipeFormContext("demo", ["id"], [], None),
    )

    setup.run_setup(_context(tmp_path))

    output = stream.getvalue()
    assert output.count("◆ GenMaster · Setup") == 1
    assert "1/3 Project" in output
    assert "A project owns one source table and the runs created from it." in output
    assert "2/3 Recipe" in output
    assert "genmaster recipe configure demo default" in output


def test_completed_setup_recommends_a_pilot_preview(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.cli.guided import setup

    stream = _capture(monkeypatch)

    setup._setup_outcome("demo", "summary")

    output = " ".join(stream.getvalue().split())
    assert "Preview a pilot on the first 20 rows" in output
    assert "genmaster run start demo --recipe summary --limit 20 --dry-run" in output
