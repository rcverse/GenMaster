"""Pure event folding and local run selection/recovery predicates."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, cast

from genmaster.io import read_yaml_file
from genmaster.project.models import RecipeConfig
from genmaster.providers.models import OutcomeKind, ProviderOutcome
from genmaster.runs.locking import is_sending_elsewhere, run_liveness
from genmaster.runs.models import (
    AttemptEvidence,
    BatchManifest,
    BatchRequestRecord,
    JobManifest,
    RunEvent,
    RunManifest,
    RunSnapshot,
)
from genmaster.runs.outcomes import attempt_outcome, judge_response
from genmaster.runs.storage import RunPaths, RunStorage
from genmaster.schema import load_json_schema
from genmaster.types import JobStatus

_ATTEMPT_REPORT_STAGES = {"cancelled", "dispatch", "request", "validation"}


def job_recipe_name(job: JobManifest, run: RunManifest) -> str:
    return job.recipe_name or run.recipe_name


def job_output_config(
    configs: dict[str, RecipeConfig], run: RunManifest, job: JobManifest
) -> RecipeConfig:
    """Use the run default for output shape when a row named a missing recipe."""

    return configs.get(job_recipe_name(job, run)) or configs[run.recipe_name]


def load_run_recipe_configs(
    paths: RunPaths, *, allow_retired_api_formats: bool = False
) -> dict[str, RecipeConfig]:
    """Load frozen recipes; applied-preview replay may read retired names without dispatch."""

    store = RunStorage(paths.root)
    run = store.snapshot().run
    return {
        name: _load_recipe_config(
            store, name, allow_retired_api_formats=allow_retired_api_formats
        )
        for name in run.recipe_names or [run.recipe_name]
    }


def _load_recipe_config(
    store: RunStorage, name: str, *, allow_retired_api_formats: bool
) -> RecipeConfig:
    payload = read_yaml_file(store.recipe_config_file(name))
    if allow_retired_api_formats:
        from genmaster.providers.registry import RETIRED_API_FORMATS

        generation = payload.get("generation")
        if isinstance(generation, dict):
            retired = generation.get("api_format")
            if retired in RETIRED_API_FORMATS:
                generation["api_format"] = RETIRED_API_FORMATS[retired]
    return RecipeConfig.model_validate(payload)


def is_job_accepted_for_downstream_use(
    manifest: JobManifest, *, selected_attempt_outcome: str | None = None
) -> bool:
    if manifest.status == "skipped" or manifest.selected_attempt is None:
        return False
    return manifest.override_active or selected_attempt_outcome == "completed"


def selected_attempt_outcome(paths: RunPaths, manifest: JobManifest) -> str | None:
    if manifest.selected_attempt is None:
        return None
    return load_attempt_outcome(paths, manifest.job_id, manifest.selected_attempt)


def load_attempt_outcome(paths: RunPaths, job_id: str, attempt_id: str) -> str:
    evidence = RunStorage(paths.root).snapshot().attempts.get((job_id, attempt_id))
    return attempt_outcome(evidence.projected_report()) if evidence else "unknown"


def load_attempt_report(paths: RunPaths, job_id: str, attempt_id: str) -> dict[str, Any]:
    return RunStorage(paths.root).snapshot().attempts[(job_id, attempt_id)].projected_report()


def load_job_manifest(paths: RunPaths, job_id: str) -> JobManifest:
    for job in RunStorage(paths.root).snapshot().jobs:
        if job.job_id == job_id:
            return job
    raise ValueError(f"Job {job_id!r} does not exist in run {paths.root.name!r}.")


def load_job_manifests(paths: RunPaths) -> list[JobManifest]:
    return RunStorage(paths.root).snapshot().jobs


def project_job_manifests(paths: RunPaths) -> list[JobManifest]:
    return RunStorage(paths.root).snapshot().jobs


def jobs_as_of_now(paths: RunPaths) -> list[JobManifest]:
    """Jobs for a reader: a row another process is still waiting for is sending, not failed.

    The projection reads an unfinished attempt as if its process had died, which is what a
    later command must assume. While that process holds the run, the row is only on its way.
    """
    snapshot = RunStorage(paths.root).snapshot()
    waiting = {
        evidence.job_id
        for evidence in snapshot.attempts.values()
        if evidence.report is None and evidence.dispatches
    }
    if not waiting or not is_sending_elsewhere(run_liveness(paths.root)):
        return snapshot.jobs
    return [
        job.model_copy(update={"status": "sending", "last_error": None})
        if job.job_id in waiting
        else job
        for job in snapshot.jobs
    ]


def judge_saved_responses(
    store: RunStorage, fingerprint: str | None, waiting: list[tuple[AttemptEvidence, str]]
) -> None:
    """Check responses whose process died first, as that process would have.

    Each attempt comes with its recipe's name. Only the files the run froze can judge a
    response: when they changed or cannot be read, the attempt stays open and uncertain.
    """
    from genmaster.runs.service import fingerprint_intent

    try:
        frozen = fingerprint_intent(store.frozen_fingerprint_payload())
    except (OSError, ValueError):
        return
    if fingerprint is not None and fingerprint != frozen:
        return
    for evidence, recipe_name in waiting:
        try:
            verdict = _judge_saved_response(store, evidence, recipe_name)
        except (OSError, ValueError):
            continue
        evidence.verdict = verdict
        evidence.parsed_output = verdict.get("parsed_output")
        evidence.extraction = verdict.get("extraction")


def _judge_saved_response(
    store: RunStorage, evidence: AttemptEvidence, recipe_name: str
) -> dict[str, Any]:
    config = _load_recipe_config(store, recipe_name, allow_retired_api_formats=True)
    settings = config.schema_config
    schema = (
        load_json_schema(store.recipe_asset_dir(recipe_name, "schema") / settings.schema_file)
        if settings.structured_output and settings.schema_file
        else None
    )
    saved = evidence.provider_outcome
    assert evidence.raw_response is not None
    return judge_response(
        evidence.raw_response,
        ProviderOutcome(**{**saved, "kind": OutcomeKind(saved["kind"])}) if saved else None,
        config=config,
        schema=schema,
    )


def recover_incomplete_attempts(paths: RunPaths, *, write: bool = True) -> list[JobManifest]:
    store = RunStorage(paths.root)
    snapshot = store.snapshot()
    if not write:
        return snapshot.jobs
    for evidence in snapshot.attempts.values():
        if evidence.report is not None or evidence.has_unjudged_response:
            continue
        # A checked response ends its attempt with the record a live run would have written.
        store.append(
            "finished" if evidence.verdict is not None else "recovered",
            job_id=evidence.job_id,
            attempt_id=evidence.attempt_id,
            data=evidence.verdict or {"report": evidence.projected_report()},
        )
    return store.snapshot().jobs


def is_job_exportable(
    manifest: JobManifest,
    *,
    selected_attempt_outcome: str | None = None,
    has_export_payload: bool = False,
) -> bool:
    return (
        is_job_accepted_for_downstream_use(
            manifest, selected_attempt_outcome=selected_attempt_outcome
        )
        and has_export_payload
    )


def apply_terminal_job_outcome(
    job: JobManifest, *, attempt_id: str, outcome: str, error: str | None = None
) -> None:
    """Apply known terminal facts without allocating versions or writing evidence."""
    job.latest_attempt = attempt_id
    if outcome == "completed":
        job.status = "completed"
        job.selected_attempt = attempt_id
        job.override_active = False
        job.override_reason = None
        job.last_error = None
    else:
        job.status = "pending" if outcome == "cancelled" else cast(JobStatus, outcome)
        job.last_error = error


def fold_events(
    raw_run: dict[str, Any],
    raw_jobs: list[dict[str, Any]],
    events: list[RunEvent],
    *,
    judge_saved: Callable[[str | None, list[tuple[AttemptEvidence, str]]], None] | None = None,
) -> RunSnapshot:
    """Project one complete new-format log prefix without mutating evidence.

    ``judge_saved`` checks the responses that no process lived to check.
    """
    run_values = dict(raw_run)
    jobs: dict[str, JobManifest] = {}
    for raw in raw_jobs:
        if raw.get("run_name") != raw_run["run_name"]:
            raise ValueError("Frozen job records a different run identity.")
        if raw.get("status") == "dispatch_unknown":
            raw = {**raw, "status": "failed_request"}
        job = JobManifest.model_validate(raw)
        if job.job_id in jobs:
            raise ValueError(f"Duplicate frozen job identity: {job.job_id}")
        jobs[job.job_id] = job
    attempts: dict[tuple[str, str], AttemptEvidence] = {}
    prepared_records: dict[int, dict[str, Any]] = {}
    batch_requests: list[dict[str, Any]] = []
    batch_values: dict[str, Any] | None = None
    history = list(run_values.get("approval_history", []))
    export_settings: dict[str, Any] = {}

    # A skip, a choice or a newer attempt decides the row, whenever the older one is closed.
    open_attempts: dict[str, tuple[str, str]] = {}
    overtaken: set[tuple[str, str]] = set()

    def overtake(job_id: str) -> None:
        if job_id in open_attempts:
            overtaken.add(open_attempts.pop(job_id))

    def apply_report(job: JobManifest, evidence: AttemptEvidence, report: dict[str, Any]):
        if not isinstance(report.get("ok"), bool):
            raise ValueError("Terminal evidence requires a boolean ok value.")
        if not report["ok"] and report.get("stage") not in _ATTEMPT_REPORT_STAGES:
            raise ValueError("Terminal evidence requires a recognized stage.")
        if (evidence.job_id, evidence.attempt_id) in overtaken:
            return
        outcome = attempt_outcome(report)
        error = report.get("error")
        if outcome != "cancelled":
            error = error or job.last_error
        apply_terminal_job_outcome(
            job, attempt_id=evidence.attempt_id, outcome=outcome, error=error
        )

    for event in events:
        data = event.data
        job = jobs.get(event.job_id) if event.job_id is not None else None
        if event.job_id is not None and job is None:
            raise ValueError(f"Event {event.seq} references unknown job {event.job_id!r}.")
        identity = (event.job_id or "", event.attempt_id or "")
        if event.event == "attempt_allocated":
            if job is None or event.attempt_id is None:
                raise ValueError("Attempt allocation needs job and attempt identities.")
            if identity in attempts:
                raise ValueError(f"Duplicate attempt allocation: {identity}")
            expected = f"attempt_{job.available_versions + 1:03d}"
            if event.attempt_id != expected:
                raise ValueError(f"Attempt history gap for job {job.job_id}: expected {expected}.")
            evidence = AttemptEvidence(job.job_id, event.attempt_id)
            if "prepared_seq" in data:
                prepared_seq = data["prepared_seq"]
                if prepared_seq not in prepared_records:
                    raise ValueError("Collection references missing prepared request evidence.")
                evidence.request = prepared_records[prepared_seq]
                evidence.prepared_seq = prepared_seq
                evidence.provider_key = event.key
            attempts[(job.job_id, event.attempt_id)] = evidence
            overtake(job.job_id)
            open_attempts[job.job_id] = (job.job_id, event.attempt_id)
            job.available_versions += 1
        elif event.event in {
            "prepared",
            "dispatched",
            "response_received",
            "finished",
            "recovered",
        }:
            evidence = attempts.get(identity)
            if job is None or evidence is None:
                raise ValueError(f"Event {event.seq} references an unallocated attempt.")
            if evidence.report is not None:
                raise ValueError(f"Attempt {event.attempt_id} is already terminal.")
            if event.event == "prepared":
                if evidence.request is not None:
                    raise ValueError("Attempt already has prepared evidence.")
                evidence.request = data
                evidence.prepared_seq = event.seq
            elif event.event == "dispatched":
                if data.get("ordinal") != len(evidence.dispatches) + 1:
                    raise ValueError("Dispatch ordinals must be consecutive within an attempt.")
                evidence.dispatches.append(
                    {
                        "job_id": job.job_id,
                        "attempt_id": event.attempt_id,
                        "recorded_at": event.recorded_at,
                        **data,
                    }
                )
            elif event.event == "response_received":
                if evidence.raw_response is not None:
                    raise ValueError("Attempt already has a provider response.")
                evidence.raw_response = data["raw_response"]
                evidence.provider_outcome = data.get("provider_outcome")
                evidence.provider_report = data.get("provider_report")
            else:
                report = data["report"]
                if event.event == "recovered" and data.get("terminal") is False:
                    evidence.recovery_report = report
                else:
                    evidence.report = report
                evidence.parsed_output = data.get("parsed_output")
                if event.event == "finished":
                    evidence.extraction = data.get("extraction")
                open_attempts.pop(job.job_id, None)
                apply_report(job, evidence, report)
        elif event.event == "accepted":
            evidence = attempts.get(identity)
            if job is None or evidence is None or evidence.report is None:
                raise ValueError("Acceptance needs an existing terminal attempt.")
            outcome = attempt_outcome(evidence.report)
            if outcome not in {"completed", "failed_validation"}:
                raise ValueError("Attempt is not eligible for acceptance.")
            reason = data.get("reason")
            if outcome == "failed_validation" and (not reason or evidence.raw_response is None):
                raise ValueError("Failed validation needs a reason and export payload.")
            if job.status == "skipped":
                # Choosing an answer undoes the skip: the row reads as its last attempt left it.
                last = attempts[(job.job_id, job.latest_attempt or evidence.attempt_id)]
                report = last.projected_report()
                apply_terminal_job_outcome(
                    job,
                    attempt_id=last.attempt_id,
                    outcome=attempt_outcome(report),
                    error=report.get("error"),
                )
            overtake(job.job_id)
            job.selected_attempt = evidence.attempt_id
            job.override_active = outcome == "failed_validation"
            job.override_reason = reason if job.override_active else None
        elif event.event == "skipped":
            if job is None:
                raise ValueError("Skip needs a job.")
            overtake(job.job_id)
            job.status = "skipped"
            # GenMaster 0.2.0 could record an empty reason; the run stays readable.
            job.last_error = data.get("reason") or None
        elif event.event == "converted_job_state":
            if job is None or event.origin != "converted":
                raise ValueError("Converted state requires converter provenance and a job.")
            for name in (
                "status",
                "latest_attempt",
                "selected_attempt",
                "override_active",
                "override_reason",
                "last_error",
            ):
                if name in data:
                    value = data[name]
                    if name == "status" and value == "dispatch_unknown":
                        value = "failed_request"
                    setattr(job, name, value)
            if job.selected_attempt and (job.job_id, job.selected_attempt) not in attempts:
                raise ValueError("Converted selection references a missing attempt.")
        elif event.event == "approval_recorded":
            history.append(data["approval"])
        elif event.event == "label_changed":
            run_values["label"] = data["label"]
        elif event.event == "export_settings_changed":
            export_settings = data
        elif event.event == "execution_started":
            if run_values.get("first_execution_at") is not None:
                raise ValueError("Run already records first execution.")
            run_values["first_execution_at"] = data.get("at", event.recorded_at)
            run_values["execution_fingerprint"] = data["execution_fingerprint"]
        elif event.event == "execution_finished":
            run_values["execution_stop"] = data["execution_stop"]
        elif event.event == "execution_mode_changed":
            run_values["execution_mode"] = data["execution_mode"]
        elif event.event == "storage_converted":
            if event.origin != "converted":
                raise ValueError("Storage conversion requires converter provenance.")
            run_values["execution_fingerprint"] = data.get("execution_fingerprint")
        elif event.event == "batch_request_prepared":
            if job is None or event.key is None:
                raise ValueError("Batch request needs job and key identities.")
            prepared_records[event.seq] = data
            batch_requests.append({"job_id": job.job_id, "key": event.key, **data})
        elif event.event == "batch_state_changed":
            if data.get("reset_requests"):
                batch_requests = []
            if batch_values is None:
                batch_values = dict(data)
            else:
                batch_values.update(data)
            if data.get("reset_requests"):
                batch_values["collection_attempt_ids"] = {}
                batch_values["collected_job_ids"] = []
            if data.get("collected") and event.job_id:
                collected = batch_values.setdefault("collected_job_ids", [])
                if event.job_id not in collected:
                    collected.append(event.job_id)
        elif event.event.startswith("batch_"):
            if batch_values is None:
                raise ValueError("Batch transition requires existing preparation state.")
            if event.event == "batch_upload_recorded":
                batch_values.setdefault("uploads", []).append(data["upload"])
            elif event.event == "batch_uploads_selected":
                batch_values["active_upload_resource_names"] = data["resource_names"]
            elif event.event == "batch_collection_bound":
                if job is None or event.attempt_id is None:
                    raise ValueError("Collection binding requires job and attempt identities.")
                batch_values.setdefault("collection_attempt_ids", {})[job.job_id] = event.attempt_id
            elif event.event == "batch_abandoned":
                batch_values.update(
                    state="abandoned",
                    abandonment_attestation=data["attestation"],
                    abandoned_at=data.get("at", event.recorded_at),
                )
            elif event.event == "batch_cleanup_recorded":
                batch_values.update(cleanup_attempted=True, cleanup_error=data.get("error"))
            batch_values["updated_at"] = data.get("updated_at", event.recorded_at)

    waiting = [
        (evidence, jobs[evidence.job_id].recipe_name or run_values["recipe_name"])
        for evidence in attempts.values()
        if evidence.has_unjudged_response
    ]
    if waiting and judge_saved is not None:
        judge_saved(run_values.get("execution_fingerprint"), waiting)
    # Project unfinished attempts without writing recovery.
    for evidence in attempts.values():
        job = jobs[evidence.job_id]
        if evidence.report is None:
            apply_report(job, evidence, evidence.projected_report())
    run_values["approval_history"] = history
    run_values["selected_row_count"] = len(jobs)
    run_values["selected_row_indices"] = [job.source_row_index for job in jobs.values()]
    run_values["job_counts"] = {}
    for job in jobs.values():
        counts = run_values["job_counts"]
        counts[job.status] = counts.get(job.status, 0) + 1
    batch = None
    if batch_values is not None:
        batch_values["requests"] = [
            BatchRequestRecord.model_validate(item) for item in batch_requests
        ]
        batch_values["job_keys"] = {
            request.job_id: request.key for request in batch_values["requests"]
        }
        collected = set(batch_values.get("collected_job_ids", []))
        batch_values["collected_job_ids"] = [
            request.job_id for request in batch_values["requests"] if request.job_id in collected
        ]
        batch = BatchManifest.model_validate(batch_values)
    return RunSnapshot(
        RunManifest.model_validate(run_values),
        list(jobs.values()),
        attempts,
        events,
        list(raw_run.get("source_headers", [])),
        batch,
        export_settings,
    )
