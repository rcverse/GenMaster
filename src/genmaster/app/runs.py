"""Reusable run-scoped application workflows."""

from __future__ import annotations

import json
import math
import os
import tempfile
import time
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from contextlib import contextmanager, nullcontext, suppress
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import Enum
from os import PathLike
from pathlib import Path
from typing import Any, Literal, cast

from genmaster.app import plans
from genmaster.app.errors import (
    ACTIVE_OR_UNCERTAIN_BATCH,
    AMBIGUOUS_RUN,
    INTERRUPTED,
    INVALID_REQUEST,
    MISSING_KEY,
    PARTIAL_EXPORT_REQUIRED,
    PROVIDER_FAILURE,
    RUN_NOT_FOUND,
    AppError,
    ErrorDetail,
)
from genmaster.app.projects import (
    CreateProjectRequest as CreateSourceProjectRequest,
)
from genmaster.app.projects import UpdateProjectRequest as UpdateSourceProjectRequest
from genmaster.app.projects import (
    _existing_workspace_project_root,
    _project_root,
    credential_source,
    is_credential_configured,
    open_table,
    refuse_lookalike_workspace,
    split_display_names,
)
from genmaster.app.projects import create_project as create_source_project
from genmaster.app.projects import update_project as update_source_project
from genmaster.app.recipes import (
    CreateRecipeRequest,
    RecipeDefinition,
    admit_recipe,
    create_recipe,
    definition_prompt_roles,
)
from genmaster.app.request_preview import (
    RowsToSend,
    UnsendableRow,
    frozen_recipe_request_preview,
    live_recipe_request_preview,
    recipe_request_preview,
    rows_to_send,
)
from genmaster.csv_input import count_csv_rows, load_source_rows, read_csv_headers
from genmaster.errors import (
    AmbiguousRunError,
    BatchOwnershipError,
    ContractVersionError,
    GenerationConfigError,
    MissingApiKeyError,
    NoProductionRunsError,
    PartialExportRequiredError,
    ProviderAmbiguousError,
    ProviderPermanentError,
    ProviderResponseError,
    ProviderTransientError,
    RunTypeMismatchError,
    UnknownRunError,
)
from genmaster.io import utc_now, utc_timestamp
from genmaster.logs import configure_logging, console_logging
from genmaster.operational import OperationalError, operational_error
from genmaster.project.models import (
    ProjectExportConfig,
    RecipeConfig,
    RecipeGenerationConfig,
)
from genmaster.project.paths import (
    ProjectPaths,
    read_yaml_file,
)
from genmaster.project.sample_sets import load_sample_set
from genmaster.project.service import (
    check_answer_columns,
    ensure_workspace_gitignore,
    load_project_config,
    load_recipe_config,
    recipe_prompt_fields,
    recipe_prompt_roles,
    resolve_recipe_selection,
    validate_recipe_for_run,
)
from genmaster.prompts import PromptRoles, analyze_prompt_roles
from genmaster.providers.gemini import ensure_batch_extras_supported
from genmaster.providers.models import (
    BatchProviderConnector,
    ProviderConnector,
)
from genmaster.providers.preflight import ensure_generation_preflight
from genmaster.providers.provider_options import (
    ensure_batch_provider_options_supported,
    validate_recipe_provider_options,
)
from genmaster.providers.registry import (
    build_provider_connector,
    check_endpoint,
    resolve_generation_endpoint,
)
from genmaster.runs import service as run_service
from genmaster.runs.batch import (
    _abandon_batch_run,
    _submit_batch_run,
    abandonment_attestation,
    check_recipe_before_collecting,
    legacy_uncertain_message,
    load_batch_manifest,
    reconcile_batch_run,
    submit_batch_run,
)
from genmaster.runs.execute import (
    ConnectorFor,
    ProgressCallback,
    ResumeExecution,
    RunProgressEvent,
    _resume_planned_run,
    execute_run,
    is_job_resume_eligible,
    plan_resume_selection,
    resume_planned_run,
    select_run_attempt,
    skip_run_job,
)
from genmaster.runs.export import STATUS_COLUMN as STATUS_COLUMN
from genmaster.runs.export import (
    WrittenExport,
    list_available_generated_columns,
    load_export_status,
    status_column_name,
    write_export,
)
from genmaster.runs.inspect import (
    load_job_inspection,
    load_run_inspection,
    provider_report_summary,
    resolve_run_log_path,
)
from genmaster.runs.locking import (
    GENERATION_COMMANDS,
    HOLDING_COMMAND,
    is_sending_elsewhere,
    local_mutation_lock,
    run_liveness,
    run_mutation_lock,
)
from genmaster.runs.models import (
    BatchManifest,
    JobManifest,
    RunManifest,
    batch_can_be_given_up,
    batch_is_missing,
    batch_owns_jobs,
    jobs_a_batch_may_have_sent,
)
from genmaster.runs.requests import load_run_output_schema
from genmaster.runs.state import (
    is_job_exportable,
    job_output_config,
    job_recipe_name,
    jobs_as_of_now,
    load_job_manifest,
    load_job_manifests,
    load_run_recipe_configs,
    project_job_manifests,
    selected_attempt_outcome,
)
from genmaster.runs.stopping import request_stop, stopping_scope
from genmaster.runs.storage import (
    RunPaths,
    RunStorage,
    default_log_path,
    read_run_record,
    run_source_headers,
    snapshot_read_operation,
    write_run_record,
)
from genmaster.schema import answer_columns, load_and_validate_schema
from genmaster.suggest import command
from genmaster.table_input import SourceTable, TableContent, read_comma_table
from genmaster.types import (
    PromptMode,
    ResumeScope,
    SchemaMode,
)

RunCreateRequest = run_service.RunCreateRequest
create_run = run_service.create_run


class _AmbiguousRunLabelError(AmbiguousRunError):
    """Typed ambiguity that retains the label-specific operator message."""

    def __init__(self, *, label: str, run_names: list[str], project_name: str) -> None:
        super().__init__(run_names=run_names, project_name=project_name)
        self.args = (
            f"Run label {label!r} matches multiple production runs: {', '.join(run_names)}.",
        )


@dataclass(frozen=True)
class RecipeRowBreakdown:
    """One recipe's share of a planned run's rows, for the pre-spend forecast."""

    recipe_name: str
    total_rows: int
    named_rows: int  # rows whose recipe cell names this recipe explicitly
    is_known: bool  # False: the cell names a recipe that does not exist


@dataclass(frozen=True)
class ProductionRecipePlan:
    """Every presenter-facing fact for one recipe used by a production plan."""

    recipe_name: str
    generation: RecipeGenerationConfig
    structured_output: bool
    schema_mode: SchemaMode = field(kw_only=True)
    attachment_path_fields: list[str]
    attachment_forecast: AttachmentForecast | None
    provider_options_field: str | None = None
    # Presence only, never the value: consent is not spent on a run that cannot execute.
    credential_configured: bool = False
    # Where the key was found ("project" or "environment"), so the user can check it.
    credential_source: str | None = None
    # False on applied-plan recovery, which sends nothing and never looks the key up.
    credential_checked: bool = True
    # What the recipe renders into each request, so data transfer is approved from the plan.
    prompt_mode: str | None = None
    selected_fields: list[str] = field(default_factory=list)
    prompt_roles: PromptRoles | None = None
    # The exact request fields this recipe sends: the wire-path projection of the
    # representative prepared request, with row-options variation noted last.
    request_fields: list[str] = field(default_factory=list)
    # Sourced OpenAI strict-subset findings; these never block local schema admission.
    schema_warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ProductionRunPlan:
    """Structured preview of a production run."""

    project_root: Path
    project_name: str
    source_file: str
    recipe_name: str
    run_name: str
    label: str | None
    row_count: int
    structured_output: bool
    schema_mode: SchemaMode = field(kw_only=True)
    artifact_destination: Path
    resolution_message: str
    recipe_field: str | None
    job_limit: int | None
    invocation_job_count: int
    # The rows of this send by recipe, like every fact below. Empty when the project has no
    # recipe column; otherwise the default comes first and the remaining names are sorted.
    recipe_breakdown: list[RecipeRowBreakdown]
    recipes: list[ProductionRecipePlan] = field(default_factory=list)
    generations: dict[str, RecipeGenerationConfig] = field(default_factory=dict)
    attachment_forecasts: dict[str, AttachmentForecast | None] = field(default_factory=dict)
    log_path: Path = Path("run.log")
    batch_requested: bool = False
    batch_eligible: bool = False
    creation_intent_fingerprint: str | None = None
    creation_invocation: dict[str, object] = field(default_factory=dict)
    existing_run_root: Path | None = None
    # Rows this preview would send that will fail first, and cost nothing.
    unsendable_rows: list[UnsendableRow] = field(default_factory=list)
    # Recipes that only rows outside this send use, and whose key was not found, with the key's
    # variable. Every key the run can need is checked before it starts, so these stop it.
    missing_keys_outside_send: dict[str, str] = field(default_factory=dict)
    # Every recipe the whole table reaches: what that check covers.
    checked_generations: dict[str, RecipeGenerationConfig] = field(
        default_factory=dict, metadata={"screen_only": True}
    )
    # The preview was applied before: this describes that work, and applying it sends nothing.
    applied: bool = False
    plan_id: str | None = None
    plan_path: Path | None = None
    execution_line: str | None = None
    approval: dict[str, Any] | None = None


@dataclass(frozen=True)
class WrapperRunPlan:
    """Structured preview plus inputs for wrapper-mode production."""

    project_root: Path
    project_name: str
    source_csv: Path
    recipe_name: str
    run_name: str
    prompt_mode: PromptMode
    prompt_paths: list[Path]
    selected_fields: list[str]
    structured_output: bool
    schema_mode: SchemaMode = field(kw_only=True)
    schema_path: Path | None
    generation: RecipeGenerationConfig
    row_count: int
    artifact_destination: Path
    # Every row of the file; row_count is how many of them this run sends.
    source_row_count: int = field(kw_only=True)
    # What was found in the file; None on applied-plan recovery, which does not read it again.
    table: SourceTable | None = None
    # The table itself, which is what the run is made from. A record keeps only its digest.
    content: TableContent | None = field(
        default=None, repr=False, compare=False, metadata={"screen_only": True}
    )
    # The data, prompt and schema files as they were read for this preview. The approval is
    # compared with these bytes, and the project is made from them.
    approved_files: dict[Path, bytes] = field(
        default_factory=dict, repr=False, compare=False, metadata={"screen_only": True}
    )
    definition: RecipeDefinition | None = None
    limit: int | None = None
    prompt_roles: PromptRoles | None = None
    attachment_path_fields: list[str] = field(default_factory=list)
    attachment_forecast: AttachmentForecast | None = None
    provider_options_field: str | None = None
    # The exact request fields this recipe sends (wire-path projection; see
    # ProductionRecipePlan).
    request_fields: list[str] = field(default_factory=list)
    # Sourced OpenAI strict-subset findings; these never block local schema admission.
    schema_warnings: list[str] = field(default_factory=list)
    # Presence only, never the value.
    credential_configured: bool = False
    credential_source: str | None = None
    # False on applied-plan recovery, which sends nothing and never looks the key up.
    credential_checked: bool = True
    log_path: Path = Path("run.log")
    batch_requested: bool = False
    batch_eligible: bool = False
    creation_intent_fingerprint: str | None = None
    creation_invocation: dict[str, object] = field(default_factory=dict)
    existing_run_root: Path | None = None
    # Rows this preview would send that will fail first, and cost nothing.
    unsendable_rows: list[UnsendableRow] = field(default_factory=list)
    # The preview was applied before: this describes that work, and applying it sends nothing.
    applied: bool = False
    plan_id: str | None = None
    plan_path: Path | None = None
    execution_line: str | None = None
    approval: dict[str, Any] | None = None


@dataclass(frozen=True)
class ExportReadiness:
    """Typed export-readiness summary for app and CLI consumers."""

    total_jobs: int
    required_jobs: int
    accepted_jobs: int
    export_ready_jobs: int
    partial: bool
    pending_jobs: int
    failed_jobs: int
    skipped_jobs: int
    unresolved_failed_jobs: int = 0
    # Rows whose latest attempt failed and whose earlier answer is still the chosen one.
    earlier_answer_job_ids: list[str] = field(default_factory=list)

    @classmethod
    def from_mapping(cls, status: dict[str, Any]) -> ExportReadiness:
        """Build a typed readiness view from the run export service summary."""

        return cls(
            total_jobs=int(status["total_jobs"]),
            required_jobs=int(status["required_jobs"]),
            accepted_jobs=int(status["accepted_jobs"]),
            export_ready_jobs=int(status["export_ready_jobs"]),
            partial=bool(status["partial"]),
            pending_jobs=int(status["pending_jobs"]),
            failed_jobs=int(status["failed_jobs"]),
            skipped_jobs=int(status["skipped_jobs"]),
            unresolved_failed_jobs=int(status["unresolved_failed_jobs"]),
            earlier_answer_job_ids=list(status["earlier_answer_job_ids"]),

        )


def recommend_next_run_action(readiness: ExportReadiness) -> str | None:
    """Choose the next operator action from export readiness."""

    if readiness.required_jobs == 0:
        # Every row was skipped: there is nothing to send and an export would hold no response.
        return None
    if readiness.export_ready_jobs == readiness.required_jobs:
        return "export"
    if readiness.unresolved_failed_jobs == 0 and readiness.pending_jobs > 0:
        return "resume"
    return "resolve"


def batch_next_action(batch: BatchManifest) -> str:
    return "resume" if batch.state in {"preparing", "prepared"} else "batch-collect"


def batch_next_steps(project: str, batch: BatchManifest) -> list[str]:
    resume = command("run", "resume", project, batch.run_name)
    collect = command("run", "batch-collect", project, batch.run_name)
    if message := legacy_uncertain_message(batch):
        steps = [message]
        if batch.state == "submission_unknown" and batch.recovery_match_count == 0:
            steps.append(resume + " --abandon-batch --dry-run")
        return steps
    if batch.state in {"preparing", "prepared"}:
        return [resume + " --dry-run"]
    if batch.state == "collection_failed" or batch_is_missing(batch):
        return [collect, resume + " --abandon-batch --dry-run"]
    if batch.state == "submission_unknown" and batch.recovery_match_count == 0:
        return [collect + " --wait", resume + " --abandon-batch --dry-run"]
    return [collect + " --wait"]


def batch_screen_steps(project: str, batch: BatchManifest) -> list[str]:
    """What a person should do next; giving a batch up is shown only once it is possible."""
    steps = batch_next_steps(project, batch)
    return steps if batch_can_be_given_up(batch) else steps[:1]


@dataclass(frozen=True)
class NotableJobView:
    """Compact non-happy-path job summary for run inspection."""

    job_id: str
    status: str
    latest_attempt: str | None
    selected_attempt: str | None
    selected_outcome: str | None
    override_active: bool
    override_reason: str | None
    last_error: str | None

    operational_error: OperationalError | None = None


@dataclass(frozen=True)
class RunInspectionView:
    """Typed run-level inspection view."""

    run_name: str
    label: str | None
    run_type: str
    recipe_name: str
    source_file: str
    sample_set_name: str | None
    log_path: Path
    job_counts: dict[str, int]
    accepted_jobs: int
    required_jobs: int
    export_ready_jobs: int
    partial: bool
    pending_jobs: int
    failed_jobs: int
    skipped_jobs: int
    notable_jobs: list[NotableJobView]
    provider_owned: bool = False
    batch_state: str | None = None
    next_steps: list[str] = field(default_factory=list)
    approval: dict[str, Any] | None = None
    approval_history: list[dict[str, Any]] = field(default_factory=list)
    execution_mode: str = "sync"
    liveness: dict[str, Any] = field(default_factory=dict)
    parameter_contract_version: int = 1
    current_parameter_contract_version: int = run_service.CURRENT_PARAMETER_CONTRACT_VERSION
    dispatch_contract_current: bool = True
    dispatch_contract_reason: str | None = None
    evidence_warning: str | None = None
    provider_report_summary: dict[str, Any] = field(default_factory=dict)


@dataclass(frozen=True)
class AttachmentView:
    """One recorded attachment on an attempt."""

    source_path: str | None
    display_name: str | None
    sha256: str | None


@dataclass(frozen=True)
class JobAttemptView:
    """Typed attempt row for job inspection."""

    attempt_id: str
    attempt_path: Path
    outcome: str | None
    is_latest: bool
    is_selected: bool
    has_raw_response: bool
    has_parsed_output: bool
    has_export_payload: bool
    selectable: bool
    validation_stage: str | None
    validation_error: str | None
    extraction: dict[str, Any] | None
    attachments: list[AttachmentView]
    possibly_billed: bool = False
    recovery_projected: bool = False
    dispatch_marker_present: bool = False
    retry_safety: str = "unavailable"
    provider_report: dict[str, Any] | None = None
    provider_mismatches: list[str] = field(default_factory=list)

    operational_error: OperationalError | None = None


@dataclass(frozen=True)
class AttachmentForecast:
    """Preview of PDF attachments for an upcoming run."""

    total_count: int
    first_filenames: list[str]


@dataclass(frozen=True)
class JobInspectionView:
    """Typed job-level inspection view."""

    job_id: str
    source_row_index: int
    recipe_name: str
    status: str
    latest_attempt: str | None
    selected_attempt: str | None
    latest_outcome: str | None
    selected_outcome: str | None
    override_active: bool
    override_reason: str | None
    last_error: str | None
    retryable: bool
    exportable: bool
    source_row_data: dict[str, str]
    attempts: list[JobAttemptView]
    provider_owned: bool = False
    next_steps: list[str] = field(default_factory=list)

    operational_error: OperationalError | None = None
    parameter_contract_version: int = 1
    current_parameter_contract_version: int = run_service.CURRENT_PARAMETER_CONTRACT_VERSION
    dispatch_contract_current: bool = True
    dispatch_contract_reason: str | None = None
    evidence_warning: str | None = None
    run_type: str = "production"


