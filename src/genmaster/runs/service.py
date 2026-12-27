"""Run creation and freeze helpers for project-first execution."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import tempfile
import unicodedata
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace
from pathlib import Path
from shutil import copy2
from typing import Any, Literal

from genmaster.csv_input import (
    compute_csv_hash,
    load_source_rows,
    read_csv_headers,
)
from genmaster.errors import (
    AmbiguousRunError,
    ContractVersionError,
    ExecutionFingerprintMismatchError,
    NoProductionRunsError,
    RunTypeMismatchError,
    UnknownRunError,
)
from genmaster.io import utc_now
from genmaster.project.models import SampleSetManifest
from genmaster.project.paths import (
    ProjectPaths,
    atomic_write_yaml,
    resolve_safe_workspace_relative_path,
)
from genmaster.project.sample_sets import load_sample_set
from genmaster.project.service import load_project_config, load_recipe_config
from genmaster.providers.registry import resolve_generation_endpoint
from genmaster.runs.locking import project_mutation_lock
from genmaster.runs.models import JobManifest, RunManifest
from genmaster.runs.storage import (
    RunPaths,
    RunStorage,
    published_run_roots,
    read_run_record,
    write_run_record,
)
from genmaster.suggest import command

RunType = Literal["production", "sample"]

# The parameter contract version runs are stamped with. v4 defaults to three additional
# provider calls for eligible retries. A run whose manifest version differs refuses dispatch
# with a create-a-new-run remedy. Manifests written before the marker existed read as v1.
CURRENT_PARAMETER_CONTRACT_VERSION = 4


def ensure_current_contract_version(manifest: RunManifest, *, project_name: str) -> None:
    """Refuse dispatch of a run frozen under a different parameter contract.

    Reading is never gated: the run stays inspectable and exportable, and an
    already-submitted batch still reconciles. Only dispatch/resume consults this.
    """

    if manifest.parameter_contract_version == CURRENT_PARAMETER_CONTRACT_VERSION:
        return
    new_run = command("run", "start", project_name, "--recipe", manifest.recipe_name, "--dry-run")
    raise ContractVersionError(
        f"Run {manifest.run_name!r} was frozen under parameter contract "
        f"v{manifest.parameter_contract_version}; this GenMaster dispatches "
        f"v{CURRENT_PARAMETER_CONTRACT_VERSION}. Its jobs and artifacts stay readable "
        "and exportable, but the frozen configuration is never reinterpreted under "
        f"newer rules: create a new run from the recipe with `{new_run}`, "
        "then apply the saved preview after approval.",
        project_name=project_name,
        run_name=manifest.run_name,
    )


@dataclass(frozen=True)
class RunCreateRequest:
    """Inputs required to create a frozen run workspace."""

    project_root: Path
    recipe_name: str
    run_type: RunType
    run_name: str
    sample_set_name: str | None
    label: str | None = None
    plan_id: str | None = None
    creation_intent_fingerprint: str | None = None
    creation_invocation: dict[str, Any] | None = None
    approval: dict[str, Any] | None = None
    execution_mode: Literal["sync", "batch"] = "sync"
    # Raises when the project in this folder differs from the approved one. It is given the
    # private copy that the run is made from, before anything is made.
    still_approved: Callable[[Path], None] | None = None


@dataclass(frozen=True)
class RowRecipeResolution:
    """How a run's selected rows map to recipes via the project's recipe column.

    recipe_field is None when the column is unset or the run is a sample run: every
    row uses the default recipe and nothing about the run layout changes.
    """

    recipe_field: str | None
    # source_row_index -> raw stripped cell value; None means blank (use the default).
    cells: dict[int, str | None]
    # Distinct resolved recipe names that exist on disk (blank cells count as the
    # default), sorted.
    known: list[str]
    # Distinct raw cell values naming a recipe that does not exist, sorted.
    unknown: list[str]


def resolve_row_recipes(
    project_root: Path,
    *,
    default_recipe: str,
    selected_row_indices: list[int],
    run_type: RunType,
) -> RowRecipeResolution:
    """Resolve which recipe each selected row names via the project's recipe column.

    Sample runs ignore the column entirely: `sample --recipe A --recipe B` compares
    recipes on identical rows, and a per-row override would destroy the comparison.
    """

    project_paths = ProjectPaths.for_root(project_root)
    project_config = load_project_config(project_root)
    recipe_field = project_config.project.recipe_field
    if run_type != "production" or recipe_field is None:
        return RowRecipeResolution(recipe_field=None, cells={}, known=[], unknown=[])
    if project_config.project.default_recipe is None:
        raise ValueError(
            f"Per-row recipes are on (column {recipe_field!r}) but the project has no "
            "default recipe for blank cells to fall back to."
        )
    headers = read_csv_headers(project_paths.source_csv)
    if recipe_field not in headers:
        available = ", ".join(headers) if headers else "-"
        raise ValueError(
            f"Recipe column {recipe_field!r} is missing from the source CSV. "
            f"Available headers: {available}."
        )
    source_rows = load_source_rows(project_paths.source_csv)
    cells = {
        index: (source_rows[index].get(recipe_field, "").strip() or None)
        for index in selected_row_indices
    }
    resolved_names = {cell or default_recipe for cell in cells.values()}
    known = sorted(
        name for name in resolved_names if project_paths.recipe_config_file(name).exists()
    )
    unknown = sorted({cell for cell in cells.values() if cell is not None} - set(known))
    return RowRecipeResolution(
        recipe_field=recipe_field,
        cells=cells,
        known=known,
        unknown=unknown,
    )


def fingerprint_intent(intent: object) -> str:
    """Canonical JSON identity for one complete spend-bearing invocation."""
    return hashlib.sha256(
        json.dumps(intent, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()
    ).hexdigest()


def canonical_creation_intent(
    project_root: Path,
    *,
    recipe_name: str,
    invocation: dict[str, Any],
    run_type: RunType = "production",
    sample_set_name: str | None = None,
) -> str:
    paths = ProjectPaths.for_root(project_root)
    rows = load_source_rows(paths.source_csv)
    resolution = resolve_row_recipes(
        project_root,
        default_recipe=recipe_name,
        selected_row_indices=list(range(len(rows))),
        run_type=run_type,
    )
    names = sorted(set(resolution.known) | {recipe_name})
    recipes = {}
    for name in names:
        recipes[name] = {
            "config": load_recipe_config(project_root, name).model_dump(mode="json", by_alias=True),
            "assets": _recipe_assets(paths.recipe_root(name)),
        }
    return fingerprint_intent(
        {
            "invocation": invocation,
            "source": paths.source_csv.read_bytes().hex(),
            "recipes": recipes,
            "recipe_field": resolution.recipe_field,
            "row_recipes": resolution.cells,
            "run_type": run_type,
            "sample_set": load_sample_set(project_root, sample_set_name).model_dump(mode="json")
            if sample_set_name
            else None,
            "parameter_contract_version": CURRENT_PARAMETER_CONTRACT_VERSION,
        }
    )


def _recipe_assets(root: Path) -> dict[str, str]:
    """Everything in a recipe's folder but its configuration, by its place there.

    A linked folder counts as the folder it leads to, whose files are listed at their own place.
    """
    assets = {}
    for path in sorted(root.rglob("*")):
        if path.is_file():
            if path != root / "recipe.yaml":
                assets[str(path.relative_to(root))] = path.read_bytes().hex()
        elif path.is_symlink() and (inside := _inside(root, path)) is not None:
            assets[str(path.relative_to(root))] = f"-> {inside}"
    return assets


def _inside(root: Path, link: Path) -> Path | None:
    """Where in this folder a link leads, or None when it leads out of it or to nothing."""
    target, root = link.resolve(), root.resolve()
    return target.relative_to(root) if target.exists() and target.is_relative_to(root) else None


def find_plan_run(project_roots: list[Path], *, plan_id: str, fingerprint: str) -> Path | None:
    for project_root in project_roots:
        for run_root in list_run_roots(project_root, run_type="production") + list_run_roots(
            project_root, run_type="sample"
        ):
            manifest = RunManifest.model_validate(read_run_record(run_root))
            if manifest.plan_id == plan_id:
                if manifest.creation_intent_fingerprint != fingerprint:
                    raise ValueError(
                        f"Plan {plan_id!r} already "
                        "identifies a different creation intent. Use its existing run, "
                        "or preview a new plan for a new spend."
                    )
                return run_root
    return None


@dataclass(frozen=True)
class RunCreation:
    run_root: Path
    created: bool


def create_run_once(
    request: RunCreateRequest,
    *,
    reuse_only: bool = False,
    before_publish: Callable[[Path], None] | None = None,
) -> RunCreation:
    """Lookup and atomic publication share the project mutation lock."""
    with project_mutation_lock(request.project_root):
        if request.plan_id is not None:
            if not request.plan_id.strip() or request.creation_intent_fingerprint is None:
                raise ValueError("Plan creation requires an ID and creation intent fingerprint.")
            if request.creation_invocation is not None:
                current = canonical_creation_intent(
                    request.project_root,
                    recipe_name=request.recipe_name,
                    invocation=request.creation_invocation,
                    run_type=request.run_type,
                    sample_set_name=request.sample_set_name,
                )
                if current != request.creation_intent_fingerprint:
                    raise ValueError(
                        "Creation intent changed after planning; preview the current "
                        "inputs before starting."
                    )
            existing = find_plan_run(
                [request.project_root],
                plan_id=request.plan_id,
                fingerprint=request.creation_intent_fingerprint,
            )
            if existing is not None:
                if before_publish:
                    before_publish(existing)
                return RunCreation(existing, False)
        if reuse_only:
            raise ValueError(
                "The previously matched keyed run no longer exists. "
                "Preview a new creation with --dry-run and apply it after approval."
            )
        # Names come from a clock with one-second steps, so settle on a free one here, under
        # the lock, before anything records where this run will be.
        request = replace(
            request, run_name=free_run_name(request.project_root, request.run_name)
        )
        if before_publish:
            before_publish(request.project_root / "runs" / request.run_name)
        return RunCreation(_create_run(request), True)


def _on_disk(name: str) -> str:
    """One key for the names a disk may take for the same: letter cases and ways to write é."""
    return unicodedata.normalize("NFC", unicodedata.normalize("NFC", name).casefold())


def free_run_name(project_root: Path, wanted: str, *, beside: Iterable[str] = ()) -> str:
    """The wanted name, with a number after it when a run already has it, or one of ``beside``.

    It is the name of the run's folder, as ``ProjectPaths`` writes it.
    """

    paths = ProjectPaths.for_root(project_root)
    promised = {_on_disk(name) for name in beside}
    wanted = paths.run_root(wanted).name
    name, counter = wanted, 2
    while _on_disk(name) in promised or paths.run_root(name).exists():
        name, counter = f"{wanted}-{counter}", counter + 1
    return name


def create_run(request: RunCreateRequest) -> Path:
    """Create a run while serializing project-level workspace mutations."""

    return create_run_once(request).run_root


def ensure_source_has_rows(source_csv: Path, row_count: int) -> None:
    """Refuse a source with a header and no rows; no run can be planned or created from it."""

    if row_count == 0:
        raise ValueError(
            f"Source CSV {source_csv} has no rows yet. "
            "Fill in one row per item you want generated, then preview again with --dry-run."
        )


def _private_inputs(project_root: Path, folder: Path) -> ProjectPaths:
    """A copy of everything a run is made from, which no edit to the project can reach.

    What is checked against the approval and what is frozen are then the same files.
    """
    project = ProjectPaths.for_root(project_root)
    # Errors name the project after its folder.
    copy = ProjectPaths.for_root(folder / project_root.name)
    copy.inputs_dir.mkdir(parents=True)
    shutil.copy2(project.project_file, copy.project_file)
    shutil.copy2(project.source_csv, copy.source_csv)
    if project.sample_sets_dir.is_dir():
        shutil.copytree(project.sample_sets_dir, copy.sample_sets_dir)
    shutil.copytree(project.recipes_dir, copy.recipes_dir, symlinks=True)
    # This walk does not enter a linked folder, so it never reaches a file outside the copy.
    for link in [path for path in copy.recipes_dir.rglob("*") if path.is_symlink()]:
        if link.parent != copy.recipes_dir:  # A linked recipe is refused where it is used.
            _keep_link_inside(link, project.recipes_dir, copy.recipes_dir)
    return copy


def _keep_link_inside(link: Path, recipes: Path, copied: Path) -> None:
    """Give a copied link the file it leads to, or the copy of the folder it leads to.

    One that leads out of its recipe stays as it is, and is refused as it is in the project. Only
    a recipe's configuration may come from anywhere.
    """
    place = link.relative_to(copied)
    recipe, original = place.parts[0], recipes / place
    inside = _inside(recipes / recipe, original)
    if original.is_file() and (inside is not None or place == Path(recipe, "recipe.yaml")):
        link.unlink()
        shutil.copy2(original, link)
    elif inside is not None:
        link.unlink()
        link.symlink_to((copied / recipe / inside).resolve(), target_is_directory=True)


def _create_run(request: RunCreateRequest) -> Path:
    """Create a run workspace with frozen assets and selected source rows.

    Attachments are deliberately not part of it -- they stay where the operator put them.
    """

    project = ProjectPaths.for_root(request.project_root)
    run_root = project.run_root(request.run_name)
    if run_root.exists():
        raise ValueError(f"Run {request.run_name!r} already exists.")
    project.runs_dir.mkdir(parents=True, exist_ok=True)
    # Among the runs, where a workspace's .gitignore covers what a crash would leave. One folder
    # down from a run, nothing takes it for one.
    with tempfile.TemporaryDirectory(prefix=".genmaster-", dir=project.runs_dir) as folder:
        inputs = _private_inputs(request.project_root, Path(folder) / "inputs")
        if request.still_approved is not None:
            request.still_approved(inputs.root)
        return _freeze_run(request, inputs, Path(folder) / "run", run_root)


def _freeze_run(
    request: RunCreateRequest, project_paths: ProjectPaths, staging_root: Path, run_root: Path
) -> Path:
    """Build the run out of sight, from these inputs, and publish it by renaming."""

    recipe_config = load_recipe_config(project_paths.root, request.recipe_name)
    source_rows = load_source_rows(project_paths.source_csv)
    ensure_source_has_rows(project_paths.source_csv, len(source_rows))
    selected_row_indices = _resolve_selected_row_indices(
        request, project_paths.root, total_rows=len(source_rows)
    )
    resolution = resolve_row_recipes(
        project_paths.root,
        default_recipe=request.recipe_name,
        selected_row_indices=selected_row_indices,
        run_type=request.run_type,
    )
    job_ids = {
        source_row_index: f"{job_number:04d}"
        for job_number, source_row_index in enumerate(selected_row_indices, start=1)
    }

    # Decide the freeze layout. A single-recipe run — no recipe column, or every row
    # resolving to one existing recipe — keeps today's exact layout; when that one
    # recipe is not the default, the run simply IS a single-recipe run of it.
    freeze_recipe_name = request.recipe_name
    run_recipe_names: list[str] = []
    job_recipe_names: dict[int, str | None] = {}
    if resolution.recipe_field is not None:
        if len(resolution.known) == 1 and not resolution.unknown:
            freeze_recipe_name = resolution.known[0]
            if freeze_recipe_name != request.recipe_name:
                recipe_config = load_recipe_config(project_paths.root, freeze_recipe_name)
        else:
            # The default recipe is always frozen into a multi-recipe run: blank cells
            # resolve to it at execution time.
            run_recipe_names = sorted(set(resolution.known) | {request.recipe_name})
            job_recipe_names = dict(resolution.cells)

    staging_root.mkdir(mode=0o700)  # A run holds the data, and is its owner's alone to read.
    store = RunStorage(staging_root)
    names = run_recipe_names or [freeze_recipe_name]
    for name in names:
        config = (
            recipe_config
            if name == freeze_recipe_name
            else load_recipe_config(project_paths.root, name)
        )
        frozen_config = config.model_copy(
            deep=True,
            update={"generation": resolve_generation_endpoint(config.generation)},
        )
        atomic_write_yaml(
            store.recipe_config_file(name),
            frozen_config.model_dump(mode="json", by_alias=True),
        )
        _copy_recipe_assets(project_paths, store, name, frozen_config)
    job_manifests = [
        JobManifest(
            job_id=job_ids[source_row_index],
            source_row_index=source_row_index,
            source_row_data=source_rows[source_row_index],
            recipe_name=job_recipe_names.get(source_row_index),
        )
        for source_row_index in selected_row_indices
    ]
    manifest = RunManifest(
        run_name=request.run_name,
        approval=request.approval,
        execution_mode=request.execution_mode,
        plan_id=request.plan_id,
        creation_intent_fingerprint=request.creation_intent_fingerprint,
        run_type=request.run_type,
        recipe_name=freeze_recipe_name,
        recipe_names=run_recipe_names,
        label=request.label,
        source_file="source.csv",
        source_file_hash=compute_csv_hash(project_paths.source_csv),
        sample_set_name=request.sample_set_name,
        total_source_rows=len(source_rows),
        selected_row_count=len(selected_row_indices),
        selected_row_indices=selected_row_indices,
        created_at=utc_now(),
        first_execution_at=None,
        execution_fingerprint=None,
        parameter_contract_version=CURRENT_PARAMETER_CONTRACT_VERSION,
        job_counts={"pending": len(job_manifests)},
    )
    values = manifest.model_dump(mode="json")
    values["source_headers"] = read_csv_headers(project_paths.source_csv)
    store.initialize(values, [job.model_dump(mode="json") for job in job_manifests])
    if run_root.exists():
        raise ValueError(f"Run {request.run_name!r} already exists.")
    os.rename(staging_root, run_root)
    RunStorage._sync_directory(run_root.parent)
    RunStorage._sync_directory(request.project_root)
    return run_root


def list_run_roots(project_root: Path, *, run_type: RunType) -> list[Path]:
    """List run roots of one type in sorted order."""

    return [
        root
        for root in published_run_roots(project_root)
        if read_run_record(root)["run_type"] == run_type
    ]


def list_production_run_roots(project_root: Path) -> list[Path]:
    """List production-run roots in sorted order."""

    return list_run_roots(project_root, run_type="production")


def list_sample_run_roots(project_root: Path) -> list[Path]:
    """List sample-run roots in sorted order."""

    return list_run_roots(project_root, run_type="sample")


def resolve_production_run_root(
    project_root: Path,
    *,
    requested_run_name: str | None,
) -> tuple[Path, str]:
    """Resolve one production run root, raising when the choice is ambiguous."""

    project_paths = ProjectPaths.for_root(project_root)
    if requested_run_name is not None:
        run_root = project_paths.run_root(requested_run_name)
        if not run_root.exists():
            raise UnknownRunError(project_name=project_root.name, run_name=requested_run_name)
        manifest = RunManifest.model_validate(read_run_record(run_root))
        if manifest.run_type != "production":
            raise RunTypeMismatchError(
                project_name=project_root.name,
                run_name=requested_run_name,
                run_type=manifest.run_type,
            )
        return run_root, f"Using requested production run '{requested_run_name}'."

    production_runs = list_production_run_roots(project_root)
    if not production_runs:
        raise NoProductionRunsError()
    if len(production_runs) == 1:
        only_run = production_runs[0]
        return only_run, f"Using the only production run '{only_run.name}'."
    raise AmbiguousRunError(
        run_names=[run_root.name for run_root in production_runs],
        project_name=project_root.name,
    )


def freeze_run(run_root: Path, *, executed_at: str | None = None) -> None:
    """Persist the first execution timestamp and integrity fingerprint."""

    run_paths = RunPaths.for_root(run_root)
    manifest = RunManifest.model_validate(read_run_record(run_paths.root))
    manifest.first_execution_at = executed_at or utc_now()
    manifest.execution_fingerprint = _compute_execution_fingerprint(run_paths)
    write_run_record(run_paths.root, manifest.model_dump(mode="json"))


def validate_run_fingerprint(run_root: Path) -> None:
    """Fail fast when frozen run assets drift out of band."""

    run_paths = RunPaths.for_root(run_root)
    payload = read_run_record(run_paths.root)
    execution_fingerprint = payload.get("execution_fingerprint")
    if execution_fingerprint is None:
        return
    current = _compute_execution_fingerprint(run_paths)
    if current != execution_fingerprint:
        raise ExecutionFingerprintMismatchError("Run assets changed after freeze.")


def _resolve_selected_row_indices(
    request: RunCreateRequest, project_root: Path, *, total_rows: int
) -> list[int]:
    if request.run_type == "production":
        return list(range(total_rows))
    if request.sample_set_name is None:
        raise ValueError("Sample runs require a sample set name.")
    sample_set = load_sample_set(project_root, request.sample_set_name)
    check_sample_set_is_current(project_root, sample_set)
    return sample_set.selected_row_indices


def _sample_set_command(project: str, rows: int) -> str:
    return command("sample-set", "create", project, "NAME", "--rows", rows)


def check_sample_set_is_current(project_root: Path, sample_set: SampleSetManifest) -> None:
    """A sample set locks rows by position, so it is only valid for the data it was made from."""

    source_csv = ProjectPaths.for_root(project_root).source_csv
    if sample_set.source_file_hash != compute_csv_hash(source_csv):
        raise ValueError(
            f"Sample set {sample_set.name!r} no longer matches the project's data, which has "
            "changed since. Make a new one with "
            f"`{_sample_set_command(project_root.name, sample_set.selected_row_count)}`, then "
            "preview again."
        )


def _copy_recipe_assets(
    project_paths: ProjectPaths,
    store: RunStorage,
    recipe_name: str,
    recipe_config,
) -> None:
    recipe_root = project_paths.recipe_root(recipe_name)
    if recipe_config.prompt.system_prompt_file:
        _copy_recipe_asset(
            recipe_root,
            store.recipe_asset_dir(recipe_name, "prompts"),
            recipe_config.prompt.system_prompt_file,
            source_workspace_root=project_paths.root,
            target_workspace_root=store.root,
        )
    if recipe_config.prompt.user_suffix_file:
        _copy_recipe_asset(
            recipe_root,
            store.recipe_asset_dir(recipe_name, "prompts"),
            recipe_config.prompt.user_suffix_file,
            source_workspace_root=project_paths.root,
            target_workspace_root=store.root,
        )
    if recipe_config.prompt.prompt_file:
        _copy_recipe_asset(
            recipe_root,
            store.recipe_asset_dir(recipe_name, "prompts"),
            recipe_config.prompt.prompt_file,
            source_workspace_root=project_paths.root,
            target_workspace_root=store.root,
        )
    if recipe_config.schema_config.schema_file:
        _copy_recipe_asset(
            recipe_root,
            store.recipe_asset_dir(recipe_name, "schema"),
            recipe_config.schema_config.schema_file,
            source_workspace_root=project_paths.root,
            target_workspace_root=store.root,
        )


def _copy_recipe_asset(
    recipe_root: Path,
    target_dir: Path,
    filename: str,
    *,
    source_workspace_root: Path,
    target_workspace_root: Path,
) -> None:
    source_path = resolve_safe_workspace_relative_path(
        recipe_root,
        filename,
        boundary_label="recipe assets",
        workspace_root=source_workspace_root,
    )
    target_path = resolve_safe_workspace_relative_path(
        target_dir,
        filename,
        boundary_label="run assets",
        workspace_root=target_workspace_root,
    )
    target_path.parent.mkdir(parents=True, exist_ok=True)
    copy2(source_path, target_path)


def _compute_execution_fingerprint(run_paths: RunPaths) -> str:
    return fingerprint_intent(RunStorage(run_paths.root).frozen_fingerprint_payload())
