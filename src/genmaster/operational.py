"""Evidence carried by operational failures, independent of terminal presentation."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Literal

from genmaster.errors import (
    BatchOwnershipError,
    ContractVersionError,
    GenerationConfigError,
    ProviderAmbiguousError,
    ProviderPermanentError,
    ProviderResponseError,
    ProviderRetryableResponseError,
    ProviderTransientError,
    ProviderUploadError,
)


@dataclass(frozen=True)
class OperationalError:
    kind: str
    provider_subtype: str | None = None
    dispatch_certainty: Literal["not_sent", "unknown", "response_received", "unavailable"] = (
        "unavailable"
    )
    retry_safety: Literal[
        "resend_safe",
        "requires_authorization",
        "requires_approval",
        "bounded_retry",
        "not_retryable",
        "unavailable",
    ] = "unavailable"
    project: str | None = None
    run: str | None = None
    job: str | None = None
    attempt: str | None = None
    job_ids: list[str] = field(default_factory=list)
    required_permission: str | None = None
    operation: str | None = None
    batch_state: str | None = None
    provider_error_type: str | None = None
    provider_status_code: int | None = None
    provider_retry_after: float | None = None


def operational_error(
    error: Exception,
    *,
    project: str | None = None,
    run: str | None = None,
    job: str | None = None,
    attempt: str | None = None,
    operation: str | None = None,
    batch_state: str | None = None,
) -> OperationalError:
    """Preserve typed evidence. Batch operations do not inherit sync resend permission."""
    from genmaster.providers.errors import provider_status_code

    kind = "provider_failure"
    certainty = "unavailable"
    safety = "unavailable"
    subtype = None
    permission = None
    job_ids: list[str] = []
    if isinstance(error, BatchOwnershipError):
        kind = "batch_ownership"
        project, run, batch_state = error.project_name, error.run_name, error.batch_state
    elif isinstance(error, ContractVersionError):
        kind = "contract_version"
        project, run = error.project_name, error.run_name
        certainty, safety = "not_sent", "not_retryable"
    elif isinstance(error, ProviderTransientError):
        subtype, certainty, safety = "transient", "not_sent", "resend_safe"
    elif isinstance(error, ProviderRetryableResponseError):
        subtype = "retryable_response"
        certainty, safety = "response_received", "bounded_retry"
    elif isinstance(error, ProviderAmbiguousError):
        subtype, certainty, safety = "ambiguous", "unknown", "requires_approval"
    elif isinstance(error, ProviderUploadError):
        # The generation request was never sent; only an attachment upload failed.
        subtype, certainty, safety = "upload", "not_sent", "resend_safe"
    elif isinstance(error, ProviderResponseError):
        subtype, certainty, safety = "response", "response_received", "requires_approval"
    elif isinstance(error, ProviderPermanentError):
        subtype, certainty, safety = "permanent", "response_received", "not_retryable"
    elif isinstance(error, GenerationConfigError):
        subtype = "configuration"
    else:
        subtype, certainty, safety = "unexpected", "unknown", "requires_approval"
    if kind == "provider_failure":
        if operation == "batch_submit":
            # Batch submission still fails closed even for transient connector errors.
            safety = "not_retryable" if subtype == "permanent" else "requires_authorization"
            permission = "--abandon-batch --yes" if safety == "requires_authorization" else None
        elif operation in {"batch_status", "batch_reconcile", "batch_collect", "batch_prepare"}:
            # Failure of a read/upload/collection does not establish delivery of generation.
            certainty, safety = "unavailable", "unavailable"
    cause = error.__cause__
    status_code = (
        error.status_code
        if isinstance(error, ProviderRetryableResponseError)
        else provider_status_code(cause if isinstance(cause, Exception) else error)
    )
    if status_code is not None and subtype in {
        "ambiguous",
        "permanent",
        "response",
        "retryable_response",
    }:
        if operation not in {"batch_status", "batch_reconcile", "batch_collect", "batch_prepare"}:
            certainty = "response_received"
    return OperationalError(
        kind=kind,
        provider_subtype=subtype,
        dispatch_certainty=certainty,  # type: ignore[arg-type]
        retry_safety=safety,  # type: ignore[arg-type]
        project=project,
        run=run,
        job=job,
        attempt=attempt,
        job_ids=job_ids,
        required_permission=permission,
        operation=operation,
        batch_state=batch_state,
        provider_error_type=type(cause).__name__ if cause is not None else None,
        provider_status_code=status_code,
        provider_retry_after=(
            error.retry_after if isinstance(error, ProviderRetryableResponseError) else None
        ),
    )
