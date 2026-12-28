"""Run-based XLSX export service."""

from __future__ import annotations

import csv
import json
import os
import re
import tempfile
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from pydantic import BaseModel, Field

from genmaster.errors import PartialExportRequiredError
from genmaster.logs import bind_logger
from genmaster.project.models import RecipeConfig
from genmaster.project.service import load_project_config
from genmaster.runs.locking import run_mutation_lock
from genmaster.runs.models import ExportOverrideConfig, JobManifest, RunManifest
from genmaster.runs.service import validate_run_fingerprint
from genmaster.runs.state import (
    is_job_accepted_for_downstream_use,
    is_job_exportable,
    job_output_config,
    jobs_as_of_now,
    load_job_manifests,
    load_run_recipe_configs,
    recover_incomplete_attempts,
    selected_attempt_outcome,
)
from genmaster.runs.storage import (
    RunPaths,
    RunStorage,
    read_run_record,
    run_source_headers,
    snapshot_read_operation,
)
from genmaster.schema import answer_columns, load_json_schema

SOURCE_HEADER_FILL = PatternFill(fill_type="solid", fgColor="DCE6F1")
GENERATED_HEADER_FILL = PatternFill(fill_type="solid", fgColor="E2F0D9")


class ResolvedExportColumns(BaseModel):
    """Resolved source and generated export columns."""

    source_columns: list[str] = Field(default_factory=list)
    generated_columns: list[str] = Field(default_factory=list)
    column_order: list[str] = Field(default_factory=list)
    # What the status column is called here; it is written when column_order names it.
    status_column: str


STATUS_COLUMN = "genmaster_status"
_FAILED_STATUSES = {"failed_request", "failed_validation"}
# The most characters one Excel cell can hold.
XLSX_CELL_LIMIT = 32_767
# Text a spreadsheet may take for a formula. A signed number is only a number.
_FORMULA_START = re.compile(
    r"[=@\t\r]|[+-](?!(\d[\d,]*\.?\d*|\.\d+)(e[+-]?\d+)?%?\Z)", re.IGNORECASE
)


@dataclass
class WrittenExport:
    """One written file, and the cells its reader should know about."""

    path: Path
    # Excel: cells it could not hold unchanged.
    shortened_cells: int = 0
    cleaned_cells: int = 0
    # CSV: cells a spreadsheet may run as a formula when it opens the file.
    formula_like_cells: int = 0
    rows_written: int = 0
    # The rows written without a response, counted by status.
    without_response: dict[str, int] = field(default_factory=dict)
    # Every row written, counted by the status it shows.
    by_status: dict[str, int] = field(default_factory=dict)
    # None when the file has no status column.
    status_column: str | None = None


def write_export(
    run_root: Path,
    *,
    output_path: Path | None = None,
    allow_partial: bool = False,
    source_columns: list[str] | None = None,
    generated_columns: list[str] | None = None,
    column_order: list[str] | None = None,
    display_names: dict[str, str] | None = None,
    save_override: bool = False,
    format: str = "xlsx",
    answered_only: bool = False,
) -> WrittenExport:
    """Write an export while serializing mutations for this run."""

    with run_mutation_lock(run_root):
        return _write_export(
            run_root,
            output_path=output_path,
            allow_partial=allow_partial,
            source_columns=source_columns,
            generated_columns=generated_columns,
            column_order=column_order,
            display_names=display_names,
            save_override=save_override,
            format=format,
            answered_only=answered_only,
        )


