"""Atomic project commands."""

from __future__ import annotations

from pathlib import Path

import typer

from genmaster.app import projects
from genmaster.cli.commands._shared import (
    CommandOutput,
    app_call,
    invocation_context,
    require_permission,
)
from genmaster.cli.results import CancelledResult

project_app = typer.Typer(help="Create and manage projects.", no_args_is_help=True)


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
        help="Existing CSV file or directory source; choose exactly one source mode.",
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
) -> None:
    """Create a project and source; exactly one of --data, --column, or --empty-source."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "project.create")
    result = app_call(
        output,
        lambda: projects.create_project(
            projects.CreateProjectRequest(
                workspace_root=context.workspace_root,
                project_name=name,
                data_path=data,
                columns=column,
                empty_source=empty_source,
                recursive=recursive,
            )
        ),
    )
    output.result(result, title="GenMaster · Project Created")


@project_app.command(name="list", epilog="\b\nExamples:\n  genmaster project list")
def list_projects(ctx: typer.Context) -> None:
    """List projects in the resolved workspace."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "project.list")
    result = app_call(output, lambda: projects.list_projects(context.workspace_root))
    output.collection(list(result), title="GenMaster · Projects")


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
    output.result(result, title="GenMaster · Project")


@project_app.command(
    epilog=(
        "\b\nExamples:\n"
        "  genmaster project update demo --default-recipe summary\n"
        "  genmaster project update demo --source-column title --source-column abstract "
        "--display-name abstract=Abstract"
    )
)
def update(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project name to update."),
    default_recipe: str | None = typer.Option(
        None, "--default-recipe", metavar="RECIPE", help="Recipe used when a run omits --recipe."
    ),
    default_sample_set: str | None = typer.Option(
        None,
        "--default-sample-set",
        metavar="SAMPLE_SET",
        help="Sample set used when sample run omits --sample-set.",
    ),
    recipe_field: str | None = typer.Option(
        None,
        "--recipe-field",
        metavar="COLUMN",
        help="Source column whose nonblank value selects a row's recipe.",
    ),
    source_column: list[str] | None = typer.Option(
        None,
        "--source-column",
        metavar="COLUMN",
        help="Repeatable export source column; replaces the saved source-column list.",
    ),
    generated_column: list[str] | None = typer.Option(
        None,
        "--generated-column",
        metavar="COLUMN",
        help="Repeatable export generated column; replaces the saved generated-column list.",
    ),
    column_order: list[str] | None = typer.Option(
        None,
        "--column-order",
        metavar="COLUMN",
        help="Repeatable export column order; replaces the saved order.",
    ),
    display_name: list[str] | None = typer.Option(
        None,
        "--display-name",
        metavar="COLUMN=NAME",
        help="Repeatable export header rename in COLUMN=NAME form.",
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
    """Patch project, export, or logging settings; omitted options stay unchanged."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "project.update")
    try:
        display_names = _display_names(display_name) if display_name is not None else projects.UNSET
    except ValueError as error:
        output.fail(projects.AppError("invalid_request", str(error)))
    request = projects.UpdateProjectRequest(
        workspace_root=context.workspace_root,
        project_name=project,
        default_recipe=default_recipe if default_recipe is not None else projects.UNSET,
        default_sample_set=(
            default_sample_set if default_sample_set is not None else projects.UNSET
        ),
        recipe_field=recipe_field if recipe_field is not None else projects.UNSET,
        source_columns=source_column if source_column is not None else projects.UNSET,
        generated_columns=(generated_column if generated_column is not None else projects.UNSET),
        column_order=column_order if column_order is not None else projects.UNSET,
        display_names=display_names,
        console_level=console_level if console_level is not None else projects.UNSET,
        file_level=file_level if file_level is not None else projects.UNSET,
        file_path=file_path if file_path is not None else projects.UNSET,
    )
    result = app_call(output, lambda: projects.update_project(request))
    output.result(result, title="GenMaster · Project Updated")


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
        output, granted=force, prompt=f"Reset project {project}?", flag="--force"
    ):
        output.result(CancelledResult(), title="GenMaster · Project Reset")
        return
    result = app_call(output, lambda: projects.reset_project(context.workspace_root, project))
    output.result(result, title="GenMaster · Project Reset")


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
        output, granted=force, prompt=f"Remove project {project}?", flag="--force"
    ):
        output.result(CancelledResult(), title="GenMaster · Project Removal")
        return
    result = app_call(output, lambda: projects.remove_project(context.workspace_root, project))
    output.result(result, title="GenMaster · Project Removed")


def _display_names(values: list[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    for value in values:
        column, separator, name = value.partition("=")
        if not separator or not column.strip() or not name.strip():
            raise ValueError("--display-name must use COLUMN=NAME.")
        result[column.strip()] = name.strip()
    return result
