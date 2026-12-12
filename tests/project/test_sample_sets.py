from pathlib import Path

import pytest


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _create_project(project_root: Path) -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        project_root.parent / "external/source.csv",
        (
            "title,body\nAlpha,First row\nBeta,Second row\nGamma,Third row\n"
            "Delta,Fourth row\nEpsilon,Fifth row\n"
        ),
    )
    system_prompt = _write_text(
        project_root.parent / "external/system.txt",
        "Summarize each row.",
    )
    create_project_with_recipe(
        project_root=project_root,
        project_name=project_root.name,
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    return project_root


def _create_project_with_source_csv(project_root: Path, source_csv_text: str) -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(project_root.parent / "external/source.csv", source_csv_text)
    system_prompt = _write_text(
        project_root.parent / "external/system.txt",
        "Summarize each row.",
    )
    create_project_with_recipe(
        project_root=project_root,
        project_name=project_root.name,
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    return project_root


def test_create_sample_set_by_row_count_persists_metadata_and_subset_csv(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import ProjectPaths, read_yaml_file
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set

    project_root = _create_project(tmp_path / "demo-project")
    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="smoke-2",
            row_count=2,
            seed=42,
        )
    )

    project_paths = ProjectPaths.for_root(project_root)
    payload = read_yaml_file(project_paths.sample_set_file("smoke-2"))
    subset_csv = project_paths.sample_set_subset_csv("smoke-2").read_text().splitlines()

    assert payload["sample_set"]["name"] == "smoke-2"
    assert payload["sample_set"]["selection_mode"] == "random_rows"
    assert payload["sample_set"]["requested_rows"] == 2
    assert payload["sample_set"]["requested_percent"] is None
    assert payload["sample_set"]["seed"] == 42
    assert payload["sample_set"]["selected_row_count"] == 2
    assert len(payload["sample_set"]["selected_row_indices"]) == 2
    assert subset_csv == ["title,body", "Alpha,First row", "Epsilon,Fifth row"]


@pytest.mark.parametrize(
    ("row_count", "percent", "message"),
    [
        (0, None, "Row count must be at least 1."),
        (-1, None, "Row count must be at least 1."),
        (None, 0, "Percent must be greater than 0 and at most 100."),
        (None, -10, "Percent must be greater than 0 and at most 100."),
        (None, 101, "Percent must be greater than 0 and at most 100."),
    ],
)
def test_create_sample_set_rejects_invalid_selection_requests(
    tmp_path: Path, row_count: int | None, percent: float | None, message: str
) -> None:
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set

    project_root = _create_project(tmp_path / "demo-project")

    with pytest.raises(ValueError, match=message):
        create_sample_set(
            SampleSetCreateRequest(
                project_root=project_root,
                sample_set_name="smoke-invalid",
                row_count=row_count,
                percent=percent,
                seed=42,
            )
        )


def test_create_sample_set_by_percentage_uses_preview_and_seeded_indices(tmp_path: Path) -> None:
    from genmaster.project.sample_sets import (
        SampleSetCreateRequest,
        create_sample_set,
        preview_sample_set_selection,
    )

    project_root = _create_project(tmp_path / "demo-project")

    preview = preview_sample_set_selection(
        project_root=project_root,
        row_count=None,
        percent=40,
        seed=7,
    )
    sample_set = create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="forty-percent",
            percent=40,
            seed=7,
        )
    )

    assert preview.selection_mode == "random_percent"
    assert preview.selected_row_count == 2
    assert sample_set.selection_mode == "random_percent"
    assert sample_set.requested_percent == 40
    assert sample_set.selected_row_indices == preview.selected_row_indices


def test_create_sample_set_rejects_empty_source_csv(tmp_path: Path) -> None:
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set

    project_root = _create_project_with_source_csv(
        tmp_path / "demo-project",
        "title,body\n",
    )

    with pytest.raises(ValueError, match="Source CSV must contain at least one data row."):
        create_sample_set(
            SampleSetCreateRequest(
                project_root=project_root,
                sample_set_name="smoke-empty",
                row_count=1,
                seed=42,
            )
        )


def test_create_sample_set_rejects_row_counts_larger_than_the_source_csv(
    tmp_path: Path,
) -> None:
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set

    project_root = _create_project(tmp_path / "demo-project")

    with pytest.raises(ValueError, match="Row count must be between 1 and 5."):
        create_sample_set(
            SampleSetCreateRequest(
                project_root=project_root,
                sample_set_name="smoke-too-large",
                row_count=6,
                seed=42,
            )
        )


def test_create_sample_set_rejects_existing_name(tmp_path: Path) -> None:
    import pytest

    from genmaster.project.paths import ProjectPaths
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set

    project_root = _create_project(tmp_path / "demo-project")
    request = SampleSetCreateRequest(
        project_root=project_root,
        sample_set_name="smoke-2",
        row_count=2,
        seed=42,
    )

    first_sample_set = create_sample_set(request)

    with pytest.raises(ValueError, match="already exists"):
        create_sample_set(request)

    assert first_sample_set.name == "smoke-2"
    assert ProjectPaths.for_root(project_root).sample_set_root("smoke-2").exists()