@dataclass(frozen=True)
class ResumeRunPlan:
    """Structured resume preview plus the selected target jobs."""

    run_root: Path
    run_name: str
    recipe_name: str
    resolution_message: str
    scope: ResumeScope
    limit: int | None
    target_job_ids: list[str]
    # This and every fact by recipe: only the recipes that the target jobs use.
    generations: dict[str, RecipeGenerationConfig] = field(default_factory=dict)
    structured_outputs: dict[str, bool] = field(default_factory=dict)
    attachment_path_fields: dict[str, list[str]] = field(default_factory=dict)
    attachment_forecasts: dict[str, AttachmentForecast | None] = field(default_factory=dict)
    # Presence only per recipe, never the value.
    credential_configured: dict[str, bool] = field(default_factory=dict)
    credential_source: dict[str, str | None] = field(default_factory=dict)
    # False on applied-plan recovery, which sends nothing and never looks the key up.
    credential_checked: bool = True
    # What each frozen recipe renders into each request, so data transfer is approved from
    # the plan, as on the other plans.
    prompt_mode: dict[str, str] = field(default_factory=dict)
    selected_fields: dict[str, list[str]] = field(default_factory=dict)
    prompt_roles: dict[str, PromptRoles] = field(default_factory=dict)
    provider_options_field: dict[str, str | None] = field(default_factory=dict)
    # Per-recipe exact request fields, projected from the frozen configurations.
    request_fields: dict[str, list[str]] = field(default_factory=dict)
    schema_warnings: dict[str, list[str]] = field(default_factory=dict)
    job_counts: dict[str, int] = field(default_factory=dict)
    log_path: Path = Path("run.log")
    rerun_resolved: bool = False
    # Set when this resume waits for a different time than the run's recipes say.
    timeout_seconds: int | None = None
    possibly_billed_count: int = 0
    failure_reason_counts: dict[str, int] = field(default_factory=dict)
    replay_counts: dict[str, int] = field(default_factory=dict)
    empty_target_reason: str | None = None
    batch_action: str | None = None
    expected_batch_state: str | None = None
    abandonment_attestation: str | None = None
    # Set when this run went through a batch: its name in the provider's console.
    batch_display_name: str | None = None
    # Whether these rows go as a batch; a resume after one sends them separately.
    batch_requested: bool = False
    # Rows this preview would send that will fail first, and cost nothing.
    unsendable_rows: list[UnsendableRow] = field(default_factory=list)
    # As on ProductionRunPlan.
    missing_keys_outside_send: dict[str, str] = field(default_factory=dict)
    checked_generations: dict[str, RecipeGenerationConfig] = field(
        default_factory=dict, metadata={"screen_only": True}
    )
    # The preview was applied before: this describes that work, and applying it sends nothing.
    applied: bool = False
    plan_id: str | None = None
    plan_path: Path | None = None
    execution_line: str | None = None
    approval: dict[str, Any] | None = None


@dataclass(frozen=True)
class BatchRunSubmission:
    """Persisted outcome of submitting one run as a provider batch."""

    run_root: Path
    run_name: str
    manifest: BatchManifest
    failed_request_job_ids: tuple[str, ...]


@dataclass(frozen=True)
class BatchReconciliation:
    """Reconciliation evidence: true means at least one pass completed successfully."""

    manifest: BatchManifest | None
    reconciled: bool
    note: str | None
    operational_error: OperationalError | None = None


BATCH_WAIT_POLL_SECONDS = 30.0
BATCH_WAIT_BACKOFF_MAX_SECONDS = 300.0
# A batch can take minutes to appear in the provider's list. One still missing after this many
# checks in a row needs a person to look, not more waiting.
BATCH_WAIT_UNMATCHED_CHECKS = 10
_BATCH_WAIT_TRANSIENT_ERRORS = (
    ProviderTransientError,
    ProviderAmbiguousError,
    ProviderResponseError,
)
_BATCH_WAIT_PERMANENT_ERRORS = (
    ProviderPermanentError,
    MissingApiKeyError,
    GenerationConfigError,
)
_BATCH_WAIT_TERMINAL_FAILURE_STATES = frozenset(
    {"collection_failed", "submission_failed", "failed", "cancelled", "expired"}
)

BatchWaitOutcome = Literal[
    "no_batch",
    "collected",
    "terminal_failure",
    "unresolved",
    "timeout",
    "permanent_failure",
]


@dataclass(frozen=True)
class BatchWaitEvent:
    """One polling observation, emitted after its state is durably persisted."""

    manifest: BatchManifest
    note: str | None

    operational_error: OperationalError | None = None
    observed_at: str = field(default_factory=utc_now)


@dataclass(frozen=True)
class BatchWaitResult:
    """Terminal wait outcome, including whether any reconciliation pass succeeded."""

    outcome: BatchWaitOutcome
    manifest: BatchManifest | None
    note: str | None

    operational_error: OperationalError | None = None
    reconciled: bool = False


@dataclass(frozen=True)
class RunLabelUpdate:
    """Result of changing operator-facing run metadata."""

    run_name: str
    label: str | None


@dataclass(frozen=True)
class StartRunRequest:
    workspace_root: Path
    project_name: str
    recipe_name: str | None = None
    limit: int | None = None
    batch: bool = False
    plan_id: str | None = field(default=None, kw_only=True)


@dataclass(frozen=True)
class OneShotRunRequest:
    workspace_root: Path
    data_path: Path
    recipe_name: str
    definition: RecipeDefinition
    limit: int | None = None
    batch: bool = False
    # Which sheet of an .xlsx file; needed only when several hold data.
    sheet: str | None = None
    plan_id: str | None = field(default=None, kw_only=True)


@dataclass(frozen=True)
class RunRequest:
    workspace_root: Path
    project_name: str
    run_selector: str


@dataclass(frozen=True)
class InspectRunRequest(RunRequest):
    job_id: str | None = None
    # Which columns of the user's data to show. None shows them all.
    source_columns: list[str] | None = None


@dataclass(frozen=True)
class ResumeRunRequest(RunRequest):
    abandon_batch: bool = field(default=False, kw_only=True)
    scope: ResumeScope = "unfinished"
    limit: int | None = None
    job_ids: list[str] | None = None
    rerun_resolved: bool = False
    # How long to wait for each answer, in place of what the run's recipes say.
    timeout_seconds: int | None = field(default=None, kw_only=True)
    plan_id: str | None = field(default=None, kw_only=True)


@dataclass(frozen=True)
class AcceptAttemptRequest(RunRequest):
    job_id: str
    attempt_id: str
    reason: str | None


@dataclass(frozen=True)
class SkipJobRequest(RunRequest):
    job_id: str
    reason: str


class ExportFormat(str, Enum):
    XLSX = "xlsx"
    CSV = "csv"
    JSONL = "jsonl"


@dataclass(frozen=True)
class ExportRunRequest(RunRequest):
    allow_partial: bool = False
    source_columns: list[str] | None = None
    generated_columns: list[str] | None = None
    column_order: list[str] | None = None
    display_names: dict[str, str] | None = None
    save_override: bool = False
    format: str = "xlsx"
    answered_only: bool = False


@dataclass(frozen=True)
class LabelRunRequest(RunRequest):
    label: str


@dataclass(frozen=True)
class ExecutionProgressEvent:
    kind: str
    run_root: Path
    run_name: str
    run_type: str
    total_jobs: int
    completed_jobs: int
    job_id: str | None
    failure_detail: str | None
    log_path: Path
    job_status: str | None = None

    operational_error: OperationalError | None = None
    observed_at: str | None = None
    inflight_jobs: int | None = None


ExecutionProgressCallback = Callable[[ExecutionProgressEvent], None]


@dataclass(frozen=True)
class ProductionRunResult:
    project_name: str
    run_name: str
    run_path: Path
    log_path: Path | None
    job_counts: dict[str, int]
    processed_job_ids: list[str]
    run_state: str
    next_action: str | None
    batch_state: str | None
    batch_uncertain: bool
    batch: BatchResultView | None = None
    request_reused: bool = False
    execution_stop: dict[str, Any] | None = None
    # Failed rows that an earlier or an accepted response answers for.
    answered_failures: int = field(default=0, metadata={"screen_only": True})


@dataclass(frozen=True)
class BatchResultView:
    state: str
    provider_name: str | None
    provider_state: str | None
    model: str
    submitted_job_count: int
    failed_request_job_ids: list[str]
    last_error: str | None
    uncertain: bool

    operational_error: OperationalError | None = None
    # The name to look for in the provider's console.
    display_name: str | None = None


@dataclass(frozen=True)
class WrapperRunResult:
    project_name: str
    project_root: Path
    run: ProductionRunResult


@dataclass(frozen=True)
class RunSummary:
    project_name: str
    run_name: str
    label: str | None
    run_type: str
    recipe_name: str
    selected_row_count: int
    job_counts: dict[str, int]
    run_state: str
    next_action: str | None
    run_path: Path
    log_path: Path
    batch_state: str | None
    execution_mode: str = "sync"
    liveness: dict[str, Any] = field(default_factory=dict)
    approval: dict[str, Any] | None = None
    approval_history: list[dict[str, Any]] = field(default_factory=list)
    evidence_warning: str | None = None
    provider_report_summary: dict[str, Any] = field(default_factory=dict)
    # Failed rows that an earlier or an accepted response answers for.
    answered_failures: int = field(default=0, metadata={"screen_only": True})


@dataclass(frozen=True)
class RunStatusResult:
    summary: RunSummary
    export_status: ExportReadiness
    resolution_message: str
    reconciliation: BatchReconciliation
    wait_result: BatchWaitResult | None = None

    @property
    def collection_fell_short(self) -> bool:
        """Whether collecting ended without the answers or a batch still worth checking again."""
        if self.wait_result is not None:
            return self.wait_result.outcome != "collected"
        manifest = self.reconciliation.manifest
        return not self.reconciliation.reconciled or (
            manifest is not None and manifest.state in _BATCH_WAIT_TERMINAL_FAILURE_STATES
        )


@dataclass(frozen=True)
class RunInspectionResult:
    project_name: str
    run_name: str
    inspection: RunInspectionView | JobInspectionView
    resolution_message: str
    reconciliation: BatchReconciliation


@dataclass(frozen=True)
class ResumeRunResult:
    project_name: str
    run_name: str
    processed_job_ids: list[str]
    job_counts: dict[str, int]
    run_state: str
    next_action: str | None
    run_path: Path
    log_path: Path | None
    empty_target_reason: str | None = None
    executed: bool = True
    batch_action: str | None = None

    operational_error: OperationalError | None = None
    request_reused: bool = False
    execution_stop: dict[str, Any] | None = None
    # Failed rows that an earlier or an accepted response answers for.
    answered_failures: int = field(default=0, metadata={"screen_only": True})


def submission_fell_short(result: object) -> bool:
    """Whether the batch this work was sent as is not known to be with the provider."""
    run = result.run if isinstance(result, WrapperRunResult) else result
    if not isinstance(run, ProductionRunResult | ResumeRunResult):
        return False
    if run.run_state not in {"submission_failed", "submission_unknown"}:
        return False
    # A run keeps its batch's state after its rows are sent separately.
    return RunManifest.model_validate(read_run_record(run.run_path)).execution_mode == "batch"


@dataclass(frozen=True)
class AcceptAttemptResult:
    project_name: str
    run_name: str
    job_id: str
    attempt_id: str
    reason: str | None
    run_state: str
    next_action: str | None


@dataclass(frozen=True)
class SkipJobResult:
    project_name: str
    run_name: str
    job_id: str
    reason: str
    run_state: str
    next_action: str | None
    # Brings the row back with an answer it already has, at no cost; None when it has none.
    undo_command: str | None = None


@dataclass(frozen=True)
class ExportResult:
    project_name: str
    run_name: str
    export_path: Path
    # Some rows that should have a response have none.
    partial: bool
    job_counts: dict[str, int]
    run_state: str
    next_action: str | None
    rows_written: int
    rows_without_response: int
    # The rows written without a response, by status, and the column that says so in the file.
    without_response_by_status: dict[str, int]
    # Every row written, by the status it shows in the file.
    rows_by_status: dict[str, int]
    status_column: str | None
    # Rows whose latest attempt failed, exported with the answer from before it.
    earlier_answer_job_ids: list[str] = field(default_factory=list)
    # XLSX only: cells cut to Excel's length limit, and cells stripped of control characters.
    shortened_cells: int = 0
    cleaned_cells: int = 0
    # CSV only: cells a spreadsheet may run as a formula. The file holds them unchanged.
    formula_like_cells: int = 0


def _attachment_forecast(
    rows: Iterable[Mapping[str, str]], attachment_path_fields: Sequence[str],
) -> AttachmentForecast | None:
    if not attachment_path_fields:
        return None
    names = [Path(cell).name for row in rows for field in attachment_path_fields
             if (cell := row.get(field, "").strip())]
    return AttachmentForecast(total_count=len(names), first_filenames=names[:3])


def project_inputs(project_root: Path) -> list[Path]:
    """The files a new run's preview is made from."""

    paths = ProjectPaths.for_root(project_root)
    return [paths.project_file, paths.source_csv, paths.recipes_dir]


def _source_rows_for_plan(project_root: Path, sample_set_name: str | None) -> list[dict[str, str]]:
    """Rows a plan's recipes draw on: the whole source, or a sample set's selection."""

    project_paths = ProjectPaths.for_root(project_root)
    rows = load_source_rows(project_paths.source_csv)
    if sample_set_name is not None:
        sample = load_sample_set(project_root, sample_set_name)
        rows = [rows[index] for index in sample.selected_row_indices]
    return rows


def _approved_rows(
    run_root: Path, receipt: Mapping[str, Any], forecast: Mapping[str, Any]
) -> RowsToSend:
    """The frozen rows an applied approval covered, as its preview described them."""

    snapshot = RunStorage(run_root).snapshot()
    jobs = snapshot.jobs
    if "target_job_ids" in forecast:
        by_id = {job.job_id: job for job in jobs}
        jobs = [by_id[job_id] for job_id in forecast["target_job_ids"]]
    elif receipt["command"] != "run.resume":
        jobs = jobs[: receipt["arguments"].get("limit")]
    return RowsToSend(
        [(job.job_id, job_recipe_name(job, snapshot.run), job.source_row_data) for job in jobs],
        [UnsendableRow(**item) for item in forecast.get("unsendable_rows", [])],
    )


def _forecast_for(
    sending: RowsToSend, configs: Mapping[str, RecipeConfig]
) -> dict[str, AttachmentForecast | None]:
    return {
        name: _attachment_forecast(
            sending.going_to(name), config.input.attachment_path_fields
        )
        for name, config in configs.items()
    }


def verify_generation_preflight(
    *,
    generation: RecipeGenerationConfig,
    env_path: Path | None,
    operation: str,
    project_name: str | None = None,
) -> None:
    """Validate generation prerequisites before execution."""

    ensure_generation_preflight(
        generation=generation,
        env_path=env_path,
        operation=operation,
        project_name=project_name,
    )


def _preflight_previewed_keys(
    generations: dict[str, RecipeGenerationConfig],
    *,
    project_root: Path,
    operation: str,
) -> None:
    """Check every previewed recipe's key before its preview is used or a run is created."""

    for generation in generations.values():
        verify_generation_preflight(
            generation=generation,
            env_path=project_root / ".env",
            operation=operation,
            project_name=project_root.name,
        )


def _batch_recipe(default_recipe: str, used_recipes: Sequence[RecipeRowBreakdown]) -> str:
    """The recipe a one-recipe batch sends: rows can all name another one than the default."""

    return used_recipes[0].recipe_name if len(used_recipes) == 1 else default_recipe


def ensure_batch_possible(
    generation: RecipeGenerationConfig,
    *,
    recipe_name: str,
    provider_options_field: str | None,
    sync_remedy: str,
    used_recipes: Sequence[RecipeRowBreakdown] = (),
) -> None:
    """Refuse a batch the service cannot carry, naming what stands in the way."""

    if missing := [entry.recipe_name for entry in used_recipes if not entry.is_known]:
        raise ValueError(
            f"Some rows name a recipe that does not exist: {', '.join(sorted(missing))}. "
            "Correct those cells before starting a batch."
        )
    # A batch manifest carries one model and one API format.
    if len(used_recipes) > 1:
        names = ", ".join(sorted(entry.recipe_name for entry in used_recipes))
        raise ValueError(
            f"A batch runs one recipe, and these rows use {len(used_recipes)} ({names}). "
            f"Run synchronously instead: {sync_remedy}."
        )
    if generation.api_format != "gemini":
        raise ValueError(
            f"Batch runs require the gemini API format, but recipe {recipe_name} uses "
            f"{generation.api_format!r}. Run synchronously instead: {sync_remedy}."
        )
    if generation.media_resolution is not None:
        raise ValueError(
            f"Batch runs cannot carry media_resolution, and recipe {recipe_name} sets it to "
            f"{generation.media_resolution!r}. Clear it, or run synchronously instead: "
            f"{sync_remedy}."
        )
    ensure_batch_extras_supported(generation.extra_body, remedy_command=sync_remedy)
    ensure_batch_provider_options_supported(
        provider_options_field=provider_options_field, remedy_command=sync_remedy
    )


def _name_timestamp() -> str:
    """Return a readable timestamp with microseconds for generated names."""

    return datetime.fromisoformat(utc_now().replace("Z", "+00:00")).strftime("%Y%m%d-%H%M%S-%f")


def _normalize_run_label(label: str | None) -> str | None:
    if label is None:
        return None
    normalized = label.strip()
    return normalized or None


