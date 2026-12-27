"""Reusable project-scoped application workflows."""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from shutil import rmtree
from typing import cast

from genmaster.app.errors import (
    ACTIVE_OR_UNCERTAIN_BATCH,
    INVALID_REQUEST,
    PROJECT_ALREADY_EXISTS,
    PROJECT_NOT_FOUND,
    RECIPE_NOT_FOUND,
    SHEET_REQUIRED,
    AppError,
)
from genmaster.app.skills import SkillDifference, installed_differences
from genmaster.csv_input import read_csv_headers
from genmaster.file_input import (
    ATTACHMENT_COLUMN,
    FOLDER_SOURCE_FIELDS,
    count_hidden_files,
    scan_folder_rows,
)
from genmaster.project.env_file import remove_project_env_key, write_project_env_key
from genmaster.project.models import ProjectConfig, RecipeGenerationConfig
from genmaster.project.paths import (
    ProjectPaths,
    normalize_workspace_name,
)
from genmaster.project.sample_sets import list_sample_sets
from genmaster.project.service import (
    ProjectScaffoldRequest,
    list_recipes,
    load_project_config,
    load_recipe_config,
    load_recipe_schema,
    scaffold_project,
    update_project_settings,
)
from genmaster.providers.keys import (
    configured_api_key_env,
    describe_api_key_source,
    needs_api_key,
)
from genmaster.runs.batch import load_batch_manifest
from genmaster.runs.locking import run_liveness
from genmaster.runs.models import RunManifest, batch_can_be_given_up, batch_owns_jobs
from genmaster.runs.storage import RunPaths, read_run_record
from genmaster.schema import answer_columns
from genmaster.suggest import command
from genmaster.table_input import SheetChoiceError, SourceTable, TableContent, read_table


class _Unset(Enum):
    VALUE = auto()


UNSET = _Unset.VALUE


@dataclass(frozen=True)
class CreateProjectRequest:
    """Inputs for creating a project and its source, without a recipe."""

    workspace_root: Path
    project_name: str
    data_path: Path | None = None
    columns: list[str] | None = None
    empty_source: bool = False
    recursive: bool = False
    # Which sheet of an .xlsx file; needed only when several hold data.
    sheet: str | None = None
    # The table at data_path when it was read before, as a preview does.
    content: TableContent | None = None


@dataclass(frozen=True)
class UpdateProjectRequest:
    """Patchable project, export, and logging settings."""

    workspace_root: Path
    project_name: str
    default_recipe: str | None | _Unset = UNSET
    default_sample_set: str | None | _Unset = UNSET
    recipe_field: str | None | _Unset = UNSET
    source_columns: list[str] | _Unset = UNSET
    generated_columns: list[str] | _Unset = UNSET
    column_order: list[str] | _Unset = UNSET
    # Added to the saved names; None removes them all.
    display_names: dict[str, str] | None | _Unset = UNSET
    console_level: str | _Unset = UNSET
    file_level: str | _Unset = UNSET
    file_path: str | _Unset = UNSET


@dataclass(frozen=True)
class ProjectSummary:
    """Compact project listing entry."""

    project_name: str
    project_root: Path
    default_recipe: str | None
    # Why this project's settings cannot be read; the other projects are still listed.
    problem: str | None = None


@dataclass(frozen=True)
class ProjectResult:
    """Result of a project create, reset, or remove operation."""

    project_name: str
    project_root: Path
    source_file: Path | None = None
    scanned_file_count: int | None = None
    hidden_file_count: int | None = None
    # What was found in the user's file; None when the source is not a table.
    table: SourceTable | None = None


@dataclass(frozen=True)
class ApiKeyStatus:
    """Credential availability without the credential value."""

    # None when the recipe names none, which only an address on this computer allows.
    variable: str | None
    is_set: bool
    source: str | None
    suffix: str | None
    env_path: Path


@dataclass(frozen=True)
class WorkspaceStatus:
    """The resolved workspace root, its on-disk existence, and its project count."""

    workspace_root: Path
    exists: bool
    project_count: int | None  # None when the workspace does not exist on disk
    # Installed copies of the operator skill that are not this version's.
    skill_differences: list[SkillDifference] = field(default_factory=list)


