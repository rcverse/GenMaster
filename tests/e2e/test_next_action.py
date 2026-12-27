"""The next step GenMaster names for a run, on every command that names one."""

from __future__ import annotations

import json
import shlex
from pathlib import Path
from typing import Any

import pytest

from genmaster.app import resolution
from tests.e2e import fake_gemini, fake_provider
from tests.e2e.operator_cli import Operator


def _run(operator: Operator, *options: object) -> Path:
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"], ["ROW-3"]])
    assert operator.recipe("demo", "title").exit_code == 0
    plan_id = operator.preview("run", "start", "demo", *options)
    return Path(operator.data("run", "apply", "--id", plan_id, "--yes")["run_path"])


def _skip(operator: Operator, run: Path, job: str) -> dict[str, Any]:
    return operator.data("run", "skip", "demo", run.name, job, "--reason", "Not needed.")


def _named(operator: Operator, run: Path) -> set[str | None]:
    """The next action from each place that gives one; they should agree."""
    listed = next(
        item for item in operator.data("run", "list", "demo") if item["run_name"] == run.name
    )
    return {
        operator.data("run", "status", "demo", run.name)["summary"]["next_action"],
        listed["next_action"],
        resolution.show_resolution(operator.workspace, "demo", run.name).next_action,
    }


def _plan_of(run: Path) -> str:
    return json.loads((run / "run.json").read_text())["approval"]["plan_id"]


def _shown(text: str) -> str | None:
    """The next action on a screen; None when it stands among what is not set."""
    for line in text.splitlines():
        if "Next action" in line:
            return line.split("Next action", 1)[1].strip()
    assert "next action" in " ".join(text.split("Not set", 1)[1].split())
    return None


def test_unsent_rows_beside_an_accepted_failure_are_resumed(operator: Operator) -> None:
    fake_provider.SCRIPT["ROW-2"] = {"kind": "ok", "text": "Cut o", "finish_reason": "length"}
    run = _run(operator, "--limit", 2)
    assert _named(operator, run) == {"resolve"}

    accepted = operator.data(
        "run", "accept", "demo", run.name, "0002", "attempt_001", "--reason", "Good enough."
    )

    assert accepted["next_action"] == "resume"
    assert _named(operator, run) == {"resume"}


def test_a_failure_without_a_chosen_response_is_resolved_first(operator: Operator) -> None:
    fake_provider.SCRIPT["ROW-1"] = {"kind": "http_error", "status": 400, "message": "no"}
    run = _run(operator, "--limit", 2)

    assert _named(operator, run) == {"resolve"}
    assert _shown(operator.ok("run", "status", "demo", run.name).stdout) == "resolve"


def test_a_run_with_every_row_skipped_names_no_next_step(operator: Operator) -> None:
    run = _run(operator, "--limit", 1)
    for job in ("0001", "0002"):
        _skip(operator, run, job)
    assert _named(operator, run) == {"resume"}

    skipped = _skip(operator, run, "0003")

    assert (skipped["run_state"], skipped["next_action"]) == ("complete", None)
    assert _named(operator, run) == {None}
    view = resolution.show_resolution(operator.workspace, "demo", run.name)
    assert view.actions == ["exit"]
    screen = operator.ok("run", "status", "demo", run.name).stdout
    assert _shown(screen) is None
    assert "→ Next" not in screen


def test_bringing_back_the_last_skipped_row_is_an_undo_and_not_a_next_step(
    operator: Operator,
) -> None:
    run = _run(operator, "--limit", 1)
    for job in ("0002", "0003"):
        _skip(operator, run, job)

    screen = operator.ok("run", "skip", "demo", run.name, "0001", "--reason", "Not needed.").stdout

    assert _shown(screen) is None
    assert "→ Next" not in screen
    undo = screen[screen.index("Undo") :]
    assert f"run accept demo {run.name} 0001 attempt_001 --reason TEXT" in undo


def test_one_response_among_skipped_rows_is_exported(operator: Operator) -> None:
    run = _run(operator, "--limit", 1)
    for job in ("0002", "0003"):
        _skip(operator, run, job)

    assert _named(operator, run) == {"export"}


@pytest.mark.parametrize("ending", ["JOB_STATE_FAILED", "JOB_STATE_EXPIRED", "JOB_STATE_CANCELLED"])
def test_a_batch_that_ended_without_results_is_resumed(
    operator: Operator, batch_run: Path, ending: str
) -> None:
    held = operator.ok("run", "status", "demo", batch_run.name).stdout
    assert _shown(held) == "batch-collect"
    assert f"run batch-collect demo {batch_run.name} --wait" in held
    fake_gemini.end_batches(ending)

    collected = operator.data("run", "batch-collect", "demo", batch_run.name)

    assert collected["summary"]["job_counts"] == {"pending": 2}
    assert collected["summary"]["next_action"] == "resume"
    assert _named(operator, batch_run) == {"resume"}
    for screen in (
        operator.ok("run", "status", "demo", batch_run.name).stdout,
        operator.cli("run", "batch-collect", "demo", batch_run.name).stdout,
    ):
        assert _shown(screen) == "resume"
        assert "batch-collect demo" not in screen
    # Google received these rows, so no screen may call them unsent.
    again = operator.ok("run", "apply", "--id", _plan_of(batch_run)).stdout
    assert "Preview the rows still pending" in again
    assert "not yet sent" not in again


def test_a_refused_batch_sends_the_operator_to_a_resume_preview(
    operator: Operator, batch_run: Path
) -> None:
    fake_gemini.BATCH_CREATE_ERROR = {"status": 400, "message": "quota is used up"}
    plan_id = operator.preview("run", "start", "demo", "--batch")

    refused = operator.cli("run", "apply", "--id", plan_id, "--yes")

    assert refused.exit_code == 1, refused.output
    assert "submission_failed" in refused.stdout
    assert "failed rows" not in refused.stdout
    run = next(
        item["run_name"]
        for item in operator.data("run", "list", "demo")
        if item["run_name"] != batch_run.name
    )
    assert f"run resume demo {run} --dry-run" in refused.stdout
    assert operator.preview("run", "resume", "demo", run)


@pytest.mark.parametrize("command", ["apply", "start", "one-shot", "resume"])
def test_a_result_with_answers_names_the_command_that_shows_them(
    operator: Operator, command: str
) -> None:
    run = _run(operator, "--limit", 1)
    if command == "apply":
        plan_id = operator.preview("run", "start", "demo", "--limit", 1)
        shown = operator.ok("run", "apply", "--id", plan_id, "--yes").output
    elif command == "start":
        shown = operator.ok("run", "start", "demo", "--limit", 1, "--yes").output
    elif command == "resume":
        shown = operator.ok("run", "resume", "demo", run.name, "--yes").output
    else:
        shown = operator.ok("run", "one-shot", "--data", operator.root / "demo.csv",
                            "--recipe-name", "solo", *operator.recipe_options("title"),
                            "--yes").output
    lines = [line.strip() for line in shown.splitlines()]
    [named] = [line for line in lines if line.startswith("genmaster") and "--answers" in line]
    words = shlex.split(named)
    project, name = words[-3], words[-2]

    answers = operator.ok("run", "inspect", project, name, "--answers").output
    assert "summary::" in answers


def test_a_result_without_answers_names_no_command_that_shows_them(operator: Operator) -> None:
    fake_provider.SCRIPT["ROW-1"] = {"kind": "http_error", "status": 400, "message": "no"}
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0

    shown = operator.ok("run", "start", "demo", "--yes").output

    assert "--answers" not in shown and "run resolve" in shown
