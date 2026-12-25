"""Comparison workbook generation for sample runs."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill

from genmaster.io import utc_now, utc_timestamp
from genmaster.project.models import RecipeConfig
from genmaster.project.paths import atomic_write_json, read_yaml_file
from genmaster.runs.export import (
    WrittenExport,
    _append_excel_row,
    _atomic_save_workbook,
    _size_and_wrap_columns,
)
from genmaster.runs.models import JobManifest, RunManifest
from genmaster.runs.service import validate_run_fingerprint
from genmaster.runs.state import load_attempt_outcome, load_job_manifests
from genmaster.runs.storage import (
    RunPaths,
    RunStorage,
    read_run_record,
    run_source_headers,
    snapshot_read_operation,
)
from genmaster.schema import load_json_schema

SOURCE_HEADER_FILL = PatternFill(fill_type="solid", fgColor="DCE6F1")
GENERATED_HEADER_FILL = PatternFill(fill_type="solid", fgColor="E2F0D9")


@snapshot_read_operation()
def compare_sample_runs(run_roots: list[Path]) -> WrittenExport:
    """Validate comparable sample runs and write a comparison workbook."""

    if len(run_roots) < 2:
        raise ValueError("Compare requires at least two sample runs.")

    for run_root in run_roots:
        validate_run_fingerprint(run_root)
    run_contexts = [_load_run_context(run_root) for run_root in run_roots]
    _validate_compare_inputs(run_contexts)

    project_root = run_roots[0].parents[1]
    compare_root = _next_compare_root(project_root / "compare")

    written = WrittenExport(compare_root / "comparison.xlsx")
    # Each run's own sheet repeats cells the first sheet has already counted.
    repeated = WrittenExport(written.path)
    workbook = Workbook()
    comparison = workbook.active
    assert comparison is not None
    comparison.title = "Comparison"

    source_columns = run_source_headers(run_roots[0])
    comparison_headers = [f"source:{column}" for column in source_columns]
    for context in run_contexts:
        comparison_headers.extend(
            f"{context['manifest'].recipe_name}:{column}" for column in context["generated_columns"]
        )
    _append_excel_row(comparison, comparison_headers, written)
    _style_headers(comparison, len(source_columns))

    row_count = len(run_contexts[0]["job_rows"])
    for row_index in range(row_count):
        row_values = [run_contexts[0]["job_rows"][row_index][column] for column in source_columns]
        for context in run_contexts:
            row_values.extend(context["generated_rows"][row_index])
        _append_excel_row(comparison, row_values, written)

    comparison.freeze_panes = "A2"
    comparison.auto_filter.ref = comparison.dimensions
    _size_and_wrap_columns(comparison)

    for context in run_contexts:
        sheet = workbook.create_sheet(
            title=_sheet_title(context["manifest"].recipe_name, workbook.sheetnames)
        )
        detail_headers = [f"source:{column}" for column in source_columns] + [
            f"{context['manifest'].recipe_name}:{column}" for column in context["generated_columns"]
        ]
        _append_excel_row(sheet, detail_headers, repeated)
        _style_headers(sheet, len(source_columns))
        for source_row, generated_row in zip(
            context["job_rows"],
            context["generated_rows"],
            strict=False,
        ):
            _append_excel_row(
                sheet,
                [source_row[column] for column in source_columns] + generated_row,
                repeated,
            )
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        _size_and_wrap_columns(sheet)

    _atomic_save_workbook(workbook, written.path)
    atomic_write_json(
        compare_root / "compare_manifest.json",
        {
            "created_at": utc_now(),
            "runs": [str(run_root) for run_root in run_roots],
        },
    )
    return written


def _sheet_title(recipe_name: str, taken: list[str]) -> str:
    """Name a sheet after its recipe, within Excel's rules for sheet names.

    A name has at most 31 characters, none of ``\\ / ? * : [ ]``, and no apostrophe at either
    end. Names are compared without case, and Excel keeps History for itself.
    """

    used = {"history", *(title.casefold() for title in taken)}
    base = re.sub(r"[\\/?*:\[\]]", "-", recipe_name)[:31].strip("'") or "recipe"
    title = base
    number = 1
    while title.casefold() in used:
        title = f"{base[: 31 - len(str(number))]}{number}"
        number += 1
    return title


def _next_compare_root(compare_base: Path) -> Path:
    """Reserve a unique comparison directory without overwriting prior output."""

    compare_base.mkdir(parents=True, exist_ok=True)
    timestamp = utc_timestamp()
    candidate = compare_base / timestamp
    counter = 2
    while True:
        try:
            candidate.mkdir()
        except FileExistsError:
            candidate = compare_base / f"{timestamp}-{counter}"
            counter += 1
            continue
        return candidate


def _load_run_context(run_root: Path) -> dict[str, Any]:
    run_paths = RunPaths.for_root(run_root)
    manifest = RunManifest.model_validate(read_run_record(run_paths.root))
    config = RecipeConfig.model_validate(read_yaml_file(run_paths.config_file))
    job_manifests = load_job_manifests(run_paths)
    generated_columns = _generated_columns(run_paths, config)
    job_rows = [job_manifest.source_row_data for job_manifest in job_manifests]
    generated_rows = [
        _generated_values(run_paths, config, job_manifest, generated_columns)
        for job_manifest in job_manifests
    ]
    return {
        "manifest": manifest,
        "config": config,
        "job_ids": [job_manifest.job_id for job_manifest in job_manifests],
        "job_source_row_indices": [job_manifest.source_row_index for job_manifest in job_manifests],
        "generated_columns": generated_columns,
        "job_rows": job_rows,
        "generated_rows": generated_rows,
        "project_root": run_root.parents[1],
    }


def _validate_compare_inputs(run_contexts: list[dict[str, Any]]) -> None:
    baseline = run_contexts[0]
    if baseline["manifest"].run_type != "sample":
        raise ValueError("Compare accepts sample runs only.")
    expected_job_ids = baseline["job_ids"]
    expected_row_indices = baseline["job_source_row_indices"]
    if len(expected_job_ids) != baseline["manifest"].selected_row_count:
        raise ValueError("Compared sample runs must keep the selected row count.")
    if expected_row_indices != baseline["manifest"].selected_row_indices:
        raise ValueError("Compared sample runs must keep the selected row order.")
    for context in run_contexts[1:]:
        if context["project_root"] != baseline["project_root"]:
            raise ValueError("Compared runs must belong to the same project.")
        if context["manifest"].run_type != "sample":
            raise ValueError("Compare accepts sample runs only.")
        if context["manifest"].source_file != baseline["manifest"].source_file:
            raise ValueError("Compared runs must use the same source file.")
        if context["manifest"].source_file_hash != baseline["manifest"].source_file_hash:
            raise ValueError("Compared runs must share the same source hash.")
        if context["manifest"].sample_set_name != baseline["manifest"].sample_set_name:
            raise ValueError("Compared runs must use the same sample set.")
        current_job_ids = context["job_ids"]
        current_row_indices = context["job_source_row_indices"]
        if len(current_job_ids) != context["manifest"].selected_row_count:
            raise ValueError("Compared sample runs must keep the selected row count.")
        if current_row_indices != context["manifest"].selected_row_indices:
            raise ValueError("Compared sample runs must keep the selected row order.")
        if len(current_job_ids) != len(expected_job_ids):
            raise ValueError("Compared sample runs must have the same job count.")
        if current_job_ids != expected_job_ids:
            raise ValueError("Compared sample runs must keep the same job order and identity.")
        if current_row_indices != expected_row_indices:
            raise ValueError("Compared sample runs must keep the same row order and identity.")


def _generated_columns(run_paths: RunPaths, config: RecipeConfig) -> list[str]:
    if not config.schema_config.structured_output or not config.schema_config.schema_file:
        return ["response_text"]
    schema = load_json_schema(run_paths.schema_dir / config.schema_config.schema_file)
    return list(schema.get("properties", {}).keys())


def _generated_values(
    run_paths: RunPaths,
    config: RecipeConfig,
    manifest: JobManifest,
    generated_columns: list[str],
) -> list[Any]:
    if manifest.status == "skipped":
        return ["[SKIPPED]"] * len(generated_columns)
    if manifest.selected_attempt is None:
        if manifest.status == "failed_request":
            return ["[FAILED_REQUEST]"] * len(generated_columns)
        if manifest.status == "failed_validation":
            return ["[FAILED_VALIDATION]"] * len(generated_columns)
        return ["[PENDING]"] * len(generated_columns)

    outcome = load_attempt_outcome(run_paths, manifest.job_id, manifest.selected_attempt)
    if outcome == "unknown":
        return ["[PENDING]"] * len(generated_columns)
    if outcome == "failed_request":
        return ["[FAILED_REQUEST]"] * len(generated_columns)
    if outcome == "failed_validation" and not manifest.override_active:
        return ["[FAILED_VALIDATION]"] * len(generated_columns)
    evidence = (
        RunStorage(run_paths.root).snapshot().attempts[(manifest.job_id, manifest.selected_attempt)]
    )
    if not config.schema_config.structured_output:
        return [evidence.raw_response]
    parsed = evidence.parsed_output or {}
    return [parsed.get(column, "") for column in generated_columns]


def _style_headers(sheet: Any, source_column_count: int) -> None:
    for column_index, cell in enumerate(sheet[1], start=1):
        cell.font = Font(bold=True)
        cell.alignment = Alignment(horizontal="center")
        cell.fill = (
            SOURCE_HEADER_FILL if column_index <= source_column_count else GENERATED_HEADER_FILL
        )
