"""Semantic interactive prompts for GenMaster CLI flows."""

from __future__ import annotations

import os
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import typer
from InquirerPy import inquirer as _inquirer
from InquirerPy.base.control import Choice
from InquirerPy.utils import InquirerPyStyle, get_style
from prompt_toolkit.output.color_depth import ColorDepth
from prompt_toolkit.validation import ValidationError, Validator
from rich.cells import cell_len, set_cell_size
from rich.color import ColorType

from genmaster.app.errors import NEEDS_TERMINAL, AppError
from genmaster.cli import page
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
) -> str:
    use_fuzzy = len(choices) >= FUZZY_THRESHOLD if searchable is None else searchable
    labels = {_choice_name(choice): choice.label for choice in choices}
    keys = "Type to search, Enter to choose." if use_fuzzy else "↑↓ to move, Enter to choose."
    told = f"{instruction.strip()} {keys}".strip()
    return cast(
        str,
        _ask(
            "fuzzy" if use_fuzzy else "select",
            message,
            instruction=told,
            choices=_to_inquirer_choices(choices),
            # What stays on the line once the question is answered.
            transformer=lambda name: labels.get(name, name),
            default=default,
            **(_SEARCH_MARKS if use_fuzzy else _LIST_MARKS),
        ),
    )


def select_many(
    message: str,
    choices: Sequence[ChoiceItem],
    *,
    min_count: int = 1,
    instruction: str = "",
) -> list[str]:
    labels = {_choice_name(choice): choice.label for choice in choices}
    options = {
        # What stays on the line once the question is answered.
        "transformer": lambda names: ", ".join(str(labels.get(name, name)) for name in names),
        "choices": _to_inquirer_choices(choices),
        "instruction": instruction,
        "validate": cast(Any, _min_count_validator(min_count)),
    }
    if len(choices) >= FUZZY_THRESHOLD:
        ticks = {"marker": "[x] ", "marker_pl": "[ ] ", **_SEARCH_MARKS}
        prompt = _prompt("fuzzy", message, multiselect=True, **options, **ticks)
    else:
        ticks = {"enabled_symbol": "[x]", "disabled_symbol": "[ ]", **_LIST_MARKS}
        prompt = _prompt("checkbox", message, **options, **ticks)
    while True:
        result = list(cast(Sequence[str], _execute_prompt(prompt)))
        # With nothing ticked, the searchable list answers with the highlighted choice.
        if not getattr(prompt, "selected_choices", result):
            result = []
        if len(result) >= min_count:
            return result
        noun = "item" if min_count == 1 else "items"
        page.warn(f"Choose at least {min_count} {noun}.")


def input_text(
    message: str,
    *,
    default: str | None = None,
    validate: Callable[[str], str | None] | None = None,
) -> str:
    check = cast(Any, _text_validator(validate)) if validate else None
    return cast(str, _ask("text", message, default=default or "", validate=check))


def input_secret(message: str) -> str:
    """Prompt for a secret with masked echo. A blank answer means skip."""

    return cast(str, _ask("secret", message))