@dataclass(frozen=True)
class ProjectRunSummary:
    """Small summary of one recent run."""

    run_name: str
    recipe_name: str
    selected_row_count: int


@dataclass(frozen=True)
class ProjectView:
    """Complete saved project configuration and related resource names."""

    project_name: str
    project_root: Path
    config: ProjectConfig
    recipes: list[str]
    sample_sets: list[str]
    recent_production_runs: list[ProjectRunSummary]
    recent_sample_runs: list[ProjectRunSummary]


def resolve_workspace(start: Path, override: Path | None) -> Path:
    """Resolve the nearest GenMaster workspace using the fixed 0.2 rule."""

    if override is not None:
        return override.expanduser().resolve(strict=False)

    current = start.expanduser().resolve(strict=False)
    for candidate in (current, *current.parents):
        if candidate.name == "genmaster" and (candidate / "projects").is_dir():
            return candidate
        child = candidate / "genmaster"
        if child.is_dir() and _name_on_disk(child) == "genmaster":
            return child
    return current / "genmaster"


def _name_on_disk(folder: Path) -> str:
    """This existing folder's own name; a Mac's disk also finds it under other letter cases."""

    try:
        names = os.listdir(folder.parent)
    except OSError:
        return folder.name
    if folder.name in names:
        return folder.name
    return next((name for name in names if name.lower() == folder.name.lower()), folder.name)


def refuse_lookalike_workspace(workspace_root: Path) -> None:
    """Refuse to start a workspace inside another folder whose name differs only in case."""

    if not workspace_root.is_dir() or (workspace_root / "projects").is_dir():
        return
    if (name := _name_on_disk(workspace_root)) != workspace_root.name:
        raise AppError(
            INVALID_REQUEST,
            f"A folder named {name} is already here, and this disk does not tell that name from "
            f"{workspace_root.name}. Name another place with --workspace PATH.",
        )


def split_display_names(values: Iterable[str], columns: Iterable[str]) -> dict[str, str]:
    """Read COLUMN=NAME values; a column's own name can hold an equals sign."""

    known = sorted(columns, key=len, reverse=True)
    result: dict[str, str] = {}
    for value in values:
        column = next((name for name in known if value.startswith(f"{name}=")), None)
        if column is None:
            column, _, name = value.partition("=")
        else:
            name = value[len(column) + 1 :]
        if not column.strip() or not name.strip():
            raise AppError(INVALID_REQUEST, "--display-name must use COLUMN=NAME.")
        result[column.strip()] = name.strip()
    return result


def read_display_names(
    workspace_root: Path, project_name: str, values: Iterable[str]
) -> dict[str, str]:
    """Read COLUMN=NAME values against the project's columns and its recipes' responses."""

    project_root = _existing_workspace_project_root(workspace_root, project_name)
    try:
        columns = read_csv_headers(ProjectPaths.for_root(project_root).source_csv)
        for recipe in list_recipes(project_root):
            config = load_recipe_config(project_root, recipe)
            columns += answer_columns(load_recipe_schema(project_root, config))
    except (OSError, ValueError) as exc:
        raise AppError(INVALID_REQUEST, str(exc)) from exc
    return split_display_names(values, columns)


def open_table(path: Path, sheet: str | None) -> TableContent:
    """Read a user's table, with the open question about its sheet as an error of its own."""

    try:
        return read_table(path, sheet=sheet)
    except SheetChoiceError as exc:
        raise AppError(
            SHEET_REQUIRED,
            str(exc),
            details={"path": str(path), "sheets": exc.sheets, "hidden_sheets": exc.hidden},
        ) from exc


