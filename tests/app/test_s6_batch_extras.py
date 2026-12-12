"""S6 batch extras guards: every new-submission route stops before provider work."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from genmaster.app.errors import AppError
from genmaster.app.recipes import RecipeDefinition
from genmaster.app.runs import (
    OneShotRunRequest,
    ResumeRunRequest,
    StartRunRequest,
    _execute_one_shot,
    _execute_resume_jobs,
    execute_project_batch_run,
    plan_one_shot,
    plan_resume,
    plan_run_start,
)
from genmaster.errors import GenerationConfigError
from genmaster.project.paths import atomic_write_yaml, read_yaml_file
from genmaster.project.service import RecipeUpsertRequest
from genmaster.runs.batch import submit_batch_run
from genmaster.runs.models import BatchManifest, BatchRequestRecord
from genmaster.runs.service import RunCreateRequest, create_run, freeze_run
from genmaster.runs.storage import RunPaths, RunStorage
from tests._projects import create_project_with_recipe
from tests.runs.test_batch import _PreparingConnector

_EXTRAS = {"generation_config": {"temperature": 0.2}}


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _project(tmp_path: Path, *, extra_body: dict[str, Any] | None = None) -> Path:
    source_csv = _write_text(tmp_path / "external/source.csv", "title\nAlpha\n")
    prompt = _write_text(tmp_path / "external/system.txt", "Summarize.")
    project_root = tmp_path / "genmaster/projects/demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["title"],
            structured_output=False,
            api_format="gemini",
            model="stub-gemini",
            extra_body=extra_body or {},
        ),
    )
    return project_root


def _edit_recipe_extras(project_root: Path, extras: dict[str, Any]) -> None:
    recipe_file = project_root / "recipes/summary/recipe.yaml"
    payload = read_yaml_file(recipe_file)
    payload["generation"]["extra_body"] = extras
    atomic_write_yaml(recipe_file, payload)


def _edit_frozen_extras(run_root: Path, extras: dict[str, Any]) -> None:
    config_file = RunPaths.for_root(run_root).config_file
    payload = read_yaml_file(config_file)
    payload["generation"]["extra_body"] = extras
    atomic_write_yaml(config_file, payload)


def _edit_frozen_options_field(run_root: Path, field: str) -> None:
    config_file = RunPaths.for_root(run_root).config_file
    payload = read_yaml_file(config_file)
    payload["input"]["provider_options_field"] = field
    atomic_write_yaml(config_file, payload)


def test_production_batch_planning_and_execution_refuse_extras_before_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs

    planning_workspace = tmp_path / "planning/genmaster"
    refused_project = _project(tmp_path / "planning", extra_body=_EXTRAS)
    with pytest.raises(AppError) as planning_error:
        plan_run_start(
            StartRunRequest(planning_workspace, "demo", recipe_name="summary", batch=True)
        )
    assert "generation.extra_body" in planning_error.value.message
    assert list((refused_project / "runs").iterdir()) == []

    project_root = _project(tmp_path / "execution")
    plan = plan_run_start(
        StartRunRequest(
            tmp_path / "execution/genmaster", "demo", recipe_name="summary", batch=True
        )
    )
    _edit_recipe_extras(project_root, _EXTRAS)

    def unexpected_client(*args: object, **kwargs: object) -> object:
        raise AssertionError("batch extras reached connector construction")

    monkeypatch.setattr(app_runs, "_prepare_run_execution", unexpected_client)
    with pytest.raises(GenerationConfigError, match="generation.extra_body"):
        execute_project_batch_run(plan)
    assert not (project_root / "runs" / plan.run_name).exists()


def _one_shot_request(tmp_path: Path, *, extras: dict[str, Any] | None = None):
    data_path = _write_text(tmp_path / "external/one-shot.csv", "title\nAlpha\n")
    prompt = _write_text(tmp_path / "external/system.txt", "Summarize.")
    return OneShotRunRequest(
        workspace_root=tmp_path / "genmaster",
        data_path=data_path,
        recipe_name="summary",
        batch=True,
        definition=RecipeDefinition(
                       api_key_env="GEMINI_API_KEY",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["title"],
            attachment_path_fields=[],
            api_format="gemini",
            model="stub-gemini",
            extra_body=extras or {},
        ),
    )


def test_one_shot_batch_planning_and_execution_refuse_extras_before_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs

    with pytest.raises(AppError) as planning_error:
        plan_one_shot(_one_shot_request(tmp_path / "planning", extras=_EXTRAS))
    assert "generation.extra_body" in planning_error.value.message
    assert not (tmp_path / "planning/genmaster").exists()

    plan = plan_one_shot(_one_shot_request(tmp_path / "execution"))
    assert plan.definition is not None
    tampered = replace(
        plan,
        generation=plan.generation.model_copy(update={"extra_body": _EXTRAS}),
        definition=replace(plan.definition, extra_body=_EXTRAS),
    )

    def unexpected_client(*args: object, **kwargs: object) -> object:
        raise AssertionError("batch extras reached connector construction")

    monkeypatch.setattr(app_runs, "_prepare_run_execution", unexpected_client)
    with pytest.raises(GenerationConfigError, match="generation.extra_body"):
        _execute_one_shot(tampered)
    assert not tampered.project_root.exists()


def test_one_shot_batch_execution_refuses_the_options_column_before_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs

    plan = plan_one_shot(_one_shot_request(tmp_path))
    assert plan.definition is not None
    tampered = replace(
        plan,
        provider_options_field="request_options",
        definition=replace(plan.definition, provider_options_field="request_options"),
    )

    def unexpected_client(*args: object, **kwargs: object) -> object:
        raise AssertionError("batch row options reached connector construction")

    monkeypatch.setattr(app_runs, "_prepare_run_execution", unexpected_client)
    with pytest.raises(GenerationConfigError, match="provider_options_field"):
        _execute_one_shot(tampered)
    assert not tampered.project_root.exists()


def _prepared_batch_run(tmp_path: Path) -> Path:
    project_root = _project(tmp_path)
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20261017-000000",
            sample_set_name=None,
            execution_mode="batch",
        )
    )
    freeze_run(run_root)
    snapshot = RunStorage(run_root).snapshot()
    assert snapshot.run.execution_fingerprint is not None
    now = "2026-10-17T00:00:00Z"
    frozen_config = read_yaml_file(
        RunStorage(run_root).recipe_config_file(snapshot.run.recipe_name)
    )
    RunStorage(run_root).append(
        "batch_state_changed",
        data=BatchManifest(
            run_name=snapshot.run.run_name,
            display_name=snapshot.run.run_name,
            state="prepared",
            model=frozen_config["generation"]["model"],
            api_format=frozen_config["generation"]["api_format"],
            execution_fingerprint=snapshot.run.execution_fingerprint,
            requests=[
                BatchRequestRecord(
                    job_id="0001", key="0001", request_text="Alpha"
                )
            ],
            created_at=now,
            updated_at=now,
        ).model_dump(mode="json"),
    )
    return run_root


def test_resume_batch_preparation_refuses_extras_before_connector(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs

    run_root = _prepared_batch_run(tmp_path / "resume")
    project_root = run_root.parents[1]
    workspace = project_root.parents[1]
    plan = plan_resume(
        ResumeRunRequest(workspace, project_root.name, run_root.name)
    )
    assert plan.batch_action == "submit"
    _edit_frozen_extras(run_root, _EXTRAS)

    def unexpected_client(*args: object, **kwargs: object) -> object:
        raise AssertionError("batch extras reached connector construction")

    monkeypatch.setattr(app_runs, "build_provider_connector", unexpected_client)
    with pytest.raises(GenerationConfigError, match="generation.extra_body"):
        _execute_resume_jobs(plan)


def test_resume_batch_preparation_refuses_the_options_column_before_connector(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs

    planning_run = _prepared_batch_run(tmp_path / "planning")
    _edit_frozen_options_field(planning_run, "request_options")
    planning_project = planning_run.parents[1]
    with pytest.raises(AppError) as planning_error:
        plan_resume(
            ResumeRunRequest(
                planning_project.parents[1], planning_project.name, planning_run.name
            )
        )
    assert "provider_options_field" in planning_error.value.message

    run_root = _prepared_batch_run(tmp_path / "execution")
    project_root = run_root.parents[1]
    plan = plan_resume(
        ResumeRunRequest(project_root.parents[1], project_root.name, run_root.name)
    )
    _edit_frozen_options_field(run_root, "request_options")

    def unexpected_client(*args: object, **kwargs: object) -> object:
        raise AssertionError("batch row options reached connector construction")

    monkeypatch.setattr(app_runs, "build_provider_connector", unexpected_client)
    with pytest.raises(GenerationConfigError, match="provider_options_field"):
        _execute_resume_jobs(plan)


def test_run_batch_submission_refuses_frozen_extras_before_upload(
    tmp_path: Path,
) -> None:
    run_root = create_run(
        RunCreateRequest(
            project_root=_project(tmp_path / "submission"),
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20261017-000001",
            sample_set_name=None,
            execution_mode="batch",
        )
    )
    _edit_frozen_extras(run_root, _EXTRAS)
    connector = _PreparingConnector()

    with pytest.raises(GenerationConfigError, match="generation.extra_body"):
        submit_batch_run(run_root, connector)

    assert connector.prepare_calls == 0
    assert connector.create_calls == 0
    assert RunStorage(run_root).snapshot().batch is None
