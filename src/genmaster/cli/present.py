"""Rich presentation primitives and stable app-error remedies."""

from __future__ import annotations

import os
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from textwrap import dedent

from rich.console import Console, ConsoleOptions, Group, RenderableType, RenderResult
from rich.table import Table
from rich.text import Text
from rich.theme import Theme

from genmaster.app.errors import (
    ACTIVE_OR_UNCERTAIN_BATCH,
    AMBIGUOUS_RUN,
    MISSING_KEY,
    PROJECT_NOT_FOUND,
    RECIPE_NOT_FOUND,
    RUN_NOT_FOUND,
    AppError,
)
from genmaster.operational import OperationalError
from genmaster.suggest import command, fill_commands, given_names

SYMBOLS: dict[str, str] = {
    "heading": "◆",
    "entity": "◇",
    "recipe": "◉",
    "config": "⚙",
    "execution": "▶",
    "jobs": "#",
    "output": "▣",
    "next": "→",
    "activity": "↻",
    "success": "✓",
    "pending": "○",
    "warning": "⚠",
    "error": "✗",
    "skipped": "⊘",
    "unset": "–",
}

PALETTE = {
    "ai": "#718096",
    "sabi-asagi": "#6F9993",
    "fuji-nezumi": "#9287A0",
    "seiji": "#7E9B76",
    "karashi": "#B39A62",
    "suo": "#A86166",
    "nezumi": "dim",
}

CLI_THEME = Theme(
    {
        "gm.heading": f"bold {PALETTE['ai']}",
        "gm.accent": PALETTE["ai"],
        "gm.ai": f"bold {PALETTE['ai']}",
        "gm.sabi_asagi": f"bold {PALETTE['sabi-asagi']}",
        "gm.fuji_nezumi": f"bold {PALETTE['fuji-nezumi']}",
        "gm.seiji": f"bold {PALETTE['seiji']}",
        "gm.karashi": f"bold {PALETTE['karashi']}",
        "gm.suo": f"bold {PALETTE['suo']}",
        "gm.nezumi": PALETTE["nezumi"],
        "gm.section": f"bold {PALETTE['ai']}",
        "gm.label": PALETTE["nezumi"],
        "gm.command": PALETTE["sabi-asagi"],
        "gm.border": PALETTE["nezumi"],
        "gm.progress": PALETTE["ai"],
        "gm.progress_finished": PALETTE["seiji"],
        "gm.progress_remaining": PALETTE["nezumi"],
        "gm.success": f"bold {PALETTE['seiji']}",
        "gm.warning": f"bold {PALETTE['karashi']}",
        "gm.error": f"bold {PALETTE['suo']}",
        "gm.muted": PALETTE["nezumi"],
    }
)

_CONSOLE = Console(
    theme=CLI_THEME,
    color_system=None if "NO_COLOR" in os.environ else "auto",
)


@dataclass(frozen=True)
class KvGroup:
    title: str
    rows: Sequence[tuple[str, object]]
    symbol: str = "◇"


@dataclass(frozen=True)
class AttemptLine:
    attempt_id: str
    outcome: str
    is_latest: bool = False
    is_selected: bool = False
    detail: str | None = None


@dataclass(frozen=True)
class NextStep:
    description: str
    command: str


@dataclass(frozen=True)
class ErrorContext:
    """Why a recognized provider error message matters and what to do next."""

    category: str
    why: str
    next_steps: tuple[str, ...]


_SYMBOL_STYLES = {
    SYMBOLS["heading"]: "gm.ai",
    SYMBOLS["entity"]: "gm.sabi_asagi",
    SYMBOLS["recipe"]: "gm.fuji_nezumi",
    SYMBOLS["config"]: "gm.fuji_nezumi",
    SYMBOLS["execution"]: "gm.ai",
    SYMBOLS["jobs"]: "gm.ai",
    SYMBOLS["output"]: "gm.sabi_asagi",
    SYMBOLS["next"]: "gm.sabi_asagi",
    SYMBOLS["activity"]: "gm.ai",
    SYMBOLS["success"]: "gm.seiji",
    SYMBOLS["pending"]: "gm.karashi",
    SYMBOLS["warning"]: "gm.karashi",
    SYMBOLS["error"]: "gm.suo",
    SYMBOLS["skipped"]: "gm.nezumi",
    SYMBOLS["unset"]: "gm.nezumi",
}


