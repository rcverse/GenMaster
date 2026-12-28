"""Semantic interactive prompts for GenMaster CLI flows."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from shutil import get_terminal_size
from typing import Any, cast

import typer
from InquirerPy import inquirer as _inquirer
from InquirerPy.base.complex import BaseComplexPrompt
from InquirerPy.base.control import Choice
from InquirerPy.base.list import BaseListPrompt
from InquirerPy.base.simple import BaseSimplePrompt
from InquirerPy.prompts.input import InputPrompt
from InquirerPy.utils import InquirerPyStyle, get_style
from prompt_toolkit.formatted_text import FormattedText
from prompt_toolkit.input.typeahead import clear_typeahead
from prompt_toolkit.output.color_depth import ColorDepth
from prompt_toolkit.validation import ValidationError, Validator
from rich.cells import cell_len, set_cell_size
from rich.color import ColorType

from genmaster.app.errors import NEEDS_TERMINAL, AppError
from genmaster.cli import colours, page
from genmaster.table_input import TABLE_SUFFIXES

inquirer = cast(Any, _inquirer)
FUZZY_THRESHOLD = 11
ENTER_ANOTHER_PATH = "__enter_another_path__"


@dataclass(frozen=True)
class ChoiceItem:
    value: str
    label: str
    description: str = ""
    enabled: bool = True
    example: bool = False


def select_one(
    message: str,
    choices: Sequence[ChoiceItem],
    *,
    instruction: str = "",
    default: str | None = None,
    searchable: bool | None = None,
    step: str = "",
    fact: str | None = None,
) -> str:
    """Ask for one choice. ``fact`` names the answer; when it is empty, the caller shows it."""
    use_fuzzy = len(choices) >= FUZZY_THRESHOLD if searchable is None else searchable
    known = choices
    choices = _told_apart(choices)
    keys = "Type to search, Enter to choose." if use_fuzzy else "↑↓ to move, Enter to choose."
    prompt = _list(
        "fuzzy" if use_fuzzy else "select",
        message,
        choices,
        step=step,
        keys=f"{instruction.strip()} {keys}".strip(),
        default=default,
    )
    chosen = cast(str, _execute_prompt(prompt))
    _answered(message, fact, _labels(known, [chosen]))
    return chosen


def select_many(
    message: str,
    choices: Sequence[ChoiceItem],
    *,
    min_count: int = 1,
    instruction: str = "",
    step: str = "",
    fact: str | None = None,
) -> list[str]:
    use_fuzzy = len(choices) >= FUZZY_THRESHOLD
    known = choices
    choices = _told_apart(choices, ticks=True)
    options: dict[str, Any] = {"validate": cast(Any, _min_count_validator(min_count))}
    if use_fuzzy:
        options["multiselect"] = True
    while True:
        prompt = _list(
            "fuzzy" if use_fuzzy else "checkbox",
            message,
            choices,
            step=step,
            keys=instruction or how_to_tick(choices, "a line"),
            ticks=True,
            **options,
        )
        result = list(cast(Sequence[str], _execute_prompt(prompt)))
        # With nothing ticked, the searchable list answers with the highlighted choice.
        if not getattr(prompt, "selected_choices", result):
            result = []
        if len(result) >= min_count:
            _answered(message, fact, _labels(known, result) or "None")
            return result
        noun = "item" if min_count == 1 else "items"
        page.warn(f"Choose at least {min_count} {noun}.")


def input_text(
    message: str,
    *,
    default: str | None = None,
    validate: Callable[[str], str | None] | None = None,
    step: str = "",
    fact: str | None = None,
) -> str:
    check = cast(Any, _text_validator(validate)) if validate else None
    prompt = _typed("text", message, step=step, default=default or "", validate=check)
    typed = cast(str, _execute_prompt(prompt))
    _answered(message, fact, typed.strip() or "None")
    return typed


def input_secret(
    message: str, *, keys: str = "It stays hidden.", step: str = "", fact: str | None = None
) -> str:
    """Prompt for a secret with masked echo. A blank answer means skip."""

    secret = cast(str, _execute_prompt(_typed("secret", message, step=step, keys=keys)))
    _answered(message, fact, "typed, and not shown" if secret.strip() else "None")
    return secret


def input_number(
    message: str,
    *,
    default: int,
    minimum: int | None = None,
    maximum: int | None = None,
    fact: str | None = None,
) -> int:
    def validate(value: str) -> str | None:
        try:
            number = int(value)
        except ValueError:
            return "Enter a whole number."
        if minimum is not None and number < minimum:
            return f"Enter {minimum} or more."
        if maximum is not None and number > maximum:
            return f"Enter {maximum} or less."
        return None

    return int(input_text(message, default=str(default), validate=validate, fact=fact))


def input_filepath(
    message: str,
    *,
    validate: Callable[[Path], bool],
    error: str,
    fact: str | None = None,
) -> Path:
    check = _text_validator(lambda value: _validate_existing_path(value, validate, error))
    prompt = _typed("filepath", message, validate=cast(Any, check))
    typed = cast(str, _execute_prompt(prompt))
    _answered(message, fact, typed)
    return Path(typed).expanduser()


def select_existing_file(
    message: str, *, known_paths: Sequence[Path] = (), fact: str | None = None
) -> Path:
    """Choose a shallow file candidate or enter another terminal path."""

    return _select_existing_path(
        message,
        candidates=_shallow_candidates(lambda path: path.is_file(), known_paths),
        validate=lambda path: path.is_file(),
        error="Choose an existing file.",
        fact=fact,
    )


def select_table_file(
    message: str,
    *,
    extra: ChoiceItem | None = None,
    step: str = "",
    fact: str | None = None,
) -> Path:
    """Choose an existing CSV or Excel source file, or the extra choice by its value."""

    return _select_existing_path(
        message,
        candidates=_shallow_candidates(
            lambda path: path.is_file() and path.suffix.lower() in TABLE_SUFFIXES
        ),
        validate=lambda path: path.is_file() and path.suffix.lower() in TABLE_SUFFIXES,
        error="Choose an existing .xlsx or .csv file.",
        extra=extra,
        step=step,
        fact=fact,
    )


def choose_sheet(error: AppError) -> str:
    """Settle which sheet to use, from the refusal that lists them."""

    sheets = cast("list[str]", error.details["sheets"])
    hidden = cast("list[str]", error.details["hidden_sheets"])
    return select_one(
        "Which sheet?",
        [ChoiceItem(name, name, "hidden in Excel" if name in hidden else "") for name in sheets],
        fact="Sheet",
    )


def select_existing_folder(message: str, *, fact: str | None = None) -> Path:
    """Choose a shallow folder candidate or enter another terminal path."""

    return _select_existing_path(
        message,
        candidates=_shallow_candidates(lambda path: path.is_dir()),
        validate=lambda path: path.is_dir(),
        error="Choose an existing folder.",
        fact=fact,
    )


def select_prompt_file(
    message: str, *, known_paths: Sequence[Path] = (), fact: str | None = None
) -> Path:
    """Choose a prompt text asset."""

    return select_existing_file(message, known_paths=known_paths, fact=fact)


def select_schema_file(message: str, *, fact: str | None = None) -> Path:
    """Choose a JSON schema asset."""

    return _select_existing_path(
        message,
        candidates=_shallow_candidates(
            lambda path: path.is_file() and path.suffix.lower() == ".json"
        ),
        validate=lambda path: path.is_file() and path.suffix.lower() == ".json",
        error="Choose an existing .json schema file.",
        fact=fact,
    )


def confirm(
    message: str,
    *,
    default: bool = False,
    fact: str | None = None,
    pays_or_deletes: bool = False,
) -> bool:
    """Ask for a yes or a no, on one line.

    When the yes pays or deletes, a key pressed before the question is not an answer to it.
    """
    prompt = _made("confirm", _question("confirm", message), default=default)
    if pays_or_deletes:
        colours.settle()
        # The prompt before this one may have read them already, and kept them for the next.
        clear_typeahead(cast(Any, prompt)._session.app.input)
        colours.drop_early_keys()
    agreed = bool(_execute_prompt(prompt))
    _answered(message, fact, "Yes" if agreed else "No")
    return agreed


def how_to_tick(choices: Sequence[ChoiceItem], noun: str) -> str:
    """The searchable list reads Space as text to search for."""

    key = "Tab" if len(choices) >= FUZZY_THRESHOLD else "Space"
    return f"{key} selects {noun}. Enter accepts."


def choose_csv_fields(
    headers: list[str],
    preview_rows: list[dict[str, str]],
    defaults: list[str],
    *,
    fact: str = "Columns to send",
) -> list[str]:
    default_set = set(defaults)
    choices = [
        ChoiceItem(
            value=header,
            label=header,
            description=_preview_values(header, preview_rows),
            enabled=header in default_set,
            example=True,
        )
        for header in headers
    ]
    return select_many(
        "Which columns should be sent?",
        choices,
        min_count=0,
        instruction=f"{how_to_tick(choices, 'columns')} To send only files, select none.",
        fact=fact,
    )


def choose_recipes(recipe_names: list[str], defaults: list[str]) -> list[str]:
    default_set = set(defaults)
    choices = [
        ChoiceItem(value=name, label=name, enabled=name in default_set)
        for name in recipe_names
    ]
    return select_many(
        "Which recipes?",
        choices,
        min_count=1,
        instruction=how_to_tick(choices, "recipes"),
        fact="Recipes",
    )


def _select_existing_path(
    message: str,
    *,
    candidates: Sequence[Path],
    validate: Callable[[Path], bool],
    error: str,
    extra: ChoiceItem | None = None,
    step: str = "",
    fact: str | None = None,
) -> Path:
    names = [path.name for path in candidates]

    def beside(path: Path) -> str:
        """Its folder, when another file here has the same name."""
        return f"in {page.from_home(str(path.parent))}" if names.count(path.name) > 1 else ""

    selected = select_one(
        message,
        [
            *(ChoiceItem(str(path), path.name, beside(path)) for path in candidates),
            *([extra] if extra else []),
            ChoiceItem(ENTER_ANOTHER_PATH, "Enter another path"),
        ],
        searchable=len(candidates) >= FUZZY_THRESHOLD,
        step=step,
        fact="",
    )
    if selected == ENTER_ANOTHER_PATH:
        return input_filepath(message, validate=validate, error=error, fact=fact)
    if not extra or selected != extra.value:
        path = Path(selected)
        shown = page.from_home(selected) if beside(path) else page.named(path.name)
        _answered(message, fact, shown)
    return Path(selected)


def _shallow_candidates(
    predicate: Callable[[Path], bool], known_paths: Sequence[Path] = ()
) -> list[Path]:
    candidates = [path for path in Path.cwd().iterdir() if predicate(path)]
    candidates.extend(path for path in known_paths if predicate(path))
    return sorted(set(candidates), key=lambda path: (path.name.casefold(), str(path)))


def _validate_existing_path(
    value: str,
    validate: Callable[[Path], bool],
    error: str,
) -> str | None:
    if not value.strip():
        return "Path is required."
    path = Path(value).expanduser()
    if not path.exists():
        return "Path does not exist."
    if not validate(path):
        return error
    return None


def stdin_is_interactive() -> bool:
    """True when a prompt can actually be read from a terminal."""

    return sys.stdin.isatty()


def stdout_is_terminal() -> bool:
    """True when a person can watch a screen being redrawn."""

    return sys.stdout.isatty()


def _min_count_validator(min_count: int) -> Callable[[list[str]], bool | str]:
    def validate(values: list[str]) -> bool | str:
        if len(values) < min_count:
            noun = "item" if min_count == 1 else "items"
            return f"Choose at least {min_count} {noun}."
        return True

    return validate


class Refusal(ValidationError):
    """Why an answer is refused. Shown under the question, and not at the foot of the window."""

    def __init__(self, why: str, cursor_position: int) -> None:
        super().__init__(cursor_position=cursor_position)
        self.why = why


def _text_validator(validate: Callable[[str], str | None]) -> Validator:
    """Refuse an answer with its own message; a plain callable could only say yes or no."""

    class _Refusing(Validator):
        def validate(self, document: Any) -> None:
            if (why := validate(document.text)) is not None:
                # The cursor stays after the answer; by default it jumps to the start.
                raise Refusal(why, len(document.text))

    return _Refusing()


def _preview_values(header: str, preview_rows: Sequence[dict[str, str]]) -> str:
    values: list[str] = []
    for row in preview_rows[:3]:
        value = row.get(header, "").strip()
        if value:
            values.append(value)
    if len(preview_rows) > 3:
        values.append("...")
    return " | ".join(values)


# --- How a question looks: DESIGN.md, "The terminal" ---------------------------------------------

_WIDEST_BAR = 78
_BESIDE_NAME = "   "
_FEWEST_ROWS = 3


def _labels(choices: Sequence[ChoiceItem], chosen: Sequence[str]) -> str:
    known = {choice.value: choice.label for choice in choices}
    return ", ".join(page.named(known.get(value, value)) for value in chosen)


def _told_apart(choices: Sequence[ChoiceItem], *, ticks: bool = False) -> Sequence[ChoiceItem]:
    """The list cuts a name at its edge, and long names often start alike.

    So each name that would be cut is shown whole above the question, with the number it has there.
    """
    if all(cell_len(page.named(choice.label)) <= _room(ticks) for choice in choices):
        return choices
    numbered = [
        replace(choice, label=f"{number}. {page.named(choice.label)}")
        for number, choice in enumerate(choices, start=1)
    ]
    page.say("These names are too long for the list, so here they are in full:")
    page.list_in_full(
        (number, page.named(choice.label))
        for number, choice in enumerate(choices, start=1)
        if cell_len(numbered[number - 1].label) > _room(ticks)
    )
    return numbered


def _room(ticks: bool) -> int:
    """What a choice has for its name and its description."""
    return min(_WIDEST_BAR, page.width() - 1) - _before_name(ticks)


def _before_name(ticks: bool) -> int:
    return len("› [x] ") if ticks else len("› ")


def until_accepted(ask: Callable[[], Any], check: Callable[[Any], Any]) -> Any:
    """Ask again, with the reason, while the check refuses the answer. The caller shows the fact."""

    while True:
        given = ask()  # Outside the try: a prompt that cannot be shown ends the command.
        try:
            return check(given)
        except (ValueError, OSError) as error:
            page.warn(str(error))


def _answered(message: str, fact: str | None, answer: str) -> None:
    """The question has gone from the screen, and its answer stays as a fact."""
    if fact != "":
        page.answer(fact or message, answer)


def _question(kind: str, message: str, *, step: str = "", keys: str = "") -> dict[str, str]:
    """The parts of a question, in their order, with the empty line that sets it apart."""
    room = page.width() - 3
    # A yes or no is given behind the question.
    asked = page.folded(message, room - (len(" (y/N) ") if kind == "confirm" else 0))
    parts = {"qmark": "\n?", "message": asked}
    told = ""
    if step:
        beside = cell_len(asked.rsplit("\n", 1)[-1]) + 3 + cell_len(step) <= room
        told = f"  {step}" if beside else f"\n  {step}"
    if keys:
        told += f"\n  {page.folded(keys, room)}"
    return {**parts, "instruction": told} if told else parts


def _typed(
    kind: str, message: str, *, step: str = "", keys: str = "", **options: Any
) -> object:
    """A question that is answered by typing, on a line of its own."""
    parts = _question(kind, message, step=step, keys=f"{keys} Enter to accept.".strip())
    prompt = _made(kind, parts, **options)
    if isinstance(prompt, InputPrompt):
        session = prompt._session
        session.message = lambda: _place_to_type(parts, session.default_buffer.validation_error)
        session.prompt_continuation = " " * 2
    return prompt


def _place_to_type(parts: dict[str, str], error: ValidationError | None) -> FormattedText:
    why = page.folded(error.why, page.width() - 5) if isinstance(error, Refusal) else ""
    return FormattedText([
        ("class:questionmark", parts["qmark"]),
        ("class:question", f" {parts['message']}"),
        ("class:instruction", f" {parts['instruction']}"),
        ("class:warning", f"\n⚠ {why}" if why else ""),
        ("class:questionmark", "\n\n› "),
    ])


def _list(
    kind: str,
    message: str,
    choices: Sequence[ChoiceItem],
    *,
    step: str,
    keys: str,
    ticks: bool = False,
    **options: Any,
) -> object:
    """A question with its choices under it, in two columns."""
    parts = _question(kind, message, step=step, keys=keys)
    parts["instruction"] += "\n"
    above = sum(part.count("\n") for part in parts.values()) + 1
    names = _names(choices, ticks=ticks)
    # The bar is a little wider than the widest choice, and never wraps.
    widest = max(cell_len(name) for name, _ in names) + 1
    bar = min(widest, _room(ticks)) + _before_name(ticks)
    if kind == "fuzzy":
        above += 1
        options["prompt"] = "  Search:"
    else:
        options["show_cursor"] = False
    prompt = _made(
        kind,
        parts,
        choices=[
            Choice(value=choice.value, name=name, enabled=choice.enabled)
            for choice, (name, _) in zip(choices, names, strict=True)
        ],
        max_height=max(_FEWEST_ROWS, get_terminal_size().lines - above - 1 - page.lines_to_keep()),
        **options,
    )
    if isinstance(prompt, BaseListPrompt):
        control = cast(Any, prompt.content_control)
        beside = {choice.value: at for choice, (_, at) in zip(choices, names, strict=True)}
        control._get_hover_text = lambda row: _row(control, row, beside, ticks=ticks, bar=bar)
        control._get_normal_text = lambda row: _row(control, row, beside, ticks=ticks)
    return prompt


def _names(choices: Sequence[ChoiceItem], *, ticks: bool) -> list[tuple[str, int]]:
    """Each choice on one line, and where its description begins. A search reads all of it."""
    room = _room(ticks)
    labels = [page.named(choice.label) for choice in choices]
    # Descriptions stand beyond every name, unless one name is so long that it would leave no room.
    most = room * 3 // 5
    column = max((size for name in labels if (size := cell_len(name)) <= most), default=most)
    names = []
    for label, choice in zip(labels, choices, strict=True):
        name, at = label, len(label)
        if choice.description:
            if cell_len(label) < column:
                name = set_cell_size(label, column)
            at = len(name)
            example = "e.g. " if choice.example else ""
            name += f"{_BESIDE_NAME}{example}{page.printable(page.flat(choice.description))}"
        names.append((name, at))
    return names


def _row(
    control: Any, row: dict[str, Any], beside: dict[str, int], *, ticks: bool, bar: int = 0
) -> list[tuple[str, str]]:
    """One choice. A bar as wide as the list marks the one that Enter takes."""
    here = bar > 0
    ground = "class:here" if here else ""
    drawn = [(ground, "› " if here else "  ")]
    if ticks:
        # A search answers with copies of the choices, and the ticks stay on the first ones.
        ticked = control.choices[row["index"]] if "index" in row else row
        drawn.append((ground, "[x] " if ticked["enabled"] else "[ ] "))
    if here:
        drawn.append(("[SetCursorPosition]", ""))
    name, found = row["name"], set(row.get("indices") or ())
    if cell_len(name) > (room := _room(ticks)):
        name = f"{set_cell_size(name, room - 1).rstrip()}…"
    for index, character in enumerate(name):
        style = ground or ("class:instruction" if index >= beside[row["value"]] else "")
        drawn.append((f"{style} class:found" if index in found else style, character))
    if here:
        used = sum(cell_len(text) for _, text in drawn)
        drawn.append((ground, " " * (bar - used)))
    return drawn


def _made(kind: str, parts: dict[str, str], **options: Any) -> object:
    prompt = getattr(inquirer, kind)(style=_prompt_style(), **parts, **options)
    if isinstance(prompt, BaseSimplePrompt):
        # An answered question goes, with the lines around it; the page shows the answer.
        window = prompt.application if isinstance(prompt, BaseComplexPrompt) else (
            cast(Any, prompt)._session.app
        )
        window.erase_when_done = True
    return prompt


def _prompt_style() -> InquirerPyStyle:
    choice, label, warning = (_colour(name) for name in ("choice", "label", "warning"))
    return get_style(
        {
            "questionmark": choice,
            "question": "bold",
            "instruction": label,
            "here": _bar(),
            "found": "underline",
            "fuzzy_prompt": label,
            "fuzzy_info": label,
            "warning": warning,
            "validation-toolbar": "noreverse bg:default",
            "skipped": label,
        }
    )


def _bar() -> str:
    """The page's bar, as prompt_toolkit writes it. Without colour it is bold only."""
    if page.console().color_system is None:
        return "bold"
    here = page.console().get_style("gm.here")
    if here.reverse or here.color is None or here.bgcolor is None:
        return "bold reverse"
    return f"bold {here.color.get_truecolor().hex} bg:{here.bgcolor.get_truecolor().hex}"


def _colour(name: str) -> str:
    """One of the page's colours, as prompt_toolkit writes it."""
    console = page.console()
    colour = console.get_style(f"gm.{name}").color
    if console.color_system is None or colour is None or colour.is_default:
        return ""
    if colour.type is ColorType.STANDARD:
        return f"ansi{colour.name.replace('_', '')}"
    if colour.type is ColorType.TRUECOLOR:
        # Its own default is 256 colours, whose nearest ones can be too faint.
        os.environ.setdefault("PROMPT_TOOLKIT_COLOR_DEPTH", ColorDepth.TRUE_COLOR.value)
    return colour.get_truecolor().hex


def _execute_prompt(prompt: object) -> object:
    if not stdin_is_interactive():
        raise AppError(
            NEEDS_TERMINAL,
            "This prompt needs an interactive terminal. Run the command in a terminal, or "
            "see its --help for flags that avoid the prompt.",
        )
    try:
        execute = getattr(prompt, "execute")
        colours.settle()
        return execute()
    except (KeyboardInterrupt, EOFError):
        page.warn("Cancelled")
        raise typer.Exit(code=1) from None
