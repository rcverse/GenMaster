"""Small output and permission helpers shared by atomic adapters."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from pathlib import Path
from typing import TYPE_CHECKING, NoReturn, TypeVar, cast

import typer

from genmaster.app.errors import INVALID_REQUEST, SHEET_REQUIRED, AppError
from genmaster.app.serialization import to_json_value
from genmaster.cli import interaction, page
from genmaster.cli.context import InvocationContext, OutputFormat
from genmaster.cli.jsonl import JsonlWriter
from genmaster.cli.page import NextStep, Page
from genmaster.cli.present import app_error_context, error_next_steps, render_app_error
from genmaster.cli.results import DryRunResult, TerminalResult
from genmaster.cli.views import Said, render_collection, render_plan, render_result
from genmaster.suggest import GivenNames, command, set_given_names, set_given_workspace

if TYPE_CHECKING:
    from genmaster.app.plans import SpendPlan
    from genmaster.app.shown_request import ShownRequest

T = TypeVar("T")

SHEET = typer.Option(
    None,
    "--sheet",
    metavar="NAME",
    help=(
        "Which sheet of an .xlsx file to use. Needed when several hold data; a terminal asks and "
        "a script is refused."
    ),
)
SHOW_ROW = typer.Option(
    None,
    "--show-row",
    metavar="ROW",
    help=(
        "Also show the finished request for one row, by its number: all the text, the files "
        "and the schema. It prints your data and is never saved in the preview."
    ),
)
_active_output: CommandOutput | None = None


def _given_names(ctx: typer.Context) -> GivenNames:
    def text(name: str) -> str | None:
        value = ctx.params.get(name)
        return value if isinstance(value, str) else None

    words = ctx.command_path.split()[-2:]
    return GivenNames(
        project=text("project"),
        run=text("run"),
        recipe=text("name") if words[0] == "recipe" else text("recipe"),
        unsaved_recipe=words in (["recipe", "create"], ["run", "one-shot"]),
    )


def invocation_context(ctx: typer.Context) -> InvocationContext:
    context = (
        ctx.obj
        if isinstance(ctx.obj, InvocationContext)
        else InvocationContext.build(
            cwd=Path.cwd(), workspace=None, output=OutputFormat.HUMAN, no_input=False
        )
    )
    page.start()
    page.keep_whole(context.workspace_root, Path.cwd())
    set_given_workspace(context.given_workspace)
    set_given_names(_given_names(ctx))
    return context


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

    @property
    def headless(self) -> bool:
        """Whether no one can be asked for permission here."""
        return self.context.no_input or not interaction.stdin_is_interactive()

    def save_preview(self, value: T) -> T:
        from genmaster.app.plans import save_preview

        plan = cast("SpendPlan", value)
        return cast(T, app_call(self, lambda: save_preview(plan, headless=self.headless)))

    def shown_requests(self, value: object, row: str | None) -> list[ShownRequest] | None:
        """The finished request --show-row asks for; None when it was not given."""
        if row is None:
            return None
        from genmaster.app.shown_request import shown_requests

        plan = cast("SpendPlan", value)
        return app_call(self, lambda: shown_requests(plan, row))

    def plan(
        self, value: object, *, title: str, shown: list[ShownRequest] | None = None
    ) -> None:
        # An applied preview describes finished work, so there is no line to offer.
        applied = getattr(value, "applied", False)
        self._execution_line = None if applied else getattr(value, "execution_line", None)
        self._missing_keys = _missing_key_variables(value)
        self._project_name = getattr(value, "project_name", None)
        if self.writer is not None:
            if shown is None:
                self.writer.plan(value)
            else:
                self.writer.plan({**to_json_value(value), "shown_requests": shown})
        else:
            render_plan(value, title=title, shown=shown or [])

    def result(self, value: TerminalResult, *, title: str, said: Said | None = None) -> None:
        if isinstance(value, Mapping):
            raise TypeError(
                "Terminal results must be typed members of TerminalResult, not bare mappings."
            )
        if self.writer is not None:
            self.writer.result(value)
        elif isinstance(value, DryRunResult):
            self._how_to_go_on(title)
        else:
            render_result(value, title=title, said=said)

    def _how_to_go_on(self, title: str) -> None:
        """End a preview, which has said that nothing happened, with the line that applies it."""
        if not self._execution_line:
            return
        if self._missing_keys:
            remedy = "set it in your shell"
            if self._project_name and not self._one_shot:
                configure = command(
                    "project", "configure", self._project_name, "--section", "api-key"
                )
                remedy = f"`{configure}`, or {remedy}"
            Page(
                title,
                f"No key found for {' or '.join(self._missing_keys)}: applying this preview is "
                f"refused until the key is set. Set it with {remedy}.",
                "warning",
            ).show()
        approval = "Spending requires the user's approval of this plan."
        step = NextStep(approval, self._execution_line)
        Page(title).next([step], title="Send exactly this").show()

    def collection(
        self, values: list[TerminalResult], *, title: str, empty: str = "None found."
    ) -> None:
        if self.writer is not None:
            self.writer.result(values)
        else:
            render_collection(values, title=title, empty=empty)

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
            if recipe.credential_checked and not recipe.credential_configured:
                missing.add(recipe.generation.api_key_env)
    if not getattr(plan, "credential_checked", True):
        return sorted(missing)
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
    except ValueError as error:
        # Every layer below reports what the operator can put right as a ValueError.
        output.fail(AppError(INVALID_REQUEST, str(error)))


def with_sheet(
    output: CommandOutput, sheet: str | None, operation: Callable[[str | None], T]
) -> T:
    """Run ``operation`` with the sheet given; a terminal is asked when several hold data."""

    def run() -> T:
        try:
            return operation(sheet)
        except AppError as error:
            if error.code != SHEET_REQUIRED or output.headless:
                raise
            return operation(interaction.choose_sheet(error))

    return app_call(output, run)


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
    about: tuple[str, str] | None = None,
) -> bool:
    """Whether the user allows it. ``about`` is the title and sentence of a page not yet begun."""
    if granted:
        return True
    context = output.context
    if not context.no_input and interaction.stdin_is_interactive():
        if about is not None:
            Page(*about, "warning").show()
        return page.confirm(prompt)
    output.fail(
        AppError(
            INVALID_REQUEST,
            f"Permission required. Re-run with {flag}.",
            details={"required_flag": flag},
        )
    )
