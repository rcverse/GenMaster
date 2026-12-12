"""Production and sample plans show what each recipe sends: prompt mode and fields.

The user approves data transfer from the preview, so the preview names the source
fields a recipe renders into its requests, as one-shot plans already do.
"""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from genmaster.cli.app import app
from tests.cli.test_plan_credentials import (
    _create_project,
    _create_recipe_with_custom_key,
    _plan_record,
)


def test_run_start_plan_names_prompt_mode_and_fields(tmp_path: Path) -> None:
    _create_project(tmp_path)

    invoked = CliRunner().invoke(
        app,
        ["--workspace", str(tmp_path / "genmaster"), "--output", "jsonl",
         "run", "start", "demo", "--recipe", "summary", "--dry-run"],
    )

    recipe = _plan_record(invoked)["recipes"][0]
    assert recipe["prompt_mode"] == "default"
    assert recipe["selected_fields"] == ["title", "body"]


def test_run_start_human_plan_shows_prompt_mode_and_fields(tmp_path: Path) -> None:
    _create_project(tmp_path)

    invoked = CliRunner().invoke(
        app,
        ["--workspace", str(tmp_path / "genmaster"),
         "run", "start", "demo", "--recipe", "summary", "--dry-run"],
        env={"COLUMNS": "200", "TERM": "dumb"},
    )

    assert invoked.exit_code == 0, invoked.stdout
    assert "Prompt mode" in invoked.stdout
    assert "Fields" in invoked.stdout and "title, body" in invoked.stdout


def test_sample_plan_names_prompt_mode_and_fields_per_recipe(tmp_path: Path) -> None:
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set

    project_root = _create_project(tmp_path)
    _create_recipe_with_custom_key(project_root)
    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root, sample_set_name="smoke", row_count=2, seed=42
        )
    )

    invoked = CliRunner().invoke(
        app,
        ["--workspace", str(tmp_path / "genmaster"), "--output", "jsonl",
         "sample", "run", "demo", "--sample-set", "smoke",
         "--recipe", "summary", "--recipe", "review", "--dry-run"],
    )

    recipes = {item["recipe_name"]: item for item in _plan_record(invoked)["recipes"]}
    assert recipes["summary"]["prompt_mode"] == "default"
    assert recipes["review"]["prompt_mode"] == "customized"
    assert recipes["review"]["selected_fields"] == ["title"]


def test_customized_production_plan_names_only_template_fields(tmp_path: Path) -> None:
    project = _create_project(tmp_path)
    _create_recipe_with_custom_key(project)
    result = CliRunner().invoke(app, [
        "--workspace", str(tmp_path / "genmaster"), "--output", "jsonl",
        "run", "start", "demo", "--recipe", "review", "--dry-run",
    ])
    assert _plan_record(result)["recipes"][0]["selected_fields"] == ["title"]


def test_resume_plan_names_the_frozen_prompt_mode_and_fields(tmp_path: Path) -> None:
    # A full run after a pilot is a resume, so its preview must name what is sent too, and
    # from the run's frozen recipe: a later recipe edit does not change what the run sends.
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(tmp_path)
    _create_recipe_with_custom_key(project_root)
    create_run(RunCreateRequest(project_root=project_root, recipe_name="review",
                                run_type="production", run_name="run-1", sample_set_name=None))
    edited = tmp_path / "external/edited.txt"
    edited.write_text("Review {body}.")
    create_or_update_recipe(project_root, RecipeUpsertRequest(
        recipe_name="review", prompt_mode="customized", prompt_paths=[edited],
        selected_fields=["body"], structured_output=False, api_key_env="REVIEW_API_KEY"))
    workspace = ["--workspace", str(tmp_path / "genmaster")]
    resume = ["run", "resume", "demo", "run-1", "--dry-run"]

    plan = _plan_record(CliRunner().invoke(app, [*workspace, "--output", "jsonl", *resume]))
    assert plan["prompt_mode"] == {"review": "customized"}
    assert plan["selected_fields"] == {"review": ["title"]}

    human = CliRunner().invoke(app, [*workspace, *resume],
                               env={"COLUMNS": "200", "TERM": "dumb"})
    assert human.exit_code == 0, human.stdout
    assert "Prompt mode" in human.stdout and "customized" in human.stdout
    assert "Fields" in human.stdout and "title" in human.stdout


