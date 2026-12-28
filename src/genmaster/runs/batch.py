"""Durable batch intent and provider-safe preparation."""

from __future__ import annotations

import copy
import json
from collections.abc import Collection
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any
from uuid import uuid4

from genmaster.errors import (
    ExecutionFingerprintMismatchError,
    ProviderAmbiguousError,
    ProviderPermanentError,
    ProviderResponseError,
    ProviderTransientError,
)
from genmaster.io import atomic_write_text, utc_now
from genmaster.operational import OperationalError, operational_error
from genmaster.project.models import RecipeConfig
from genmaster.project.paths import read_yaml_file
from genmaster.providers.errors import redact_sensitive_text
from genmaster.providers.gemini import ensure_batch_extras_supported
from genmaster.providers.models import (
    BatchInputUpload,
    BatchLineResult,
    BatchPreparation,
    BatchProviderConnector,
    BatchState,
    BatchStatus,
    PreparedRequest,
)
from genmaster.providers.provider_options import ensure_batch_provider_options_supported
from genmaster.providers.registry import prepare_batch_request
from genmaster.runs.execute import (
    allocate_attempt,
    finalize_attempt,
    plan_attempt,
)
from genmaster.runs.locking import run_mutation_lock
from genmaster.runs.models import (
    BatchManifest,
    BatchRequestFile,
    BatchRequestRecord,
    BatchUploadRecord,
    RunManifest,
    batch_can_be_given_up,
)
from genmaster.runs.requests import (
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
    load_job_manifests,
    recover_incomplete_attempts,
)
from genmaster.runs.storage import (
    RunPaths,
    RunStorage,
    read_run_record,
    refuse_another_run,
    write_run_record,
)
from genmaster.schema import (
    load_and_validate_schema,
    load_json_schema,
    validate_schema_compatibility,
)
from genmaster.suggest import command, fill_commands


@dataclass(frozen=True)
class BatchSubmissionResult:
    """The durable preparation result and row-local failures from one submission."""

    manifest: BatchManifest
    failed_request_job_ids: tuple[str, ...]


def load_batch_manifest(paths: RunPaths) -> BatchManifest | None:
    """Load a batch manifest, distinguishing absence from malformed persisted state."""

    return RunStorage(paths.root).snapshot().batch


def submit_batch_run(
    run_root: Path,
    connector: BatchProviderConnector,
    *,
    held_back: Collection[str] = (),
    approval: dict[str, Any] | None = None,
) -> BatchSubmissionResult:
    """Prepare and submit one durable provider batch.

    The run mutation lock covers the entire operation.  In particular, the intent
    manifest is written before the connector can upload an attachment or JSONL file.
    With the approval that the run was made for, a run made for another one is refused.
    """

    with run_mutation_lock(run_root):
        refuse_another_run(run_root, approval)
        return _submit_batch_run(run_root, connector, held_back=held_back)


def _submit_batch_run(
    run_root: Path,
    connector: BatchProviderConnector,
    *,
    held_back: Collection[str] = (),
) -> BatchSubmissionResult:
    paths = RunPaths.for_root(run_root)
    persisted_manifest = load_batch_manifest(paths)
    if persisted_manifest is not None:
        if persisted_manifest.state in {
            "submitted",
            "submission_failed",
            "collecting",
            "collected",
            "collection_failed",
            "failed",
            "cancelled",
            "expired",
            "abandoned",
        }:
            return BatchSubmissionResult(manifest=persisted_manifest, failed_request_job_ids=())
        if persisted_manifest.state in {"submitting", "submission_unknown"}:
            _validate_persisted_batch_binding(run_root, connector, persisted_manifest)
            return _reconcile_uncertain_submission(paths, connector, persisted_manifest)
        if persisted_manifest.state == "prepared":
            _validate_persisted_batch_binding(run_root, connector, persisted_manifest)
            # Submitting a prepared batch creates the provider batch: dispatch, so the
            # contract gate applies here too.
            ensure_current_contract_version(
                RunManifest.model_validate(read_run_record(paths.root)),
                project_name=paths.root.parents[1].name,
            )
            return _submit_prepared_batch(paths, connector, persisted_manifest)
        if persisted_manifest.state != "preparing":
            raise ValueError(
                f"batch_manifest.json has unsupported submission state "
                f"{persisted_manifest.state!r}."
            )

    return _prepare_and_submit_batch(
        run_root,
        connector,
        previous_manifest=persisted_manifest,
        held_back=held_back,
    )


SUBMISSION_ABANDON_ATTESTATION = (
    "I confirm in the provider console that no live batch with this run's display name exists; "
    "abandon the uncertain submission and pay to execute these jobs again."
)
COLLECTION_ABANDON_ATTESTATION = (
    "Provider work succeeded; abandon its results and pay to execute these jobs again."
)


MISSING_ABANDON_ATTESTATION = (
    "I confirm in the provider console that this run's batch no longer exists; "
    "abandon its results and pay to execute these jobs again."
)
CANNOT_ABANDON_MESSAGE = (
    "--abandon-batch requires a batch that failed to collect, that the provider no longer has, "
    "or whose uncertain submission matched none (zero-match submission_unknown). "
    "Collect it first with `genmaster run batch-collect PROJECT RUN`."
)


def abandonment_attestation(manifest: BatchManifest, *, project: str) -> str:
    """The statement a user agrees to when giving up this batch; refuses a batch in any doubt."""
    if not batch_can_be_given_up(manifest):
        raise ValueError(
            fill_commands(CANNOT_ABANDON_MESSAGE, {"PROJECT": project, "RUN": manifest.run_name})
        )
    if manifest.state == "submission_unknown":
        return SUBMISSION_ABANDON_ATTESTATION
    if manifest.state == "submitted":
        return MISSING_ABANDON_ATTESTATION
    return COLLECTION_ABANDON_ATTESTATION


def legacy_uncertain_message(manifest: BatchManifest) -> str | None:
    if not manifest.submission_id and manifest.state in {"submitting", "submission_unknown"}:
        return (
            f"Run {manifest.run_name!r} has legacy uncertain batch state {manifest.state!r}: "
            "a pre-release GenMaster submitted it without recording a submission ID. "
            "This version never binds a legacy candidate. If the provider console shows "
            "no live batch for this run, use the existing zero-match attestation."
        )
    return None


