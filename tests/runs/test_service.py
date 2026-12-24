from pathlib import Path
from typing import Literal

import pytest


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _create_project_with_sample_set(project_root: Path) -> Path:
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        project_root.parent / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\nGamma,Third row\n",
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
    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="smoke-2",
            row_count=2,
            seed=42,
        )
    )
    return project_root


def _create_attachment_project_with_sample_set(project_root: Path) -> Path:
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_dir = project_root.parent / "external/papers"
    _write_text(source_dir / "a.pdf", "%PDF-1.4 alpha")
    _write_text(source_dir / "b.pdf", "%PDF-1.4 beta")
    system_prompt = _write_text(
        project_root.parent / "external/system.txt",
        "Analyze each file.",
    )
    create_project_with_recipe(
        project_root=project_root,
        project_name=project_root.name,
        source_csv=source_dir,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=[],
            structured_output=False,
        ),
    )
    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="smoke-1",
            row_count=1,
            seed=42,
        )
    )
    return project_root


def _create_run(
    project_root: Path,
    *,
    run_name: str,
    run_type: Literal["production", "sample"],
) -> Path:
    from genmaster.runs.service import RunCreateRequest, create_run

    return create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type=run_type,
            run_name=run_name,
            sample_set_name="smoke-2" if run_type == "sample" else None,
        )
    )


def test_create_sample_run_freezes_assets_and_ordered_job_rows(tmp_path: Path) -> None:
    from genmaster.project.paths import ProjectPaths, read_yaml_file
    from genmaster.runs.service import RunCreateRequest, create_run
    from genmaster.runs.storage import RunPaths, RunStorage

    project_root = _create_project_with_sample_set(tmp_path / "demo-project")
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="sample",
            run_name="summary-sample-20260319-143000",
            sample_set_name="smoke-2",
        )
    )

    project_paths = ProjectPaths.for_root(project_root)
    run_paths = RunPaths.for_root(run_root)
    snapshot = RunStorage(run_root).snapshot()
    run_manifest = snapshot.run.model_dump(mode="json")
    run_config = read_yaml_file(run_paths.config_file)

    assert run_root == project_paths.run_root("summary-sample-20260319-143000")
    assert snapshot.source_headers == ["title", "body"]
    assert [job.source_row_index for job in snapshot.jobs] == [0, 2]
    assert len(snapshot.jobs) == 2
    assert (run_paths.prompts_dir / "system_prompt.txt").read_text() == "Summarize each row."
    assert run_config["recipe"]["name"] == "summary"
    assert run_manifest["run_type"] == "sample"
    assert run_manifest["recipe_name"] == "summary"
    assert run_manifest["sample_set_name"] == "smoke-2"
    assert run_manifest["total_source_rows"] == 3
    assert run_manifest["selected_row_indices"] == [0, 2]
    assert [job.job_id for job in snapshot.jobs] == ["0001", "0002"]
    assert run_paths.manifest_file.name == "run.json"
    assert (run_root / "jobs.jsonl").is_file()
    assert (run_root / "events.jsonl").is_file()



def test_create_run_freezes_thinking_level(tmp_path: Path) -> None:
    from genmaster.io import atomic_write_yaml
    from genmaster.project.paths import ProjectPaths, read_yaml_file
    from genmaster.runs.service import RunCreateRequest, create_run
    from genmaster.runs.storage import RunPaths

    project_root = _create_project_with_sample_set(tmp_path / "demo-project")
    project_paths = ProjectPaths.for_root(project_root)
    recipe_file = project_paths.recipe_config_file("summary")
    recipe_payload = read_yaml_file(recipe_file)
    recipe_payload["generation"]["thinking_level"] = "low"
    atomic_write_yaml(recipe_file, recipe_payload)

    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )

    frozen_config = read_yaml_file(RunPaths.for_root(run_root).config_file)
    assert frozen_config["generation"]["thinking_level"] == "low"


def test_run_manifest_parses_optional_label() -> None:
    from genmaster.runs.models import RunManifest

    manifest = RunManifest.model_validate(
        {
            "run_name": "summary-production-20260319-143000",
            "run_type": "production",
            "recipe_name": "summary",
            "source_file": "source.csv",
            "source_file_hash": "abc123",
            "label": "March review batch",
            "total_source_rows": 3,
            "selected_row_count": 3,
            "selected_row_indices": [0, 1, 2],
        }
    )

    assert manifest.label == "March review batch"


