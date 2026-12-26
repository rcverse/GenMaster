"""Excel, semicolon and tab files, from the command that takes them to the request they become."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from openpyxl import Workbook

from genmaster.cli import interaction
from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator

HEADERS = ["code", "when", "note"]
ROWS = [["007", "2026-12-26", "first; with a, comma"], ["012", "2026-01-03", ""]]


def _tables(root: Path) -> dict[str, Path]:
    """The same table as a comma CSV, a semicolon CSV, a tab CSV and a workbook."""

    def quoted(cell: str) -> str:
        return f'"{cell}"' if set(cell) & {",", ";"} else cell

    files: dict[str, Path] = {}
    for name, mark in (("comma", ","), ("semicolon", ";"), ("tab", "\t")):
        files[name] = root / f"{name}.csv"
        lines = [mark.join(map(quoted, row)) for row in (HEADERS, *ROWS)]
        files[name].write_text("\n".join(lines) + "\n")
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(HEADERS)
    for code, when, note in ROWS:
        sheet.append([int(code), datetime.fromisoformat(when), note or None])
        sheet.cell(sheet.max_row, 1).number_format = "000"
        sheet.cell(sheet.max_row, 2).number_format = "dd/mm/yy"
    files["excel"] = root / "excel.xlsx"
    workbook.save(files["excel"])
    return files


def _two_sheets(root: Path) -> Path:
    workbook = Workbook()
    for name, value in (("Papers", "ROW-1"), ("Notes", "ROW-9")):
        sheet = workbook.create_sheet(name)
        sheet.append(["title"])
        sheet.append([value])
    workbook.save(root / "two.xlsx")
    return root / "two.xlsx"


def _sent(command: str, operator: Operator, name: str, data: Path) -> list[Any]:
    """What each row's request said, for this file."""
    fake_provider.CALLS.clear()
    if command == "project":
        operator.ok("project", "create", name, "--data", data)
        assert operator.recipe(name, *HEADERS).exit_code == 0
        operator.run(name)
    else:
        options = operator.recipe_options(*HEADERS)
        plan_id = operator.preview(
            "run", "one-shot", "--data", data, "--recipe-name", name, *options
        )
        operator.ok("run", "apply", "--id", plan_id, "--yes")
    return sorted(json.dumps(call["messages"]) for call in fake_provider.CALLS)


@pytest.mark.parametrize("command", ["project", "one-shot"])
def test_the_same_table_sends_the_same_requests_in_every_form(
    operator: Operator, command: str
) -> None:
    files = _tables(operator.root)
    sent = {name: _sent(command, operator, name, path) for name, path in files.items()}
    assert len(sent["comma"]) == 2 and "007" in sent["comma"][0]
    assert sent["semicolon"] == sent["tab"] == sent["excel"] == sent["comma"]


def test_the_project_keeps_a_comma_csv_and_the_users_file_is_untouched(
    operator: Operator,
) -> None:
    for name, path in _tables(operator.root).items():
        before = path.read_bytes()
        operator.ok("project", "create", name, "--data", path)
        copy = operator.workspace / "projects" / name / "inputs" / "source.csv"
        assert copy.read_text().splitlines()[0] == "code,when,note"
        assert path.read_bytes() == before
        if name == "comma":
            assert copy.read_bytes() == before


def test_the_screen_and_the_json_say_what_was_found(operator: Operator) -> None:
    files = _tables(operator.root)
    shown = operator.ok("project", "create", "one", "--data", files["semicolon"]).output
    assert "2 rows, 3 columns, separated by semicolons" in shown
    shown = operator.ok("project", "create", "two", "--data", files["excel"]).output
    assert "2 rows, 3 columns, from sheet Sheet" in shown
    created = operator.data("project", "create", "three", "--data", files["tab"])
    assert len(created["table"].pop("digest")) == 64
    assert created["table"] == {
        "rows": 2, "columns": 3, "separator": "tab", "sheet": None,
        "sheet_is_hidden": False,
        "hidden_rows": 0, "hidden_columns": 0,
    }
    preview = ["run", "one-shot", "--data", files["semicolon"], "--recipe-name", "x"]
    preview += [*operator.recipe_options("code"), "--dry-run"]
    assert "2 rows, 3 columns, separated by semicolons" in operator.ok(*preview).output
    assert operator.records(*preview)[0]["data"]["table"]["separator"] == "semicolon"


