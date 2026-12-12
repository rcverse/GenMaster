"""Helpers for building current-format run evidence in app tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from genmaster.runs.storage import RunStorage


def snapshot(root: Path):
    return RunStorage(root).snapshot()


def append_batch_state(root: Path, **changes: Any) -> None:
    RunStorage(root).append("batch_state_changed", data=changes)


def append_attempt(
    root: Path,
    job_id: str,
    *,
    dispatched: bool = False,
    raw_response: str | None = None,
    report: dict[str, Any] | None = None,
    parsed_output: dict[str, Any] | None = None,
    origin: Literal["runtime", "converted"] = "runtime",
) -> str:
    store = RunStorage(root)
    job = next(item for item in store.snapshot().jobs if item.job_id == job_id)
    attempt_id = f"attempt_{job.available_versions + 1:03d}"
    store.append(
        "attempt_allocated",
        job_id=job_id,
        attempt_id=attempt_id,
        data={},
        origin=origin,
    )
    if dispatched:
        store.append(
            "dispatched",
            job_id=job_id,
            attempt_id=attempt_id,
            data={"ordinal": 1},
            origin=origin,
        )
    if raw_response is not None:
        store.append(
            "response_received",
            job_id=job_id,
            attempt_id=attempt_id,
            data={"raw_response": raw_response},
            origin=origin,
        )
    if report is not None:
        store.append(
            "finished",
            job_id=job_id,
            attempt_id=attempt_id,
            data={"report": report, "parsed_output": parsed_output},
            origin=origin,
        )
    return attempt_id