def test_create_run_persists_label_in_manifest(tmp_path: Path) -> None:
    from genmaster.project.paths import read_json_file
    from genmaster.runs.service import RunCreateRequest, create_run
    from genmaster.runs.storage import RunPaths

    project_root = _create_project_with_sample_set(tmp_path / "demo-project")
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
            label="March review batch",
        )
    )

    run_manifest = read_json_file(RunPaths.for_root(run_root).manifest_file)

    assert run_manifest["label"] == "March review batch"


def test_create_run_freezes_selected_source_rows_without_copying_the_csv_or_attachment(
    tmp_path: Path,
) -> None:
    """Attachments stay where the operator put them; the run records the path, not the bytes."""

    from genmaster.csv_input import load_source_rows
    from genmaster.project.paths import ProjectPaths
    from genmaster.project.sample_sets import load_sample_set
    from genmaster.runs.service import RunCreateRequest, create_run
    from genmaster.runs.storage import RunStorage

    project_root = _create_attachment_project_with_sample_set(tmp_path / "demo-project")
    project_paths = ProjectPaths.for_root(project_root)
    sample_set = load_sample_set(project_root, "smoke-1")
    project_rows = load_source_rows(project_paths.source_csv)
    selected_index = sample_set.selected_row_indices[0]
    selected_source = Path(project_rows[selected_index]["attachment"])

    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="sample",
            run_name="summary-sample-20260319-143000",
            sample_set_name="smoke-1",
        )
    )

    snapshot = RunStorage(run_root).snapshot()
    job = snapshot.jobs[0]

    assert snapshot.source_headers == ["id", "attachment"]
    assert job.source_row_data["attachment"] == str(selected_source)
    assert not (run_root / "source.csv").exists()
    assert not (run_root / "input").exists()
    assert selected_source.is_file()


def test_two_rows_with_the_same_basename_from_different_folders_both_survive(
    tmp_path: Path,
) -> None:
    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.runs.service import RunCreateRequest, create_run
    from genmaster.runs.storage import RunStorage
    from tests._projects import create_project_with_recipe

    external = tmp_path / "external"
    left = _write_text(external / "left/report.pdf", "%PDF-1.4 left")
    right = _write_text(external / "right/report.pdf", "%PDF-1.4 right")
    source_csv = _write_text(
        external / "source.csv",
        f"id,attachment\n1,{left}\n2,{right}\n",
    )
    system_prompt = _write_text(external / "system.txt", "Analyze each file.")
    project_root = tmp_path / "demo-project"
    create_project_with_recipe(
        project_root=project_root,
        project_name=project_root.name,
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=[],
            structured_output=False,
            attachment_path_fields=["attachment"],
        ),
    )

    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )

    frozen_rows = RunStorage(run_root).snapshot().jobs

    # Each row still names its own file where it lives; nothing was copied or renamed, so
    # a shared basename cannot collide.
    assert [job.source_row_data["attachment"] for job in frozen_rows] == [
        str(left),
        str(right),
    ]
    assert not (run_root / "input").exists()



def test_create_run_gives_a_taken_name_the_next_number(tmp_path: Path) -> None:
    from genmaster.project.paths import ProjectPaths
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project_with_sample_set(tmp_path / "demo-project")
    request = RunCreateRequest(
        project_root=project_root,
        recipe_name="summary",
        run_type="sample",
        run_name="summary-sample-20260319-143000",
        sample_set_name="smoke-2",
    )

    first = create_run(request)
    first_files = {path: path.read_bytes() for path in first.rglob("*") if path.is_file()}
    second = create_run(request)

    paths = ProjectPaths.for_root(project_root)
    assert first == paths.run_root("summary-sample-20260319-143000")
    assert second == paths.run_root("summary-sample-20260319-143000-2")
    assert {path: path.read_bytes() for path in first_files} == first_files


