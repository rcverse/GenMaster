"""Run-based execution engine and resume/select/skip helpers."""

from __future__ import annotations

import threading
from concurrent.futures import Future, ThreadPoolExecutor
from contextvars import copy_context
from dataclasses import asdict, dataclass
from pathlib import Path
from queue import SimpleQueue
from typing import Any, Callable, Dict, Iterable, Literal, Optional

from genmaster.errors import (
    BatchOwnershipError,
    GenerationConfigError,
    ProviderAmbiguousError,
    ProviderPermanentError,
    ProviderResponseError,
    ProviderRetryableResponseError,
    ProviderTransientError,
    ProviderUploadError,
    RowOptionsError,
    RuntimeOutputValidationError,
)
from genmaster.io import utc_now
from genmaster.logs import bind_logger
from genmaster.operational import OperationalError, operational_error
from genmaster.project.models import RecipeConfig
from genmaster.providers.errors import redact_sensitive_text
from genmaster.providers.models import (
    OutcomeKind,
    PreparedRequest,
    ProviderConnector,
    ProviderOutcome,
    ProviderResponse,
)
from genmaster.providers.registry import prepare_request
from genmaster.runs.locking import run_mutation_lock
from genmaster.runs.models import AttemptEvidence, JobManifest, RunManifest
from genmaster.runs.requests import (
    RunRequestContext,
    build_provider_request,
    load_run_output_schema,
    load_run_request_context,
)
from genmaster.runs.service import (
    CURRENT_PARAMETER_CONTRACT_VERSION,
    ensure_current_contract_version,
    freeze_run,
    validate_run_fingerprint,
)
from genmaster.runs.state import (
    apply_terminal_job_outcome,
    is_job_accepted_for_downstream_use,
    job_recipe_name,
    load_attempt_outcome,
    load_attempt_report,
    load_job_manifest,
    load_job_manifests,
    load_run_recipe_configs,
    project_job_manifests,
    recover_incomplete_attempts,
    selected_attempt_outcome,
)
from genmaster.runs.stopping import current_stop, honouring_stop_requests, stopping_scope
from genmaster.runs.storage import (
    RunPaths,
    RunStorage,
    read_run_record,
    run_source_headers,
    snapshot_read_operation,
    write_run_record,
)
from genmaster.schema import (
    validate_runtime_output,
)
from genmaster.types import ResumeScope


@dataclass(frozen=True)
class RunProgressEvent:
    """Provider-neutral progress update for run execution."""

    kind: str
    run_root: Path
    run_name: str
    total_jobs: int
    completed_jobs: int
    job_id: str | None = None
    observed_at: str | None = None
    inflight_jobs: int | None = None
    job_status: str | None = None
    failure_detail: str | None = None
    operational_error: OperationalError | None = None


@dataclass(frozen=True)
class _JobResult:
    status: str
    failure_detail: str | None = None
    operational_error: OperationalError | None = None


ProgressCallback = Callable[[RunProgressEvent], None]

# A per-recipe connector factory: multi-recipe runs build one connector per recipe.
ConnectorFor = Callable[[str], ProviderConnector]


def _normalize_connector(connector: ProviderConnector | ConnectorFor) -> ConnectorFor:
    """Accept either one connector or a per-recipe factory.

    Connector classes define no __call__, so callable() discriminates cleanly and every
    existing caller that passes a single connector keeps working untouched.
    """

    if callable(connector):
        return connector
    return lambda _recipe_name: connector


RETRY_BACKOFF_BASE_SECONDS = 1.0
MAX_RETRY_DELAY_SECONDS = 30.0


def _ensure_batch_mutation_allowed(paths: RunPaths) -> None:
    """Block sync job mutations while a batch can still mutate the run."""

    from genmaster.runs.batch import load_batch_manifest

    manifest = load_batch_manifest(paths)
    from genmaster.runs.models import batch_owns_jobs

    if not batch_owns_jobs(manifest):
        return
    assert manifest is not None
    raise BatchOwnershipError(
        project_name=paths.root.parents[1].name,
        run_name=manifest.run_name,
        batch_state=manifest.state,
    )


@dataclass
class _ExecutionProgress:
    total_jobs: int
    finished_job_ids: set[str]
    initial_job_states: dict[str, tuple[str, int, str | None]]
    initial_results: dict[str, _JobResult]


def execute_run(
    run_root: Path,
    connector: ProviderConnector | ConnectorFor,
    *,
    job_ids: Optional[Iterable[str]] = None,
    rerun_resolved: bool = False,
    progress_callback: ProgressCallback | None = None,
) -> list[str]:
    """Execute pending jobs while serializing mutations for this run."""

    with run_mutation_lock(run_root):
        return _execute_run(
            run_root,
            connector,
            job_ids=job_ids,
            rerun_resolved=rerun_resolved,

            progress_callback=progress_callback,
        )


def _execute_run(
    run_root: Path,
    connector: ProviderConnector | ConnectorFor,
    *,
    job_ids: Optional[Iterable[str]] = None,
    rerun_resolved: bool = False,
    progress_callback: ProgressCallback | None = None,
) -> list[str]:
    """Execute pending jobs in a run workspace."""

    paths = RunPaths.for_root(run_root)
    _ensure_batch_mutation_allowed(paths)
    recover_incomplete_attempts(paths)
    if job_ids is None:
        selected_job_ids = [
            manifest.job_id
            for manifest in load_job_manifests(paths)
            if manifest.status != "skipped"
            and (rerun_resolved or not _has_accepted_output(paths, manifest))
        ]
    else:
        selected_job_ids = list(job_ids)
    return _run_jobs(
        run_root,
        connector,
        selected_job_ids,
        rerun_resolved=rerun_resolved,

        progress_callback=progress_callback,
    )


@dataclass(frozen=True)
class ResumeSelection:
    job_ids: list[str]
    empty_target_reason: str | None = None


@dataclass(frozen=True)
class ResumeExecution:
    processed_job_ids: list[str]
    empty_target_reason: str | None = None


def resume_run(
    run_root: Path,
    connector: ProviderConnector | ConnectorFor,
    *,
    job_ids: Optional[Iterable[str]] = None,
    scope: ResumeScope = "unfinished",
    limit: int | None = None,
    rerun_resolved: bool = False,
    progress_callback: ProgressCallback | None = None,
) -> list[str]:
    """Resume eligible jobs while serializing mutations for this run."""
    return resume_planned_run(
        run_root,
        lambda: connector,
        job_ids=job_ids,
        scope=scope,
        limit=limit,
        rerun_resolved=rerun_resolved,

        progress_callback=progress_callback,
    ).processed_job_ids