def _write_export(
    run_root: Path,
    *,
    output_path: Path | None = None,
    allow_partial: bool = False,
    source_columns: list[str] | None = None,
    generated_columns: list[str] | None = None,
    column_order: list[str] | None = None,
    display_names: dict[str, str] | None = None,
    save_override: bool = False,
    format: str = "xlsx",
    answered_only: bool = False,
) -> WrittenExport:
    """Write one record for each row of a run, or for each answered row with ``answered_only``."""

    if format not in {"xlsx", "csv", "jsonl"}:
        raise ValueError("Export format must be xlsx, csv, or jsonl.")
    paths = RunPaths.for_root(run_root)
    from genmaster.runs.execute import _ensure_batch_mutation_allowed

    _ensure_batch_mutation_allowed(paths)
    validate_run_fingerprint(run_root)
    recover_incomplete_attempts(paths)
    with snapshot_read_operation():
        run_manifest = RunManifest.model_validate(read_run_record(paths.root))
        configs = load_run_recipe_configs(paths, allow_retired_api_formats=True)
        export_columns, resolved_display_names = _resolve_export_settings(
            run_root,
            source_columns=source_columns,
            generated_columns=generated_columns,
            column_order=column_order,
            display_names=display_names,
            answered_only=answered_only,
        )
        manifests = load_job_manifests(paths)
        exportable_manifests, partial_reasons = _partition_exportable_jobs(
            paths,
            [manifest for manifest in manifests if manifest.status != "skipped"],
            configs=configs,
            run_manifest=run_manifest,
        )
        if partial_reasons and not allow_partial:
            status = load_export_status(run_root)
            raise PartialExportRequiredError(
                pending_jobs=int(status["pending_jobs"]),
                failed_jobs=int(status["failed_jobs"]),
                skipped_jobs=int(status["skipped_jobs"]),
                required_jobs=int(status["required_jobs"]),
                export_ready_jobs=int(status["export_ready_jobs"]),
                partial=bool(status["partial"]),

            )

        headers = [
            resolved_display_names.get(column, column) for column in export_columns.column_order
        ]
        if format == "jsonl" and len(set(headers)) != len(headers):
            raise ValueError("JSONL export requires distinct output names; adjust --display-name.")
        answered = {manifest.job_id for manifest in exportable_manifests}
        without_response, by_status = Counter[str](), Counter[str]()
        rows = []
        for manifest in exportable_manifests if answered_only else manifests:
            if manifest.job_id in answered:
                generated_values = _load_generated_values(
                    paths,
                    manifest,
                    export_columns.generated_columns,
                    configs=configs,
                    run_manifest=run_manifest,
                )
            else:
                generated_values = dict.fromkeys(export_columns.generated_columns)
                without_response[manifest.status] += 1
            status = _row_status(manifest)
            by_status[status] += 1
            generated_values[export_columns.status_column] = status
            rows.append(
                [
                    manifest.source_row_data.get(column, "")
                    if column in export_columns.source_columns
                    else generated_values.get(column, "")
                    for column in export_columns.column_order
                ]
            )
    export_path = output_path or _next_export_path(
        paths.exports_dir,
        str(Path(_default_export_name(run_root.name)).with_suffix("." + format)),
    )
    export_path.parent.mkdir(parents=True, exist_ok=True)
    written = WrittenExport(
        export_path,
        rows_written=len(rows),
        without_response=dict(without_response),
        by_status=dict(by_status),
        status_column=export_columns.status_column
        if export_columns.status_column in export_columns.column_order
        else None,
    )
    if format == "xlsx":
        workbook = Workbook()
        sheet = workbook.active
        assert sheet is not None
        sheet.title = "Results"
        _append_excel_row(sheet, headers, written)
        _style_headers(sheet, set(export_columns.source_columns), export_columns.column_order)
        for row in rows:
            _append_excel_row(sheet, row, written)
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        _size_and_wrap_columns(sheet)
        _atomic_save_workbook(workbook, export_path)
    else:
        _atomic_save_rows(export_path, headers, rows, format=format)
        if format == "csv":
            written.formula_like_cells = sum(
                isinstance(value, str) and _FORMULA_START.match(value) is not None
                for row in (headers, *rows)
                for value in row
            )
    bind_logger(run=run_root.name).info(
        "export_generated path={} rows={} partial={}",
        export_path,
        len(rows),
        bool(partial_reasons),
    )

    if save_override:
        override = ExportOverrideConfig(
            source_columns=export_columns.source_columns,
            generated_columns=export_columns.generated_columns,
            column_order=export_columns.column_order,
            display_names=resolved_display_names,
        ).model_dump(mode="json")
        RunStorage(run_root).append("export_settings_changed", data=override)

    return written


def _row_status(manifest: JobManifest) -> str:
    """The row's status as ``run status`` counts it, or that the user accepted its response."""

    # A later attempt that failed is what the row's status is about, as for any earlier response.
    last_word = manifest.selected_attempt == manifest.latest_attempt or (
        manifest.status == "completed"
    )
    accepted = manifest.override_active and last_word and manifest.status != "skipped"
    return "accepted" if accepted else manifest.status


def status_column_name(run_root: Path, display_names: dict[str, str] | None = None) -> str:
    """The status column's name in this run's exports, clear of every heading already there."""

    taken = {*run_source_headers(run_root), *list_available_generated_columns(run_root)}
    taken |= {name for column, name in (display_names or {}).items() if column in taken}
    name, number = STATUS_COLUMN, 2
    while name in taken:
        name, number = f"{STATUS_COLUMN}_{number}", number + 1
    return name


