"""Batch and per-row provider options: new-submission rejection, recovery untouched."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

import pytest

from tests.runs.test_batch import _create_batch_run, _PreparingConnector


def _hand_edit_frozen_field(run_root: Path, field: str) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.storage import RunPaths

    config_file = RunPaths.for_root(run_root).config_file
    config = read_yaml_file(config_file)
    config["input"]["provider_options_field"] = field
    atomic_write_yaml(config_file, config)


def _record_existing_batch(
    run_root: Path,
    *,
    state: Literal["submitted", "submission_unknown"],
    provider_name: str | None = None,
):
    """Write prior-version batch intent in the actual event representation."""
    from genmaster.project.paths import read_yaml_file
    from genmaster.runs.models import BatchManifest
    from genmaster.runs.service import freeze_run
    from genmaster.runs.storage import RunStorage

    freeze_run(run_root)
    store = RunStorage(run_root)
    snapshot = store.snapshot()
    fingerprint = snapshot.run.execution_fingerprint
    assert fingerprint is not None
    config = read_yaml_file(store.recipe_config_file(snapshot.run.recipe_name))
    generation = config["generation"]
    now = "2026-10-09T00:00:00Z"
    manifest = BatchManifest(
        run_name=snapshot.run.run_name,
        display_name=snapshot.run.run_name,
        submission_id="submission-from-previous-version",
        state=state,
        model=generation["model"],
        api_format=generation["api_format"],
        execution_fingerprint=fingerprint,
        provider_name=provider_name,
        provider_state="JOB_STATE_RUNNING" if provider_name else None,
        output_file_name="files/results" if provider_name else None,
        created_at=now,
        updated_at=now,
    )
    store.append("batch_state_changed", data=manifest.model_dump(mode="json"))
    for job in snapshot.jobs:
        store.append(
            "batch_request_prepared",
            job_id=job.job_id,
            key=job.job_id,
            data={
                "request_text": job.source_row_data.get("title", job.job_id),
                "system_instruction": None,
                "file_parts": [],
                "parameters": {"max_output_tokens": 128},
                "parameter_contract_version": 2,
                "recipe_name": snapshot.run.recipe_name,
                "prompt_mode": "default",
                "selected_fields": ["title"],
                "api_format": generation["api_format"],
                "model": generation["model"],
                "execution_mode": "batch",
                "extra_body": {},
                "attachment_hash_scope": "preparation_time",
                "evidence": "prepared_request_intent",
                "evidence_note": "Recorded before batch preparation and submission.",
            },
        )
    return store.snapshot().batch


def test_submit_batch_rejects_a_configured_options_field_before_any_provider_activity(
    tmp_path: Path,
) -> None:
    """A configuration error, not a row error: it applies even when every cell is blank."""

    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunStorage

    run_root = _create_batch_run(tmp_path)
    _hand_edit_frozen_field(run_root, "request_options")
    connector = _PreparingConnector()

    with pytest.raises(ValueError, match="provider_options_field") as exc_info:
        submit_batch_run(run_root, connector)

    assert "gemini" in str(exc_info.value)
    assert connector.prepare_calls == 0
    assert connector.create_calls == 0
    assert RunStorage(run_root).snapshot().batch is None


def test_recovery_of_an_uncertain_submission_ignores_the_options_field(tmp_path: Path) -> None:
    """Recovery uses the request records and does not prepare the batch again."""

    from genmaster.providers.models import BatchState, BatchStatus
    from genmaster.runs.batch import submit_batch_run

    run_root = _create_batch_run(tmp_path)
    class Connector(_PreparingConnector):
        def __init__(self) -> None:
            super().__init__()
            self.matches: tuple[BatchStatus, ...] = ()
            self.list_calls = 0

        def list_batches_by_display_name(self, display_name):
            self.list_calls += 1
            return self.matches

    _hand_edit_frozen_field(run_root, "request_options")
    prior = _record_existing_batch(run_root, state="submission_unknown")
    assert prior is not None
    connector = Connector()

    connector.matches = (
        BatchStatus(
            provider_name="batches/9",
            display_name=prior.display_name,
            raw_state="JOB_STATE_RUNNING",
            state=BatchState.NONTERMINAL,
            output_file_name=None,
        ),
    )
    recovered = submit_batch_run(run_root, connector)

    assert recovered.manifest.state == "submitted"
    assert recovered.manifest.provider_name == "batches/9"
    # No re-preparation or resubmission from the persisted request records.
    assert connector.prepare_calls == 0
    assert connector.create_calls == 0
    assert connector.list_calls == 1


def test_collection_of_a_submitted_batch_ignores_the_options_field(tmp_path: Path) -> None:
    """Collection reads the persisted batch intent and frozen assets, nothing newer."""

    from genmaster.providers.models import (
        BatchLineResult,
        BatchState,
        BatchStatus,
        ProviderResponse,
    )
    from genmaster.runs.batch import reconcile_batch_run
    from genmaster.runs.storage import RunStorage

    run_root = _create_batch_run(tmp_path)

    class Connector(_PreparingConnector):
        display_name = ""

        def get_batch(self, provider_name):
            return BatchStatus(
                provider_name=provider_name,
                display_name=self.display_name,
                raw_state="JOB_STATE_SUCCEEDED",
                state=BatchState.SUCCEEDED,
                output_file_name="files/results",
            )

        def download_batch_results(self, status):
            return (
                b'{"key":"0001","response":{"text":"Alpha"}}\n'
                b'{"key":"0002","response":{"text":"Beta"}}\n'
                b'{"key":"0003","response":{"text":"Gamma"}}\n'
            )

        def parse_batch_result_line(self, line):
            key = line.split('"key":"', 1)[1].split('"', 1)[0]
            return BatchLineResult(key=key, response=ProviderResponse(text=key))

    _hand_edit_frozen_field(run_root, "request_options")
    submitted = _record_existing_batch(
        run_root, state="submitted", provider_name="batches/9"
    )
    assert submitted is not None
    connector = Connector()
    connector.display_name = submitted.display_name

    collected = reconcile_batch_run(run_root, connector)

    assert collected is not None
    assert collected.state == "collected"
    attempt_payload = RunStorage(run_root).snapshot().attempts[
        ("0001", "attempt_001")
    ].request
    assert attempt_payload is not None
    assert attempt_payload["execution_mode"] == "batch"
    # BatchRequestRecord carries no extras, and the batch path is never re-prepared.
    assert attempt_payload["extra_body"] == {}