def resume_planned_run(
    run_root: Path,
    prepare_execution: Callable[[], ProviderConnector | ConnectorFor],
    *,
    job_ids: Optional[Iterable[str]] = None,
    scope: ResumeScope = "unfinished",
    limit: int | None = None,
    rerun_resolved: bool = False,
    progress_callback: ProgressCallback | None = None,
) -> ResumeExecution:
    """Recheck the approved targets under lock before provider or logging setup."""
    with run_mutation_lock(run_root):
        return _resume_planned_run(
            run_root,
            prepare_execution,
            job_ids=job_ids,
            scope=scope,
            limit=limit,
            rerun_resolved=rerun_resolved,

            progress_callback=progress_callback,
        )


def _resume_planned_run(
    run_root: Path,
    prepare_execution: Callable[[], ProviderConnector | ConnectorFor],
    *,
    job_ids: Optional[Iterable[str]] = None,
    scope: ResumeScope = "unfinished",
    limit: int | None = None,
    rerun_resolved: bool = False,
    progress_callback: ProgressCallback | None = None,
) -> ResumeExecution:
    """Select and dispatch approved jobs. The caller must hold the run mutation lock."""
    paths = RunPaths.for_root(run_root)
    _ensure_batch_mutation_allowed(paths)
    recover_incomplete_attempts(paths)
    selection = plan_resume_selection(
        run_root,
        job_ids=job_ids,
        scope=scope,
        limit=limit,
        rerun_resolved=rerun_resolved,

    )
    if not selection.job_ids:
        return ResumeExecution([], selection.empty_target_reason)
    connector = prepare_execution()
    processed = _run_jobs(
        run_root,
        connector,
        selection.job_ids,
        rerun_resolved=rerun_resolved,

        progress_callback=progress_callback,
    )
    return ResumeExecution(processed)


def plan_resume_job_ids(
    run_root: Path,
    *,
    job_ids: Optional[Iterable[str]] = None,
    scope: ResumeScope = "unfinished",
    limit: int | None = None,
    rerun_resolved: bool = False,
) -> list[str]:
    """Plan eligible ids through the shared reason-bearing selection."""
    return plan_resume_selection(
        run_root,
        job_ids=job_ids,
        scope=scope,
        limit=limit,
        rerun_resolved=rerun_resolved,

    ).job_ids


def plan_resume_selection(
    run_root: Path,
    *,
    job_ids: Optional[Iterable[str]] = None,
    scope: ResumeScope = "unfinished",
    limit: int | None = None,
    rerun_resolved: bool = False,
) -> ResumeSelection:
    """Plan which job ids resume would execute without starting generation."""

    if scope not in {"unfinished", "pending"}:
        raise ValueError(
            "Resume scope must be unfinished or pending; preview again with --dry-run."
        )
    if limit is not None and limit < 1:
        raise ValueError("Resume limit must be at least 1.")

    paths = RunPaths.for_root(run_root)
    _ensure_batch_mutation_allowed(paths)
    ensure_current_contract_version(
        RunManifest.model_validate(read_run_record(paths.root)),
        project_name=run_root.parents[1].name,
    )
    validate_run_fingerprint(run_root)
    projected = {job.job_id: job for job in project_job_manifests(paths)}
    candidates = (
        list(projected.values())
        if job_ids is None
        else [
            projected[job_id] if job_id in projected else load_job_manifest(paths, job_id)
            for job_id in dict.fromkeys(job_ids)
        ]
    )
    selected_job_ids = [
        manifest.job_id
        for manifest in candidates
        if is_job_resume_eligible(
            paths,
            manifest,
            scope=scope,
            rerun_resolved=rerun_resolved,

        )
    ]
    if limit is not None:
        selected_job_ids = selected_job_ids[:limit]
    reason = None
    if not selected_job_ids:
        reasons = [f"No eligible jobs for scope {scope!r} in the selected targets."]
        if any(
            manifest.status in {"completed", "skipped"} or _has_accepted_output(paths, manifest)
            for manifest in candidates
        ):
            reasons.append("Resolved work needs --rerun-resolved.")
        if scope == "pending" and any(
            manifest.status.startswith("failed") for manifest in candidates
        ):
            reasons.append("Failed rows are selected by --scope unfinished.")
        reason = " ".join(reasons)
    return ResumeSelection(selected_job_ids, reason)


def select_run_attempt(
    run_root: Path,
    job_id: str,
    attempt_id: str,
    reason: str | None = None,
) -> None:
    """Select a previous attempt as the accepted output for a job."""

    with run_mutation_lock(run_root):
        _select_run_attempt(run_root, job_id, attempt_id, reason)


def _select_run_attempt(
    run_root: Path,
    job_id: str,
    attempt_id: str,
    reason: str | None = None,
) -> None:

    paths = RunPaths.for_root(run_root)
    _ensure_batch_mutation_allowed(paths)
    recover_incomplete_attempts(paths)
    if (job_id, attempt_id) not in RunStorage(run_root).snapshot().attempts:
        raise ValueError(f"Attempt {attempt_id!r} does not exist for job {job_id!r}.")

    manifest = load_job_manifest(paths, job_id)
    if manifest.status == "skipped":
        raise ValueError("Cannot select an attempt on a skipped job.")
    outcome = load_attempt_outcome(paths, job_id, attempt_id)
    if outcome == "failed_request":
        raise ValueError("Cannot select a request-failed attempt.")
    if outcome == "cancelled":
        raise ValueError("Cannot select a cancelled attempt.")
    if outcome == "failed_validation" and not reason:
        raise ValueError("Selecting a failed-validation attempt requires an override reason.")
    if outcome == "failed_validation":
        run_manifest = RunManifest.model_validate(read_run_record(paths.root))
        config = load_run_recipe_configs(paths)[job_recipe_name(manifest, run_manifest)]
        evidence = RunStorage(run_root).snapshot().attempts[(job_id, attempt_id)]
        has_payload = (
            evidence.parsed_output is not None
            if config.schema_config.structured_output
            else evidence.raw_response is not None
        )
        if not has_payload:
            raise ValueError(
                "Cannot select a failed-validation attempt without an export payload. "
                "Resume the job with `genmaster run resume`, skip it with `genmaster run skip`, "
                "or correct the recipe and create a new run."
            )

    manifest.selected_attempt = attempt_id
    if outcome == "failed_validation":
        manifest.override_active = True
        manifest.override_reason = reason
    else:
        manifest.override_active = False
        manifest.override_reason = None
    RunStorage(run_root).append(
        "accepted", job_id=job_id, attempt_id=attempt_id, data={"reason": reason}
    )