def input_number(
    message: str,
    *,
    default: int,
    minimum: int | None = None,
    maximum: int | None = None,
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

    check = cast(Any, _text_validator(validate))
    return int(cast(Any, _ask("number", message, default=default, validate=check)))


def input_filepath(
    message: str,
    *,
    validate: Callable[[Path], bool],
    error: str,
) -> Path:
    check = _text_validator(lambda value: _validate_existing_path(value, validate, error))
    return Path(cast(str, _ask("filepath", message, validate=cast(Any, check)))).expanduser()


def select_existing_file(
    message: str, *, known_paths: Sequence[Path] = ()
) -> Path:
    """Choose a shallow file candidate or enter another terminal path."""

    return _select_existing_path(
        message,
        candidates=_shallow_candidates(lambda path: path.is_file(), known_paths),
        validate=lambda path: path.is_file(),
        error="Choose an existing file.",
    )


def select_table_file(message: str, *, extra: ChoiceItem | None = None) -> Path:
    """Choose an existing CSV or Excel source file, or the extra choice by its value."""

    return _select_existing_path(
        message,
        candidates=_shallow_candidates(
            lambda path: path.is_file() and path.suffix.lower() in TABLE_SUFFIXES
        ),
        validate=lambda path: path.is_file() and path.suffix.lower() in TABLE_SUFFIXES,
        error="Choose an existing .xlsx or .csv file.",
        extra=extra,
    )


def choose_sheet(error: AppError) -> str:
    """Settle which sheet to use, from the refusal that lists them."""

    sheets = cast("list[str]", error.details["sheets"])
    hidden = cast("list[str]", error.details["hidden_sheets"])
    return select_one(
        "Sheet",
        [ChoiceItem(name, name, "hidden in Excel" if name in hidden else "") for name in sheets],
    )


def select_existing_folder(message: str) -> Path:
    """Choose a shallow folder candidate or enter another terminal path."""

    return _select_existing_path(
        message,
        candidates=_shallow_candidates(lambda path: path.is_dir()),
        validate=lambda path: path.is_dir(),
        error="Choose an existing folder.",
    )


def select_prompt_file(
    message: str, *, known_paths: Sequence[Path] = ()
) -> Path:
    """Choose a prompt text asset."""

    return select_existing_file(message, known_paths=known_paths)


def select_schema_file(message: str) -> Path:
    """Choose a JSON schema asset."""

    return _select_existing_path(
        message,
        candidates=_shallow_candidates(
            lambda path: path.is_file() and path.suffix.lower() == ".json"
        ),
        validate=lambda path: path.is_file() and path.suffix.lower() == ".json",
        error="Choose an existing .json schema file.",
    )


def confirm(message: str, *, default: bool = False) -> bool:
    return bool(_ask("confirm", message, default=default))


def how_to_tick(choices: Sequence[ChoiceItem], noun: str) -> str:
    """The searchable list reads Space as text to search for."""

    key = "Tab" if len(choices) >= FUZZY_THRESHOLD else "Space"
    return f"{key} selects {noun}. Enter accepts."


def choose_csv_fields(
    headers: list[str],
    preview_rows: list[dict[str, str]],
    defaults: list[str],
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
        "Choose the columns to send",
        choices,
        min_count=0,
        instruction=f"{how_to_tick(choices, 'columns')} To send only files, select none.",
    )


def choose_recipes(recipe_names: list[str], defaults: list[str]) -> list[str]:
    default_set = set(defaults)
    choices = [
        ChoiceItem(value=name, label=name, enabled=name in default_set)
        for name in recipe_names
    ]
    return select_many(
        "Choose recipes",
        choices,
        min_count=1,
        instruction=how_to_tick(choices, "recipes"),
    )


def _to_inquirer_choices(choices: Sequence[ChoiceItem]) -> list[Choice]:
    return [
        Choice(value=choice.value, name=_choice_name(choice), enabled=choice.enabled)
        for choice in choices
    ]


def _choice_name(choice: ChoiceItem) -> str:
    """The choice on one line. A list cuts what is too wide, so it is shortened here first."""
    if not choice.description:
        return choice.label
    beside = f"   e.g. {choice.description}" if choice.example else f"   {choice.description}"
    name = page.printable(f"{choice.label}{beside}").replace("\n", " ")
    room = page.width() - _BESIDE_CHOICE
    return name if cell_len(name) <= room else f"{set_cell_size(name, room - 1).rstrip()}…"


def _select_existing_path(
    message: str,
    *,
    candidates: Sequence[Path],
    validate: Callable[[Path], bool],
    error: str,
    extra: ChoiceItem | None = None,
) -> Path:
    selected = select_one(
        message,
        [
            *(ChoiceItem(str(path), path.name) for path in candidates),
            *([extra] if extra else []),
            ChoiceItem(ENTER_ANOTHER_PATH, "Enter another path"),
        ],
        searchable=len(candidates) >= FUZZY_THRESHOLD,
    )
    if selected == ENTER_ANOTHER_PATH:
        return input_filepath(message, validate=validate, error=error)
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


def _text_validator(validate: Callable[[str], str | None]) -> Validator:
    """Refuse an answer with its own message; a plain callable could only say yes or no."""

    class _Refusal(Validator):
        def validate(self, document: Any) -> None:
            if (error := validate(document.text)) is not None:
                # The cursor stays after the answer; by default it jumps to the start.
                raise ValidationError(
                    message=f"  ⚠ {error}", cursor_position=len(document.text)
                )

    return _Refusal()


def _preview_values(header: str, preview_rows: Sequence[dict[str, str]]) -> str:
    values: list[str] = []
    for row in preview_rows[:3]:
        value = row.get(header, "").strip()
        if value:
            values.append(value)
    if len(preview_rows) > 3:
        values.append("...")
    return " | ".join(values)


# The pointer stands where the text of the question starts, and the choices beside it.
_LIST_MARKS = {"pointer": "  ›"}
_SEARCH_MARKS = {"pointer": "  › ", "prompt": "  Search:"}
_BESIDE_CHOICE = 10
# These answers stand behind their question, whatever its length: a yes or no, and a key's stars.
_ANSWER_ROOM = {"confirm": len(" (y/N) "), "secret": 24}
# The prompt itself says yes or no, and shows a key as stars.
_SHOWN_THEIR_OWN_WAY = {"confirm", "secret"}


def _ask(kind: str, message: str, **options: Any) -> object:
    return _execute_prompt(_prompt(kind, message, **options))


def _prompt(kind: str, message: str, *, instruction: str = "", **options: Any) -> object:
    """One question on the page's grid, in the page's colours."""
    room = page.width() - 3
    if instruction:
        options["instruction"] = f"\n  {page.folded(instruction.strip(), room)}"
    asked = page.folded(message, room - _ANSWER_ROOM.get(kind, 0))
    if kind not in _SHOWN_THEIR_OWN_WAY:
        words = options.get("transformer", str)
        beside = room - cell_len(asked.rsplit("\n", 1)[-1])

        def answered(given: Any) -> str:
            answer = words(given)
            if cell_len(answer) <= beside:
                return answer
            return f"\n  {page.folded(answer, room)}"

        options["transformer"] = answered
    return getattr(inquirer, kind)(message=asked, style=_prompt_style(), **options)


def _prompt_style() -> InquirerPyStyle:
    choice, label, warning = (_colour(name) for name in ("choice", "label", "warning"))
    return get_style(
        {
            "questionmark": choice,
            "answermark": label,
            "question": "bold",
            "answer": choice,
            "instruction": label,
            "pointer": f"{choice} bold".strip(),
            "marker": choice,
            "checkbox": choice,
            "fuzzy_prompt": choice,
            "fuzzy_info": label,
            "fuzzy_match": f"{choice} underline".strip(),
            "validator": f"noreverse {warning}".strip(),
            "skipped": label,
        }
    )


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
        page.open_question()
        return execute()
    except (KeyboardInterrupt, EOFError):
        page.warn("Cancelled")
        raise typer.Exit(code=1) from None
