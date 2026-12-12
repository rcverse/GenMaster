"""Small helpers for tests that exercise the current run storage format."""

from __future__ import annotations

import json
from pathlib import Path

from genmaster.io import atomic_write_json, atomic_write_text, utc_now
from genmaster.runs.models import BatchManifest, BatchRunState
from genmaster.runs.storage import RunStorage


def snapshot(root: Path):
    return RunStorage(root).snapshot()


def set_parameter_contract_version(root: Path, version: int) -> None:
    store = RunStorage(root)
    payload = json.loads(store.run_file.read_text(encoding="utf-8"))
    payload["parameter_contract_version"] = version
    atomic_write_json(store.run_file, payload)


def change_frozen_job_source(root: Path, job_id: str = "0001") -> None:
    store = RunStorage(root)
    jobs = [
        json.loads(line)
        for line in store.jobs_file.read_text(encoding="utf-8").splitlines()
    ]
    job = next(job for job in jobs if job["job_id"] == job_id)
    first_header = store.snapshot().source_headers[0]
    job["source_row_data"][first_header] = "Changed"
    atomic_write_text(
        store.jobs_file,
        "".join(json.dumps(item, ensure_ascii=False) + "\n" for item in jobs),
    )


def append_legacy_uncertain_batch(
    root: Path,
    *,
    state: BatchRunState = "submission_unknown",
    recovery_match_count: int | None = None,
) -> None:
    store = RunStorage(root)
    store.batch_dir.mkdir(parents=True, exist_ok=True)
    run = store.snapshot().run
    now = utc_now()
    manifest = BatchManifest(
        run_name=run.run_name,
        display_name=run.run_name,
        state=state,
        model="local-model",
        api_format="gemini",
        execution_fingerprint=run.execution_fingerprint or "historical",
        recovery_match_count=recovery_match_count,
        created_at=now,
        updated_at=now,
    )
    store.append("batch_state_changed", data=manifest.model_dump(mode="json"))
