"""Ordinary Typer assembly for the GenMaster command tree."""

from __future__ import annotations

from pathlib import Path

import typer

from genmaster import __version__
from genmaster.app.errors import INVALID_REQUEST, NEEDS_TERMINAL, AppError
from genmaster.cli import interaction
from genmaster.cli.commands._shared import (
    CommandOutput,
    app_call,
    invocation_context,
    render_unexpected_error,
)
from genmaster.cli.commands.project import project_app
from genmaster.cli.commands.recipe import recipe_app
from genmaster.cli.commands.run import run_app
from genmaster.cli.commands.sample import sample_app, sample_set_app
from genmaster.cli.commands.skill import skill as skill_command
from genmaster.cli.commands.workspace import workspace as workspace_command
from genmaster.cli.context import InvocationContext, OutputFormat
from genmaster.cli.guided.configure import api_key_terminal_refusal, configure_project
from genmaster.cli.guided.recipe import configure_recipe
from genmaster.cli.guided.resolve import resolve_run
from genmaster.cli.guided.setup import run_setup
from genmaster.cli.help import Commands
from genmaster.cli.present import build_root_help_text

__all__ = ["app", "main"]


def _version_callback(value: bool) -> bool:
    if value:
        typer.echo(__version__)
        raise typer.Exit()
    return value


app = typer.Typer(
    cls=Commands,
    help=build_root_help_text(),
    no_args_is_help=True,
    pretty_exceptions_enable=False,
    # Plain Click help: Rich's option table cuts long flag names with "…" below ~160 columns.
    rich_markup_mode=None,
)


@app.callback()
def cli_callback(
    ctx: typer.Context,
    version: bool = typer.Option(
        False,
        "--version",
        help="Print the installed GenMaster version and exit.",
        is_eager=True,
        callback=_version_callback,
    ),
    workspace: Path | None = typer.Option(
        None,
        "--workspace",
        help="GenMaster workspace directory. It contains the projects directory.",
    ),
    output: OutputFormat = typer.Option(
        OutputFormat.HUMAN,
        "--output",
        case_sensitive=False,
        help="Output format: human or jsonl.",
    ),
    no_input: bool = typer.Option(
        False,
        "--no-input",
        help="Disable prompts without granting spend or destructive permission.",
    ),
) -> None:
    """Resolve invocation-wide workspace, output, and input policy."""
    ctx.obj = InvocationContext.build(
        cwd=Path.cwd(),
        workspace=workspace,
        output=output,
        no_input=no_input,
    )


def _guided(
    ctx: typer.Context,
    *,
    command: str,
    operation,
    refusal=None,
) -> None:
    context = invocation_context(ctx)
    output = CommandOutput(context, command)
    if refusal is not None and (error := app_call(output, refusal)) is not None:
        output.fail(error)
    if context.no_input:
        output.fail(
            AppError(
                NEEDS_TERMINAL,
                "This guided command requires input. Re-run with --output human in a terminal.",
            )
        )
    app_call(output, operation)


@app.command(epilog=("\b\nExamples:\n  genmaster setup\n  genmaster --workspace ./genmaster setup"))
def setup(ctx: typer.Context) -> None:
    """Ask six questions, save a first project, and preview its first five rows. Sends nothing."""
    context = invocation_context(ctx)
    _guided(ctx, command="setup", operation=lambda: run_setup(context))


app.command(
    name="skill",
    epilog=(
        "\b\nExamples:\n"
        "  genmaster skill --print\n"
        "  genmaster skill --dry-run\n"
        "  genmaster skill --agent claude --yes"
    ),
)(skill_command)


app.command(
    name="workspace",
    epilog="\b\nExamples:\n  genmaster workspace\n  genmaster --output jsonl workspace",
)(workspace_command)


@project_app.command(
    name="configure",
    epilog=(
        "\b\nExamples:\n"
        "  genmaster project configure demo\n"
        "  genmaster --workspace ./genmaster project configure demo"
    ),
)
def project_configure(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project to configure."),
    section: str | None = typer.Option(
        None,
        "--section",
        metavar="SECTION",
        help="Open defaults, export, logging, or api-key directly.",
    ),
) -> None:
    """Guided editor for one Defaults, Export, Logging, or API key section.

    The API key section saves the key in the project's .env and never prints it. A request
    reads the API-key variable named by its recipe (--api-key-env) from the project's .env
    first, then the process environment.
    """
    context = invocation_context(ctx)
    if section is not None and section not in {"defaults", "export", "logging", "api-key"}:
        CommandOutput(context, "project.configure").fail(
            AppError(INVALID_REQUEST, "Section must be defaults, export, logging, or api-key.")
        )
    _guided(
        ctx,
        command="project.configure",
        refusal=(
            (lambda: api_key_terminal_refusal(context, project)) if section == "api-key" else None
        ),
        operation=lambda: (
            configure_project(context, project, section=section)
            if section
            else configure_project(context, project)
        ),
    )


@recipe_app.command(
    name="configure",
    epilog=(
        "\b\nExamples:\n"
        "  genmaster recipe configure demo summary\n"
        "  genmaster recipe configure demo new-recipe"
    ),
)
def recipe_configure(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project that owns the recipe."),
    name: str = typer.Argument(..., help="Recipe name to create or edit."),
) -> None:
    """Guided editor for Prompt and columns, Structured output, or Generation settings."""
    context = invocation_context(ctx)
    _guided(
        ctx,
        command="recipe.configure",
        operation=lambda: configure_recipe(context, project, name),
    )


@run_app.command(
    name="resolve",
    epilog=(
        "\b\nExamples:\n"
        "  genmaster run resolve demo run-20260830\n"
        "  genmaster run resolve demo\n"
        "Interactive only: use run status/inspect/resume/accept/skip/export for headless work."
    ),
)
def run_resolve(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project containing the run to resolve."),
    run: str | None = typer.Argument(
        None, help="Optional run name or unique label; omit to choose from production runs."
    ),
) -> None:
    """Interactive-only resolution of unfinished jobs before export."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "run.resolve")
    if context.no_input or not interaction.stdin_is_interactive():
        output.fail(
            AppError(
                INVALID_REQUEST,
                "Run resolution requires an interactive human terminal. Use the atomic "
                "commands run status, run inspect, run resume, run accept, run skip, and "
                "run export instead.",
            )
        )
    app_call(output, lambda: resolve_run(context, project, run))


app.add_typer(project_app, name="project")
app.add_typer(recipe_app, name="recipe")
app.add_typer(sample_set_app, name="sample-set")
app.add_typer(sample_app, name="sample")
app.add_typer(run_app, name="run")


def main() -> None:
    """Console-script entry point."""
    try:
        app()
    except Exception as error:
        render_unexpected_error(error)
        raise SystemExit(1) from None
