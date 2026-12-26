"""Read-only inspection helpers for runs, jobs, and attempts."""

from __future__ import annotations

import re
from collections.abc import Mapping
from datetime import datetime
from pathlib import Path
from typing import Any

from genmaster.project.models import LoggingConfig
from genmaster.project.service import load_project_config
from genmaster.runs.batch import load_batch_manifest
from genmaster.runs.export import load_export_status
from genmaster.runs.locking import run_liveness
from genmaster.runs.models import (
    AttemptEvidence,
    JobManifest,
    RunManifest,
    RunSnapshot,
    batch_owns_jobs,
)
from genmaster.runs.state import jobs_as_of_now, selected_attempt_outcome
from genmaster.runs.storage import (
    RunPaths,
    RunStorage,
    read_run_record,
    snapshot_read_operation,
)


@snapshot_read_operation()
def load_run_inspection(run_root: Path) -> dict[str, Any]:
    """Load a run summary plus non-happy-path job details."""

    paths = RunPaths.for_root(run_root)
    if not paths.manifest_file.exists():
        raise ValueError(f"Path is not a run root: {run_root}")
    manifest = RunManifest.model_validate(read_run_record(paths.root))
    export_status = load_export_status(run_root)
    snapshot = RunStorage(run_root).snapshot()
    jobs = jobs_as_of_now(paths)
    batch = load_batch_manifest(paths)

    notable_jobs = [
        _job_summary(paths, job_manifest)
        for job_manifest in jobs
        if (
            job_manifest.status != "completed"
            or job_manifest.override_active
            or job_manifest.latest_attempt != job_manifest.selected_attempt
        )
    ]

    return {
        "run_name": manifest.run_name,
        "label": manifest.label,
        "run_type": manifest.run_type,
        "recipe_name": manifest.recipe_name,
        "source_file": manifest.source_file,
        "liveness": run_liveness(run_root),
        "approval": manifest.approval,
        "approval_history": manifest.approval_history,
        "execution_mode": manifest.execution_mode
        or ("batch" if batch is not None and batch.state != "abandoned" else "sync"),
        "sample_set_name": manifest.sample_set_name,
        "log_path": resolve_run_log_path(run_root),
        "job_counts": {
            status: sum(job.status == status for job in jobs)
            for status in {job.status for job in jobs}
        },
        "accepted_jobs": export_status["accepted_jobs"],
        "required_jobs": export_status["required_jobs"],
        "export_ready_jobs": export_status["export_ready_jobs"],
        "partial": export_status["partial"],
        "pending_jobs": export_status["pending_jobs"],
        "failed_jobs": export_status["failed_jobs"],
        "skipped_jobs": export_status["skipped_jobs"],
        "notable_jobs": notable_jobs,
        "provider_report_summary": provider_report_summary(snapshot),
        "provider_owned": batch_owns_jobs(batch),
        "batch_state": batch.state if batch else None,
    }


@snapshot_read_operation()
def load_job_inspection(run_root: Path, job_id: str) -> dict[str, Any]:
    """Load one job's current state plus full attempt history."""

    paths = RunPaths.for_root(run_root)
    if not paths.manifest_file.exists():
        raise ValueError(f"Path is not a run root: {run_root}")
    snapshot = RunStorage(run_root).snapshot()
    manifest = next((job for job in jobs_as_of_now(paths) if job.job_id == job_id), None)
    if manifest is None:
        raise ValueError(f"Job {job_id!r} does not exist in run {run_root.name!r}.")
    report = _latest_report(paths, manifest)
    return {
        **_job_summary(paths, manifest),
        "source_row_index": manifest.source_row_index,
        "source_row_data": manifest.source_row_data,
        "latest_outcome": _modern_outcome(report) if report else None,
        "attempts": [
            _modern_attempt_summary(RunStorage(run_root), manifest, item)
            for item in snapshot.attempts.values() if item.job_id == job_id
        ],
    }


def _latest_report(paths: RunPaths, manifest: JobManifest) -> dict[str, Any]:
    if not manifest.latest_attempt or manifest.status == "sending":
        return {}
    return RunStorage(paths.root).snapshot().attempts[
        (manifest.job_id, manifest.latest_attempt)
    ].projected_report()