def list_available_generated_columns(run_root: Path) -> list[str]:
    """List generated columns available for a run export.

    Union across every recipe the run froze: the default recipe's columns first,
    then remaining recipes by sorted name, de-duplicated preserving first-seen
    order. Two recipes declaring the same property name share one column.
    """

    paths = RunPaths.for_root(run_root)
    manifest = RunManifest.model_validate(read_run_record(paths.root))
    configs = load_run_recipe_configs(paths, allow_retired_api_formats=True)
    ordered_names = [manifest.recipe_name] + sorted(
        name for name in configs if name != manifest.recipe_name
    )
    columns: list[str] = []
    for name in ordered_names:
        for column in _recipe_generated_columns(paths, name, configs[name]):
            if column not in columns:
                columns.append(column)
    return columns


def _recipe_generated_columns(
    paths: RunPaths,
    recipe_name: str,
    config: RecipeConfig,
) -> list[str]:
    schema_config = config.schema_config
    if not (schema_config.structured_output and schema_config.schema_file):
        return answer_columns(None)
    # Multi-recipe runs freeze each recipe's schema under schema/<recipe>/.
    schema_dir = paths.schema_dir
    schema_dir = RunStorage(paths.root).recipe_asset_dir(recipe_name, "schema")
    schema = load_json_schema(schema_dir / schema_config.schema_file)
    return answer_columns(schema)


@snapshot_read_operation()
def load_export_status(
    run_root: Path, *, manifests: list[JobManifest] | None = None
) -> dict[str, Any]:
    """Summarize accepted/export-ready coverage for status and export warnings."""

    paths = RunPaths.for_root(run_root)
    validate_run_fingerprint(run_root)
    if manifests is None:
        manifests = jobs_as_of_now(paths)
    required = [manifest for manifest in manifests if manifest.status != "skipped"]
    run_manifest = RunManifest.model_validate(read_run_record(paths.root))
    configs = load_run_recipe_configs(paths, allow_retired_api_formats=True)
    accepted = [
        manifest
        for manifest in required
        if is_job_accepted_for_downstream_use(
            manifest,
            selected_attempt_outcome=selected_attempt_outcome(paths, manifest),
        )
    ]
    exportable = [
        manifest
        for manifest in required
        if is_job_exportable(
            manifest,
            selected_attempt_outcome=selected_attempt_outcome(paths, manifest),
            has_export_payload=_selected_attempt_has_export_payload(
                paths,
                manifest,
                configs=configs,
                run_manifest=run_manifest,
            ),
        )
    ]
    ready = {manifest.job_id for manifest in exportable}
    return {
        "total_jobs": len(manifests),
        "required_jobs": len(required),
        "accepted_jobs": len(accepted),
        "export_ready_jobs": len(exportable),
        "export_ready_job_ids": sorted(ready),
        "partial": len(exportable) != len(required),
        "pending_jobs": sum(
            1 for manifest in manifests if manifest.status in {"pending", "sending"}
        ),
        "failed_jobs": sum(
            1
            for manifest in manifests
            if manifest.status in _FAILED_STATUSES
        ),
        "skipped_jobs": sum(1 for manifest in manifests if manifest.status == "skipped"),
        # Failed rows nothing answers for. A failed row whose chosen answer is usable is settled.
        "unresolved_failed_jobs": sum(
            1
            for manifest in required
            if manifest.status in _FAILED_STATUSES and manifest.job_id not in ready
        ),
        # A later attempt failed, so the row still carries the answer from before it.
        "earlier_answer_job_ids": [
            manifest.job_id
            for manifest in exportable
            if manifest.status in _FAILED_STATUSES
            and manifest.selected_attempt != manifest.latest_attempt
        ],
    }