def skip_run_job(run_root: Path, job_id: str, *, reason: str) -> None:
    """Mark a job as intentionally skipped."""

    with run_mutation_lock(run_root):
        _skip_run_job(run_root, job_id, reason=reason)


def _skip_run_job(run_root: Path, job_id: str, *, reason: str) -> None:
    if not reason.strip():
        raise ValueError("Skipping a row needs a reason. Say why with --reason TEXT.")
    paths = RunPaths.for_root(run_root)
    _ensure_batch_mutation_allowed(paths)
    recover_incomplete_attempts(paths)
    manifest = load_job_manifest(paths, job_id)
    manifest.status = "skipped"
    manifest.last_error = reason
    RunStorage(run_root).append("skipped", job_id=job_id, data={"reason": reason})


def _run_jobs(
    run_root,
    connector,
    job_ids,
    *,
    rerun_resolved,
    progress_callback=None,
):
    # Each Job has one worker, including when explicit targets repeat.
    job_ids = list(dict.fromkeys(job_ids))
    with stopping_scope() as stop, honouring_stop_requests(run_root, stop):

        def notify(kind, inflight):
            if progress_callback:
                progress_callback(
                    RunProgressEvent(
                        kind,
                        run_root,
                        run_root.name,
                        len(job_ids),
                        0,
                        observed_at=utc_now(),
                        inflight_jobs=inflight,
                        failure_detail=stop.wait_reason if kind == "retry_wait" else None,
                    )
                )
            else:
                import os

                message = (stop.wait_reason if kind == "retry_wait"
                           else f"finishing {inflight} in-flight requests")
                os.write(2, f"{message}\n".encode())

        previous = stop.on_signal
        stop.on_signal = notify
        try:
            return _run_jobs_body(
                run_root,
                connector,
                job_ids,
                rerun_resolved=rerun_resolved,

                progress_callback=progress_callback,
            )
        finally:
            stop.on_signal = previous


def _run_jobs_body(
    run_root: Path,
    connector: ProviderConnector | ConnectorFor,
    job_ids: list[str],
    *,
    rerun_resolved: bool,
    progress_callback: ProgressCallback | None,
) -> list[str]:
    if not job_ids:
        return []

    if (stop := current_stop()) is not None and not stop.draining:
        stop.consecutive_failures = 0
        stop.execution_stop = None
    paths = RunPaths.for_root(run_root)
    recover_incomplete_attempts(paths)
    connector_for = _normalize_connector(connector)
    manifest = RunManifest.model_validate(read_run_record(paths.root))
    # The persisted contract gate precedes config admission: retired frozen names cannot
    # hide the create-a-new-run remedy or reach a connector.
    ensure_current_contract_version(manifest, project_name=paths.root.parents[1].name)
    configs = load_run_recipe_configs(paths)
    for group_config in configs.values():
        _validate_frozen_provider_options(group_config, paths)
    schemas = {
        name: load_run_output_schema(paths, config, recipe_name=name)
        for name, config in configs.items()
    }
    prompt_contexts = {
        name: load_run_request_context(paths, config, recipe_name=name)
        for name, config in configs.items()
    }

    if manifest.first_execution_at is None:
        freeze_run(run_root)
        manifest = RunManifest.model_validate(read_run_record(paths.root))
    validate_run_fingerprint(run_root)

    run_logger = bind_logger(run=manifest.run_name)

    runnable: list[JobManifest] = []
    with snapshot_read_operation():
        for job_id in job_ids:
            job_manifest = load_job_manifest(paths, job_id)
            if job_manifest.status == "skipped" and not rerun_resolved:
                continue
            if not rerun_resolved and _has_accepted_output(paths, job_manifest):
                continue
            runnable.append(job_manifest)
        snapshot = RunStorage(paths.root).snapshot()
        initial_results = {}
        for job in runnable:
            evidence = snapshot.attempts.get((job.job_id, job.latest_attempt or ""))
            report = evidence.projected_report() if evidence else {}
            initial_results[job.job_id] = _JobResult(
                job.status, job.last_error,
                OperationalError(**report["operational_error"])
                if report.get("operational_error") else None,
            )

    if not runnable:
        return []
    manifest.execution_mode = "sync"
    write_run_record(paths.root, manifest.model_dump(mode="json"))

    # Partition by the recipe each job uses. A job naming a recipe the run did not
    # freeze fails its own row, non-retryably: the run reads frozen artifacts, so no
    # edit to the project CSV or its recipes can ever reach it — another resume can only
    # fail again.
    groups: dict[str, list[JobManifest]] = {}
    unknown: list[JobManifest] = []
    for job_manifest in runnable:
        recipe_name = job_recipe_name(job_manifest, manifest)
        if recipe_name in configs:
            groups.setdefault(recipe_name, []).append(job_manifest)
        else:
            unknown.append(job_manifest)

    progress = _ExecutionProgress(
        total_jobs=len(runnable),
        finished_job_ids=set(),
        initial_job_states={
            job_manifest.job_id: (
                job_manifest.status,
                job_manifest.available_versions,
                job_manifest.latest_attempt,
            )
            for job_manifest in runnable
        },
        initial_results=initial_results,
    )

    run_logger.info(
        "execution_started jobs={} rerun_resolved={} recipes={}",
        progress.total_jobs,
        rerun_resolved,
        ",".join(sorted(groups)),
    )

    for job_manifest in unknown:
        if (stop := current_stop()) is not None and stop.draining:
            break
        next_version, attempt_id = allocate_attempt(paths, job_manifest)
        finalize_attempt(
            paths,
            configs[manifest.recipe_name],
            job_manifest,
            attempt_id=attempt_id,
            next_version=next_version,
            schema=None,
            request_error=(
                f"Recipe {job_recipe_name(job_manifest, manifest)!r} named in this row does "
                "not exist in the project. Fix the recipe column in the project CSV and "
                "start a new run, or skip this row."
            ),
            request_retryable=False,
        )
        _emit_job_finished(
            progress_callback,
            progress=progress,
            paths=paths,
            run_name=manifest.run_name,
            job_id=job_manifest.job_id,
            result=_JobResult(job_manifest.status, job_manifest.last_error),
        )
    # Groups run sequentially; jobs within a group keep today's parallelism.
    for recipe_name in sorted(groups):
        if (stop := current_stop()) is not None and stop.draining:
            break
        group_jobs = groups[recipe_name]
        group_config = configs[recipe_name]
        group_context = prompt_contexts[recipe_name]
        group_schema = schemas[recipe_name]
        group_workers = max(1, min(group_config.generation.concurrency, len(group_jobs)))
        group_connector = connector_for(recipe_name)

        if group_workers == 1:
            try:
                for job_manifest in group_jobs:
                    if (stop := current_stop()) is not None and stop.draining:
                        break
                    _emit_progress(
                        progress_callback,
                        progress=progress,
                        paths=paths,
                        run_name=manifest.run_name,
                        kind="job_started",
                        job_id=job_manifest.job_id,
                        result=progress.initial_results[job_manifest.job_id],
                    )
                    status = _run_single_job(
                        paths,
                        manifest.run_name,
                        group_config,
                        job_manifest,
                        group_connector,
                        group_schema,
                        group_context,
                        recipe_name,
                    )
                    _emit_job_finished(
                        progress_callback,
                        progress=progress,
                        paths=paths,
                        run_name=manifest.run_name,
                        job_id=job_manifest.job_id,
                        result=status,
                    )
            except KeyboardInterrupt:
                _emit_cancelled(
                    progress_callback,
                    progress=progress,
                    paths=paths,
                    run_name=manifest.run_name,
                )
                raise
        else:
            first_error = _run_jobs_parallel(
                paths=paths,
                run_name=manifest.run_name,
                recipe_name=recipe_name,
                config=group_config,
                runnable=group_jobs,
                connector=group_connector,
                schema=group_schema,
                request_context=group_context,
                max_workers=group_workers,
                progress=progress,
                progress_callback=progress_callback,
            )
            if first_error is not None:
                raise first_error

    stop = current_stop()
    RunStorage(paths.root).append(
        "execution_finished", data={"execution_stop": stop.execution_stop if stop else None}
    )
    processed = [job.job_id for job in runnable if job.job_id in progress.finished_job_ids]
    run_logger.info("execution_completed processed_jobs={}", len(processed))
    return processed