def _plan_existing_project_run(
    project_root: Path,
    *,
    requested_recipe_name: str | None,
    label: str | None,
    job_limit: int | None,
    batch_requested: bool,
    staying: Mapping[tuple[str, str], str],
    previewed_name: str | None = None,
) -> ProductionRunPlan:
    """Build a complete production plan from a resolved project root."""

    if job_limit is not None and job_limit < 1:
        raise ValueError("Job limit must be at least 1.")
    project_config = load_project_config(project_root)
    resolved_recipe, resolution_message = resolve_recipe_selection(
        project_root,
        requested_recipe_name=requested_recipe_name,
    )
    if batch_requested and job_limit is not None:
        # One provider batch carries the whole run; a limit could not bind it.
        raise ValueError(
            "--limit cannot be combined with --batch: a batch run submits every row. "
            "Preview a bounded synchronous run with "
            f"`{_start_command(project_config.project.name, resolved_recipe, '--limit', 'N')}`, "
            "or drop --limit to batch the whole run."
        )
    recipe_config = load_recipe_config(project_root, resolved_recipe)
    source_rows = _source_rows_for_plan(project_root, None)
    row_count = len(source_rows)
    run_service.ensure_source_has_rows(project_root / "inputs/source.csv", row_count)
    resolution = run_service.resolve_row_recipes(
        project_root,
        default_recipe=resolved_recipe,
        selected_row_indices=list(range(row_count)),
        run_type="production",
    )
    # The checks below cover every recipe the whole table reaches: a run that starts with a few
    # rows must not find out about the others after it has spent money.
    resolved_names = resolution.known or [resolved_recipe]
    recipe_configs = {name: load_recipe_config(project_root, name) for name in resolved_names}
    generations = {
        name: resolve_generation_endpoint(config.generation)
        for name, config in recipe_configs.items()
    }
    # A dry run checks every recipe the rows can reach, so a missing column or an
    # unsupported format surfaces before any spend.
    planned_headers = read_csv_headers(project_root / "inputs/source.csv")
    for name, config in recipe_configs.items():
        validate_recipe_for_run(
            project_root,
            config,
            headers=planned_headers,
            remedy=_new_run_remedy(project_config.project.name, name),
        )
    sending = rows_to_send(
        (
            (f"{index + 1:04d}", resolution.cells.get(index) or resolved_recipe, row)
            for index, row in enumerate(source_rows[:job_limit])
        ),
        recipe_configs,
        staying,
    )
    recipe_breakdown = _recipe_row_breakdown(
        resolution, default_recipe=resolved_recipe, row_count=len(sending.rows)
    )
    shown_names = (
        [entry.recipe_name for entry in recipe_breakdown if entry.is_known]
        if resolution.recipe_field is not None
        else [resolved_recipe]
    )
    attachment_forecasts = _forecast_for(
        sending, {name: recipe_configs[name] for name in shown_names}
    )
    batch_recipe = _batch_recipe(resolved_recipe, recipe_breakdown)
    batch_config = recipe_configs.get(batch_recipe, recipe_config)
    batch_eligible = (
        len(resolution.known) <= 1
        and not resolution.unknown
        and batch_config.generation.api_format == "gemini"
        and batch_config.generation.media_resolution is None
    )
    if batch_requested:
        ensure_batch_possible(
            batch_config.generation,
            recipe_name=batch_recipe,
            provider_options_field=batch_config.input.provider_options_field,
            sync_remedy=f"`{_start_command(project_config.project.name, batch_recipe)}`",
            used_recipes=recipe_breakdown,
        )
    run_name = run_service.free_run_name(
        project_root, previewed_name or f"{resolved_recipe}-production-{utc_timestamp()}"
    )
    return ProductionRunPlan(
        project_root=project_root,
        project_name=project_config.project.name,
        source_file=project_config.project.source_file,
        recipe_name=resolved_recipe,
        run_name=run_name,
        label=_normalize_run_label(label),
        row_count=row_count,
        structured_output=recipe_config.schema_config.structured_output,
        schema_mode=recipe_config.schema_config.schema_mode,
        artifact_destination=project_root / "runs",
        resolution_message=resolution_message,
        recipe_field=project_config.project.recipe_field,
        job_limit=job_limit,
        invocation_job_count=len(sending.rows),
        recipe_breakdown=recipe_breakdown,
        recipes=[
            ProductionRecipePlan(
                recipe_name=name,
                generation=generations[name],
                structured_output=config.schema_config.structured_output,
                schema_mode=config.schema_config.schema_mode,
                attachment_path_fields=list(config.input.attachment_path_fields),
                attachment_forecast=attachment_forecasts[name],
                provider_options_field=config.input.provider_options_field,
                credential_configured=is_credential_configured(
                    config.generation, env_path=project_root / ".env"
                ),
                credential_source=credential_source(
                    config.generation, env_path=project_root / ".env"
                ),
                prompt_mode=config.prompt.mode,
                selected_fields=recipe_prompt_fields(project_root, config),
                prompt_roles=recipe_prompt_roles(project_root, config),
                **live_recipe_request_preview(
                    project_root, config,
                    rows=sending.going_to(name),
                    batch=batch_requested,
                ),
            )
            for name in shown_names
            for config in [recipe_configs[name]]
        ],
        generations={name: generations[name] for name in shown_names},
        attachment_forecasts=attachment_forecasts,
        unsendable_rows=sending.unsendable,
        missing_keys_outside_send=_missing_keys(
            generations, shown_names, env_path=project_root / ".env"
        ),
        checked_generations=generations,
        log_path=resolve_run_log_path(project_root / "runs" / run_name),
        batch_requested=batch_requested,
        batch_eligible=batch_eligible,
    )


def _missing_keys(
    generations: Mapping[str, RecipeGenerationConfig],
    shown_names: Collection[str],
    *,
    env_path: Path,
) -> dict[str, str]:
    """Recipes a preview does not show whose key was not found, with the key's variable."""

    return {
        name: generation.api_key_env or "key"
        for name, generation in generations.items()
        if name not in shown_names
        and not is_credential_configured(generation, env_path=env_path)
    }


def _recipe_row_breakdown(
    resolution: run_service.RowRecipeResolution, *, default_recipe: str, row_count: int
) -> list[RecipeRowBreakdown]:
    """Attribute the first `row_count` rows to recipes, separating named from blank."""

    if resolution.recipe_field is None:
        return []
    named_counts: dict[str, int] = {}
    blank_rows = 0
    for index in range(row_count):
        cell = resolution.cells[index]
        if cell is None:
            blank_rows += 1
        else:
            named_counts[cell] = named_counts.get(cell, 0) + 1
    names = sorted(named_counts)
    if default_recipe in named_counts:
        names.remove(default_recipe)
        names.insert(0, default_recipe)
    breakdown = []
    for name in names:
        count = named_counts[name]
        # Blank cells resolve to the default recipe. Merge those rows with an
        # explicitly named default instead of showing two entries for one
        # resolved recipe.
        total_rows = count + blank_rows if name == default_recipe else count
        breakdown.append(
            RecipeRowBreakdown(
                recipe_name=name,
                total_rows=total_rows,
                named_rows=count,
                is_known=name not in resolution.unknown,
            )
        )
    if (blank_rows and default_recipe not in named_counts) or not breakdown:
        breakdown.insert(
            0,
            RecipeRowBreakdown(
                recipe_name=default_recipe,
                total_rows=blank_rows,
                named_rows=0,
                is_known=True,
            ),
        )
    return breakdown


def execute_project_run(
    plan: ProductionRunPlan,
    *,
    progress_callback: ProgressCallback | None = None,
    created_run_root: Path | None = None,
) -> Path:
    """Create and execute a production run for an existing project."""

    _preflight_project_run_recipes(plan)
    run_root = created_run_root or run_service.create_run(
        run_service.RunCreateRequest(
            project_root=plan.project_root,
            recipe_name=plan.recipe_name,
            run_type="production",
            run_name=plan.run_name,
            sample_set_name=None,
            label=plan.label,
            approval=plan.approval,
            execution_mode="batch" if plan.batch_requested else "sync",
            still_approved=_project_still_approved(plan),
        )
    )
    connector = _prepare_run_execution(
        run_root,
        env_path=plan.project_root / ".env",
    )
    if plan.job_limit is not None:
        job_ids = [manifest.job_id for manifest in load_job_manifests(RunPaths.for_root(run_root))][
            : plan.invocation_job_count
        ]
    else:
        job_ids = None
    execute_run(
        run_root,
        connector,
        job_ids=job_ids,
        approval=plan.approval,
        held_back=plans.held_back(plan),
        progress_callback=progress_callback,
    )
    return run_root


def _project_still_approved(plan: ProductionRunPlan) -> Callable[[Path], None] | None:
    return plans.still_approved(
        plan.approval,
        lambda root, arguments: run_service.canonical_creation_intent(
            root, recipe_name=plan.recipe_name, invocation=arguments
        ),
    )


def _preflight_project_run_recipes(plan: ProductionRunPlan) -> None:
    """Preflight every recipe the run's rows resolve to, before any spend."""

    project_paths = ProjectPaths.for_root(plan.project_root)
    row_count = count_csv_rows(project_paths.source_csv)
    resolution = run_service.resolve_row_recipes(
        plan.project_root,
        default_recipe=plan.recipe_name,
        selected_row_indices=list(range(row_count)),
        run_type="production",
    )
    headers = read_csv_headers(project_paths.source_csv)
    for recipe_name in resolution.known or [plan.recipe_name]:
        recipe_config = load_recipe_config(plan.project_root, recipe_name)
        # The input-field check is per recipe, so a multi-recipe run hears about every
        # applicable recipe before the first one spends.
        validate_recipe_provider_options(
            generation=recipe_config.generation,
            structured_output=recipe_config.schema_config.structured_output,
            schema_mode=recipe_config.schema_config.schema_mode,
            provider_options_field=recipe_config.input.provider_options_field,
            headers=headers,
            remedy=_new_run_remedy(plan.project_name, recipe_name),
        )
        verify_generation_preflight(
            generation=recipe_config.generation,
            env_path=plan.project_root / ".env",
            operation="start a run",
            project_name=plan.project_name,
        )


def _start_command(project: str, recipe_name: str, *options: str) -> str:
    return command("run", "start", project, "--recipe", recipe_name, *options, "--dry-run")


def _new_run_remedy(project: str, recipe_name: str) -> str:
    """How to start again once the recipe or the data is right."""

    return (
        "Fix the recipe or the source CSV, then start a new run: "
        f"`{_start_command(project, recipe_name)}`. Apply the saved preview with "
        f"`{command('run', 'apply', '--id', 'ID')}` after approval."
    )


def execute_project_batch_run(
    plan: ProductionRunPlan, *, created_run_root: Path | None = None
) -> BatchRunSubmission:
    """Create a production run and submit it as one provider batch."""

    recipe_name = _batch_recipe(plan.recipe_name, plan.recipe_breakdown)
    recipe_config = load_recipe_config(plan.project_root, recipe_name)
    ensure_batch_possible(
        recipe_config.generation,
        recipe_name=recipe_name,
        provider_options_field=recipe_config.input.provider_options_field,
        sync_remedy=f"`{_start_command(plan.project_name, recipe_name)}`",
        used_recipes=plan.recipe_breakdown,
    )
    verify_generation_preflight(
        generation=recipe_config.generation,
        env_path=plan.project_root / ".env",
        operation="start a batch run",
        project_name=plan.project_name,
    )
    run_root = created_run_root or run_service.create_run(
        run_service.RunCreateRequest(
            project_root=plan.project_root,
            recipe_name=plan.recipe_name,
            run_type="production",
            run_name=plan.run_name,
            sample_set_name=None,
            label=plan.label,
            approval=plan.approval,
            execution_mode="batch" if plan.batch_requested else "sync",
            still_approved=_project_still_approved(plan),
        )
    )
    connector_factory = _prepare_run_execution(
        run_root,
        env_path=plan.project_root / ".env",
    )
    run_manifest = RunManifest.model_validate(read_run_record(run_root))
    with _explaining_interrupted_submission(run_root):
        result = submit_batch_run(
            run_root,
            _as_batch_connector(connector_factory(run_manifest.recipe_name)),
            held_back=plans.held_back(plan),
            approval=plan.approval,
        )
    return BatchRunSubmission(
        run_root=run_root,
        run_name=run_root.name,
        manifest=result.manifest,
        failed_request_job_ids=result.failed_request_job_ids,
    )


@contextmanager
def _explaining_interrupted_submission(run_root: Path):
    """Turn Ctrl-C into what it left behind: a batch may already exist at the provider."""
    try:
        yield
    except KeyboardInterrupt:
        manifest = load_batch_manifest(RunPaths.for_root(run_root))
        project = run_root.parents[1].name
        if manifest is None or manifest.state in {"preparing", "prepared"}:
            message = (
                "Stopped before the batch was created. Nothing is running at the provider, and "
                "the run can continue from here."
            )
        else:
            message = (
                "Stopped while the batch was being submitted. It may exist at the provider, "
                "carry on running and be billed; GenMaster cannot cancel it. "
                f"Its name there is {manifest.display_name}."
            )
        raise AppError(
            INTERRUPTED,
            message,
            details={"project": project, "run": run_root.name},
            next_steps=batch_screen_steps(project, manifest)
            if manifest is not None
            else [command("run", "resume", project, run_root.name, "--dry-run")],
        ) from None


def _as_batch_connector(connector: ProviderConnector) -> BatchProviderConnector:
    # ensure_batch_possible has already pinned the frozen config to the gemini
    # API format, whose connector implements the provider-neutral batch protocol.
    return cast("BatchProviderConnector", connector)


def reconcile_run_batch(run_root: Path, *, env_path: Path | None) -> BatchReconciliation:
    """Reconcile a run's batch once, falling back to last-known local state.

    Missing credentials and provider failures degrade to the persisted manifest so
    one-shot commands stay useful offline; malformed local state and frozen-binding
    violations still raise.
    """

    paths = RunPaths.for_root(run_root)
    manifest = load_batch_manifest(paths)
    if manifest is None:
        return BatchReconciliation(manifest=None, reconciled=False, note=None)
    if message := legacy_uncertain_message(manifest):
        raise ValueError(message)
    check_recipe_before_collecting(run_root)
    try:
        config = RecipeConfig.model_validate(
            read_yaml_file(RunPaths.for_root(run_root).config_file)
        )
        connector = _as_batch_connector(
            build_provider_connector(config.generation, env_path=env_path)
        )
        reconciled = reconcile_batch_run(run_root, connector)
    except (MissingApiKeyError, GenerationConfigError) as error:
        return BatchReconciliation(
            manifest=manifest,
            reconciled=False,
            note=str(error),
            operational_error=operational_error(
                error,
                project=run_root.parents[1].name,
                run=run_root.name,
                operation="batch_reconcile",
                batch_state=manifest.state,
            ),
        )
    except (
        ProviderTransientError,
        ProviderAmbiguousError,
        ProviderResponseError,
        ProviderPermanentError,
    ) as error:
        return BatchReconciliation(
            manifest=load_batch_manifest(paths) or manifest,
            reconciled=False,
            note=str(error),
            operational_error=(
                (load_batch_manifest(paths) or manifest).operational_error
                or operational_error(
                    error,
                    project=run_root.parents[1].name,
                    run=run_root.name,
                    operation="batch_reconcile",
                    batch_state=manifest.state,
                )
            ),
        )
    return BatchReconciliation(
        manifest=reconciled if reconciled is not None else manifest,
        reconciled=True,
        note=None,
    )


