"""Pydantic models for runs, jobs, and run-level export overrides."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

from genmaster.operational import OperationalError
from genmaster.types import JobStatus

RunType = Literal["sample", "production"]
BatchRunState = Literal[
    "preparing",
    "prepared",
    "submitting",
    "submitted",
    "submission_unknown",
    "submission_failed",
    "collecting",
    "collected",
    "collection_failed",
    "failed",
    "cancelled",
    "expired",
    "abandoned",
]


class BatchRequestFile(BaseModel):
    """Persisted metadata for one file referenced by a batch request."""

    source_path: str
    mime_type: str
    sha256: str
    display_name: str


class BatchRequestRecord(BaseModel):
    """Persisted provider-visible request metadata for one batch job."""

    job_id: str
    key: str
    request_text: str
    system_instruction: str | None = None
    file_parts: list[BatchRequestFile] = Field(default_factory=list)
    # Submission-time effective native parameters in the batch wire shape, so
    # collection never reconstructs them through a newer mapping. None on records
    # written before parameter recording: collection then omits them from the
    # attempt evidence rather than inventing values.
    parameters: dict[str, Any] | None = None
    # The parameter contract the submission was prepared under; None means the
    # record predates the marker.
    parameter_contract_version: int | None = None


class BatchUploadRecord(BaseModel):
    """Persisted record of a provider input resource."""

    resource_name: str
    source_path: str
    purpose: str
    uri: str | None = None


class BatchManifest(BaseModel):
    """Durable local intent and preparation state for one provider batch."""

    run_name: str
    display_name: str
    submission_id: str | None = None
    state: BatchRunState
    model: str
    api_format: str
    execution_fingerprint: str
    job_keys: dict[str, str] = Field(default_factory=dict)
    requests: list[BatchRequestRecord] = Field(default_factory=list)
    uploads: list[BatchUploadRecord] = Field(default_factory=list)
    active_upload_resource_names: list[str] = Field(default_factory=list)
    provider_name: str | None = None
    provider_state: str | None = None
    output_file_name: str | None = None
    last_error: str | None = None
    operational_error: OperationalError | None = None
    # Exact display-name matches found by the latest uncertain-submission recovery:
    # 0 (keep polling), 1 (adopted), or N (unsafe; needs an operator).
    recovery_match_count: int | None = None
    abandonment_attestation: str | None = None
    abandoned_at: str | None = None
    collection_attempt_ids: dict[str, str] = Field(default_factory=dict)
    collected_job_ids: list[str] = Field(default_factory=list)
    cleanup_attempted: bool = False
    cleanup_error: str | None = None
    created_at: str
    updated_at: str

    def without_request_content(self) -> dict[str, Any]:
        """This record for a reader who asked about the batch, not about the rows in it."""

        values = self.model_dump(mode="json")
        for request in values["requests"]:
            request.update(request_text=None, system_instruction=None, file_parts=[])
        for upload in values["uploads"]:
            upload["source_path"] = None
        return values


PROVIDER_OWNED_BATCH_STATES = frozenset(
    {
        "preparing",
        "prepared",
        "submitting",
        "submitted",
        "submission_unknown",
        "collecting",
        "collection_failed",
    }
)


def batch_owns_jobs(manifest: BatchManifest | None) -> bool:
    """Whether local job mutations/export must defer to batch advancement."""
    return manifest is not None and manifest.state in PROVIDER_OWNED_BATCH_STATES


def jobs_a_batch_may_have_sent(manifest: BatchManifest | None) -> set[str]:
    """Rows the provider may have received in this batch, whatever became of it since."""
    if manifest is None or manifest.state in {"preparing", "prepared", "submission_failed"}:
        return set()
    return {request.job_id for request in manifest.requests}


def batch_is_missing(manifest: BatchManifest) -> bool:
    """Whether the provider's latest answer was that it has no such batch."""
    evidence = manifest.operational_error
    return (
        manifest.state == "submitted"
        and evidence is not None
        and evidence.operation == "batch_status"
        and evidence.provider_status_code == 404
    )