def _run_jobs_parallel(
    *,
    paths: RunPaths,
    run_name: str,
    recipe_name: str,
    config: RecipeConfig,
    runnable: list[JobManifest],
    connector: ProviderConnector,
    schema: Optional[Dict[str, Any]],
    request_context: RunRequestContext,
    max_workers: int,
    progress: _ExecutionProgress,
    progress_callback: ProgressCallback | None,
) -> BaseException | None:
    executor = ThreadPoolExecutor(max_workers=max_workers)
    cancellation_requested = threading.Event()
    pending_jobs = iter(runnable)
    future_to_job: dict[Future[_JobResult], JobManifest] = {}
    finished: SimpleQueue[Future[_JobResult]] = SimpleQueue()
    first_error: BaseException | None = None
    shutdown = False

    def submit_next() -> bool:
        if cancellation_requested.is_set() or (
            (stop := current_stop()) is not None and stop.draining
        ):
            return False
        try:
            job_manifest = next(pending_jobs)
        except StopIteration:
            return False
        _emit_progress(
            progress_callback,
            progress=progress,
            paths=paths,
            run_name=run_name,
            kind="job_started",
            job_id=job_manifest.job_id,
            result=progress.initial_results[job_manifest.job_id],
        )
        future = executor.submit(
            copy_context().run,
            _run_single_job_parallel,
            cancellation_requested,
            paths,
            run_name,
            config,
            job_manifest,
            connector,
            schema,
            request_context,
            recipe_name,
        )
        future_to_job[future] = job_manifest
        future.add_done_callback(finished.put)
        return True

    try:
        for _ in range(max_workers):
            if not submit_next():
                break

        while future_to_job:
            done_futures = _wait_for_finished(future_to_job, finished)
            interrupted = False
            for future in done_futures:
                job_manifest = future_to_job.pop(future)
                emit_finished_event = True
                status = None
                try:
                    status = future.result()
                except KeyboardInterrupt:
                    interrupted = True
                    emit_finished_event = False
                except BaseException as error:
                    if first_error is None:
                        first_error = error
                finally:
                    if emit_finished_event:
                        _emit_job_finished(
                            progress_callback,
                            progress=progress,
                            paths=paths,
                            run_name=run_name,
                            job_id=job_manifest.job_id,
                            result=status,
                        )

            if interrupted or cancellation_requested.is_set():
                for pending_future in future_to_job:
                    pending_future.cancel()
                executor.shutdown(wait=True, cancel_futures=True)
                shutdown = True
                _sync_finished_job_ids(paths, progress)
                raise KeyboardInterrupt

            if first_error is not None or cancellation_requested.is_set():
                continue

            for _ in done_futures:
                if not submit_next():
                    break
    except KeyboardInterrupt:
        for pending_future in future_to_job:
            pending_future.cancel()
        if not shutdown:
            executor.shutdown(wait=True, cancel_futures=True)
            shutdown = True
        _sync_finished_job_ids(paths, progress)
        _emit_cancelled(
            progress_callback,
            progress=progress,
            paths=paths,
            run_name=run_name,
        )
        raise
    finally:
        if not shutdown:
            executor.shutdown(wait=True, cancel_futures=True)
    return first_error


def _wait_for_finished(futures, finished):
    """Receive worker completions in completion order, including simultaneous finishes."""
    del futures
    done = [finished.get()]
    while not finished.empty():
        done.append(finished.get())
    return done


def is_job_resume_eligible(
    paths: RunPaths,
    manifest: JobManifest,
    *,
    scope: ResumeScope,
    rerun_resolved: bool = False,
) -> bool:
    resolved = manifest.status in {"completed", "skipped"} or _has_accepted_output(paths, manifest)
    if resolved:
        return rerun_resolved
    return manifest.status == "pending" or (
        scope == "unfinished" and manifest.status in {"failed_request", "failed_validation"}
    )


def _run_single_job_parallel(
    cancellation_requested: threading.Event,
    paths: RunPaths,
    run_name: str,
    config: RecipeConfig,
    manifest: JobManifest,
    connector: ProviderConnector,
    schema: Optional[Dict[str, Any]],
    request_context: RunRequestContext,
    recipe_name: str,
) -> _JobResult:
    try:
        return _run_single_job(
            paths,
            run_name,
            config,
            manifest,
            connector,
            schema,
            request_context,
            recipe_name,
        )
    except KeyboardInterrupt:
        cancellation_requested.set()
        raise