def wait_for_batch_run(
    run_root: Path,
    *,
    env_path: Path | None,
    sleep: Callable[[float], None] | None = None,
    on_event: Callable[[BatchWaitEvent], None] | None = None,
    timeout_minutes: float | None = None,
) -> BatchWaitResult:
    """Poll and reconcile one batch run until a terminal state or interruption.

    Waiting only ever reconciles: it never creates, resubmits, cancels, or
    synchronously executes anything. KeyboardInterrupt propagates with every
    observed transition already persisted.
    """

    if timeout_minutes is not None and (not math.isfinite(timeout_minutes) or timeout_minutes <= 0):
        raise ValueError("--timeout-minutes must be a finite number greater than zero.")
    deadline = time.monotonic() + timeout_minutes * 60 if timeout_minutes is not None else None
    sleep_fn = time.sleep if sleep is None else sleep

    def pause(seconds: float) -> None:
        remaining = seconds if deadline is None else max(0.0, deadline - time.monotonic())
        sleep_fn(min(seconds, remaining))

    paths = RunPaths.for_root(run_root)
    manifest = load_batch_manifest(paths)
    if manifest is None:
        return BatchWaitResult(outcome="no_batch", manifest=None, note=None)

    check_recipe_before_collecting(run_root)
    config = RecipeConfig.model_validate(read_yaml_file(RunPaths.for_root(run_root).config_file))
    try:
        connector = _as_batch_connector(
            build_provider_connector(config.generation, env_path=env_path)
        )
    except _BATCH_WAIT_PERMANENT_ERRORS as error:
        return BatchWaitResult(
            outcome="permanent_failure",
            manifest=manifest,
            note=str(error),
            operational_error=operational_error(
                error,
                project=run_root.parents[1].name,
                run=run_root.name,
                operation="batch_reconcile",
                batch_state=manifest.state,
            ),
        )

    backoff = BATCH_WAIT_POLL_SECONDS
    successful_pass = False
    unmatched_checks = 0
    while True:
        if deadline is not None and time.monotonic() >= deadline:
            return BatchWaitResult(
                outcome="timeout",
                reconciled=successful_pass,
                manifest=manifest,
                note="Wait timed out; provider ownership and the last-known state are unchanged.",
            )
        try:
            reconciled = reconcile_batch_run(run_root, connector)
            successful_pass = True
            backoff = BATCH_WAIT_POLL_SECONDS
        except _BATCH_WAIT_TRANSIENT_ERRORS as error:
            manifest = load_batch_manifest(paths) or manifest
            note = f"Provider check failed; keeping the last-known state. {error}"
            if on_event is not None and manifest is not None:
                on_event(
                    BatchWaitEvent(
                        manifest=manifest,
                        note=note,
                        operational_error=manifest.operational_error
                        or operational_error(
                            error,
                            project=run_root.parents[1].name,
                            run=run_root.name,
                            operation="batch_reconcile",
                            batch_state=manifest.state,
                        ),
                    )
                )
            pause(backoff)
            backoff = min(backoff * 2, BATCH_WAIT_BACKOFF_MAX_SECONDS)
            continue
        except _BATCH_WAIT_PERMANENT_ERRORS as error:
            return BatchWaitResult(
                outcome="permanent_failure",
                reconciled=successful_pass,
                manifest=load_batch_manifest(paths) or manifest,
                note=str(error),
                operational_error=operational_error(
                    error,
                    project=run_root.parents[1].name,
                    run=run_root.name,
                    operation="batch_reconcile",
                    batch_state=manifest.state,
                ),
            )

        if reconciled is None:
            return BatchWaitResult(
                outcome="no_batch", manifest=None, note=None, reconciled=successful_pass
            )
        manifest = reconciled
        if on_event is not None:
            on_event(BatchWaitEvent(manifest=manifest, note=None))

        if manifest.state == "collected":
            return BatchWaitResult(
                outcome="collected", manifest=manifest, note=None, reconciled=successful_pass
            )
        if manifest.state in _BATCH_WAIT_TERMINAL_FAILURE_STATES:
            return BatchWaitResult(
                outcome="terminal_failure",
                reconciled=successful_pass,
                manifest=manifest,
                note=manifest.last_error,
                operational_error=manifest.operational_error,
            )
        if manifest.state == "abandoned":
            return BatchWaitResult(
                outcome="unresolved",
                reconciled=successful_pass,
                manifest=manifest,
                note="Batch was abandoned. To see the local job results: "
                f"`{command('run', 'status', run_root.parents[1].name, run_root.name)}`",
            )
        if manifest.state in {"preparing", "prepared"}:
            return BatchWaitResult(
                outcome="unresolved",
                reconciled=successful_pass,
                manifest=manifest,
                note=(
                    "Batch submission was interrupted before the provider accepted a "
                    "batch, so waiting can never advance it."
                ),
            )
        if manifest.state == "submission_unknown" and (manifest.recovery_match_count or 0) > 1:
            return BatchWaitResult(
                outcome="unresolved",
                reconciled=successful_pass,
                manifest=manifest,
                note=manifest.last_error,
                operational_error=manifest.operational_error,
            )
        unmatched_checks = unmatched_checks + 1 if manifest.state == "submission_unknown" else 0
        if unmatched_checks >= BATCH_WAIT_UNMATCHED_CHECKS:
            return BatchWaitResult(
                outcome="unresolved",
                reconciled=successful_pass,
                manifest=manifest,
                note=f"{manifest.last_error} Checked {unmatched_checks} times.",
            )
        # Live at the provider, or not listed there yet: poll again.
        pause(BATCH_WAIT_POLL_SECONDS)


def list_production_run_roots(project_root: Path) -> list[Path]:
    """List production-run roots in sorted order."""

    return run_service.list_production_run_roots(project_root)


def list_sample_run_roots(project_root: Path) -> list[Path]:
    """List sample-run roots in sorted order."""

    return run_service.list_sample_run_roots(project_root)


def resolve_production_run_root(
    project_root: Path,
    *,
    requested_run_name: str | None,
) -> tuple[Path, str]:
    """Resolve one production run root, raising when the choice is ambiguous."""

    return run_service.resolve_production_run_root(
        project_root,
        requested_run_name=requested_run_name,
    )


def resolve_production_run_root_by_selector(
    project_root: Path,
    *,
    run_selector: str | None,
    allow_sample: bool = False,
) -> tuple[Path, str]:
    """Resolve a production run by stable run name or unique mutable label.

    With allow_sample, a sample run named exactly also resolves; only reads pass it.
    """

    if run_selector is None:
        return resolve_production_run_root(project_root, requested_run_name=None)

    project_paths = ProjectPaths.for_root(project_root)
    try:
        direct_root = project_paths.run_root(run_selector)
    except ValueError:
        # A label is operator metadata and may contain punctuation that is not
        # valid in an artifact selector. Try the label namespace separately;
        # the final name resolution still rejects unsafe artifact selectors.
        direct_root = None
    if direct_root is not None and direct_root.exists():
        if allow_sample and read_run_record(direct_root)["run_type"] == "sample":
            return direct_root, f"Using requested sample run '{run_selector}'."
        return resolve_production_run_root(
            project_root,
            requested_run_name=run_selector,
        )

    matches: list[Path] = []
    for run_root in list_production_run_roots(project_root):
        manifest = RunManifest.model_validate(read_run_record(run_root))
        if manifest.label == run_selector:
            matches.append(run_root)

    if len(matches) == 1:
        return matches[0], f"Using production run label '{run_selector}'."
    if len(matches) > 1:
        raise _AmbiguousRunLabelError(
            label=run_selector,
            run_names=[path.name for path in matches],
            project_name=project_root.name,
        )

    return resolve_production_run_root(project_root, requested_run_name=run_selector)


def update_run_label(project_root: Path, *, run_selector: str, label: str) -> RunLabelUpdate:
    """Update a production run's human label without changing artifact identity."""

    run_root, _ = resolve_production_run_root_by_selector(
        project_root,
        run_selector=run_selector,
    )
    with run_mutation_lock(run_root):
        # Serialize the operator decision with execution and later approval events.
        manifest = RunManifest.model_validate(read_run_record(run_root))
        manifest.label = _normalize_run_label(label)
        write_run_record(run_root, manifest.model_dump(mode="json"))
    return RunLabelUpdate(run_name=manifest.run_name, label=manifest.label)


def load_run_inspection_view(
    project_root: Path,
    *,
    run_name: str | None,
    job_id: str | None,
    allow_sample: bool = False,
) -> tuple[RunInspectionView | JobInspectionView, str]:
    """Load inspection data for one run or one job."""

    if allow_sample:
        run_root, resolution_message = resolve_production_run_root_by_selector(
            project_root, run_selector=run_name, allow_sample=True
        )
    else:
        run_root, resolution_message = resolve_production_run_root(
            project_root,
            requested_run_name=run_name,
        )
    if job_id is None:
        inspection = _build_run_inspection_view(load_run_inspection(run_root))
    else:
        inspection = _build_job_inspection_view(run_root, load_job_inspection(run_root, job_id))
    batch = load_batch_manifest(RunPaths.for_root(run_root))
    if batch_owns_jobs(batch):
        assert batch is not None
        inspection = replace(inspection, next_steps=batch_next_steps(project_root.name, batch))
    elif isinstance(inspection, JobInspectionView) and inspection.status.startswith("failed_"):
        target = (project_root.name, run_root.name)
        latest = next((item for item in inspection.attempts if item.is_latest), None)
        accept = (
            [command("run", "accept", *target, job_id, latest.attempt_id, "--reason", "TEXT")]
            if latest is not None and latest.selectable
            else []
        )
        resume = ("run", "resume", *target, "--job", job_id)
        inspection = replace(
            inspection,
            # A row with a response to use is settled: only a send that says so repeats it.
            next_steps=[command(*resume, "--rerun-resolved", "--dry-run")]
            if inspection.exportable
            else [
                command(*resume, "--dry-run"),
                *accept,
                command("run", "skip", *target, job_id, "--reason", "TEXT"),
            ],
        )
    manifest = RunManifest.model_validate(read_run_record(run_root))
    current = manifest.parameter_contract_version == run_service.CURRENT_PARAMETER_CONTRACT_VERSION
    reason = None
    if not current:
        reason = (
            f"Frozen parameter contract v{manifest.parameter_contract_version} cannot dispatch "
            f"under current contract v{run_service.CURRENT_PARAMETER_CONTRACT_VERSION}; "
            "create a new run from the recipe. Recorded attempt retry evidence remains historical. "
            "Inspection, export, and collection of existing paid work remain available."
        )
        steps = [_start_command(project_root.name, manifest.recipe_name)]
        if batch_owns_jobs(batch):
            # Retrieval remains valid; spending transitions do not.
            assert batch is not None
            legacy_message = legacy_uncertain_message(batch)
            retrieval = (
                [legacy_message]
                if legacy_message
                else [command("run", "batch-collect", project_root.name, run_root.name)]
            )
            steps = retrieval + steps
        elif isinstance(inspection, JobInspectionView) and inspection.status == "failed_request":
            steps.append(
                command(
                    "run", "skip", project_root.name, run_root.name, job_id, "--reason", "TEXT"
                )
            )
        inspection = replace(inspection, next_steps=steps)
    if manifest.run_type == "sample":
        # No run command changes a sample run; a new sample is its only recovery.
        unfinished = (
            inspection.status != "completed"
            if isinstance(inspection, JobInspectionView)
            else set(inspection.job_counts) != {"completed"}
        )
        resample = command(
            "sample", "run", project_root.name, "--sample-set", manifest.sample_set_name,
            "--recipe", manifest.recipe_name, "--dry-run",
        )
        inspection = replace(inspection, next_steps=[resample] if unfinished else [])
    inspection = replace(
        inspection,
        run_type=manifest.run_type,
        parameter_contract_version=manifest.parameter_contract_version,
        current_parameter_contract_version=run_service.CURRENT_PARAMETER_CONTRACT_VERSION,
        dispatch_contract_current=current,
        dispatch_contract_reason=reason,
        evidence_warning=evidence_warning(run_root),
    )
    return inspection, resolution_message


def _write_run_export(
    project_root: Path,
    *,
    run_name: str | None,
    allow_partial: bool,
    source_columns: list[str] | None,
    generated_columns: list[str] | None,
    column_order: list[str] | None,
    display_names: dict[str, str] | None,
    save_override: bool,
    format: str = "xlsx",
    answered_only: bool = False,
) -> WrittenExport:
    """Write one export workbook for a production run."""

    run_root, _ = resolve_production_run_root(project_root, requested_run_name=run_name)
    # Export never executes jobs, so no stderr sink: export diagnostics belong to
    # the run-local log file, and loguru's default stderr handler must not leak
    # them onto the console.
    with console_logging(enabled=False):
        configure_logging(run_root)
        return write_export(
            run_root,
            allow_partial=allow_partial,
            source_columns=source_columns,
            generated_columns=generated_columns,
            column_order=column_order,
            display_names=display_names,
            save_override=save_override,
            format=format,
            answered_only=answered_only,
        )


def export_status(project_root: Path, *, run_name: str | None) -> ExportReadiness:
    """Load export readiness for one production run."""

    run_root, _ = resolve_production_run_root(project_root, requested_run_name=run_name)
    return ExportReadiness.from_mapping(load_export_status(run_root))


def _build_run_inspection_view(inspection: dict[str, object]) -> RunInspectionView:
    return RunInspectionView(
        run_name=str(inspection["run_name"]),
        label=_optional_str(inspection.get("label")),
        run_type=str(inspection["run_type"]),
        recipe_name=str(inspection["recipe_name"]),
        source_file=str(inspection["source_file"]),
        sample_set_name=(
            str(inspection["sample_set_name"])
            if inspection["sample_set_name"] is not None
            else None
        ),
        log_path=_typed_path(inspection["log_path"]),
        job_counts=_typed_job_counts(inspection["job_counts"], field_name="job_counts"),
        accepted_jobs=_typed_int(inspection["accepted_jobs"]),
        required_jobs=_typed_int(inspection["required_jobs"]),
        export_ready_jobs=_typed_int(inspection["export_ready_jobs"]),
        partial=bool(inspection["partial"]),
        pending_jobs=_typed_int(inspection["pending_jobs"]),
        failed_jobs=_typed_int(inspection["failed_jobs"]),
        skipped_jobs=_typed_int(inspection["skipped_jobs"]),
        provider_owned=bool(inspection.get("provider_owned", False)),
        batch_state=_optional_str(inspection.get("batch_state")),
        approval=cast(dict[str, Any] | None, inspection.get("approval")),
        approval_history=cast(list[dict[str, Any]], inspection.get("approval_history", [])),
        execution_mode=str(inspection.get("execution_mode", "sync")),
        liveness=cast(dict[str, Any], inspection.get("liveness", {})),
        provider_report_summary=cast(
            dict[str, Any], inspection.get("provider_report_summary", {})
        ),
        notable_jobs=[
            _build_notable_job_view(item)
            for item in _typed_object_list(
                inspection["notable_jobs"],
                field_name="notable_jobs",
            )
        ],
    )


def _build_notable_job_view(item: dict[str, object]) -> NotableJobView:
    return NotableJobView(
        job_id=str(item["job_id"]),
        status=str(item["status"]),
        latest_attempt=_optional_str(item["latest_attempt"]),
        selected_attempt=_optional_str(item["selected_attempt"]),
        selected_outcome=_optional_str(item["selected_outcome"]),
        override_active=bool(item["override_active"]),
        override_reason=_optional_str(item["override_reason"]),
        operational_error=_operational_evidence(item.get("operational_error")),
        last_error=_optional_str(item["last_error"]),
    )


def _build_job_inspection_view(run_root: Path, inspection: dict[str, object]) -> JobInspectionView:
    paths = RunPaths.for_root(run_root)
    run_manifest = RunManifest.model_validate(read_run_record(paths.root))
    job_id = str(inspection["job_id"])
    manifest = next(job for job in project_job_manifests(paths) if job.job_id == job_id)
    config = job_output_config(load_run_recipe_configs(paths), run_manifest, manifest)
    source_row_data = _typed_str_mapping(
        inspection["source_row_data"], field_name="source_row_data"
    )
    attempts = [
        _build_job_attempt_view(item, structured_output=config.schema_config.structured_output)
        for item in _typed_object_list(inspection["attempts"], field_name="attempts")
    ]
    selected = next((attempt for attempt in attempts if attempt.is_selected), None)
    return JobInspectionView(
        job_id=job_id,
        source_row_index=_typed_int(inspection["source_row_index"]),
        recipe_name=job_recipe_name(manifest, run_manifest),
        status=str(inspection["status"]),
        latest_attempt=_optional_str(inspection["latest_attempt"]),
        selected_attempt=_optional_str(inspection["selected_attempt"]),
        latest_outcome=_optional_str(inspection["latest_outcome"]),
        selected_outcome=_optional_str(inspection["selected_outcome"]),
        override_active=bool(inspection["override_active"]),
        override_reason=_optional_str(inspection["override_reason"]),
        operational_error=_operational_evidence(inspection.get("operational_error")),
        last_error=_optional_str(inspection["last_error"]),
        retryable=(
            run_manifest.parameter_contract_version
            == run_service.CURRENT_PARAMETER_CONTRACT_VERSION
            and not batch_owns_jobs(load_batch_manifest(paths))
            and is_job_resume_eligible(paths, manifest, scope="unfinished")
        ),
        provider_owned=batch_owns_jobs(load_batch_manifest(paths)),
        exportable=is_job_exportable(
            manifest,
            selected_attempt_outcome=selected_attempt_outcome(paths, manifest),
            has_export_payload=selected.has_export_payload if selected is not None else False,
        ),
        source_row_data=source_row_data,
        attempts=attempts,
    )


def chosen_cells(row: Mapping[str, str], columns: Iterable[str]) -> dict[str, str]:
    """The cells of these columns, refusing a name the data does not have."""

    chosen = list(dict.fromkeys(columns))
    if unknown := [column for column in chosen if column not in row]:
        names = ", ".join(repr(column) for column in unknown)
        raise ValueError(
            f"This run's data has no column named {names}. Its columns are: {', '.join(row)}."
        )
    return {column: row[column] for column in chosen}


def _with_source_columns(
    view: JobInspectionView, columns: Iterable[str], *, run_root: Path
) -> JobInspectionView:
    """The same job without what the other columns hold, the files they name included."""

    cells = chosen_cells(view.source_row_data, columns)
    paths = RunPaths.for_root(run_root)
    run = RunManifest.model_validate(read_run_record(run_root))
    job = load_job_manifest(paths, view.job_id)
    config = job_output_config(
        load_run_recipe_configs(paths, allow_retired_api_formats=True), run, job
    )
    # An attempt records a file's path as the request read it, not as the cell spells it.
    named = {
        str(Path(cells[column].strip()).expanduser())
        for column in config.input.attachment_path_fields
        if column in cells
    }
    return replace(
        view,
        source_row_data=cells,
        attempts=[
            replace(
                attempt,
                attachments=[item for item in attempt.attachments if item.source_path in named],
            )
            for attempt in view.attempts
        ],
    )


def _operational_evidence(value: object) -> OperationalError | None:
    if not isinstance(value, dict):
        return None
    return OperationalError(**value)