def batch_can_be_given_up(manifest: BatchManifest) -> bool:
    """Whether the user may release a batch: nothing known to be live would be lost sight of."""
    return (
        manifest.state == "collection_failed"
        or (manifest.state == "submission_unknown" and manifest.recovery_match_count == 0)
        or batch_is_missing(manifest)
    )


class ExportOverrideConfig(BaseModel):
    """Run-level export presentation overrides."""

    source_columns: List[str] = Field(default_factory=list)
    generated_columns: List[str] = Field(default_factory=list)
    column_order: List[str] = Field(default_factory=list)
    display_names: Dict[str, str] = Field(default_factory=dict)


class RunManifest(BaseModel):
    """Summary manifest for one run."""

    run_name: str
    run_type: RunType
    recipe_name: str
    # Empty means "single-recipe run, see recipe_name". A multi-recipe run always
    # includes the default recipe here, so the field is never empty on such a run;
    # "is this run multi-recipe?" is decided by configs/ existing, not this field.
    recipe_names: List[str] = Field(default_factory=list)
    label: Optional[str] = None
    plan_id: str | None = None
    creation_intent_fingerprint: str | None = None
    approval: dict[str, Any] | None = None
    approval_history: list[dict[str, Any]] = Field(default_factory=list)
    execution_mode: Literal["sync", "batch"] | None = None
    source_file: str
    source_file_hash: str
    sample_set_name: Optional[str] = None
    total_source_rows: int
    selected_row_count: int
    selected_row_indices: List[int] = Field(default_factory=list)
    created_at: Optional[str] = None
    first_execution_at: Optional[str] = None
    execution_fingerprint: Optional[str] = None
    # Dispatch gate marker, not an interpretation selector. 1 also means "written
    # before the marker existed": the default never changes, only the constant in
    # runs/service.py does — a bump refuses older runs at dispatch.
    parameter_contract_version: int = 1
    execution_stop: dict[str, Any] | None = None
    job_counts: Dict[str, int] = Field(default_factory=dict)


class JobManifest(BaseModel):
    """Per-job state inside a run."""

    job_id: str
    source_row_index: int
    source_row_data: Dict[str, str]
    # None means "this job uses the run's default recipe" — which is exactly what
    # every manifest written before per-job recipes means. Do not backfill.
    recipe_name: Optional[str] = None
    status: JobStatus = "pending"
    latest_attempt: Optional[str] = None
    selected_attempt: Optional[str] = None
    available_versions: int = 0
    override_active: bool = False
    override_reason: Optional[str] = None
    last_error: Optional[str] = None


class RunEvent(BaseModel):
    """One self-identifying transition in the run log.

    Format-1 readers retain batch_abandoned and batch_cleanup_recorded.
    Current runtime and converter writers record those facts via batch_state_changed.
    """

    format: Literal[1] = 1
    seq: int = Field(gt=0)
    event: Literal[
        "execution_started",
        "execution_finished",
        "execution_mode_changed",
        "attempt_allocated",
        "prepared",
        "dispatched",
        "response_received",
        "finished",
        "recovered",
        "accepted",
        "skipped",
        "approval_recorded",
        "label_changed",
        "export_settings_changed",
        "batch_request_prepared",
        "batch_state_changed",
        "batch_upload_recorded",
        "batch_uploads_selected",
        "batch_collection_bound",
        "batch_abandoned",
        "batch_cleanup_recorded",
        "converted_job_state",
        "storage_converted",
        "tail_truncated",
    ]
    recorded_at: str
    run_name: str
    job_id: str | None = None
    attempt_id: str | None = None
    key: str | None = None
    origin: Literal["runtime", "converted"] = "runtime"
    data: dict[str, Any]