def semantic_heading(symbol: str, title: str, *, title_style: str | None = None) -> Text:
    style = title_style or _SYMBOL_STYLES.get(symbol, "gm.section")
    return Text.assemble((symbol, style), " ", (title, style))


def _command_line(line: str) -> Text:
    """One command on a line that is never broken, so that it can be copied whole."""
    return Text(line, style="gm.command", no_wrap=True, overflow="ignore")


def with_whole_commands(message: Text, *, indent: str = "") -> Group:
    """Give each `genmaster ...` command in a message a line of its own."""
    blocks: list[Text] = []
    start = 0
    for quoted in re.finditer(r"`(genmaster [^`]+)`[.,]?", message.plain):
        blocks.append(message[start : quoted.start()])
        blocks.append(_command_line(f"{indent}  {quoted[1]}"))
        start = quoted.end()
    blocks.append(message[start:])
    for index, block in enumerate(blocks):
        if index % 2 == 0 and index:
            text = block.plain
            blocks[index] = Text(indent) + block[len(text) - len(text.lstrip()) :]
        block.rstrip()
    return Group(*(block for block in blocks if block.plain.strip()))


@dataclass(frozen=True)
class Passage:
    """A label, a short note beside it, and optionally a piece of text shown in full."""

    label: str
    note: str = ""
    text: str | None = None


@dataclass(frozen=True)
class Card:
    """One record: its ID, a headline that may wrap, and lines that are cut to fit."""

    label: str
    headline: str
    lines: Sequence[str]
    headline_style: str = "gm.success"

    # A headline longer than this is cut; the record can be shown in full on its own.
    MAX_HEADLINE_LINES = 3

    def __rich_console__(self, console: Console, options: ConsoleOptions) -> RenderResult:
        indent = " " * (len(self.label) + 2)
        width = max(20, options.max_width - len(indent))
        headline = Text(printable(self.headline)).wrap(console, width)
        shown = headline[: self.MAX_HEADLINE_LINES]
        if len(headline) > len(shown):
            shown[-1].truncate(width - 2)
            shown[-1].append(" …")
        for index, piece in enumerate(shown):
            piece.stylize(self.headline_style)
            yield Text.assemble((f"{self.label}  ", "gm.label") if not index else indent, piece)
        for line in self.lines:
            text = Text(printable(line), style="gm.muted")
            text.truncate(width, overflow="ellipsis")
            yield Text.assemble(indent, text)


def printable(text: str) -> str:
    """Row data and answers are not ours: an escape sequence must not reach the terminal."""
    return text.replace("\x1b", "␛")


class _Quoted:
    """Text behind a bar, wrapped to the terminal, so its own layout cannot pass for ours."""

    def __init__(self, text: str) -> None:
        self._text = printable(text)

    def __rich_console__(self, console: Console, options: ConsoleOptions) -> RenderResult:
        for line in self._text.split("\n"):
            for piece in Text(line).wrap(console, max(20, options.max_width - 4)) or [Text()]:
                piece.rstrip()
                yield Text.assemble(("  │ ", "gm.muted"), piece)


