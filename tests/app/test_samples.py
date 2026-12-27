from __future__ import annotations

from pathlib import Path

import pytest

from genmaster.app.recipes import RecipeDefinition
from genmaster.runs.export import WrittenExport


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _sample_project(tmp_path: Path, *, two_recipes: bool = False) -> Path:
    from genmaster.app.projects import CreateProjectRequest, create_project
    from genmaster.app.recipes import CreateRecipeRequest, create_recipe

    workspace = tmp_path / "genmaster"
    source = _write(
        tmp_path / "external/source.csv",
        "title,body\nA,One\nB,Two\nC,Three\n",
    )
    prompt = _write(tmp_path / "external/system.txt", "Summarize.")
    create_project(CreateProjectRequest(workspace, "demo", data_path=source))
    create_recipe(
        CreateRecipeRequest(
            workspace_root=workspace,
            project_name="demo",
            recipe_name="summary",
            definition=RecipeDefinition(
                           api_key_env="GEMINI_API_KEY",
                prompt_mode="default",
                prompt_paths=[prompt],
                selected_fields=["title", "body"],
                attachment_path_fields=[],
            ),
        )
    )
    if two_recipes:
        custom = _write(tmp_path / "external/custom.txt", "Review {title}: {body}")
        create_recipe(
            CreateRecipeRequest(
                workspace_root=workspace,
                project_name="demo",
                recipe_name="review",
                definition=RecipeDefinition(
                               api_key_env="GEMINI_API_KEY",
                    prompt_mode="customized",
                    prompt_paths=[custom],
                    selected_fields=["title", "body"],
                    attachment_path_fields=[],
                ),
            )
        )
    return workspace


def test_sample_set_preview_create_list_and_show_are_typed(tmp_path: Path) -> None:
    from genmaster.app.samples import (
        CreateSampleSetRequest,
        create_sample_set,
        list_sample_sets,
        preview_sample_set,
        show_sample_set,
    )

    workspace = _sample_project(tmp_path)
    request = CreateSampleSetRequest(workspace, "demo", "smoke", rows=2, seed=42)
    plan = preview_sample_set(request)

    assert plan.sample_set_name == "smoke"
    assert plan.selected_row_count == 2
    assert not (workspace / "projects/demo/inputs/sample_sets/smoke").exists()

    created = create_sample_set(request)
    assert created.manifest.selected_row_indices == plan.selected_row_indices
    assert created.subset_path.name == "subset.csv"
    assert list_sample_sets(workspace, "demo")[0].sample_set_name == "smoke"
    assert show_sample_set(workspace, "demo", "smoke") == created


def test_sample_set_errors_have_stable_codes_and_details(tmp_path: Path) -> None:
    from genmaster.app.errors import AppError
    from genmaster.app.samples import CreateSampleSetRequest, create_sample_set, show_sample_set

    workspace = _sample_project(tmp_path)
    request = CreateSampleSetRequest(workspace, "demo", "smoke", percent=50)
    create_sample_set(request)

    with pytest.raises(AppError) as duplicate:
        create_sample_set(request)
    with pytest.raises(AppError) as missing:
        show_sample_set(workspace, "demo", "missing")

    assert duplicate.value.code == "sample_set_already_exists"
    assert missing.value.code == "sample_set_not_found"
    assert missing.value.details["candidates"] == ["smoke"]


def test_plan_sample_run_resolves_selectors_without_writing(tmp_path: Path) -> None:
    from genmaster.app.projects import UpdateProjectRequest, update_project
    from genmaster.app.samples import (
        CreateSampleSetRequest,
        SampleRunRequest,
        create_sample_set,
        plan_sample_run,
    )

    workspace = _sample_project(tmp_path)
    create_sample_set(CreateSampleSetRequest(workspace, "demo", "smoke", rows=2))
    update_project(
        UpdateProjectRequest(
            workspace,
            "demo",
            default_recipe="summary",
            default_sample_set="smoke",
        )
    )

    plan = plan_sample_run(SampleRunRequest(workspace, "demo"))

    assert plan.sample_set_name == "smoke"
    assert plan.recipe_names == ["summary"]
    assert plan.selected_row_count == 2
    assert plan.total_jobs == 2
    assert plan.recipes[0].generation.model == "gemini-3.8-flash"
    assert list((workspace / "projects/demo/runs").iterdir()) == []


