"""Clearing and adding project settings, and what a saved column order does to an export."""

from __future__ import annotations

import csv
import json
import shlex
from pathlib import Path
from typing import Any

import pytest

from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator

SCHEMA = {
    "type": "object",
    "properties": {"summary": {"type": "string"}, "label": {"type": "string"}},
    "required": ["summary", "label"],
    "additionalProperties": False,
}


def export_settings(operator: Operator) -> dict[str, Any]:
    return operator.data("project", "show", "demo")["config"]["export"]


def test_every_optional_project_setting_can_be_cleared(operator: Operator) -> None:
    operator.project("demo", [["title", "how"], ["ROW-1", ""]])
    empty = operator.data("project", "show", "demo")["config"]
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("sample-set", "create", "demo", "pilot", "--rows", "1")
    operator.ok(
        "project", "update", "demo", "--default-recipe", "summary", "--default-sample-set",
        "pilot", "--recipe-field", "how", "--source-column", "title", "--generated-column",
        "response_text", "--column-order", "title", "--display-name", "title=Title",
    )

    refused = operator.data("project", "update", "demo", "--clear-default-recipe")
    assert "Clear the recipe column first" in refused["message"]
    both = operator.data("project", "update", "demo", "--clear-column-order", "--column-order", "x")
    assert "Cannot set and clear" in both["message"]

    operator.ok(
        "project", "update", "demo", "--clear-default-recipe", "--clear-default-sample-set",
        "--clear-recipe-field", "--clear-source-columns", "--clear-generated-columns",
        "--clear-column-order", "--clear-display-names",
    )
    assert operator.data("project", "show", "demo")["config"] == empty


def test_display_name_adds_to_the_saved_names(operator: Operator) -> None:
    operator.project("demo", [["title", "how"], ["ROW-1", ""]])
    operator.ok("project", "update", "demo", "--display-name", "title=Title",
                "--display-name", "how=How")
    operator.ok("project", "update", "demo", "--display-name", "how=Method")
    operator.ok("project", "update", "demo", "--display-name", "summary=Summary")

    assert export_settings(operator)["display_names"] == {
        "title": "Title", "how": "Method", "summary": "Summary",
    }


@pytest.fixture
def run(operator: Operator) -> Path:
    operator.project("demo", [["title", "year"], ["ROW-1", "2020"]])
    assert operator.recipe("demo", "title", schema=SCHEMA).exit_code == 0
    return operator.run("demo")


def headers(operator: Operator, run: Path, *options: object) -> list[str]:
    result = operator.data("run", "export", "demo", run.name, "--format", "csv", *options)
    assert "export_path" in result, result
    with open(result["export_path"], newline="") as handle:
        return next(csv.reader(handle))


def test_a_saved_project_order_puts_the_columns_that_are_there_in_order(
    operator: Operator, run: Path
) -> None:
    operator.ok("project", "update", "demo", "--column-order", "label", "--column-order", "year",
                "--column-order", "gone")

    assert headers(operator, run) == [
        "label", "year", "title", "summary", "genmaster_status",
    ]
    assert headers(operator, run, "--generated-column", "summary") == [
        "year", "title", "summary", "genmaster_status",
    ]
    assert headers(operator, run, "--source-column", "title") == [
        "label", "title", "summary", "genmaster_status",
    ]


def test_an_order_given_to_the_export_still_sets_the_exact_columns(
    operator: Operator, run: Path
) -> None:
    operator.ok("project", "update", "demo", "--column-order", "label")

    assert headers(operator, run, "--column-order", "title") == ["title"]
    refused = operator.data("run", "export", "demo", run.name, "--column-order", "gone")
    assert "Unknown column_order entries: gone" in refused["message"]


def test_a_saved_run_selection_repeats_and_takes_a_later_column(
    operator: Operator, run: Path
) -> None:
    saved = ["--column-order", "summary", "--column-order", "title"]
    assert headers(operator, run, *saved, "--save-override") == ["summary", "title"]

    # A saved order that does not name the status column is followed by it.
    status = "genmaster_status"
    assert headers(operator, run) == ["summary", "title", status]
    assert headers(operator, run, "--source-column", "year") == ["summary", "year", status]
    assert headers(operator, run, "--generated-column", "label") == ["title", "label", status]
    # A column that was left out can be asked for again.
    assert headers(operator, run, "--column-order", "label", "--column-order", "year") == [
        "label", "year",
    ]


def test_a_run_selection_without_source_columns_stays_without_them(
    operator: Operator, run: Path
) -> None:
    headers(operator, run, "--column-order", "summary", "--save-override")

    assert headers(operator, run) == ["summary", "genmaster_status"]
@pytest.mark.parametrize("given, column, heading", [
    ("a=b=Title", "a=b", "Title"),
    ("a=b=c=d", "a=b", "c=d"),
    ("a=Short", "a", "Short"),
    ("made=up=Made", "made=up", "Made"),
])
def test_a_column_whose_name_holds_an_equals_sign_gets_its_heading(
    operator: Operator, given: str, column: str, heading: str
) -> None:
    operator.project("demo", [["title", "a", "a=b"], ["ROW-1", "A", "B"]])
    schema = {"type": "object", "properties": {"made=up": {"type": "string"}},
              "required": ["made=up"], "additionalProperties": False}
    fake_provider.SCRIPT["ROW-1"] = {"kind": "ok", "text": '{"made=up": "M"}'}
    assert operator.recipe("demo", "title", schema=schema).exit_code == 0
    run = operator.run("demo").name
    export = ["run", "export", "demo", run, "--format", "jsonl"]

    once = json.loads(Path(operator.data(*export, "--display-name", given)["export_path"])
                      .read_text())
    operator.ok("project", "update", "demo", "--display-name", given)
    saved = json.loads(Path(operator.data(*export)["export_path"]).read_text())

    assert once == saved
    assert once[heading] == {"a": "A", "a=b": "B", "made=up": "M"}[column]
    assert column not in once
    assert export_settings(operator)["display_names"] == {column: heading}


def test_a_refused_partial_export_gives_the_command_that_works(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    started = operator.data("run", "start", "demo", "--limit", "1", "--yes")
    run = Path(started["run_path"]).name

    refused = operator.data("run", "export", "demo", run)
    shown = operator.cli("run", "export", "demo", run).output

    [step] = refused["next_steps"]
    assert (refused["details"]["project"], refused["details"]["run"]) == ("demo", run)
    words = shlex.split(step)
    assert words[0] == "genmaster" and str(operator.workspace.resolve()) in words
    assert "PROJECT" not in shown and "RUN --" not in shown and run in shown
    assert operator.ok(*words[1:]).exit_code == 0
