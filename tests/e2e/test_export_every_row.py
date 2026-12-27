"""An exported file has one record for each row of the run, and says why a response is missing."""

from __future__ import annotations

import csv
import json
import shlex
from pathlib import Path
from typing import Any

import pytest
from openpyxl import load_workbook

from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator

ROWS = ["ROW-done", "ROW-skip", "ROW-refused", "ROW-cut", "ROW-kept", "ROW-waiting"]
STATUSES = ["completed", "skipped", "failed_request", "failed_validation", "accepted", "pending"]


def _mixed_run(operator: Operator) -> str:
    """A run with one row in each state, in the order of ``STATUSES``."""
    fake_provider.SCRIPT.update(
        {
            "ROW-refused": {"kind": "http_error", "status": 400, "message": "No."},
            "ROW-cut": {"kind": "ok", "finish_reason": "length"},
            "ROW-kept": {"kind": "ok", "finish_reason": "length", "text": "cut but usable"},
        }
    )
    operator.project("demo", [["title", "note"], *([name, "n"] for name in ROWS)])
    assert operator.recipe("demo", "title").exit_code == 0
    plan_id = operator.preview("run", "start", "demo", "--limit", "5")
    run = Path(operator.data("run", "apply", "--id", plan_id, "--yes")["run_path"]).name
    operator.ok("run", "skip", "demo", run, "0002", "--reason", "by hand")
    operator.ok("run", "accept", "demo", run, "0005", "attempt_001", "--reason", "usable")
    return run


def _read(path: str) -> list[dict[str, Any]]:
    file = Path(path)
    if file.suffix == ".jsonl":
        return [json.loads(line) for line in file.read_text().splitlines()]
    if file.suffix == ".csv":
        with file.open(newline="", encoding="utf-8") as handle:
            return [dict(row) for row in csv.DictReader(handle)]
    sheet = load_workbook(file).active
    assert sheet is not None
    header, *rows = sheet.iter_rows(values_only=True)
    return [dict(zip(map(str, header), row)) for row in rows]


@pytest.mark.parametrize(("format", "blank"), [("xlsx", None), ("csv", ""), ("jsonl", None)])
def test_every_row_is_there_in_order_with_its_status(
    operator: Operator, format: str, blank: str | None
) -> None:
    run = _mixed_run(operator)
    result = operator.data("run", "export", "demo", run, "--allow-partial", "--format", format)
    rows = _read(result["export_path"])
    assert [row["title"] for row in rows] == ROWS
    assert [row["genmaster_status"] for row in rows] == STATUSES
    assert list(rows[0]) == ["title", "note", "response_text", "genmaster_status"]
    assert [row["note"] for row in rows] == ["n"] * 6
    responses = [row["response_text"] for row in rows]
    assert str(responses[0]).startswith("summary::")
    assert responses[4] == "cut but usable"
    assert [responses[index] for index in (1, 2, 3, 5)] == [blank] * 4
    assert (result["rows_written"], result["rows_without_response"]) == (6, 4)
    assert result["partial"] is True
    assert result["rows_by_status"] == dict.fromkeys(STATUSES, 1)


def test_the_screen_counts_the_rows_it_wrote(operator: Operator) -> None:
    run = _mixed_run(operator)
    shown = operator.ok("run", "export", "demo", run, "--allow-partial").output
    assert (
        "6 rows written: 2 with a response, "
        "1 failed_request, 1 failed_validation, 1 pending, 1 skipped" in shown
    )
    assert "With a response" in shown and "✓ accepted 1   ✓ completed 1" in shown


def result_of_the_suggestion_is_the_file_asked_for(operator: Operator, run: str) -> bool:
    asked = ["--format", "csv", "--answered-only", "--column-order", "title",
             "--display-name", "title=Paper name"]
    [step] = operator.data("run", "export", "demo", run, *asked)["next_steps"]
    words = shlex.split(step)
    result = operator.data(*words[words.index("run"):])
    return Path(result["export_path"]).read_text().splitlines() == [
        "Paper name", "ROW-done", "ROW-kept",
    ]


def test_answered_only_is_the_file_without_the_others(operator: Operator) -> None:
    run = _mixed_run(operator)
    refused = operator.data("run", "export", "demo", run, "--answered-only")
    assert refused["code"] == "partial_export_required"
    # The command it suggests asks for the same kind of file.
    assert refused["next_steps"][0].endswith("--allow-partial --answered-only")
    assert result_of_the_suggestion_is_the_file_asked_for(operator, run)
    result = operator.data(
        "run", "export", "demo", run, "--answered-only", "--allow-partial", "--format", "jsonl"
    )
    rows = _read(result["export_path"])
    assert [row["title"] for row in rows] == ["ROW-done", "ROW-kept"]
    assert list(rows[0]) == ["title", "note", "response_text"]
    assert (result["rows_written"], result["rows_without_response"]) == (2, 0)
    named = operator.data(
        "run", "export", "demo", run, "--answered-only", "--allow-partial",
        "--column-order", "genmaster_status",
    )
    assert "--answered-only" in named["message"]


