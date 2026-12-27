"""Messages, statuses and small faults an operator meets, through the CLI and loopback stubs."""

from __future__ import annotations

import os
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from genmaster.app import resolution
from tests.e2e import fake_gemini, fake_provider
from tests.e2e.operator_cli import Operator


def _flat(text: str) -> str:
    return " ".join(text.split())


def _failed_job(operator: Operator, **behaviour: Any) -> str:
    """Send one row that the stand-in answers with an HTTP error, and inspect it."""
    fake_provider.SCRIPT["ROW-1"] = {"kind": "http_error", **behaviour}
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo")
    return _flat(operator.ok("run", "inspect", "demo", run.name, "--job", "0001").output)


def test_a_failed_row_shows_the_remedy_for_its_own_message(operator: Operator) -> None:
    shown = _failed_job(
        operator,
        status=400,
        message="Unsupported parameter: 'max_tokens' is not supported with this model. "
        "Use 'max_completion_tokens' instead.",
    )

    assert "Token limit field rejected" in shown
    assert "set max_completion_tokens under generation.extra_body" in shown
    assert "Provider rejected the request" not in shown


@pytest.mark.parametrize("status", [401, 403])
def test_a_refused_key_gets_advice_about_the_key(operator: Operator, status: int) -> None:
    shown = _failed_job(operator, status=status, message="Incorrect API key provided.")

    assert "genmaster project configure demo --section api-key" in shown
    assert "configuration problem" not in shown


def test_any_other_rejection_keeps_the_general_advice(operator: Operator) -> None:
    assert "Provider rejected the request" in _failed_job(operator, status=400, message="No.")


