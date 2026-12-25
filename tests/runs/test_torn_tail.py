"""A torn final event line is cut under the Run lock; nothing else is repaired.

GenMaster acts on an event only after its append returns from a sync, so an
incomplete final line was never acknowledged. Folding without it gives the state
of the preceding line. Repair keeps the cut bytes beside the log and records the
cut. Read-only operations show the valid prefix with a warning and write nothing.
"""

from __future__ import annotations

import hashlib
import shutil
from pathlib import Path

import pytest

from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
from genmaster.runs.execute import execute_run
from genmaster.runs.locking import run_mutation_lock
from genmaster.runs.storage import RunStorage, read_run_record
from tests.runs.test_snapshot_reads import _CollectionConnector, _Connector, _sized_run


def _sync_run(tmp_path: Path) -> Path:
    root = _sized_run(tmp_path / "sync-source", 2)
    execute_run(root, _Connector())
    return root


def _batch_run(tmp_path: Path) -> Path:
    root = _sized_run(tmp_path / "batch-source", 2)
    connector = _CollectionConnector(2)
    submitted = submit_batch_run(root, connector)
    connector.display_name = submitted.manifest.display_name
    reconcile_batch_run(root, connector)
    return root


def _with_events(source: Path, target: Path, lines: list[bytes], tail: bytes = b"") -> Path:
    shutil.copytree(source, target)
    (target / "events.jsonl").write_bytes(b"".join(lines) + tail)
    return target


def _state(root: Path) -> tuple[list[dict], object, dict]:
    snapshot = RunStorage(root).snapshot()
    return (
        [job.model_dump(mode="json") for job in snapshot.jobs],
        snapshot.batch.model_dump(mode="json") if snapshot.batch else None,
        snapshot.run.job_counts,
    )