def create_project(request: CreateProjectRequest) -> ProjectResult:
    """Create one project source without creating a recipe."""

    project_name = _normalize_name(request.project_name)
    refuse_lookalike_workspace(request.workspace_root)
    project_root = _project_root(request.workspace_root, project_name)
    if (project_root / "project.yaml").exists():
        raise AppError(
            PROJECT_ALREADY_EXISTS,
            f"Project {project_name!r} already exists.",
            details={"project": project_name},
        )

    columns = list(request.columns or [])
    source_modes = sum((request.data_path is not None, bool(columns), request.empty_source))
    if source_modes != 1:
        raise AppError(
            INVALID_REQUEST,
            "Exactly one project source is required: --data, --column, or --empty-source.",
        )
    if request.recursive and (
        request.data_path is None or not request.data_path.expanduser().is_dir()
    ):
        raise AppError(INVALID_REQUEST, "--recursive is valid only with a directory source.")

    if request.sheet is not None and (
        request.data_path is None or request.data_path.expanduser().is_dir()
    ):
        raise AppError(INVALID_REQUEST, "--sheet is valid only when --data names an .xlsx file.")

    scanned_file_count: int | None = None
    hidden_file_count: int | None = None
    comma_csv: bytes | None = None
    table: SourceTable | None = None
    if request.data_path is not None:
        source = request.data_path.expanduser()
        if source.is_dir():
            rows = scan_folder_rows(source, recursive=request.recursive)
            fieldnames = FOLDER_SOURCE_FIELDS
            scanned_file_count = len(rows)
            hidden_file_count = count_hidden_files(source, recursive=request.recursive)
        elif source.is_file():
            content = request.content or open_table(source, request.sheet)
            table, fieldnames, rows = content.found, content.headers, content.rows
            comma_csv = content.comma_csv
        else:
            raise AppError(
                INVALID_REQUEST,
                f"There is no file or folder at {source}.",
                details={"path": str(source)},
            )
    else:
        normalized_columns = [column.strip() for column in columns]
        if any(not column for column in normalized_columns):
            raise AppError(INVALID_REQUEST, "Source column names must not be blank.")
        duplicates = sorted(
            {column for column in normalized_columns if normalized_columns.count(column) > 1}
        )
        if duplicates:
            raise AppError(
                INVALID_REQUEST,
                f"Source column names must be unique: {', '.join(duplicates)}.",
                details={"columns": duplicates},
            )
        reserved = [
            column for column in normalized_columns if column in {"id", ATTACHMENT_COLUMN}
        ]
        if reserved:
            raise AppError(
                INVALID_REQUEST,
                "Named columns cannot use a reserved source column: "
                f"{', '.join(reserved)}.",
                details={"columns": reserved},
            )
        fieldnames = ["id", *normalized_columns, ATTACHMENT_COLUMN]
        rows = []

    try:
        scaffold_project(
            ProjectScaffoldRequest(
                project_root=project_root,
                project_name=project_name,
                fieldnames=fieldnames,
                rows=rows,
                source_csv=comma_csv,
            )
        )
    except ValueError as exc:
        raise AppError(INVALID_REQUEST, str(exc)) from exc

    return ProjectResult(
        project_name=project_name,
        project_root=project_root,
        source_file=ProjectPaths.for_root(project_root).source_csv,
        scanned_file_count=scanned_file_count,
        hidden_file_count=hidden_file_count,
        table=table,
    )


def workspace_status(workspace_root: Path) -> WorkspaceStatus:
    """Inspect the resolved workspace without creating or modifying anything."""

    exists = workspace_root.is_dir()
    return WorkspaceStatus(
        workspace_root=workspace_root,
        exists=exists,
        project_count=len(_workspace_project_names(workspace_root)) if exists else None,
        skill_differences=installed_differences(Path.home()),
    )


def list_projects(workspace_root: Path) -> list[ProjectSummary]:
    """List projects in one resolved workspace."""

    summaries: list[ProjectSummary] = []
    for name in _workspace_project_names(workspace_root):
        project_root = _project_root(workspace_root, name)
        problem = default_recipe = None
        try:
            default_recipe = load_project_config(project_root).project.default_recipe
        except ValueError as exc:
            problem = str(exc)
        summaries.append(ProjectSummary(name, project_root, default_recipe, problem))
    return summaries


def show_project(workspace_root: Path, project: str) -> ProjectView:
    """Load the complete project view needed by presenters."""

    project_root = _existing_workspace_project_root(workspace_root, project)
    config = load_project_config(project_root)
    return ProjectView(
        project_name=config.project.name,
        project_root=project_root,
        config=config,
        recipes=list_recipes(project_root),
        sample_sets=list_sample_sets(project_root),
        recent_production_runs=_recent_runs(project_root, run_type="production"),
        recent_sample_runs=_recent_runs(project_root, run_type="sample"),
    )