def _build_job_attempt_view(item: dict[str, object], *, structured_output: bool) -> JobAttemptView:
    has_raw_response = bool(item["has_raw_response"])
    has_parsed_output = bool(item["has_parsed_output"])
    has_export_payload = has_parsed_output if structured_output else has_raw_response
    outcome = _optional_str(item["outcome"])
    return JobAttemptView(
        attempt_id=str(item["attempt_id"]),
        attempt_path=_typed_path(item["attempt_path"]),
        outcome=outcome,
        is_latest=bool(item["is_latest"]),
        is_selected=bool(item["is_selected"]),
        has_raw_response=has_raw_response,
        has_parsed_output=has_parsed_output,
        has_export_payload=has_export_payload,
        selectable=outcome == "completed"
        or (outcome == "failed_validation" and has_export_payload),
        possibly_billed=bool(item.get("possibly_billed", False)),
        recovery_projected=bool(item.get("recovery_projected", False)),
        dispatch_marker_present=bool(item.get("dispatch_marker_present", False)),
        retry_safety=str(item.get("retry_safety", "unavailable")),
        operational_error=_operational_evidence(item.get("operational_error")),
        validation_stage=_optional_str(item["validation_stage"]),
        validation_error=_optional_str(item["validation_error"]),
        extraction=cast(dict[str, Any] | None, item.get("extraction")),
        provider_report=cast(dict[str, Any] | None, item.get("provider_report")),
        provider_mismatches=[str(item) for item in cast(
            list[Any], item.get("provider_mismatches", [])
        )],
        attachments=[
            AttachmentView(
                source_path=_optional_str(entry.get("source_path")),
                display_name=_optional_str(entry.get("display_name")),
                sha256=_optional_str(entry.get("sha256")),
            )
            for entry in _typed_object_list(
                item.get("attachments") or [],
                field_name="attachments",
            )
        ],
    )


def _typed_job_counts(value: object, *, field_name: str) -> dict[str, int]:
    if not isinstance(value, dict):
        raise TypeError(f"Expected {field_name} to be a mapping.")
    return {str(status): _typed_int(count) for status, count in value.items()}


def _typed_str_mapping(value: object, *, field_name: str) -> dict[str, str]:
    if not isinstance(value, dict):
        raise TypeError(f"Expected {field_name} to be a mapping.")
    return {str(key): str(item) for key, item in value.items()}


def _typed_object_list(value: object, *, field_name: str) -> list[dict[str, object]]:
    if not isinstance(value, list):
        raise TypeError(f"Expected {field_name} to be a list.")
    items: list[dict[str, object]] = []
    for index, item in enumerate(value):
        if not isinstance(item, dict):
            raise TypeError(f"Expected {field_name}[{index}] to be a mapping.")
        items.append(item)
    return items


def _optional_str(value: object) -> str | None:
    if value is None:
        return None
    return str(value)


def _typed_int(value: object) -> int:
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        return int(value)
    raise TypeError(f"Expected an int-compatible value, got {type(value).__name__}.")


def _typed_path(value: object) -> Path:
    if isinstance(value, Path):
        return value
    if isinstance(value, str | PathLike):
        return Path(value)
    raise TypeError(f"Expected a path-compatible value, got {type(value).__name__}.")


def plan_resume_run_jobs(
    project_root: Path,
    *,
    run_name: str | None,
    job_ids: Iterable[str] | None,
    scope: ResumeScope = "unfinished",
    limit: int | None = None,
    rerun_resolved: bool = False,
    abandon_batch: bool = False,
    timeout_seconds: int | None = None,
    staying: Mapping[tuple[str, str], str] | None = None,
) -> ResumeRunPlan:
    """Build a resume forecast for one production run."""

    run_root, resolution_message = resolve_production_run_root(
        project_root,
        requested_run_name=run_name,
    )
    run_manifest = RunManifest.model_validate(read_run_record(run_root))
    paths = RunPaths.for_root(run_root)
    projected = {job.job_id: job for job in project_job_manifests(paths)}

    def projected_job(job_id: str) -> JobManifest:
        return projected[job_id] if job_id in projected else load_job_manifest(paths, job_id)

    batch = load_batch_manifest(paths)
    batch_action = None
    attestation = None
    if abandon_batch or (batch is not None and batch.state in {"preparing", "prepared"}):
        if (
            job_ids is not None
            or scope != "unfinished"
            or limit is not None
            or rerun_resolved
        ):
            raise ValueError(
                "Batch advancement uses its recorded jobs; omit job selection and replay flags."
            )
        if batch is None:
            raise ValueError("This run has no batch to abandon.")
        from genmaster.runs.execute import ResumeSelection

        if abandon_batch:
            attestation = abandonment_attestation(batch, project=project_root.name)
            batch_action = "abandon"
        else:
            batch_action = "submit"
            if timeout_seconds is not None:
                raise ValueError("A batch does not use --timeout-seconds; omit it.")
        selection = ResumeSelection(
            [
                record.job_id
                for record in batch.requests
                if projected_job(record.job_id).status not in {"completed", "skipped"}
            ]
        )
    else:
        selection = plan_resume_selection(
            run_root,
            job_ids=job_ids,
            scope=scope,
            limit=limit,

            rerun_resolved=rerun_resolved,
        )
    if batch_action in {"submit", "abandon"}:
        run_service.ensure_current_contract_version(run_manifest, project_name=project_root.name)
    target_job_ids = selection.job_ids
    snapshot = RunStorage(run_root).snapshot()
    from genmaster.runs.models import failure_reason

    possibly_billed_jobs = {
        evidence.job_id for evidence in snapshot.attempts.values()
        if evidence.projected_report()["possibly_billed"]
    }
    if batch is not None:
        # A collected row has an attempt, which says more than the batch does.
        possibly_billed_jobs |= jobs_a_batch_may_have_sent(batch) - set(batch.collected_job_ids)
    possibly_billed_count = sum(job_id in possibly_billed_jobs for job_id in target_job_ids)
    failure_reason_counts: dict[str, int] = {}
    for job_id in target_job_ids:
        job = projected_job(job_id)
        if job.status not in {"failed_request", "failed_validation"}:
            continue
        evidence = snapshot.attempts.get((job_id, job.latest_attempt or ""))
        reason = failure_reason(evidence.projected_report() if evidence else {})
        failure_reason_counts[reason] = failure_reason_counts.get(reason, 0) + 1
    replay_counts = {"completed": 0, "skipped": 0, "failed": 0}
    for job_id in target_job_ids:
        manifest = projected_job(job_id)
        category = manifest.status if manifest.status in {"completed", "skipped"} else "failed"
        if category != "failed" or manifest.status.startswith("failed"):
            replay_counts[category] += 1
    frozen_configs = _waiting(
        load_run_recipe_configs(RunPaths.for_root(run_root)), timeout_seconds
    )
    if target_job_ids or batch_action:
        for name, config in frozen_configs.items():
            load_run_output_schema(paths, config, recipe_name=name)
            if batch_action != "abandon":
                check_endpoint(config.generation)
    selected_rows = [
        (job_id, job_recipe_name(job, run_manifest), job.source_row_data)
        for job_id in target_job_ids
        for job in [projected_job(job_id)]
    ]
    sending = (
        # Its files are uploaded and its requests are written, so local files change nothing.
        RowsToSend(selected_rows, [])
        if batch_action == "submit" and batch is not None and batch.state == "prepared"
        else rows_to_send(selected_rows, frozen_configs, staying or {})
    )
    shown_configs = {
        name: config for name, config in frozen_configs.items() if name in sending.recipe_names
    }
    env_path = project_root / ".env"
    if batch_action == "submit":
        batch_config = frozen_configs[run_manifest.recipe_name]
        sync_remedy = f"`{_start_command(project_root.name, run_manifest.recipe_name)}`"
        ensure_batch_extras_supported(
            batch_config.generation.extra_body, remedy_command=sync_remedy
        )
        ensure_batch_provider_options_supported(
            provider_options_field=batch_config.input.provider_options_field,
            remedy_command=sync_remedy,
        )
    previews = {
        name: frozen_recipe_request_preview(
            run_root, config, rows=sending.going_to(name), batch=batch_action == "submit",
        )
        for name, config in shown_configs.items()
    }
    return ResumeRunPlan(
        run_root=run_root,
        run_name=run_manifest.run_name,
        recipe_name=run_manifest.recipe_name,
        resolution_message=resolution_message,
        scope=scope,
        limit=limit,
        target_job_ids=target_job_ids,
        generations={name: config.generation for name, config in shown_configs.items()},
        structured_outputs={
            name: config.schema_config.structured_output for name, config in shown_configs.items()
        },
        attachment_path_fields={
            name: list(config.input.attachment_path_fields)
            for name, config in shown_configs.items()
        },
        credential_configured={
            name: is_credential_configured(config.generation, env_path=env_path)
            for name, config in shown_configs.items()
        },
        credential_source={
            name: credential_source(config.generation, env_path=env_path)
            for name, config in shown_configs.items()
        },
        prompt_mode={name: config.prompt.mode for name, config in shown_configs.items()},
        prompt_roles={name: _frozen_prompt_roles(run_root, config)
                      for name, config in shown_configs.items()},
        selected_fields={
            name: _frozen_prompt_fields(run_root, config)
            for name, config in shown_configs.items()
        },
        provider_options_field={
            name: config.input.provider_options_field for name, config in shown_configs.items()
        },
        request_fields={name: preview["request_fields"] for name, preview in previews.items()},
        schema_warnings={name: preview["schema_warnings"] for name, preview in previews.items()},
        unsendable_rows=sending.unsendable,
        attachment_forecasts=_forecast_for(sending, shown_configs),
        checked_generations={name: config.generation for name, config in frozen_configs.items()},
        missing_keys_outside_send=(
            _missing_keys(
                {name: config.generation for name, config in frozen_configs.items()},
                shown_configs,
                env_path=env_path,
            )
            if target_job_ids
            else {}
        ),
        job_counts={
            status: sum(job.status == status for job in projected.values())
            for status in {job.status for job in projected.values()}
        },
        log_path=resolve_run_log_path(run_root),
        rerun_resolved=rerun_resolved,
        timeout_seconds=timeout_seconds,
        possibly_billed_count=possibly_billed_count,
        failure_reason_counts=failure_reason_counts,
        replay_counts=replay_counts,
        empty_target_reason=selection.empty_target_reason,
        batch_action=batch_action,
        expected_batch_state=batch.state if batch_action and batch else None,
        abandonment_attestation=attestation,
        batch_display_name=batch.display_name if batch else None,
        batch_requested=batch_action == "submit",
    )


def _execute_resume_jobs(
    plan: ResumeRunPlan,
    *,
    progress_callback: ProgressCallback | None = None,
    caller_locked: bool = False,
) -> ResumeExecution:
    def prepare_execution() -> ConnectorFor:
        project_root = plan.run_root.parent.parent
        for frozen_config in load_run_recipe_configs(RunPaths.for_root(plan.run_root)).values():
            verify_generation_preflight(
                generation=frozen_config.generation,
                env_path=project_root / ".env",
                operation="resume jobs",
                project_name=project_root.name,
            )
        return _prepare_run_execution(
            plan.run_root,
            env_path=project_root / ".env",
            timeout_seconds=plan.timeout_seconds,
        )

    if plan.batch_action in {"submit", "abandon"}:
        with nullcontext() if caller_locked else run_mutation_lock(plan.run_root):
            batch = load_batch_manifest(RunPaths.for_root(plan.run_root))
            if batch is None or batch.state != plan.expected_batch_state:
                raise ValueError("Batch state changed after planning; preview resume again.")
            if plan.batch_action in {"submit", "abandon"}:
                run_service.ensure_current_contract_version(
                    RunManifest.model_validate(read_run_record(plan.run_root)),
                    project_name=plan.run_root.parents[1].name,
                )
            config = RecipeConfig.model_validate(
                read_yaml_file(RunPaths.for_root(plan.run_root).config_file)
            )
            if plan.batch_action == "submit":
                line = _start_command(plan.run_root.parents[1].name, config.recipe.name)
                sync_remedy = f"`{line}`"
                ensure_batch_extras_supported(
                    config.generation.extra_body, remedy_command=sync_remedy
                )
                ensure_batch_provider_options_supported(
                    provider_options_field=config.input.provider_options_field,
                    remedy_command=sync_remedy,
                )
            connector = _as_batch_connector(
                build_provider_connector(
                    config.generation, env_path=plan.run_root.parents[1] / ".env"
                )
            )
            if plan.batch_action == "submit":
                with _explaining_interrupted_submission(plan.run_root):
                    _submit_batch_run(
                        plan.run_root, connector, held_back=plans.held_back(plan)
                    )
            else:
                assert plan.expected_batch_state is not None
                _abandon_batch_run(
                    plan.run_root, connector, expected_state=plan.expected_batch_state
                )
                manifest = RunManifest.model_validate(read_run_record(plan.run_root))
                manifest.execution_mode = "sync"
                write_run_record(plan.run_root, manifest.model_dump(mode="json"))
                # Keep the attested release and its synchronous dispatch atomic:
                # no competing mutation may create ownership under this old consent.
                return _resume_planned_run(
                    plan.run_root,
                    prepare_execution,
                    job_ids=plan.target_job_ids,
                    scope=plan.scope,
                    limit=plan.limit,

                    rerun_resolved=plan.rerun_resolved,
                    held_back=plans.held_back(plan),
                    progress_callback=progress_callback,
                )
        return ResumeExecution([])
    if not plan.target_job_ids:
        return ResumeExecution([], plan.empty_target_reason)

    resume = _resume_planned_run if caller_locked else resume_planned_run
    return resume(
        plan.run_root,
        prepare_execution,
        job_ids=plan.target_job_ids,
        scope=plan.scope,
        limit=plan.limit,

        rerun_resolved=plan.rerun_resolved,
        held_back=plans.held_back(plan),
        progress_callback=progress_callback,
    )


def select_run_output(
    project_root: Path,
    *,
    run_name: str | None,
    job_id: str,
    attempt_id: str,
    reason: str | None,
) -> None:
    """Select one previous attempt as the accepted output."""

    run_root, _ = resolve_production_run_root(project_root, requested_run_name=run_name)
    select_run_attempt(run_root, job_id, attempt_id, reason=reason)


def skip_run_output(
    project_root: Path,
    *,
    run_name: str | None,
    job_id: str,
    reason: str,
) -> None:
    """Skip one job in a production run."""

    run_root, _ = resolve_production_run_root(project_root, requested_run_name=run_name)
    skip_run_job(run_root, job_id, reason=reason)


def run_log_only():
    """Keep execution log lines out of the console, for a display that reports failures itself.

    Every line still reaches the run's log file.
    """

    return console_logging(enabled=False)


def _waiting(
    configs: dict[str, RecipeConfig], timeout_seconds: int | None
) -> dict[str, RecipeConfig]:
    """The run's recipes with one resume's waiting time; the frozen files stay as they are."""

    if timeout_seconds is None:
        return configs
    return {
        name: config.model_copy(
            update={
                "generation": config.generation.model_copy(
                    update={"timeout_seconds": timeout_seconds}
                )
            }
        )
        for name, config in configs.items()
    }


def _prepare_run_execution(
    run_root: Path, *, env_path: Path | None, timeout_seconds: int | None = None
) -> ConnectorFor:
    """Return a per-recipe connector factory over the run's frozen recipe configs."""

    configure_logging(run_root)
    configs = _waiting(load_run_recipe_configs(RunPaths.for_root(run_root)), timeout_seconds)
    cache: dict[str, ProviderConnector] = {}

    def connector_for(recipe_name: str) -> ProviderConnector:
        if recipe_name not in cache:
            cache[recipe_name] = build_provider_connector(
                configs[recipe_name].generation, env_path=env_path
            )
        return cache[recipe_name]

    return connector_for


def _one_shot_intent(plan: WrapperRunPlan) -> str:
    """The identity of what this plan would send, from the bytes that it holds."""

    files = plan.approved_files
    return run_service.fingerprint_intent(
        {
            "invocation": plan.creation_invocation,
            "source": files[plan.source_csv].hex(),
            "prompts": [files[path].hex() for path in plan.prompt_paths],
            "schema": files[plan.schema_path].hex() if plan.schema_path else None,
            "parameter_contract_version": run_service.CURRENT_PARAMETER_CONTRACT_VERSION,
        }
    )


def _read_again(plan: WrapperRunPlan) -> WrapperRunPlan:
    """The same plan with the user's files as they are at this moment."""

    return replace(plan, approved_files={path: path.read_bytes() for path in plan.approved_files})


def _existing_creation(plan: ProductionRunPlan | WrapperRunPlan, *, scope: str) -> Path | None:
    if plan.plan_id is None or plan.creation_intent_fingerprint is None:
        return None
    roots = (
        [plan.project_root] if scope == "project" else sorted((plan.project_root.parent).glob("*"))
    )
    return run_service.find_plan_run(
        roots,
        plan_id=plan.plan_id,
        fingerprint=plan.creation_intent_fingerprint,
    )


@snapshot_read_operation()
def plan_run_start(request: StartRunRequest) -> ProductionRunPlan:
    """Plan a production run from workspace and resource selectors only."""

    try:
        receipt = plans.lookup(request, "run.start")
        if receipt:
            return _replayed_start_plan(request, receipt)
    except ValueError as exc:
        raise _expected_app_error(exc) from exc
    project_root = _existing_workspace_project_root(request.workspace_root, request.project_name)
    inputs = project_inputs(project_root)
    before = plans.inputs_digest(*inputs)
    try:
        plan = _plan_existing_project_run(
            project_root,
            requested_recipe_name=request.recipe_name,
            label=None,
            job_limit=request.limit,
            batch_requested=request.batch,
            staying=plans.told_to_stay(request),
            previewed_name=plans.previewed(request, "run_name"),
        )
        if request.plan_id is not None:
            if request.plan_id is not None and not request.plan_id.strip():
                raise ValueError("Plan ID must not be blank.")
            invocation = plans.normalized_arguments(request)
            invocation["recipe_name"] = plan.recipe_name
            plan = replace(
                plan,
                plan_id=request.plan_id,
                creation_invocation=invocation,
                creation_intent_fingerprint=run_service.canonical_creation_intent(
                    project_root, recipe_name=plan.recipe_name, invocation=invocation
                ),
            )
            existing = _existing_creation(plan, scope="project")
            if existing:
                plan = replace(
                    plan,
                    run_name=existing.name,
                    existing_run_root=existing,
                    log_path=resolve_run_log_path(existing),
                )
        intent = run_service.canonical_creation_intent(
            project_root,
            recipe_name=plan.recipe_name,
            invocation=plans.normalized_arguments(request),
        )
        plans.refuse_changed_inputs(before, *inputs)
        return replace(
            plan, **plans.preview_fields(request, "run.start", intent)
        )
    except (ValueError, FileNotFoundError) as exc:
        raise _expected_app_error(exc) from exc