@pytest.mark.parametrize("build", [_sync_run, _batch_run], ids=["sync", "batch"])
def test_each_torn_final_line_repairs_to_the_preceding_state(tmp_path: Path, build) -> None:
    source = build(tmp_path)
    lines = (source / "events.jsonl").read_bytes().splitlines(keepends=True)
    assert len(lines) > 5

    for index, line in enumerate(lines):
        fragment = line[: max(1, len(line) // 2)]
        expected_root = _with_events(source, tmp_path / f"expected-{index}", lines[:index])
        case = _with_events(source, tmp_path / f"case-{index}", lines[:index], fragment)
        before = (case / "events.jsonl").read_bytes()

        snapshot = RunStorage(case).snapshot()
        assert snapshot.torn_tail_bytes == len(fragment)
        assert _state(case) == _state(expected_root)
        assert (case / "events.jsonl").read_bytes() == before
        assert list(case.glob("events.jsonl.torn-*")) == []

        with run_mutation_lock(case):
            pass

        backups = list(case.glob("events.jsonl.torn-*"))
        assert len(backups) == 1 and backups[0].read_bytes() == fragment
        repaired = RunStorage(case).snapshot()
        assert repaired.torn_tail_bytes == 0
        assert _state(case) == _state(expected_root)
        marker = repaired.events[-1]
        assert marker.event == "tail_truncated" and marker.seq == index + 1
        assert marker.data == {
            "backup": backups[0].name,
            "bytes": len(fragment),
        }

        after_repair = (case / "events.jsonl").read_bytes()
        with run_mutation_lock(case):
            pass
        assert (case / "events.jsonl").read_bytes() == after_repair


def test_historical_tail_marker_with_digest_stays_readable(tmp_path: Path) -> None:
    root = _sync_run(tmp_path)
    store = RunStorage(root)
    with run_mutation_lock(root):
        event = store.append("tail_truncated", data={
            "backup": "events.jsonl.torn-historical",
            "bytes": 4,
            "sha256": hashlib.sha256(b"torn").hexdigest(),
        })
    snapshot = store.snapshot()
    assert snapshot.events[-1].data == event.data
    assert snapshot.run.job_counts == {"completed": 2}


def _cut_before(source: Path, tmp_path: Path, name: str, event: str, job_id: str) -> Path:
    lines = (source / "events.jsonl").read_bytes().splitlines(keepends=True)
    index = next(
        position
        for position, line in enumerate(lines)
        if f'"event": "{event}"'.encode() in line and f'"job_id": "{job_id}"'.encode() in line
    )
    # Keep the copy inside the project's runs folder, where Run lookup finds it.
    return _with_events(source, source.parent / name, lines[:index], lines[index][:20])


def test_torn_dispatch_leaves_the_job_unsent_and_resumable(tmp_path: Path) -> None:
    case = _cut_before(_sync_run(tmp_path), tmp_path, "case", "dispatched", "0001")
    with run_mutation_lock(case):
        pass
    assert RunStorage(case).snapshot().jobs[0].status == "pending"

    execute_run(case, _Connector())

    assert RunStorage(case).snapshot().run.job_counts == {"completed": 2}


@pytest.mark.parametrize(
    ("event", "status"), [("response_received", "failed_request"), ("finished", "completed")]
)
def test_torn_evidence_after_dispatch_is_uncertain_unless_the_response_was_saved(
    tmp_path: Path, event: str, status: str
) -> None:
    case = _cut_before(_sync_run(tmp_path), tmp_path, "case", event, "0001")
    with run_mutation_lock(case):
        pass
    assert RunStorage(case).snapshot().jobs[0].status == status


def test_read_only_projection_and_resume_intent_match_after_repair(tmp_path: Path) -> None:
    from genmaster.app.runs import resume_snapshot_intent
    from genmaster.runs import service as run_service
    from genmaster.runs.storage import RunPaths

    case = _cut_before(_sync_run(tmp_path), tmp_path, "case", "dispatched", "0001")

    def intent() -> str:
        return resume_snapshot_intent(
            case,
            RunStorage(case).snapshot(),
            ["0001"],
            [],
            None,
            run_service._compute_execution_fingerprint(RunPaths.for_root(case)),
        )

    before = intent()
    with run_mutation_lock(case):
        pass
    assert intent() == before


def test_status_and_inspection_warn_without_writing(tmp_path: Path) -> None:
    from genmaster.app.runs import _run_summary_and_readiness, load_run_inspection_view

    case = _cut_before(_sync_run(tmp_path), tmp_path, "case", "finished", "0002")
    before = (case / "events.jsonl").read_bytes()

    summary, _ = _run_summary_and_readiness(case)
    inspection, _ = load_run_inspection_view(case.parents[1], run_name=case.name, job_id=None)

    assert summary.evidence_warning and "incomplete" in summary.evidence_warning
    assert inspection.evidence_warning == summary.evidence_warning
    assert (case / "events.jsonl").read_bytes() == before
    assert read_run_record(case)["run_name"] == RunStorage(case).snapshot().run.run_name


def test_export_repairs_then_exports(tmp_path: Path) -> None:
    from genmaster.errors import PartialExportRequiredError
    from genmaster.runs.export import write_export

    case = _cut_before(_sync_run(tmp_path), tmp_path, "case", "response_received", "0002")

    with pytest.raises(PartialExportRequiredError, match="partial"):
        write_export(case).path

    assert list(case.glob("events.jsonl.torn-*"))
    assert write_export(case, allow_partial=True).path.is_file()


def test_append_refuses_after_a_torn_tail_without_repair(tmp_path: Path) -> None:
    source = _sync_run(tmp_path)
    lines = (source / "events.jsonl").read_bytes().splitlines(keepends=True)
    case = _with_events(source, tmp_path / "case", lines[:-1], lines[-1][:10])
    before = (case / "events.jsonl").read_bytes()

    with pytest.raises(ValueError, match="incomplete final event line"):
        RunStorage(case).append("label_changed", data={"label": "x"})

    assert (case / "events.jsonl").read_bytes() == before


def test_interior_corruption_still_refuses_and_is_not_repaired(tmp_path: Path) -> None:
    source = _sync_run(tmp_path)
    lines = (source / "events.jsonl").read_bytes().splitlines(keepends=True)
    damaged = [*lines[:3], b'{"broken"\n', *lines[4:-1]]
    case = _with_events(source, tmp_path / "case", damaged)
    with pytest.raises(ValueError):
        RunStorage(case).snapshot()

    # A torn final line behind interior damage is not cut: the prefix is not trustworthy.
    torn = _with_events(source, tmp_path / "torn", damaged, lines[-1][:10])
    before = (torn / "events.jsonl").read_bytes()
    with pytest.raises(ValueError):
        with run_mutation_lock(torn):
            pass
    assert (torn / "events.jsonl").read_bytes() == before
    assert list(torn.glob("events.jsonl.torn-*")) == []


def test_torn_frozen_jobs_still_refuse(tmp_path: Path) -> None:
    case = tmp_path / "case"
    shutil.copytree(_sync_run(tmp_path), case)
    jobs = (case / "jobs.jsonl").read_bytes()
    (case / "jobs.jsonl").write_bytes(jobs[:-5])

    with pytest.raises(ValueError):
        RunStorage(case).snapshot()


def test_pre_spend_appends_request_a_full_device_sync(tmp_path: Path, monkeypatch) -> None:
    from genmaster.runs import storage

    barriers: list[str] = []
    original = storage.RunStorage.append

    def recording(self, event, **kwargs):
        if kwargs.get("barrier"):
            barriers.append(event if event != "batch_state_changed" else kwargs["data"]["state"])
        return original(self, event, **kwargs)

    monkeypatch.setattr(storage.RunStorage, "append", recording)
    full_syncs: list[int] = []
    monkeypatch.setattr(storage, "_full_device_sync", lambda fd: full_syncs.append(fd))

    _sync_run(tmp_path)
    assert barriers == ["dispatched", "dispatched"]
    assert len(full_syncs) == 2

    barriers.clear()
    full_syncs.clear()
    root = _sized_run(tmp_path / "batch-barrier", 2)
    submit_batch_run(root, _CollectionConnector(2))
    assert barriers == ["submitting"]
    assert len(full_syncs) == 1


def test_malformed_final_json_with_newline_is_warned_and_repaired(tmp_path: Path) -> None:
    source = _sync_run(tmp_path)
    tail = b'{"broken"\n'
    case = _with_events(source, tmp_path / "case", [], tail)
    assert RunStorage(case).snapshot().torn_tail_bytes == len(tail)
    assert (case / "events.jsonl").read_bytes() == tail
    with run_mutation_lock(case):
        pass
    backup = next(case.glob("events.jsonl.torn-*"))
    assert backup.read_bytes() == tail
    assert RunStorage(case).snapshot().events[-1].event == "tail_truncated"


def test_full_device_sync_failure_prevents_provider_entry(tmp_path: Path, monkeypatch) -> None:
    from genmaster.runs import storage

    root = _sized_run(tmp_path, 2)
    calls = []

    class Connector(_Connector):
        def generate(self, prepared):
            calls.append(prepared)
            return super().generate(prepared)

    def failed_sync(fd, operation):
        raise OSError("device sync failed")

    monkeypatch.setattr(storage, "_FULLFSYNC", 123)
    monkeypatch.setattr(storage.fcntl, "fcntl", failed_sync)
    with pytest.raises(OSError, match="device sync failed"):
        execute_run(root, Connector())
    assert calls == []


def test_full_device_sync_calls_platform_barrier(monkeypatch) -> None:
    from genmaster.runs import storage

    calls = []
    monkeypatch.setattr(storage, "_FULLFSYNC", 123)
    monkeypatch.setattr(storage.fcntl, "fcntl", lambda fd, op: calls.append((fd, op)))
    monkeypatch.setattr(storage.os, "fsync", lambda fd: pytest.fail("weaker sync used"))
    storage._full_device_sync(42)
    assert calls == [(42, 123)]


def test_process_death_during_final_write_repairs_then_completes(tmp_path: Path) -> None:
    import subprocess
    import sys

    root = _sized_run(tmp_path, 2)
    fragment = b'{"event":"dispatched"'
    process = subprocess.Popen([
        sys.executable, "-c",
        "import os,sys,time; f=open(sys.argv[1],'ab',buffering=0); "
        "f.write(b'{\"event\":\"dispatched\"'); os.fsync(f.fileno()); "
        "print('written',flush=True); time.sleep(30)",
        str(root / "events.jsonl"),
    ], stdout=subprocess.PIPE, text=True)
    try:
        assert process.stdout is not None and process.stdout.readline().strip() == "written"
    finally:
        process.kill()
        process.wait(timeout=10)
    execute_run(root, _Connector())
    assert RunStorage(root).snapshot().run.job_counts == {"completed": 2}
    assert next(root.glob("events.jsonl.torn-*")).read_bytes() == fragment


def test_failed_submission_barrier_never_enters_create(tmp_path: Path, monkeypatch) -> None:
    from genmaster.runs import storage

    root = _sized_run(tmp_path, 2)
    connector = _CollectionConnector(2)
    monkeypatch.setattr(storage, "_FULLFSYNC", 123)

    def fail(fd, op):
        raise OSError("device sync failed")

    monkeypatch.setattr(storage.fcntl, "fcntl", fail)
    with pytest.raises(OSError, match="device sync failed"):
        submit_batch_run(root, connector)
    assert connector.create_calls == 0