def update_project(request: UpdateProjectRequest) -> ProjectView:
    """Apply an explicit project settings patch and return the saved view."""

    project_root = _existing_workspace_project_root(
        request.workspace_root, request.project_name
    )
    kwargs: dict[str, object] = {}
    for field_name in (
        "default_recipe",
        "default_sample_set",
        "recipe_field",
        "source_columns",
        "generated_columns",
        "column_order",
        "display_names",
        "console_level",
        "file_level",
        "file_path",
    ):
        value = getattr(request, field_name)
        if value is not UNSET:
            kwargs[field_name] = value
    try:
        if "display_names" in kwargs:
            added = cast("dict[str, str] | None", request.display_names)
            saved = load_project_config(project_root).export.display_names
            kwargs["display_names"] = {} if added is None else {**saved, **added}
        update_project_settings(project_root, **kwargs)  # type: ignore[arg-type]
    except ValueError as exc:
        raise AppError(INVALID_REQUEST, str(exc)) from exc
    return show_project(request.workspace_root, request.project_name)


def _refuse_work_in_progress(project_root: Path) -> None:
    """Refuse to delete a project whose requests or batch could still return paid answers."""

    project = project_root.name
    for run_file in sorted(ProjectPaths.for_root(project_root).runs_dir.glob("*/run.json")):
        run_root = run_file.parent
        name = run_root.name
        if run_liveness(run_root)["lock_held"]:
            raise AppError(
                INVALID_REQUEST,
                f"Nothing was deleted: run {name} is still working, and its responses would be "
                f"lost. If it is sending, stop it with "
                f"`{command('run', 'stop', project, name)}`. Then "
                "repeat this command.",
                details={"project": project, "run": name},
            )
        try:
            batch = load_batch_manifest(RunPaths.for_root(run_root))
        except ValueError:
            # A damaged record cannot be collected either, and deleting it is one way out.
            continue
        if batch is None or batch.state in {"preparing", "prepared"}:
            continue
        if batch_owns_jobs(batch) and not batch_can_be_given_up(batch):
            raise AppError(
                ACTIVE_OR_UNCERTAIN_BATCH,
                f"Nothing was deleted: the provider may still hold the batch of run {name}, "
                "and its responses would be lost. Collect it first with "
                f"`{command('run', 'batch-collect', project, name)}`, then repeat this command.",
                details={"project": project, "run": name, "batch_state": batch.state},
            )


def reset_project(workspace_root: Path, project: str) -> ProjectResult:
    """Remove transient run and comparison artifacts from a project."""

    project_root = _existing_workspace_project_root(workspace_root, project)
    project_paths = ProjectPaths.for_root(project_root)
    _refuse_work_in_progress(project_root)
    for path in (project_paths.runs_dir, project_paths.compare_dir):
        if path.exists():
            rmtree(path)
    return ProjectResult(project_name=project_root.name, project_root=project_root)


def remove_project(workspace_root: Path, project: str) -> ProjectResult:
    """Remove one project and all of its artifacts."""

    project_root = _existing_workspace_project_root(workspace_root, project)
    _refuse_work_in_progress(project_root)
    rmtree(project_root)
    return ProjectResult(project_name=project_root.name, project_root=project_root)


def is_credential_configured(
    generation: RecipeGenerationConfig, *, env_path: Path | None
) -> bool:
    """Whether the recipe has the key it needs, or needs none, without building a client."""

    return credential_source(generation, env_path=env_path) is not None


def credential_source(
    generation: RecipeGenerationConfig, *, env_path: Path | None
) -> str | None:
    """Where the recipe's key would come from: "project", "environment", or None.

    "not_needed" is a recipe that names no key, for an address on this computer.
    """

    source, _suffix = describe_api_key_source(generation, env_path=env_path)
    if source is None:
        return None if needs_api_key(generation) else "not_needed"
    return _KEY_SOURCES[source]


_KEY_SOURCES = {"project .env": "project", "process environment": "environment"}


