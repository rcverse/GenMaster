"""Small output and permission helpers shared by atomic adapters."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, TypeVar, cast

import typer

from genmaster.app.errors import INVALID_REQUEST, AppError
from genmaster.cli import interaction, present
from genmaster.cli.context import InvocationContext, OutputFormat
from genmaster.cli.jsonl import JsonlWriter
from genmaster.cli.present import app_error_context, error_next_steps, render_app_error
from genmaster.cli.results import TerminalResult
from genmaster.cli.views import render_collection, render_plan, render_result

if TYPE_CHECKING:
    from genmaster.app.plans import SpendPlan

T = TypeVar("T")
_active_output: CommandOutput | None = None


def invocation_context(ctx: typer.Context) -> InvocationContext:
    if isinstance(ctx.obj, InvocationContext):
        return ctx.obj
    return InvocationContext.build(
        cwd=Path.cwd(), workspace=None, output=OutputFormat.HUMAN, no_input=False
    )


class CommandOutput:
    def __init__(self, context: InvocationContext, command: str) -> None:
        global _active_output
        self.context = context
        self.command = command
        from genmaster.app.runs import set_holding_command

        set_holding_command(command)
        self.writer = JsonlWriter(command) if context.output is OutputFormat.JSONL else None
        self._execution_line: str | None = None
        self._missing_keys: list[str] = []
        self._project_name: str | None = None
        self._one_shot = command == "run.one-shot"
        _active_output = self

    def save_preview(self, value: T) -> T:
        from genmaster.app.plans import save_preview

        return cast(T, app_call(self, lambda: save_preview(cast("SpendPlan", value))))

    def plan(self, value: object, *, title: str) -> None:
        self._execution_line = getattr(value, "execution_line", None)
        self._missing_keys = _missing_key_variables(value)
        self._project_name = getattr(value, "project_name", None)
        if self.writer is not None:
            self.writer.plan(value)
        else:
            render_plan(value, title=title)

    def result(self, value: TerminalResult, *, title: str) -> None:
        if isinstance(value, Mapping):
            raise TypeError(
                "Terminal results must be typed members of TerminalResult, not bare mappings."
            )
        if self.writer is not None:
            self.writer.result(value)
        else:
            render_result(value, title=title)
            from genmaster.cli.results import DryRunResult

            if isinstance(value, DryRunResult) and self._execution_line:
                if self._missing_keys:
                    remedy = (
                        f"genmaster project configure {self._project_name} --section api-key, "
                        "or set it in your shell"
                        if self._project_name and not self._one_shot
                        else "set it in your shell"
                    )
                    present.emit_inline_warning(
                        f"No key found for {' or '.join(self._missing_keys)}: applying this "
                        f"preview is refused until the key is set. Set it with {remedy}."
                    )
                typer.echo(
                    "Spending requires the user's approval of this plan. To run exactly this:"
                )
                typer.echo(self._execution_line)

    def collection(self, values: list[TerminalResult], *, title: str) -> None:
        if self.writer is not None:
            self.writer.result(values)
        else:
            render_collection(values, title=title)

    def fail(self, error: AppError) -> NoReturn:
        steps = error_next_steps(error)
        context = app_error_context(error)
        if self.writer is not None:
            self.writer.error(
                code=error.code,
                message=error.message,
                details=error.details or None,
                operational_error=error.operational_error,
                next_steps=steps or None,
                error_context=(
                    {
                        "category": context.category,
                        "why": context.why,
                        "next_steps": list(context.next_steps),
                    }
                    if context is not None
                    else None
                ),
            )
        else:
            render_app_error(error)
        raise typer.Exit(code=1)


def _missing_key_variables(plan: object) -> list[str]:
    """Key variables the plan's recipes name but whose key is not present."""

    missing: set[str] = set()
    recipes = getattr(plan, "recipes", None)
    if isinstance(recipes, list):
        for recipe in recipes:
            if not getattr(recipe, "credential_configured", True):
                missing.add(recipe.generation.api_key_env)
    configured = getattr(plan, "credential_configured", None)
    if isinstance(configured, bool) and not configured:
        missing.add(getattr(plan, "generation").api_key_env)
    if isinstance(configured, dict):
        generations = getattr(plan, "generations", {})
        missing.update(
            generations[name].api_key_env
            for name, present_ in configured.items()
            if not present_ and name in generations
        )
    return sorted(missing)


def app_call(output: CommandOutput, operation: Callable[[], T]) -> T:
    try:
        return operation()
    except AppError as error:
        output.fail(error)


def render_unexpected_error(error: Exception) -> None:
    """Render one unexpected outer-boundary failure without calling it an app error."""
    if _active_output is not None:
        writer = _active_output.writer
        if writer is not None and not writer.terminal_written:
            writer.error(code="unexpected_error", message=str(error))
            return
    typer.echo(f"Unexpected error: {error}", err=True)


def require_permission(
    output: CommandOutput,
    *,
    granted: bool,
    prompt: str,
    flag: str,
) -> bool:
    if granted:
        return True
    context = output.context
    if not context.no_input and interaction.stdin_is_interactive():
        return typer.confirm(prompt, default=False)
    output.fail(
        AppError(
            INVALID_REQUEST,
            f"Permission required. Re-run with {flag}.",
            details={"required_flag": flag},
        )
    )
