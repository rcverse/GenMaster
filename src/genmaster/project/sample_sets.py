"""Canonical durable sample-set creation and lookup services."""

from __future__ import annotations

import csv
import math
import os
import random
import shutil
import tempfile
from dataclasses import dataclass
from io import StringIO
from pathlib import Path

from genmaster.csv_input import compute_csv_hash, load_source_rows, read_csv_headers
from genmaster.io import atomic_write_text, utc_now
from genmaster.project.models import SampleSetManifest
from genmaster.project.paths import (
    ProjectPaths,
    atomic_write_yaml,
    normalize_workspace_name,
    read_yaml_file,
)
from genmaster.runs.locking import project_mutation_lock


@dataclass(frozen=True)
class SampleSetCreateRequest:
    """Inputs required to create a durable sample set."""

    project_root: Path
    sample_set_name: str
    row_count: int | None = None
    percent: float | None = None
    seed: int | None = None


@dataclass(frozen=True)
class SampleSetPreview:
    """Preview details for a proposed sample selection."""

    selection_mode: str
    selected_row_count: int
    selected_row_indices: list[int]


def preview_sample_set_selection(
    *,
    project_root: Path,
    row_count: int | None,
    percent: float | None,
    seed: int | None,
) -> SampleSetPreview:
    """Preview the selected row indices without writing artifacts."""

    project_paths = ProjectPaths.for_root(project_root)
    rows = load_source_rows(project_paths.source_csv)
    selection_mode, selection_count = _resolve_selection_request(
        total_rows=len(rows),
        row_count=row_count,
        percent=percent,
    )
    selected_row_indices = _select_row_indices(
        total_rows=len(rows),
        selection_count=selection_count,
        seed=seed,
    )
    return SampleSetPreview(
        selection_mode=selection_mode,
        selected_row_count=len(selected_row_indices),
        selected_row_indices=selected_row_indices,
    )


def create_sample_set(request: SampleSetCreateRequest) -> SampleSetManifest:
    """Persist a sample set while serializing project-level mutations."""

    with project_mutation_lock(request.project_root):
        return _create_sample_set(request)


def _create_sample_set(request: SampleSetCreateRequest) -> SampleSetManifest:
    """Persist sample-set metadata and a materialized subset CSV."""

    sample_set_name = normalize_workspace_name(request.sample_set_name, label="Sample set")
    project_paths = ProjectPaths.for_root(request.project_root)
    sample_set_root = project_paths.sample_set_root(sample_set_name)
    if sample_set_root.exists():
        raise ValueError(f"Sample set {sample_set_name!r} already exists.")
    rows = load_source_rows(project_paths.source_csv)
    headers = read_csv_headers(project_paths.source_csv)
    preview = preview_sample_set_selection(
        project_root=request.project_root,
        row_count=request.row_count,
        percent=request.percent,
        seed=request.seed,
    )
    sample_set = SampleSetManifest(
        name=sample_set_name,
        created_at=utc_now(),
        source_file="source.csv",
        source_file_hash=compute_csv_hash(project_paths.source_csv),
        selection_mode=preview.selection_mode,  # type: ignore[arg-type]
        requested_rows=request.row_count,
        requested_percent=request.percent,
        seed=request.seed,
        selected_row_count=preview.selected_row_count,
        selected_row_indices=preview.selected_row_indices,
    )

    project_paths.sample_sets_dir.mkdir(parents=True, exist_ok=True)
    staging_root = Path(
        tempfile.mkdtemp(
            prefix=f".genmaster-sample-set-{sample_set_name}.tmp-",
            dir=project_paths.root,
        )
    )
    try:
        atomic_write_yaml(
            staging_root / "sample_set.yaml",
            {"sample_set": sample_set.model_dump(mode="json")},
        )
        _write_subset_csv(
            path=staging_root / "subset.csv",
            headers=headers,
            rows=rows,
            selected_row_indices=preview.selected_row_indices,
        )
        if sample_set_root.exists():
            raise ValueError(f"Sample set {sample_set_name!r} already exists.")
        os.rename(staging_root, sample_set_root)
    except BaseException:
        if staging_root.exists():
            shutil.rmtree(staging_root)
        raise
    return sample_set


def list_sample_sets(project_root: Path) -> list[str]:
    """List persisted sample-set names in sorted order."""

    project_paths = ProjectPaths.for_root(project_root)
    if not project_paths.sample_sets_dir.exists():
        return []
    return sorted(
        path.name for path in project_paths.sample_sets_dir.iterdir() if path.is_dir()
    )


def load_sample_set(project_root: Path, sample_set_name: str) -> SampleSetManifest:
    """Load one persisted sample set from disk."""

    project_paths = ProjectPaths.for_root(project_root)
    normalized_name = normalize_workspace_name(sample_set_name, label="Sample set")
    payload = read_yaml_file(project_paths.sample_set_file(normalized_name))
    return SampleSetManifest.model_validate(payload["sample_set"])


def _resolve_selection_request(
    *,
    total_rows: int,
    row_count: int | None,
    percent: float | None,
) -> tuple[str, int]:
    if total_rows <= 0:
        raise ValueError("Source CSV must contain at least one data row.")

    if (row_count is None) == (percent is None):
        raise ValueError("Provide exactly one of row_count or percent.")

    if row_count is not None:
        if row_count < 1:
            raise ValueError("Row count must be at least 1.")
        if row_count > total_rows:
            raise ValueError(f"Row count must be between 1 and {total_rows}.")
        return "random_rows", row_count

    assert percent is not None
    if percent <= 0 or percent > 100:
        raise ValueError("Percent must be greater than 0 and at most 100.")
    selected = max(1, math.floor(total_rows * (percent / 100)))
    return "random_percent", selected


def _select_row_indices(*, total_rows: int, selection_count: int, seed: int | None) -> list[int]:
    rng = random.Random(seed)
    return sorted(rng.sample(range(total_rows), selection_count))


def _write_subset_csv(
    *,
    path: Path,
    headers: list[str],
    rows: list[dict[str, str]],
    selected_row_indices: list[int],
) -> None:
    handle = StringIO(newline="")
    writer = csv.DictWriter(handle, fieldnames=headers)
    writer.writeheader()
    for row_index in selected_row_indices:
        writer.writerow(rows[row_index])
    atomic_write_text(path, handle.getvalue())
