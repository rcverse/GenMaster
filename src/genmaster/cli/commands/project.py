"""Atomic project commands."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import typer

from genmaster.app import projects
from genmaster.cli.commands._shared import (
    SHEET,
    CommandOutput,
    app_call,
    invocation_context,
    require_permission,
    with_sheet,
)
from genmaster.cli.help import Commands
from genmaster.cli.results import CancelledResult

project_app = typer.Typer(
    cls=Commands, help="Create and manage projects.", no_args_is_help=True
)


@project_app.command(
    epilog=(
        "\b\nExamples:\n"
        "  genmaster project create demo --data source.csv\n"
        "  genmaster --no-input --output jsonl project create demo --empty-source"
    )
)
def create(
    ctx: typer.Context,
    name: str = typer.Argument(..., help="Project name to create."),
    data: Path | None = typer.Option(
        None,
        "--data",
        metavar="PATH",
        help=(
            "Excel (.xlsx) or CSV file, or a directory, to use as the source; choose exactly one "
            "source mode."
        ),
    ),
    column: list[str] | None = typer.Option(
        None,
        "--column",
        metavar="COLUMN",
        help=(
            "Repeatable named source column. GenMaster adds id first and attachment last, so "
            "--column id or --column attachment is refused; choose exactly one source mode."
        ),
    ),
    empty_source: bool = typer.Option(
        False,
        "--empty-source",
        help=(
            "Create an empty source with only the generated id and attachment columns; "
            "choose one source mode."
        ),
    ),
    recursive: bool = typer.Option(
        False,
        "--recursive",
        help="Include nested files; valid only when --data names a directory.",
    ),
    sheet: str | None = SHEET,
) -> None:
    """Create a project and source; exactly one of --data, --column, or --empty-source."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "project.create")
    result = with_sheet(
        output,
        sheet,
        lambda sheet: projects.create_project(
            projects.CreateProjectRequest(
                workspace_root=context.workspace_root,
                project_name=name,
                data_path=data,
                columns=column,
                empty_source=empty_source,
                recursive=recursive,
                sheet=sheet,
            )
        ),
    )
    made = f"Project {result.project_name} is ready."
    output.result(result, title="Project created", said=(made, "success"))