def _abandon_batch_run(
    run_root: Path, connector: BatchProviderConnector, *, expected_state: str
) -> BatchManifest:
    """Persist explicit release of provider ownership. Caller holds the run lock."""
    paths = RunPaths.for_root(run_root)
    manifest = load_batch_manifest(paths)
    if manifest is None or manifest.state != expected_state:
        raise ValueError("Batch state changed after planning; preview resume again.")
    _validate_persisted_batch_binding(run_root, connector, manifest)
    attestation = abandonment_attestation(manifest, project=run_root.parents[1].name)
    # Ask the provider once more: a batch that has turned up must be collected instead.
    if manifest.state == "submission_unknown":
        if tuple(connector.list_batches_by_display_name(manifest.display_name)):
            raise ValueError(
                "Batch matches now exist; use run batch-collect instead of abandonment."
            )
    elif manifest.state == "submitted" and _provider_has_batch(connector, manifest):
        raise ValueError(
            "The provider has this batch again; use run batch-collect instead of abandonment."
        )
    manifest.state = "abandoned"
    manifest.abandonment_attestation = attestation
    manifest.abandoned_at = utc_now()
    manifest.updated_at = manifest.abandoned_at
    _write_batch_manifest(paths, manifest)
    return manifest


def _provider_has_batch(connector: BatchProviderConnector, manifest: BatchManifest) -> bool:
    assert manifest.provider_name is not None
    try:
        connector.get_batch(manifest.provider_name)
    except ProviderPermanentError as error:
        if operational_error(error).provider_status_code == 404:
            return False
        raise
    return True


def check_recipe_before_collecting(run_root: Path) -> None:
    """Refuse an edited recipe. Its address and key belong to the check, so it comes before both."""
    try:
        validate_run_fingerprint(run_root)
    except ExecutionFingerprintMismatchError as error:
        raise ExecutionFingerprintMismatchError(
            f"{error} Nothing was sent, and the batch is as it was. Put the files under the run's "
            "frozen folder back as they were, then collect again."
        ) from error


def reconcile_batch_run(
    run_root: Path,
    connector: BatchProviderConnector,
) -> BatchManifest | None:
    """Reconcile one submitted batch and stage a whole validated result set."""

    with run_mutation_lock(run_root):
        return _reconcile_batch_run(run_root, connector)


def _reconcile_batch_run(
    run_root: Path,
    connector: BatchProviderConnector,
) -> BatchManifest | None:
    paths = RunPaths.for_root(run_root)
    manifest = load_batch_manifest(paths)
    if manifest is None:
        return None
    if manifest.state in {"preparing", "prepared"}:
        return manifest
    check_recipe_before_collecting(run_root)
    _validate_persisted_batch_binding(run_root, connector, manifest)
    if manifest.state == "collection_failed":
        # Reuse durable results and mappings before fetching the already-paid batch.
        if paths.batch_results_file.exists():
            try:
                recovered = _collect_batch_run(run_root, paths, connector, manifest)
            except Exception as error:
                recovered = _persist_collection_failure(paths, manifest, error, connector)
            if recovered.state == "collected":
                return recovered
        return _reconcile_submitted_batch(run_root, paths, connector, manifest)
    if manifest.state == "collecting":
        try:
            return _collect_batch_run(run_root, paths, connector, manifest)
        except Exception as error:
            return _persist_collection_failure(
                paths,
                manifest,
                error,
                connector,
                cleanup_inputs=True,
            )
    if manifest.state in {
        "collected",
        "submission_failed",
        "failed",
        "cancelled",
        "expired",
        "abandoned",
    }:
        _cleanup_terminal_batch_inputs(paths, connector, manifest)
        return manifest

    if manifest.state in {"submitting", "submission_unknown"}:
        recovered = _reconcile_uncertain_submission(paths, connector, manifest)
        manifest = recovered.manifest
        if manifest.state != "submitted":
            return manifest

    if manifest.state != "submitted":
        raise ValueError(
            f"batch_manifest.json has unsupported reconciliation state {manifest.state!r}."
        )
    return _reconcile_submitted_batch(run_root, paths, connector, manifest)