def _run_single_job(
    paths: RunPaths,
    run_name: str,
    config: RecipeConfig,
    manifest: JobManifest,
    connector: ProviderConnector,
    schema: Optional[Dict[str, Any]],
    request_context: RunRequestContext,
    recipe_name: str,
) -> _JobResult:
    next_version, attempt_id = allocate_attempt(paths, manifest)
    attempt_logger = bind_logger(run=run_name, job=manifest.job_id, attempt=attempt_id)
    failure_evidence: OperationalError | None = None

    def result() -> _JobResult:
        return _JobResult(manifest.status, manifest.last_error, failure_evidence)

    try:
        try:
            provider_request = build_provider_request(
                paths=paths,
                config=config,
                manifest=manifest,
                context=request_context,
                schema=schema,
            )
        except RowOptionsError as error:
            # A malformed per-row options cell is not repairable by editing a file: this run
            # reads its own frozen row, so it fails the same way every time. This clause sits
            # before the generic data-error branch, which would mark it retryable.
            finalize_attempt(
                paths,
                config,
                manifest,
                attempt_id=attempt_id,
                next_version=next_version,
                schema=schema,
                request_error=str(error),
                request_retryable=False,
            )
            attempt_logger.error("attempt_failed stage=request error={}", error)
            return result()
        except (OSError, ValueError) as error:
            # A problem with this row's own data — a missing, unreadable, or relative attachment.
            # It fails this job and leaves the rest of the run alone, and it is retryable
            # because fixing the data is all it takes.
            finalize_attempt(
                paths,
                config,
                manifest,
                attempt_id=attempt_id,
                next_version=next_version,
                schema=schema,
                request_error=str(error),
                request_retryable=True,
            )
            attempt_logger.error("attempt_failed stage=request error={}", error)
            return result()
        # Prepare once: the same prepared object is recorded as evidence and
        # dispatched, and automatic retries reuse it unchanged.
        prepared = prepare_request(provider_request, config.generation)
        write_prepared_request(
            paths,
            attempt_id=attempt_id,
            config=config,
            manifest=manifest,
            prepared=prepared,
            recipe_name=recipe_name,
            execution_mode="sync",
            parameter_contract_version=CURRENT_PARAMETER_CONTRACT_VERSION,
        )
        stop = current_stop()
        if stop and stop.draining:
            _write_cancelled_attempt(
                paths, manifest, attempt_id=attempt_id, next_version=next_version
            )
            return result()
        attempt_logger.info("attempt_started")

        provider_response: ProviderResponse | None = None
        retry_evidence: dict | None = None
        retry_delay = 0.0
        for request_attempt in range(config.generation.retry_count + 1):
            if not _wait_before_call(stop, retry_delay):
                if request_attempt == 0:
                    _write_cancelled_attempt(
                        paths, manifest, attempt_id=attempt_id, next_version=next_version
                    )
                else:
                    finalize_attempt(
                        paths, config, manifest, attempt_id=attempt_id,
                        next_version=next_version, schema=schema,
                        request_error="Stopped before an automatic retry.",
                        request_retryable=True,
                        operational_error=failure_evidence,
                    )
                return result()
            RunStorage(paths.root).append(
                "dispatched", job_id=manifest.job_id, attempt_id=attempt_id,
                data={"ordinal": request_attempt + 1, **(
                    {"retry": retry_evidence} if retry_evidence else {}
                )}, barrier=True,
            )
            try:
                if stop:
                    stop.inflight += 1
                try:
                    provider_response = connector.generate(prepared)
                finally:
                    if stop:
                        stop.inflight -= 1
                break
            except (ProviderTransientError, ProviderRetryableResponseError) as error:
                failure_evidence = operational_error(
                    error, project=paths.root.parents[1].name, run=run_name,
                    job=manifest.job_id, attempt=attempt_id, operation="sync_generate",
                )
                retry_delay = _retry_delay_seconds(request_attempt, error)
                rate_limited = getattr(error, "status_code", None) == 429
                if stop and rate_limited:
                    stop.pause_calls(retry_delay)
                if stop and (rate_limited or request_attempt < config.generation.retry_count):
                    next_call = "further calls" if rate_limited else "retry"
                    stop.wait_reason = (
                        f"Waiting at least {retry_delay:g} seconds before {next_call}: "
                        f"{_safe_error_message(error, connector)}. "
                        "Manual stop cancels further calls."
                    )
                    if stop.on_signal:
                        stop.on_signal("retry_wait", stop.inflight)
                if request_attempt < config.generation.retry_count:
                    retry_evidence = {
                        "cause": type(error).__name__,
                        "status_code": getattr(error, "status_code", None),
                        "delay_seconds": retry_delay,
                        "operational_error": asdict(failure_evidence),
                    }
                    attempt_logger.warning(
                        "attempt_retry stage=request retry={}/{} delay_seconds={} error={}",
                        request_attempt + 1, config.generation.retry_count,
                        retry_delay, _safe_error_message(error, connector),
                    )
                    continue
                finalize_attempt(
                    paths,
                    config,
                    manifest,
                    attempt_id=attempt_id,
                    next_version=next_version,
                    schema=schema,
                    operational_error=(failure_evidence := operational_error(
                        error,
                        project=paths.root.parents[1].name,
                        run=run_name,
                        job=manifest.job_id,
                        attempt=attempt_id,
                        operation="sync_generate",
                    )),
                    request_error=_safe_error_message(error, connector),
                    request_retryable=True,
                )
                attempt_logger.error(
                    "attempt_failed stage=request error={}",
                    _safe_error_message(error, connector),
                )
                return result()
            except ProviderUploadError as error:
                # No generation request was sent, but upload bytes may have reached the
                # provider, so this is never retried automatically; a consented resume
                # may send it again without re-spend authorization.
                finalize_attempt(
                    paths,
                    config,
                    manifest,
                    attempt_id=attempt_id,
                    next_version=next_version,
                    schema=schema,
                    operational_error=(failure_evidence := operational_error(
                        error,
                        project=paths.root.parents[1].name,
                        run=run_name,
                        job=manifest.job_id,
                        attempt=attempt_id,
                        operation="sync_generate",
                    )),
                    request_error=_safe_error_message(error, connector),
                    request_retryable=True,
                )
                attempt_logger.error(
                    "attempt_failed stage=request error={}",
                    _safe_error_message(error, connector),
                )
                return result()
            except (ProviderAmbiguousError, ProviderResponseError) as error:
                # Neither failure proves non-delivery; replay requires operator consent.
                # The original exception preserves unknown versus received-response evidence.
                error_message = _safe_error_message(error, connector)
                finalize_uncertain_attempt(
                    paths,
                    manifest,
                    attempt_id=attempt_id,
                    next_version=next_version,
                    operational_error=(failure_evidence := operational_error(
                        error,
                        project=paths.root.parents[1].name,
                        run=run_name,
                        job=manifest.job_id,
                        attempt=attempt_id,
                        operation="sync_generate",
                    )),
                    error_message=error_message,
                )
                attempt_logger.error("attempt_failed stage=dispatch error={}", error_message)
                return result()
            except (GenerationConfigError, ProviderPermanentError) as error:
                finalize_attempt(
                    paths,
                    config,
                    manifest,
                    attempt_id=attempt_id,
                    next_version=next_version,
                    schema=schema,
                    operational_error=(failure_evidence := operational_error(
                        error,
                        project=paths.root.parents[1].name,
                        run=run_name,
                        job=manifest.job_id,
                        attempt=attempt_id,
                        operation="sync_generate",
                    )),
                    request_error=_safe_error_message(error, connector),
                    request_retryable=False,
                )
                attempt_logger.error(
                    "attempt_failed stage=request error={}",
                    _safe_error_message(error, connector),
                )
                return result()
            except Exception as error:
                # Fail closed: the marker is already written and nothing about
                # this failure proves the request never reached the provider.
                error_type = type(error).__name__
                error_message = f"{error_type}: {_safe_error_message(error, connector)}"
                finalize_uncertain_attempt(
                    paths,
                    manifest,
                    attempt_id=attempt_id,
                    next_version=next_version,
                    operational_error=(failure_evidence := operational_error(
                        error,
                        project=paths.root.parents[1].name,
                        run=run_name,
                        job=manifest.job_id,
                        attempt=attempt_id,
                        operation="sync_generate",
                    )),
                    error_message=error_message,
                )
                attempt_logger.error(
                    "attempt_failed stage=dispatch error_type={} error={}",
                    error_type,
                    _safe_error_message(error, connector),
                )
                return result()

        if provider_response is None:
            raise RuntimeError("Request retry loop exited without a response.")

        outcome = finalize_attempt(
            paths,
            config,
            manifest,
            attempt_id=attempt_id,
            next_version=next_version,
            schema=schema,
            raw_response=provider_response.text,
            provider_outcome=provider_response.outcome,
            provider_report=provider_response.provider_report,
        )
        if outcome != "completed":
            attempt_logger.error("attempt_failed outcome={} error={}", outcome, manifest.last_error)
            return result()
        attempt_logger.info("attempt_completed")
        return result()
    except KeyboardInterrupt:
        # An interrupt past the dispatch marker is the operator-driven version
        # of a crash during the call: delivery cannot be disproven, so the
        # attempt fails closed instead of returning to pending.
        dispatched = bool(
            RunStorage(paths.root).snapshot().attempts[manifest.job_id, attempt_id].dispatches
        )
        if dispatched:
            finalize_uncertain_attempt(
                paths,
                manifest,
                attempt_id=attempt_id,
                next_version=next_version,
                error_message=(
                    "Run cancelled by user after the request was dispatched; "
                    "provider delivery is unknown."
                ),
            )
        else:
            _write_cancelled_attempt(
                paths,
                manifest,
                attempt_id=attempt_id,
                next_version=next_version,
            )
        attempt_logger.warning("attempt_cancelled")
        raise


