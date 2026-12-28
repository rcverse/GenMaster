"""What an operator learns from a Gemini batch, through the CLI and a loopback stand-in."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import pytest

from genmaster.app import runs
from genmaster.providers.gemini import GeminiConnector
from genmaster.runs.storage import RunStorage
from tests.e2e import fake_gemini
from tests.e2e.operator_cli import Operator


@pytest.fixture
def clock(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    """Waiting passes at once; the list holds the seconds that would have passed."""
    now = [0.0]
    monkeypatch.setattr(runs.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(runs.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    return now


def _collect(operator: Operator, run: Path, *options: str, **keywords):
    return operator.cli("run", "batch-collect", "demo", run.name, *options, **keywords)


def _spoil_results() -> None:
    fake_gemini.RESULT_LINE_OVERRIDES["0002"] = " "
    fake_gemini.end_batches("JOB_STATE_SUCCEEDED")


@pytest.mark.parametrize("wait", [[], ["--wait"]])
@pytest.mark.parametrize(
    "ending",
    [
        pytest.param(_spoil_results, id="unreadable-results"),
        pytest.param(fake_gemini.forget_batches, id="404"),
        pytest.param(lambda: fake_gemini.end_batches("JOB_STATE_FAILED"), id="failed"),
        pytest.param(lambda: fake_gemini.end_batches("JOB_STATE_EXPIRED"), id="expired"),
    ],
)
def test_collecting_nothing_is_an_error_status(
    operator: Operator, batch_run: Path, ending: Callable[[], object], wait: list[str]
) -> None:
    ending()

    result = _collect(operator, batch_run, *wait)

    assert result.exit_code == 1, result.output


@pytest.mark.parametrize("wait", [[], ["--wait"]])
def test_collecting_without_a_key_is_an_error_status(
    operator: Operator, batch_run: Path, wait: list[str]
) -> None:
    result = _collect(operator, batch_run, *wait, env={"TEST_KEY": None})

    assert result.exit_code == 1, result.output
    assert "TEST_KEY" in result.output


def test_collected_answers_and_a_batch_still_running_are_not_errors(
    operator: Operator, batch_run: Path
) -> None:
    assert _collect(operator, batch_run).exit_code == 0

    fake_gemini.end_batches("JOB_STATE_SUCCEEDED")
    assert _collect(operator, batch_run, "--wait").exit_code == 0
    assert _collect(operator, batch_run).exit_code == 0


def test_a_wait_that_times_out_is_an_error_status_and_still_reports(
    operator: Operator, batch_run: Path, clock: list[float]
) -> None:
    options = ["--output", "jsonl", "run", "batch-collect", "demo", batch_run.name, "--wait",
               "--timeout-minutes", "1"]
    assert operator.cli(*options).exit_code == 1

    last = operator.records(*options[2:])[-1]
    assert last["event"] == "result"
    assert last["data"]["wait_result"]["outcome"] == "timeout"
    assert last["data"]["summary"]["run_state"] == "submitted"


@pytest.fixture
def lost_batch(operator: Operator, batch_run: Path) -> Path:
    """A run whose submission got no reply and left nothing at the provider."""
    fake_gemini.BATCH_CREATE_DROP = True
    plan_id = operator.preview("run", "start", "demo", "--batch")
    applied = operator.data("run", "apply", "--id", plan_id, "--yes")
    assert applied["batch"]["state"] == "submission_unknown"
    fake_gemini.forget_batches()
    return Path(applied["run_path"])


def test_waiting_for_a_batch_that_is_not_there_ends(
    operator: Operator, lost_batch: Path, clock: list[float]
) -> None:
    result = _collect(operator, lost_batch, "--wait")

    assert result.exit_code == 1, result.output
    assert "unresolved" in result.output
    assert "--abandon-batch --dry-run" in result.output
    # Long enough for a batch that is slow to be listed, and never for ever.
    assert 120 <= clock[0] <= 900


def test_the_screens_name_the_batch_to_look_for_and_the_reason(
    operator: Operator, batch_run: Path, lost_batch: Path
) -> None:
    status = operator.data("run", "status", "demo", lost_batch.name)
    name = status["reconciliation"]["manifest"]["display_name"]
    assert name in operator.ok("run", "status", "demo", lost_batch.name).output

    collected = _collect(operator, lost_batch).output
    assert name in collected
    assert "does not poll" not in collected
    abandon = operator.ok("run", "resume", "demo", lost_batch.name, "--abandon-batch", "--dry-run")
    assert name in abandon.output

    _spoil_results()
    fake_gemini.end_batches("JOB_STATE_SUCCEEDED")


def test_a_failed_collection_says_why_without_waiting(
    operator: Operator, batch_run: Path
) -> None:
    _spoil_results()

    assert "Batch result line 2 is blank." in _collect(operator, batch_run).output
    later = operator.ok("run", "status", "demo", batch_run.name).output
    assert "Batch result line 2 is blank." in later


def test_a_batch_preview_leaves_out_settings_a_batch_does_not_use(
    operator: Operator, batch_run: Path
) -> None:
    batch = operator.ok("run", "start", "demo", "--batch", "--dry-run").output
    assert "at a time" not in batch
    assert "retries" not in batch

    normal = operator.ok("run", "start", "demo", "--dry-run").output
    assert "at a time" in normal


def test_a_resume_after_a_batch_shows_the_separate_requests_it_sends(
    operator: Operator, batch_run: Path
) -> None:
    normal = operator.records("run", "start", "demo", "--dry-run")[0]["data"]
    batch = operator.records("run", "start", "demo", "--batch", "--dry-run")[0]["data"]
    separate = normal["recipes"][0]["request_fields"]
    assert separate != batch["recipes"][0]["request_fields"]
    fake_gemini.end_batches("JOB_STATE_FAILED")
    _collect(operator, batch_run)

    resume = ["run", "resume", "demo", batch_run.name, "--dry-run"]
    plan = operator.records(*resume)[0]["data"]
    assert plan["request_fields"]["summary"] == separate
    shown = operator.ok(*resume).output
    assert "as separate requests, not as a batch" in shown
    assert "at a time" in shown

    operator.ok("run", "apply", "--id", plan["plan_id"], "--yes")
    applied = operator.records("run", "apply", "--id", plan["plan_id"])[0]["data"]
    assert applied["request_fields"]["summary"] == separate


@pytest.mark.parametrize("output", ["human", "jsonl"])
def test_ctrl_c_while_a_batch_is_being_created_says_it_may_exist(
    operator: Operator, batch_run: Path, output: str
) -> None:
    plan_id = operator.preview("run", "start", "demo", "--batch")
    fake_gemini.BATCH_CREATE_DELAY = 20
    sent = len(fake_gemini.CALLS)
    sending = subprocess.Popen(
        ["genmaster", "--workspace", str(operator.workspace), "--output", output, "--no-input",
         "run", "apply", "--id", plan_id, "--yes"],
        env={**os.environ, "TEST_KEY": "dummy", "COLUMNS": "200"},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline and not any(
        "batchGenerateContent" in call["path"] for call in fake_gemini.CALLS[sent:]
    ):
        time.sleep(0.05)
    sending.send_signal(signal.SIGINT)
    shown, _ = sending.communicate(timeout=20)

    assert sending.returncode == 1, shown
    assert "may exist" in shown
    [name] = {path.name for path in batch_run.parent.iterdir()
              if path.is_dir() and not path.name.startswith(".")} - {batch_run.name}
    assert f"run batch-collect demo {name}" in shown
    if output == "jsonl":
        assert '"interrupted"' in shown.splitlines()[-1]


def test_a_refused_batch_names_what_stands_in_the_way(operator: Operator) -> None:
    operator.project("demo", [["title", "how"], ["ROW-1", ""], ["ROW-2", "short"]])
    assert operator.recipe("demo", "title").exit_code == 0
    batch = ["run", "start", "demo", "--batch", "--dry-run"]
    assert "'openai-chat'" in operator.data(*batch)["message"]

    gemini = ["--api-format", "gemini", "--model", "stub", "--api-key-env", "TEST_KEY",
              "--clear-base-url"]
    operator.ok("recipe", "update", "demo", "summary", *gemini, "--media-resolution", "high")
    assert "media_resolution" in operator.data(*batch)["message"]

    operator.ok("recipe", "update", "demo", "summary", "--clear-media-resolution")
    operator.ok("recipe", "duplicate", "demo", "summary", "short")
    operator.ok("project", "update", "demo", "--default-recipe", "summary",
                "--recipe-field", "how")
    assert "short, summary" in operator.data(*batch)["message"]


def _refuse_batches() -> None:
    fake_gemini.BATCH_CREATE_ERROR = {"status": 400, "message": "quota is used up"}


def _lose_the_reply() -> None:
    fake_gemini.BATCH_CREATE_DROP = True


@pytest.mark.parametrize("route", ["start", "one-shot", "apply", "resume", "resume-apply"])
@pytest.mark.parametrize(
    ("trouble", "state"),
    [(_refuse_batches, "submission_failed"), (_lose_the_reply, "submission_unknown")],
)
def test_a_batch_that_was_not_accepted_is_an_error_status_and_still_reports(
    operator: Operator,
    batch_run: Path,
    monkeypatch: pytest.MonkeyPatch,
    route: str,
    trouble: Callable[[], None],
    state: str,
) -> None:
    command: list[object] = ["run", "start", "demo", "--batch", "--yes"]
    if route == "one-shot":
        address = operator.data("recipe", "show", "demo", "summary")["config"]["generation"]
        command = ["run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name", "one",
                   *operator.recipe_options("title"), "--api-format", "gemini", "--base-url",
                   address["base_url"], "--batch", "--yes"]
    elif route == "apply":
        plan_id = operator.preview("run", "start", "demo", "--batch")
        command = ["run", "apply", "--id", plan_id, "--yes"]
    elif route.startswith("resume"):
        # Interrupted once the inputs were ready, so the resume is what submits.
        with monkeypatch.context() as interrupted:
            interrupted.setattr("genmaster.runs.batch._submit_prepared_batch", _interrupt)
            operator.cli("run", "start", "demo", "--batch", "--yes")
        [name] = [item["run_name"] for item in operator.data("run", "list", "demo")
                  if item["run_name"] != batch_run.name]
        command = ["run", "resume", "demo", name, "--yes"]
        if route == "resume-apply":
            plan_id = operator.preview("run", "resume", "demo", name)
            command = ["run", "apply", "--id", plan_id, "--yes"]
    trouble()

    result = operator.cli("--output", "jsonl", *command)

    last = json.loads(result.stdout.splitlines()[-1])
    assert last["event"] == "result"
    assert last["data"].get("run", last["data"])["run_state"] == state
    assert result.exit_code == 1, result.output
    if "apply" in route:
        repeated = operator.cli(*command)
        assert repeated.exit_code == 1, repeated.output


def _uploaded(run: Path) -> set[str]:
    batch = RunStorage(run).snapshot().batch
    assert batch is not None
    return {upload.resource_name for upload in batch.uploads}


def _deleted() -> list[str]:
    return [call["path"].removeprefix("/v1beta/") for call in fake_gemini.CALLS
            if call["method"] == "DELETE"]


def _refuse_the_batch_input() -> None:
    """The attached files arrive first; then the batch's own input is refused."""
    fake_gemini.UPLOAD_SCRIPT["batch_input"] = {"status": 400, "message": "input rejected"}