def _reconcile_submitted_batch(
    run_root: Path,
    paths: RunPaths,
    connector: BatchProviderConnector,
    manifest: BatchManifest,
) -> BatchManifest:
    if not manifest.provider_name:
        manifest.state = "submission_unknown"
        manifest.last_error = _redact_batch_text(
            "Submitted batch is missing its provider name.",
            connector,
        )
        manifest.updated_at = utc_now()
        _write_batch_manifest(paths, manifest)
        return manifest

    try:
        status = connector.get_batch(manifest.provider_name)
    except Exception as error:
        manifest.operational_error = operational_error(
            error,
            project=paths.root.parents[1].name,
            run=manifest.run_name,
            operation="batch_status",
            batch_state=manifest.state,
        )
        manifest.last_error = _safe_batch_error(error, connector)
        manifest.updated_at = utc_now()
        _write_batch_manifest(paths, manifest)
        raise

    try:
        _validate_provider_status_binding(manifest, status)
    except ValueError as error:
        error_text = _redact_batch_text(str(error), connector)
        typed_error = ProviderResponseError(error_text)
        _persist_provider_status(
            paths,
            manifest,
            status,
            last_error=error_text,
            evidence=operational_error(
                typed_error,
                project=paths.root.parents[1].name,
                run=manifest.run_name,
                operation="batch_status",
                batch_state=manifest.state,
            ),
        )
        raise typed_error from error

    _persist_provider_status(paths, manifest, status, last_error=None)
    if manifest.state == "collection_failed" and status.state in {
        BatchState.FAILED,
        BatchState.CANCELLED,
        BatchState.EXPIRED,
    }:
        # A later observation cannot erase the successful paid work that failed ingestion.
        return _persist_collection_failure(
            paths,
            manifest,
            "Provider work previously succeeded but its results remain uncollected; "
            f"latest provider state is {status.raw_state}. "
            "Recover results or explicitly abandon them.",
            connector,
        )
    if status.state in {BatchState.UNKNOWN, BatchState.NONTERMINAL}:
        return manifest
    if status.state == BatchState.FAILED:
        manifest.state = "failed"
        manifest.last_error = _safe_batch_detail(
            status.error if status.error is not None else status.raw_state,
            connector,
        )
        manifest.updated_at = utc_now()
        _write_batch_manifest(paths, manifest)
        _cleanup_terminal_batch_inputs(paths, connector, manifest)
        return manifest
    if status.state == BatchState.CANCELLED:
        manifest.state = "cancelled"
        manifest.last_error = _safe_batch_detail(
            status.error if status.error is not None else status.raw_state,
            connector,
        )
        manifest.updated_at = utc_now()
        _write_batch_manifest(paths, manifest)
        _cleanup_terminal_batch_inputs(paths, connector, manifest)
        return manifest
    if status.state == BatchState.EXPIRED:
        manifest.state = "expired"
        manifest.last_error = _safe_batch_detail(
            status.error if status.error is not None else status.raw_state,
            connector,
        )
        manifest.updated_at = utc_now()
        _write_batch_manifest(paths, manifest)
        _cleanup_terminal_batch_inputs(paths, connector, manifest)
        return manifest
    if status.state not in {BatchState.SUCCEEDED, BatchState.PARTIALLY_SUCCEEDED}:
        return _persist_collection_failure(
            paths,
            manifest,
            f"Unsupported provider batch state {status.state!r}.",
            connector,
        )

    try:
        raw_results = connector.download_batch_results(status)
    except Exception as error:
        manifest.operational_error = operational_error(
            error,
            project=paths.root.parents[1].name,
            run=manifest.run_name,
            operation="batch_collect",
            batch_state=manifest.state,
        )
        manifest.last_error = _safe_batch_error(error, connector)
        manifest.updated_at = utc_now()
        _write_batch_manifest(paths, manifest)
        # The batch has ended, so it needs its inputs no more, whatever its results do.
        _cleanup_terminal_batch_inputs(paths, connector, manifest)
        raise

    try:
        results_text = raw_results.decode("utf-8")
    except (AttributeError, UnicodeDecodeError) as error:
        return _persist_collection_failure(
            paths,
            manifest,
            f"Batch results are not valid UTF-8: {error}",
            connector,
            cleanup_inputs=True,
        )
    atomic_write_text(paths.batch_results_file, results_text)

    try:
        parsed_results = _parse_batch_results_text(results_text, connector)
        _validate_batch_results(
            paths,
            manifest,
            parsed_results,
            allow_non_pending_job_ids=set(manifest.collection_attempt_ids)
            | set(manifest.collected_job_ids),
        )
    except Exception as error:
        return _persist_collection_failure(
            paths,
            manifest,
            error,
            connector,
            cleanup_inputs=True,
        )

    manifest.state = "collecting"
    manifest.operational_error = None
    manifest.last_error = None
    manifest.updated_at = utc_now()
    _write_batch_manifest(paths, manifest)
    try:
        return _collect_batch_run(run_root, paths, connector, manifest)
    except Exception as error:
        return _persist_collection_failure(
            paths,
            manifest,
            error,
            connector,
            cleanup_inputs=True,
        )


def _validate_provider_status_binding(
    manifest: BatchManifest,
    status: BatchStatus,
) -> None:
    if status.provider_name != manifest.provider_name:
        raise ValueError("Provider batch status name does not match the persisted provider name.")
    if status.display_name is not None and status.display_name != manifest.display_name:
        raise ValueError("Provider batch display name does not match the persisted display name.")