@project_app.command(name="list", epilog="\b\nExamples:\n  genmaster project list")
def list_projects(ctx: typer.Context) -> None:
    """List projects in the resolved workspace."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "project.list")
    result = app_call(output, lambda: projects.list_projects(context.workspace_root))
    output.collection(list(result), title="Projects")


@project_app.command(epilog="\b\nExamples:\n  genmaster project show demo")
def show(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project name to inspect."),
) -> None:
    """Show a project's folder, defaults, recipes and sample sets.

    --output jsonl adds the saved export and logging settings and the recent runs.
    """
    context = invocation_context(ctx)
    output = CommandOutput(context, "project.show")
    result = app_call(output, lambda: projects.show_project(context.workspace_root, project))
    output.result(result, title="Project")


@project_app.command(
    epilog=(
        "\b\nExamples:\n"
        "  genmaster project update demo --default-recipe summary\n"
        "  genmaster project update demo --source-column title --source-column abstract "
        "--display-name abstract=Abstract\n"
        "  genmaster project update demo --clear-column-order"
    )
)
def update(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project name to update."),
    default_recipe: str | None = typer.Option(
        None, "--default-recipe", metavar="RECIPE", help="Recipe used when a run omits --recipe."
    ),
    clear_default_recipe: bool = typer.Option(
        False,
        "--clear-default-recipe",
        help="Clear the default recipe. A recipe column needs one, so clear that too.",
    ),
    default_sample_set: str | None = typer.Option(
        None,
        "--default-sample-set",
        metavar="SAMPLE_SET",
        help="Sample set used when sample run omits --sample-set.",
    ),
    clear_default_sample_set: bool = typer.Option(
        False, "--clear-default-sample-set", help="Clear the default sample set."
    ),
    recipe_field: str | None = typer.Option(
        None,
        "--recipe-field",
        metavar="COLUMN",
        help="Source column whose nonblank value selects a row's recipe.",
    ),
    clear_recipe_field: bool = typer.Option(
        False, "--clear-recipe-field", help="Clear the recipe column, so every row uses one recipe."
    ),
    source_column: list[str] | None = typer.Option(
        None,
        "--source-column",
        metavar="COLUMN",
        help="Repeatable export source column; replaces the saved source-column list.",
    ),
    clear_source_columns: bool = typer.Option(
        False,
        "--clear-source-columns",
        help="Clear the saved source columns, so exports have them all.",
    ),
    generated_column: list[str] | None = typer.Option(
        None,
        "--generated-column",
        metavar="COLUMN",
        help="Repeatable export generated column; replaces the saved generated-column list.",
    ),
    clear_generated_columns: bool = typer.Option(
        False,
        "--clear-generated-columns",
        help="Clear the saved generated columns, so exports have them all.",
    ),
    column_order: list[str] | None = typer.Option(
        None,
        "--column-order",
        metavar="COLUMN",
        help=(
            "Repeatable export column order; replaces the saved order. Columns it does not "
            "name follow the ones it does."
        ),
    ),
    clear_column_order: bool = typer.Option(
        False, "--clear-column-order", help="Clear the saved column order."
    ),
    display_name: list[str] | None = typer.Option(
        None,
        "--display-name",
        metavar="COLUMN=NAME",
        help="Repeatable export header rename in COLUMN=NAME form; adds to the saved names.",
    ),
    clear_display_names: bool = typer.Option(
        False, "--clear-display-names", help="Clear every saved export header rename."
    ),
    console_level: str | None = typer.Option(
        None,
        "--console-level",
        metavar="LEVEL",
        help=(
            "Level of log lines printed to stderr: DEBUG, INFO, WARNING, or ERROR. "
            "A human run's progress display leaves them to the run log."
        ),
    ),
    file_level: str | None = typer.Option(
        None,
        "--file-level",
        metavar="LEVEL",
        help="Run-file log level: DEBUG, INFO, WARNING, or ERROR.",
    ),
    file_path: str | None = typer.Option(
        None,
        "--file-path",
        metavar="PATH",
        help="Relative run log path inside the run workspace.",
    ),
) -> None:
    """Patch project settings; omitted options stay unchanged and clear flags remove values."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "project.update")
    display_names = None
    if display_name is not None:
        display_names = app_call(
            output,
            lambda: projects.read_display_names(context.workspace_root, project, display_name),
        )

    def patch(value: Any, clear: bool, label: str, cleared: Any = None) -> Any:
        if value is not None and clear:
            output.fail(projects.AppError("invalid_request", f"Cannot set and clear {label}."))
        if clear:
            return cleared
        return value if value is not None else projects.UNSET

    request = projects.UpdateProjectRequest(
        workspace_root=context.workspace_root,
        project_name=project,
        default_recipe=patch(default_recipe, clear_default_recipe, "default recipe"),
        default_sample_set=patch(
            default_sample_set, clear_default_sample_set, "default sample set"
        ),
        recipe_field=patch(recipe_field, clear_recipe_field, "recipe column"),
        source_columns=patch(source_column, clear_source_columns, "source columns", []),
        generated_columns=patch(
            generated_column, clear_generated_columns, "generated columns", []
        ),
        column_order=patch(column_order, clear_column_order, "column order", []),
        display_names=patch(display_names, clear_display_names, "display names"),
        console_level=console_level if console_level is not None else projects.UNSET,
        file_level=file_level if file_level is not None else projects.UNSET,
        file_path=file_path if file_path is not None else projects.UNSET,
    )
    result = app_call(output, lambda: projects.update_project(request))
    saved = f"The settings of project {result.project_name} are saved."
    output.result(result, title="Project updated", said=(saved, "success"))


@project_app.command(
    epilog=(
        "\b\nExamples:\n  genmaster project reset demo --force\n"
        "  genmaster --no-input project reset demo --force"
    )
)
def reset(
    ctx: typer.Context,
    project: str = typer.Argument(
        ..., help="Project whose run and comparison artifacts to delete."
    ),
    force: bool = typer.Option(
        False,
        "--force",
        help="Grant destructive permission; required with --no-input.",
    ),
) -> None:
    """Delete run and comparison artifacts while keeping project configuration."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "project.reset")
    if not require_permission(
        output,
        granted=force,
        prompt=f"Reset project {project}?",
        flag="--force",
        about=(
            "Project reset",
            f"Every run and comparison of project {project} would be deleted. Its data, recipes "
            "and settings stay.",
        ),
    ):
        output.result(CancelledResult(), title="Project reset")
        return
    result = app_call(output, lambda: projects.reset_project(context.workspace_root, project))
    gone = f"The runs and comparisons of project {result.project_name} are deleted."
    output.result(result, title="Project reset", said=(gone, "success"))


@project_app.command(
    epilog=(
        "\b\nExamples:\n  genmaster project remove demo --force\n"
        "  genmaster --no-input project remove demo --force"
    )
)
def remove(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project and all its artifacts to remove."),
    force: bool = typer.Option(
        False,
        "--force",
        help="Grant destructive permission; required with --no-input.",
    ),
) -> None:
    """Remove a project and all of its artifacts."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "project.remove")
    if not require_permission(
        output,
        granted=force,
        prompt=f"Remove project {project}?",
        flag="--force",
        about=(
            "Project removal",
            f"Project {project} would be deleted, with everything in it.",
        ),
    ):
        output.result(CancelledResult(), title="Project removal")
        return
    result = app_call(output, lambda: projects.remove_project(context.workspace_root, project))
    gone = f"Project {result.project_name} is deleted, with everything in it."
    output.result(result, title="Project removed", said=(gone, "success"))
