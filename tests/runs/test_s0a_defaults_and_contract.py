from __future__ import annotations

from pathlib import Path

import pytest

from genmaster.app.recipes import RecipeDefinition


def test_retry_count_defaults_across_models_and_app_requests(tmp_path: Path) -> None:
    from genmaster.app.recipes import CreateRecipeRequest
    from genmaster.app.runs import OneShotRunRequest
    from genmaster.project.models import RecipeGenerationConfig

    prompt = tmp_path / "system.txt"
    assert RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", ).retry_count == 3
    assert (
        CreateRecipeRequest(
            workspace_root=tmp_path,
            project_name="demo",
            recipe_name="summary",
            definition=RecipeDefinition(
                           api_key_env="GEMINI_API_KEY",
                prompt_mode="default",
                prompt_paths=[prompt],
                selected_fields=[],
                attachment_path_fields=[],
            ),
        ).definition.retry_count
        == 3
    )
    assert (
        OneShotRunRequest(
            workspace_root=tmp_path,
            data_path=tmp_path / "source.csv",
            recipe_name="summary",
            definition=RecipeDefinition(
                           api_key_env="GEMINI_API_KEY",
                prompt_mode="default",
                prompt_paths=[prompt],
                selected_fields=[],
                attachment_path_fields=[],
            ),
        ).definition.retry_count
        == 3
    )


def test_recipe_update_omission_preserves_the_default_retry_count(tmp_path: Path) -> None:
    from genmaster.app.projects import CreateProjectRequest, create_project
    from genmaster.app.recipes import (
        CreateRecipeRequest,
        UpdateRecipeRequest,
        create_recipe,
        update_recipe,
    )

    workspace = tmp_path / "genmaster"
    source = tmp_path / "source.csv"
    source.write_text("title\nAlpha\n", encoding="utf-8")
    create_project(
        CreateProjectRequest(workspace_root=workspace, project_name="demo", data_path=source)
    )
    prompt = tmp_path / "system.txt"
    prompt.write_text("Summarize each row.", encoding="utf-8")
    created = create_recipe(
        CreateRecipeRequest(
            workspace_root=workspace,
            project_name="demo",
            recipe_name="summary",
            definition=RecipeDefinition(
                           api_key_env="GEMINI_API_KEY",
                prompt_mode="default",
                prompt_paths=[prompt],
                selected_fields=["title"],
                attachment_path_fields=[],
            ),
        )
    )

    updated = update_recipe(
        UpdateRecipeRequest(
            workspace_root=workspace,
            project_name="demo",
            recipe_name="summary",
            selected_fields=[],
        )
    )

    assert created.config.generation.retry_count == 3
    assert updated.config.generation.retry_count == 3


def test_recipe_and_one_shot_cli_defaults_pass_three_retries(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from typer.testing import CliRunner

    from genmaster.app import recipes, runs
    from genmaster.app.errors import AppError
    from genmaster.cli.commands.recipe import recipe_app
    from genmaster.cli.commands.run import run_app
    from genmaster.cli.context import InvocationContext, OutputFormat

    context = InvocationContext(tmp_path / "genmaster", OutputFormat.HUMAN, False)
    captured_recipes: list[recipes.CreateRecipeRequest] = []
    captured_one_shots: list[runs.OneShotRunRequest] = []

    def capture_recipe(request: recipes.CreateRecipeRequest):
        captured_recipes.append(request)
        raise AppError("captured", "stop after capture")

    def capture_one_shot(request: runs.OneShotRunRequest):
        captured_one_shots.append(request)
        raise AppError("captured", "stop after capture")

    monkeypatch.setattr(recipes, "create_recipe", capture_recipe)
    monkeypatch.setattr(runs, "plan_one_shot", capture_one_shot)
    runner = CliRunner()
    common = [
        "--prompt-mode",
        "default",
        "--prompt-instructions",
        str(tmp_path / "system.txt"),
        "--field",
        "title",
        "--no-structured-output",
    ]
    recipe_result = runner.invoke(
        recipe_app,
        [
            "create",
            "demo",
            "summary",
            *common,
            "--api-format",
            "gemini",
            "--model",
            "gemini-test",
        ],
        obj=context,
    )
    one_shot_result = runner.invoke(
        run_app,
        [
            "one-shot",
            "--data",
            str(tmp_path / "source.csv"),
            "--recipe-name",
            "summary",
            *common,
        ],
        obj=context,
    )

    assert recipe_result.exit_code == 1, recipe_result.stdout
    assert one_shot_result.exit_code == 1, one_shot_result.stdout
    assert captured_recipes[0].definition.retry_count == 3
    assert captured_one_shots[0].definition.retry_count == 3


def _stamp_contract_version(run_root: Path, version: int) -> None:
    from genmaster.project.paths import atomic_write_json, read_json_file
    from genmaster.runs.storage import RunPaths

    manifest_path = RunPaths.for_root(run_root).manifest_file
    manifest = read_json_file(manifest_path)
    manifest["parameter_contract_version"] = version
    atomic_write_json(manifest_path, manifest)


class _SyncConnector:
    api_format = "gemini"

    def __init__(self) -> None:
        self.calls = 0

    def generate(self, prepared):
        from genmaster.providers.models import ProviderResponse

        del prepared
        self.calls += 1
        return ProviderResponse(text="ok")


def test_contract_three_sync_run_refuses_dispatch_before_a_provider_call(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import execute_run
    from tests.runs.test_execute import _create_project_and_run

    run_root = _create_project_and_run(tmp_path)
    _stamp_contract_version(run_root, 3)
    connector = _SyncConnector()

    with pytest.raises(ValueError, match="create a new run"):
        execute_run(run_root, connector)

    assert connector.calls == 0


def test_contract_three_batch_refuses_new_submission_but_preserves_submitted_batch(
    tmp_path: Path,
) -> None:
    from genmaster.runs.batch import submit_batch_run
    from tests.runs.test_batch import _create_batch_run, _PreparingConnector

    unsubmitted_root = _create_batch_run(tmp_path / "unsubmitted")
    _stamp_contract_version(unsubmitted_root, 3)
    unsubmitted_connector = _PreparingConnector()

    with pytest.raises(ValueError, match="create a new run"):
        submit_batch_run(unsubmitted_root, unsubmitted_connector)

    assert unsubmitted_connector.prepare_calls == 0
    assert unsubmitted_connector.create_calls == 0

    submitted_root = _create_batch_run(tmp_path / "submitted")
    first_connector = _PreparingConnector()
    submitted = submit_batch_run(submitted_root, first_connector)
    assert submitted.manifest.state == "submitted"
    _stamp_contract_version(submitted_root, 3)

    retry_connector = _PreparingConnector()
    existing = submit_batch_run(submitted_root, retry_connector)

    assert existing.manifest.state == "submitted"
    assert retry_connector.prepare_calls == 0
    assert retry_connector.create_calls == 0
