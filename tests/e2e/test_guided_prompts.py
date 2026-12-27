"""Guided commands with real prompts, answered through a pipe instead of a keyboard."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from threading import Timer

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from typer.testing import CliRunner, Result

from genmaster.cli import interaction
from genmaster.cli.app import app
from tests.e2e.operator_cli import Operator

ENTER, DOWN, SPACE, TAB, BACKSPACE = "\r", "\x1b[B", " ", "\t", "\x7f"


@pytest.fixture
def answer(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> Callable[..., Result]:
    monkeypatch.setattr("genmaster.cli.interaction.stdin_is_interactive", lambda: True)

    execute = interaction._execute_prompt

    def run(keys: list[str], *command: str) -> Result:
        """Type one entry of ``keys`` at each prompt; a prompt too many fails the test."""
        waiting = iter(keys)
        with create_pipe_input() as keyboard, create_app_session(keyboard, DummyOutput()):

            def typed(prompt: object) -> object:
                keyboard.send_text(next(waiting))
                # A prompt that refuses its answer would wait for ever; Ctrl-C ends it.
                give_up = Timer(5, keyboard.send_text, ["\x03"])
                give_up.start()
                try:
                    return execute(prompt)
                finally:
                    give_up.cancel()

            monkeypatch.setattr(interaction, "_execute_prompt", typed)
            return CliRunner().invoke(
                app,
                ["--workspace", str(operator.workspace), *command],
                env={"COLUMNS": "200", "TERM": "dumb"},
            )

    return run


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


def test_setup_asks_again_for_a_blank_project_name(
    operator: Operator, answer: Callable[..., Result]
) -> None:
    # Enter alone, then a name, the last source type (an empty source), and no recipe.
    keys = [ENTER + "demo" + ENTER, DOWN * 3 + ENTER, "n"]
    result = answer(keys, "setup")

    assert result.exit_code == 0, result.output
    assert [item["project_name"] for item in operator.data("project", "list")] == ["demo"]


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


# From the recipe's name to its columns: the name, default mode, the only file, no suffix.
_TO_COLUMNS = [ENTER, ENTER, ENTER, "n"]
# From its file columns to the end: no extra settings column, no customising, plain text, the
# suggested key variable, save, and no key stored.
_TO_THE_END = [ENTER, "n", "n", ENTER, "y", "n"]


def test_setup_makes_a_recipe_that_sends_files_and_no_column(
    operator: Operator, answer: Callable[..., Result], monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / "scans").mkdir()
    (tmp_path / "scans" / "a.txt").write_text("first scan")
    (tmp_path / "prompt.txt").write_text("Describe the file.")
    monkeypatch.chdir(tmp_path)

    # The folder as the source, then no column to send, and `attachment` as the file column.
    keys = ["demo" + ENTER, DOWN + ENTER, ENTER, "n", "y", *_TO_COLUMNS,
            ENTER, DOWN + SPACE + ENTER, *_TO_THE_END]
    result = answer(keys, "setup")

    assert result.exit_code == 0, result.output
    assert _saved_input(operator, "demo", "default") == ([], ["attachment"])
    [plan] = [item["data"] for item in operator.records(
        "run", "start", "demo", "--recipe", "default", "--dry-run") if item["event"] == "plan"]
    assert plan["attachment_forecasts"]["default"]["first_filenames"] == ["a.txt"]
    shown = operator.ok("run", "start", "demo", "--recipe", "default", "--dry-run").stdout
    assert "columns – · files from attachment" in shown, shown


def test_setup_asks_again_when_a_recipe_would_send_nothing(
    operator: Operator, answer: Callable[..., Result], monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    (tmp_path / "prompt.txt").write_text("Describe the row.")
    operator.project("demo", [["title", "file"], ["ROW-1", ""]])
    monkeypatch.chdir(tmp_path)
    (tmp_path / "demo.csv").unlink()

    keys = [*_TO_COLUMNS[1:], ENTER, ENTER, SPACE + ENTER, ENTER, *_TO_THE_END[:-1]]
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
    assert columns[0] == "Choose the columns to send"
    assert files[0] == "Which columns hold files to attach?"
    assert f"{key} selects columns" in columns[1] and f"{key} selects columns" in files[1]


@pytest.mark.parametrize(
    ("stop_at", "saved"),
    [("source type", "Nothing was saved."), ("columns", "genmaster recipe configure demo default")],
)
def test_setup_stopped_partway_names_only_what_was_saved(
    operator: Operator, answer: Callable[..., Result], monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path, stop_at: str, saved: str,
) -> None:
    (tmp_path / "prompt.txt").write_text("Describe the row.")
    monkeypatch.chdir(tmp_path)
    ctrl_c = "\x03"
    keys = ["demo" + ENTER, ctrl_c]
    if stop_at == "columns":
        named_columns = [DOWN * 2 + ENTER, "title" + ENTER]
        keys = ["demo" + ENTER, *named_columns, "y", *_TO_COLUMNS, ctrl_c]

    result = answer(keys, "setup")

    assert result.exit_code == 1, result.output
    assert saved in result.output
    assert "run start" not in result.output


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
    assert offered[-1] == ("API key variable action", ["keep", "change"])