def _wait_before_call(stop, delay: float = 0) -> bool:
    # Every synchronous execution owns a controller, including worker contexts.
    assert stop is not None
    return stop.wait_before_call(delay)


def _retry_delay_seconds(
    request_attempt: int, error: ProviderTransientError | ProviderRetryableResponseError
) -> float:
    exponential_delay = min(
        MAX_RETRY_DELAY_SECONDS,
        RETRY_BACKOFF_BASE_SECONDS * (2**request_attempt),
    )
    retry_after = error.retry_after
    if retry_after is None:
        return exponential_delay
    return max(exponential_delay, max(0.0, retry_after))


def _safe_error_message(error: Exception, connector: ProviderConnector) -> str:
    api_key = getattr(connector, "api_key", None)
    secrets = (api_key,) if isinstance(api_key, str) else ()
    return redact_sensitive_text(str(error), secrets=secrets)


def _validate_frozen_provider_options(config: RecipeConfig, paths: RunPaths) -> None:
    """Check a frozen run's own extras and options column before any dispatch.

    An existing run is validated against its own config and its own input/source.csv —
    never the current project CSV and never a newly authored recipe, either of which would
    make a resume depend on something the run does not own. With the v2 gate in place this
    is the only dispatch-time validation beyond the gate itself: the frozen extras are
    re-checked under the current ownership rules, and a configured options column must
    exist in the frozen headers.
    """

    from genmaster.providers.provider_options import validate_recipe_provider_options

    validate_recipe_provider_options(
        generation=config.generation,
        structured_output=config.schema_config.structured_output,
        schema_mode=config.schema_config.schema_mode,
        provider_options_field=config.input.provider_options_field,
        headers=(
            run_source_headers(paths.root)
            if config.input.provider_options_field is not None
            else ()
        ),
        remedy=(
            "This run is frozen and cannot be repaired in place — editing its files would "
            "break the execution fingerprint. Correct the project recipe or source CSV and "
            "create a new run; this run and its attempts stay untouched."
        ),
    )


def plan_attempt(manifest: JobManifest) -> tuple[int, str]:
    """Plan the next immutable attempt identity for one job."""

    version = manifest.available_versions + 1
    return version, f"attempt_{version:03d}"


def allocate_attempt(paths: RunPaths, manifest: JobManifest) -> tuple[int, str]:
    """Record allocation of the next immutable attempt identity."""

    next_version, attempt_id = plan_attempt(manifest)
    RunStorage(paths.root).append(
        "attempt_allocated", job_id=manifest.job_id, attempt_id=attempt_id, data={}
    )
    return next_version, attempt_id


def _emit_progress(
    progress_callback: ProgressCallback | None,
    *,
    progress: _ExecutionProgress,
    paths: RunPaths,
    run_name: str,
    kind: str,
    job_id: str | None = None,
    result: _JobResult | None = None,
) -> None:
    if progress_callback is None:
        return
    progress_callback(
        RunProgressEvent(
            kind=kind,
            run_root=paths.root,
            run_name=run_name,
            total_jobs=progress.total_jobs,
            completed_jobs=len(progress.finished_job_ids),
            job_id=job_id,
            observed_at=utc_now(),
            job_status=result.status if result else None,
            failure_detail=result.failure_detail if result else None,
            operational_error=result.operational_error if result else None,
        )
    )


