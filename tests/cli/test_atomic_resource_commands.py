from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from genmaster.cli.context import InvocationContext, OutputFormat


def _context(tmp_path: Path, *, output: OutputFormat = OutputFormat.HUMAN) -> InvocationContext:
    return InvocationContext(
        workspace_root=tmp_path / "genmaster",
        output=output,
        no_input=output is OutputFormat.JSONL,
    )


def test_project_create_builds_atomic_app_request(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import projects
    from genmaster.cli.commands.project import project_app

    captured: list[projects.CreateProjectRequest] = []

    def create(request: projects.CreateProjectRequest) -> projects.ProjectResult:
        captured.append(request)
        return projects.ProjectResult(request.project_name, tmp_path / "genmaster/projects/demo")

    monkeypatch.setattr(projects, "create_project", create)
    result = CliRunner().invoke(
        project_app,
        ["create", "demo", "--column", "title", "--column", "body"],
        obj=_context(tmp_path),
    )

    assert result.exit_code == 0, result.stdout
    assert captured == [
        projects.CreateProjectRequest(
            workspace_root=tmp_path / "genmaster",
            project_name="demo",
            columns=["title", "body"],
        )
    ]


def test_recipe_create_builds_complete_request(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.cli.commands.recipe import recipe_app

    captured: list[recipes.CreateRecipeRequest] = []

    def create(request: recipes.CreateRecipeRequest) -> recipes.RecipeView:
        captured.append(request)
        raise recipes.AppError("stop", "captured")

    monkeypatch.setattr(recipes, "create_recipe", create)
    result = CliRunner().invoke(
        recipe_app,
        [
            "create",
            "demo",
            "summary",
            "--prompt-mode",
            "default",
            "--prompt-instructions",
            "system.txt",
            "--field",
            "title",
            "--attachment-field",
            "attachment",
            "--no-structured-output",
            "--api-format",
            "gemini",
            "--model",
            "gemini-test",
            "--concurrency",
            "3",
            "--retry-count",
            "1",
        ],
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1
    assert captured[0].project_name == "demo"
    assert captured[0].definition.prompt_paths == [Path("system.txt")]
    assert captured[0].definition.selected_fields == ["title"]
    assert captured[0].definition.attachment_path_fields == ["attachment"]
    assert captured[0].definition.model == "gemini-test"
    assert captured[0].definition.concurrency == 3


def test_sample_run_jsonl_dry_run_calls_plan_only(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import samples
    from genmaster.cli.commands.sample import sample_app

    plan = samples.SampleRunPlan(
        project_root=tmp_path / "genmaster/projects/demo",
        project_name="demo",
        source_file="source.csv",
        sample_set_name="locked",
        recipe_names=["summary"],
        recipes=[],
        planned_run_names={"summary": "summary-sample"},
        selected_row_count=2,
        total_jobs=2,
        structured_outputs={"summary": False},
        compare_destination=None,
        run_artifacts_destination=tmp_path / "runs",
        sample_set_message="Using locked sample set.",
        recipe_message=None,
    )
    monkeypatch.setattr("genmaster.app.plans.save_preview", lambda plan, **options: plan)
    monkeypatch.setattr(samples, "plan_sample_run", lambda request, **options: plan)
    monkeypatch.setattr(
        samples,
        "execute_sample_run",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not execute")),
    )

    result = CliRunner().invoke(
        sample_app,
        ["run", "demo", "--sample-set", "locked", "--recipe", "summary", "--dry-run"],
        obj=_context(tmp_path, output=OutputFormat.JSONL),
    )

    assert result.exit_code == 0, result.stdout
    records = [json.loads(line) for line in result.stdout.splitlines()]
    assert [record["event"] for record in records] == ["plan", "result"]
    assert records[-1]["data"] == {"executed": False}


def test_atomic_leaf_help_has_examples() -> None:
    from genmaster.cli.commands.project import project_app
    from genmaster.cli.commands.recipe import recipe_app
    from genmaster.cli.commands.sample import sample_app, sample_set_app

    runner = CliRunner()
    commands = {
        project_app: ["create", "list", "show", "update", "reset", "remove"],
        recipe_app: ["create", "list", "show", "update", "duplicate"],
        sample_set_app: ["create", "list", "show"],
        sample_app: ["run", "compare"],
    }
    for app, leaves in commands.items():
        for leaf in leaves:
            result = runner.invoke(app, [leaf, "--help"])
            assert result.exit_code == 0, (leaf, result.stdout)
            assert "Examples" in result.stdout, (leaf, result.stdout)


def test_atomic_missing_input_fails_without_prompt() -> None:
    from genmaster.cli.commands.project import project_app

    result = CliRunner().invoke(
        project_app,
        ["create", "demo"],
        obj=InvocationContext(Path("/tmp/genmaster"), OutputFormat.JSONL, True),
        input="",
    )

    assert result.exit_code == 1
    record = json.loads(result.stdout)
    assert record["event"] == "error"
    assert record["data"]["code"] == "invalid_request"


def test_recipe_update_distinguishes_clear_empty_and_unchanged(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.cli.commands.recipe import recipe_app

    captured: list[recipes.UpdateRecipeRequest] = []

    def update(request: recipes.UpdateRecipeRequest):
        captured.append(request)
        raise recipes.AppError("captured", "captured")

    monkeypatch.setattr(recipes, "update_recipe", update)
    result = CliRunner().invoke(
        recipe_app,
        [
            "update",
            "demo",
            "summary",
            "--clear-fields",
            "--clear-attachment-fields",
            "--clear-schema",
            "--clear-base-url",
            "--no-strict-schema",
        ],
        obj=_context(tmp_path, output=OutputFormat.JSONL),
    )

    assert result.exit_code == 1
    request = captured[0]
    assert request.selected_fields == []
    assert request.attachment_path_fields == []
    assert request.schema_path is None
    assert request.base_url is None
    assert request.strict_schema is False
    assert request.model is recipes.UNSET


def _write_file(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _real_project(tmp_path: Path, *, source_text: str = "title\nAlpha\n") -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source = _write_file(tmp_path / "external/source.csv", source_text)
    prompt = _write_file(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "genmaster/projects/demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
        source_csv=source,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="base",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["title"],
        ),
    )
    return project_root


def _create_openai_recipe_args(tmp_path: Path) -> list[str]:
    return [
        "create",
        "demo",
        "openai-recipe",
        "--prompt-mode",
        "default",
        "--prompt-instructions",
        str(tmp_path / "external/system.txt"),
        "--field",
        "title",
        "--no-structured-output",
        "--api-format",
        "openai-responses",
        "--model",
        "gpt-5.6",
        "--api-key-env",
        "OPENAI_API_KEY",
    ]


def test_recipe_create_accepts_openai_format_through_real_save(tmp_path: Path) -> None:
    from genmaster.cli.commands.recipe import recipe_app
    from genmaster.project.service import load_recipe_config

    project_root = _real_project(tmp_path)
    result = CliRunner().invoke(
        recipe_app,
        [
            *_create_openai_recipe_args(tmp_path),
            "--thinking-level",
            "low",
        ],
        obj=_context(tmp_path),
    )

    assert result.exit_code == 0, result.stdout
    generation = load_recipe_config(project_root, "openai-recipe").generation
    assert generation.api_format == "openai-responses"
    assert generation.thinking_level == "low"


@pytest.mark.parametrize(
    ("extra_args", "match"),
    [(["--media-resolution", "high"], "media_resolution")],
)
def test_recipe_create_openai_rejects_unsupported_settings(
    tmp_path: Path, extra_args: list[str], match: str
) -> None:
    from genmaster.cli.commands.recipe import recipe_app

    _real_project(tmp_path)
    result = CliRunner().invoke(
        recipe_app,
        [*_create_openai_recipe_args(tmp_path), *extra_args],
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1
    assert match in result.stdout
    assert not (tmp_path / "genmaster/projects/demo/recipes/openai-recipe").exists()


def test_one_shot_batch_rejects_openai_format(tmp_path: Path) -> None:
    from genmaster.cli.commands.run import run_app

    data = _write_file(tmp_path / "data.csv", "title\nAlpha\n")
    prompt = _write_file(tmp_path / "system.txt", "Summarize each row.")
    result = CliRunner().invoke(
        run_app,
        [
            "one-shot",
            "--data",
            str(data),
            "--recipe-name",
            "summary",
            "--prompt-mode",
            "default",
            "--prompt-instructions",
            str(prompt),
            "--field",
            "title",
            "--no-structured-output",
            "--api-format",
            "openai-responses",
            "--model",
            "gpt-5.6",
            "--api-key-env",
            "OPENAI_API_KEY",
            "--batch",
            "--yes",
        ],
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1
    assert "gemini API format" in result.stdout


def test_recipe_update_keeps_a_hand_edited_options_field(tmp_path: Path) -> None:
    """An update that names no options field preserves the value another edit wrote."""

    from genmaster.cli.commands.recipe import recipe_app
    from genmaster.project.models import RecipeConfig
    from genmaster.project.paths import ProjectPaths, atomic_write_yaml, read_yaml_file
    from genmaster.project.service import RecipeUpsertRequest, load_recipe_config
    from tests._projects import create_project_with_recipe

    source = _write_file(tmp_path / "external/source.csv", "title,request_options\nAlpha,\n")
    prompt = _write_file(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "genmaster/projects/demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
        source_csv=source,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="base",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["title"],
        ),
    )
    recipe_file = ProjectPaths.for_root(project_root).recipe_config_file("base")
    payload = read_yaml_file(recipe_file)
    payload["generation"]["api_format"] = "openai-chat"
    payload["input"]["provider_options_field"] = "request_options"
    atomic_write_yaml(recipe_file, payload)

    result = CliRunner().invoke(
        recipe_app,
        ["update", "demo", "base", "--model", "example-model", "--concurrency", "2"],
        obj=_context(tmp_path),
    )

    assert result.exit_code == 0, result.stdout
    config = RecipeConfig.model_validate(read_yaml_file(recipe_file))
    assert config.input.provider_options_field == "request_options"
    assert config.generation.api_format == "openai-chat"
    assert load_recipe_config(project_root, "base").generation.model == "example-model"


def _options_create_args(tmp_path: Path, *extra: str) -> list[str]:
    return [
        "create",
        "demo",
        "options-recipe",
        "--prompt-mode",
        "default",
        "--prompt-instructions",
        str(tmp_path / "external/system.txt"),
        "--field",
        "title",
        "--no-structured-output",
        "--api-format",
        "openai-chat",
        "--model",
        "example-model",
        "--api-key-env",
        "OPENAI_API_KEY",
        *extra,
    ]


def _options_update(tmp_path: Path, *args: str):
    from genmaster.cli.commands.recipe import recipe_app

    return CliRunner().invoke(
        recipe_app, ["update", "demo", "options-recipe", *args], obj=_context(tmp_path)
    )


def test_recipe_create_sets_the_options_column_and_show_reports_it(tmp_path: Path) -> None:
    from genmaster.cli.commands.recipe import recipe_app
    from genmaster.project.service import load_recipe_config

    project_root = _real_project(tmp_path, source_text="title,request_options\nAlpha,\n")
    result = CliRunner().invoke(
        recipe_app,
        _options_create_args(tmp_path, "--provider-options-field", "request_options"),
        obj=_context(tmp_path),
    )

    assert result.exit_code == 0, result.stdout
    assert "Provider options column" in result.stdout
    assert (
        load_recipe_config(project_root, "options-recipe").input.provider_options_field
        == "request_options"
    )

    shown = CliRunner().invoke(
        recipe_app,
        ["show", "demo", "options-recipe"],
        obj=_context(tmp_path, output=OutputFormat.JSONL),
    )

    assert shown.exit_code == 0, shown.stdout
    assert (
        json.loads(shown.stdout)["data"]["config"]["input"]["provider_options_field"]
        == "request_options"
    )


def test_recipe_show_reports_no_options_column_by_default(tmp_path: Path) -> None:
    from genmaster.cli.commands.recipe import recipe_app

    _real_project(tmp_path)
    result = CliRunner().invoke(
        recipe_app,
        ["show", "demo", "base"],
        obj=_context(tmp_path, output=OutputFormat.JSONL),
    )

    assert result.exit_code == 0, result.stdout
    assert json.loads(result.stdout)["data"]["config"]["input"]["provider_options_field"] is None


def test_recipe_create_rejects_a_missing_options_column(tmp_path: Path) -> None:
    from genmaster.cli.commands.recipe import recipe_app

    _real_project(tmp_path)
    result = CliRunner().invoke(
        recipe_app,
        _options_create_args(tmp_path, "--provider-options-field", "request_options"),
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1
    assert "request_options" in result.stdout
    assert "Available headers" in result.stdout
    assert not (tmp_path / "genmaster/projects/demo/recipes/options-recipe").exists()


def test_recipe_create_accepts_the_options_field_on_gemini(tmp_path: Path) -> None:
    from genmaster.cli.commands.recipe import recipe_app
    from genmaster.project.service import load_recipe_config

    project_root = _real_project(tmp_path, source_text="title,request_options\nAlpha,\n")
    result = CliRunner().invoke(
        recipe_app,
        [
            "create",
            "demo",
            "gemini-options",
            "--prompt-mode",
            "default",
            "--prompt-instructions",
            str(tmp_path / "external/system.txt"),
            "--field",
            "title",
            "--no-structured-output",
            "--provider-options-field",
            "request_options",
            "--api-key-env",
            "GEMINI_API_KEY",
        ],
        obj=_context(tmp_path),
    )

    assert result.exit_code == 0, result.stdout
    config = load_recipe_config(project_root, "gemini-options")
    assert config.generation.api_format == "gemini"
    assert config.input.provider_options_field == "request_options"


def test_recipe_update_sets_then_clears_the_options_column(tmp_path: Path) -> None:
    from genmaster.cli.commands.recipe import recipe_app
    from genmaster.project.service import load_recipe_config

    project_root = _real_project(tmp_path, source_text="title,request_options\nAlpha,\n")
    CliRunner().invoke(recipe_app, _options_create_args(tmp_path), obj=_context(tmp_path))

    set_result = _options_update(tmp_path, "--provider-options-field", "request_options")

    assert set_result.exit_code == 0, set_result.stdout
    assert (
        load_recipe_config(project_root, "options-recipe").input.provider_options_field
        == "request_options"
    )

    clear_result = _options_update(tmp_path, "--clear-provider-options-field")

    assert clear_result.exit_code == 0, clear_result.stdout
    assert load_recipe_config(project_root, "options-recipe").input.provider_options_field is None


def test_recipe_update_rejects_setting_and_clearing_the_same_value(tmp_path: Path) -> None:
    from genmaster.cli.commands.recipe import recipe_app
    from genmaster.project.service import load_recipe_config

    project_root = _real_project(tmp_path, source_text="title,request_options\nAlpha,\n")
    CliRunner().invoke(
        recipe_app,
        _options_create_args(tmp_path, "--provider-options-field", "request_options"),
        obj=_context(tmp_path),
    )

    result = _options_update(
        tmp_path,
        "--provider-options-field",
        "title",
        "--clear-provider-options-field",
    )

    assert result.exit_code == 1
    assert "Cannot set and clear provider options field." in result.stdout
    assert (
        load_recipe_config(project_root, "options-recipe").input.provider_options_field
        == "request_options"
    )


def test_project_show_displays_an_existing_project(tmp_path: Path) -> None:
    from genmaster.cli.commands.project import project_app

    _real_project(tmp_path)

    result = CliRunner().invoke(project_app, ["show", "demo"], obj=_context(tmp_path))

    assert result.exit_code == 0, result.stdout
    assert "demo" in result.stdout


def test_project_update_rejects_a_malformed_display_name(tmp_path: Path) -> None:
    from genmaster.app import projects
    from genmaster.cli.commands.project import project_app

    _real_project(tmp_path, source_text="title,body\nAlpha,One\n")

    result = CliRunner().invoke(
        project_app, ["update", "demo", "--display-name", "badformat"], obj=_context(tmp_path)
    )

    assert result.exit_code == 1
    assert "COLUMN=NAME" in result.stdout
    view = projects.show_project(tmp_path / "genmaster", "demo")
    assert view.config.export.display_names == {}


def test_project_update_applies_a_display_name(tmp_path: Path) -> None:
    from genmaster.app import projects
    from genmaster.cli.commands.project import project_app

    _real_project(tmp_path, source_text="title,body\nAlpha,One\n")

    result = CliRunner().invoke(
        project_app,
        ["update", "demo", "--display-name", "title=Headline"],
        obj=_context(tmp_path),
    )

    assert result.exit_code == 0, result.stdout
    view = projects.show_project(tmp_path / "genmaster", "demo")
    assert view.config.export.display_names == {"title": "Headline"}


def test_project_reset_removes_run_artifacts_and_keeps_the_project(tmp_path: Path) -> None:
    from genmaster.cli.commands.project import project_app

    project_root = _real_project(tmp_path)
    runs_dir = project_root / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    marker = runs_dir / "marker.txt"
    marker.write_text("run evidence", encoding="utf-8")

    result = CliRunner().invoke(project_app, ["reset", "demo", "--force"], obj=_context(tmp_path))

    assert result.exit_code == 0, result.stdout
    assert project_root.exists()
    assert not marker.exists()


def test_project_remove_deletes_the_project_root(tmp_path: Path) -> None:
    from genmaster.cli.commands.project import project_app

    project_root = _real_project(tmp_path)

    result = CliRunner().invoke(project_app, ["remove", "demo", "--force"], obj=_context(tmp_path))

    assert result.exit_code == 0, result.stdout
    assert not project_root.exists()


def test_recipe_create_without_api_key_env_refuses_and_names_the_flag(tmp_path: Path) -> None:
    from genmaster.cli.app import app

    data = tmp_path / "data.csv"
    data.write_text("title\nAlpha\n", encoding="utf-8")
    prompt = tmp_path / "system.txt"
    prompt.write_text("Summarise.\n", encoding="utf-8")
    workspace = tmp_path / "genmaster"
    runner = CliRunner()
    created = runner.invoke(
        app,
        ["--workspace", str(workspace), "--output", "jsonl", "--no-input",
         "project", "create", "demo", "--data", str(data)],
    )
    assert created.exit_code == 0, created.output

    refused = runner.invoke(
        app,
        ["--workspace", str(workspace), "--output", "jsonl", "--no-input",
         "recipe", "create", "demo", "summary",
         "--prompt-mode", "default", "--prompt-instructions", str(prompt),
         "--field", "title", "--no-structured-output"],
    )
    assert refused.exit_code != 0
    assert "--api-key-env" in refused.output


def test_legacy_recipe_without_api_key_env_refuses_at_preview(tmp_path: Path) -> None:
    from genmaster.cli.app import app

    data = tmp_path / "data.csv"
    data.write_text("title\nAlpha\n", encoding="utf-8")
    prompt = tmp_path / "system.txt"
    prompt.write_text("Summarise.\n", encoding="utf-8")
    workspace = tmp_path / "genmaster"
    runner = CliRunner()
    base = ["--workspace", str(workspace), "--output", "jsonl", "--no-input"]
    created = runner.invoke(
        app, [*base, "project", "create", "demo", "--data", str(data)]
    )
    assert created.exit_code == 0
    assert runner.invoke(
        app,
        [*base, "recipe", "create", "demo", "summary",
         "--prompt-mode", "default", "--prompt-instructions", str(prompt),
         "--field", "title", "--no-structured-output", "--api-key-env", "TEST_KEY"],
    ).exit_code == 0

    recipe_yaml = workspace / "projects" / "demo" / "recipes" / "summary" / "recipe.yaml"
    recipe_yaml.write_text(recipe_yaml.read_text().replace("  api_key_env: TEST_KEY\n", ""))

    refused = runner.invoke(
        app, [*base, "run", "start", "demo", "--recipe", "summary", "--dry-run"]
    )
    assert refused.exit_code != 0
    assert "api_key_env" in refused.output
