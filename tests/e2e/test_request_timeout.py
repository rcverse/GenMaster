"""How long GenMaster waits for an answer, set on the recipe and tested against slow stand-ins."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from genmaster.project.paths import read_yaml_file
from genmaster.runs.storage import RunStorage
from tests.e2e import fake_gemini, fake_provider, fake_responses
from tests.e2e.operator_cli import Operator

STAND_INS = {
    "gemini": (fake_gemini, ""),
    "openai-responses": (fake_responses, "/v1"),
    "openai-chat": (fake_provider, "/v1"),
}


def recipe_generation(project: Path) -> dict[str, object]:
    return read_yaml_file(project / "recipes/summary/recipe.yaml")["generation"]


@pytest.mark.parametrize("api_format", STAND_INS)
def test_a_recipe_sets_how_long_each_format_waits(operator: Operator, api_format: str) -> None:
    stand_in, path = STAND_INS[api_format]
    stand_in.reset()
    stand_in.SCRIPT["ROW-1"] = {"kind": "ok", "delay": 1.5}
    server = stand_in.serve(0)
    try:
        operator.project("demo", [["title"], ["ROW-1"]])
        address = f"http://127.0.0.1:{server.server_address[1]}{path}"
        extra = ["--api-format", api_format, "--base-url", address, "--timeout-seconds", "1"]
        assert operator.recipe("demo", "title", extra=extra).exit_code == 0
        short = operator.run("demo")
        assert operator.data("run", "status", "demo", short.name)["summary"]["job_counts"] == {
            "failed_request": 1
        }
        operator.ok("recipe", "update", "demo", "summary", "--timeout-seconds", "30")
        long = operator.run("demo")
        assert operator.data("run", "status", "demo", long.name)["summary"]["job_counts"] == {
            "completed": 1
        }
    finally:
        server.shutdown()
        server.server_close()
        stand_in.reset()


def test_the_waiting_time_is_never_sent(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title", extra=["--timeout-seconds", "345"]).exit_code == 0
    operator.run("demo")

    assert len(fake_provider.CALLS) == 1
    # The host header holds the stand-in's port, which can contain any digits.
    headers = [{**sent, "host": ""} for sent in fake_provider.HEADERS]
    assert "345" not in json.dumps([fake_provider.CALLS, headers])


def test_the_preview_names_the_waiting_time_only_when_it_was_changed(operator: Operator) -> None:
    project = operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    assert "wait" not in operator.ok("run", "start", "demo", "--dry-run").output
    assert "timeout_seconds" not in recipe_generation(project)

    operator.ok("recipe", "update", "demo", "summary", "--timeout-seconds", "900")
    assert "waits up to 900 s" in operator.ok("run", "start", "demo", "--dry-run").output
    assert recipe_generation(project)["timeout_seconds"] == 900
    # Another update keeps it, and the ordinary value leaves the file as it was.
    operator.ok("recipe", "update", "demo", "summary", "--concurrency", "2")
    assert recipe_generation(project)["timeout_seconds"] == 900
    operator.ok("recipe", "update", "demo", "summary", "--timeout-seconds", "120")
    assert "timeout_seconds" not in recipe_generation(project)


def test_an_unchanged_recipe_leaves_saved_previews_and_runs_as_they_were(
    operator: Operator,
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo")
    assert "timeout_seconds" not in RunStorage(run).recipe_config_file("summary").read_text()

    source = operator.write("one.csv", "title\nROW-1\n")
    command = ["run", "one-shot", "--data", source, "--recipe-name", "summary"]
    command += operator.recipe_options("title")
    ordinary = operator.preview(*command)
    changed = operator.preview(*command, "--timeout-seconds", "300")

    def arguments(plan_id: str) -> dict[str, Any]:
        saved = operator.workspace / "plans" / f"{plan_id}.jsonl"
        return json.loads(saved.read_text().splitlines()[0])["arguments"]["definition"]

    assert "timeout_seconds" not in arguments(ordinary)
    assert arguments(changed)["timeout_seconds"] == 300
    applied = operator.data("run", "apply", "--id", changed, "--yes")
    run = Path(applied["run"]["run_path"])
    assert "timeout_seconds: 300" in RunStorage(run).recipe_config_file("summary").read_text()


@pytest.mark.parametrize("value", ["0", "-5", "86401"])
def test_a_waiting_time_outside_its_range_is_refused(operator: Operator, value: str) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    refused = operator.recipe("demo", "title", extra=["--timeout-seconds", value])
    assert refused.exit_code != 0
    assert "timeout_seconds" in refused.output


def test_a_row_that_ran_out_of_time_says_how_to_wait_longer(operator: Operator) -> None:
    fake_provider.SCRIPT["ROW-1"] = {"kind": "hang"}
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title", extra=["--timeout-seconds", "1"]).exit_code == 0
    run = operator.run("demo")

    result = operator.ok("run", "inspect", "demo", run.name, "--job", "0001")
    shown = " ".join(result.output.split())
    assert "--timeout-seconds" in shown
    assert "may already be charged" in shown


def test_a_batch_keeps_its_own_waiting_time(operator: Operator) -> None:
    fake_gemini.reset()
    server = fake_gemini.serve(0)
    try:
        operator.project("demo", [["title"], ["ROW-1"]])
        address = f"http://127.0.0.1:{server.server_address[1]}"
        extra = ["--api-format", "gemini", "--base-url", address, "--timeout-seconds", "900"]
        assert operator.recipe("demo", "title", extra=extra).exit_code == 0
        shown = operator.ok("run", "start", "demo", "--batch", "--dry-run").output
        plan_id = operator.preview("run", "start", "demo", "--batch")
        operator.ok("run", "apply", "--id", plan_id, "--yes")
        limits = {
            value
            for call in fake_gemini.CALLS
            for name, value in call["headers"].items()
            if name.lower() == "x-server-timeout"
        }
    finally:
        server.shutdown()
        server.server_close()
        fake_gemini.reset()

    assert "waits up to" not in shown
    assert limits == {"120"}


@pytest.fixture
def timed_out(operator: Operator) -> Path:
    """A run whose one row was given up on after the recipe's one second."""
    fake_provider.SCRIPT["ROW-1"] = {"kind": "ok", "delay": 1.5}
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title", extra=["--timeout-seconds", "1"]).exit_code == 0
    return operator.run("demo")


