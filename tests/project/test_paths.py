from __future__ import annotations

from pathlib import Path

import pytest


def test_workspace_root_defaults_to_hidden_local_workspace(tmp_path: Path) -> None:
    from genmaster.project.paths import workspace_root

    assert workspace_root(tmp_path) == tmp_path / "genmaster"


def test_project_root_maps_name_inside_local_projects_directory(tmp_path: Path) -> None:
    from genmaster.project.paths import project_root

    assert project_root(tmp_path, "demo") == tmp_path / "genmaster/projects/demo"


def test_existing_project_root_returns_normalized_project_path(tmp_path: Path) -> None:
    from genmaster.project.paths import existing_project_root, workspace_root

    project_file = workspace_root(tmp_path) / "projects" / "demo" / "project.yaml"
    project_file.parent.mkdir(parents=True, exist_ok=True)
    project_file.write_text("name: demo\n")

    assert existing_project_root(tmp_path, " demo ") == project_file.parent


def test_existing_project_root_raises_when_project_is_missing(tmp_path: Path) -> None:
    from genmaster.project.paths import existing_project_root

    with pytest.raises(ValueError, match="Project 'missing' does not exist."):
        existing_project_root(tmp_path, "missing")


@pytest.mark.parametrize("raw_name", ["", "   "])
def test_project_root_rejects_blank_project_names_with_helpful_message(
    tmp_path: Path, raw_name: str
) -> None:
    from genmaster.project.paths import project_root

    with pytest.raises(ValueError, match="Project name is required"):
        project_root(tmp_path, raw_name)


@pytest.mark.parametrize("raw_name", ["foo/bar", "foo\\bar", "../other", "..", "."])
def test_project_root_rejects_path_separators_and_traversal_segments(
    tmp_path: Path, raw_name: str
) -> None:
    from genmaster.project.paths import project_root

    with pytest.raises(ValueError, match="single safe path segment"):
        project_root(tmp_path, raw_name)


@pytest.mark.parametrize("raw_name", ["", "   ", ".", "..", "review/../evil", "review\\evil"])
def test_recipe_root_rejects_invalid_workspace_names(
    tmp_path: Path, raw_name: str
) -> None:
    from genmaster.project.paths import ProjectPaths

    project_paths = ProjectPaths.for_root(tmp_path / "demo-project")

    with pytest.raises(ValueError, match="Recipe name"):
        project_paths.recipe_root(raw_name)


@pytest.mark.parametrize("raw_name", ["", "   ", ".", "..", "smoke/../evil", "smoke\\evil"])
def test_sample_set_root_rejects_invalid_workspace_names(
    tmp_path: Path, raw_name: str
) -> None:
    from genmaster.project.paths import ProjectPaths

    project_paths = ProjectPaths.for_root(tmp_path / "demo-project")

    with pytest.raises(ValueError, match="Sample set name"):
        project_paths.sample_set_root(raw_name)


@pytest.mark.parametrize("raw_name", ["status", "compare", "set", "config"])
def test_project_root_resolves_formerly_reserved_names_plainly(
    tmp_path: Path, raw_name: str
) -> None:
    from genmaster.project.paths import project_root

    assert project_root(tmp_path, raw_name) == tmp_path / "genmaster" / "projects" / raw_name


def test_normalize_workspace_name_passes_formerly_reserved_names_through() -> None:
    from genmaster.project.paths import normalize_workspace_name

    assert normalize_workspace_name("run", label="Recipe") == "run"
    assert normalize_workspace_name("set", label="Sample set") == "set"


@pytest.mark.parametrize("raw_name", ["", " ", ".", "..", "../outside", "job/../outside"])
def test_run_paths_reject_unsafe_selectors(
    tmp_path: Path, raw_name: str
) -> None:
    from genmaster.project.paths import ProjectPaths

    project_paths = ProjectPaths.for_root(tmp_path / "project")
    with pytest.raises(ValueError, match="name is required|single safe path segment"):
        project_paths.run_root(raw_name)



def test_workspace_path_helpers_reject_symlink_escape(tmp_path: Path) -> None:
    from genmaster.project.paths import ProjectPaths

    outside = tmp_path / "outside"
    outside.mkdir()
    project_paths = ProjectPaths.for_root(tmp_path / "project")
    project_paths.runs_dir.mkdir(parents=True)
    (project_paths.runs_dir / "escape").symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="inside"):
        project_paths.run_root("escape")



def test_workspace_path_helpers_reject_sibling_namespace_symlinks(tmp_path: Path) -> None:
    from genmaster.project.paths import ProjectPaths

    project_paths = ProjectPaths.for_root(tmp_path / "project")
    project_paths.runs_dir.mkdir(parents=True)
    project_paths.recipes_dir.mkdir(parents=True)
    (project_paths.runs_dir / "recipe-link").symlink_to(
        project_paths.recipes_dir,
        target_is_directory=True,
    )
    with pytest.raises(ValueError, match="inside"):
        project_paths.run_root("recipe-link")
    assert project_paths.run_root("legitimate") == project_paths.runs_dir / "legitimate"



def test_workspace_path_helpers_reject_redirected_namespace_symlinks(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import ProjectPaths

    redirected_project = tmp_path / "redirected-project"
    (redirected_project / "recipes").mkdir(parents=True)
    (redirected_project / "runs").symlink_to(
        redirected_project / "recipes",
        target_is_directory=True,
    )
    with pytest.raises(ValueError, match="inside"):
        ProjectPaths.for_root(redirected_project).run_root("run-a")

    alias_project = tmp_path / "alias-project"
    runs_dir = alias_project / "runs"
    (runs_dir / "run-a").mkdir(parents=True)
    (runs_dir / "run-b").symlink_to(runs_dir / "run-a", target_is_directory=True)
    with pytest.raises(ValueError, match="inside"):
        ProjectPaths.for_root(alias_project).run_root("run-b")



def test_list_projects_reads_local_names_from_hidden_workspace(tmp_path: Path) -> None:
    from genmaster.project.paths import list_projects, workspace_root

    projects_dir = workspace_root(tmp_path) / "projects"
    (projects_dir / "alpha").mkdir(parents=True)
    (projects_dir / "beta").mkdir(parents=True)
    (projects_dir / "notes.txt").write_text("not a project directory")

    assert list_projects(tmp_path) == ["alpha", "beta"]