def test_create_sample_set_failure_does_not_publish_partial_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.project import sample_sets
    from genmaster.project.paths import ProjectPaths
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set

    project_root = _create_project(tmp_path / "demo-project")

    def fail_subset_write(**_kwargs: object) -> None:
        raise OSError("injected subset failure")

    monkeypatch.setattr(sample_sets, "_write_subset_csv", fail_subset_write)

    with pytest.raises(OSError, match="injected subset failure"):
        create_sample_set(
            SampleSetCreateRequest(
                project_root=project_root,
                sample_set_name="smoke-failure",
                row_count=2,
                seed=42,
            )
        )

    project_paths = ProjectPaths.for_root(project_root)
    assert not project_paths.sample_set_root("smoke-failure").exists()
    assert sorted(path.name for path in project_paths.sample_sets_dir.iterdir()) == []
    assert not any(
        path.name.startswith(".genmaster-sample-set-") for path in project_root.iterdir()
    )


def test_create_sample_set_failure_preserves_existing_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.project import sample_sets
    from genmaster.project.paths import ProjectPaths
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set

    project_root = _create_project(tmp_path / "demo-project")
    project_paths = ProjectPaths.for_root(project_root)
    sample_set_root = project_paths.sample_set_root("smoke-existing")
    sample_set_root.mkdir(parents=True)
    marker = sample_set_root / "existing-evidence.txt"
    marker.write_text("preserve me", encoding="utf-8")
    monkeypatch.setattr(sample_sets, "_write_subset_csv", lambda **_kwargs: (_ for _ in ()).throw(
        OSError("must not publish")
    ))

    with pytest.raises(ValueError, match="already exists"):
        create_sample_set(
            SampleSetCreateRequest(
                project_root=project_root,
                sample_set_name="smoke-existing",
                row_count=2,
                seed=42,
            )
        )

    assert marker.read_text(encoding="utf-8") == "preserve me"
    assert sorted(path.name for path in project_paths.sample_sets_dir.iterdir()) == [
        "smoke-existing"
    ]


def test_create_sample_set_staging_is_invisible_to_sample_set_readers_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.project import sample_sets
    from genmaster.project.paths import ProjectPaths
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set

    project_root = _create_project(tmp_path / "demo-project")
    project_paths = ProjectPaths.for_root(project_root)
    original_rename = sample_sets.os.rename
    inspected: list[tuple[Path, Path]] = []

    def inspect_before_publication(source: Path, destination: Path) -> None:
        assert source.parent == project_root
        assert destination == project_paths.sample_set_root("smoke-paused")
        assert sample_sets.list_sample_sets(project_root) == []
        original_rename(source, destination)
        inspected.append((source, destination))

    monkeypatch.setattr(sample_sets.os, "rename", inspect_before_publication)

    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="smoke-paused",
            row_count=2,
            seed=42,
        )
    )

    assert inspected, "create_sample_set did not publish through os.rename"
    assert project_paths.sample_set_root("smoke-paused").is_dir()


@pytest.mark.parametrize(
    ("sample_set_name", "message"),
    [
        ("", "Sample set name"),
        ("   ", "Sample set name"),
        (".", "Sample set name"),
        ("..", "Sample set name"),
        ("smoke/../evil", "Sample set name"),
        ("smoke\\evil", "Sample set name"),
    ],
)
def test_create_sample_set_rejects_invalid_workspace_names(
    tmp_path: Path, sample_set_name: str, message: str
) -> None:
    import pytest

    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set

    project_root = _create_project(tmp_path / "demo-project")

    with pytest.raises(ValueError, match=message):
        create_sample_set(
            SampleSetCreateRequest(
                project_root=project_root,
                sample_set_name=sample_set_name,
                row_count=2,
                seed=42,
            )
        )


@pytest.mark.parametrize(
    ("sample_set_name", "message"),
    [
        ("", "Sample set name"),
        ("   ", "Sample set name"),
        (".", "Sample set name"),
        ("..", "Sample set name"),
        ("smoke/../evil", "Sample set name"),
        ("smoke\\evil", "Sample set name"),
    ],
)
def test_load_sample_set_rejects_invalid_workspace_names(
    tmp_path: Path, sample_set_name: str, message: str
) -> None:
    import pytest

    from genmaster.project.sample_sets import load_sample_set

    project_root = _create_project(tmp_path / "demo-project")

    with pytest.raises(ValueError, match=message):
        load_sample_set(project_root, sample_set_name)


def test_list_and_load_sample_sets_returns_persisted_artifacts(tmp_path: Path) -> None:
    from genmaster.project.sample_sets import (
        SampleSetCreateRequest,
        create_sample_set,
        list_sample_sets,
        load_sample_set,
    )

    project_root = _create_project(tmp_path / "demo-project")
    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="smoke-2",
            row_count=2,
            seed=42,
        )
    )
    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="smoke-3",
            row_count=3,
            seed=99,
        )
    )

    names = list_sample_sets(project_root)
    smoke_2 = load_sample_set(project_root, "smoke-2")

    assert names == ["smoke-2", "smoke-3"]
    assert smoke_2.name == "smoke-2"
    assert smoke_2.selected_row_count == 2
