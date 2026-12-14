"""Typed resolution views for one production run."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from genmaster.app import runs as app_runs
from genmaster.app.projects import _existing_workspace_project_root
from genmaster.operational import OperationalError
from genmaster.runs.batch import load_batch_manifest
from genmaster.runs.models import JobManifest, batch_owns_jobs
from genmaster.runs.state import (
    is_job_exportable,
    job_output_config,
    job_recipe_name,
    load_run_recipe_configs,
    selected_attempt_outcome,
)
from genmaster.runs.storage import RunPaths, RunStorage, snapshot_read_operation


@dataclass(frozen=True)
class ResolutionRunChoice:
    run_name: str
    label: str | None
    recipe_names: list[str]
    required_jobs: int
    export_ready_jobs: int
    pending_jobs: int
    failed_jobs: int
    skipped_jobs: int


@dataclass(frozen=True)
class ResolutionJobView:
    job_id: str
    source_row_index: int
    recipe_name: str
    status: str
    category: str
    latest_attempt: str | None
    selected_attempt: str | None
    last_error: str | None
    skip_reason: str | None
    retryable: bool
    exportable: bool
    actions: list[str]
    attempts: list[app_runs.JobAttemptView]
    operational_error: OperationalError | None = None


@dataclass(frozen=True)
class ResolutionCategory:
    category_id: str
    label: str
    job_ids: list[str]


@dataclass(frozen=True)
class RunResolutionView:
    project_name: str
    run_name: str
    label: str | None
    recipe_names: list[str]
    log_path: Path
    batch_state: str | None
    provider_owned: bool
    required_jobs: int
    export_ready_jobs: int
    pending_jobs: int
    failed_jobs: int
    skipped_jobs: int
    partial: bool
    run_state: str
    next_action: str
    categories: list[ResolutionCategory]
    actions: list[str]
    skipped_reasons: list[str] = field(default_factory=list)
    next_steps: list[str] = field(default_factory=list)


_CATEGORY_LABELS = {
    "pending": "Pending jobs",
    "request_failures": "Request failures",
    "validation_failures": "Validation failures",
    "alternate_selections": "Alternate selections",
}


@snapshot_read_operation()
def list_resolution_runs(workspace_root: Path, project: str) -> list[ResolutionRunChoice]:
    project_root = _existing_workspace_project_root(workspace_root, project)
    choices: list[ResolutionRunChoice] = []
    try:
        roots = list(reversed(app_runs.list_production_run_roots(project_root)))
        for run_root in roots:
            view = _load_resolution(project_root, run_root)
            choices.append(
                ResolutionRunChoice(
                    run_name=view.run_name,
                    label=view.label,
                    recipe_names=view.recipe_names,
                    required_jobs=view.required_jobs,
                    export_ready_jobs=view.export_ready_jobs,
                    pending_jobs=view.pending_jobs,
                    failed_jobs=view.failed_jobs,
                    skipped_jobs=view.skipped_jobs,
                )
            )
    except ValueError as exc:
        raise app_runs._expected_app_error(exc) from exc
    return choices


@snapshot_read_operation()
def show_resolution(
    workspace_root: Path, project: str, run: str
) -> RunResolutionView:
    project_root, run_root, _, reconciliation = app_runs._resolve_run(
        app_runs.RunRequest(workspace_root, project, run)
    )
    return _load_resolution(project_root, run_root, reconciliation.manifest)


@snapshot_read_operation()
def show_resolution_job(
    workspace_root: Path, project: str, run: str, job: str
) -> ResolutionJobView:
    project_root, run_root, _, _ = app_runs._resolve_run(
        app_runs.RunRequest(workspace_root, project, run)
    )
    try:
        inspection, _ = app_runs.load_run_inspection_view(
            project_root, run_name=run_root.name, job_id=job
        )
    except ValueError as exc:
        raise app_runs._expected_app_error(exc) from exc
    if not isinstance(inspection, app_runs.JobInspectionView):
        raise TypeError("Expected a job inspection view.")
    return _job_view(inspection)


def _load_resolution(
    project_root: Path,
    run_root: Path,
    batch_manifest=None,
) -> RunResolutionView:
    inspection, _ = app_runs.load_run_inspection_view(
        project_root, run_name=run_root.name, job_id=None
    )
    if not isinstance(inspection, app_runs.RunInspectionView):
        raise TypeError("Expected a run inspection view.")
    batch = batch_manifest or load_batch_manifest(RunPaths.for_root(run_root))
    provider_owned = batch_owns_jobs(batch)
    paths = RunPaths.for_root(run_root)
    snapshot = RunStorage(run_root).snapshot()
    manifest = snapshot.run
    jobs = [] if provider_owned else sorted(
        snapshot.jobs, key=lambda job: (job.source_row_index, job.job_id)
    )
    configs = load_run_recipe_configs(paths) if jobs else {}
    categorized_jobs = []
    for job in jobs:
        selected = (
            snapshot.attempts.get((job.job_id, job.selected_attempt))
            if job.selected_attempt else None
        )
        config = job_output_config(configs, manifest, job)
        has_payload = selected is not None and (
            selected.parsed_output is not None
            if config.schema_config.structured_output
            else selected.raw_response is not None
        )
        exportable = is_job_exportable(
            job,
            selected_attempt_outcome=selected_attempt_outcome(paths, job),
            has_export_payload=has_payload,
        )
        categorized_jobs.append((job, _job_category(job, exportable=exportable)))
    categories = [
        ResolutionCategory(
            category_id,
            label,
            [job.job_id for job, category in categorized_jobs if category == category_id],
        )
        for category_id, label in _CATEGORY_LABELS.items()
        if any(category == category_id for _, category in categorized_jobs)
    ]
    present = {category.category_id for category in categories}
    unresolved = bool(present & {"pending", "request_failures", "validation_failures"})
    # Rows not yet sent, nothing failed and no batch: continued by resume, nothing to resolve.
    only_pending = (
        batch is None
        and unresolved
        and not present & {"request_failures", "validation_failures"}
    )
    actions = ["exit"]
    if not provider_owned:
        if not inspection.partial:
            actions.insert(0, "export")
        elif inspection.export_ready_jobs:
            actions.insert(0, "export_partial")
    recipe_names = list(dict.fromkeys(job_recipe_name(job, manifest) for job in jobs)) or (
        manifest.recipe_names or [manifest.recipe_name]
    )
    return RunResolutionView(
        project_name=project_root.name,
        run_name=inspection.run_name,
        label=inspection.label,
        recipe_names=recipe_names,
        log_path=inspection.log_path,
        batch_state=batch.state if batch is not None else None,
        provider_owned=provider_owned,
        required_jobs=inspection.required_jobs,
        export_ready_jobs=inspection.export_ready_jobs,
        pending_jobs=inspection.pending_jobs,
        failed_jobs=inspection.failed_jobs,
        skipped_jobs=inspection.skipped_jobs,
        partial=inspection.partial,
        run_state=(
            batch.state
            if batch is not None and provider_owned
            else "incomplete"
            if only_pending
            else "needs_resolution"
            if unresolved
            else "complete"
        ),
        next_action=app_runs.batch_next_action(batch)
        if provider_owned and batch is not None
        else "resume"
        if only_pending
        else "resolve"
        if unresolved
        else "export",
        next_steps=app_runs.batch_next_steps(project_root.name, batch)
        if provider_owned and batch is not None
        else [],
        categories=categories,
        actions=actions,
        skipped_reasons=[
            f"{job.job_id}: {job.last_error}" for job in jobs
            if job.status == "skipped" and job.last_error
        ],
    )


def _job_view(inspection: app_runs.JobInspectionView) -> ResolutionJobView:
    category = _job_category(inspection, exportable=inspection.exportable)
    return ResolutionJobView(
        job_id=inspection.job_id,
        source_row_index=inspection.source_row_index,
        recipe_name=inspection.recipe_name,
        status=inspection.status,
        category=category,
        latest_attempt=inspection.latest_attempt,
        selected_attempt=inspection.selected_attempt,
        last_error=_clean_error(inspection.last_error),
        skip_reason=inspection.last_error if inspection.status == "skipped" else None,
        retryable=inspection.retryable,
        exportable=inspection.exportable,
        actions=_job_actions(category, inspection.attempts),
        attempts=inspection.attempts,
        operational_error=inspection.operational_error,
    )


def _job_category(
    job: JobManifest | app_runs.JobInspectionView, *, exportable: bool
) -> str:
    if job.status == "skipped":
        return "skipped"
    if exportable and job.latest_attempt != job.selected_attempt:
        return "alternate_selections"
    if job.status == "pending":
        return "pending"
    if job.status == "failed_request":
        return "request_failures"
    if job.status == "failed_validation" and not exportable:
        return "validation_failures"
    if exportable and (job.override_active or job.latest_attempt != job.selected_attempt):
        return "alternate_selections"
    return "resolved"


def _job_actions(
    category: str,
    attempts: list[app_runs.JobAttemptView],
) -> list[str]:
    if category == "pending":
        return ["resume", "skip", "leave"]
    if category == "request_failures":
        return ["inspect", "resume", "skip", "leave"]
    if category == "validation_failures":
        return [
            "inspect",
            "resume",
            *(["accept"] if any(attempt.selectable for attempt in attempts) else []),
            "skip",
            "leave",
        ]
    if category == "alternate_selections":
        return ["keep", "inspect", "resume", "accept"]
    return []


def _clean_error(error: str | None) -> str | None:
    if error is None:
        return None
    return error.split(": ", 1)[-1]