def load_api_key_status(
    workspace_root: Path, project: str, recipe: str
) -> ApiKeyStatus:
    """Describe the active key source for a saved recipe."""

    project_root = _existing_workspace_project_root(workspace_root, project)
    recipe_file = ProjectPaths.for_root(project_root).recipe_config_file(recipe)
    if not recipe_file.exists():
        raise AppError(
            RECIPE_NOT_FOUND,
            f"Recipe {recipe!r} does not exist in project {project!r}.",
            details={
                "project": project,
                "recipe": recipe,
                "candidates": list_recipes(project_root),
            },
        )
    generation = load_recipe_config(project_root, recipe).generation
    variable = configured_api_key_env(generation)
    source, suffix = describe_api_key_source(generation, env_path=project_root / ".env")
    return ApiKeyStatus(
        variable=variable,
        is_set=source is not None,
        source=_KEY_SOURCES[source] if source is not None else None,
        suffix=suffix,
        env_path=project_root / ".env",
    )


def store_project_api_key(
    workspace_root: Path, project: str, variable: str, value: str
) -> ApiKeyStatus:
    """Store one project-scoped API key and return its safe status."""

    project_root = _existing_workspace_project_root(workspace_root, project)
    normalized_variable = variable.strip()
    if not normalized_variable:
        raise AppError(INVALID_REQUEST, "API key environment variable is required.")
    try:
        write_project_env_key(project_root / ".env", var_name=normalized_variable, value=value)
    except ValueError as exc:
        raise AppError(INVALID_REQUEST, str(exc)) from exc
    return ApiKeyStatus(
        variable=normalized_variable,
        is_set=True,
        source="project",
        suffix=value.strip()[-4:],
        env_path=project_root / ".env",
    )


def remove_project_api_key(
    workspace_root: Path, project: str, variable: str
) -> ApiKeyStatus:
    """Remove one stored project key and report any environment fallback."""

    project_root = _existing_workspace_project_root(workspace_root, project)
    normalized_variable = variable.strip()
    if not normalized_variable:
        raise AppError(INVALID_REQUEST, "API key environment variable is required.")
    remove_project_env_key(project_root / ".env", var_name=normalized_variable)
    fallback = os.getenv(normalized_variable)
    suffix = fallback.strip()[-4:] if fallback and fallback.strip() else None
    return ApiKeyStatus(
        variable=normalized_variable,
        is_set=suffix is not None,
        source="environment" if suffix is not None else None,
        suffix=suffix,
        env_path=project_root / ".env",
    )


def project_name_problem(name: str) -> str | None:
    """Why a new project cannot have this name, for a prompt to say at once."""

    try:
        normalize_workspace_name(name, label="Project")
    except ValueError as exc:
        return str(exc)
    return None


def _normalize_name(name: str) -> str:
    try:
        return normalize_workspace_name(name, label="Project")
    except ValueError as exc:
        raise AppError(INVALID_REQUEST, str(exc)) from exc


def _project_root(workspace_root: Path, project: str) -> Path:
    return workspace_root / "projects" / _normalize_name(project)


def _workspace_project_names(workspace_root: Path) -> list[str]:
    projects_dir = workspace_root / "projects"
    if not projects_dir.exists():
        return []
    return sorted(
        path.name
        for path in projects_dir.iterdir()
        if path.is_dir() and (path / "project.yaml").exists()
    )


def _existing_workspace_project_root(workspace_root: Path, project: str) -> Path:
    project_root = _project_root(workspace_root, project)
    if (project_root / "project.yaml").exists():
        return project_root
    candidates = _workspace_project_names(workspace_root)
    raise AppError(
        PROJECT_NOT_FOUND,
        f"Project {project!r} does not exist in workspace {workspace_root}.",
        details={
            "project": project,
            "candidates": candidates,
            "candidate_count": len(candidates),
        },
    )


def _recent_runs(project_root: Path, *, run_type: str) -> list[ProjectRunSummary]:
    runs_dir = ProjectPaths.for_root(project_root).runs_dir
    if not runs_dir.exists():
        return []

    recent: list[ProjectRunSummary] = []
    for run_root in sorted(path for path in runs_dir.iterdir() if path.is_dir()):
        manifest_file = RunPaths.for_root(run_root).manifest_file
        if not manifest_file.exists():
            continue
        manifest = RunManifest.model_validate(read_run_record(run_root))
        if manifest.run_type != run_type:
            continue
        recent.append(
            ProjectRunSummary(
                run_name=manifest.run_name,
                recipe_name=manifest.recipe_name,
                selected_row_count=manifest.selected_row_count,
            )
        )
    return recent[-5:]