def test_create_run_failure_does_not_publish_partial_workspace(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.project.paths import ProjectPaths
    from genmaster.runs import service
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project_with_sample_set(tmp_path / "demo-project")
    project_paths = ProjectPaths.for_root(project_root)
    original_copy2 = service.copy2
    copy_count = 0

    def fail_during_publication(source: Path, target: Path) -> None:
        nonlocal copy_count
        copy_count += 1
        if copy_count == 1:
            raise OSError("injected copy failure")
        original_copy2(source, target)

    monkeypatch.setattr(service, "copy2", fail_during_publication)

    with pytest.raises(OSError, match="injected copy failure"):
        create_run(
            RunCreateRequest(
                project_root=project_root,
                recipe_name="summary",
                run_type="production",
                run_name="summary-production-publication-failure",
                sample_set_name=None,
            )
        )

    assert not project_paths.run_root("summary-production-publication-failure").exists()
    assert sorted(path.name for path in project_paths.runs_dir.iterdir()) == []
    assert not any(path.name.startswith(".genmaster-run-") for path in project_root.iterdir())


def test_create_run_failure_preserves_existing_destination(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.project.paths import ProjectPaths
    from genmaster.runs import service
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project_with_sample_set(tmp_path / "demo-project")
    project_paths = ProjectPaths.for_root(project_root)
    run_root = project_paths.run_root("summary-production-existing")
    run_root.mkdir(parents=True)
    marker = run_root / "existing-evidence.txt"
    marker.write_text("preserve me", encoding="utf-8")
    monkeypatch.setattr(service, "copy2", lambda *_args: (_ for _ in ()).throw(
        OSError("must not publish")
    ))

    with pytest.raises(OSError, match="must not publish"):
        create_run(
            RunCreateRequest(
                project_root=project_root,
                recipe_name="summary",
                run_type="production",
                run_name="summary-production-existing",
                sample_set_name=None,
            )
        )

    assert marker.read_text(encoding="utf-8") == "preserve me"
    assert sorted(path.name for path in project_paths.runs_dir.iterdir()) == [
        "summary-production-existing"
    ]


def test_create_run_staging_is_invisible_to_run_readers_before_publication(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app.projects import _recent_runs
    from genmaster.project.paths import ProjectPaths
    from genmaster.runs import service
    from genmaster.runs.service import RunCreateRequest, create_run, list_run_roots

    project_root = _create_project_with_sample_set(tmp_path / "demo-project")
    project_paths = ProjectPaths.for_root(project_root)
    original_rename = service.os.rename
    inspected: list[tuple[Path, Path]] = []

    def inspect_before_publication(source: Path, destination: Path) -> None:
        assert source.parent == project_root
        assert destination == project_paths.run_root("summary-production-paused")
        assert list_run_roots(project_root, run_type="production") == []
        assert _recent_runs(project_root, run_type="production") == []
        original_rename(source, destination)
        inspected.append((source, destination))

    monkeypatch.setattr(service.os, "rename", inspect_before_publication)

    create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-paused",
            sample_set_name=None,
        )
    )

    assert inspected, "create_run did not publish through os.rename"
    assert project_paths.run_root("summary-production-paused").is_dir()


def test_sample_run_rejects_stale_sample_set_source_hash(tmp_path: Path) -> None:
    import pytest

    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project_with_sample_set(tmp_path / "demo-project")
    source_csv = project_root / "inputs/source.csv"
    source_csv.write_text(
        "title,body\nAlpha,Changed row\nBeta,Second row\nGamma,Third row\n"
    )

    with pytest.raises(ValueError, match="no longer matches the project"):
        create_run(
            RunCreateRequest(
                project_root=project_root,
                recipe_name="summary",
                run_type="sample",
                run_name="summary-sample-20260319-143000",
                sample_set_name="smoke-2",
            )
        )


def test_create_production_run_and_freeze_sets_execution_fingerprint(tmp_path: Path) -> None:
    from genmaster.errors import ExecutionFingerprintMismatchError
    from genmaster.runs.service import (
        RunCreateRequest,
        create_run,
        freeze_run,
        validate_run_fingerprint,
    )
    from genmaster.runs.storage import RunPaths, RunStorage

    project_root = _create_project_with_sample_set(tmp_path / "demo-project")
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )
    run_paths = RunPaths.for_root(run_root)

    freeze_run(run_root, executed_at="2026-03-19T14:30:01Z")
    validate_run_fingerprint(run_root)
    run_manifest = RunStorage(run_root).snapshot().run.model_dump(mode="json")

    assert run_manifest["run_type"] == "production"
    assert run_manifest["first_execution_at"] == "2026-03-19T14:30:01Z"
    assert run_manifest["execution_fingerprint"] is not None

    (run_paths.prompts_dir / "system_prompt.txt").write_text("Changed prompt")

    try:
        validate_run_fingerprint(run_root)
    except ExecutionFingerprintMismatchError:
        pass
    else:
        raise AssertionError("Expected validate_run_fingerprint to fail after asset drift.")


