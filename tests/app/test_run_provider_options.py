"""Sample, production and one-shot planning plus the batch wrapper's options rejection."""

from __future__ import annotations

from pathlib import Path

import pytest

from genmaster.app.errors import AppError
from tests.app.test_runs import _FakeBatchConnector, _patch_batch_connector, _write_text


def _project_with_options_column(tmp_path: Path, *, two_recipes: bool = False) -> Path:
    """A project whose CSV has a request_options column and a recipe naming it."""

    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/demo/source.csv",
        "title,body,recipe,request_options\n"
        "Alpha,First row,,\n"
        'Beta,Second row,review,"{""temperature"":0.7}"\n',
    )
    system_prompt = _write_text(tmp_path / "external/demo/system.txt", "Summarize.")
    project_root = tmp_path / "genmaster" / "projects" / "demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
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
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
            api_format="openai-chat",
            model="example-model",
            provider_options_field="request_options",
        ),
    )
    if two_recipes:
        review_prompt = _write_text(tmp_path / "external/demo/review.txt", "Review {title}.")
        create_or_update_recipe(
            project_root,
            RecipeUpsertRequest(
                api_key_env="GEMINI_API_KEY",
                recipe_name="review",
                prompt_mode="customized",
                prompt_paths=[review_prompt],
                selected_fields=["title"],
                structured_output=False,
            ),
        )
        project_file = project_root / "project.yaml"
        payload = read_yaml_file(project_file)
        payload["project"]["recipe_field"] = "recipe"
        payload["project"]["default_recipe"] = "summary"
        atomic_write_yaml(project_file, payload)
    return project_root


def _hand_edit_recipe(
    project_root: Path,
    recipe: str,
    *,
    api_format: str | None = None,
    extra_body: dict | None = None,
    **input_values: object,
) -> None:
    """Write config keys directly, the way a hand-edited recipe.yaml would."""

    from genmaster.project.paths import atomic_write_yaml, read_yaml_file

    recipe_file = project_root / "recipes" / recipe / "recipe.yaml"
    payload = read_yaml_file(recipe_file)
    payload["input"].update(input_values)
    if api_format is not None:
        payload["generation"]["api_format"] = api_format
    if extra_body is not None:
        payload["generation"]["extra_body"] = extra_body
    atomic_write_yaml(recipe_file, payload)


def _sample_workspace(tmp_path: Path) -> Path:
    return tmp_path / "genmaster"


def test_a_sample_plan_carries_each_recipes_options_field(tmp_path: Path) -> None:
    from genmaster.app.samples import (
        CreateSampleSetRequest,
        SampleRunRequest,
        create_sample_set,
        plan_sample_run,
    )

    project_root = _project_with_options_column(tmp_path, two_recipes=True)
    _hand_edit_recipe(
        project_root,
        "review",
        api_format="openai-chat",
        provider_options_field="request_options",
    )
    create_sample_set(
        CreateSampleSetRequest(_sample_workspace(tmp_path), "demo", "smoke", rows=2, seed=42)
    )

    plan = plan_sample_run(
        SampleRunRequest(_sample_workspace(tmp_path), "demo", "smoke", ["summary", "review"])
    )

    by_recipe = {recipe.recipe_name: recipe for recipe in plan.recipes}
    assert by_recipe["summary"].provider_options_field == "request_options"
    assert by_recipe["review"].provider_options_field == "request_options"