def _job_summary(paths: RunPaths, manifest: JobManifest) -> dict[str, Any]:
    return {
        "job_id": manifest.job_id,
        "status": manifest.status,
        "latest_attempt": manifest.latest_attempt,
        "selected_attempt": manifest.selected_attempt,
        "selected_outcome": selected_attempt_outcome(paths, manifest),
        "override_active": manifest.override_active,
        "override_reason": manifest.override_reason,
        "last_error": manifest.last_error,
        "operational_error": _latest_report(paths, manifest).get("operational_error"),
    }


def resolve_run_log_path(run_root: Path) -> Path:
    project_root = run_root.parent.parent
    project_file = project_root / "project.yaml"
    if not project_file.exists():
        return run_root / LoggingConfig().file_path
    project_config = load_project_config(project_root)
    return run_root / project_config.logging.file_path


def _modern_outcome(report):
    from genmaster.runs.outcomes import attempt_outcome

    return attempt_outcome(report)


_MISSING = object()
_RESPONSES_APPLIED_SETTING_PATHS = {
    "reasoning.effort": ("reasoning", "effort"),
    "text.format.type": ("text", "format", "type"),
    "text.format.strict": ("text", "format", "strict"),
    "max_output_tokens": ("max_output_tokens",),
    "temperature": ("temperature",),
}


def provider_report_summary(snapshot: RunSnapshot) -> dict[str, Any]:
    """Aggregate reports over unique attempts, with explicit evidence coverage."""

    attempts = list(snapshot.attempts.values())
    usage_totals: dict[str, dict[str, Any]] = {}
    for key in ("input_tokens", "output_tokens", "reasoning_tokens"):
        values = []
        for evidence in attempts:
            report = evidence.provider_report
            usage = report.get("usage") if report is not None else None
            value = usage.get(key) if isinstance(usage, Mapping) else None
            if isinstance(value, int) and not isinstance(value, bool):
                values.append(value)
        missing = len(attempts) - len(values)
        usage_totals[key] = {
            "total": sum(values) if values else None,
            "reported_attempt_count": len(values),
            "missing_attempt_count": missing,
        }
    reported = sum(evidence.provider_report is not None for evidence in attempts)
    mismatching_rows = {
        evidence.job_id for evidence in attempts if provider_report_mismatches(evidence)
    }
    return {
        "attempt_count": len(attempts),
        "reported_attempt_count": reported,
        "missing_attempt_count": len(attempts) - reported,
        "usage_totals": usage_totals,
        "mismatching_row_count": len(mismatching_rows),
    }


# What a provider adds to a model's name for one release of it: a date, or a version of three
# digits. A shorter number is left as a difference, since claude-opus-5-6 is not claude-opus-5.
def _same_model(sent: str, served: str) -> bool:
    sent, served = sent.removeprefix("models/"), served.removeprefix("models/")
    if sent == served:
        return True
    return any(
        served.startswith(name) and _is_release(served[len(name) :])
        for name in (sent, sent.removesuffix("-latest"))
    )


def _is_release(suffix: str) -> bool:
    text = suffix[1:]
    if suffix[:1] not in {"-", "@"} or not text.isascii():
        return False
    return re.fullmatch(r"\d{3}", text) is not None or _is_release_date(text)


def _is_release_date(text: str) -> bool:
    """A real date in one of the forms providers use: a full one, a month and day, or a month."""

    digits = text.replace("-", "")
    readings = {
        r"\d{4}-\d\d-\d\d": [digits],
        r"\d{8}": [digits],
        r"\d\d-\d\d": [f"2024{digits}"],
        r"\d\d-\d{4}": [f"{digits[2:]}{digits[:2]}01"],
        # 0613 is a month and a day, 2411 a year and a month.
        r"\d{4}": [f"2024{digits}", *([f"20{digits}01"] if digits[0] in "23" else [])],
    }
    for shape, days in readings.items():
        if re.fullmatch(shape, text):
            return any(_is_day(day) for day in days)
    return False


def _is_day(digits: str) -> bool:
    try:
        datetime.strptime(digits, "%Y%m%d")
    except ValueError:
        return False
    return digits.startswith("20")


