from __future__ import annotations

from pathlib import Path

import pytest


def _project_request(workspace_root: Path, **changes: object):
    from genmaster.app.projects import CreateProjectRequest

    values: dict[str, object] = {
        "workspace_root": workspace_root,
        "project_name": "demo",
        "data_path": None,
        "columns": ["title", "body"],
        "empty_source": False,
        "recursive": False,
    }
    values.update(changes)
    return CreateProjectRequest(**values)  # type: ignore[arg-type]


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _source_csv(tmp_path: Path, project_name: str = "demo") -> Path:
    return _write_text(
        tmp_path / "external" / project_name / "source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\nGamma,Third row\n",
    )


def _system_prompt(tmp_path: Path, project_name: str = "demo") -> Path:
    return _write_text(
        tmp_path / "external" / project_name / "system.txt",
        "Summarize each row.",
    )


def test_resolve_workspace_uses_override_and_nearest_upward_match(tmp_path: Path) -> None:
    from genmaster.app.projects import resolve_workspace

    workspace = tmp_path / "area" / "genmaster"
    nested = workspace / "projects" / "demo" / "notes"
    nested.mkdir(parents=True)

    assert resolve_workspace(nested, None) == workspace
    assert resolve_workspace(workspace, None) == workspace
    assert resolve_workspace(tmp_path / "area", None) == workspace

    override = tmp_path / "elsewhere" / "workspace"
    assert resolve_workspace(nested, override) == override.resolve()


def test_resolve_workspace_defaults_beside_current_directory(tmp_path: Path) -> None:
    from genmaster.app.projects import resolve_workspace

    start = tmp_path / "new-place"
    start.mkdir()

    assert resolve_workspace(start, None) == start / "genmaster"


def test_resolve_workspace_takes_only_a_folder_named_genmaster(tmp_path: Path) -> None:
    from genmaster.app.projects import resolve_workspace

    checkout = tmp_path / "GenMaster"
    inside = checkout / "docs"
    inside.mkdir(parents=True)

    assert resolve_workspace(inside, None) == inside / "genmaster"
    assert resolve_workspace(checkout, None) == checkout / "genmaster"


def test_no_project_is_made_in_a_folder_that_only_looks_like_the_workspace(
    tmp_path: Path,
) -> None:
    from genmaster.app.projects import AppError, create_project

    folder = tmp_path / "GenMaster"
    folder.mkdir()
    if not (tmp_path / "genmaster").exists():
        pytest.skip("this disk tells the two names apart")
    request = _project_request(tmp_path / "genmaster")

    with pytest.raises(AppError, match="--workspace") as refused:
        create_project(request)

    assert "GenMaster" in refused.value.message
    assert list(folder.iterdir()) == []
    (folder / "projects").mkdir()
    assert create_project(request).project_name == "demo"


def test_create_project_from_csv_without_recipe_copies_source(tmp_path: Path) -> None:
    from genmaster.app.projects import create_project, show_project

    workspace = tmp_path / "genmaster"
    source = _source_csv(tmp_path)
    result = create_project(
        _project_request(workspace, data_path=source, columns=[])
    )
    view = show_project(workspace, "demo")

    assert result.project_root == workspace / "projects" / "demo"
    assert result.scanned_file_count is None
    assert (result.project_root / "inputs/source.csv").read_bytes() == source.read_bytes()
    assert view.config.project.default_recipe is None
    assert view.recipes == []