def test_a_sample_run_sends_each_locked_rows_merged_options(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A sample run applies the chosen recipe's options column to its locked rows.

    Only the connector factory is stubbed: the real runs are created from the locked
    sample rows and the real executor builds and sends each job's request.
    """

    from genmaster.app import samples as app_samples
    from genmaster.app.samples import (
        CreateSampleSetRequest,
        SampleRunRequest,
        create_sample_set,
        execute_sample_run,
        plan_sample_run,
    )
    from genmaster.project.paths import read_yaml_file
    from tests.runs.test_execute import FakeConnector

    project_root = _project_with_options_column(tmp_path)
    _hand_edit_recipe(project_root, "summary", extra_body={"service_tier": "flex"})
    create_sample_set(
        CreateSampleSetRequest(_sample_workspace(tmp_path), "demo", "smoke", rows=2, seed=42)
    )
    plan = plan_sample_run(
        SampleRunRequest(_sample_workspace(tmp_path), "demo", "smoke", ["summary"])
    )

    connector = FakeConnector(["first", "second"])
    monkeypatch.setattr(app_samples, "verify_generation_preflight", lambda **kwargs: None)
    monkeypatch.setattr(app_samples, "_prepare_run_execution", lambda *args, **kwargs: connector)

    execute_sample_run(plan)

    # Alpha's locked row has a blank cell, Beta's carries {"temperature": 0.7}; each job
    # merged its own frozen cell over the recipe defaults.
    assert sorted(connector.extra_bodies, key=lambda extras: "temperature" in extras) == [
        {"service_tier": "flex"},
        {"service_tier": "flex", "temperature": 0.7},
    ]
    run_roots = [path for path in (project_root / "runs").iterdir() if path.is_dir()]
    assert len(run_roots) == 1
    from genmaster.runs.storage import RunPaths

    frozen = read_yaml_file(RunPaths.for_root(run_roots[0]).config_file)
    assert frozen["input"]["provider_options_field"] == "request_options"


def test_a_later_sample_recipes_bad_configuration_fails_before_the_first_run(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The second recipe is checked before the first one can spend anything.

    The plan is built from a valid project and the project source CSV then loses the
    configured column, so this exercises execution preflight: it reads the plan's recipes
    against the current headers before creating the first sample run.
    """

    from genmaster.app import samples as app_samples
    from genmaster.app.errors import AppError
    from genmaster.app.samples import (
        CreateSampleSetRequest,
        SampleRunRequest,
        create_sample_set,
        execute_sample_run,
        plan_sample_run,
    )

    project_root = _project_with_options_column(tmp_path, two_recipes=True)
    _hand_edit_recipe(
        project_root,
        "review",
        api_format="openai-chat",
        provider_options_field="request_options",
    )
    create_sample_set(
        CreateSampleSetRequest(_sample_workspace(tmp_path), "demo", "smoke", rows=2, seed=42)
    )
    plan = plan_sample_run(
        SampleRunRequest(_sample_workspace(tmp_path), "demo", "smoke", ["summary", "review"])
    )
    _write_text(
        project_root / "inputs/source.csv",
        "title,body,recipe\nAlpha,First row,\nBeta,Second row,review\n",
    )
    executed: list[Path] = []
    monkeypatch.setattr(app_samples, "verify_generation_preflight", lambda **kwargs: None)
    monkeypatch.setattr(app_samples, "_prepare_run_execution", lambda *args, **kwargs: object())
    monkeypatch.setattr(
        app_samples, "execute_run", lambda run_root, connector: executed.append(run_root)
    )

    with pytest.raises(AppError) as error:
        execute_sample_run(plan)

    assert "provider_options_field" in error.value.message
    assert "request_options" in error.value.message
    assert "Available headers" in error.value.message
    assert executed == []
    assert not any(path.is_dir() for path in (project_root / "runs").iterdir())


def test_execute_project_run_preflights_every_recipes_options_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A multi-recipe run hears about every applicable recipe before the first spends.

    Execution preflight reloads the applicable recipes, so a recipe broken after planning
    still fails the run before its directory exists.
    """

    from genmaster.app import runs as app_runs
    from genmaster.app.runs import StartRunRequest, execute_project_run, plan_run_start

    project_root = _project_with_options_column(tmp_path, two_recipes=True)
    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )
    _hand_edit_recipe(project_root, "review", provider_options_field="request_optionz")
    monkeypatch.setattr(app_runs, "verify_generation_preflight", lambda **kwargs: None)

    with pytest.raises(ValueError, match="provider_options_field"):
        execute_project_run(plan)

    assert not (project_root / "runs" / plan.run_name).exists()
    assert list((project_root / "runs").iterdir()) == []


def test_project_run_planning_accepts_a_gemini_recipe_with_an_options_field(
    tmp_path: Path,
) -> None:
    from genmaster.app.runs import StartRunRequest, plan_run_start

    project_root = _project_with_options_column(tmp_path)
    _hand_edit_recipe(
        project_root,
        "summary",
        api_format="gemini",
        provider_options_field="request_options",
    )

    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )

    assert plan.recipes[0].provider_options_field == "request_options"
    assert list((project_root / "runs").iterdir()) == []


def test_execute_project_batch_run_rejects_an_options_field_before_upload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Batch is Gemini-only, so a configured field is a configuration error, not a row one.

    The recipe switches to gemini after planning: the lower-level submission guard rereads
    the recipe, so it still refuses before anything can be uploaded.
    """

    from genmaster.app.runs import StartRunRequest, execute_project_batch_run, plan_run_start

    project_root = _project_with_options_column(tmp_path)
    connector = _FakeBatchConnector()
    _patch_batch_connector(monkeypatch, connector)
    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )
    _hand_edit_recipe(
        project_root,
        "summary",
        api_format="gemini",
        provider_options_field="request_options",
    )

    with pytest.raises(ValueError, match="provider_options_field") as exc_info:
        execute_project_batch_run(plan)

    assert "run synchronously" in str(exc_info.value)
    assert not (project_root / "runs" / plan.run_name).exists()
    assert connector.prepare_calls == 0
    assert connector.create_calls == 0