def _collect_batch_run(
    run_root: Path,
    paths: RunPaths,
    connector: BatchProviderConnector,
    manifest: BatchManifest,
) -> BatchManifest:
    try:
        _validate_persisted_batch_binding(run_root, connector, manifest)
        config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))
        schema = None
        if config.schema_config.structured_output and config.schema_config.schema_file:
            # Collection must remain available for already-paid historical requests.
            schema = load_json_schema(paths.schema_dir / config.schema_config.schema_file)
            validate_schema_compatibility(schema)
        results_text = paths.batch_results_file.read_text(encoding="utf-8")
        results = _parse_batch_results_text(results_text, connector)
        mapped_job_ids = set(manifest.collection_attempt_ids) | set(manifest.collected_job_ids)
        _validate_batch_results(
            paths,
            manifest,
            results,
            allow_non_pending_job_ids=mapped_job_ids,
        )
    except Exception as error:
        return _persist_collection_failure(
            paths,
            manifest,
            error,
            connector,
            cleanup_inputs=True,
        )

    # Capture re-entry evidence once. Each validated Job is materialized at most
    # once here; other Jobs' appends do not change its prior response or allocation.
    snapshot = RunStorage(paths.root).snapshot()
    jobs_by_id = {job.job_id: job for job in snapshot.jobs}
    prepared_sequences = {
        event.job_id: event.seq
        for event in snapshot.events
        if event.event == "batch_request_prepared"
    }

    def has_report(job_id: str, attempt_id: str) -> bool:
        evidence = snapshot.attempts.get((job_id, attempt_id))
        return evidence is not None and evidence.report is not None

    results_by_key = {result.key: result for result in results}
    expected_job_ids = [request.job_id for request in manifest.requests]
    collected_job_ids = set(manifest.collected_job_ids)
    recognized_job_ids: list[str] = []
    for request in manifest.requests:
        job_id = request.job_id
        attempt_id = manifest.collection_attempt_ids.get(job_id)
        if job_id in collected_job_ids:
            if attempt_id is None:
                return _persist_collection_failure(
                    paths,
                    manifest,
                    f"Collected batch job {job_id!r} has no collection mapping.",
                    connector,
                    cleanup_inputs=True,
                )
            if not has_report(job_id, attempt_id):
                return _persist_collection_failure(
                    paths,
                    manifest,
                    f"Collected batch job {job_id!r} has no recognized attempt report.",
                    connector,
                    cleanup_inputs=True,
                )
            recognized_job_ids.append(job_id)
            continue

        job_manifest = jobs_by_id[job_id]
        if attempt_id is None:
            next_version, attempt_id = plan_attempt(job_manifest)
            # Bind paid results durably before allocating their local attempt.
            updated_at = utc_now()
            RunStorage(paths.root).append(
                "batch_collection_bound",
                job_id=job_id,
                attempt_id=attempt_id,
                key=job_id,
                data={"updated_at": updated_at},
            )
            manifest.collection_attempt_ids[job_id] = attempt_id
            manifest.updated_at = updated_at
            _allocate_collection_attempt(
                paths, job_id, attempt_id, prepared_seq=prepared_sequences[job_id]
            )
        else:
            next_version = _attempt_version(attempt_id)
            if (job_id, attempt_id) not in snapshot.attempts:
                _allocate_collection_attempt(
                    paths, job_id, attempt_id, prepared_seq=prepared_sequences[job_id]
                )
            if has_report(job_id, attempt_id):
                recognized_job_ids.append(job_id)
                continue

        line = results_by_key[request.key]
        if line.response is not None:
            finalize_attempt(
                paths,
                config,
                job_manifest,
                attempt_id=attempt_id,
                next_version=next_version,
                schema=schema,
                prior_evidence=snapshot.attempts.get((job_id, attempt_id)),
                raw_response=line.response.text,
                provider_outcome=line.response.outcome,
                provider_report=line.response.provider_report,
            )
        else:
            finalize_attempt(
                paths,
                config,
                job_manifest,
                attempt_id=attempt_id,
                next_version=next_version,
                schema=schema,
                prior_evidence=snapshot.attempts.get((job_id, attempt_id)),
                request_error=_serialize_batch_line_error(line.error),
                request_retryable=True,
            )
        _mark_batch_job_collected(paths, manifest, job_id, attempt_id)
        collected_job_ids.add(job_id)

    if recognized_job_ids:
        recover_incomplete_attempts(paths)
        snapshot = RunStorage(paths.root).snapshot()
        for job_id in recognized_job_ids:
            attempt_id = manifest.collection_attempt_ids.get(job_id)
            if attempt_id is None or not has_report(job_id, attempt_id):
                return _persist_collection_failure(
                    paths,
                    manifest,
                    f"Collected batch job {job_id!r} has no recognized attempt report.",
                    connector,
                    cleanup_inputs=True,
                )
            if job_id not in collected_job_ids:
                _mark_batch_job_collected(paths, manifest, job_id, attempt_id)
                collected_job_ids.add(job_id)

    if collected_job_ids != set(expected_job_ids):
        return _persist_collection_failure(
            paths,
            manifest,
            "Batch collection did not materialize every expected job.",
            connector,
            cleanup_inputs=True,
        )
    manifest.collected_job_ids = expected_job_ids
    manifest.state = "collected"
    manifest.operational_error = None
    manifest.last_error = None
    manifest.updated_at = utc_now()
    RunStorage(paths.root).append(
        "batch_state_changed",
        data={
            "state": manifest.state,
            "operational_error": None,
            "last_error": None,
            "updated_at": manifest.updated_at,
        },
    )
    _cleanup_terminal_batch_inputs(paths, connector, manifest)
    return manifest


def _mark_batch_job_collected(
    paths: RunPaths, manifest: BatchManifest, job_id: str, attempt_id: str
) -> None:
    # Call only after terminal evidence exists, including on interrupted re-entry.
    updated_at = utc_now()
    RunStorage(paths.root).append(
        "batch_state_changed",
        job_id=job_id,
        attempt_id=attempt_id,
        key=job_id,
        data={"collected": True, "updated_at": updated_at},
    )
    manifest.collected_job_ids.append(job_id)
    manifest.updated_at = updated_at


def _parse_batch_results_text(
    results_text: str,
    connector: BatchProviderConnector,
) -> list[BatchLineResult]:
    lines = results_text.splitlines()
    if not lines:
        raise ValueError("Batch result file is empty.")
    parsed_results: list[BatchLineResult] = []
    for index, line in enumerate(lines, start=1):
        if not line.strip():
            raise ValueError(f"Batch result line {index} is blank.")
        parsed_results.append(connector.parse_batch_result_line(line))
    return parsed_results


def _attempt_version(attempt_id: str) -> int:
    try:
        return int(attempt_id.rsplit("_", 1)[1])
    except (IndexError, ValueError) as error:
        raise ValueError(f"Invalid collection attempt id {attempt_id!r}.") from error


def _serialize_batch_line_error(error: object) -> str:
    if isinstance(error, str):
        return error
    try:
        return json.dumps(error, sort_keys=True)
    except (TypeError, ValueError):
        return str(error)


def _cleanup_terminal_batch_inputs(
    paths: RunPaths,
    connector: BatchProviderConnector,
    manifest: BatchManifest,
) -> None:
    if manifest.cleanup_attempted:
        return
    manifest.cleanup_error = None
    try:
        uploads = tuple(_batch_input_upload(upload) for upload in manifest.uploads)
        connector.cleanup_batch_inputs(uploads)
    except Exception as error:
        manifest.cleanup_error = _safe_batch_error(error, connector)
    # Recorded once the calls are over, so an interrupted deletion is tried again.
    manifest.cleanup_attempted = True
    manifest.updated_at = utc_now()
    _write_batch_manifest(paths, manifest)


def _persist_provider_status(
    paths: RunPaths,
    manifest: BatchManifest,
    status: BatchStatus,
    *,
    last_error: str | None,
    evidence: OperationalError | None = None,
) -> None:
    manifest.provider_state = str(status.raw_state)
    manifest.output_file_name = status.output_file_name
    manifest.last_error = last_error
    manifest.operational_error = evidence
    manifest.updated_at = utc_now()
    _write_batch_manifest(paths, manifest)