def test_multi_recipe_result_keeps_each_run_paired_with_its_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import samples as app_samples
    from genmaster.app.samples import (
        CreateSampleSetRequest,
        SampleRunRequest,
        create_sample_set,
        execute_sample_run,
        plan_sample_run,
    )

    workspace = _sample_project(tmp_path, two_recipes=True)
    create_sample_set(CreateSampleSetRequest(workspace, "demo", "smoke", rows=2))
    plan = plan_sample_run(
        SampleRunRequest(workspace, "demo", "smoke", ["summary", "review"])
    )
    monkeypatch.setattr(app_samples, "verify_generation_preflight", lambda **kwargs: None)
    monkeypatch.setattr(app_samples, "_prepare_run_execution", lambda *args, **kwargs: object())
    monkeypatch.setattr(app_samples, "execute_run", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        app_samples,
        "write_sample_comparison",
        lambda roots: WrittenExport(
            workspace / "projects/demo/compare/comparison-1/comparison.xlsx"
        ),
    )

    result = execute_sample_run(plan)

    assert [run.recipe_name for run in result.runs] == ["summary", "review"]
    for run in result.runs:
        assert run.run_name == plan.planned_run_names[run.recipe_name]
        assert run.run_path.name == run.run_name
        assert run.log_path.is_relative_to(run.run_path)
    assert result.runs[0].run_path != result.runs[1].run_path
    assert result.runs[0].log_path != result.runs[1].log_path


def test_sample_execution_uses_one_plan_wide_progress_callback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import samples as app_samples
    from genmaster.app.runs import ExecutionProgressEvent
    from genmaster.app.samples import (
        CreateSampleSetRequest,
        SampleRunRequest,
        create_sample_set,
        execute_sample_run,
        plan_sample_run,
    )
    from genmaster.runs.execute import RunProgressEvent

    workspace = _sample_project(tmp_path, two_recipes=True)
    create_sample_set(CreateSampleSetRequest(workspace, "demo", "smoke", rows=2))
    plan = plan_sample_run(
        SampleRunRequest(workspace, "demo", "smoke", ["summary", "review"])
    )
    monkeypatch.setattr(app_samples, "verify_generation_preflight", lambda **kwargs: None)
    monkeypatch.setattr(app_samples, "_prepare_run_execution", lambda *args, **kwargs: object())
    monkeypatch.setattr(app_samples, "write_sample_comparison", lambda roots: None)

    def fake_execute(
        run_root: Path, connector: object, *, held_back, approval, progress_callback
    ) -> None:
        del connector, held_back, approval
        progress_callback(
            RunProgressEvent("job_completed", run_root, run_root.name, 2, 2, "0002")
        )

    monkeypatch.setattr(app_samples, "execute_run", fake_execute)
    events: list[ExecutionProgressEvent] = []

    execute_sample_run(plan, progress_callback=events.append)

    assert [event.total_jobs for event in events] == [4, 4]
    assert [event.completed_jobs for event in events] == [2, 4]


def test_compare_sample_runs_returns_typed_artifact_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import samples as app_samples
    from genmaster.app.samples import (
        CompareSampleRunsRequest,
        CreateSampleSetRequest,
        compare_sample_runs,
        create_sample_set,
    )
    from genmaster.runs.service import RunCreateRequest, create_run

    workspace = _sample_project(tmp_path)
    project_root = workspace / "projects/demo"
    create_sample_set(CreateSampleSetRequest(workspace, "demo", "smoke", rows=2))
    for name in ("run-a", "run-b"):
        create_run(
            RunCreateRequest(
                project_root,
                "summary",
                "sample",
                name,
                "smoke",
            )
        )
    compare_root = project_root / "compare/one"
    monkeypatch.setattr(
        app_samples,
        "write_sample_comparison",
        lambda roots: WrittenExport(compare_root / "comparison.xlsx"),
    )

    result = compare_sample_runs(
        CompareSampleRunsRequest(workspace, "demo", ["run-a", "run-b"])
    )

    assert result.run_names == ["run-a", "run-b"]
    assert result.comparison_root == compare_root
    assert result.workbook_path == compare_root / "comparison.xlsx"


def test_sample_execution_translates_missing_key_to_stable_app_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import samples as app_samples
    from genmaster.app.errors import AppError
    from genmaster.app.samples import (
        CreateSampleSetRequest,
        SampleRunRequest,
        create_sample_set,
        execute_sample_run,
        plan_sample_run,
    )
    from genmaster.errors import MissingApiKeyError

    workspace = _sample_project(tmp_path)
    create_sample_set(CreateSampleSetRequest(workspace, "demo", "smoke", rows=2))
    plan = plan_sample_run(SampleRunRequest(workspace, "demo", "smoke", ["summary"]))
    monkeypatch.setattr(
        app_samples,
        "verify_generation_preflight",
        lambda **kwargs: (_ for _ in ()).throw(
            MissingApiKeyError(
                operation="start a sample run",
                env_path=workspace / "projects/demo/.env",
            )
        ),
    )

    with pytest.raises(AppError) as error:
        execute_sample_run(plan)

    assert error.value.code == "missing_key"
    assert error.value.details["variable"] == "GEMINI_API_KEY"