def _emit_job_finished(
    progress_callback: ProgressCallback | None,
    *,
    progress: _ExecutionProgress,
    paths: RunPaths,
    run_name: str,
    job_id: str,
    result: _JobResult | None = None,
) -> None:
    if result is None:
        # Exceptional worker exits still need durable interruption projection.
        job = load_job_manifest(paths, job_id)
        report = (
            load_attempt_report(paths, job_id, job.latest_attempt) if job.latest_attempt else {}
        )
        result = _JobResult(
            job.status, job.last_error,
            OperationalError(**report["operational_error"])
            if report.get("operational_error") else None,
        )
    status = result.status
    if (stop := current_stop()) is not None and stop.draining and status == "pending":
        _emit_progress(
            progress_callback,
            progress=progress,
            paths=paths,
            run_name=run_name,
            kind="job_not_dispatched",
            job_id=job_id,
            result=result,
        )
        return
    if job_id in progress.finished_job_ids:
        return
    progress.finished_job_ids.add(job_id)
    kind = "job_completed" if status == "completed" else "job_failed"
    _emit_progress(
        progress_callback,
        progress=progress,
        paths=paths,
        run_name=run_name,
        kind=kind,
        job_id=job_id,
        result=result,
    )
    if (stop := current_stop()) is not None and stop.finished_row(status, result.failure_detail):
        _emit_progress(
            progress_callback, progress=progress, paths=paths, run_name=run_name,
            kind="failure_limit_reached", result=result,
        )


def _emit_cancelled(
    progress_callback: ProgressCallback | None,
    *,
    progress: _ExecutionProgress,
    paths: RunPaths,
    run_name: str,
) -> None:
    _emit_progress(
        progress_callback,
        progress=progress,
        paths=paths,
        run_name=run_name,
        kind="run_cancelled",
    )


def _sync_finished_job_ids(paths: RunPaths, progress: _ExecutionProgress) -> None:
    synced_job_ids = {
        job_id
        for job_id, initial_state in progress.initial_job_states.items()
        if _job_finished_since_start(paths, job_id, initial_state)
    }
    progress.finished_job_ids.update(synced_job_ids)


def _job_finished_since_start(
    paths: RunPaths,
    job_id: str,
    initial_state: tuple[str, int, str | None],
) -> bool:
    manifest = load_job_manifest(paths, job_id)
    current_state = (manifest.status, manifest.available_versions, manifest.latest_attempt)
    return current_state != initial_state and manifest.status != "pending"


def write_prepared_request(
    paths: RunPaths,
    *,
    config: RecipeConfig,
    manifest: JobManifest,
    prepared: PreparedRequest,
    recipe_name: str,
    execution_mode: Literal["sync", "batch"],
    parameter_contract_version: int,
    attempt_id: str,
) -> None:
    """Persist rendered request evidence for an already allocated attempt.

    The payload records prepared request intent: what GenMaster handed to the adapter,
    not proof that dispatch completed or that the provider accepted or enforced it.
    The ``parameters`` field holds the effective native parameters from the same
    prepared object dispatch consumed, in the format's own spelling; a file part's
    ``resolution`` records where media_resolution actually applied. Attachment hashes
    were computed while preparing the request and the adapters read those files again
    when they send, so a hash is not a guarantee of the bytes the provider received.
    ``execution_mode`` is passed by the caller because a Gemini run can be either.
    """

    provider_request = prepared.request
    resolutions = {
        id(attachment.part): attachment.resolution
        for attachment in prepared.attachments
        if attachment.resolution is not None
    }
    file_part_payloads = []
    for part in provider_request.file_parts:
        part_payload: dict[str, Any] = {
            "source_path": str(part.path),
            "mime_type": part.mime_type,
            "sha256": part.sha256,
            "display_name": part.display_name or part.path.name,
        }
        if id(part) in resolutions:
            part_payload["resolution"] = resolutions[id(part)]
        file_part_payloads.append(part_payload)
    evidence_note = (
        "Recorded before the provider call. The parameters field holds the effective "
        "native parameters handed to the SDK. This is the request GenMaster prepared, "
        "not proof that dispatch completed or that the provider accepted or enforced it."
    )
    payload: dict[str, Any] = {
        "job_id": manifest.job_id,
        "recipe_name": recipe_name,
        "prompt_mode": config.prompt.mode,
        "selected_fields": config.input.selected_fields,
        "source_row_data": manifest.source_row_data,
        "system_instruction": provider_request.system_instruction,
        "request_text": provider_request.request_text,
        "file_parts": file_part_payloads,
        "attachment_hash_scope": "preparation_time",
        "api_format": config.generation.api_format,
        "model": config.generation.model,
        "execution_mode": execution_mode,
        "extra_body": dict(provider_request.extra_body),
        "evidence": "prepared_request_intent",
        "evidence_note": evidence_note,
    }
    payload["parameters"] = prepared.parameters
    payload["parameter_contract_version"] = parameter_contract_version
    if config.input.provider_options_field is not None:
        # The effective extras above are the merge of this column's frozen cell over the
        # frozen generation.extra_body; the raw cell itself stays in source_row_data.
        payload["provider_options_field"] = config.input.provider_options_field
    payload.pop("source_row_data", None)
    RunStorage(paths.root).append(
        "prepared", job_id=manifest.job_id, attempt_id=attempt_id, data=payload
    )