class HumanScreen:
    """Build one normal-terminal page with the established spacing and color roles."""

    def __init__(self, title: str) -> None:
        self._header: RenderableType | None = semantic_heading(
            SYMBOLS["heading"], title, title_style="gm.heading"
        )
        self._notes: list[str] = []
        self._blocks: list[RenderableType] = []

    @classmethod
    def inline(cls, title: str | None = None) -> HumanScreen:
        screen = cls("")
        screen._header = Text(title, style="gm.section") if title else None
        return screen

    def note(self, message: str) -> HumanScreen:
        if message:
            self._notes.append(message)
        return self

    def group(self, group: KvGroup) -> HumanScreen:
        self._blocks.append(self._group(group))
        return self

    def passages(
        self, title: str, passages: Sequence[Passage], *, symbol: str, warning: str | None = None
    ) -> HumanScreen:
        """Show text exactly as it is, each piece under its own label."""
        parts: list[RenderableType] = [
            semantic_heading(symbol, title, title_style="gm.section")
        ]
        if warning:
            parts.append(Text(f"  {SYMBOLS['warning']} {warning}", style="gm.warning"))
        for index, passage in enumerate(passages):
            if index and (passage.text is not None or passages[index - 1].text is not None):
                parts.append(Text())
            head = Text(f"  {passage.label}", style="gm.label")
            if passage.note:
                head.append(f"  {passage.note}", style="gm.muted")
            parts.append(head)
            if passage.text is not None:
                parts.append(_Quoted(passage.text))
        self._blocks.append(Group(*parts))
        return self

    def cards(self, cards: Sequence[Card]) -> HumanScreen:
        self._blocks.extend(cards)
        return self

    def closing_note(self, message: str) -> HumanScreen:
        self._blocks.append(Text(f"  {message}", style="gm.muted"))
        return self

    def bullets(
        self,
        title: str,
        lines: Sequence[str],
        *,
        symbol: str | None = None,
        style: str | None = None,
    ) -> HumanScreen:
        body = Text("\n".join(f"  • {line}" for line in lines or ["-"]))
        self._blocks.append(
            Group(
                semantic_heading(
                    symbol or SYMBOLS["warning"],
                    title,
                    title_style=style or "gm.warning",
                ),
                body,
            )
        )
        return self

    def artifacts(
        self, rows: Sequence[tuple[str, object]], *, title: str = "Artifacts"
    ) -> HumanScreen:
        return self.group(KvGroup(title, rows, SYMBOLS["output"]))

    def attempts(
        self, attempts: Sequence[AttemptLine], *, title: str = "Attempts"
    ) -> HumanScreen:
        body = Text()
        if not attempts:
            body.append(f"  {SYMBOLS['unset']}", style="gm.muted")
        for index, attempt in enumerate(attempts):
            if index:
                body.append("\n")
            flags = []
            if attempt.is_selected:
                flags.append("selected")
            if attempt.is_latest:
                flags.append("latest")
            flag_text = f" ({', '.join(flags)})" if flags else ""
            detail_text = f" - {attempt.detail}" if attempt.detail else ""
            body.append("  ")
            body.append(attempt.attempt_id, style="gm.label")
            body.append(": ", style="gm.label")
            body.append(attempt.outcome + flag_text + detail_text)
        self._blocks.append(
            Group(semantic_heading(SYMBOLS["output"], title), body)
        )
        return self

    def table(
        self,
        title: str,
        columns: Sequence[str],
        rows: Sequence[Sequence[object]],
        *,
        symbol: str = "◇",
    ) -> HumanScreen:
        table = Table(box=None, pad_edge=False, header_style="gm.label")
        for index, column in enumerate(columns):
            table.add_column(f"  {column}" if index == 0 else column)
        for row in rows:
            values = [_stringify(value) for value in row]
            if values:
                values[0] = f"  {values[0]}"
            table.add_row(*values)
        self._blocks.append(Group(semantic_heading(symbol, title), table))
        return self

    def outcome(
        self,
        title: str,
        *,
        groups: Sequence[KvGroup] = (),
        next_steps: Sequence[str | NextStep] = (),
        symbol: str | None = None,
        style: str = "gm.success",
    ) -> HumanScreen:
        heading = semantic_heading(symbol or SYMBOLS["success"], title, title_style=style)
        self._blocks.append(with_whole_commands(heading, indent="  "))
        self._blocks.extend(self._group(group) for group in groups)
        if next_steps:
            self._blocks.append(self._next_steps(next_steps))
        return self

    def warning(
        self,
        title: str,
        *,
        groups: Sequence[KvGroup] = (),
        next_steps: Sequence[str | NextStep] = (),
    ) -> HumanScreen:
        return self.outcome(
            title,
            groups=groups,
            next_steps=next_steps,
            symbol=SYMBOLS["warning"],
            style="gm.warning",
        )

    def error(
        self,
        title: str,
        *,
        groups: Sequence[KvGroup] = (),
        next_steps: Sequence[str | NextStep] = (),
    ) -> HumanScreen:
        return self.outcome(
            title,
            groups=groups,
            next_steps=next_steps,
            symbol=SYMBOLS["error"],
            style="gm.error",
        )

    def review(
        self,
        groups: Sequence[KvGroup],
        changes: Mapping[str, tuple[object, object]] | None = None,
    ) -> HumanScreen:
        changed_values = changes or {}
        for group in groups:
            table = Table.grid(padding=(0, 2), pad_edge=False)
            table.add_column(style="gm.label", no_wrap=True)
            table.add_column(overflow="fold")
            for label, value in group.rows:
                if label in changed_values:
                    old_value, new_value = changed_values[label]
                    table.add_row(
                        f"  {label}",
                        Text.assemble(
                            (_stringify(old_value), "gm.muted"),
                            (" → ", "gm.karashi"),
                            (_stringify(new_value), "gm.seiji"),
                        ),
                    )
                else:
                    table.add_row(f"  {label}", _stringify(value))
            self._blocks.append(Group(semantic_heading(group.symbol, group.title), table))
        return self

    def next_steps(
        self, steps: Sequence[str | NextStep], *, title: str = "Next steps"
    ) -> HumanScreen:
        if not steps:
            return self
        self._blocks.append(self._next_steps(steps, title))
        return self

    def render(self) -> None:
        context: list[RenderableType] = []
        if self._header is not None:
            context.append(self._header)
        if self._notes:
            context.extend(
                with_whole_commands(Text(f"  {message}", style="gm.muted"), indent="  ")
                for message in self._notes
            )
        blocks: list[RenderableType] = list(self._blocks)
        if context:
            blocks.insert(0, Group(*context))
        spaced: list[RenderableType] = []
        for index, block in enumerate(blocks):
            if index:
                spaced.append(Text())
            spaced.append(block)
        # Uncropped, for the command lines that are longer than the screen.
        _CONSOLE.print(Group(*spaced), crop=False)

    @staticmethod
    def _group(group: KvGroup) -> Group:
        table = Table.grid(padding=(0, 2), pad_edge=False)
        table.add_column(style="gm.label", no_wrap=True)
        table.add_column(overflow="fold")
        for label, value in group.rows:
            table.add_row(f"  {label}", value if isinstance(value, Text) else _stringify(value))
        if not group.rows:
            table.add_row("  –", "")
        return Group(semantic_heading(group.symbol, group.title), table)

    @staticmethod
    def _next_steps(steps: Sequence[str | NextStep], title: str = "Next steps") -> Group:
        body: list[RenderableType] = []
        for line in steps:
            if isinstance(line, NextStep):
                body += [Text(f"  {line.description}"), _command_line(f"    {line.command}")]
            elif line.startswith("genmaster "):
                body.append(_command_line(f"  {line}"))
            else:
                body.append(with_whole_commands(Text(f"  {line}"), indent="  "))
        return Group(semantic_heading(SYMBOLS["next"], title), *body)