def test_a_resume_can_wait_longer_than_its_run(operator: Operator, timed_out: Path) -> None:
    frozen = RunStorage(timed_out).recipe_config_file("summary").read_bytes()
    resume = ["run", "resume", "demo", timed_out.name]
    assert "waits up to 1 s" in operator.ok(*resume, "--dry-run").output

    longer = [*resume, "--timeout-seconds", "30"]
    assert "waits up to 30 s" in operator.ok(*longer, "--dry-run").output
    plan_id = operator.preview(*longer)
    applied = operator.data("run", "apply", "--id", plan_id, "--yes")
    # Only the row that ran out of time is sent, and the run keeps its own recipe.
    assert applied["processed_job_ids"] == ["0001"]
    assert applied["job_counts"] == {"completed": 2}
    assert RunStorage(timed_out).recipe_config_file("summary").read_bytes() == frozen

    approvals = operator.data("run", "status", "demo", timed_out.name)["summary"][
        "approval_history"
    ]
    assert approvals[-1]["arguments"]["timeout_seconds"] == 30
    sent = len(fake_provider.CALLS)
    again = operator.ok("run", "apply", "--id", plan_id).output
    assert "waits up to 30 s" in again
    assert len(fake_provider.CALLS) == sent


def test_a_resume_may_send_directly_and_go_back_to_the_ordinary_wait(
    operator: Operator, timed_out: Path
) -> None:
    resume = ["run", "resume", "demo", timed_out.name, "--timeout-seconds"]
    assert "waits up to" not in operator.ok(*resume, "120", "--dry-run").output
    assert operator.data(*resume, "30", "--yes")["job_counts"] == {"completed": 2}


def test_a_resume_without_the_option_is_saved_as_before(
    operator: Operator, timed_out: Path
) -> None:
    plan_id = operator.preview("run", "resume", "demo", timed_out.name)
    saved = (operator.workspace / "plans" / f"{plan_id}.jsonl").read_text().splitlines()[0]
    assert "timeout_seconds" not in json.loads(saved)["arguments"]


@pytest.mark.parametrize("value", ["0", "86401"])
def test_a_resume_refuses_a_wait_outside_its_range(
    operator: Operator, timed_out: Path, value: str
) -> None:
    refused = operator.cli("run", "resume", "demo", timed_out.name, "--timeout-seconds", value)
    assert refused.exit_code == 2


def test_a_resume_that_submits_a_batch_refuses_the_option(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_gemini.reset()
    server = fake_gemini.serve(0)
    try:
        operator.project("demo", [["title"], ["ROW-1"]])
        address = f"http://127.0.0.1:{server.server_address[1]}"
        extra = ["--api-format", "gemini", "--base-url", address]
        assert operator.recipe("demo", "title", extra=extra).exit_code == 0

        def interrupt(*_: object, **__: object) -> None:
            raise KeyboardInterrupt

        with monkeypatch.context() as stopped:
            stopped.setattr("genmaster.runs.batch._submit_prepared_batch", interrupt)
            operator.cli("run", "start", "demo", "--batch", "--yes")
        [run] = operator.data("run", "list", "demo")
        refused = operator.data(
            "run", "resume", "demo", run["run_name"], "--timeout-seconds", "300", "--dry-run"
        )
    finally:
        server.shutdown()
        server.server_close()
        fake_gemini.reset()

    assert "--timeout-seconds" in refused["message"]


@pytest.mark.parametrize("operation", ["batch_status", "batch_submit", "batch_collect"])
def test_a_batch_call_that_timed_out_does_not_advise_the_setting(operation: str) -> None:
    from genmaster.cli.present import failure_context
    from genmaster.errors import ProviderAmbiguousError
    from genmaster.operational import operational_error

    error = ProviderAmbiguousError("Request timed out.")
    error.__cause__ = TimeoutError()
    evidence = operational_error(error, operation=operation)

    context = failure_context(evidence, str(error))
    assert context is None or "--timeout-seconds" not in " ".join(context.next_steps)
