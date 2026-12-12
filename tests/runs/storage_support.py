"""Small helpers for asserting and constructing real run-storage evidence."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from genmaster.runs.models import AttemptEvidence, JobManifest, RunSnapshot
from genmaster.runs.storage import RunStorage


def snapshot(root: Path) -> RunSnapshot:
    return RunStorage(root).snapshot()


def job(root: Path, job_id: str) -> JobManifest:
    return next(item for item in snapshot(root).jobs if item.job_id == job_id)


def attempt(root: Path, job_id: str, attempt_id: str) -> AttemptEvidence:
    return snapshot(root).attempts[(job_id, attempt_id)]


def replace_frozen_job(root: Path, job_id: str, **updates: Any) -> None:
    """Edit a frozen row in tests that deliberately exercise drift or invalid storage."""
    store = RunStorage(root)
    records = [json.loads(line) for line in store.jobs_file.read_text().splitlines()]
    matched = False
    for record in records:
        if record["job_id"] == job_id:
            record.update(updates)
            matched = True
            break
    if not matched:
        raise AssertionError(f"frozen job {job_id!r} was not found")
    store.jobs_file.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records)
    )


def replace_frozen_jobs(root: Path, records: list[dict[str, Any]]) -> None:
    """Rewrite frozen rows only in tests that exercise order/count corruption."""
    RunStorage(root).jobs_file.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records)
    )


def event_records(root: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in RunStorage(root).events_file.read_text().splitlines()]


def replace_event_records(root: Path, records: list[dict[str, Any]]) -> None:
    RunStorage(root).events_file.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records)
    )


def remove_event_records(root: Path, *, event: str, job_id: str, attempt_id: str) -> None:
    """Model a readable event prefix ending after dispatch but before terminal evidence."""
    records = [
        record
        for record in event_records(root)
        if not (
            record.get("event") == event
            and record.get("job_id") == job_id
            and record.get("attempt_id") == attempt_id
        )
    ]
    for seq, record in enumerate(records, 1):
        record["seq"] = seq
    replace_event_records(root, records)


def record_failed_attempt(
    root: Path,
    job_id: str,
    attempt_id: str,
    *,
    outcome: str,
    error: str,
) -> None:
    """Append realistic attempt events for selection/resume setup in tests."""
    store = RunStorage(root)
    store.append("attempt_allocated", job_id=job_id, attempt_id=attempt_id, data={})
    if outcome == "failed_request":
        store.append(
            "finished",
            job_id=job_id,
            attempt_id=attempt_id,
            data={
                "report": {
                    "ok": False,
                    "stage": "request",
                    "retryable": True,
                    "error": error,
                }
            },
        )
        return
    if outcome == "failed_validation":
        store.append(
            "prepared",
            job_id=job_id,
            attempt_id=attempt_id,
            data={"request_text": "test request"},
        )
        store.append(
            "dispatched",
            job_id=job_id,
            attempt_id=attempt_id,
            data={"ordinal": 1},
        )
        store.append(
            "response_received",
            job_id=job_id,
            attempt_id=attempt_id,
            data={"raw_response": "incomplete answer"},
        )
        store.append(
            "finished",
            job_id=job_id,
            attempt_id=attempt_id,
            data={
                "report": {
                    "ok": False,
                    "stage": "validation",
                    "retryable": False,
                    "error": error,
                }
            },
        )
        return
    raise ValueError(f"unsupported fixture outcome: {outcome}")