def test_fingerprint_rejects_frozen_job_row_drift(tmp_path: Path) -> None:
    import pytest

    from genmaster.errors import ExecutionFingerprintMismatchError
    from genmaster.runs.service import (
        RunCreateRequest,
        create_run,
        freeze_run,
        validate_run_fingerprint,
    )
    from tests.runs.storage_support import job, replace_frozen_job

    project_root = _create_project_with_sample_set(tmp_path / "demo-project")
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )
    freeze_run(run_root, executed_at="2026-03-19T14:30:01Z")

    row = dict(job(run_root, "0001").source_row_data)
    row["body"] = "Changed frozen row"
    replace_frozen_job(run_root, "0001", source_row_data=row)


    with pytest.raises(ExecutionFingerprintMismatchError, match="Run assets changed"):
        validate_run_fingerprint(run_root)



def test_a_missing_attachment_does_not_block_run_creation(tmp_path: Path) -> None:
    """A missing file is one row's problem. It fails that job at execution, not the run."""

    from genmaster.csv_input import load_source_rows
    from genmaster.project.paths import ProjectPaths
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_attachment_project_with_sample_set(tmp_path / "demo-project")
    project_paths = ProjectPaths.for_root(project_root)
    Path(load_source_rows(project_paths.source_csv)[0]["attachment"]).unlink()

    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )

    assert run_root.exists()


def test_an_attachment_edited_after_run_creation_does_not_invalidate_the_run(
    tmp_path: Path,
) -> None:
    """Attachments are not run assets, so the fingerprint does not claim to cover them.

    The hash of what was actually sent is recorded per attempt instead.
    """

    from genmaster.csv_input import load_source_rows
    from genmaster.project.paths import ProjectPaths
    from genmaster.runs.service import (
        RunCreateRequest,
        create_run,
        freeze_run,
        validate_run_fingerprint,
    )

    project_root = _create_attachment_project_with_sample_set(tmp_path / "demo-project")
    project_paths = ProjectPaths.for_root(project_root)
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="sample",
            run_name="summary-sample-20260319-143000",
            sample_set_name="smoke-1",
        )
    )
    freeze_run(run_root, executed_at="2026-03-19T14:30:01Z")

    external = Path(load_source_rows(project_paths.source_csv)[0]["attachment"])
    external.write_text("%PDF-1.4 changed")
    validate_run_fingerprint(run_root)  # the run itself is untouched

    # Editing a frozen job row still fails.
    from tests.runs.storage_support import job, replace_frozen_job

    frozen_row = dict(job(run_root, "0001").source_row_data)
    frozen_row["attachment"] = ""
    replace_frozen_job(run_root, "0001", source_row_data=frozen_row)
    from genmaster.errors import ExecutionFingerprintMismatchError

    with pytest.raises(ExecutionFingerprintMismatchError, match="Run assets changed"):
        validate_run_fingerprint(run_root)


def test_list_run_roots_and_resolve_production_run_root(
    tmp_path: Path,
) -> None:
    import pytest

    from genmaster.runs.service import (
        list_production_run_roots,
        list_sample_run_roots,
        resolve_production_run_root,
    )

    project_root = _create_project_with_sample_set(tmp_path / "demo-project")
    production_run = _create_run(
        project_root,
        run_name="summary-production-20260414-010000",
        run_type="production",
    )
    sample_run = _create_run(
        project_root,
        run_name="summary-sample-20260414-010000",
        run_type="sample",
    )
    (project_root / "runs" / "orphan").mkdir(parents=True)

    assert list_production_run_roots(project_root) == [production_run]
    assert list_sample_run_roots(project_root) == [sample_run]
    assert resolve_production_run_root(
        project_root,
        requested_run_name="summary-production-20260414-010000",
    ) == (
        production_run,
        "Using requested production run 'summary-production-20260414-010000'.",
    )

    with pytest.raises(
        ValueError,
        match=r"Run 'missing-production' does not exist in project 'demo-project'\.",
    ):
        resolve_production_run_root(project_root, requested_run_name="missing-production")

    with pytest.raises(ValueError, match=r"Only run status and run inspect read sample runs"):
        resolve_production_run_root(
            project_root,
            requested_run_name="summary-sample-20260414-010000",
        )

    empty_project_root = _create_project_with_sample_set(tmp_path / "empty-project")
    _create_run(
        empty_project_root,
        run_name="summary-sample-20260414-020000",
        run_type="sample",
    )
    with pytest.raises(ValueError, match=r"No production runs exist yet\."):
        resolve_production_run_root(empty_project_root, requested_run_name=None)

    multi_project_root = _create_project_with_sample_set(tmp_path / "multi-project")
    later_run = _create_run(
        multi_project_root,
        run_name="summary-production-20260414-020000",
        run_type="production",
    )
    earlier_run = _create_run(
        multi_project_root,
        run_name="summary-production-20260414-010000",
        run_type="production",
    )
    assert list_production_run_roots(multi_project_root) == [earlier_run, later_run]
    with pytest.raises(
        ValueError,
        match=r"Multiple production runs exist; pass one as the positional RUN argument\.",
    ):
        resolve_production_run_root(multi_project_root, requested_run_name=None)