def test_a_gemini_options_field_is_accepted_even_when_every_cell_is_blank(
    tmp_path: Path,
) -> None:
    """Blank cells are ordinary no-override rows on a Gemini normal run."""

    from genmaster.app.runs import StartRunRequest, plan_run_start
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/demo/source.csv",
        "title,body,request_options\nAlpha,First row,\nBeta,Second row,\n",
    )
    system_prompt = _write_text(tmp_path / "external/demo/system.txt", "Summarize.")
    project_root = tmp_path / "genmaster" / "projects" / "demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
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
    _hand_edit_recipe(project_root, "summary", provider_options_field="request_options")

    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )

    assert plan.recipes[0].provider_options_field == "request_options"
    assert list((project_root / "runs").iterdir()) == []

def _project_snapshot(project_root: Path) -> set[str]:
    return {
        path.relative_to(project_root).as_posix()
        for path in project_root.rglob("*")
        if path.is_file()
    }


def _forbid_preflight(monkeypatch: pytest.MonkeyPatch, module) -> None:
    """Fail the test if a planning path reads credentials or builds a provider client."""

    def unexpected(**kwargs: object) -> None:
        raise AssertionError("planning must not run execution preflight")

    monkeypatch.setattr(module, "verify_generation_preflight", unexpected)


def _drop_provider_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)