@dataclass
class AttemptEvidence:
    """Immutable evidence accumulated for one allocated attempt."""

    job_id: str
    attempt_id: str
    request: dict[str, Any] | None = None
    dispatches: list[dict[str, Any]] = field(default_factory=list)
    raw_response: str | None = None
    provider_outcome: dict[str, Any] | None = None
    provider_report: dict[str, Any] | None = None
    parsed_output: dict[str, Any] | None = None
    extraction: dict[str, Any] | None = None
    report: dict[str, Any] | None = None
    recovery_report: dict[str, Any] | None = None
    # What checking a saved response found, before a command has written it.
    verdict: dict[str, Any] | None = None
    prepared_seq: int | None = None
    provider_key: str | None = None

    @property
    def has_unjudged_response(self) -> bool:
        """A response was saved and its process ended before checking it.

        A batch attempt is left out: collecting the batch again finishes it.
        """
        return (
            self.raw_response is not None
            and self.report is None
            and self.recovery_report is None
            and self.verdict is None
            and self.provider_key is None
        )

    def projected_report(self) -> dict[str, Any]:
        report = self.report or self.recovery_report
        if report is None and self.verdict is not None:
            report = self.verdict["report"]
        if report is None:
            if self.dispatches or self.provider_key is not None:
                report = {
                    "ok": False, "stage": "dispatch", "retryable": False,
                    "error": ("Attempt has dispatch evidence but no terminal report; "
                              "provider delivery is unknown."),
                }
            else:
                report = {
                    "ok": False, "stage": "cancelled",
                    "error": ("Attempt was interrupted before durable dispatch; "
                              "the provider call was not entered."),
                }
        result = {**report, "possibly_billed": self.possibly_billed(report)}
        if operational := result.get("operational_error"):
            if operational.get("required_permission") == "--authorize-respend":
                result["operational_error"] = {
                    **operational, "required_permission": None, "retry_safety": "requires_approval",
                }
        return result

    @property
    def was_sent(self) -> bool:
        """Whether GenMaster began to send this attempt, even if the connection then failed."""
        return bool(self.dispatches) or self.projected_report()["possibly_billed"]

    def possibly_billed(self, report: dict[str, Any]) -> bool:
        """Derive risk from every try; a later unsent failure cannot erase receipt."""
        if self.raw_response is not None or report.get("stage") in {"validation", "dispatch"}:
            return True
        if report.get("ok") is True or report.get("possibly_billed") is True:
            return True
        tries = [
            dispatch["retry"].get("operational_error")
            for dispatch in self.dispatches if dispatch.get("retry")
        ]
        if any(_error_possibly_billed(item) is True for item in tries):
            return True
        final = _error_possibly_billed(report.get("operational_error"))
        if final is not None:
            return final
        return bool(self.dispatches or self.provider_key)


def _error_possibly_billed(evidence: dict[str, Any] | None) -> bool | None:
    if not evidence:
        return None
    if evidence.get("dispatch_certainty") == "not_sent":
        return False
    status = evidence.get("provider_status_code")
    if isinstance(status, int):
        return not (400 <= status < 500 and status not in {408, 409, 425})
    certainty = evidence.get("dispatch_certainty")
    if certainty in {"response_received", "unknown"}:
        return True
    return None


def failure_reason(report: dict[str, Any]) -> str:
    """Classify the latest failure for a resume preview, including unknown evidence."""
    if report.get("stage") == "validation":
        return "invalid_answer"
    error = report.get("operational_error") or {}
    status = error.get("provider_status_code")
    if status == 429:
        return "rate_limited"
    if status == 408 or "timeout" in (error.get("provider_error_type") or "").lower():
        return "timed_out"
    if isinstance(status, int) and 400 <= status < 500 and status not in {409, 425}:
        return "rejected"
    return "other"


@dataclass
class RunSnapshot:
    """One frozen/log prefix projected for a single operation."""

    run: RunManifest
    jobs: list[JobManifest]
    attempts: dict[tuple[str, str], AttemptEvidence]
    events: list[RunEvent]
    source_headers: list[str]
    batch: BatchManifest | None = None
    export_settings: dict[str, Any] = field(default_factory=dict)
    # Bytes of an unacknowledged final event line excluded from this projection.
    torn_tail_bytes: int = 0