def provider_report_mismatches(evidence: AttemptEvidence) -> list[str]:
    """Derive exact sent/reported differences from immutable request evidence."""

    report = evidence.provider_report
    request = evidence.request or {}
    if report is None or not request:
        return []
    mismatches: list[str] = []
    sent_model = request.get("model")
    served_model = report.get("served_model")
    if (
        isinstance(sent_model, str)
        and isinstance(served_model, str)
        and not _same_model(sent_model, served_model)
    ):
        mismatches.append(
            f"served_model: sent {sent_model}; provider reported {served_model}"
        )

    parameters = request.get("parameters")
    if not isinstance(parameters, Mapping):
        parameters = {}
    limit_field, sent_limit = _sent_output_limit(request, parameters)
    usage = report.get("usage")
    output_tokens = usage.get("output_tokens") if isinstance(usage, Mapping) else None
    if (
        isinstance(sent_limit, int)
        and not isinstance(sent_limit, bool)
        and isinstance(output_tokens, int)
        and not isinstance(output_tokens, bool)
        and output_tokens > sent_limit
    ):
        mismatches.append(
            f"output_tokens: sent {limit_field} {sent_limit}; "
            f"provider reported {output_tokens}"
        )

    applied = report.get("applied_settings")
    if isinstance(applied, Mapping):
        for field, path in _RESPONSES_APPLIED_SETTING_PATHS.items():
            reported = applied.get(field, _MISSING)
            sent = _parameter_value(parameters, path)
            if sent is not _MISSING and reported is not _MISSING and sent != reported:
                mismatches.append(
                    f"{field}: sent {sent}; provider reported {reported}"
                )
    return mismatches


def _sent_output_limit(
    request: Mapping[str, Any], parameters: Mapping[str, Any]
) -> tuple[str, Any]:
    api_format = request.get("api_format")
    if api_format == "openai-chat":
        completion_limit = _parameter_value(parameters, ("max_completion_tokens",))
        if completion_limit is not _MISSING:
            return "max_completion_tokens", completion_limit
        return "max_tokens", _parameter_value(parameters, ("max_tokens",))
    if api_format == "gemini":
        return (
            "max_output_tokens",
            _parameter_value(parameters, ("generation_config", "max_output_tokens")),
        )
    return (
        "max_output_tokens",
        _parameter_value(parameters, ("max_output_tokens",)),
    )


def _parameter_value(parameters: Mapping[str, Any], path: tuple[str, ...]) -> Any:
    value = _mapping_value(parameters, path)
    if value is not _MISSING:
        return value
    residual = parameters.get("extra_body")
    if isinstance(residual, Mapping):
        return _mapping_value(residual, path)
    return _MISSING


def _mapping_value(mapping: Mapping[str, Any], path: tuple[str, ...]) -> Any:
    current: Any = mapping
    for part in path:
        if not isinstance(current, Mapping) or part not in current:
            return _MISSING
        current = current[part]
    return current


def _modern_attempt_summary(store, manifest, evidence):
    report = evidence.projected_report()
    request = evidence.request or {}
    waiting = evidence.report is None and manifest.status == "sending"
    if waiting:
        report = {"possibly_billed": report["possibly_billed"]}
    return {
        "attempt_id": evidence.attempt_id,
        "attempt_path": store.events_file,
        "outcome": None if waiting else _modern_outcome(report),
        "recovery_projected": evidence.report is None and not waiting,
        "is_latest": manifest.latest_attempt == evidence.attempt_id,
        "is_selected": manifest.selected_attempt == evidence.attempt_id,
        "has_raw_response": evidence.raw_response is not None,
        "has_parsed_output": evidence.parsed_output is not None,
        "extraction": evidence.extraction,
        "provider_report": evidence.provider_report,
        "provider_mismatches": provider_report_mismatches(evidence),
        "operational_error": report.get("operational_error"),
        "possibly_billed": report["possibly_billed"],
        "validation_stage": report.get("stage"),
        "validation_error": report.get("error"),
        "attachments": [
            {key: part.get(key) for key in ("source_path", "display_name", "sha256")}
            for part in request.get("file_parts", [])
        ],
        "dispatch_marker_present": bool(evidence.dispatches),
        "retry_safety": "requires_approval"
        if report.get("stage") == "dispatch"
        else "retryable"
        if report.get("retryable") is True
        else "not_retryable"
        if report.get("retryable") is False
        else "unavailable",
    }