def test_the_remedy_for_a_refused_control_can_be_run_as_written(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0

    refused = _flat(
        operator.cli("recipe", "update", "demo", "summary", "--media-resolution", "high").output
    )

    assert "recipe update demo summary --api-format FORMAT --model MODEL" in refused
    assert "--api-key-env VARIABLE" in refused
    assert "--clear-base-url" in refused


@pytest.fixture
def sending_run(operator: Operator) -> Iterator[Path]:
    """A run of three rows in another process: one answered, two still out."""
    fake_provider.SCRIPT.update({"ROW-2": {"kind": "hang"}, "ROW-3": {"kind": "hang"}})
    root = operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"], ["ROW-3"]])
    assert operator.recipe("demo", "title", extra=["--concurrency", "3"]).exit_code == 0
    sending = subprocess.Popen(
        ["genmaster", "--workspace", str(operator.workspace), "--no-input",
         "run", "start", "demo", "--yes"],
        env={**os.environ, "TEST_KEY": "dummy"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 20
        while len(fake_provider.CALLS) < 3 and time.monotonic() < deadline:
            time.sleep(0.05)
        [run] = [path for path in (root / "runs").iterdir() if path.is_dir()]
        # The stand-in has answered the first row; a busy computer can take a while to save it.
        counts: dict[str, int] = {}
        while counts.get("completed") != 1 and time.monotonic() < deadline:
            time.sleep(0.05)
            counts = operator.data("run", "status", "demo", run.name)["summary"]["job_counts"]
        yield run
    finally:
        sending.kill()
        sending.wait()


def test_rows_waiting_for_an_answer_are_not_counted_as_failures(
    operator: Operator, sending_run: Path
) -> None:
    status = operator.data("run", "status", "demo", sending_run.name)
    assert status["summary"]["run_state"] == "running"
    assert status["summary"]["job_counts"] == {"completed": 1, "sending": 2}
    assert status["export_status"]["failed_jobs"] == 0
    assert status["export_status"]["pending_jobs"] == 2

    inspected = operator.data("run", "inspect", "demo", sending_run.name)["inspection"]
    assert inspected["job_counts"] == {"completed": 1, "sending": 2}
    assert inspected["failed_jobs"] == 0
    assert {job["status"] for job in inspected["notable_jobs"]} == {"sending"}
    job = operator.ok("run", "inspect", "demo", sending_run.name, "--job", "0002").output
    assert "sending" in job
    assert "failed_request" not in job
    assert "no terminal report" not in job


def test_rows_whose_sender_was_killed_are_failures(
    operator: Operator, sending_run: Path
) -> None:
    owner = operator.data("run", "status", "demo", sending_run.name)["summary"]["liveness"]["pid"]
    os.kill(owner, 9)
    time.sleep(0.5)

    status = operator.data("run", "status", "demo", sending_run.name)
    assert status["summary"]["job_counts"] == {"completed": 1, "failed_request": 2}


def test_resolving_a_run_that_is_still_sending_waits_as_status_does(
    operator: Operator, sending_run: Path
) -> None:
    view = resolution.show_resolution(operator.workspace, "demo", sending_run.name)

    assert (view.run_state, view.next_action, view.actions) == ("running", "wait", ["exit"])
    assert view.failed_jobs == 0
    assert "request_failures" not in {category.category_id for category in view.categories}


def test_a_skipped_row_with_an_answer_can_be_brought_back_without_paying(
    operator: Operator,
) -> None:
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo")
    sent = len(fake_provider.CALLS)

    skipped = operator.ok("run", "skip", "demo", run.name, "0002", "--reason", "by mistake")
    assert f"genmaster run accept demo {run.name} 0002 attempt_001 --reason TEXT" in _flat(
        skipped.output
    )
    back = ["run", "accept", "demo", run.name, "0002", "attempt_001", "--reason", "not a mistake"]
    operator.ok(*back)

    status = operator.data("run", "status", "demo", run.name)
    assert status["summary"]["job_counts"] == {"completed": 2}
    assert status["export_status"]["export_ready_jobs"] == 2
    operator.ok("run", "export", "demo", run.name)
    assert len(fake_provider.CALLS) == sent


def test_a_skipped_failure_brought_back_keeps_its_failure_and_its_answer(
    operator: Operator,
) -> None:
    fake_provider.SCRIPT["ROW-2"] = {"kind": "ok", "finish_reason": "length"}
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"], ["ROW-3"]])
    fake_provider.SCRIPT["ROW-3"] = {"kind": "http_error", "status": 400}
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo")
    for job in ("0002", "0003"):
        operator.ok("run", "skip", "demo", run.name, job, "--reason", "x")

    operator.ok("run", "accept", "demo", run.name, "0002", "attempt_001", "--reason", "long enough")
    counts = operator.data("run", "status", "demo", run.name)["summary"]["job_counts"]
    assert counts == {"completed": 1, "failed_validation": 1, "skipped": 1}

    refused = operator.data(
        "run", "accept", "demo", run.name, "0003", "attempt_001", "--reason", "x"
    )
    assert "request-failed" in refused["message"]


def test_a_gemini_timeout_does_not_advise_a_setting_that_does_not_exist(
    operator: Operator,
) -> None:
    fake_gemini.reset()
    fake_gemini.SCRIPT["ROW-1"] = {"kind": "ok", "delay": 2}
    server = fake_gemini.serve(0)
    try:
        operator.project("demo", [["title"], ["ROW-1"]])
        address = f"http://127.0.0.1:{server.server_address[1]}"
        gemini = ["--api-format", "gemini", "--base-url", address, "--timeout-seconds", "1"]
        assert operator.recipe("demo", "title", extra=gemini).exit_code == 0
        run = operator.run("demo")
        job = operator.data("run", "inspect", "demo", run.name, "--job", "0001")["inspection"]
    finally:
        server.shutdown()
        server.server_close()
        fake_gemini.reset()

    assert "timed out" in job["last_error"]
    assert "argument" not in job["last_error"]
    assert job["attempts"][0]["possibly_billed"] is True


def test_an_extra_that_collides_is_refused_without_naming_a_file_that_is_not_there(
    operator: Operator,
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])

    refused = operator.recipe("demo", "title", extra=["--extra-body", "model=other"])

    assert refused.exit_code == 1
    assert "request_payload.json" not in refused.output


@pytest.mark.parametrize(
    ("content", "message"),
    [
        (b"title,title\nA,B\n", "duplicate headers"),
        (b"title,year\nA\n", "row 2 is missing a value for 'year'"),
        (b"title\nA,B\n", "row 2 has extra values"),
        (b"title\n\xff\xfe\n", "invalid UTF-8"),
        (b"", "is empty"),
    ],
)
def test_a_faulty_csv_is_a_plain_refusal(
    operator: Operator, content: bytes, message: str
) -> None:
    source = operator.root / "data.csv"
    source.write_bytes(content)

    refused = operator.data("project", "create", "demo", "--data", source)

    assert refused["code"] == "invalid_request"
    assert message in refused["message"]
    assert str(source) in refused["message"]


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        ("project: [unclosed\n", "line"),
        ("- a list\n", "settings"),
        ("project:\n  name: demo\nexport:\n  source_columns: 3\n", "export.source_columns"),
    ],
)
def test_a_hand_edit_mistake_names_the_file_and_spares_other_projects(
    operator: Operator, content: str, problem: str
) -> None:
    root = operator.project("demo", [["title"], ["ROW-1"]])
    operator.project("other", [["title"], ["ROW-1"]])
    (root / "project.yaml").write_text(content)

    refused = operator.data("project", "show", "demo")
    assert refused["code"] == "invalid_request"
    assert str(root / "project.yaml") in refused["message"]
    assert problem in refused["message"]

    listed = {item["project_name"]: item for item in operator.data("project", "list")}
    assert set(listed) == {"demo", "other"}
    assert str(root / "project.yaml") in listed["demo"]["problem"]
    assert listed["other"]["problem"] is None
    assert "project.yaml" in operator.ok("project", "list").output


def test_a_hand_edited_recipe_names_its_file(operator: Operator) -> None:
    root = operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    recipe = root / "recipes" / "summary" / "recipe.yaml"
    recipe.write_text(recipe.read_text().replace("concurrency: 5", "concurrency: many"))

    refused = operator.data("recipe", "show", "demo", "summary")

    assert refused["code"] == "invalid_request"
    assert str(recipe) in refused["message"]
    assert "generation.concurrency" in refused["message"]


def test_duplicating_onto_a_taken_name_does_not_advise_a_missing_option(
    operator: Operator,
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0

    refused = operator.data("recipe", "duplicate", "demo", "summary", "summary")

    assert "--to" not in refused["message"]
    assert "already exists" in refused["message"]
