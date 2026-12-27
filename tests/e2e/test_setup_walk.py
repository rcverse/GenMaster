"""`genmaster setup` as a newcomer meets it: real prompts, answered with keys, and a stand-in."""

from __future__ import annotations

import csv
import json
import re
import shlex
import subprocess
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from typer.testing import Result

from genmaster.cli import interaction
from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator

ENTER, DOWN, SPACE, CTRL_C, CLEAR = "\r", "\x1b[B", " ", "\x03", "\x15"
Answer = Callable[..., Result]


@pytest.fixture
def folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The folder a newcomer stands in: one table and nothing else."""
    here = tmp_path / "my work"
    here.mkdir()
    rows = [["id", "title", "note"], *([str(n), f"ROW-{n}", f"private {n}"] for n in range(1, 8))]
    with (here / "papers.csv").open("w", newline="") as handle:
        csv.writer(handle).writerows(rows)
    monkeypatch.chdir(here)
    for name in ("GEMINI_API_KEY", "OPENAI_API_KEY", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    return here


def _local(operator: Operator) -> list[str]:
    """Question 5 answered with the stand-in: its place in the list, its address, a model."""
    return [DOWN * 2 + ENTER, CLEAR + operator.base_url + ENTER, "stub" + ENTER]


TYPED = [ENTER, "Is this about coffee?" + ENTER]
TITLE = [DOWN + SPACE + ENTER]
FREE_TEXT = [ENTER]
SCHEMA_FILE = [DOWN + ENTER, ENTER]


def _walk(operator: Operator) -> list[str]:
    return [ENTER, *TYPED, *TITLE, *FREE_TEXT, *_local(operator), "y"]


def _apply_command(result: Result) -> list[str]:
    [line] = [line for line in result.output.splitlines() if " run apply --id " in line]
    return shlex.split(line)


def _saved(operator: Operator) -> list[str]:
    root = operator.workspace / "projects"
    return sorted(path.name for path in root.iterdir()) if root.exists() else []


def test_six_answers_end_at_a_preview_and_its_command_sends_five_rows(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    result = answer(_walk(operator), "setup")

    assert result.exit_code == 0, result.output
    assert fake_provider.CALLS == []
    screen = " ".join(result.output.split())
    assert "5 of 7 rows would be sent" in screen and "columns title · no files" in screen
    assert "Key none needed for an address on this computer" in screen
    assert f"To send these 5 rows to {operator.base_url}, run this." in screen
    assert "Nothing has been sent" in screen

    program, *words = _apply_command(result)
    assert program == "genmaster" and "--yes" not in words
    applied = operator.data(*words[2:], "--yes")

    assert applied["job_counts"] == {"completed": 5, "pending": 2}, applied
    sent = json.dumps(fake_provider.CALLS)
    assert len(fake_provider.CALLS) == 5
    assert "Is this about coffee?" in sent and "ROW-5" in sent
    assert all(call["reasoning_effort"] == "none" for call in fake_provider.CALLS)
    assert "private" not in sent and "ROW-6" not in sent


def test_what_setup_chose_is_shown_first_and_saved_as_shown(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    result = answer(_walk(operator), "setup")

    shown = result.output[: result.output.index("rows would be sent")]
    for text in ("✓ File        papers.csv", "7 rows, with the columns id, title, note",
                 "✓ Prompt      Is this about coffee?", "✓ Columns     title",
                 "✓ Comes back  Free text", "✓ Key         None needed", "Nothing is saved yet.",
                 "papers", "default", "1 at a time", "off, so that a small model",
                 "recipe configure papers default",
                 "project create --help"):
        assert text in shown, text
    project = operator.data("project", "show", "papers")
    assert project["config"]["project"]["default_recipe"] == "default"
    recipe = operator.data("recipe", "show", "papers", "default")
    assert recipe["config"]["generation"]["concurrency"] == 1
    assert recipe["config"]["generation"]["thinking_level"] == "none"
    root = Path(recipe["recipe_root"])
    assert (root / "system_prompt.txt").read_text() == "Is this about coffee?\n"
    assert not (root / "schema.json").exists()
    assert sorted(path.name for path in folder.iterdir()) == ["papers.csv"]


def test_a_schema_file_is_the_other_kind_of_answer_and_is_checked(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    schema = {"type": "object", "properties": {"topic": {"enum": ["coffee", "tea"]}},
              "required": ["topic"]}
    (folder / "topics.json").write_text(json.dumps(schema))
    fake_provider.SCRIPT["ROW-1"] = {"kind": "ok", "text": '{"topic": "tea"}'}
    fake_provider.SCRIPT["ROW-2"] = {"kind": "ok", "text": '{"topic": "milk"}'}
    for number in (3, 4, 5):
        fake_provider.SCRIPT[f"ROW-{number}"] = {"kind": "ok", "text": '{"topic": "coffee"}'}

    keys = [ENTER, *TYPED, *TITLE, *SCHEMA_FILE, *_local(operator), "y"]
    result = answer(keys, "setup")

    assert "✓ Comes back  Structured output, topics.json" in result.output
    applied = operator.data(*_apply_command(result)[3:], "--yes")
    assert applied["job_counts"] == {"completed": 4, "failed_validation": 1, "pending": 2}


def test_a_name_that_is_taken_gets_a_number(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    assert answer(_walk(operator), "setup").exit_code == 0
    before = (operator.workspace / "projects/papers/project.yaml").read_text()

    result = answer(_walk(operator), "setup")

    assert result.exit_code == 0, result.output
    assert _saved(operator) == ["papers", "papers-2"]
    assert "run apply --id" in result.output and "recipe configure papers-2" in result.output
    assert (operator.workspace / "projects/papers/project.yaml").read_text() == before


@pytest.mark.parametrize("answered", range(9))
def test_stopping_at_any_question_saves_and_sends_nothing(
    operator: Operator, answer: Answer, folder: Path, answered: int
) -> None:
    keys = _walk(operator)
    assert len(keys) == 9, "one stop for each question"

    result = answer([*keys[:answered], CTRL_C], "setup")

    assert result.exit_code == 1, result.output
    assert "Nothing was saved, and nothing was sent." in result.output
    assert "run apply" not in result.output
    assert _saved(operator) == [] and fake_provider.CALLS == []


def test_saying_no_to_the_summary_saves_nothing(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    result = answer([*_walk(operator)[:-1], "n"], "setup")

    assert result.exit_code == 0, result.output
    assert "Nothing was saved" in result.output and _saved(operator) == []


def test_a_save_that_fails_names_what_is_there(
    operator: Operator, answer: Answer, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def full_disk(request: object) -> None:
        raise ValueError("No space left.")

    monkeypatch.setattr("genmaster.app.setup.recipes.create_recipe", full_disk)

    result = answer(_walk(operator), "setup")

    assert result.exit_code == 1
    assert "Saved: project papers. Nothing was sent." in result.output
    assert "No space left." in result.output


GEMINI = [ENTER, ENTER]


def test_a_missing_key_can_be_typed_and_is_never_shown(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    keys = [ENTER, *TYPED, *TITLE, *FREE_TEXT, *GEMINI, "secret-value-1234" + ENTER, "y"]
    result = answer(keys, "setup")

    assert result.exit_code == 0, result.output
    screen = " ".join(result.output.split())
    assert "secret-value" not in screen and "1234" not in screen
    assert "GEMINI_API_KEY found in the project's .env" in screen
    assert "To send these 5 rows to Google Gemini, run this. Your provider may charge" in screen
    env = (operator.workspace / "projects/papers/.env").read_text()
    assert env == "GEMINI_API_KEY=secret-value-1234\n"


def test_no_key_says_so_and_how_to_store_one(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    keys = [ENTER, *TYPED, *TITLE, *FREE_TEXT, *GEMINI, ENTER, "y"]
    result = answer(keys, "setup")

    assert result.exit_code == 0, result.output
    assert "No key was found for GEMINI_API_KEY. Store it first" in result.output
    assert "project configure papers --section api-key" in result.output
    assert not (operator.workspace / "projects/papers/.env").exists()


def test_a_key_in_the_shell_is_not_asked_for(
    operator: Operator, answer: Answer, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "dummy-shell-key")
    openai = [DOWN + ENTER, "some-model" + ENTER]
    result = answer([ENTER, *TYPED, *TITLE, *FREE_TEXT, *openai, "y"], "setup")

    assert result.exit_code == 0, result.output
    assert "✓ Key         OPENAI_API_KEY, from your shell" in result.output
    generation = operator.data("recipe", "show", "papers", "default")["config"]["generation"]
    assert (generation["api_format"], generation["model"]) == ("openai-responses", "some-model")
    assert (generation["thinking_level"], generation["concurrency"]) == (None, 5)
    assert "Thinking" not in result.output


def test_another_service_names_its_own_key(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    other = [DOWN * 3 + ENTER, "https://api.example.com/v1" + ENTER, ENTER, "m1" + ENTER, ENTER]
    result = answer([ENTER, *TYPED, *TITLE, *FREE_TEXT, *other, ENTER, "y"], "setup")

    assert result.exit_code == 0, result.output
    generation = operator.data("recipe", "show", "papers", "default")["config"]["generation"]
    assert generation["base_url"] == "https://api.example.com/v1"
    assert generation["api_key_env"] == "EXAMPLE_API_KEY"
    assert generation["api_format"] == "openai-chat"


def test_a_folder_sends_each_file_and_asks_for_no_columns(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    (folder / "scans").mkdir()
    for name in ("a.txt", "b.txt"):
        (folder / "scans" / name).write_text(f"scan {name}")

    # A folder comes after the table; its one candidate; the prompt; free text; the model.
    keys = [DOWN + ENTER, ENTER, *TYPED, *FREE_TEXT, *_local(operator), "y"]
    result = answer(keys, "setup")

    assert result.exit_code == 0, result.output
    screen = " ".join(result.output.split())
    assert "Which columns" not in screen
    assert "2 rows would be sent" in screen and "2 files; first: a.txt, b.txt" in screen
    assert "To send these 2 rows" in screen


def test_a_prompt_file_and_a_schema_file_are_used_and_a_bad_one_is_asked_again(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    (folder / "a-prompt.txt").write_text("Judge the paper.")
    (folder / "bad.json").write_text('{"type": "object", "properties": {"title": {}}}')
    (folder / "good.json").write_text('{"type": "object", "properties": {"topic": {}}}')

    keys = [ENTER, DOWN + ENTER, ENTER, *TITLE, *SCHEMA_FILE, DOWN + ENTER,
            *_local(operator), "y"]
    result = answer(keys, "setup")

    assert result.exit_code == 0, result.output
    assert "both have 'title'" in result.output
    root = operator.workspace / "projects/papers/recipes/default"
    assert (root / "system_prompt.txt").read_text() == "Judge the paper."
    assert "topic" in (root / "schema.json").read_text()


@pytest.mark.parametrize(
    ("question", "refused"),
    [
        (2, ENTER),  # An empty prompt.
        (3, ENTER),  # No column ticked.
        (6, CLEAR + "https://api.example.com/v1" + ENTER),  # Another computer.
        (7, ENTER),  # No model.
    ],
)
def test_an_answer_that_cannot_work_is_refused_at_its_question(
    operator: Operator, answer: Answer, folder: Path, question: int, refused: str
) -> None:
    keys = _walk(operator)
    if question == 3:  # A list asks again; a line of text stays, to be corrected.
        keys.insert(question, refused)
    else:
        keys[question] = refused + CLEAR + keys[question]

    result = answer(keys, "setup")

    assert result.exit_code == 0, result.output
    assert _saved(operator) == ["papers"]
    recipe = operator.data("recipe", "show", "papers", "default")["config"]
    assert recipe["input"]["selected_fields"] == ["title"]
    assert recipe["generation"]["model"] == "stub"


def test_a_refused_answer_can_be_finished_where_it_stopped(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    keys = _walk(operator)
    keys[6] = CLEAR + "http" + ENTER + operator.base_url.removeprefix("http") + ENTER

    result = answer(keys, "setup")

    assert result.exit_code == 0, result.output
    generation = operator.data("recipe", "show", "papers", "default")["config"]["generation"]
    assert generation["base_url"] == operator.base_url


def test_without_a_terminal_setup_says_so_and_ends(tmp_path: Path) -> None:
    command = ["genmaster", "--workspace", str(tmp_path / "genmaster"), "setup"]
    done = subprocess.run(
        command, cwd=tmp_path, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=10
    )

    assert done.returncode == 1
    assert "needs an interactive terminal" in " ".join((done.stdout + done.stderr).split())
    assert not (tmp_path / "genmaster").exists()


def test_a_folder_that_grows_meanwhile_still_sends_five_and_says_so(
    operator: Operator, answer: Answer, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (folder / "scans").mkdir()
    (folder / "scans" / "a.txt").write_text("scan")
    ask = interaction.confirm

    def files_arrive(message: str, **options: Any) -> bool:
        if message == "Save this setup?":
            for number in range(6):
                (folder / "scans" / f"late-{number}.txt").write_text("scan")
        return ask(message, **options)

    monkeypatch.setattr(interaction, "confirm", files_arrive)
    keys = [DOWN + ENTER, ENTER, *TYPED, *FREE_TEXT, *_local(operator), "y"]
    result = answer(keys, "setup")

    assert result.exit_code == 0, result.output
    screen = " ".join(result.output.split())
    assert "5 of 7 rows would be sent" in screen and "To send these 5 rows" in screen


def test_rows_hidden_in_excel_are_named_before_anything_is_saved(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    from openpyxl import Workbook

    (folder / "papers.csv").unlink()
    book = Workbook()
    sheet = book.active
    assert sheet is not None
    for row in (["id", "title"], ["1", "ROW-1 hidden"], ["2", "ROW-2"]):
        sheet.append(row)
    sheet.row_dimensions[2].hidden = True
    book.save(folder / "papers.xlsx")

    result = answer([ENTER, CTRL_C], "setup")

    screen = " ".join(result.output.split())
    assert "1 row, which is included" in screen and "copy of the file" in screen
    assert _saved(operator) == []


def test_free_text_is_refused_at_its_question_when_the_table_has_its_column(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    (folder / "papers.csv").write_text("title,response_text\nROW-1,old\nROW-2,old\n")
    (folder / "good.json").write_text('{"type": "object", "properties": {"topic": {}}}')

    keys = [ENTER, *TYPED, SPACE + ENTER, *FREE_TEXT, *SCHEMA_FILE, *_local(operator), "y"]
    result = answer(keys, "setup")

    assert result.exit_code == 0, result.output
    assert "already has a column named response_text" in " ".join(result.output.split())


def test_long_column_names_that_start_alike_can_be_told_apart(
    operator: Operator, answer: Answer, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    question = "How satisfied were you with the support that you received from the team"
    names = [f"{question} before the change", f"{question} after the change"]
    (folder / "papers.csv").write_text(",".join(names) + "\nROW-1,x\nROW-2,y\n")
    offered: list[str] = []
    drawn = interaction._names

    def listen(choices: list[interaction.ChoiceItem], **options: Any) -> list[tuple[str, int]]:
        if choices[0].value == names[0]:
            offered.extend(choice.label for choice in choices)
        return drawn(choices, **options)

    monkeypatch.setattr(interaction, "_names", listen)
    monkeypatch.setattr("genmaster.cli.page.width", lambda: 80)
    keys = [ENTER, *TYPED, *TITLE, *FREE_TEXT, *_local(operator), "y"]
    result = answer(keys, "setup")

    assert result.exit_code == 0, result.output
    assert [label[:3] for label in offered] == ["1. ", "2. "]
    screen = " ".join(result.output.split())
    assert f"1. {names[0]}" in screen and f"2. {names[1]}" in screen
    fields = operator.data("recipe", "show", "papers", "default")["config"]["input"]
    assert fields["selected_fields"] == [names[1]]


def test_names_that_differ_only_in_what_is_hard_to_see_are_told_apart_to_the_end(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    """The column on the receipt and in the preview is the one that is sent."""
    names = ["cost centre", "cost  centre", "cost centre ", "cost\u00a0centre"]
    (folder / "papers.csv").write_text(",".join(names) + "\nROW-1,ROW-2,ROW-3,ROW-4\n")
    seen = ["cost centre", "“cost  centre”", "“cost centre ”", "“cost\\xa0centre”"]
    for number, shown in enumerate(seen):
        fake_provider.CALLS.clear()
        column = [DOWN * number + SPACE + ENTER]
        result = answer([ENTER, *TYPED, *column, *FREE_TEXT, *_local(operator), "y"], "setup")
        assert f"  ✓ Columns     {shown}\n" in result.output
        assert re.search(rf"^  Sends +columns {re.escape(shown)} · no files$", result.output, re.M)
        operator.data(*_apply_command(result)[3:], "--yes")
        assert f"ROW-{number + 1}" in json.dumps(fake_provider.CALLS)


@pytest.mark.parametrize(("reply", "saved"), [("y", "/v1"), ("n", "")])
def test_an_address_without_a_path_offers_the_usual_one(
    operator: Operator, answer: Answer, folder: Path, reply: str, saved: str
) -> None:
    host = operator.base_url.removesuffix("/v1")
    model = [DOWN * 2 + ENTER, CLEAR + host + ENTER, reply, "stub" + ENTER]
    result = answer([ENTER, *TYPED, *TITLE, *FREE_TEXT, *model, "y"], "setup")

    assert result.exit_code == 0, result.output
    generation = operator.data("recipe", "show", "papers", "default")["config"]["generation"]
    assert generation["base_url"] == host + saved


def test_a_local_address_does_not_promise_that_nothing_is_charged(
    operator: Operator, answer: Answer, folder: Path
) -> None:
    result = answer(_walk(operator), "setup")

    assert "Any charge depends on the program at that address." in " ".join(result.output.split())