def format_optional(value: object) -> str:
    if value is None or value == "":
        return SYMBOLS["unset"]
    if isinstance(value, bool):
        return "yes" if value else "no"
    return str(value)


def _stringify(value: object) -> str:
    return format_optional(value)


def format_list(values: Sequence[object]) -> str:
    return ", ".join(str(value) for value in values) if values else SYMBOLS["unset"]


def format_on_off(value: bool) -> str:
    return "On" if value else "Off"


def help_examples(*commands: str) -> str:
    return "\b\nExamples:\n" + "\n".join(f"  {command}" for command in commands)


def emit_inline_warning(message: str) -> None:
    line = Text.assemble((SYMBOLS["warning"], "gm.warning"), " ", message)
    _CONSOLE.print(with_whole_commands(line, indent="  "), crop=False)


_GEMINI_2_5_LEGACY_404 = ErrorContext(
    category="Gemini 2.5 model not found",
    why=(
        "Gemini 2.5 models are grandfathered to API keys from projects that used them "
        "before; keys created later receive this 404 even though the model still lists."
    ),
    next_steps=("Switch the recipe to a current Gemini 3 model.",),
)

# Each trigger is a tuple of required lowercase substrings; the first entry whose
# substrings all appear wins. Keep triggers specific enough not to fire on a
# neighbouring error family that shares a word.
_ERROR_MESSAGE_TRIGGERS: tuple[tuple[tuple[str, ...], ErrorContext], ...] = (
    (
        ("consecutive row failure limit reached",),
        ErrorContext(
            category="Execution stopped after repeated failures",
            why=("Ten consecutive finished rows failed. In-flight rows finish; "
                 "unstarted rows stay pending."),
            next_steps=(
                "Read the latest error with `genmaster run inspect PROJECT RUN`.",
                "If the recipe caused it, correct the recipe and create a new run. Otherwise "
                "preview a resume with `genmaster run resume PROJECT RUN --dry-run`.",
            ),
        ),
    ),
    (
        ("thinking level", "not supported"),
        ErrorContext(
            category="Unsupported thinking level",
            why=(
                "The provider rejected the recipe's thinking level for this model. "
                "Accepted levels, and whether the field is used at all, depend on the "
                "provider and model; the provider's documentation is the authority."
            ),
            next_steps=(
                "Set thinking_level to a level the provider documents for this model, "
                "or clear it so the provider default applies.",
            ),
        ),
    ),
    (
        ("max_tokens", "max_completion_tokens", "not supported"),
        ErrorContext(
            category="Token limit field rejected",
            why=(
                "The curated output budget is sent as max_tokens on this format, and "
                "the provider rejected it, naming max_completion_tokens instead."
            ),
            next_steps=(
                "Clear generation.max_output_tokens and set max_completion_tokens "
                "under generation.extra_body instead.",
            ),
        ),
    ),
    (("gemini-2.5", "not found"), _GEMINI_2_5_LEGACY_404),
    (("gemini-2.5", "no longer available"), _GEMINI_2_5_LEGACY_404),
    (
        ("moved to generation.extra_body",),
        ErrorContext(
            category="Demoted generation setting",
            why=(
                "seed, cache_enabled, and cache_ttl_seconds left the curated recipe "
                "surface: they are extra settings now, forwarded without "
                "GenMaster owning their meaning."
            ),
            next_steps=(
                "Remove the key from the recipe's generation section; put "
                "provider-specific knobs under generation.extra_body instead.",
            ),
        ),
    ),
    (
        ("unknown", "recipe.yaml"),
        ErrorContext(
            category="Unknown recipe key",
            why=(
                "recipe.yaml is a curated surface: a misspelled or removed key used to "
                "be silently dropped, so the saved recipe never matched the file."
            ),
            next_steps=(
                "Fix or remove the named key in the file.",
            ),
        ),
    ),
    (
        ("is refused for api_format",),
        ErrorContext(
            category="Format does not handle this control",
            why=(
                "Every curated control is either translated exactly for the recipe's "
                "API format or refused; a refused control would otherwise be silently "
                "dropped from the request."
            ),
            next_steps=(
                "Clear the named setting, or choose another API format.",
                "To change the format of a saved recipe: "
                "`genmaster recipe update PROJECT RECIPE --api-format FORMAT --model MODEL "
                "--api-key-env VARIABLE`. If the recipe has a base URL, add --base-url URL "
                "or --clear-base-url.",
            ),
        ),
    ),
    (
        ("schema reference",),
        ErrorContext(
            category="Schema reference that leads nowhere",
            why=(
                "GenMaster checks every response against this schema. With a reference it "
                "cannot follow, the responses would be paid for and could not be checked."
            ),
            next_steps=(
                "Correct the schema file.",
                "Saved recipe: save the corrected file with `genmaster recipe update "
                "PROJECT RECIPE --structured-output --schema FILE`.",
                "Existing run: start a new run after that; a run keeps the schema it was "
                "made with.",
            ),
        ),
    ),
    (
        ("strict_schema requires structured output",),
        ErrorContext(
            category="strict_schema without structured output",
            why=(
                "Strict mode is a property of a structured-output request; without a "
                "schema there is nothing to enforce."
            ),
            next_steps=(
                "Enable structured output with a schema file, or clear strict_schema.",
            ),
        ),
    ),
    (
        ("parameter contract",),
        ErrorContext(
            category="Run predates the current parameter contract",
            why=(
                "A frozen run is never reinterpreted under newer adapter rules; its "
                "artifacts stay readable and exportable."
            ),
            next_steps=("Create a new run from the recipe; the old run stays untouched.",),
        ),
    ),
)


