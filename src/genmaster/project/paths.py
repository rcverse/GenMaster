"""Canonical project and run path helpers."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from genmaster.io import atomic_write_json, atomic_write_yaml, read_json_file, read_yaml_file

__all__ = [
    "ProjectPaths",
    "atomic_write_json",
    "atomic_write_yaml",
    "list_projects",
    "existing_project_root",
    "project_root",
    "read_json_file",
    "read_yaml_file",
    "normalize_workspace_name",
    "resolve_safe_workspace_relative_path",
    "workspace_root",
]

_WORKSPACE_DIRNAME = "genmaster"
_PROJECTS_DIRNAME = "projects"


def workspace_root(cwd: Path) -> Path:
    """Return the local workspace root for a current directory."""

    return cwd / _WORKSPACE_DIRNAME


def project_root(cwd: Path, project_name: str) -> Path:
    """Return the resolved path for one named project workspace."""

    normalized_name = _normalize_project_name(project_name)
    return _contained_workspace_child(
        workspace_root(cwd) / _PROJECTS_DIRNAME,
        normalized_name,
        label="Project",
        workspace_root=workspace_root(cwd),
    )


def existing_project_root(cwd: Path, project_name: str) -> Path:
    """Return one existing project workspace, or raise if it is missing."""

    project_root_path = project_root(cwd, project_name)
    if not ProjectPaths.for_root(project_root_path).project_file.exists():
        raise ValueError(f"Project {project_name!r} does not exist.")
    return project_root_path


def list_projects(cwd: Path) -> list[str]:
    """List project names from the local workspace."""

    projects_dir = workspace_root(cwd) / _PROJECTS_DIRNAME
    if not projects_dir.exists():
        return []
    if not projects_dir.resolve(strict=False).is_relative_to(
        workspace_root(cwd).resolve(strict=False)
    ):
        return []
    names: list[str] = []
    for path in projects_dir.iterdir():
        if not path.is_dir():
            continue
        try:
            _contained_workspace_child(projects_dir, path.name, label="Project")
        except ValueError:
            continue
        names.append(path.name)
    return sorted(names)


def _normalize_project_name(project_name: str) -> str:
    normalized_name = normalize_workspace_name(project_name, label="Project")
    return normalized_name


def normalize_workspace_name(value: str, *, label: str) -> str:
    """Normalize a workspace name used as one path segment."""

    normalized_name = value.strip()
    if not normalized_name:
        raise ValueError(f"{label} name is required. Use a non-empty name like 'demo'.")
    if (
        "\x00" in normalized_name
        or "/" in normalized_name
        or "\\" in normalized_name
        or normalized_name in {".", ".."}
    ):
        raise ValueError(
            f"{label} name must be a single safe path segment without path separators "
            "or traversal components."
        )
    return normalized_name


def _contained_workspace_child(
    base_dir: Path,
    name: str,
    *,
    label: str,
    workspace_root: Path | None = None,
) -> Path:
    """Return one safe, non-aliased child inside the requested namespace."""

    normalized_name = normalize_workspace_name(name, label=label)
    target = base_dir / normalized_name
    if base_dir.is_symlink() or target.is_symlink():
        raise ValueError(f"{label} path must stay inside its workspace.")
    base_boundary = base_dir.resolve(strict=False)
    resolved_target = target.resolve(strict=False)
    if not resolved_target.is_relative_to(base_boundary):
        raise ValueError(f"{label} path must stay inside its workspace.")
    if workspace_root is not None and not resolved_target.is_relative_to(
        workspace_root.resolve(strict=False)
    ):
        raise ValueError(f"{label} path must stay inside its workspace.")
    return target


def resolve_safe_workspace_relative_path(
    base_dir: Path,
    relative_path: str,
    *,
    boundary_label: str,
    workspace_root: Path | None = None,
) -> Path:
    """Resolve a relative path that must stay inside a known workspace boundary."""

    normalized = relative_path.strip()
    if (
        not normalized
        or "\\" in normalized
        or "\x00" in normalized
        or Path(normalized).is_absolute()
        or any(part in {"", ".", ".."} for part in Path(normalized).parts)
    ):
        raise ValueError(f"Paths must stay inside {boundary_label}.")

    target = base_dir / Path(normalized)
    resolved_target = target.resolve(strict=False)
    if not resolved_target.is_relative_to(base_dir.resolve(strict=False)) or (
        workspace_root is not None
        and not resolved_target.is_relative_to(workspace_root.resolve(strict=False))
    ):
        raise ValueError(f"Paths must stay inside {boundary_label}.")
    return target


@dataclass(frozen=True)
class ProjectPaths:
    """Resolved project workspace paths."""

    root: Path
    project_file: Path
    inputs_dir: Path
    source_csv: Path
    sample_sets_dir: Path
    recipes_dir: Path
    runs_dir: Path
    compare_dir: Path

    @classmethod
    def for_root(cls, root: Path) -> "ProjectPaths":
        inputs_dir = root / "inputs"
        return cls(
            root=root,
            project_file=root / "project.yaml",
            inputs_dir=inputs_dir,
            source_csv=inputs_dir / "source.csv",
            sample_sets_dir=inputs_dir / "sample_sets",
            recipes_dir=root / "recipes",
            runs_dir=root / "runs",
            compare_dir=root / "compare",
        )

    def recipe_root(self, recipe_name: str) -> Path:
        return _contained_workspace_child(
            self.recipes_dir,
            recipe_name,
            label="Recipe",
            workspace_root=self.root,
        )

    def recipe_config_file(self, recipe_name: str) -> Path:
        return self.recipe_root(recipe_name) / "recipe.yaml"

    def sample_set_root(self, sample_set_name: str) -> Path:
        return _contained_workspace_child(
            self.sample_sets_dir,
            sample_set_name,
            label="Sample set",
            workspace_root=self.root,
        )

    def sample_set_file(self, sample_set_name: str) -> Path:
        return self.sample_set_root(sample_set_name) / "sample_set.yaml"

    def sample_set_subset_csv(self, sample_set_name: str) -> Path:
        return self.sample_set_root(sample_set_name) / "subset.csv"

    def run_root(self, run_name: str) -> Path:
        return _contained_workspace_child(
            self.runs_dir,
            run_name,
            label="Run",
            workspace_root=self.root,
        )