def _persist_collection_failure(
    paths: RunPaths,
    manifest: BatchManifest,
    error: str | Exception,
    connector: BatchProviderConnector,
    *,
    cleanup_inputs: bool = False,
) -> BatchManifest:
    # Normalize once on failure, retaining invalid identities as failure evidence.
    request_order = {request.job_id: index for index, request in enumerate(manifest.requests)}
    manifest.collected_job_ids = sorted(
        manifest.collected_job_ids,
        key=lambda job_id: request_order.get(job_id, len(request_order)),
    )
    manifest.state = "collection_failed"
    manifest.last_error = _redact_batch_text(str(error), connector)
    evidence = (
        operational_error(
            error,
            project=paths.root.parents[1].name,
            run=manifest.run_name,
            operation="batch_collect",
            batch_state=manifest.state,
        )
        if isinstance(
            error,
            (
                ProviderTransientError,
                ProviderAmbiguousError,
                ProviderResponseError,
                ProviderPermanentError,
            ),
        )
        else OperationalError(
            kind="collection_failure",
            project=paths.root.parents[1].name,
            run=manifest.run_name,
            operation="batch_collect",
            batch_state=manifest.state,
        )
    )
    manifest.operational_error = replace(
        evidence,
        kind="collection_failure",
        dispatch_certainty="response_received",
        retry_safety="requires_authorization",
        required_permission="--abandon-batch --yes",
    )
    manifest.updated_at = utc_now()
    _write_batch_manifest(paths, manifest)
    if cleanup_inputs:
        _cleanup_terminal_batch_inputs(paths, connector, manifest)
    return manifest


def _validate_batch_results(
    paths: RunPaths,
    manifest: BatchManifest,
    results: list[BatchLineResult],
    *,
    allow_non_pending_job_ids: set[str] | None = None,
) -> None:
    if not results:
        raise ValueError("Batch result set is empty.")

    request_pairs = [(request.job_id, request.key) for request in manifest.requests]
    request_job_ids = [job_id for job_id, _ in request_pairs]
    request_keys = [key for _, key in request_pairs]
    expected_job_ids = set(request_job_ids)
    if len(request_job_ids) != len(set(request_job_ids)):
        raise ValueError("Batch manifest contains duplicate request job ids.")
    if len(request_keys) != len(set(request_keys)):
        raise ValueError("Batch manifest contains duplicate request keys.")
    if manifest.job_keys != dict(request_pairs):
        raise ValueError("Batch manifest job_keys do not match persisted requests.")
    if set(manifest.collection_attempt_ids) - expected_job_ids:
        raise ValueError("Batch collection mappings contain unknown job ids.")
    if set(manifest.collected_job_ids) - expected_job_ids:
        raise ValueError("Batch collected markers contain unknown job ids.")
    if len(manifest.collected_job_ids) != len(set(manifest.collected_job_ids)):
        raise ValueError("Batch collected markers contain duplicate job ids.")

    result_keys = [result.key for result in results]
    if len(result_keys) != len(set(result_keys)):
        raise ValueError("Batch result set contains duplicate keys.")
    expected_keys = set(request_keys)
    actual_keys = set(result_keys)
    unknown_keys = sorted(actual_keys - expected_keys)
    missing_keys = sorted(expected_keys - actual_keys)
    if unknown_keys:
        raise ValueError(f"Batch result set contains unknown keys: {unknown_keys}.")
    if missing_keys:
        raise ValueError(f"Batch result set is missing keys: {missing_keys}.")

    current_jobs = load_job_manifests(paths)
    if len(current_jobs) != len({job.job_id for job in current_jobs}):
        raise ValueError("Current job manifests contain duplicate job ids.")
    current_by_id = {job.job_id: job for job in current_jobs}
    target_job_ids = expected_job_ids
    if set(current_by_id) & target_job_ids != target_job_ids:
        missing_jobs = sorted(target_job_ids - set(current_by_id))
        raise ValueError(f"Current job manifests are missing batch jobs: {missing_jobs}.")
    non_pending = sorted(
        job_id
        for job_id in target_job_ids
        if current_by_id[job_id].status != "pending"
        and job_id not in (allow_non_pending_job_ids or set())
    )
    if non_pending:
        raise ValueError(f"Batch jobs must remain pending before collection: {non_pending}.")

    if actual_keys != target_job_ids:
        raise ValueError("Batch result keys are not bound exactly to batch job ids.")


def _safe_batch_detail(value: object, connector: BatchProviderConnector) -> str:
    text = "Provider batch reached a terminal state." if value is None else str(value)
    return _redact_batch_text(text, connector)


def _redact_batch_text(text: str, connector: BatchProviderConnector) -> str:
    api_key = getattr(connector, "api_key", None)
    secrets = (api_key,) if isinstance(api_key, str) else ()
    return redact_sensitive_text(text, secrets=secrets)