def _execute_run_start(
    plan: ProductionRunPlan,
    progress_callback: ExecutionProgressCallback | None = None,
    *,
    before_publish=None,
) -> ProductionRunResult:
    """Execute an approved production plan and assemble its terminal result."""

    callback = _execution_progress_callback("production", progress_callback)
    try:
        if plan.existing_run_root is None:
            _preflight_previewed_keys(
                plan.checked_generations,
                project_root=plan.project_root,
                operation="start a batch run" if plan.batch_requested else "start a run",
            )
        created_run_root = None
        if plan.plan_id is not None:
            creation = run_service.create_run_once(
                run_service.RunCreateRequest(
                    project_root=plan.project_root,
                    recipe_name=plan.recipe_name,
                    run_type="production",
                    run_name=plan.run_name,
                    sample_set_name=None,
                    label=plan.label,
                    approval=plan.approval,
                    execution_mode="batch" if plan.batch_requested else "sync",
                    plan_id=plan.plan_id,
                    creation_intent_fingerprint=plan.creation_intent_fingerprint,
                    creation_invocation=plan.creation_invocation,
                    still_approved=_project_still_approved(plan),
                ),
                reuse_only=plan.existing_run_root is not None,
                before_publish=before_publish,
            )
            if not creation.created:
                return replace(
                    _production_result(creation.run_root, processed_job_ids=[]), request_reused=True
                )
            created_run_root = creation.run_root
        if plan.batch_requested:
            submission = execute_project_batch_run(plan, created_run_root=created_run_root)
            processed = [request.job_id for request in submission.manifest.requests]
            processed.extend(
                job_id for job_id in submission.failed_request_job_ids if job_id not in processed
            )
            return _production_result(
                submission.run_root,
                processed_job_ids=processed,
                failed_request_job_ids=list(submission.failed_request_job_ids),
            )
        run_root = execute_project_run(
            plan, progress_callback=callback, created_run_root=created_run_root
        )
    except _EXPECTED_OPERATION_ERRORS as exc:
        raise _expected_app_error(exc, project=plan.project_name) from exc
    processed = [
        manifest.job_id
        for manifest in load_job_manifests(RunPaths.for_root(run_root))
        if manifest.status != "pending"
    ]
    return _production_result(run_root, processed_job_ids=processed)


@snapshot_read_operation()
def plan_one_shot(request: OneShotRunRequest) -> WrapperRunPlan:
    """Validate a one-shot request and plan artifact locations without writing."""

    try:
        receipt = plans.lookup(request, "run.one-shot")
        if receipt:
            return _replayed_one_shot_plan(request, receipt)
        if request.limit is not None and request.limit < 1:
            raise ValueError("Limit must be >= 1.")
        if request.batch and request.limit is not None:
            raise ValueError("Batch runs do not support --limit; run synchronously for a pilot.")
        definition = request.definition
        refuse_lookalike_workspace(request.workspace_root)
        inputs = [request.data_path, *definition.prompt_paths, definition.schema_path]
        before = plans.inputs_digest(*inputs)
        staying = plans.told_to_stay(request)
        table = _previewed_table(request)
        config = admit_recipe(
            definition,
            request.recipe_name,
            table.headers,
            provider_options_remedy=(
                "This one-shot command builds its recipe from these flags, so drop "
                "--provider-options-field to run without per-row extra settings."
            ),
        )
        generation = resolve_generation_endpoint(config.generation)
        roles = definition_prompt_roles(definition)
        rows = table.rows
        run_service.ensure_source_has_rows(request.data_path, len(rows))
        selected_rows = rows[: request.limit]
        schema = (
            load_and_validate_schema(definition.schema_path)
            if definition.structured_output and definition.schema_path
            else None
        )
        check_answer_columns(
            answer_columns(schema),
            ProjectExportConfig(),
            headers=table.headers,
            project=None,
        )
    except (ValueError, FileNotFoundError) as exc:
        raise _expected_app_error(exc) from exc
    name_suffix = _name_timestamp()
    try:
        project_root = _free_project_root(
            request.workspace_root,
            plans.previewed(request, "project_name") or f"project-{name_suffix}",
        )
        run_name = run_service.free_run_name(
            project_root,
            plans.previewed(request, "run_name")
            or f"{request.recipe_name}-production-{name_suffix}",
        )
    except ValueError as exc:
        raise _expected_app_error(exc) from exc
    batch_eligible = generation.api_format == "gemini" and generation.media_resolution is None
    if request.batch:
        try:
            ensure_batch_possible(
                generation,
                recipe_name=request.recipe_name,
                provider_options_field=definition.provider_options_field,
                sync_remedy="omit --batch and preview this one-shot again",
            )
        except ValueError as exc:
            raise _expected_app_error(exc) from exc
    sending = rows_to_send(
        (
            (f"{number:04d}", request.recipe_name, row)
            for number, row in enumerate(selected_rows, start=1)
        ),
        {request.recipe_name: config},
        staying,
    )
    going = sending.going_to(request.recipe_name)
    plan = WrapperRunPlan(
        project_root=project_root,
        project_name=project_root.name,
        source_csv=request.data_path,
        recipe_name=request.recipe_name,
        run_name=run_name,
        prompt_mode=definition.prompt_mode,
        prompt_paths=list(definition.prompt_paths),
        selected_fields=roles.sent_fields,
        prompt_roles=roles,
        structured_output=definition.structured_output,
        schema_mode=definition.schema_mode,
        schema_path=definition.schema_path,
        generation=generation,
        row_count=len(selected_rows),
        source_row_count=len(rows),
        table=table.found,
        content=table,
        approved_files={
            # The bytes that the rows came from. An Excel or semicolon file is held to its rows
            # by the table's digest.
            request.data_path: table.comma_csv or request.data_path.read_bytes(),
            **{
                path: path.read_bytes()
                for path in [*definition.prompt_paths, definition.schema_path]
                if path is not None
            },
        },
        unsendable_rows=sending.unsendable,
        definition=definition,
        limit=request.limit,
        artifact_destination=project_root / "runs",
        attachment_path_fields=list(definition.attachment_path_fields),
        attachment_forecast=_attachment_forecast(going, definition.attachment_path_fields),
        provider_options_field=definition.provider_options_field,
        **recipe_request_preview(
            config, schema, rows=going, batch=request.batch,
            schema_filename=definition.schema_path.name if definition.schema_path else None,
        ),
        credential_configured=is_credential_configured(generation, env_path=project_root / ".env"),
        credential_source=credential_source(generation, env_path=project_root / ".env"),
        log_path=resolve_run_log_path(project_root / "runs" / run_name),
        batch_requested=request.batch,
        batch_eligible=batch_eligible,
        creation_invocation=plans.normalized_arguments(request),
    )

    if request.plan_id is not None:
        if request.plan_id is not None and not request.plan_id.strip():
            raise AppError(INVALID_REQUEST, "Plan ID must not be blank.")
        plan = replace(
            plan,
            plan_id=request.plan_id,
        )
        plan = replace(plan, creation_intent_fingerprint=_one_shot_intent(plan))
        try:
            existing = _existing_creation(plan, scope="workspace")
        except ValueError as exc:
            raise _expected_app_error(exc) from exc
        if existing:
            plan = replace(
                plan,
                existing_run_root=existing,
                run_name=existing.name,
                project_root=existing.parents[1],
                project_name=existing.parents[1].name,
                artifact_destination=existing.parent,
                log_path=resolve_run_log_path(existing),
            )
    try:
        intent_plan = replace(plan, creation_invocation=plans.normalized_arguments(request))
        intent = _one_shot_intent(intent_plan)
        plans.refuse_changed_inputs(before, *inputs)
        return replace(
            plan,
            **plans.preview_fields(request, "run.one-shot", intent),
        )
    except ValueError as exc:
        raise _expected_app_error(exc) from exc


def _previewed_table(request: OneShotRunRequest) -> TableContent:
    """The one-shot's table, read as the preview being applied read it."""

    if request.plan_id is None:
        return open_table(request.data_path, request.sheet)
    shown = plans.previewed(request, "table")
    if shown is None:
        # Saved by 0.5.0, which read every file as comma separated and showed its rows that way.
        table = read_comma_table(request.data_path)
        same = len(table.rows) == plans.previewed(request, "source_row_count")
    else:
        table = open_table(request.data_path, request.sheet)
        same = table.found.digest == shown.get("digest")
    if not same:
        raise ValueError(
            "The data is not read as it was when this was previewed; preview again with --dry-run."
        )
    return table


def _free_project_root(workspace_root: Path, wanted: str) -> Path:
    """A folder for a new project of this name, with a number after it when it is taken."""

    root, counter = _project_root(workspace_root, wanted), 2
    while root.exists() or root.is_symlink():  # A link to nothing takes the name too.
        root, counter = _project_root(workspace_root, f"{wanted}-{counter}"), counter + 1
    return root


def _reserve_project(plan: WrapperRunPlan) -> WrapperRunPlan:
    """Make the one-shot's project folder, which settles its name before anything records it.

    A folder that is already there is somebody's, even when it is empty: this takes the next name.
    """

    verify_generation_preflight(
        generation=plan.generation,
        env_path=plan.project_root / ".env",
        operation="start a run",
    )
    workspace_root = plan.project_root.parent.parent
    plan.project_root.parent.mkdir(parents=True, exist_ok=True)
    while True:
        root = _free_project_root(workspace_root, plan.project_name)
        try:
            root.mkdir()
        except FileExistsError:
            continue
        return replace(
            plan,
            project_root=root,
            project_name=root.name,
            artifact_destination=root / "runs",
            log_path=resolve_run_log_path(root / "runs" / plan.run_name),
        )


def _materialize_one_shot(plan: WrapperRunPlan) -> Path:
    """Make the project and its run out of sight, from the approved bytes, and publish both at once.

    Until then no other command can find the project, so nobody can change it, and a failure
    deletes nothing but this.
    """

    assert plan.definition is not None
    workspace_root = plan.project_root.parent.parent
    try:
        # In a folder that the workspace's .gitignore covers, for what a crash would leave.
        ensure_workspace_gitignore(plan.project_root)
        ignored = workspace_root / "plans"
        ignored.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".genmaster-one-shot-", dir=ignored) as made:
            private = Path(made)
            files = {}
            for number, (path, content) in enumerate(plan.approved_files.items()):
                files[path] = private / str(number) / path.name
                files[path].parent.mkdir()
                files[path].write_bytes(content)
            definition = replace(
                plan.definition,
                prompt_paths=[files[path] for path in plan.definition.prompt_paths],
                schema_path=files.get(plan.definition.schema_path)
                if plan.definition.schema_path
                else None,
            )
            create_source_project(
                CreateSourceProjectRequest(
                    workspace_root=private,
                    project_name=plan.project_name,
                    data_path=plan.source_csv,
                    content=plan.content,
                )
            )
            create_recipe(CreateRecipeRequest(
                workspace_root=private, project_name=plan.project_name,
                recipe_name=plan.recipe_name, definition=definition,
            ))
            update_source_project(
                UpdateSourceProjectRequest(
                    workspace_root=private,
                    project_name=plan.project_name,
                    default_recipe=plan.recipe_name,
                )
            )
            run_service.create_run(
                run_service.RunCreateRequest(
                    project_root=private / "projects" / plan.project_name,
                    recipe_name=plan.recipe_name,
                    run_type="production",
                    run_name=plan.run_name,
                    sample_set_name=None,
                    approval=plan.approval,
                    execution_mode="batch" if plan.batch_requested else "sync",
                    plan_id=plan.plan_id,
                    creation_intent_fingerprint=plan.creation_intent_fingerprint,
                    # The run is made from what was approved; a change to the user's own files
                    # still stops it, as it does for every other run.
                    still_approved=plans.still_approved(
                        plan.approval,
                        lambda _, arguments: _one_shot_intent(
                            replace(_read_again(plan), creation_invocation=arguments)
                        ),
                    ),
                )
            )
            try:
                # Takes the place of the reserved folder, which has to be empty still.
                os.rename(private / "projects" / plan.project_name, plan.project_root)
            except OSError as exc:
                raise ValueError(
                    f"Another command put something in {plan.project_root} while this project was "
                    "being made, so nothing was sent. Preview again with --dry-run."
                ) from exc
    except BaseException:
        with suppress(OSError):
            plan.project_root.rmdir()  # Only while it is empty.
        raise
    return plan.project_root / "runs" / plan.run_name


def _execute_one_shot(
    plan: WrapperRunPlan,
    progress_callback: ExecutionProgressCallback | None = None,
    *,
    before_publish=None,
) -> WrapperRunResult:
    """Materialize and execute an approved one-shot plan."""

    if plan.batch_requested:
        ensure_batch_possible(
            plan.generation,
            recipe_name=plan.recipe_name,
            provider_options_field=plan.provider_options_field,
            sync_remedy="omit --batch and preview this one-shot again",
        )
    callback = _execution_progress_callback("one-shot", progress_callback)
    try:
        if plan.plan_id is not None:
            with local_mutation_lock(plan.project_root.parent.parent / ".genmaster.lock"):
                if _one_shot_intent(_read_again(plan)) != plan.creation_intent_fingerprint:
                    raise ValueError(
                        "Creation intent changed after planning; preview the current "
                        "inputs before starting."
                    )
                existing = _existing_creation(plan, scope="workspace")
                if existing:
                    if before_publish:
                        before_publish(existing)
                    return WrapperRunResult(
                        project_name=existing.parents[1].name,
                        project_root=existing.parents[1],
                        run=replace(
                            _production_result(existing, processed_job_ids=[]), request_reused=True
                        ),
                    )
                if plan.existing_run_root is not None:
                    raise ValueError(
                        "The previously matched keyed run no longer exists. "
                        "Preview a new creation with --dry-run and apply it after approval."
                    )
                plan = _reserve_project(plan)
                try:
                    if before_publish:
                        before_publish(plan.project_root / "runs" / plan.run_name)
                except BaseException:
                    plan.project_root.rmdir()
                    raise
                run_root = _materialize_one_shot(plan)
        else:
            plan = _reserve_project(plan)
            run_root = _materialize_one_shot(plan)
        connector = _prepare_run_execution(run_root, env_path=plan.project_root / ".env")
        if plan.batch_requested:
            manifest = RunManifest.model_validate(read_run_record(run_root))
            with _explaining_interrupted_submission(run_root):
                submission = submit_batch_run(
                    run_root,
                    _as_batch_connector(connector(manifest.recipe_name)),
                    held_back=plans.held_back(plan),
                    approval=plan.approval,
                )
            processed = [request.job_id for request in submission.manifest.requests]
            processed.extend(
                job_id for job_id in submission.failed_request_job_ids if job_id not in processed
            )
            failed_request_job_ids = list(submission.failed_request_job_ids)
        else:
            job_ids = [job.job_id for job in load_job_manifests(RunPaths.for_root(run_root))][
                : plan.limit
            ]
            execute_run(
                run_root,
                connector,
                job_ids=job_ids,
                held_back=plans.held_back(plan),
                approval=plan.approval,
                progress_callback=callback,
            )
            processed = [
                job.job_id
                for job in load_job_manifests(RunPaths.for_root(run_root))
                if job.status != "pending"
            ]
            failed_request_job_ids = []
    except _EXPECTED_OPERATION_ERRORS as exc:
        raise _expected_app_error(exc, project=plan.project_name) from exc
    return WrapperRunResult(
        project_name=plan.project_name,
        project_root=plan.project_root,
        run=_production_result(
            run_root,
            processed_job_ids=processed,
            failed_request_job_ids=failed_request_job_ids,
        ),
    )


def list_runs(workspace_root: Path, project: str) -> list[RunSummary]:
    """List all production runs without exposing project-root resolution."""

    project_root = _existing_workspace_project_root(workspace_root, project)
    return [_run_summary(run_root) for run_root in list_production_run_roots(project_root)]


def count_sample_runs(workspace_root: Path, project: str) -> int:
    """How many sample runs a project has; the run list leaves them out."""

    return len(list_sample_run_roots(_existing_workspace_project_root(workspace_root, project)))


@snapshot_read_operation()
def show_run_status(request: RunRequest) -> RunStatusResult:
    """Show projected local state without provider contact or recovery writes."""
    _, run_root, message, reconciliation = _resolve_run(request, allow_sample=True)
    summary, readiness = _run_summary_and_readiness(run_root)
    return RunStatusResult(
        summary=summary,
        export_status=readiness,
        resolution_message=message,
        reconciliation=reconciliation,
    )