def _infer_error_context(message: str) -> ErrorContext | None:
    lowered = message.lower()
    for substrings, context in _ERROR_MESSAGE_TRIGGERS:
        if all(substring in lowered for substring in substrings):
            return context
    return None


def failure_context(
    evidence: OperationalError | None, message: str | None, **known: str | None
) -> ErrorContext | None:
    """Advice on one failure: what its evidence settles, else its own message, else its kind."""
    context = _advice(evidence, message)
    if context is None:
        return None
    if evidence is not None:
        known = {"project": evidence.project, "run": evidence.run, **known}
    return complete_context(context, **known)


def complete_context(context: ErrorContext, **known: str | None) -> ErrorContext:
    """Fill in the commands of this advice; what ``known`` lacks comes from the command line."""
    typed = given_names()
    steps = context.next_steps
    if typed.unsaved_recipe:
        steps = tuple(step for step in steps if " RECIPE" not in step)
    names = {
        "PROJECT": known.get("project") or typed.project,
        "RUN": known.get("run") or typed.run,
        "RECIPE": known.get("recipe") or typed.recipe,
    }
    return replace(context, next_steps=tuple(fill_commands(step, names) for step in steps))


def _advice(evidence: OperationalError | None, message: str | None) -> ErrorContext | None:
    specific = _infer_error_context(message or "")
    if evidence is None:
        return specific
    if evidence.kind == "provider_failure" and evidence.required_permission is None:
        if specific is not None:
            return specific
        if evidence.provider_status_code in {401, 403} or "api key not valid" in (
            message or ""
        ).lower():
            return ErrorContext(
                "Provider refused the key",
                "The key is wrong or expired, or it may not use this model or address. A key "
                "saved in the project's .env is used before one in your shell.",
                (
                    "Set the key with "
                    "`genmaster project configure PROJECT --section api-key`.",
                ),
            )
        if (
            evidence.dispatch_certainty == "unknown"
            and evidence.provider_status_code is None
            and "timeout" in (evidence.provider_error_type or "").lower()
        ):
            return ErrorContext(
                "The response did not arrive in time",
                "GenMaster stopped waiting. The provider may have gone on working, so this row "
                "may already be charged.",
                (
                    "To wait longer, preview a resume with "
                    "`genmaster run resume PROJECT RUN --timeout-seconds N --dry-run`. For later "
                    "runs, use `genmaster recipe update PROJECT RECIPE --timeout-seconds N`.",
                ),
            )
    return _operational_error_context(evidence)