# --- Per-job recipes: run creation and freezing -------------------------------


def _create_recipe_column_project(tmp_path: Path, *, recipe_cells: list[str]) -> Path:
    """Project with recipes 'summary' and 'detailed' and a 'recipe' CSV column."""

    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from tests._projects import create_project_with_recipe

    rows = "".join(
        f"Row{number},{cell}\n" for number, cell in enumerate(recipe_cells, start=1)
    )
    source_csv = _write_text(tmp_path / "external/source.csv", f"title,recipe\n{rows}")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    detailed_prompt = _write_text(
        tmp_path / "external/detailed.txt",
        "Summarize {title} in detail.",
    )
    project_root = tmp_path / "demo-project"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=False,
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="detailed",
            prompt_mode="customized",
            prompt_paths=[detailed_prompt],
            selected_fields=["title"],
            structured_output=False,
        ),
    )
    return project_root


def _edit_project_yaml(project_root: Path, **project_updates: object) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file

    project_file = project_root / "project.yaml"
    payload = read_yaml_file(project_file)
    payload["project"].update(project_updates)
    atomic_write_yaml(project_file, payload)


def _create_production_run(
    project_root: Path,
    run_name: str,
    *,
    recipe_name: str = "summary",
) -> Path:
    from genmaster.runs.service import RunCreateRequest, create_run

    return create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name=recipe_name,
            run_type="production",
            run_name=run_name,
            sample_set_name=None,
        )
    )


def _relative_listing(root: Path) -> list[str]:
    return sorted(path.relative_to(root).as_posix() for path in root.rglob("*"))


def _job_recipe_names(run_root: Path) -> dict[str, object]:
    from genmaster.runs.storage import RunStorage

    return {
        job.job_id: job.recipe_name
        for job in RunStorage(run_root).snapshot().jobs
    }