def _prepare_and_submit_batch(
    run_root: Path,
    connector: BatchProviderConnector,
    *,
    previous_manifest: BatchManifest | None,
    held_back: Collection[str],
) -> BatchSubmissionResult:
    paths = RunPaths.for_root(run_root)
    recover_incomplete_attempts(paths)

    run_manifest = RunManifest.model_validate(read_run_record(paths.root))
    ensure_current_contract_version(run_manifest, project_name=paths.root.parents[1].name)
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))
    # New submission only: this is the path that can upload and create a batch. Historical
    # binding validation (_validate_persisted_batch_binding) and _submit_prepared_batch keep
    # their accepted-input semantics for recovery and collection. Both guards run before
    # freezing, upload preparation or any provider client work.
    line = command(
        "run", "start", paths.root.parents[1].name, "--recipe", config.recipe.name, "--dry-run"
    )
    sync_remedy = f"`{line}`"
    ensure_batch_extras_supported(
        config.generation.extra_body, remedy_command=sync_remedy
    )
    ensure_batch_provider_options_supported(
        provider_options_field=config.input.provider_options_field,
        remedy_command=sync_remedy,
    )
    connector_api_format = getattr(connector, "api_format", None)
    if connector_api_format != config.generation.api_format:
        raise ValueError(
            "Batch connector API format does not match the frozen run configuration. "
            f"Connector={connector_api_format!r}, config={config.generation.api_format!r}."
        )

    if run_manifest.first_execution_at is None:
        freeze_run(run_root)
        run_manifest = RunManifest.model_validate(read_run_record(paths.root))
    validate_run_fingerprint(run_root)
    if not run_manifest.execution_fingerprint:
        raise ValueError("Run manifest has no execution fingerprint.")
    run_manifest.execution_mode = "batch"
    write_run_record(paths.root, run_manifest.model_dump(mode="json"))

    request_context = load_run_request_context(paths, config, held_back=held_back)
    schema = None
    if config.schema_config.structured_output and config.schema_config.schema_file:
        schema = load_and_validate_schema(paths.schema_dir / config.schema_config.schema_file)

    provider_requests: list[PreparedRequest] = []
    failed_request_job_ids: list[str] = []
    for job_manifest in load_job_manifests(paths):
        if job_manifest.status != "pending":
            continue
        try:
            provider_request = build_provider_request(
                config=config,
                manifest=job_manifest,
                context=request_context,
                schema=schema,
            )
        except (OSError, ValueError) as error:
            next_version, attempt_id = allocate_attempt(paths, job_manifest)
            finalize_attempt(
                paths,
                config,
                job_manifest,
                attempt_id=attempt_id,
                next_version=next_version,
                schema=schema,
                request_error=str(error),
                request_retryable=True,
            )
            failed_request_job_ids.append(job_manifest.job_id)
            continue
        # Prepare once: the persisted request record, the uploaded JSONL, and the
        # collection-time evidence all carry this object's parameters.
        provider_requests.append(prepare_batch_request(provider_request, config.generation))

    if not provider_requests:
        raise ValueError("No runnable jobs remain for batch submission.")

    request_records = [_request_record(request) for request in provider_requests]
    now = utc_now()
    manifest = BatchManifest(
        run_name=run_manifest.run_name,
        display_name=run_manifest.run_name,
        state="preparing",
        model=config.generation.model,
        api_format=config.generation.api_format,
        execution_fingerprint=run_manifest.execution_fingerprint,
        job_keys={request.request.job_id: request.request.job_id for request in provider_requests},
        requests=request_records,
        uploads=list(previous_manifest.uploads) if previous_manifest is not None else [],
        active_upload_resource_names=[],
        created_at=previous_manifest.created_at if previous_manifest is not None else now,
        updated_at=now,
    )
    paths.batch_dir.mkdir(parents=True, exist_ok=True)
    _write_batch_manifest(paths, manifest)

    def record_upload(upload: BatchInputUpload) -> None:
        if upload.resource_name not in {record.resource_name for record in manifest.uploads}:
            manifest.uploads.append(
                BatchUploadRecord(
                    resource_name=upload.resource_name,
                    source_path=str(upload.source_path),
                    purpose=upload.purpose,
                    uri=upload.uri,
                )
            )
        if upload.resource_name not in manifest.active_upload_resource_names:
            manifest.active_upload_resource_names.append(upload.resource_name)
        manifest.updated_at = utc_now()
        _write_batch_manifest(paths, manifest)

    try:
        preparation = connector.prepare_batch(
            provider_requests,
            jsonl_path=paths.batch_input_file,
            record_upload=record_upload,
        )
    except Exception as error:
        manifest.state = "submission_failed"
        manifest.operational_error = operational_error(
            error,
            project=paths.root.parents[1].name,
            run=manifest.run_name,
            operation="batch_prepare",
            batch_state=manifest.state,
        )
        manifest.last_error = _safe_batch_error(error, connector)
        manifest.updated_at = utc_now()
        _write_batch_manifest(paths, manifest)
        _cleanup_terminal_batch_inputs(paths, connector, manifest)
        return BatchSubmissionResult(
            manifest=manifest,
            failed_request_job_ids=tuple(failed_request_job_ids),
        )

    expected_keys = [record.key for record in manifest.requests]
    if tuple(preparation.request_keys) != tuple(expected_keys):
        raise ValueError("Prepared batch request keys do not match the durable request intent.")
    actual_upload_names = [upload.resource_name for upload in preparation.uploads]
    if actual_upload_names != manifest.active_upload_resource_names:
        raise ValueError("Prepared batch uploads do not match the durable upload ledger.")

    manifest.state = "prepared"
    manifest.operational_error = None
    manifest.last_error = None
    manifest.updated_at = utc_now()
    _write_batch_manifest(paths, manifest)
    prepared_result = BatchSubmissionResult(
        manifest=manifest,
        failed_request_job_ids=tuple(failed_request_job_ids),
    )
    return _submit_prepared_batch(
        paths,
        connector,
        prepared_result.manifest,
        failed_request_job_ids=prepared_result.failed_request_job_ids,
    )


def _validate_persisted_batch_binding(
    run_root: Path,
    connector: BatchProviderConnector,
    manifest: BatchManifest,
) -> None:
    """Validate frozen run identity before any persisted batch re-entry call."""

    paths = RunPaths.for_root(run_root)
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))
    # Collection and recovery never apply dispatch-time authoring rules: an
    # already-submitted batch reconciles from its persisted records and frozen config.
    connector_api_format = getattr(connector, "api_format", None)
    if connector_api_format != config.generation.api_format:
        raise ValueError(
            "Batch connector API format does not match the frozen run configuration. "
            f"Connector={connector_api_format!r}, config={config.generation.api_format!r}."
        )

    run_manifest = RunManifest.model_validate(read_run_record(paths.root))
    validate_run_fingerprint(run_root)
    if not run_manifest.execution_fingerprint:
        raise ValueError("Run manifest has no execution fingerprint.")
    if manifest.execution_fingerprint != run_manifest.execution_fingerprint:
        raise ValueError("Batch manifest execution fingerprint does not match the run.")
    if manifest.run_name != run_manifest.run_name:
        raise ValueError("Batch manifest run name does not match the run.")
    if manifest.model != config.generation.model:
        raise ValueError("Batch manifest model does not match the frozen configuration.")
    if manifest.api_format != config.generation.api_format:
        raise ValueError("Batch manifest API format does not match the frozen configuration.")

    request_job_ids = [request.job_id for request in manifest.requests]
    request_keys = [request.key for request in manifest.requests]
    if len(request_job_ids) != len(set(request_job_ids)):
        raise ValueError("batch_manifest.json contains duplicate request job ids.")
    if len(request_keys) != len(set(request_keys)):
        raise ValueError("batch_manifest.json contains duplicate request keys.")
    if any(request.key != request.job_id for request in manifest.requests):
        raise ValueError("batch_manifest.json contains a request key not bound to its job id.")
    request_mapping = {request.job_id: request.key for request in manifest.requests}
    if manifest.job_keys != request_mapping:
        raise ValueError("batch_manifest.json job_keys do not match persisted requests.")