def _resolve_export_settings(
    run_root: Path,
    *,
    source_columns: list[str] | None,
    generated_columns: list[str] | None,
    column_order: list[str] | None,
    display_names: dict[str, str] | None,
    answered_only: bool,
) -> tuple[ResolvedExportColumns, dict[str, str]]:
    project_config = load_project_config(run_root.parents[1])
    project_defaults = project_config.export
    run_override = _load_run_override(run_root)

    resolved_source_columns = (
        source_columns
        or run_override.source_columns
        or project_defaults.source_columns
        or run_source_headers(run_root)
    )
    resolved_generated_columns = (
        generated_columns
        or run_override.generated_columns
        or project_defaults.generated_columns
        or list_available_generated_columns(run_root)
    )
    resolved_display_names = dict(project_defaults.display_names)
    resolved_display_names.update(run_override.display_names)
    if display_names is not None:
        resolved_display_names.update(display_names)
    status_column = status_column_name(run_root, resolved_display_names)
    if answered_only and status_column in (column_order or []):
        raise ValueError(
            f"--answered-only writes no {status_column} column. Take that name out of "
            "--column-order, or leave --answered-only out."
        )
    resolved_column_order = column_order
    if not resolved_column_order:
        # A run's saved choice is the columns in its order; its lists can hold more.
        if run_override.column_order:
            exported = set(run_override.column_order)
            if not source_columns:
                resolved_source_columns = [c for c in resolved_source_columns if c in exported]
            if not generated_columns:
                resolved_generated_columns = [
                    c for c in resolved_generated_columns if c in exported
                ]
        # A saved order arranges the columns that are there; the others follow.
        chosen = resolved_source_columns + resolved_generated_columns
        if not answered_only:
            chosen.append(status_column)
        saved_order = run_override.column_order or project_defaults.column_order
        ordered = [column for column in saved_order if column in chosen]
        resolved_column_order = ordered + [c for c in chosen if c not in ordered]
    if not resolved_column_order:
        raise ValueError(
            f"The columns saved for this run are only {status_column}, which --answered-only "
            "leaves out. Name the columns to write with --column-order, or drop --answered-only."
        )

    _validate_export_columns(
        run_root,
        source_columns=resolved_source_columns,
        generated_columns=resolved_generated_columns,
        column_order=resolved_column_order,
        status_column=status_column,
    )

    return (
        ResolvedExportColumns(
            source_columns=resolved_source_columns,
            generated_columns=resolved_generated_columns,
            column_order=resolved_column_order,
            status_column=status_column,
        ),
        resolved_display_names,
    )


def _validate_export_columns(
    run_root: Path,
    *,
    source_columns: list[str],
    generated_columns: list[str],
    column_order: list[str],
    status_column: str,
) -> None:
    available_source_columns = set(run_source_headers(run_root))
    unknown_source_columns = sorted(set(source_columns) - available_source_columns)
    if unknown_source_columns:
        raise ValueError(f"Unknown source columns: {', '.join(unknown_source_columns)}")

    available_generated_columns = set(list_available_generated_columns(run_root))
    unknown_generated_columns = sorted(set(generated_columns) - available_generated_columns)
    if unknown_generated_columns:
        raise ValueError(f"Unknown generated columns: {', '.join(unknown_generated_columns)}")

    colliding_columns = sorted(set(source_columns) & set(generated_columns))
    if colliding_columns:
        names = ", ".join(repr(column) for column in colliding_columns)
        raise ValueError(
            f"Export columns {names} name both a source column and a generated column, so "
            "one value would replace the other. Choose one side: list the source columns "
            "to keep with --source-column, or the generated columns to keep with "
            "--generated-column. To keep both, rename the schema property in the recipe "
            "and create a new run. If no non-colliding selection exists, rename the "
            "source CSV header, update the recipe's columns or prompt to match, "
            "and create a new run."
        )

    known_columns = {*source_columns, *generated_columns, status_column}
    unknown_column_order_entries = sorted(set(column_order) - known_columns)
    if unknown_column_order_entries:
        raise ValueError("Unknown column_order entries: " + ", ".join(unknown_column_order_entries))


def _load_run_override(run_root: Path) -> ExportOverrideConfig:
    return ExportOverrideConfig.model_validate(RunStorage(run_root).snapshot().export_settings)


def _partition_exportable_jobs(
    paths: RunPaths,
    required_manifests: list[JobManifest],
    *,
    configs: dict[str, RecipeConfig],
    run_manifest: RunManifest,
) -> tuple[list[JobManifest], list[str]]:
    exportable: list[JobManifest] = []
    partial_reasons: list[str] = []
    for manifest in required_manifests:
        if is_job_exportable(
            manifest,
            selected_attempt_outcome=selected_attempt_outcome(paths, manifest),
            has_export_payload=_selected_attempt_has_export_payload(
                paths,
                manifest,
                configs=configs,
                run_manifest=run_manifest,
            ),
        ):
            exportable.append(manifest)
        else:
            partial_reasons.append(manifest.job_id)
    return exportable, partial_reasons


