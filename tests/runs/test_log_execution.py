"""Execute and inspect/export a real new-format frozen run with a local connector."""

from pathlib import Path

import pytest

from genmaster.providers.models import ProviderResponse
from genmaster.runs.execute import execute_run
from genmaster.runs.export import write_export
from genmaster.runs.inspect import load_job_inspection
from genmaster.runs.storage import RunStorage
from tests.runs.test_service import _create_project_with_sample_set, _create_run


@pytest.fixture(autouse=True)
def _skip_retry_backoff(skip_retry_backoff: None) -> None:
    pass


def _new_run(tmp_path: Path):
    project = _create_project_with_sample_set(tmp_path / "demo")
    root = _create_run(project, run_name="log-run", run_type="production")
    return RunStorage(root)


def test_new_storage_sync_execution_inspection_and_export(tmp_path: Path) -> None:
    store = _new_run(tmp_path)
    entered = []

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            snapshot = store.snapshot()
            evidence = snapshot.attempts[("0001", "attempt_001")]
            assert evidence.dispatches
            assert evidence.request is not None
            assert evidence.request["request_text"] == prepared.request.request_text
            assert evidence.report is None
            entered.append(prepared)
            return ProviderResponse(text="a local answer")

    assert execute_run(store.root, Connector(), job_ids=["0001"]) == ["0001"]
    assert len(entered) == 1
    inspection = load_job_inspection(store.root, "0001")
    assert inspection["status"] == "completed"
    assert inspection["attempts"][0]["attempt_path"] == store.events_file
    output = write_export(store.root, format="jsonl", allow_partial=True).path
    assert '"response_text": "a local answer"' in output.read_text()
    assert not (store.root / "jobs").exists()
    assert not (store.root / "input").exists()
    assert not list(store.root.rglob("request.txt"))


def test_new_storage_dispatch_sync_failure_never_enters_provider(
    tmp_path: Path, monkeypatch
) -> None:
    store = _new_run(tmp_path)
    append = RunStorage.append

    def refused_dispatch(self, event, **kwargs):
        if event == "dispatched":
            raise OSError("durable dispatch failed")
        return append(self, event, **kwargs)

    monkeypatch.setattr(RunStorage, "append", refused_dispatch)

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            pytest.fail("provider entered before durable dispatch")

    with pytest.raises(OSError, match="durable dispatch"):
        execute_run(store.root, Connector(), job_ids=["0001"])


def test_new_storage_retry_reuses_one_attempt_and_records_each_entry(tmp_path: Path) -> None:
    from genmaster.errors import ProviderTransientError
    from genmaster.io import atomic_write_yaml, read_yaml_file

    store = _new_run(tmp_path)
    config = read_yaml_file(store.recipe_config_file("summary"))
    config["generation"].update(retry_count=1, concurrency=1)
    atomic_write_yaml(store.recipe_config_file("summary"), config)
    calls = []

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            calls.append(prepared)
            if len(calls) == 1:
                raise ProviderTransientError("connect failed before request bytes")
            return ProviderResponse(text="done")

    execute_run(store.root, Connector(), job_ids=["0001"])
    assert calls[0] is calls[1]
    snapshot = store.snapshot()
    assert snapshot.jobs[0].available_versions == 1
    assert [
        event["ordinal"] for event in snapshot.attempts[("0001", "attempt_001")].dispatches
    ] == [1, 2]


def test_new_storage_accept_skip_and_replay_preserve_attempt_history(tmp_path: Path) -> None:
    from genmaster.runs.execute import resume_run, select_run_attempt, skip_run_job

    store = _new_run(tmp_path)

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            return ProviderResponse(text="done")

    execute_run(store.root, Connector(), job_ids=["0001"])
    select_run_attempt(store.root, "0001", "attempt_001", "retain success")
    assert store.snapshot().events[-1].data["reason"] == "retain success"
    skip_run_job(store.root, "0001", reason="reviewed skip")
    before = store.events_file.read_bytes()
    assert resume_run(store.root, Connector(), job_ids=["0001"]) == []
    assert store.events_file.read_bytes() == before
    resume_run(
        store.root,
        Connector(),
        job_ids=["0001"],
        rerun_resolved=True,

    )
    job = store.snapshot().jobs[0]
    assert job.selected_attempt == "attempt_002"
    assert job.available_versions == 2
    assert store.events_file.read_bytes().startswith(before)