def collect_run_batch(
    request: RunRequest,
    wait_callback: Callable[[BatchWaitEvent], None] | None = None,
    timeout_minutes: float | None = None,
) -> RunStatusResult:
    """Retrieve existing batch work without dispatching provider requests."""

    if timeout_minutes is not None and (
        wait_callback is None or not math.isfinite(timeout_minutes) or timeout_minutes <= 0
    ):
        raise AppError(
            INVALID_REQUEST,
            "--timeout-minutes requires --wait and a finite number greater than zero.",
        )
    project_root, run_root, message, reconciliation = _resolve_run(request)
    if reconciliation.manifest is None:
        raise AppError(
            INVALID_REQUEST,
            "This run has no batch to collect. Synchronous results are stored as they arrive; "
            f"use `{command('run', 'status', request.project_name, run_root.name)}`.",
        )
    if legacy_message := legacy_uncertain_message(reconciliation.manifest):
        raise AppError(INVALID_REQUEST, legacy_message)
    if wait_callback is None:
        try:
            reconciliation = reconcile_run_batch(run_root, env_path=project_root / ".env")
        except ValueError as exc:
            raise _expected_app_error(exc) from exc
    wait_result: BatchWaitResult | None = None
    if wait_callback is not None and reconciliation.manifest is not None:
        try:
            wait_result = wait_for_batch_run(
                run_root,
                env_path=project_root / ".env",
                on_event=wait_callback,
                timeout_minutes=timeout_minutes,
            )
        except ValueError as exc:
            raise _expected_app_error(exc) from exc
        reconciliation = BatchReconciliation(
            manifest=wait_result.manifest,
            reconciled=wait_result.reconciled,
            note=wait_result.note,
            operational_error=wait_result.operational_error,
        )
    summary, readiness = _run_summary_and_readiness(run_root)
    return RunStatusResult(
        summary=summary,
        export_status=readiness,
        resolution_message=message,
        reconciliation=reconciliation,
        wait_result=wait_result,
    )


@snapshot_read_operation()
def inspect_run(request: InspectRunRequest) -> RunInspectionResult:
    """Inspect projected local state without provider contact or mutation."""

    project_root, run_root, message, reconciliation = _resolve_run(request, allow_sample=True)
    try:
        inspection, _ = load_run_inspection_view(
            project_root,
            run_name=run_root.name,
            job_id=request.job_id,
            allow_sample=True,
        )
        if request.source_columns is not None:
            if not isinstance(inspection, JobInspectionView):
                raise ValueError("--source-column needs --answers or --job, which show your data.")
            inspection = _with_source_columns(
                inspection, request.source_columns, run_root=run_root
            )
    except ValueError as exc:
        raise _expected_app_error(exc) from exc
    return RunInspectionResult(
        project_name=request.project_name,
        run_name=run_root.name,
        inspection=inspection,
        resolution_message=message,
        reconciliation=reconciliation,
    )


@snapshot_read_operation()
def plan_resume(request: ResumeRunRequest) -> ResumeRunPlan:
    """Build a resume plan from local artifacts only."""

    try:
        receipt = plans.lookup(request, "run.resume")
        if receipt:
            return _replayed_resume_plan(request, receipt)
        project_root, run_root, _, _ = _resolve_run(request)
        plan = plan_resume_run_jobs(
            project_root,
            run_name=run_root.name,
            job_ids=request.job_ids,
            scope=request.scope,
            limit=request.limit,
            rerun_resolved=request.rerun_resolved,
            abandon_batch=request.abandon_batch,
            timeout_seconds=request.timeout_seconds,
            staying=plans.told_to_stay(request),
        )
        return replace(
            plan, **plans.preview_fields(request, "run.resume", _resume_intent(plan))
        )
    except ValueError as exc:
        raise _expected_app_error(exc) from exc


def _execute_resume(
    plan: ResumeRunPlan,
    progress_callback: ExecutionProgressCallback | None = None,
    *,
    caller_locked: bool = False,
) -> ResumeRunResult:
    callback = _execution_progress_callback("resume", progress_callback)
    try:
        if caller_locked:
            outcome = _execute_resume_jobs(plan, progress_callback=callback, caller_locked=True)
        else:
            outcome = _execute_resume_jobs(plan, progress_callback=callback)
        processed = outcome.processed_job_ids
    except _EXPECTED_OPERATION_ERRORS as exc:
        raise _expected_app_error(
            exc,
            project=plan.run_root.parents[1].name,
            run=plan.run_root.name,
            operation=(
                "batch_submit"
                if plan.batch_action == "submit"
                else "batch_reconcile"
                if plan.batch_action
                else "sync_generate"
            ),
        ) from exc
    result = _production_result(plan.run_root, processed_job_ids=processed)
    return ResumeRunResult(
        project_name=plan.run_root.parents[1].name,
        run_name=result.run_name,
        processed_job_ids=processed,
        executed=bool(processed) or plan.batch_action == "submit",
        batch_action=plan.batch_action,
        operational_error=result.batch.operational_error if result.batch else None,
        empty_target_reason=outcome.empty_target_reason,
        execution_stop=result.execution_stop,
        answered_failures=result.answered_failures,
        job_counts=result.job_counts,
        run_state=result.run_state,
        next_action=result.next_action,
        run_path=result.run_path,
        log_path=result.log_path,
    )


def accept_attempt(request: AcceptAttemptRequest) -> AcceptAttemptResult:
    project_root, run_root, _, _ = _resolve_run(request)
    try:
        select_run_output(
            project_root,
            run_name=run_root.name,
            job_id=request.job_id,
            attempt_id=request.attempt_id,
            reason=request.reason,
        )
    except ValueError as exc:
        raise _expected_app_error(exc) from exc
    summary = _run_summary(run_root)
    return AcceptAttemptResult(
        project_name=request.project_name,
        run_name=run_root.name,
        job_id=request.job_id,
        attempt_id=request.attempt_id,
        reason=request.reason,
        run_state=summary.run_state,
        next_action=summary.next_action,
    )


def skip_job(request: SkipJobRequest) -> SkipJobResult:
    project_root, run_root, _, _ = _resolve_run(request)
    try:
        skip_run_output(
            project_root,
            run_name=run_root.name,
            job_id=request.job_id,
            reason=request.reason,
        )
    except ValueError as exc:
        raise _expected_app_error(exc) from exc
    summary = _run_summary(run_root)
    skipped, _ = load_run_inspection_view(
        project_root, run_name=run_root.name, job_id=request.job_id
    )
    assert isinstance(skipped, JobInspectionView)
    answers = [attempt.attempt_id for attempt in skipped.attempts if attempt.selectable]
    chosen = skipped.selected_attempt if skipped.selected_attempt in answers else None
    return SkipJobResult(
        project_name=request.project_name,
        run_name=run_root.name,
        job_id=request.job_id,
        reason=request.reason,
        run_state=summary.run_state,
        next_action=summary.next_action,
        undo_command=(
            command(
                "run", "accept", request.project_name, run_root.name, request.job_id,
                chosen or answers[-1], "--reason", "TEXT",
            )
            if answers
            else None
        ),
    )


def read_display_names(request: RunRequest, values: Iterable[str]) -> dict[str, str]:
    """Read COLUMN=NAME values against the columns this run can export."""

    _, run_root, _, _ = _resolve_run(request)
    try:
        columns = [
            *run_source_headers(run_root),
            *list_available_generated_columns(run_root),
            status_column_name(run_root),
        ]
    except ValueError as exc:
        raise _expected_app_error(exc) from exc
    return split_display_names(values, columns)


def _export_options(request: ExportRunRequest) -> list[str]:
    """The options that asked for this file, so that a suggested export writes the same one."""

    options = ["--format", request.format] if request.format != "xlsx" else []
    options += ["--answered-only"] if request.answered_only else []
    for option, values in (
        ("--source-column", request.source_columns),
        ("--generated-column", request.generated_columns),
        ("--column-order", request.column_order),
        ("--display-name", [f"{old}={new}" for old, new in (request.display_names or {}).items()]),
    ):
        options += [word for value in values or [] for word in (option, value)]
    return [*options, "--save-override"] if request.save_override else options


def export_run(request: ExportRunRequest) -> ExportResult:
    """Export local results and return readiness as successful data."""

    project_root, run_root, _, _ = _resolve_run(request)
    try:
        from genmaster.runs.execute import _ensure_batch_mutation_allowed

        _ensure_batch_mutation_allowed(RunPaths.for_root(run_root))
        written = _write_run_export(
            project_root,
            run_name=run_root.name,
            allow_partial=request.allow_partial,
            source_columns=request.source_columns,
            generated_columns=request.generated_columns,
            column_order=request.column_order,
            display_names=request.display_names,
            save_override=request.save_override,
            format=request.format,
            answered_only=request.answered_only,
        )
    except PartialExportRequiredError as exc:
        raise AppError(
            PARTIAL_EXPORT_REQUIRED,
            str(exc),
            details={
                "project": request.project_name,
                "run": run_root.name,
                "pending_jobs": exc.pending_jobs,
                "failed_jobs": exc.failed_jobs,
                "skipped_jobs": exc.skipped_jobs,
                "required_jobs": exc.required_jobs,
                "export_ready_jobs": exc.export_ready_jobs,
            },
            next_steps=[
                command(
                    "run", "export", request.project_name, run_root.name, "--allow-partial",
                    *_export_options(request),
                )
            ],
        ) from exc
    except ValueError as exc:
        raise _expected_app_error(exc) from exc
    summary = _run_summary(run_root)
    readiness = ExportReadiness.from_mapping(load_export_status(run_root))
    return ExportResult(
        project_name=request.project_name,
        run_name=run_root.name,
        export_path=written.path,
        partial=readiness.partial,
        job_counts=summary.job_counts,
        run_state=summary.run_state,
        next_action=summary.next_action,
        rows_written=written.rows_written,
        rows_without_response=sum(written.without_response.values()),
        without_response_by_status=written.without_response,
        rows_by_status=written.by_status,
        status_column=written.status_column,
        earlier_answer_job_ids=readiness.earlier_answer_job_ids,
        shortened_cells=written.shortened_cells,
        cleaned_cells=written.cleaned_cells,
        formula_like_cells=written.formula_like_cells,
    )


def label_run(request: LabelRunRequest) -> RunSummary:
    project_root, run_root, _, _ = _resolve_run(request)
    try:
        update_run_label(project_root, run_selector=run_root.name, label=request.label)
    except ValueError as exc:
        raise _expected_app_error(exc) from exc
    return _run_summary(run_root)


def _resolve_run(
    request: RunRequest,
    *,
    allow_sample: bool = False,
) -> tuple[Path, Path, str, BatchReconciliation]:
    project_root = _existing_workspace_project_root(request.workspace_root, request.project_name)
    try:
        run_root, message = resolve_production_run_root_by_selector(
            project_root, run_selector=request.run_selector, allow_sample=allow_sample
        )
        reconciliation = BatchReconciliation(
            manifest=load_batch_manifest(RunPaths.for_root(run_root)),
            reconciled=False,
            note=None,
        )
    except UnknownRunError as exc:
        candidates = [path.name for path in list_production_run_roots(project_root)]
        raise AppError(
            RUN_NOT_FOUND,
            str(exc),
            details={
                "project": request.project_name,
                "run": request.run_selector,
                "candidates": candidates,
                "candidate_count": len(candidates),
            },
        ) from exc
    except NoProductionRunsError as exc:
        raise AppError(
            RUN_NOT_FOUND,
            str(exc),
            details={
                "project": request.project_name,
                "run": request.run_selector,
                "candidates": [],
                "candidate_count": 0,
            },
        ) from exc
    except ValueError as exc:
        raise _expected_app_error(exc) from exc
    return project_root, run_root, message, reconciliation


def _execution_progress_callback(
    run_type: str,
    callback: ExecutionProgressCallback | None,
) -> ProgressCallback | None:
    if callback is None:
        return None

    def enrich(event: RunProgressEvent) -> None:
        callback(
            ExecutionProgressEvent(
                kind=event.kind,
                observed_at=event.observed_at or utc_now(),
                inflight_jobs=event.inflight_jobs,
                run_root=event.run_root,
                run_name=event.run_name,
                run_type=run_type,
                total_jobs=event.total_jobs,
                completed_jobs=event.completed_jobs,
                job_id=event.job_id,
                operational_error=event.operational_error,
                failure_detail=event.failure_detail,
                log_path=resolve_run_log_path(event.run_root),
                job_status=event.job_status,
            )
        )

    return enrich


def _run_summary(run_root: Path) -> RunSummary:
    return _run_summary_and_readiness(run_root)[0]


def _run_summary_and_readiness(run_root: Path) -> tuple[RunSummary, ExportReadiness]:
    """Derive counts, run state, and readiness from the same local job projection."""
    manifest = RunManifest.model_validate(read_run_record(run_root))
    jobs = jobs_as_of_now(RunPaths.for_root(run_root))
    counts: dict[str, int] = {}
    for job in jobs:
        counts[job.status] = counts.get(job.status, 0) + 1
    readiness = ExportReadiness.from_mapping(load_export_status(run_root, manifests=jobs))
    batch = load_batch_manifest(RunPaths.for_root(run_root))
    liveness = run_liveness(run_root)
    executing = is_sending_elsewhere(liveness)
    summary = RunSummary(
        project_name=run_root.parents[1].name,
        run_name=manifest.run_name,
        label=manifest.label,
        run_type=manifest.run_type,
        recipe_name=manifest.recipe_name,
        selected_row_count=manifest.selected_row_count,
        job_counts=counts,
        run_state=_run_state(
            counts, batch, failures=readiness.unresolved_failed_jobs, executing=executing
        ),
        next_action=batch_next_action(batch)
        if batch_owns_jobs(batch) and batch is not None
        else "wait"
        if executing
        # No run command changes a sample run, so none is next.
        else None
        if manifest.run_type == "sample"
        else recommend_next_run_action(readiness),
        run_path=run_root,
        log_path=resolve_run_log_path(run_root),
        batch_state=batch.state if batch is not None else None,
        answered_failures=readiness.failed_jobs - readiness.unresolved_failed_jobs,
        execution_mode=manifest.execution_mode
        or ("batch" if batch is not None and batch.state != "abandoned" else "sync"),
        liveness=liveness,
        approval=manifest.approval,
        approval_history=manifest.approval_history,
        evidence_warning=evidence_warning(run_root),
        provider_report_summary=provider_report_summary(RunStorage(run_root).snapshot()),
    )
    return summary, readiness


def evidence_warning(run_root: Path) -> str | None:
    """Explain an unacknowledged final event line that a read excluded."""
    torn = RunStorage(run_root).snapshot().torn_tail_bytes
    if not torn:
        return None
    return (
        f"events.jsonl ends with an incomplete or malformed {torn}-byte final line. "
        "It is not part of this run's state. The next command that changes this run "
        "removes it and keeps a copy beside the log."
    )


def _production_result(
    run_root: Path,
    *,
    processed_job_ids: list[str],
    failed_request_job_ids: list[str] | None = None,
) -> ProductionRunResult:
    summary = _run_summary(run_root)
    batch_manifest = load_batch_manifest(RunPaths.for_root(run_root))
    failed_ids = list(failed_request_job_ids or [])
    batch = (
        BatchResultView(
            state=batch_manifest.state,
            provider_name=batch_manifest.provider_name,
            provider_state=batch_manifest.provider_state,
            model=batch_manifest.model,
            submitted_job_count=(
                0 if batch_manifest.state == "submission_failed" else len(batch_manifest.requests)
            ),
            failed_request_job_ids=failed_ids,
            last_error=batch_manifest.last_error,
            operational_error=batch_manifest.operational_error,
            uncertain=batch_manifest.state in {"submitting", "submission_unknown"},
            display_name=batch_manifest.display_name,
        )
        if batch_manifest is not None
        else None
    )
    return ProductionRunResult(
        project_name=summary.project_name,
        run_name=summary.run_name,
        run_path=run_root,
        log_path=summary.log_path if summary.log_path.is_file() else None,
        job_counts=summary.job_counts,
        processed_job_ids=processed_job_ids,
        run_state=summary.run_state,
        next_action=summary.next_action,
        batch_state=summary.batch_state,
        batch_uncertain=summary.batch_state in {"submitting", "submission_unknown"},
        batch=batch,
        answered_failures=summary.answered_failures,
        execution_stop=RunManifest.model_validate(read_run_record(run_root)).execution_stop,
    )


def _run_state(
    counts: dict[str, int],
    batch: BatchManifest | None,
    *,
    failures: int,
    executing: bool = False,
) -> str:
    if batch is not None and batch.state != "collected":
        return batch.state
    if executing:
        # In-flight rows carry dispatch markers until they finish; they are not failures yet.
        return "running"
    if failures > 0:
        return "needs_resolution"
    if counts.get("pending", 0) > 0:
        # Rows not yet sent and nothing failed: a pilot or a stopped run, continued by resume.
        # A run that went through a batch keeps needs_resolution: its submission comes first.
        return "incomplete" if batch is None else "needs_resolution"
    return "complete"


def _frozen_prompt_fields(root: Path, config: RecipeConfig) -> list[str]:
    return _frozen_prompt_roles(root, config).sent_fields


def _frozen_prompt_roles(root: Path, config: RecipeConfig) -> PromptRoles:
    assets = RunStorage(root).recipe_asset_dir(config.recipe.name, "prompts")
    prompt = config.prompt
    return analyze_prompt_roles(
        prompt.mode, config.input.selected_fields,
        assets / prompt.prompt_file if prompt.prompt_file else None,
        assets / prompt.system_prompt_file if prompt.system_prompt_file else None,
        assets / prompt.user_suffix_file if prompt.user_suffix_file else None,
        schema_block=config.schema_config.schema_file
        if config.schema_config.schema_mode == "schema-in-prompt" else None,
    )


_EXPECTED_OPERATION_ERRORS = (
    AppError,
    ValueError,
    MissingApiKeyError,
    GenerationConfigError,
    ProviderTransientError,
    ProviderAmbiguousError,
    ProviderResponseError,
    ProviderPermanentError,
)


