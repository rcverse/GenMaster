"""Durable log ordering, selection, and missing-evidence limits."""

import json
from pathlib import Path

import pytest


def _store(tmp_path: Path):
    from genmaster.runs.storage import RunStorage

    store = RunStorage(tmp_path / "trial")
    store.initialize(
        {
            "run_name": "trial",
            "run_type": "production",
            "recipe_name": "summary",
            "source_file": "source.csv",
            "source_file_hash": "original-source",
            "source_headers": ["title"],
            "total_source_rows": 1,
            "parameter_contract_version": 2,
        },
        [{"job_id": "0001", "source_row_index": 0, "source_row_data": {"title": "Alpha"}}],
    )
    return store


def test_log_dispatch_cannot_follow_a_torn_tail(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.append("attempt_allocated", job_id="0001", attempt_id="attempt_001", data={})
    with store.events_file.open("ab") as file:
        file.write(b'{"event":"dispatched"')
    original = store.events_file.read_bytes()
    with pytest.raises(ValueError, match="incomplete final event line"):
        store.append("dispatched", job_id="0001", attempt_id="attempt_001", data={"ordinal": 1})
    assert store.events_file.read_bytes() == original
    # Reads exclude the unacknowledged line; only a locked operation removes it.
    snapshot = store.snapshot()
    assert snapshot.torn_tail_bytes == len(b'{"event":"dispatched"')
    assert not snapshot.attempts[("0001", "attempt_001")].dispatches


def test_log_selection_keeps_old_success_after_new_validation_failure(tmp_path: Path) -> None:
    store = _store(tmp_path)
    for attempt, report in [
        ("attempt_001", {"ok": True, "structured_output": False}),
        ("attempt_002", {"ok": False, "stage": "validation", "error": "incomplete"}),
    ]:
        store.append("attempt_allocated", job_id="0001", attempt_id=attempt, data={})
        store.append("prepared", job_id="0001", attempt_id=attempt, data={"request_text": "Alpha"})
        store.append("dispatched", job_id="0001", attempt_id=attempt, data={"ordinal": 1})
        store.append(
            "response_received", job_id="0001", attempt_id=attempt, data={"raw_response": "answer"}
        )
        store.append("finished", job_id="0001", attempt_id=attempt, data={"report": report})
    snapshot = store.snapshot()
    job = snapshot.jobs[0]
    assert job.latest_attempt == "attempt_002"
    assert job.selected_attempt == "attempt_001"
    assert job.status == "failed_validation"
    store.append("accepted", job_id="0001", attempt_id="attempt_002", data={"reason": "reviewed"})
    job = store.snapshot().jobs[0]
    assert job.selected_attempt == "attempt_002"
    assert job.override_reason == "reviewed"
    store.append("skipped", job_id="0001", data={"reason": "not needed"})
    job = store.snapshot().jobs[0]
    assert job.status == "skipped"
    assert job.selected_attempt == "attempt_002"
    assert job.last_error == "not needed"


@pytest.mark.parametrize(
    "stage,expected_error", [("request", "earlier error"), ("cancelled", None)]
)
def test_historical_terminal_report_without_error_keeps_its_projection(
    tmp_path: Path, stage: str, expected_error: str | None
) -> None:
    store = _store(tmp_path)
    for attempt, report in [
        ("attempt_001", {"ok": False, "stage": "request", "error": "earlier error"}),
        ("attempt_002", {"ok": False, "stage": stage}),
    ]:
        store.append("attempt_allocated", job_id="0001", attempt_id=attempt, data={})
        store.append("finished", job_id="0001", attempt_id=attempt, data={"report": report})
    job = store.snapshot().jobs[0]
    assert job.last_error == expected_error
    assert job.status == ("pending" if stage == "cancelled" else "failed_request")


def test_new_preparation_and_historical_unknown_have_different_delivery_evidence(
    tmp_path: Path,
) -> None:
    store = _store(tmp_path)
    store.append("attempt_allocated", job_id="0001", attempt_id="attempt_001", data={})
    store.append(
        "prepared", job_id="0001", attempt_id="attempt_001", data={"request_text": "Alpha"}
    )
    snapshot = store.snapshot()
    assert snapshot.jobs[0].status == "pending"
    assert snapshot.attempts[("0001", "attempt_001")].projected_report()["stage"] == "cancelled"
    store.append(
        "recovered",
        job_id="0001",
        attempt_id="attempt_001",
        data={
            "report": {
                "ok": False,
                "stage": "dispatch",
                "retryable": False,
                "error": "Historical delivery cannot be disproven.",
            }
        },
    )
    assert store.snapshot().jobs[0].status == "failed_request"


def test_failed_durable_append_returns_no_dispatch_success(tmp_path: Path, monkeypatch) -> None:
    from genmaster.runs import storage

    store = _store(tmp_path)
    store.append("attempt_allocated", job_id="0001", attempt_id="attempt_001", data={})

    def fail_sync(fd):
        raise OSError("disk sync failed")

    monkeypatch.setattr(storage.os, "fsync", fail_sync)
    with pytest.raises(OSError, match="disk sync"):
        store.append("dispatched", job_id="0001", attempt_id="attempt_001", data={"ordinal": 1})


def test_parallel_appends_are_complete_and_consecutive(tmp_path: Path) -> None:
    from concurrent.futures import ThreadPoolExecutor

    store = _store(tmp_path)
    with ThreadPoolExecutor(max_workers=4) as executor:
        list(
            executor.map(lambda n: store.append("label_changed", data={"label": str(n)}), range(40))
        )
    records = [json.loads(line) for line in store.events_file.read_text().splitlines()]
    assert [record["seq"] for record in records] == list(range(1, 41))
    assert {record["data"]["label"] for record in records} == {str(n) for n in range(40)}


def test_converted_uncertainty_preserves_missing_terminal_evidence(tmp_path: Path) -> None:
    store = _store(tmp_path)
    store.append("attempt_allocated", job_id="0001", attempt_id="attempt_001", data={})
    store.append(
        "recovered",
        job_id="0001",
        attempt_id="attempt_001",
        origin="converted",
        data={
            "terminal": False,
            "report": {
                "ok": False,
                "stage": "dispatch",
                "retryable": False,
                "error": "historical uncertainty",
            },
        },
    )
    evidence = store.snapshot().attempts[("0001", "attempt_001")]
    assert evidence.report is None
    assert evidence.projected_report()["stage"] == "dispatch"
    assert store.snapshot().jobs[0].status == "failed_request"
    # A paid collection can subsequently record known results in the same bound
    # attempt; converting a projection must not invent a terminal collection marker.
    store.append(
        "response_received",
        job_id="0001",
        attempt_id="attempt_001",
        data={"raw_response": "paid result"},
    )
    store.append("finished", job_id="0001", attempt_id="attempt_001", data={"report": {"ok": True}})
    assert store.snapshot().jobs[0].status == "completed"


def test_reader_captures_one_prefix_even_when_writer_appends_during_read(
    tmp_path: Path, monkeypatch
) -> None:
    store = _store(tmp_path)
    store.append("label_changed", data={"label": "before"})
    original_open = Path.open
    grown = False

    class PrefixHandle:
        def __init__(self, handle):
            self.handle = handle

        def __enter__(self):
            return self

        def __exit__(self, *args):
            self.handle.close()

        def fileno(self):
            return self.handle.fileno()

        def read(self, size=-1):
            nonlocal grown
            if not grown:
                grown = True
                store.append("label_changed", data={"label": "after"})
            return self.handle.read(size)

    def opening(path, *args, **kwargs):
        handle = original_open(path, *args, **kwargs)
        mode = kwargs.get("mode", args[0] if args else "r")
        return PrefixHandle(handle) if path == store.events_file and mode == "rb" else handle

    monkeypatch.setattr(Path, "open", opening)
    assert store.snapshot().run.label == "before"
    assert store.snapshot().run.label == "after"


@pytest.mark.parametrize(
    "event,data,expected,owns_jobs",
    [
        (
            "batch_abandoned",
            {
                "attestation": "No live batch found in provider console.",
                "at": "2026-10-09T12:00:00Z",
            },
            {
                "state": "abandoned",
                "abandonment_attestation": "No live batch found in provider console.",
                "abandoned_at": "2026-10-09T12:00:00Z",
            },
            False,
        ),
        (
            "batch_cleanup_recorded",
            {},
            {"cleanup_attempted": True, "cleanup_error": None},
            True,
        ),
        (
            "batch_cleanup_recorded",
            {"error": "Provider file deletion failed."},
            {"cleanup_attempted": True, "cleanup_error": "Provider file deletion failed."},
            True,
        ),
    ],
)
def test_format1_dedicated_batch_records_preserve_paid_work_evidence(
    tmp_path: Path, event: str, data: dict, expected: dict, owns_jobs: bool
) -> None:
    from genmaster.runs.models import batch_owns_jobs

    store = _store(tmp_path)
    store.append(
        "batch_state_changed",
        data={
            "run_name": "trial",
            "display_name": "genmaster:trial:submission",
            "submission_id": "submission",
            "state": "collection_failed",
            "model": "test-model",
            "api_format": "gemini",
            "execution_fingerprint": "frozen-intent",
            "provider_name": "batches/paid-work",
            "created_at": "2026-10-09T11:00:00Z",
            "updated_at": "2026-10-09T11:00:00Z",
        },
    )
    store.append(
        "batch_request_prepared",
        job_id="0001",
        key="row-0001",
        data={"request_text": "Alpha"},
    )
    store.append("attempt_allocated", job_id="0001", attempt_id="attempt_001", data={})
    store.append("batch_collection_bound", job_id="0001", attempt_id="attempt_001", data={})
    before = store.snapshot()
    assert before.batch is not None
    assert batch_owns_jobs(before.batch)

    record = store.append(event, data=data)
    after = store.snapshot()
    assert after.batch is not None
    for name, value in expected.items():
        assert getattr(after.batch, name) == value
    assert batch_owns_jobs(after.batch) is owns_jobs
    assert after.batch.updated_at == record.recorded_at
    assert after.batch.provider_name == "batches/paid-work"
    assert after.batch.requests == before.batch.requests
    assert after.batch.job_keys == {"0001": "row-0001"}
    assert after.batch.collection_attempt_ids == {"0001": "attempt_001"}
    assert after.jobs == before.jobs
    assert after.attempts == before.attempts