def _operational_error_context(evidence: OperationalError) -> ErrorContext | None:
    """Explain ownership and retry evidence without interpreting message substrings."""
    if evidence.kind == "batch_ownership":
        return ErrorContext(
            "Provider batch owns these jobs",
            f"The persisted batch state is {evidence.batch_state}. "
            "Local mutation cannot release provider ownership.",
            (),
        )
    if evidence.kind == "contract_version":
        return ErrorContext(
            "Run predates the current parameter contract",
            "Frozen artifacts stay readable; dispatch requires a new run.",
            ("Create a new run from the corrected recipe.",),
        )
    if evidence.required_permission == "--abandon-batch --yes":
        return ErrorContext(
            "Provider batch ownership",
            "Existing batch work may already be paid for. Recover or reconcile "
            "it before considering the separate abandonment attestation.",
            (),
        )
    if evidence.retry_safety == "resend_safe":
        return ErrorContext(
            "Request did not reach the provider",
            "Connect-stage evidence proves no request bytes were sent.",
            (),
        )
    if evidence.retry_safety == "not_retryable" and evidence.provider_subtype == "permanent":
        return ErrorContext(
            "Provider rejected the request",
            "The request was refused. Correct the named configuration "
            "problem before requesting another execution.",
            (),
        )
    return None