@pytest.mark.parametrize("window", ["prepared", "provider", "response"])
def test_new_storage_real_process_crash_retains_delivery_evidence(
    tmp_path: Path, window: str
) -> None:
    import subprocess
    import sys

    store = _new_run(tmp_path)
    script = f"""
import os
from pathlib import Path
from genmaster.runs.storage import RunStorage
from genmaster.runs.execute import execute_run
from genmaster.providers.models import ProviderResponse
original = RunStorage.append
def append(self, event, **kwargs):
    result = original(self, event, **kwargs)
    if event == {window!r} or ({window!r} == "response" and event == "response_received"):
        os._exit(77)
    return result
RunStorage.append = append
class Connector:
    api_format = "gemini"
    def generate(self, prepared):
        if {window!r} == "provider":
            os._exit(77)
        return ProviderResponse(text="received")
execute_run(Path({str(store.root)!r}), Connector(), job_ids=["0001"])
"""
    result = subprocess.run([sys.executable, "-c", script], check=False)
    assert result.returncode == 77
    before = store.events_file.read_bytes()
    snapshot = store.snapshot()
    status = {"prepared": "pending", "provider": "failed_request", "response": "completed"}
    assert snapshot.jobs[0].status == status[window]
    assert snapshot.attempts[("0001", "attempt_001")].report is None
    assert store.events_file.read_bytes() == before
    if window == "response":
        assert snapshot.attempts[("0001", "attempt_001")].raw_response == "received"


def test_new_storage_keyboard_interrupt_after_entry_is_unknown(tmp_path: Path) -> None:
    store = _new_run(tmp_path)

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        execute_run(store.root, Connector(), job_ids=["0001"])
    assert store.snapshot().jobs[0].status == "failed_request"


def test_new_storage_export_override_is_an_event(tmp_path: Path) -> None:
    store = _new_run(tmp_path)

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            return ProviderResponse(text="done")

    execute_run(store.root, Connector(), job_ids=["0001"])
    write_export(
        store.root,
        format="csv",
        allow_partial=True,
        source_columns=["title"],
        display_names={"title": "Paper"},
        save_override=True,
    ).path
    assert not (store.root / "export.yaml").exists()
    assert store.snapshot().export_settings["display_names"] == {"title": "Paper"}
    second = write_export(store.root, format="csv", allow_partial=True).path
    assert second.read_text().splitlines()[0] == "Paper,response_text,genmaster_status"


def test_inspection_keeps_one_snapshot_when_a_writer_finishes_mid_read(
    tmp_path: Path, monkeypatch
) -> None:
    from genmaster.runs.inspect import load_run_inspection

    store = _new_run(tmp_path)
    original = RunStorage.snapshot
    changed = False

    def reading(self):
        nonlocal changed
        snapshot = original(self)
        if self.root == store.root and not changed:
            changed = True
            store.append("attempt_allocated", job_id="0001", attempt_id="attempt_001", data={})
            store.append(
                "prepared", job_id="0001", attempt_id="attempt_001", data={"request_text": "Alpha"}
            )
            store.append("dispatched", job_id="0001", attempt_id="attempt_001", data={"ordinal": 1})
            store.append(
                "response_received",
                job_id="0001",
                attempt_id="attempt_001",
                data={"raw_response": "done"},
            )
            store.append(
                "finished", job_id="0001", attempt_id="attempt_001", data={"report": {"ok": True}}
            )
        return snapshot

    monkeypatch.setattr(RunStorage, "snapshot", reading)
    inspection = load_run_inspection(store.root)
    assert inspection["job_counts"] == {"pending": 3}
    assert inspection["export_ready_jobs"] == 0
    assert store.snapshot().jobs[0].status == "completed"
