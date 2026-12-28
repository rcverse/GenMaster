"""Guided commands with real prompts, answered through a pipe instead of a keyboard."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from typer.testing import Result

from genmaster.cli import interaction
from tests.e2e.operator_cli import Operator

ENTER, DOWN, SPACE, TAB, BACKSPACE = "\r", "\x1b[B", " ", "\t", "\x7f"


def test_configure_starts_with_nothing_ticked(
    operator: Operator, answer: Callable[..., Result]
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])

    result = answer([ENTER], "project", "configure", "demo", "--section", "logging")

    assert result.exit_code == 0, result.output
    assert "nothing changed" in result.output


def test_configure_defaults_works_before_any_recipe_exists(
    operator: Operator, answer: Callable[..., Result]
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])

    # Tick the default recipe, keep what it is, save.
    keys = [SPACE + ENTER, ENTER, ENTER]
    result = answer(keys, "project", "configure", "demo", "--section", "defaults")

    assert result.exit_code == 0, result.output
    assert "choices cannot be empty" not in result.output
    view = operator.data("project", "show", "demo")
    assert view["config"]["project"]["default_recipe"] is None


def test_configuring_generation_offers_the_waiting_time(
    operator: Operator, answer: Callable[..., Result]
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0

    # The generation section, its last setting, 900 in place of 120, save.
    keys = [DOWN * 2 + ENTER, DOWN * 8 + SPACE + ENTER, BACKSPACE * 3 + "900" + ENTER, "y"]
    result = answer(keys, "recipe", "configure", "demo", "summary")

    assert result.exit_code == 0, result.output
    assert "Seconds to wait for each response" in result.output
    saved = operator.data("recipe", "show", "demo", "summary")
    assert saved["config"]["generation"]["timeout_seconds"] == 900


def _saved_input(operator: Operator, project: str, recipe: str) -> tuple[list[str], list[str]]:
    columns = operator.data("recipe", "show", project, recipe)["config"]["input"]
    return columns["selected_fields"], columns["attachment_path_fields"]


# From the start of a recipe to its columns: default mode, the only file, no suffix.
_TO_COLUMNS = [ENTER, ENTER, "n"]
# From its file columns to the end: no extra settings column, no customising, plain text, the
# suggested key variable, save.
_TO_THE_END = [ENTER, "n", "n", ENTER, "y"]


def test_a_recipe_that_would_send_nothing_is_asked_about_again(
    operator: Operator, answer: Callable[..., Result], monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / "prompt.txt").write_text("Describe the row.")
    operator.project("demo", [["title", "file"], ["ROW-1", ""]])
    monkeypatch.chdir(tmp_path)
    (tmp_path / "demo.csv").unlink()

    keys = [*_TO_COLUMNS, ENTER, ENTER, SPACE + ENTER, ENTER, *_TO_THE_END]
    result = answer(keys, "recipe", "configure", "demo", "summary")

    assert result.exit_code == 0, result.output
    assert "Choose at least one column to send or one column of files." in result.output
    assert _saved_input(operator, "demo", "summary") == (["title"], [])


@pytest.mark.parametrize("width", [3, 11])
def test_editing_columns_can_leave_files_alone_and_never_nothing(
    operator: Operator, answer: Callable[..., Result], width: int
) -> None:
    headers = ["title", "file", *(f"c{number}" for number in range(width - 2))]
    operator.project("demo", [headers, ["ROW-1", *[""] * (width - 1)]])
    recipe = operator.recipe("demo", "title", extra=["--attachment-field", "file"])
    assert recipe.exit_code == 0, recipe.output

    # Columns to send: untick the one that was sent.
    keys = [ENTER, DOWN * 3 + SPACE + ENTER, TAB + ENTER, "y"]
    result = answer(keys, "recipe", "configure", "demo", "summary")
    assert result.exit_code == 0, result.output
    assert _saved_input(operator, "demo", "summary") == ([], ["file"])

    # Attachment columns: unticking the last one is refused, then the first two are chosen.
    keys = [ENTER, DOWN * 4 + SPACE + ENTER, DOWN + TAB + ENTER, TAB + TAB + ENTER, "y"]
    result = answer(keys, "recipe", "configure", "demo", "summary")
    assert result.exit_code == 0, result.output
    assert "Choose at least one column to send or one column of files." in result.output


@pytest.mark.parametrize(("width", "key"), [(3, "Space"), (11, "Tab")])
def test_both_column_questions_name_the_key_and_enter_alone_chooses_nothing(
    operator: Operator, answer: Callable[..., Result], monkeypatch: pytest.MonkeyPatch,
    width: int, key: str,
) -> None:
    headers = ["title", *(f"c{number}" for number in range(width - 1))]
    operator.project("demo", [headers, ["ROW-1", *[""] * (width - 1)]])
    assert operator.recipe("demo", "title").exit_code == 0
    told = []
    ask = interaction.select_many

    def listen(message: str, choices, **options):
        told.append((message, options.get("instruction", "")))
        return ask(message, choices, **options)

    monkeypatch.setattr(interaction, "select_many", listen)

    # Tick both column settings; keep `title`, and press Enter alone at the file columns.
    keys = [ENTER, DOWN * 3 + SPACE + DOWN + SPACE + ENTER, ENTER, ENTER, "y"]
    result = answer(keys, "recipe", "configure", "demo", "summary")

    assert result.exit_code == 0, result.output
    assert _saved_input(operator, "demo", "summary") == (["title"], [])
    columns, files = told[-2:]
    assert columns[0] == "Which columns should be sent?"
    assert files[0] == "Which columns hold files to attach?"
    assert f"{key} selects columns" in columns[1] and f"{key} selects columns" in files[1]


def test_a_recipe_for_this_computer_can_drop_its_key(
    operator: Operator, answer: Callable[..., Result]
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0

    # The generation section, its key variable, Clear, save.
    keys = [DOWN * 2 + ENTER, DOWN * 3 + SPACE + ENTER, DOWN + ENTER, "y"]
    result = answer(keys, "recipe", "configure", "demo", "summary")

    assert result.exit_code == 0, result.output
    saved = operator.data("recipe", "show", "demo", "summary")
    assert saved["config"]["generation"]["api_key_env"] is None

    # Nothing is left to ask, so the key section says why and ends.
    result = answer([], "project", "configure", "demo", "--section", "api-key")
    assert result.exit_code == 0, result.output
    assert "names no key, so it needs none" in " ".join(result.output.split())


def test_a_recipe_for_another_computer_cannot_drop_its_key(
    operator: Operator, answer: Callable[..., Result], monkeypatch: pytest.MonkeyPatch
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    remote = ["--base-url", "https://api.example.com/v1"]
    assert operator.recipe("demo", "title", extra=remote).exit_code == 0
    offered = []
    ask = interaction.select_one

    def listen(message: str, choices, **options):
        offered.append((message, [choice.value for choice in choices]))
        return ask(message, choices, **options)

    monkeypatch.setattr(interaction, "select_one", listen)
    keys = [DOWN * 2 + ENTER, DOWN * 3 + SPACE + ENTER, ENTER, "n"]
    result = answer(keys, "recipe", "configure", "demo", "summary")

    assert result.exit_code == 0, result.output
    assert offered[-1] == ("API key variable: keep or change it?", ["keep", "change"])