def _expected_app_error(
    error: Exception,
    *,
    project: str | None = None,
    run: str | None = None,
    operation: str | None = None,
) -> AppError:
    if isinstance(error, AppError):
        return error
    if isinstance(error, MissingApiKeyError):
        details: dict[str, ErrorDetail] = {
            "api_format": error.api_format,
            "variable": error.env_var,
        }
        if error.project_name is not None:
            details["project"] = error.project_name
        return AppError(
            MISSING_KEY,
            str(error),
            details=details,
        )
    if isinstance(
        error,
        (
            ProviderTransientError,
            ProviderAmbiguousError,
            ProviderResponseError,
            ProviderPermanentError,
            GenerationConfigError,
        ),
    ):
        return AppError(
            PROVIDER_FAILURE,
            str(error),
            operational_error=operational_error(
                error, project=project, run=run, operation=operation
            ),
        )
    if isinstance(error, AmbiguousRunError):
        return AppError(
            AMBIGUOUS_RUN,
            str(error),
            details={
                "project": error.project_name,
                "candidates": list(error.run_names),
                "candidate_count": len(error.run_names),
            },
        )
    if isinstance(error, UnknownRunError):
        return AppError(
            RUN_NOT_FOUND,
            str(error),
            details={"project": error.project_name, "run": error.run_name},
        )
    if isinstance(error, NoProductionRunsError):
        return AppError(
            RUN_NOT_FOUND,
            str(error),
            details={"project": error.project_name},
        )
    if isinstance(error, RunTypeMismatchError):
        return AppError(
            INVALID_REQUEST,
            str(error),
            details={"run": error.run_name, "run_type": error.run_type},
        )
    if isinstance(error, (BatchOwnershipError, ContractVersionError)):
        evidence = operational_error(error)
        return AppError(
            ACTIVE_OR_UNCERTAIN_BATCH
            if isinstance(error, BatchOwnershipError)
            else INVALID_REQUEST,
            str(error),
            details={
                "project": evidence.project,
                "run": evidence.run,
                "job_ids": list(evidence.job_ids),
            },
            operational_error=evidence,
        )
    return AppError(INVALID_REQUEST, str(error))


def _resume_intent(plan: ResumeRunPlan) -> str:
    paths = RunPaths.for_root(plan.run_root)
    from genmaster.runs.storage import RunStorage

    return resume_snapshot_intent(
        plan.run_root,
        RunStorage(plan.run_root).snapshot(),
        plan.target_job_ids,
        [],
        plan.batch_action,
        run_service._compute_execution_fingerprint(paths),
    )


def _execute_creation_approval(plan, command, execute, callback):
    if plan.approval is None:
        return execute(plan, callback)
    request = plans.request_from_evidence(
        command, plan.approval["arguments"], plan.approval["plan_id"]
    )
    changed = "Creation intent changed after planning; preview again with --dry-run."
    _, planner = plans.command_handlers(command)
    if request.plan_id is None:
        if plan.approval["route"] == "interactive":
            # The question stayed on screen for as long as the answer took.
            plans.recheck(plan, planner(request), changed=changed)
        return execute(replace(plan, approval=plans.trace(plan.approval, [])), callback)
    with plans.application_lock(request.workspace_root, request.plan_id):
        receipt = plans.lookup(request, command)
        if receipt:
            return plans.recovered_result(command, receipt)
        plans.recheck(plan, planner(request), changed=changed)
        trace = plans.trace(plan.approval, [])

        def before_publish(root):
            existing = (RunPaths.for_root(root).manifest_file).is_file()
            with run_mutation_lock(root) if existing else nullcontext():
                plans.consume(
                    request.workspace_root,
                    {**trace, "application_route": plan.approval.get("application_route", "yes")},
                    [root],
                )
                if existing:
                    plans.append_run_approval(root, trace)

        return execute(replace(plan, approval=trace), callback, before_publish=before_publish)


def execute_run_start(plan: ProductionRunPlan, progress_callback=None) -> ProductionRunResult:
    try:
        with nullcontext() if plan.batch_requested else stopping_scope():
            return cast(
                ProductionRunResult,
                _execute_creation_approval(
                    plan, "run.start", _execute_run_start, progress_callback
                ),
            )
    except _EXPECTED_OPERATION_ERRORS as exc:
        raise _expected_app_error(exc, project=plan.project_name) from exc


def execute_one_shot(plan: WrapperRunPlan, progress_callback=None) -> WrapperRunResult:
    try:
        with nullcontext() if plan.batch_requested else stopping_scope():
            return cast(
                WrapperRunResult,
                _execute_creation_approval(
                    plan, "run.one-shot", _execute_one_shot, progress_callback
                ),
            )
    except _EXPECTED_OPERATION_ERRORS as exc:
        raise _expected_app_error(exc, project=plan.project_name) from exc


def execute_resume(plan: ResumeRunPlan, progress_callback=None) -> ResumeRunResult:
    if plan.approval is None:
        return _execute_resume(plan, progress_callback)
    request = plans.request_from_evidence(
        "run.resume", plan.approval["arguments"], plan.approval["plan_id"]
    )
    if not request.plan_id and not plan.target_job_ids and plan.batch_action is None:
        return _execute_resume(plan, progress_callback)
    try:
        with (
            plans.application_lock(request.workspace_root, request.plan_id)
            if request.plan_id
            else nullcontext()
        ):
            receipt = plans.lookup(request, "run.resume")
            if receipt:
                return cast(ResumeRunResult, plans.recovered_result("run.resume", receipt))
            with run_mutation_lock(plan.run_root):
                current = (
                    plan_resume(request) if request.plan_id or plan.batch_action is None else None
                )
                if current:
                    plans.recheck(
                        plan,
                        current,
                        changed="Previewed resume intent changed; preview again with --dry-run.",
                    )
                if plan.batch_action != "abandon":
                    _preflight_previewed_keys(
                        plan.checked_generations,
                        project_root=plan.run_root.parents[1],
                        operation="resume jobs",
                    )
                # The run's own record comes first: whoever asks in between finds the approval
                # there, and so does a replay after a crash.
                trace = plans.trace(plan.approval, [plan.run_root])
                plans.append_run_approval(plan.run_root, trace)
                route = plan.approval.get("application_route", "yes")
                plans.consume(
                    request.workspace_root, {**trace, "application_route": route}, [plan.run_root]
                )
                return _execute_resume(plan, progress_callback, caller_locked=True)
    except _EXPECTED_OPERATION_ERRORS as exc:
        raise _expected_app_error(exc, project=request.project_name, run=plan.run_name) from exc


def set_holding_command(command: str) -> None:
    HOLDING_COMMAND.set(command)


@dataclass(frozen=True)
class StopRunResult:
    project_name: str
    run_name: str
    stopped: bool
    message: str


# Commands whose run lock means local synchronous generation is under way.
STOP_ACKNOWLEDGE_SECONDS = 5.0


def stop_run(request: RunRequest) -> StopRunResult:
    _, root, _, _ = _resolve_run(request, allow_sample=True)
    manifest = RunManifest.model_validate(read_run_record(root))
    batch = load_batch_manifest(RunPaths.for_root(root))
    mode = manifest.execution_mode or (
        "batch" if batch is not None and batch.state != "abandoned" else "sync"
    )
    if mode == "batch" or batch_owns_jobs(batch):
        return StopRunResult(
            request.project_name,
            root.name,
            False,
            "There is no local synchronous generation to stop. This command does not cancel "
            "provider batch work. Any work still owned by the provider continues "
            "processing and billing.",
        )
    owner = run_liveness(root)
    if not owner["lock_held"]:
        return StopRunResult(
            request.project_name, root.name, False, "No local execution holds this run."
        )
    if owner["command"] not in GENERATION_COMMANDS or not isinstance(owner["pid"], int):
        raise AppError(
            INVALID_REQUEST,
            f"The run lock is held by {owner['command'] or 'an unidentified process'}, not a "
            "generation command; nothing was stopped. Read run status again after it finishes.",
        )
    request_path = request_stop(root, owner)
    deadline = time.monotonic() + STOP_ACKNOWLEDGE_SECONDS
    while True:
        current = run_liveness(root)
        if not current["lock_held"] or (current["pid"], current["started_at"]) != (
            owner["pid"],
            owner["started_at"],
        ):
            break
        if request_path.exists() and time.monotonic() > deadline:
            request_path.unlink(missing_ok=True)
            raise AppError(
                INVALID_REQUEST,
                f"PID {owner['pid']} holds this run but did not acknowledge the stop request "
                f"within {STOP_ACKNOWLEDGE_SECONDS:g} seconds; nothing was stopped. Press "
                "Ctrl-C in the terminal that started it"
                # Name a PID to signal only when ps confirmed it is that GenMaster process.
                + (f", or run kill -TERM {owner['pid']}." if owner["identity_verified"] else "."),
            )
        time.sleep(0.1)
    return StopRunResult(
        request.project_name, root.name, True, "Local execution drained and released the run lock."
    )


def approve_interactively(plan):
    """Record the existing terminal approval route without claiming a supplied flag."""
    if plan.approval:
        if plan.approval["plan_id"]:
            return replace(plan, approval={**plan.approval, "application_route": "interactive"})
        return replace(plan, approval={**plan.approval, "route": "interactive"})
    return plan


def empty_resume_preview(plan: ResumeRunPlan) -> ResumeRunResult:
    """Keep an empty dry-run terminal result local and non-writing."""
    assert not plan.target_job_ids and plan.batch_action is None
    return _execute_resume(replace(plan, approval=None))


def _replayed_resume_plan(request, receipt: dict[str, Any]) -> ResumeRunPlan:
    run_root = Path(receipt["run_roots"][0])
    manifest = RunManifest.model_validate(read_run_record(run_root))
    timeout_seconds = receipt["arguments"].get("timeout_seconds")
    configs = _waiting(
        load_run_recipe_configs(RunPaths.for_root(run_root), allow_retired_api_formats=True),
        timeout_seconds,
    )
    forecast = plans.approved_forecast(request.workspace_root, receipt["plan_id"])
    approved = _approved_rows(run_root, receipt, forecast)
    configs = {name: config for name, config in configs.items() if name in approved.recipe_names}
    batch = load_batch_manifest(RunPaths.for_root(run_root))
    # Only the resume that submitted the batch sent its rows as one.
    submitted = forecast.get("batch_requested", False)
    previews = {
        name: frozen_recipe_request_preview(
            run_root, config, rows=approved.going_to(name), batch=submitted
        )
        for name, config in configs.items()
    }
    plan = ResumeRunPlan(
        run_root,
        manifest.run_name,
        manifest.recipe_name,
        "Using applied plan history.",
        request.scope,
        request.limit,
        [job_id for job_id, _, _ in approved.rows],
        generations={name: config.generation for name, config in configs.items()},
        prompt_mode={name: config.prompt.mode for name, config in configs.items()},
        prompt_roles={name: _frozen_prompt_roles(run_root, config)
                      for name, config in configs.items()},
        selected_fields={name: _frozen_prompt_fields(run_root, config)
                         for name, config in configs.items()},
        structured_outputs={name: config.schema_config.structured_output
                            for name, config in configs.items()},
        attachment_path_fields={name: list(config.input.attachment_path_fields)
                                for name, config in configs.items()},
        provider_options_field={name: config.input.provider_options_field
                                for name, config in configs.items()},
        request_fields={name: preview["request_fields"] for name, preview in previews.items()},
        schema_warnings={name: preview["schema_warnings"] for name, preview in previews.items()},
        unsendable_rows=approved.unsendable,
        attachment_forecasts=_forecast_for(approved, configs),
        **{
            fact: forecast[fact]
            for fact in (
                "job_counts", "possibly_billed_count", "failure_reason_counts", "replay_counts"
            )
            if fact in forecast
        },
        batch_display_name=batch.display_name if batch else None,
        batch_requested=submitted,
        empty_target_reason=("This plan was already applied; no requests dispatched."),
        applied=True,
        credential_checked=False,
        timeout_seconds=timeout_seconds,
    )
    return replace(
        plan,
        **plans.replay_fields(request, "run.resume", receipt),
    )


def _replayed_start_plan(request: StartRunRequest, receipt: dict[str, Any]) -> ProductionRunPlan:
    """Describe the recorded run using frozen state, before current authoring checks."""
    root = Path(receipt["run_roots"][0])
    manifest = RunManifest.model_validate(read_run_record(root))
    configs = load_run_recipe_configs(
        RunPaths.for_root(root), allow_retired_api_formats=True
    )
    default = configs[manifest.recipe_name]
    forecast = plans.approved_forecast(request.workspace_root, receipt["plan_id"])
    approved = _approved_rows(root, receipt, forecast)
    configs = {name: config for name, config in configs.items() if name in approved.recipe_names}
    attachment_forecasts = _forecast_for(approved, configs)
    return ProductionRunPlan(
        project_root=root.parents[1],
        project_name=root.parents[1].name,
        source_file=manifest.source_file,
        recipe_name=manifest.recipe_name,
        run_name=manifest.run_name,
        label=manifest.label,
        row_count=manifest.total_source_rows,
        structured_output=default.schema_config.structured_output,
        schema_mode=default.schema_config.schema_mode,
        artifact_destination=root.parent,
        resolution_message=(
            "Confirmation already consumed; recovering the recorded run without dispatch."
        ),
        recipe_field=forecast.get("recipe_field"),
        job_limit=request.limit,
        invocation_job_count=len(approved.rows),
        recipe_breakdown=[
            RecipeRowBreakdown(**item) for item in forecast.get("recipe_breakdown", [])
        ],
        unsendable_rows=approved.unsendable,
        attachment_forecasts=attachment_forecasts,
        recipes=[
            ProductionRecipePlan(
                recipe_name=name,
                generation=config.generation,
                structured_output=config.schema_config.structured_output,
                schema_mode=config.schema_config.schema_mode,
                attachment_path_fields=list(config.input.attachment_path_fields),
                attachment_forecast=attachment_forecasts[name],
                provider_options_field=config.input.provider_options_field,
                credential_checked=False,
                prompt_mode=config.prompt.mode,
                selected_fields=_frozen_prompt_fields(root, config),
                prompt_roles=_frozen_prompt_roles(root, config),
                **frozen_recipe_request_preview(
                    root, config, rows=approved.going_to(name),
                    batch=manifest.execution_mode == "batch",
                ),
            )
            for name, config in configs.items()
        ],
        generations={name: config.generation for name, config in configs.items()},
        log_path=resolve_run_log_path(root),
        batch_requested=request.batch,
        plan_id=manifest.plan_id,
        creation_intent_fingerprint=manifest.creation_intent_fingerprint,
        creation_invocation=receipt["arguments"],
        existing_run_root=root,
        applied=True,
        **plans.replay_fields(request, "run.start", receipt),
    )


def _replayed_one_shot_plan(request: OneShotRunRequest, receipt: dict[str, Any]) -> WrapperRunPlan:
    root = Path(receipt["run_roots"][0])
    manifest = RunManifest.model_validate(read_run_record(root))
    config = load_run_recipe_configs(
        RunPaths.for_root(root), allow_retired_api_formats=True
    )[manifest.recipe_name]
    approved = _approved_rows(
        root, receipt, plans.approved_forecast(request.workspace_root, receipt["plan_id"])
    )
    going = approved.going_to(manifest.recipe_name)
    prompt = config.prompt
    prompt_names = (
        [prompt.system_prompt_file, prompt.user_suffix_file]
        if prompt.mode == "default"
        else [prompt.prompt_file, prompt.system_prompt_file]
    )
    assets = RunStorage(root).recipe_asset_dir(config.recipe.name, "prompts")
    return WrapperRunPlan(
        project_root=root.parents[1],
        project_name=root.parents[1].name,
        source_csv=request.data_path,
        recipe_name=manifest.recipe_name,
        run_name=manifest.run_name,
        prompt_mode=config.prompt.mode,
        prompt_paths=[assets / name for name in prompt_names if name is not None],
        selected_fields=_frozen_prompt_fields(root, config),
        prompt_roles=_frozen_prompt_roles(root, config),
        structured_output=config.schema_config.structured_output,
        schema_mode=config.schema_config.schema_mode,
        schema_path=(
            RunStorage(root).recipe_asset_dir(config.recipe.name, "schema")
            / config.schema_config.schema_file
            if config.schema_config.schema_file
            else None
        ),
        generation=config.generation,
        row_count=min(
            manifest.total_source_rows,
            receipt["arguments"].get("limit") or manifest.total_source_rows,
        ),
        source_row_count=manifest.total_source_rows,
        limit=receipt["arguments"].get("limit"),
        artifact_destination=root.parent,
        attachment_path_fields=list(config.input.attachment_path_fields),
        provider_options_field=config.input.provider_options_field,
        **frozen_recipe_request_preview(
            root, config, rows=going, batch=manifest.execution_mode == "batch",
        ),
        unsendable_rows=approved.unsendable,
        attachment_forecast=_attachment_forecast(going, config.input.attachment_path_fields),
        credential_checked=False,
        log_path=resolve_run_log_path(root),
        batch_requested=request.batch,
        plan_id=manifest.plan_id,
        creation_intent_fingerprint=manifest.creation_intent_fingerprint,
        creation_invocation=receipt["arguments"],
        existing_run_root=root,
        applied=True,
        **plans.replay_fields(request, "run.one-shot", receipt),
    )


def default_run_log_path(run_root: Path) -> Path:
    """Project the storage-owned default log location for CLI progress."""
    return default_log_path(run_root)


def resume_snapshot_intent(run_root, snapshot, targets, authorized, batch_action, fingerprint):
    """Canonical resume intent shared with repository conversion preflight."""
    jobs = {job.job_id: job for job in snapshot.jobs}
    return run_service.fingerprint_intent(
        {
            "run_root": str(run_root.resolve()),
            "assets": fingerprint,
            "contract": snapshot.run.parameter_contract_version,
            "targets": [jobs[job_id].model_dump(mode="json") for job_id in targets],
            "history": {
                job_id: {
                    str(event.seq): json.dumps(event.model_dump(mode="json"), sort_keys=True)
                    .encode()
                    .hex()
                    for event in snapshot.events
                    if event.job_id == job_id
                    and event.event in {"dispatched", "finished", "recovered"}
                }
                for job_id in targets
            },
            "authorized": authorized,
            "batch": snapshot.batch.model_dump(mode="json") if snapshot.batch else None,
            "batch_action": batch_action,
        }
    )