def test_resume_plan_names_the_frozen_provider_options_column(tmp_path: Path) -> None:
    # Each row's options cell is merged into its request, so a resume preview names the
    # frozen column like every other plan does, or the Send card cannot say it is sent.
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(tmp_path)
    prompt = tmp_path / "external/system.txt"

    def options_recipe(field: str | None) -> RecipeUpsertRequest:
        return RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="opts", prompt_mode="default", prompt_paths=[prompt],
            selected_fields=["title"], structured_output=False,
            api_format="openai-chat", model="m", base_url="http://127.0.0.1:9/v1",
            thinking_level=None, media_resolution=None, provider_options_field=field)

    create_or_update_recipe(project_root, options_recipe("body"))
    for recipe, run in (("opts", "run-opts"), ("summary", "run-plain")):
        create_run(RunCreateRequest(project_root=project_root, recipe_name=recipe,
                                    run_type="production", run_name=run, sample_set_name=None))
    create_or_update_recipe(project_root, options_recipe(None))
    workspace = ["--workspace", str(tmp_path / "genmaster")]

    def plan(run: str) -> dict:
        return _plan_record(CliRunner().invoke(
            app, [*workspace, "--output", "jsonl", "run", "resume", "demo", run, "--dry-run"]))

    assert plan("run-opts")["provider_options_field"] == {"opts": "body"}
    assert plan("run-plain")["provider_options_field"] == {"summary": None}

    human = CliRunner().invoke(app, [*workspace, "run", "resume", "demo", "run-opts",
                                     "--dry-run"], env={"COLUMNS": "200", "TERM": "dumb"})
    assert human.exit_code == 0, human.stdout
    assert "Provider options column" in human.stdout and "body" in human.stdout


def test_customized_one_shot_forecast_preserves_authored_selection(tmp_path, monkeypatch) -> None:
    import json

    from genmaster.app import runs
    from genmaster.providers.models import ProviderResponse
    from genmaster.runs.storage import RunStorage
    _create_project(tmp_path)
    prompt = tmp_path / "custom.txt"
    prompt.write_text("Review {title}.")
    result = CliRunner().invoke(app, [
        "--workspace", str(tmp_path / "genmaster"), "--output", "jsonl",
        "run", "one-shot", "--data", str(tmp_path / "external/source.csv"),
        "--recipe-name", "summary",
        "--prompt-mode", "customized", "--prompt-user", str(prompt),
        "--field", "title", "--field", "body", "--no-structured-output",
        "--api-key-env", "GEMINI_API_KEY", "--dry-run",
    ])
    forecast = _plan_record(result)
    assert forecast["selected_fields"] == ["title"]
    saved = json.loads(Path(forecast["plan_path"]).read_text())
    assert saved["arguments"]["definition"]["selected_fields"] == ["title", "body"]
    calls = []

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            calls.append(prepared.request.request_text)
            return ProviderResponse(text="done")

    monkeypatch.setenv("GEMINI_API_KEY", "local-stub-only")
    monkeypatch.setattr(runs, "_prepare_run_execution", lambda *a, **k: lambda name: Connector())
    monkeypatch.setattr(runs, "verify_generation_preflight", lambda **kwargs: None)
    applied = CliRunner().invoke(app, [
        "--workspace", str(tmp_path / "genmaster"), "--output", "jsonl",
        "run", "apply", "--id", forecast["plan_id"], "--yes",
    ])
    assert applied.exit_code == 0, applied.stdout + applied.stderr
    records = [json.loads(line) for line in applied.stdout.splitlines()]
    root = Path(records[-1]["data"]["run"]["run_path"])
    configs = runs.load_run_recipe_configs(runs.RunPaths.for_root(root))
    assert configs["summary"].input.selected_fields == ["title", "body"]
    # The two jobs run in parallel, so the provider may receive them in either order.
    assert sorted(calls) == ["Review Alpha.", "Review Beta."]
    assert RunStorage(root).snapshot().run.job_counts == {"completed": 2}
    replay = CliRunner().invoke(app, [
        "--workspace", str(tmp_path / "genmaster"), "--output", "jsonl",
        "run", "apply", "--id", forecast["plan_id"],
    ])
    assert _plan_record(replay)["selected_fields"] == ["title"]
    assert len(calls) == 2