def test_create_project_supports_folder_columns_and_empty_source(tmp_path: Path) -> None:
    from genmaster.app.projects import create_project

    folder = tmp_path / "papers"
    _write_text(folder / "a.pdf", "first")
    _write_text(folder / "nested" / "b.pdf", "second")

    folder_result = create_project(
        _project_request(
            tmp_path / "folder-workspace",
            project_name="folder",
            data_path=folder,
            columns=[],
            recursive=True,
        )
    )
    columns_result = create_project(
        _project_request(tmp_path / "columns-workspace")
    )
    empty_result = create_project(
        _project_request(
            tmp_path / "empty-workspace",
            data_path=None,
            columns=[],
            empty_source=True,
        )
    )

    assert folder_result.scanned_file_count == 2
    assert (folder_result.project_root / "inputs/source.csv").read_text().splitlines()[0] == (
        "id,attachment"
    )
    assert (columns_result.project_root / "inputs/source.csv").read_text().splitlines() == [
        "id,title,body,attachment"
    ]
    assert (empty_result.project_root / "inputs/source.csv").read_text().splitlines() == [
        "id,attachment"
    ]


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"data_path": Path("source.csv")}, "Exactly one project source"),
        ({"columns": [], "empty_source": False}, "Exactly one project source"),
        ({"recursive": True}, "--recursive is valid only"),
        ({"columns": ["id"]}, "reserved source column"),
    ],
)
def test_create_project_rejects_source_mode_conflicts_with_typed_error(
    tmp_path: Path, changes: dict[str, object], message: str
) -> None:
    from genmaster.app.errors import AppError
    from genmaster.app.projects import create_project

    with pytest.raises(AppError, match=message) as error:
        create_project(_project_request(tmp_path / "genmaster", **changes))

    assert error.value.code == "invalid_request"


def test_project_names_no_longer_reject_command_words(tmp_path: Path) -> None:
    from genmaster.app.projects import create_project

    result = create_project(
        _project_request(tmp_path / "genmaster", project_name="run")
    )

    assert result.project_name == "run"


def test_list_show_update_reset_and_remove_are_typed(tmp_path: Path) -> None:
    from genmaster.app.projects import (
        UpdateProjectRequest,
        create_project,
        list_projects,
        remove_project,
        reset_project,
        show_project,
        update_project,
    )

    workspace = tmp_path / "genmaster"
    created = create_project(_project_request(workspace))
    updated = update_project(
        UpdateProjectRequest(
            workspace_root=workspace,
            project_name="demo",
            source_columns=["title"],
            generated_columns=["summary"],
            column_order=["title", "summary"],
            display_names={"summary": "Summary"},
            console_level="WARNING",
            file_level="INFO",
            file_path="logs/custom.log",
        )
    )

    assert list_projects(workspace)[0].project_name == "demo"
    assert show_project(workspace, "demo") == updated
    assert updated.config.export.source_columns == ["title"]
    assert updated.config.logging.file_path == "logs/custom.log"

    _write_text(created.project_root / "runs/run-a/marker", "run")
    reset = reset_project(workspace, "demo")
    assert reset.project_name == "demo"
    assert not (created.project_root / "runs").exists()

    removed = remove_project(workspace, "demo")
    assert removed.project_root == created.project_root
    assert not created.project_root.exists()


def test_missing_project_error_contains_candidates(tmp_path: Path) -> None:
    from genmaster.app.errors import AppError
    from genmaster.app.projects import create_project, show_project

    workspace = tmp_path / "genmaster"
    create_project(_project_request(workspace, project_name="alpha"))

    with pytest.raises(AppError) as error:
        show_project(workspace, "missing")

    assert error.value.code == "project_not_found"
    assert error.value.details == {
        "project": "missing",
        "candidates": ["alpha"],
        "candidate_count": 1,
    }


def test_project_api_key_operations_return_status_without_secret(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app.projects import (
        create_project,
        load_api_key_status,
        remove_project_api_key,
        store_project_api_key,
    )
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe

    workspace = tmp_path / "genmaster"
    created = create_project(_project_request(workspace))
    create_or_update_recipe(
        created.project_root,
        RecipeUpsertRequest(
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[_system_prompt(tmp_path)],
            selected_fields=["title"],
            api_key_env="DEMO_API_KEY",
        ),
    )

    missing = load_api_key_status(workspace, "demo", "summary")
    stored = store_project_api_key(workspace, "demo", "DEMO_API_KEY", "secret-1234")
    loaded = load_api_key_status(workspace, "demo", "summary")
    monkeypatch.setenv("DEMO_API_KEY", "shell-5678")
    removed = remove_project_api_key(workspace, "demo", "DEMO_API_KEY")

    assert missing.source is None and not missing.is_set
    assert stored.source == "project" and stored.suffix == "1234"
    assert loaded == stored
    assert removed.source == "environment" and removed.suffix == "5678"
    assert "secret-1234" not in repr(stored)
