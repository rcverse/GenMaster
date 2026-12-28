"""Canonical error types for GenMaster."""

from typing import Any

from genmaster.suggest import command


class GenMasterError(Exception):
    """Base class for GenMaster errors."""


class RunResolutionError(GenMasterError, ValueError):
    """Raised when a production run cannot be resolved."""


class NoProductionRunsError(RunResolutionError):
    """Raised when a project has no production runs yet."""

    def __init__(self, *, project_name: str | None = None) -> None:
        self.project_name = project_name
        message = "No production runs exist yet."
        if project_name:
            message = f"{message} Project: {project_name}."
        super().__init__(message)


class UnknownRunError(RunResolutionError):
    """Raised when a requested run name does not exist."""

    def __init__(self, *, project_name: str, run_name: str) -> None:
        self.project_name = project_name
        self.run_name = run_name
        super().__init__(f"Run '{run_name}' does not exist in project '{project_name}'.")


class RunTypeMismatchError(RunResolutionError):
    """Raised when a requested run exists but is not production."""

    def __init__(self, *, project_name: str, run_name: str, run_type: str) -> None:
        self.run_name = run_name
        self.run_type = run_type
        super().__init__(
            f"Run '{run_name}' is a {run_type} run. Only run status and run inspect read sample "
            "runs. Read its responses with "
            f"`{command('run', 'inspect', project_name, run_name, '--answers')}`, or in the "
            "comparison workbook if you compared recipes. To retry its rows, preview a new sample "
            "with `sample run --dry-run`."
        )


class AmbiguousRunError(RunResolutionError):
    """Raised when more than one production run exists and no choice was made."""

    def __init__(self, *, run_names: list[str], project_name: str) -> None:
        self.run_names = run_names
        self.project_name = project_name
        available = ", ".join(run_names)
        suffix = f" Available runs: {available}." if available else ""
        super().__init__(
            f"Multiple production runs exist; pass one as the positional RUN argument.{suffix}"
        )


class PartialExportRequiredError(GenMasterError, ValueError):
    """Raised when a full export would omit required jobs."""

    def __init__(
        self,
        *,
        pending_jobs: int,
        failed_jobs: int,
        skipped_jobs: int,
        required_jobs: int,
        export_ready_jobs: int,
        partial: bool,
    ) -> None:
        self.pending_jobs = pending_jobs
        self.failed_jobs = failed_jobs
        self.skipped_jobs = skipped_jobs
        self.required_jobs = required_jobs
        self.export_ready_jobs = export_ready_jobs
        self.partial = partial
        counts = f"(pending={pending_jobs}, failed={failed_jobs}"
        counts += ")"
        super().__init__(
            f"Partial export detected {counts}. Re-run with --allow-partial."
        )


class ExecutionFingerprintMismatchError(GenMasterError, ValueError):
    """Raised when frozen run assets or settings drift.

    A ``ValueError`` like every sibling here: drift is something the operator did,
    so it belongs on the operator-error path rather than the unexpected-error one.
    """


class PromptValidationError(GenMasterError, ValueError):
    """Raised when prompt configuration or placeholders are invalid."""


class SchemaFileError(GenMasterError, ValueError):
    """Raised when a schema file cannot be parsed."""


class SchemaCompatibilityError(GenMasterError, ValueError):
    """Raised when a schema uses unsupported constructs."""


class RuntimeOutputValidationError(GenMasterError, ValueError):
    """Raised when runtime output cannot be validated."""

    def __init__(
        self, message: str, *, extraction: dict[str, Any] | None = None
    ) -> None:
        self.extraction = extraction
        super().__init__(message)


class GenerationConfigError(GenMasterError, ValueError):
    """Raised when generation configuration cannot be executed."""