def test_plan_run_start_checks_the_options_column_without_spending(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A dry run fails on a bad configuration, with no credentials and no writes at all."""

    from genmaster.app import runs as app_runs
    from genmaster.app.runs import StartRunRequest, plan_run_start

    project_root = _project_with_options_column(tmp_path)
    _hand_edit_recipe(project_root, "summary", provider_options_field="request_optionz")
    before = _project_snapshot(project_root)
    _drop_provider_keys(monkeypatch)
    _forbid_preflight(monkeypatch, app_runs)

    with pytest.raises(AppError, match="request_optionz") as exc_info:
        plan_run_start(
            StartRunRequest(
                workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
            )
        )

    assert "Available headers" in str(exc_info.value)
    assert "genmaster run start demo --recipe summary --dry-run" in str(exc_info.value)
    assert _project_snapshot(project_root) == before


def test_plan_sample_run_checks_every_selected_recipe_without_spending(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import samples as app_samples
    from genmaster.app.samples import (
        CreateSampleSetRequest,
        SampleRunRequest,
        create_sample_set,
        plan_sample_run,
    )

    project_root = _project_with_options_column(tmp_path, two_recipes=True)
    create_sample_set(
        CreateSampleSetRequest(_sample_workspace(tmp_path), "demo", "smoke", rows=2, seed=42)
    )
    _hand_edit_recipe(
        project_root,
        "review",
        api_format="openai-chat",
        provider_options_field="request_optionz",
    )
    before = _project_snapshot(project_root)
    _drop_provider_keys(monkeypatch)
    _forbid_preflight(monkeypatch, app_samples)

    with pytest.raises(ValueError, match="request_optionz"):
        plan_sample_run(
            SampleRunRequest(_sample_workspace(tmp_path), "demo", "smoke", ["summary", "review"])
        )

    assert _project_snapshot(project_root) == before


def test_plan_sample_run_accepts_the_options_column_on_gemini(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import samples as app_samples
    from genmaster.app.samples import (
        CreateSampleSetRequest,
        SampleRunRequest,
        create_sample_set,
        plan_sample_run,
    )

    project_root = _project_with_options_column(tmp_path)
    _hand_edit_recipe(
        project_root,
        "summary",
        api_format="gemini",
        provider_options_field="request_options",
    )
    create_sample_set(
        CreateSampleSetRequest(_sample_workspace(tmp_path), "demo", "smoke", rows=2, seed=42)
    )
    before = _project_snapshot(project_root)
    _drop_provider_keys(monkeypatch)
    _forbid_preflight(monkeypatch, app_samples)

    plan = plan_sample_run(
        SampleRunRequest(_sample_workspace(tmp_path), "demo", "smoke", ["summary"])
    )

    assert plan.recipes[0].provider_options_field == "request_options"
    assert _project_snapshot(project_root) == before


def test_a_malformed_row_cell_does_not_fail_planning(tmp_path: Path) -> None:
    """Planning checks configuration prerequisites, not row cells.

    The malformed cell below is the execution path's non-retryable row failure; a dry run
    must not claim to have validated it.
    """

    from genmaster.app.runs import StartRunRequest, plan_run_start

    project_root = _project_with_options_column(tmp_path)
    _write_text(
        project_root / "inputs/source.csv",
        "title,body,recipe,request_options\n"
        "Alpha,First row,,\n"
        "Beta,Second row,,{not json\n",
    )

    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )

    assert plan.recipe_name == "summary"
    assert [recipe.provider_options_field for recipe in plan.recipes] == ["request_options"]
    assert list((project_root / "runs").iterdir()) == []


def test_sample_planning_runs_the_same_configuration_validator(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A hand-edited recipe the current contract refuses fails sample planning too."""

    from genmaster.app import samples as app_samples
    from genmaster.app.errors import AppError
    from genmaster.app.samples import (
        CreateSampleSetRequest,
        SampleRunRequest,
        create_sample_set,
        plan_sample_run,
    )
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file

    project_root = _project_with_options_column(tmp_path)
    create_sample_set(
        CreateSampleSetRequest(_sample_workspace(tmp_path), "demo", "smoke", rows=2, seed=42)
    )
    recipe_file = project_root / "recipes/summary/recipe.yaml"
    payload = read_yaml_file(recipe_file)
    payload["generation"]["media_resolution"] = "high"
    atomic_write_yaml(recipe_file, payload)
    before = _project_snapshot(project_root)
    _drop_provider_keys(monkeypatch)
    _forbid_preflight(monkeypatch, app_samples)

    with pytest.raises(AppError, match="media_resolution"):
        plan_sample_run(SampleRunRequest(_sample_workspace(tmp_path), "demo", "smoke", ["summary"]))

    assert _project_snapshot(project_root) == before


def _one_shot_request(tmp_path: Path, source_text: str, **overrides: object):
    from genmaster.app.runs import OneShotRunRequest

    values: dict[str, object] = {
        "workspace_root": tmp_path / "genmaster",
        "data_path": _write_text(tmp_path / "external/one-shot.csv", source_text),
        "recipe_name": "summary",
        "prompt_mode": "default",
        "prompt_paths": [_write_text(tmp_path / "external/system.txt", "Summarize.")],
        "selected_fields": ["title"],
        "attachment_path_fields": [],
        "api_format": "openai-chat",
        "model": "example-model",
        "api_key_env": "OPENAI_API_KEY",
        "provider_options_field": "request_options",
    }
    values.update(overrides)
    from genmaster.app.recipes import RecipeDefinition

    identity = {name: values.pop(name) for name in
                ['workspace_root', 'data_path', 'recipe_name', 'batch', 'limit'] if name in values}
    return OneShotRunRequest(**identity, definition=RecipeDefinition(**values))  # type: ignore[arg-type]


def test_one_shot_plan_carries_the_options_column_and_writes_nothing(tmp_path: Path) -> None:
    from genmaster.app.runs import plan_one_shot

    plan = plan_one_shot(_one_shot_request(tmp_path, "title,request_options\nAlpha,\n"))

    assert plan.provider_options_field == "request_options"
    assert not plan.project_root.exists()


def test_one_shot_plan_rejects_a_missing_options_column_without_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.errors import AppError
    from genmaster.app.runs import plan_one_shot

    _drop_provider_keys(monkeypatch)
    _forbid_preflight(monkeypatch, app_runs)

    with pytest.raises(AppError) as error:
        plan_one_shot(_one_shot_request(tmp_path, "title\nAlpha\n"))

    assert "request_options" in error.value.message
    assert "--provider-options-field" in error.value.message
    assert not (tmp_path / "genmaster").exists()


def test_one_shot_plan_accepts_the_options_column_on_gemini(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.runs import plan_one_shot

    _drop_provider_keys(monkeypatch)
    _forbid_preflight(monkeypatch, app_runs)

    plan = plan_one_shot(
        _one_shot_request(
            tmp_path,
            "title,request_options\nAlpha,\n",
            api_format="gemini",
        )
    )

    assert plan.provider_options_field == "request_options"
    assert not (tmp_path / "genmaster").exists()


@pytest.mark.parametrize("api_format", ["gemini", "openai-chat"])
def test_one_shot_batch_with_the_options_column_never_proceeds(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, api_format: str
) -> None:
    """Batch refuses row options before artifacts, whichever format check fires first."""

    from genmaster.app import runs as app_runs
    from genmaster.app.errors import AppError
    from genmaster.app.runs import plan_one_shot

    _drop_provider_keys(monkeypatch)
    _forbid_preflight(monkeypatch, app_runs)
    request = _one_shot_request(
        tmp_path, "title,request_options\nAlpha,\n", api_format=api_format, batch=True
    )

    with pytest.raises(AppError) as error:
        plan_one_shot(request)

    expected = "provider_options_field" if api_format == "gemini" else "gemini API format"
    assert expected in error.value.message
    assert not (tmp_path / "genmaster").exists()


def test_a_malformed_one_shot_cell_does_not_fail_planning(tmp_path: Path) -> None:
    from genmaster.app.runs import plan_one_shot

    plan = plan_one_shot(_one_shot_request(tmp_path, "title,request_options\nAlpha,{not json\n"))

    assert plan.row_count == 1
    assert plan.provider_options_field == "request_options"