def finalize_attempt(
    paths: RunPaths,
    config: RecipeConfig,
    manifest: JobManifest,
    *,
    attempt_id: str,
    next_version: int,
    schema: Optional[Dict[str, Any]],
    prior_evidence: AttemptEvidence | None = None,
    raw_response: str | None = None,
    provider_outcome: ProviderOutcome | None = None,
    provider_report: dict[str, Any] | None = None,
    request_error: str | None = None,
    request_retryable: bool | None = None,
    operational_error: OperationalError | None = None,
) -> str:
    """Persist an allocated attempt's terminal evidence and job state.

    The caller records allocation of the immutable attempt identity. It can then
    record a request/provider failure, or pass the raw provider response and its
    outcome evidence for classification, local validation, and completion. A
    provider outcome always wins over the text: an incomplete or refused answer
    that still carries text is kept as failed_validation evidence, and an
    outcome without usable text is a failed_request — neither is retried as a
    transient provider error. Collection supplies durable prior evidence on re-entry;
    synchronous execution owns a freshly allocated attempt with no earlier response.
    """

    if request_error is not None:
        _write_failure_attempt(
            paths,
            manifest,
            attempt_id=attempt_id,
            next_version=next_version,
            stage="request",
            error_message=request_error,
            status="failed_request",
            retryable=request_retryable,
            operational_error=operational_error,
        )
        return "failed_request"

    if raw_response is None:
        raise RuntimeError("Attempt finalization requires a response or request error.")

    outcome_payload = (
        None
        if provider_outcome is None
        else {
            "kind": provider_outcome.kind.value,
            "status": provider_outcome.status,
            "detail": provider_outcome.detail,
            "response_id": provider_outcome.response_id,
        }
    )
    store = RunStorage(paths.root)
    if prior_evidence is None or prior_evidence.raw_response is None:
        store.append(
            "response_received",
            job_id=manifest.job_id,
            attempt_id=attempt_id,
            data={
                "raw_response": raw_response,
                "provider_outcome": outcome_payload,
                "provider_report": provider_report,
            },
        )
    elif (
        prior_evidence.raw_response != raw_response
        or prior_evidence.provider_outcome != outcome_payload
        or prior_evidence.provider_report != provider_report
    ):
        raise ValueError("Collection response differs from the immutable received evidence.")
    if provider_outcome is not None:
        outcome_failure = _provider_outcome_failure(
            provider_outcome, raw_response, structured_output=config.schema_config.structured_output
        )
        if outcome_failure is not None:
            stage, status, message, retryable = outcome_failure
            _write_failure_attempt(
                paths,
                manifest,
                attempt_id=attempt_id,
                next_version=next_version,
                stage=stage,
                error_message=message,
                status=status,
                retryable=retryable,
            )
            return status
    try:
        validated = validate_runtime_output(
            raw_response=raw_response,
            structured_output=config.schema_config.structured_output,
            schema=schema,
        )
    except RuntimeOutputValidationError as error:
        _write_failure_attempt(
            paths,
            manifest,
            attempt_id=attempt_id,
            next_version=next_version,
            stage="validation",
            error_message=str(error),
            status="failed_validation",
            extraction=error.extraction,
        )
        return "failed_validation"

    report = {"ok": True, "structured_output": config.schema_config.structured_output}
    data = {
        "report": report,
        "parsed_output": validated.output if isinstance(validated.output, dict) else None,
    }
    if validated.extraction is not None:
        data["extraction"] = validated.extraction
    RunStorage(paths.root).append(
        "finished",
        job_id=manifest.job_id,
        attempt_id=attempt_id,
        data=data,
    )
    apply_terminal_job_outcome(manifest, attempt_id=attempt_id, outcome="completed")
    manifest.available_versions = next_version
    return "completed"


def finalize_uncertain_attempt(
    paths: RunPaths,
    manifest: JobManifest,
    *,
    attempt_id: str,
    next_version: int,
    error_message: str,
    operational_error: OperationalError | None = None,
) -> str:
    """Keep uncertain delivery evidence on a failed row for the resume gate."""

    _write_failure_attempt(
        paths,
        manifest,
        attempt_id=attempt_id,
        next_version=next_version,
        stage="dispatch",
        error_message=error_message,
        status="failed_request",
        retryable=False,
        operational_error=operational_error,
    )
    return "failed_request"


def _provider_outcome_failure(
    provider_outcome: ProviderOutcome,
    raw_text: str,
    *,
    structured_output: bool,
) -> tuple[str, str, str, bool | None] | None:
    """Map a non-ordinary provider outcome to (stage, status, message, retryable).

    None means an ordinary completion with usable text, which flows through
    local output validation as before. The classification looks only at the
    provider's own metadata and never lets answer text — not even a valid JSON
    fragment — override an incomplete or refused outcome.
    """

    description = _describe_outcome(provider_outcome)
    if provider_outcome.kind is OutcomeKind.UNSUPPORTED:
        return (
            "request",
            "failed_request",
            f"Provider returned an unsupported result mode ({description}); GenMaster "
            "consumes one completed text answer per row and cannot execute tool calls or "
            "non-text results.",
            False,
        )
    if not raw_text.strip():
        return (
            "request",
            "failed_request",
            f"Provider response contained no usable text ({description}).",
            False,
        )
    structured_remedy = (
        " Resume the job with `genmaster run resume`, skip it with `genmaster run skip`, "
        "or correct the recipe and create a new run. "
        "A structured result requires a validated export payload."
    )
    if provider_outcome.kind is OutcomeKind.INCOMPLETE:
        return (
            "validation",
            "failed_validation",
            f"Provider reported an incomplete response ({description}). The partial text is "
            "kept as evidence and is not exported."
            + (
                structured_remedy
                if structured_output
                else " Accept it with `genmaster run accept` and a reason, or resume the job."
            ),
            None,
        )
    if provider_outcome.kind is OutcomeKind.REFUSED:
        return (
            "validation",
            "failed_validation",
            f"Provider refused the request ({description}). The response is kept as evidence "
            "and is not exported."
            + (
                structured_remedy
                if structured_output
                else " Accept it with `genmaster run accept` and a reason only if "
                "the refusal is the answer you want."
            ),
            None,
        )
    return None


def _describe_outcome(provider_outcome: ProviderOutcome) -> str:
    parts = []
    if provider_outcome.status:
        parts.append(f"status: {provider_outcome.status}")
    if provider_outcome.detail:
        parts.append(f"detail: {provider_outcome.detail}")
    if provider_outcome.response_id:
        parts.append(f"response id: {provider_outcome.response_id}")
    return ", ".join(parts) or "no provider outcome details"


def _write_failure_attempt(
    paths: RunPaths,
    manifest: JobManifest,
    *,
    attempt_id: str,
    next_version: int,
    stage: str,
    error_message: str,
    status: str,
    retryable: bool | None = None,
    operational_error: OperationalError | None = None,
    extraction: dict[str, Any] | None = None,
) -> None:
    report = {"ok": False, "stage": stage, "error": error_message}
    if retryable is not None:
        report["retryable"] = retryable
    if operational_error is not None:
        from dataclasses import asdict

        report["operational_error"] = asdict(operational_error)
    data = {"report": report}
    if extraction is not None:
        data["extraction"] = extraction
    RunStorage(paths.root).append(
        "finished", job_id=manifest.job_id, attempt_id=attempt_id, data=data
    )
    apply_terminal_job_outcome(manifest, attempt_id=attempt_id, outcome=status, error=error_message)
    manifest.available_versions = next_version


def _write_cancelled_attempt(
    paths: RunPaths,
    manifest: JobManifest,
    *,
    attempt_id: str,
    next_version: int,
) -> None:
    RunStorage(paths.root).append(
        "finished",
        job_id=manifest.job_id,
        attempt_id=attempt_id,
        data={"report": {"ok": False, "stage": "cancelled", "error": "Run cancelled by user."}},
    )
    apply_terminal_job_outcome(
        manifest, attempt_id=attempt_id, outcome="cancelled", error="Run cancelled by user."
    )
    manifest.available_versions = next_version


def _has_accepted_output(paths: RunPaths, manifest: JobManifest) -> bool:
    return is_job_accepted_for_downstream_use(
        manifest,
        selected_attempt_outcome=selected_attempt_outcome(paths, manifest),
    )