@pytest.mark.parametrize(
    ("trouble", "uploads"), [(_refuse_batches, 2), (_refuse_the_batch_input, 1)]
)
def test_a_refused_batch_leaves_no_upload_behind(
    operator: Operator, batch_run: Path, trouble: Callable[[], None], uploads: int
) -> None:
    picture = operator.write("picture.png", "one picture")
    operator.project("files", [["title", "file"], ["ROW-1", str(picture)]])
    address = operator.data("recipe", "show", "demo", "summary")["config"]["generation"]
    gemini = ["--api-format", "gemini", "--base-url", address["base_url"]]
    recipe = operator.recipe("files", "title", extra=["--attachment-field", "file", *gemini])
    assert recipe.exit_code == 0, recipe.output
    trouble()

    refused = operator.data("run", "start", "files", "--batch", "--yes")

    assert refused["run_state"] == "submission_failed"
    run = Path(refused["run_path"])
    assert len(_uploaded(run)) == uploads
    assert set(_deleted()) == _uploaded(run)
    assert len(_deleted()) == uploads
    # Collecting has nothing left to ask Google for.
    before = len(fake_gemini.CALLS)
    collected = operator.data("run", "batch-collect", "files", run.name)
    assert collected["summary"]["run_state"] == "submission_failed"
    assert fake_gemini.CALLS[before:] == []