def _selected_attempt_has_export_payload(
    paths: RunPaths,
    manifest: JobManifest,
    *,
    configs: dict[str, RecipeConfig],
    run_manifest: RunManifest,
) -> bool:
    if manifest.selected_attempt is None:
        return False

    config = job_output_config(configs, run_manifest, manifest)
    if not config.schema_config.structured_output:
        return True

    return (
        RunStorage(paths.root)
        .snapshot()
        .attempts[(manifest.job_id, manifest.selected_attempt)]
        .parsed_output
        is not None
    )


def _load_generated_values(
    paths: RunPaths,
    manifest: JobManifest,
    generated_columns: list[str],
    *,
    configs: dict[str, RecipeConfig],
    run_manifest: RunManifest,
) -> dict[str, Any]:
    if manifest.selected_attempt is None:
        return {column: "" for column in generated_columns}

    evidence = (
        RunStorage(paths.root).snapshot().attempts[(manifest.job_id, manifest.selected_attempt)]
    )
    config = job_output_config(configs, run_manifest, manifest)
    if not config.schema_config.structured_output:
        return {"response_text": evidence.raw_response}
    parsed = evidence.parsed_output or {}
    return {column: parsed.get(column, "") for column in generated_columns}


def _default_export_name(run_name: str) -> str:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
    return f"{run_name}-export-{timestamp}.xlsx"


def _next_export_path(exports_dir: Path, filename: str) -> Path:
    """Choose a collision-safe default export path."""

    candidate = exports_dir / filename
    if not candidate.exists():
        return candidate
    stem = candidate.stem
    suffix = candidate.suffix
    counter = 2
    while True:
        candidate = exports_dir / f"{stem}-{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def _atomic_save_workbook(workbook: Workbook, output_path: Path) -> None:
    """Save a workbook through a unique sibling and atomically replace the target."""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    file_descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{output_path.name}.",
        suffix=".tmp",
        dir=output_path.parent,
    )
    os.close(file_descriptor)
    temporary_path = Path(temporary_name)
    try:
        workbook.save(temporary_path)
        os.replace(temporary_path, output_path)
    except BaseException:
        temporary_path.unlink(missing_ok=True)
        raise


def _append_excel_row(sheet: Any, values: list[Any], written: WrittenExport) -> None:
    """Append values while keeping every string cell explicitly textual."""

    safe_values = [_serialize_excel_value(value, written) for value in values]
    sheet.append(safe_values)
    for cell in sheet[sheet.max_row]:
        if isinstance(cell.value, str):
            cell.data_type = "s"


def _serialize_excel_value(value: Any, written: WrittenExport) -> Any:
    """Convert structured values to deterministic, safe workbook cell values."""

    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    if not isinstance(value, str):
        return value
    text = ILLEGAL_CHARACTERS_RE.sub("", value)
    written.cleaned_cells += text != value
    written.shortened_cells += len(text) > XLSX_CELL_LIMIT
    return text[:XLSX_CELL_LIMIT]


def _style_headers(sheet: Any, source_columns: set[str], column_order: list[str]) -> None:
    for column_index, cell in enumerate(sheet[1], start=1):
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")
        cell.fill = (
            SOURCE_HEADER_FILL
            if column_order[column_index - 1] in source_columns
            else GENERATED_HEADER_FILL
        )


def _size_and_wrap_columns(sheet: Any) -> None:
    for column_cells in sheet.columns:
        values = ["" if cell.value is None else str(cell.value) for cell in column_cells]
        width = min(max(len(value) for value in values) + 2, 60)
        sheet.column_dimensions[get_column_letter(column_cells[0].column)].width = width
        for cell in column_cells[1:]:
            cell.alignment = Alignment(wrap_text=True, vertical="top")


def _atomic_save_rows(
    path: Path, headers: list[str], rows: list[list[Any]], *, format: str
) -> None:
    descriptor, temporary = tempfile.mkstemp(
        prefix=f".{path.name}.", suffix=".tmp", dir=path.parent
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8", newline="") as stream:
            if format == "csv":
                writer = csv.writer(stream)
                writer.writerow(headers)
                for row in rows:
                    writer.writerow(
                        [
                            json.dumps(
                                value, ensure_ascii=False, sort_keys=True, separators=(",", ":")
                            )
                            if isinstance(value, (dict, list))
                            else value
                            for value in row
                        ]
                    )
            else:
                for row in rows:
                    stream.write(json.dumps(dict(zip(headers, row)), ensure_ascii=False) + "\n")
        os.replace(temporary, path)
    except BaseException:
        Path(temporary).unlink(missing_ok=True)
        raise
