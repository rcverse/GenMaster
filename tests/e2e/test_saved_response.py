"""A process that dies as soon as a paid response is on disk, seen through the CLI."""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from genmaster.runs.state import recover_incomplete_attempts
from genmaster.runs.storage import RunPaths, RunStorage
from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator

SCHEMA = {
    "type": "object",
    "properties": {"summary": {"type": "string"}},
    "required": ["summary"],
    "additionalProperties": False,
}

# The real program, leaving without a word the moment one kind of event is on disk.
DIE_AFTER = """
import os, sys
from genmaster.runs.storage import RunStorage
append = RunStorage.append
def dying(self, event, **kwargs):
    record = append(self, event, **kwargs)
    if event == {event!r}:
        os._exit(77)
    return record
RunStorage.append = dying
from genmaster.cli.app import app
app(sys.argv[1:])
"""


def _killed_run(
    operator: Operator, event: str = "response_received", *, schema: dict[str, Any] | None = None
) -> str:
    """Start two rows one at a time; the process dies during the first."""
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    recipe = operator.recipe("demo", "title", schema=schema, extra=["--concurrency", 1])
    assert recipe.exit_code == 0, recipe.output
    plan_id = operator.preview("run", "start", "demo")
    died = subprocess.run(
        [sys.executable, "-c", DIE_AFTER.format(event=event), "--workspace",
         str(operator.workspace), "--no-input", "run", "apply", "--id", plan_id, "--yes"],
        env={**os.environ, "TEST_KEY": "dummy"}, capture_output=True, text=True, timeout=60,
    )
    assert died.returncode == 77, died.stderr
    [run] = operator.data("run", "list", "demo")
    return run["run_name"]


def _log(operator: Operator, run: str) -> Path:
    return operator.workspace / "projects/demo/runs" / run / "events.jsonl"


def _first_row(operator: Operator, run: str) -> dict[str, Any]:
    rows = operator.data("run", "inspect", "demo", run, "--answers")["rows"]
    return next(row for row in rows if row["job_id"] == "0001")


def test_a_response_saved_just_before_a_crash_is_used_and_not_sent_again(
    operator: Operator,
) -> None:
    fake_provider.SCRIPT["ROW-1"] = {"kind": "ok", "text": '{"summary": "paid for once"}'}
    run = _killed_run(operator, schema=SCHEMA)
    log = _log(operator, run)
    before = log.read_bytes()

    # Reading shows the finished row, and writes nothing.
    status = operator.data("run", "status", "demo", run)["summary"]
    assert status["job_counts"] == {"completed": 1, "pending": 1}
    assert status["next_action"] == "resume"
    row = _first_row(operator, run)
    assert row["status"] == "completed"
    assert row["answer"] == {"summary": "paid for once"}
    # The preview lists the other row only, and it is what the apply then sends.
    plan_id = operator.preview("run", "resume", "demo", run)
    assert log.read_bytes() == before
    plans = operator.records("run", "resume", "demo", run, "--dry-run")
    assert plans[0]["data"]["target_job_ids"] == ["0002"]

    resumed = operator.data("run", "apply", "--id", plan_id, "--yes")

    assert resumed["job_counts"] == {"completed": 2}
    asked = [json.dumps(call) for call in fake_provider.CALLS]
    assert sum("ROW-1" in call for call in asked) == 1
    assert sum("ROW-2" in call for call in asked) == 1
    saved = [json.loads(line) for line in log.read_text().splitlines()]
    [closed] = [event for event in saved if event["event"] == "recovered"]
    assert closed["data"]["parsed_output"] == {"summary": "paid for once"}
    out = operator.data("run", "export", "demo", run, "--format", "csv")["export_path"]
    with Path(out).open(newline="", encoding="utf-8-sig") as handle:
        assert next(csv.DictReader(handle))["summary"] == "paid for once"


@pytest.mark.parametrize(
    ("reply", "schema", "reason"),
    [
        ({"text": '{"other": 1}'}, SCHEMA, "schema validation"),
        ({"text": "Half of a sent", "finish_reason": "length"}, None, "incomplete response"),
    ],
)
def test_a_saved_response_that_fails_its_checks_is_not_passed_off_as_good(
    operator: Operator, reply: dict[str, Any], schema: dict[str, Any] | None, reason: str
) -> None:
    fake_provider.SCRIPT["ROW-1"] = {"kind": "ok", **reply}
    run = _killed_run(operator, schema=schema)

    row = _first_row(operator, run)

    assert row["status"] == "failed_validation"
    assert reason in json.dumps(row)
    status = operator.data("run", "status", "demo", run)["summary"]
    assert status["next_action"] == "resolve"
    partial = operator.cli("run", "export", "demo", run)
    assert partial.exit_code == 1
    # The export recovered the row; the answer is the same once it is written.
    assert '"recovered"' in _log(operator, run).read_text()
    assert _first_row(operator, run) == row
    assert len(fake_provider.CALLS) == 1


def test_a_crash_before_any_response_stays_uncertain(operator: Operator) -> None:
    run = _killed_run(operator, "dispatched")

    row = _first_row(operator, run)

    assert row["status"] == "failed_request"
    assert "delivery is unknown" in json.dumps(row)
    plan = operator.records("run", "resume", "demo", run, "--dry-run")[0]["data"]
    assert plan["target_job_ids"] == ["0001", "0002"]
    assert plan["possibly_billed_count"] == 1


def test_a_saved_response_is_not_judged_against_changed_files(operator: Operator) -> None:
    fake_provider.SCRIPT["ROW-1"] = {"kind": "ok", "text": '{"other": 1}'}
    run = _killed_run(operator, schema=SCHEMA)
    [schema] = (_log(operator, run).parent / "frozen").rglob("schema.json")
    schema.write_text('{"type": "object", "properties": {"other": {}}}')

    snapshot = RunStorage(_log(operator, run).parent).snapshot()

    assert snapshot.jobs[0].status == "failed_request"
    assert snapshot.attempts["0001", "attempt_001"].raw_response == '{"other": 1}'
    # Nothing closes the attempt, so restoring the file is all it takes.
    recover_incomplete_attempts(RunPaths.for_root(_log(operator, run).parent))
    schema.write_text(json.dumps(SCHEMA))
    assert _first_row(operator, run)["status"] == "failed_validation"
    assert len(fake_provider.CALLS) == 1