def test_an_upload_google_does_not_delete_is_recorded_and_changes_nothing_else(
    operator: Operator, batch_run: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _refuse_batches()
    expected = operator.cli("run", "start", "demo", "--batch", "--yes").exit_code
    monkeypatch.setattr(
        fake_gemini.Handler, "do_DELETE",
        lambda self: self._send_error(403, "no deleting today"),
    )

    refused = operator.cli("--output", "jsonl", "run", "start", "demo", "--batch", "--yes")

    assert refused.exit_code == expected
    data = json.loads(refused.stdout.splitlines()[-1])["data"]
    assert data["run_state"] == "submission_failed"
    assert "quota is used up" in data["batch"]["last_error"]
    [name] = _uploaded(Path(data["run_path"]))
    log = (Path(data["run_path"]) / "run.log").read_text()
    assert "provider_file_cleanup_failed" in log
    assert name in log


def test_a_deletion_that_was_interrupted_is_finished_by_collecting(
    operator: Operator, batch_run: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _refuse_batches()
    with monkeypatch.context() as interrupted:
        interrupted.setattr(GeminiConnector, "cleanup_batch_inputs", _interrupt)
        operator.cli("run", "start", "demo", "--batch", "--yes")
    [name] = [item["run_name"] for item in operator.data("run", "list", "demo")
              if item["run_name"] != batch_run.name]
    assert _deleted() == []

    operator.cli("run", "batch-collect", "demo", name)

    assert set(_deleted()) == _uploaded(batch_run.parent / name)
    operator.cli("run", "batch-collect", "demo", name)
    assert len(_deleted()) == 1


def test_a_finished_batch_that_cannot_be_downloaded_still_deletes_its_uploads(
    operator: Operator, batch_run: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_gemini.end_batches("JOB_STATE_SUCCEEDED")
    answer = fake_gemini.Handler.do_GET

    def refuse_download(self) -> None:
        if ":download" in self.path:
            self._send_error(403, "not this file")
        else:
            answer(self)

    with monkeypatch.context() as refused:
        refused.setattr(fake_gemini.Handler, "do_GET", refuse_download)
        assert _collect(operator, batch_run).exit_code == 1
    assert set(_deleted()) == _uploaded(batch_run)

    collected = _collect(operator, batch_run)

    assert collected.exit_code == 0, collected.output
    assert len(_deleted()) == 1


def _interrupt(*_: object, **__: object) -> None:
    raise KeyboardInterrupt


def test_repeating_a_failed_submission_says_the_same_until_the_rows_are_answered(
    operator: Operator, batch_run: Path
) -> None:
    _refuse_batches()
    plan_id = operator.preview("run", "start", "demo", "--batch")
    assert operator.cli("run", "apply", "--id", plan_id, "--yes").exit_code == 1
    repeat = operator.cli("run", "apply", "--id", plan_id)
    assert repeat.exit_code == 1, repeat.output

    run = operator.data("run", "apply", "--id", plan_id)["run_name"]
    resumed = operator.cli("run", "resume", "demo", run, "--yes")
    assert resumed.exit_code == 0, resumed.output
    assert operator.cli("run", "apply", "--id", plan_id).exit_code == 0


def _fail_collection(operator: Operator, run: Path) -> None:
    _spoil_results()
    assert _collect(operator, run).exit_code == 1


@pytest.mark.parametrize("wait", [[], ["--wait", "--timeout-minutes", "5"]])
@pytest.mark.parametrize("state", ["submitted", "collection_failed", "submission_unknown"])
def test_an_edited_recipe_stops_the_collection_before_any_request(
    request: pytest.FixtureRequest, operator: Operator, batch_run: Path, clock: list[float],
    state: str, wait: list[str],
) -> None:
    run = request.getfixturevalue("lost_batch") if state == "submission_unknown" else batch_run
    if state == "collection_failed":
        _fail_collection(operator, run)
    [recipe] = (run / "frozen").rglob("recipe.yaml")
    original = recipe.read_text()
    recipe.write_text(original.replace("retry_count: 0", "retry_count: 1"))
    assert recipe.read_text() != original
    records = {path: path.read_bytes() for path in run.glob("*.jsonl")}
    asked = len(fake_gemini.CALLS)

    result = _collect(operator, run, *wait)

    assert result.exit_code == 1, result.output
    assert len(fake_gemini.CALLS) == asked
    assert {path: path.read_bytes() for path in run.glob("*.jsonl")} == records
    shown = " ".join(result.output.split())
    assert "Run assets changed after freeze." in shown
    assert "Nothing was sent, and the batch is as it was." in shown


@pytest.mark.parametrize("wait", [[], ["--wait"]])
def test_a_recipe_that_cannot_be_read_gets_the_same_refusal(
    operator: Operator, batch_run: Path, wait: list[str]
) -> None:
    [recipe] = (batch_run / "frozen").rglob("recipe.yaml")
    recipe.write_text("generation: [")
    asked = len(fake_gemini.CALLS)

    result = _collect(operator, batch_run, *wait)

    assert result.exit_code == 1 and len(fake_gemini.CALLS) == asked
    assert "Nothing was sent, and the batch is as it was." in " ".join(result.output.split())


def test_a_batch_is_collected_once_its_recipe_is_put_back(
    operator: Operator, batch_run: Path
) -> None:
    [recipe] = (batch_run / "frozen").rglob("recipe.yaml")
    original = recipe.read_text()
    recipe.write_text(original.replace("retry_count: 0", "retry_count: 1"))
    fake_gemini.end_batches("JOB_STATE_SUCCEEDED")
    assert _collect(operator, batch_run).exit_code == 1

    recipe.write_text(original)
    assert _collect(operator, batch_run).exit_code == 0

    status = operator.data("run", "status", "demo", batch_run.name)
    assert status["summary"]["run_state"] == "complete"
