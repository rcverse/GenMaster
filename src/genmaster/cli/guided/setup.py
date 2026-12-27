"""Guided first-project setup."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import typer

from genmaster.app import projects, recipes
from genmaster.app.errors import SHEET_REQUIRED, AppError
from genmaster.cli import interaction
from genmaster.cli.context import InvocationContext
from genmaster.cli.guided.recipe import collect_recipe_request
from genmaster.cli.present import HumanScreen, KvGroup, NextStep
from genmaster.cli.views import render_recipe_form_context, render_result
from genmaster.suggest import command


def run_setup(context: InvocationContext) -> None:
    """Create a project, then an optional recipe and project key."""
    project: str | None = None
    recipe_name: str | None = None
    HumanScreen("GenMaster · Setup").note(f"Workspace: {context.workspace_root}").render()
    try:
        _phase(
            "1/3 Project",
            "A project owns one source table and the runs created from it.",
            "Choose the source; GenMaster stores an inspectable copy in the workspace.",
        )
        project_name = interaction.input_text(
            "Project name", validate=projects.project_name_problem
        )
        source_kind = interaction.select_one(
            "Source type",
            [
                interaction.ChoiceItem(
                    "table", "Table", "Use an Excel or CSV file, one job per row"
                ),
                interaction.ChoiceItem(
                    "folder", "Folder", "Create one row per discovered file"
                ),
                interaction.ChoiceItem(
                    "columns", "Named columns", "Create an empty CSV with these columns"
                ),
                interaction.ChoiceItem(
                    "empty", "Empty source", "Start with attachment-only rows"
                ),
            ],
        )
        data_path: Path | None = None
        columns: list[str] | None = None
        recursive = False
        if source_kind == "table":
            data_path = interaction.select_table_file("Source file")
        elif source_kind == "folder":
            data_path = interaction.select_existing_folder("Source folder")
            recursive = interaction.confirm("Include subfolders?", default=False)
        elif source_kind == "columns":
            columns = [
                value.strip()
                for value in interaction.input_text("Column names").split(",")
                if value.strip()
            ]
        project_request = projects.CreateProjectRequest(
            workspace_root=context.workspace_root,
            project_name=project_name,
            data_path=data_path,
            columns=columns,
            empty_source=source_kind == "empty",
            recursive=recursive,
        )
        try:
            project_result = projects.create_project(project_request)
        except AppError as error:
            if error.code != SHEET_REQUIRED:
                raise
            project_result = projects.create_project(
                replace(project_request, sheet=interaction.choose_sheet(error))
            )
        project = project_name
        render_result(project_result, title="Project created", screen=HumanScreen.inline())

        _phase(
            "2/3 Recipe",
            "A recipe controls what each row sends and how responses are checked.",
            "You can edit one section later with "
            f"`{command('recipe', 'configure', project, 'RECIPE')}`.",
        )
        form = recipes.load_recipe_form_context(context.workspace_root, project, None)
        render_recipe_form_context(form, screen=HumanScreen.inline())
        if not interaction.confirm("Create the first recipe now?", default=True):
            _setup_outcome(project, None, cancelled=True)
            return
        name = interaction.input_text("Recipe name", default="default")
        request = collect_recipe_request(context, project, name, form=form)
        if request is None:
            _setup_outcome(project, None, cancelled=True)
            return
        recipe_result = recipes.create_recipe(request)
        recipe_name = name
        render_result(recipe_result, title="Recipe created", screen=HumanScreen.inline())

        _phase(
            "3/3 Credentials",
            "A project key is stored in the project's .env file and is never printed.",
        )
        status = projects.load_api_key_status(
            context.workspace_root, project, recipe_name
        )
        render_result(status, title="API key status", screen=HumanScreen.inline())
        if status.variable and interaction.confirm(
            "Store an API key for this project now?", default=False
        ):
            value = interaction.input_secret(status.variable)
            if value.strip():
                key_result = projects.store_project_api_key(
                    context.workspace_root, project, status.variable, value
                )
                render_result(
                    key_result, title="API key stored", screen=HumanScreen.inline()
                )
        _setup_outcome(project, recipe_name)
    except typer.Exit:
        _setup_outcome(project, recipe_name, cancelled=True)
        raise


def _phase(title: str, *lines: str) -> None:
    screen = HumanScreen.inline(title)
    for line in lines:
        screen.note(line)
    screen.render()


def _setup_outcome(
    project: str | None,
    recipe: str | None,
    *,
    cancelled: bool = False,
) -> None:
    if project is None:
        HumanScreen.inline().warning("Nothing was saved.").render()
        return
    groups = [
        KvGroup(
            "Persisted",
            [
                ("Project", project),
                ("Recipe", recipe),
            ],
        )
    ]
    steps = (
        [
            NextStep(
                "Create the first recipe",
                command("recipe", "configure", project, "default"),
            )
        ]
        if recipe is None
        else [
            NextStep(
                "Preview a pilot on the first 20 rows",
                command(
                    "run", "start", project, "--recipe", recipe, "--limit", 20, "--dry-run"
                ),
            )
        ]
    )
    screen = HumanScreen.inline()
    if cancelled:
        screen.warning("Setup stopped; saved work remains.", groups=groups, next_steps=steps)
    else:
        screen.outcome("Setup complete", groups=groups, next_steps=steps)
    screen.render()