def _reconstruct_preparation(paths: RunPaths, manifest: BatchManifest) -> BatchPreparation:
    active_names = manifest.active_upload_resource_names
    if len(active_names) != len(set(active_names)):
        raise ValueError("batch_manifest.json contains duplicate active upload resource names.")

    active_uploads: list[BatchUploadRecord] = []
    for resource_name in active_names:
        matches = [upload for upload in manifest.uploads if upload.resource_name == resource_name]
        if len(matches) != 1:
            raise ValueError(
                f"batch_manifest.json does not contain exactly one upload record for "
                f"active resource {resource_name!r}."
            )
        active_uploads.append(matches[0])

    batch_input_uploads = [upload for upload in active_uploads if upload.purpose == "batch_input"]
    if len(batch_input_uploads) != 1:
        raise ValueError("batch_manifest.json must contain exactly one active batch_input upload.")
    input_record = batch_input_uploads[0]
    attachment_records = [upload for upload in active_uploads if upload is not input_record]

    input_upload = _batch_input_upload(input_record)
    return BatchPreparation(
        jsonl_path=paths.batch_input_file,
        request_keys=tuple(request.key for request in manifest.requests),
        attachment_uploads=tuple(_batch_input_upload(upload) for upload in attachment_records),
        input_upload=input_upload,
    )


def _batch_input_upload(record: BatchUploadRecord) -> BatchInputUpload:
    return BatchInputUpload(
        resource_name=record.resource_name,
        source_path=Path(record.source_path),
        purpose=record.purpose,
        uri=record.uri,
    )


def _submit_prepared_batch(
    paths: RunPaths,
    connector: BatchProviderConnector,
    manifest: BatchManifest,
    *,
    failed_request_job_ids: tuple[str, ...] = (),
) -> BatchSubmissionResult:
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))
    load_run_output_schema(paths, config, recipe_name=config.recipe.name)
    preparation = _reconstruct_preparation(paths, manifest)
    run = RunManifest.model_validate(read_run_record(paths.root))
    run.execution_mode = "batch"
    write_run_record(paths.root, run.model_dump(mode="json"))
    manifest.submission_id = uuid4().hex
    manifest.display_name = f"genmaster:{manifest.run_name}:{manifest.submission_id}"
    manifest.state = "submitting"
    manifest.operational_error = None
    manifest.last_error = None
    manifest.updated_at = utc_now()
    # The submission identity must reach the disk before the single create call.
    _write_batch_manifest(paths, manifest, barrier=True)

    try:
        submission = connector.submit_batch(
            preparation,
            display_name=manifest.display_name,
        )
        provider_name = submission.provider_name
        provider_state = str(submission.status.raw_state)
        output_file_name = submission.status.output_file_name
    except ProviderPermanentError as error:
        manifest.state = "submission_failed"
        manifest.operational_error = operational_error(
            error,
            project=paths.root.parents[1].name,
            run=manifest.run_name,
            operation="batch_submit",
            batch_state=manifest.state,
        )
        manifest.last_error = _safe_batch_error(error, connector)
        manifest.updated_at = utc_now()
        _write_batch_manifest(paths, manifest)
        _cleanup_terminal_batch_inputs(paths, connector, manifest)
        return BatchSubmissionResult(
            manifest=manifest,
            failed_request_job_ids=failed_request_job_ids,
        )
    except (
        ProviderTransientError,
        ProviderAmbiguousError,
        ProviderResponseError,
    ) as error:
        manifest.state = "submission_unknown"
        manifest.operational_error = operational_error(
            error,
            project=paths.root.parents[1].name,
            run=manifest.run_name,
            operation="batch_submit",
            batch_state=manifest.state,
        )
        manifest.last_error = _safe_batch_error(error, connector)
        manifest.updated_at = utc_now()
        _write_batch_manifest(paths, manifest)
        return BatchSubmissionResult(
            manifest=manifest,
            failed_request_job_ids=failed_request_job_ids,
        )
    except Exception as error:
        manifest.state = "submission_unknown"
        manifest.operational_error = operational_error(
            error,
            project=paths.root.parents[1].name,
            run=manifest.run_name,
            operation="batch_submit",
            batch_state=manifest.state,
        )
        manifest.last_error = _safe_batch_error(error, connector)
        manifest.updated_at = utc_now()
        _write_batch_manifest(paths, manifest)
        return BatchSubmissionResult(
            manifest=manifest,
            failed_request_job_ids=failed_request_job_ids,
        )

    manifest.provider_name = provider_name
    manifest.provider_state = provider_state
    manifest.output_file_name = output_file_name
    manifest.state = "submitted"
    manifest.operational_error = None
    manifest.last_error = None
    manifest.updated_at = utc_now()
    _write_batch_manifest(paths, manifest)
    return BatchSubmissionResult(
        manifest=manifest,
        failed_request_job_ids=failed_request_job_ids,
    )