class RowOptionsError(GenMasterError):
    """Raised when one job's per-row provider options cell cannot form a request.

    Deliberately not a ``ValueError``: the sync executor treats ``(OSError, ValueError)``
    from request building as retryable row data (a missing or unreadable attachment is
    fixable by fixing that file). A malformed frozen options cell is not repairable that
    way — the run reads its own frozen row, so it can only fail the same way again. The
    executor catches this type in a dedicated clause before that generic one and records
    a non-retryable ``failed_request``.
    """


class MissingApiKeyError(GenerationConfigError):
    """Raised when a provider API key cannot be found."""

    def __init__(
        self,
        *,
        operation: str,
        env_path: object | None,
        api_format: str = "gemini",
        env_var: str = "GEMINI_API_KEY",
        project_name: str | None = None,
    ) -> None:
        self.operation = operation
        self.env_path = env_path
        self.api_format = api_format
        self.env_var = env_var
        self.project_name = project_name
        stored = "" if env_path is None else (
            f", or store the key in the project's file {env_path}"
        )
        super().__init__(
            f"Cannot {operation}: no key was found. The recipe reads its key from {env_var}. "
            f"Set {env_var} in your shell{stored}."
        )


class ProviderTransientError(GenMasterError, RuntimeError):
    """Raised for provider failures with affirmative evidence that no request
    bytes reached the provider (connect-stage failures only).

    This is the resend-safe class: the executor retries it inside the attempt
    and, when the budget is exhausted, records an ordinary retryable
    ``failed_request``. Adapters must never raise it from a status reply or a
    post-connect transport failure — those are ``ProviderAmbiguousError``.
    """

    def __init__(self, message: str, *, retry_after: float | None = None) -> None:
        self.retry_after = retry_after
        super().__init__(message)


class ProviderRetryableResponseError(GenMasterError, RuntimeError):
    """Raised for a received provider reply eligible for a bounded automatic retry.

    Unlike ``ProviderTransientError``, the request reached the provider. ``status_code``
    and ``retry_after`` preserve the reply and its server-directed delay for execution
    and operational evidence.
    """

    def __init__(
        self,
        message: str,
        *,
        status_code: int,
        retry_after: float | None,
    ) -> None:
        self.status_code = status_code
        self.retry_after = retry_after
        super().__init__(message)


class ProviderAmbiguousError(GenMasterError, RuntimeError):
    """Raised when the failure leaves provider ownership of the request uncertain.

    The executor never retries it: the attempt finalizes as
    ``failed_request`` with its uncertain delivery evidence. An approved resume
    dispatches the row again.
    """


class ProviderPermanentError(GenMasterError, RuntimeError):
    """Raised for provider failures that should not be retried."""


class OtherAddressError(ProviderPermanentError):
    """Raised before a request that would leave the address the recipe names."""


class ProviderUploadError(GenMasterError, RuntimeError):
    """Raised when an attachment upload fails before the generation request is sent.

    Upload bytes may have reached the provider's file store, so the executor never
    retries it automatically; no generation was requested, so the attempt finalizes as
    an ordinary retryable ``failed_request`` that a consented resume may send again.
    """


class ProviderResponseError(GenMasterError, RuntimeError):
    """Raised when a provider response is unusable."""


class BatchOwnershipError(GenMasterError, ValueError):
    """Persisted batch ownership blocks synchronous mutation."""

    def __init__(self, *, project_name: str, run_name: str, batch_state: str) -> None:
        self.project_name = project_name
        self.run_name = run_name
        self.batch_state = batch_state
        super().__init__(
            f"Run {run_name!r} has an active or uncertain batch in state {batch_state!r}. "
            f"Check it with `{command('run', 'batch-collect', project_name, run_name)}` first."
        )


class ContractVersionError(GenMasterError, ValueError):
    """A frozen run is readable but cannot dispatch under the current contract."""

    def __init__(self, message: str, *, project_name: str, run_name: str) -> None:
        self.project_name = project_name
        self.run_name = run_name
        super().__init__(message)