def test_hidden_rows_are_sent_and_counted_on_the_screen(operator: Operator) -> None:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    for value in ("title", "ROW-1", "ROW-2", "ROW-3"):
        sheet.append([value])
    sheet.row_dimensions[3].hidden = True
    workbook.save(operator.root / "hidden.xlsx")
    shown = operator.ok(
        "project", "create", "demo", "--data", operator.root / "hidden.xlsx"
    ).output
    assert "1 row, included" in shown
    assert operator.recipe("demo", "title").exit_code == 0
    operator.run("demo")
    assert "ROW-2" in json.dumps(fake_provider.CALLS)


def test_a_script_names_the_sheet_and_the_preview_keeps_it(operator: Operator) -> None:
    book = _two_sheets(operator.root)
    refused = operator.data("project", "create", "demo", "--data", book)
    assert refused["code"] == "sheet_required"
    assert refused["details"]["sheets"] == ["Papers", "Notes"]
    assert "Papers, Notes" in refused["message"] and "--sheet" in refused["message"]
    created = operator.data("project", "create", "demo", "--data", book, "--sheet", "Notes")
    assert created["table"]["sheet"] == "Notes"

    one_shot = ["run", "one-shot", "--data", book, "--recipe-name", "x"]
    one_shot += operator.recipe_options("title")
    assert operator.data(*one_shot, "--dry-run")["code"] == "sheet_required"
    plan_id = operator.preview(*one_shot, "--sheet", "Notes", "--show-row", "1")
    operator.ok("run", "apply", "--id", plan_id, "--yes")
    assert "ROW-9" in json.dumps(fake_provider.CALLS)
    assert "ROW-1" not in json.dumps(fake_provider.CALLS)


def test_a_terminal_is_asked_which_sheet(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    from typer.testing import CliRunner

    from genmaster.cli.app import app

    offered: list[list[str]] = []

    def choose(message: str, choices: list[interaction.ChoiceItem], **options: object) -> str:
        offered.append([item.value for item in choices])
        return "Notes"

    monkeypatch.setattr(interaction, "stdin_is_interactive", lambda: True)
    monkeypatch.setattr(interaction, "select_one", choose)
    result = CliRunner().invoke(
        app,
        ["--workspace", str(operator.workspace), "project", "create", "demo",
         "--data", str(_two_sheets(operator.root))],
        env={"COLUMNS": "200"},
    )
    assert result.exit_code == 0, result.output
    assert offered == [["Papers", "Notes"]]
    assert "from sheet Notes" in result.output


@pytest.mark.parametrize("command", ["project", "one-shot"])
def test_a_file_that_cannot_be_read_says_what_to_do(operator: Operator, command: str) -> None:
    old = operator.write("table.xls", "x")

    def refuse(data: Path, *options: str) -> str:
        start = ["project", "create", "demo"]
        if command == "one-shot":
            start = ["run", "one-shot", "--recipe-name", "x", "--dry-run"]
            start += map(str, operator.recipe_options("title"))
        refused = operator.data(*start, "--data", data, *options)
        assert refused["code"] == "invalid_request"
        return refused["message"]

    assert "save it as .xlsx or CSV" in refuse(old)
    assert "missing.xlsx" in refuse(operator.root / "missing.xlsx")
    table = operator.write("t.csv", "title\nROW-1\n")
    assert "--sheet is only for an .xlsx file" in refuse(table, "--sheet", "Papers")
