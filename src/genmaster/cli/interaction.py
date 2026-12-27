"""Semantic interactive prompts for GenMaster CLI flows."""

from __future__ import annotations

import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import typer
from InquirerPy import inquirer as _inquirer
from InquirerPy.base.control import Choice
from prompt_toolkit.validation import ValidationError, Validator

from genmaster.app.errors import NEEDS_TERMINAL, AppError
from genmaster.cli import present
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
    factory = inquirer.fuzzy if use_fuzzy else inquirer.select
    prompt = factory(
        message=message,
        choices=_to_inquirer_choices(choices),
        instruction=instruction,
        default=default,
    )
    return cast(str, _execute_prompt(prompt))


def select_many(
    message: str,
    choices: Sequence[ChoiceItem],
    *,
    min_count: int = 1,
    instruction: str = "",
) -> list[str]:
    labels = {_choice_name(choice): choice.label for choice in choices}

    def answered(names: list[str]) -> str:
        return ", ".join(labels.get(name, name) for name in names)

    options = {
        "message": message,
        # What stays on the line once the question is answered.
        "transformer": answered,
        "choices": _to_inquirer_choices(choices),
        "instruction": instruction,
        "validate": cast(Any, _min_count_validator(min_count)),
    }
    prompt = (
        inquirer.fuzzy(**options, multiselect=True)
        if len(choices) >= FUZZY_THRESHOLD
        else inquirer.checkbox(**options)
    )
    while True:
        result = list(cast(Sequence[str], _execute_prompt(prompt)))
        # With nothing ticked, the searchable list answers with the highlighted choice.
        if not getattr(prompt, "selected_choices", result):
            result = []
        if len(result) >= min_count:
            return result
        noun = "item" if min_count == 1 else "items"
        present.emit_inline_warning(f"Choose at least {min_count} {noun}.")


def input_text(
    message: str,
    *,
    default: str | None = None,
    validate: Callable[[str], str | None] | None = None,
) -> str:
    prompt = inquirer.text(
        message=message,
        default=default or "",
        validate=cast(Any, _text_validator(validate)) if validate else None,
    )
    return cast(str, _execute_prompt(prompt))


def input_secret(message: str) -> str:
    """Prompt for a secret with masked echo. A blank answer means skip."""

    prompt = inquirer.secret(message=message)
    return cast(str, _execute_prompt(prompt))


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

    prompt = inquirer.number(
        message=message,
        default=default,
        validate=cast(Any, _text_validator(validate)),
    )
    return int(cast(Any, _execute_prompt(prompt)))


def input_filepath(
    message: str,
    *,
    validate: Callable[[Path], bool],
    error: str,
) -> Path:
    prompt = inquirer.filepath(
        message=message,
        validate=cast(
            Any,
            _text_validator(
                lambda value: _validate_existing_path(value, validate, error)
            ),
        ),
    )
    return Path(cast(str, _execute_prompt(prompt))).expanduser()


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
    prompt = inquirer.confirm(message=message, default=default)
    return bool(_execute_prompt(prompt))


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
        instruction=f"\n{how_to_tick(choices, 'columns')} To send only files, select none.",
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
    if not choice.description:
        return choice.label
    if choice.example:
        return f"{choice.label} (e.g.: {choice.description})"
    return f"{choice.label} - {choice.description}"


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
                raise ValidationError(message=error, cursor_position=len(document.text))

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


def _execute_prompt(prompt: object) -> object:
    if not stdin_is_interactive():
        raise AppError(
            NEEDS_TERMINAL,
            "This prompt needs an interactive terminal. Run the command in a terminal, or "
            "see its --help for flags that avoid the prompt.",
        )
    try:
        execute = getattr(prompt, "execute")
        return execute()
    except (KeyboardInterrupt, EOFError):
        present.emit_inline_warning("Cancelled")
        raise typer.Exit(code=1) from None