def test_an_unfinished_run_is_still_refused_and_a_skip_is_not_unfinished(
    operator: Operator,
) -> None:
    run = _mixed_run(operator)
    assert operator.data("run", "export", "demo", run)["code"] == "partial_export_required"
    for job in ("0003", "0004", "0006"):
        operator.ok("run", "skip", "demo", run, job, "--reason", "by hand")
    result = operator.data("run", "export", "demo", run)
    assert (result["partial"], result["rows_written"]) == (False, 6)


def test_a_row_that_failed_again_keeps_its_response_and_shows_the_failure(
    operator: Operator,
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo").name
    fake_provider.SCRIPT["ROW-1"] = {"kind": "http_error", "status": 400, "message": "No."}
    plan_id = operator.preview(
        "run", "resume", "demo", run, "--job", "0001", "--rerun-resolved"
    )
    operator.cli("run", "apply", "--id", plan_id, "--yes")
    result = operator.data("run", "export", "demo", run, "--format", "csv")
    (row,) = _read(result["export_path"])
    assert row["response_text"].startswith("summary::")
    assert row["genmaster_status"] == "failed_request"
    assert (result["partial"], result["rows_without_response"]) == (False, 0)


def test_the_status_column_can_be_placed_renamed_or_left_out(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo").name

    def header(*options: str) -> list[str]:
        result = operator.data("run", "export", "demo", run, "--format", "csv", *options)
        return list(_read(result["export_path"])[0])

    assert header("--column-order", "title") == ["title"]
    exact = ("--column-order", "genmaster_status", "--column-order", "title")
    assert header(*exact) == ["genmaster_status", "title"]
    assert header("--display-name", "genmaster_status=State")[-1] == "State"
    operator.ok("project", "update", "demo", "--column-order", "response_text")
    assert header() == ["response_text", "title", "genmaster_status"]
    operator.ok("project", "update", "demo", "--column-order", "genmaster_status")
    assert header() == ["genmaster_status", "title", "response_text"]


def test_data_that_already_has_a_status_column_keeps_it(operator: Operator) -> None:
    operator.project("demo", [["title", "genmaster_status"], ["ROW-1", "skipped"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo").name
    result = operator.data("run", "export", "demo", run, "--format", "csv")
    (row,) = _read(result["export_path"])
    assert (row["genmaster_status"], row["genmaster_status_2"]) == ("skipped", "completed")
    assert result["status_column"] == "genmaster_status_2"
    shown = operator.ok("run", "export", "demo", run).output
    assert "genmaster_status_2, because another column is called genmaster_status" in shown


def test_an_earlier_answer_chosen_after_a_better_one_is_accepted_not_completed(
    operator: Operator,
) -> None:
    fake_provider.SCRIPT["ROW-1"] = {"kind": "ok", "finish_reason": "length", "text": "cut"}
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo").name
    fake_provider.SCRIPT["ROW-1"] = {"kind": "ok", "text": "whole"}
    plan_id = operator.preview("run", "resume", "demo", run)
    operator.ok("run", "apply", "--id", plan_id, "--yes")
    operator.ok("run", "accept", "demo", run, "0001", "attempt_001", "--reason", "clearer")
    result = operator.data("run", "export", "demo", run, "--format", "csv")
    assert _read(result["export_path"])[0]["response_text"] == "cut"
    assert _read(result["export_path"])[0]["genmaster_status"] == "accepted"


@pytest.mark.parametrize("format", ["xlsx", "csv", "jsonl"])
def test_an_export_with_no_column_left_is_refused(operator: Operator, format: str) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo").name
    operator.ok(
        "run", "export", "demo", run, "--column-order", "genmaster_status", "--save-override"
    )
    refused = operator.data(
        "run", "export", "demo", run, "--answered-only", "--format", format
    )
    assert "only genmaster_status, which --answered-only leaves out" in refused["message"]


def test_a_heading_renamed_to_the_status_columns_name_keeps_it(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo").name
    result = operator.data(
        "run", "export", "demo", run, "--format", "csv",
        "--display-name", "title=genmaster_status",
    )
    assert list(_read(result["export_path"])[0]) == [
        "genmaster_status", "response_text", "genmaster_status_2",
    ]