def test_recipe_column_with_all_blank_cells_produces_a_normal_single_recipe_run(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import read_json_file
    from genmaster.runs.storage import RunPaths

    project_root = _create_recipe_column_project(tmp_path, recipe_cells=["", ""])
    baseline = _create_production_run(project_root, "summary-production-20260319-143000")
    _edit_project_yaml(project_root, recipe_field="recipe", default_recipe="summary")

    run_root = _create_production_run(project_root, "summary-production-20260319-150000")

    run_paths = RunPaths.for_root(run_root)
    run_manifest = read_json_file(run_paths.manifest_file)
    assert _relative_listing(run_root) == _relative_listing(baseline)
    assert run_manifest["recipe_name"] == "summary"
    assert run_manifest["recipe_names"] == []
    assert (run_root / "frozen" / "summary" / "recipe.yaml").is_file()
    assert _job_recipe_names(run_root) == {"0001": None, "0002": None}


def test_all_cells_naming_the_same_non_default_recipe_freeze_that_recipe(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import read_json_file, read_yaml_file
    from genmaster.runs.storage import RunPaths

    project_root = _create_recipe_column_project(
        tmp_path, recipe_cells=["detailed", "detailed"]
    )
    _edit_project_yaml(project_root, recipe_field="recipe", default_recipe="summary")

    run_root = _create_production_run(project_root, "summary-production-20260319-143000")

    run_paths = RunPaths.for_root(run_root)
    run_manifest = read_json_file(run_paths.manifest_file)
    frozen_config = read_yaml_file(run_paths.config_file)
    assert run_manifest["recipe_name"] == "detailed"
    assert run_manifest["recipe_names"] == []
    assert frozen_config["recipe"]["name"] == "detailed"
    assert run_paths.config_file == run_root / "frozen" / "detailed" / "recipe.yaml"
    assert (run_paths.prompts_dir / "prompt.txt").read_text() == "Summarize {title} in detail."
    assert _job_recipe_names(run_root) == {"0001": None, "0002": None}


def test_two_recipes_across_rows_freeze_the_multi_recipe_layout(tmp_path: Path) -> None:
    from genmaster.project.paths import read_json_file
    from genmaster.runs.storage import RunPaths

    project_root = _create_recipe_column_project(tmp_path, recipe_cells=["", "detailed"])
    _edit_project_yaml(project_root, recipe_field="recipe", default_recipe="summary")

    run_root = _create_production_run(project_root, "summary-production-20260319-143000")

    run_paths = RunPaths.for_root(run_root)
    run_manifest = read_json_file(run_paths.manifest_file)
    from genmaster.runs.storage import RunStorage

    store = RunStorage(run_root)
    assert store.recipe_config_file("summary").exists()
    assert store.recipe_config_file("detailed").exists()
    assert (store.recipe_asset_dir("summary", "prompts") / "system_prompt.txt").exists()
    assert (store.recipe_asset_dir("detailed", "prompts") / "prompt.txt").exists()
    assert not (run_root / "frozen" / "prompts" / "system_prompt.txt").exists()
    assert read_json_file(run_paths.manifest_file)["recipe_name"] == "summary"
    assert run_manifest["recipe_names"] == ["detailed", "summary"]
    assert _job_recipe_names(run_root) == {"0001": None, "0002": "detailed"}


def test_recipe_column_absent_from_the_csv_fails_before_creating_a_run(
    tmp_path: Path,
) -> None:
    project_root = _create_recipe_column_project(tmp_path, recipe_cells=["", "detailed"])
    _edit_project_yaml(project_root, recipe_field="nope", default_recipe="summary")

    with pytest.raises(ValueError, match="Recipe column 'nope' is missing from the source CSV"):
        _create_production_run(project_root, "summary-production-20260319-143000")

    assert not (project_root / "runs" / "summary-production-20260319-143000").exists()


def test_an_unknown_recipe_in_a_cell_creates_the_run_and_tags_the_job(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import read_json_file
    from genmaster.runs.storage import RunPaths

    project_root = _create_recipe_column_project(tmp_path, recipe_cells=["", "sumary"])
    _edit_project_yaml(project_root, recipe_field="recipe", default_recipe="summary")

    run_root = _create_production_run(project_root, "summary-production-20260319-143000")

    run_paths = RunPaths.for_root(run_root)
    run_manifest = read_json_file(run_paths.manifest_file)
    from genmaster.runs.storage import RunStorage

    assert RunStorage(run_root).recipe_config_file("summary").exists()
    assert not RunStorage(run_root).recipe_config_file("sumary").exists()
    assert run_manifest["recipe_names"] == ["summary"]
    assert _job_recipe_names(run_root) == {"0001": None, "0002": "sumary"}


def test_recipe_field_without_a_default_recipe_fails_at_creation(tmp_path: Path) -> None:
    project_root = _create_recipe_column_project(tmp_path, recipe_cells=["", "detailed"])
    _edit_project_yaml(project_root, recipe_field="recipe", default_recipe=None)

    with pytest.raises(ValueError, match="no default recipe"):
        _create_production_run(project_root, "summary-production-20260319-143000")

    assert not (project_root / "runs" / "summary-production-20260319-143000").exists()


def test_sample_runs_ignore_the_recipe_column_entirely(tmp_path: Path) -> None:
    """`sample --recipe A --recipe B` compares recipes on identical rows; honoring a
    per-row override would destroy the comparison, so the column is ignored."""

    from genmaster.project.paths import read_json_file
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set
    from genmaster.runs.service import RunCreateRequest, create_run
    from genmaster.runs.storage import RunPaths

    project_root = _create_recipe_column_project(tmp_path, recipe_cells=["detailed", ""])
    _edit_project_yaml(project_root, recipe_field="recipe", default_recipe="summary")
    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="smoke-2",
            row_count=2,
            seed=42,
        )
    )

    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="sample",
            run_name="summary-sample-20260319-143000",
            sample_set_name="smoke-2",
        )
    )

    run_paths = RunPaths.for_root(run_root)
    run_manifest = read_json_file(run_paths.manifest_file)
    assert run_manifest["recipe_name"] == "summary"
    assert run_manifest["recipe_names"] == []
    assert (run_root / "frozen" / "summary" / "recipe.yaml").is_file()
    assert _job_recipe_names(run_root) == {"0001": None, "0002": None}