def app_error_context(error: AppError) -> ErrorContext | None:
    known = {name: str(error.details[name]) for name in ("project", "run", "recipe")
             if error.details.get(name)}
    return failure_context(error.operational_error, error.message, **known)


def error_next_steps(error: AppError) -> list[str]:
    if error.next_steps:
        return error.next_steps
    details = error.details
    project = str(details.get("project", "PROJECT"))
    run = str(details.get("run", "RUN"))
    if error.code == PROJECT_NOT_FOUND:
        return [command("project", "list")]
    if error.code == RECIPE_NOT_FOUND:
        return [command("recipe", "list", project)]
    if error.code in {RUN_NOT_FOUND, AMBIGUOUS_RUN}:
        return [command("run", "list", project)]
    if error.code == MISSING_KEY:
        if "project" in details:
            return [command("project", "configure", project, "--section", "api-key")]
        # No project to point at (e.g. a one-shot's project does not exist yet):
        # the message itself names the variable and both remedies.
        return []
    if error.code == ACTIVE_OR_UNCERTAIN_BATCH:
        return [command("run", "batch-collect", project, run)]
    return []


def render_app_error(error: AppError) -> None:
    screen = HumanScreen("GenMaster · Error").warning(error.message)
    context = app_error_context(error)
    if context is not None:
        screen.group(KvGroup(context.category, [("Why it matters", context.why)]))
    steps: list[str | NextStep] = []
    if context is not None:
        steps.extend(context.next_steps)
    steps.extend(NextStep("Run:", command) for command in error_next_steps(error))
    if steps:
        screen.next_steps(steps)
    screen.render()


def build_root_help_text() -> str:
    return dedent(
        """
        \b
        Repeatable CSV generation follows this model:
          Project -> Recipe -> Sample Set -> Run -> Job -> Attempt

        Guided routes collect input in an interactive terminal: setup, project configure,
        recipe configure, and run resolve. Atomic routes take explicit arguments and flags;
        execution routes use --dry-run to preview provider work, while
        --yes/--force/--allow-partial grant their named permission. JSONL output never grants
        permission.

        \b
        Global options go before the command, for example:
          genmaster --workspace ./genmaster --output jsonl --no-input run start demo --dry-run

        \b
        Start with setup or explicit project and recipe commands. Drill down incrementally:
          genmaster project --help
          genmaster run start --help
        Every action help includes its options and copy-pasteable examples.
        """
    ).strip()