def _reconcile_uncertain_submission(
    paths: RunPaths,
    connector: BatchProviderConnector,
    manifest: BatchManifest,
) -> BatchSubmissionResult:
    if message := legacy_uncertain_message(manifest):
        raise ValueError(message)
    try:
        matches = tuple(connector.list_batches_by_display_name(manifest.display_name))
    except Exception as error:
        manifest.state = "submission_unknown"
        manifest.operational_error = operational_error(
            error,
            project=paths.root.parents[1].name,
            run=manifest.run_name,
            operation="batch_reconcile",
            batch_state=manifest.state,
        )
        manifest.last_error = _safe_batch_error(error, connector)
        manifest.updated_at = utc_now()
        _write_batch_manifest(paths, manifest)
        raise

    # A successful listing supersedes the earlier submission/check failure.
    manifest.operational_error = None
    if len(matches) == 1:
        match = matches[0]
        manifest.provider_name = match.provider_name
        manifest.provider_state = str(match.raw_state)
        manifest.output_file_name = match.output_file_name
        manifest.state = "submitted"
        manifest.last_error = None
        manifest.recovery_match_count = 1
    elif not matches:
        manifest.state = "submission_unknown"
        manifest.last_error = (
            f"No exact display-name match found for batch {manifest.display_name!r}."
        )
        manifest.recovery_match_count = 0
    else:
        manifest.state = "submission_unknown"
        manifest.last_error = (
            f"Found {len(matches)} exact display-name matches for batch "
            f"{manifest.display_name!r}; submission remains uncertain."
        )
        manifest.recovery_match_count = len(matches)
    manifest.updated_at = utc_now()
    _write_batch_manifest(paths, manifest)
    return BatchSubmissionResult(manifest=manifest, failed_request_job_ids=())


def _request_record(prepared: PreparedRequest) -> BatchRequestRecord:
    """Persist the prepared request content plus its submission-time parameters.

    The parameters are recorded now — before any upload — so collection writes
    evidence from this record instead of reconstructing them through a newer mapping.
    """

    request = prepared.request
    return BatchRequestRecord(
        job_id=request.job_id,
        key=request.job_id,
        request_text=request.request_text,
        system_instruction=request.system_instruction,
        file_parts=[
            BatchRequestFile(
                source_path=str(file_part.path),
                mime_type=file_part.mime_type,
                sha256=file_part.sha256,
                display_name=file_part.display_name or file_part.path.name,
            )
            for file_part in request.file_parts
        ],
        parameters=copy.deepcopy(prepared.parameters),
        parameter_contract_version=CURRENT_PARAMETER_CONTRACT_VERSION,
    )


def _write_batch_manifest(
    paths: RunPaths,
    manifest: BatchManifest,
    *,
    barrier: bool = False,
) -> None:
    store = RunStorage(paths.root)
    previous = store.snapshot().batch
    values = manifest.model_dump(mode="json")
    old = previous.model_dump(mode="json") if previous else {}
    ledger_fields = {
        "requests",
        "job_keys",
        "uploads",
        "active_upload_resource_names",
        "collection_attempt_ids",
        "collected_job_ids",
    }
    changed = {
        key: value
        for key, value in values.items()
        if key not in ledger_fields and (key not in old or old[key] != value)
    }
    new_requests = values["requests"] != old.get("requests", [])
    if new_requests:
        if manifest.state != "preparing":
            raise ValueError("Prepared batch request intent cannot change after preparation.")
        changed["reset_requests"] = True
    if changed:
        store.append("batch_state_changed", data=changed, barrier=barrier)
    if new_requests:
        recipe_name = read_run_record(paths.root)["recipe_name"]
        config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))
        for request in manifest.requests:
            payload = request.model_dump(mode="json")
            payload.pop("job_id", None)
            payload.pop("key", None)
            payload.update(
                recipe_name=recipe_name,
                prompt_mode=config.prompt.mode,
                selected_fields=config.input.selected_fields,
                api_format=manifest.api_format,
                model=manifest.model,
                execution_mode="batch",
                extra_body={},
                attachment_hash_scope="preparation_time",
                evidence="prepared_request_intent",
                evidence_note=(
                    "Recorded before batch preparation and submission; "
                    "not proof of provider delivery or enforcement."
                ),
            )
            if request.parameter_contract_version is None:
                payload.pop("parameters", None)
                payload.pop("parameter_contract_version", None)
            store.append(
                "batch_request_prepared", job_id=request.job_id, key=request.key, data=payload
            )
    old_uploads = old.get("uploads", [])
    if values["uploads"][: len(old_uploads)] != old_uploads:
        raise ValueError("Batch upload history cannot be replaced.")
    for upload in values["uploads"][len(old_uploads) :]:
        store.append(
            "batch_upload_recorded", data={"upload": upload, "updated_at": manifest.updated_at}
        )
    if values["active_upload_resource_names"] != old.get("active_upload_resource_names", []):
        store.append(
            "batch_uploads_selected",
            data={
                "resource_names": values["active_upload_resource_names"],
                "updated_at": manifest.updated_at,
            },
        )
    for job_id, attempt_id in manifest.collection_attempt_ids.items():
        earlier = old.get("collection_attempt_ids", {}).get(job_id)
        if earlier and earlier != attempt_id:
            raise ValueError("A paid collection binding cannot be replaced.")
        if earlier is None:
            store.append(
                "batch_collection_bound",
                job_id=job_id,
                attempt_id=attempt_id,
                key=job_id,
                data={"updated_at": manifest.updated_at},
            )
    old_collected_job_ids = set(old.get("collected_job_ids", []))
    for job_id in manifest.collected_job_ids:
        if job_id not in old_collected_job_ids:
            store.append(
                "batch_state_changed",
                job_id=job_id,
                attempt_id=manifest.collection_attempt_ids.get(job_id),
                key=job_id,
                data={"collected": True, "updated_at": manifest.updated_at},
            )


def _allocate_collection_attempt(
    paths: RunPaths, job_id: str, attempt_id: str, *, prepared_seq: int
) -> None:
    RunStorage(paths.root).append(
        "attempt_allocated",
        job_id=job_id,
        attempt_id=attempt_id,
        key=job_id,
        data={"prepared_seq": prepared_seq},
    )


def _safe_batch_error(error: Exception, connector: BatchProviderConnector) -> str:
    message = _redact_batch_text(str(error), connector)
    if (
        isinstance(error, ProviderPermanentError)
        and "file" in message.lower()
        and ("expired" in message.lower() or "not found" in message.lower())
    ):
        message += (
            " Uploaded Gemini batch input JSONL and attachments expire after 48 hours. "
            "Inspect the provider batch state; file expiry does not authorize resubmission."
        )
    return message
