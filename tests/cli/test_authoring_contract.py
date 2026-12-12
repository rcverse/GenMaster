"""The parameter contract at the real CLI paths: create, update, one-shot, dry-run."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from genmaster.cli.context import InvocationContext, OutputFormat


def _context(tmp_path: Path, *, output: OutputFormat = OutputFormat.JSONL) -> InvocationContext:
    return InvocationContext(tmp_path / "genmaster", output, output is OutputFormat.JSONL)


def _write_file(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


# Not a valid first-party strict schema: optional property and no additionalProperties.
_NON_STRICT_SCHEMA = (
    '{"type":"object","properties":{"summary":{"type":"string"}},"required":[]}'
)


def _project(tmp_path: Path) -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source = _write_file(tmp_path / "external/source.csv", "title\nAlpha\n")
    prompt = _write_file(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "genmaster/projects/demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
        source_csv=source,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["title"],
        ),
    )
    return project_root


def _create_args(tmp_path: Path, name: str, *extra: str) -> list[str]:
    return [
        "create",
        "demo",
        name,
        "--prompt-mode",
        "default",
        "--prompt-instructions",
        str(tmp_path / "external/system.txt"),
        "--field",
        "title",
        "--no-structured-output",
        "--api-key-env",
        "GEMINI_API_KEY",
        *extra,
    ]


def _one_shot_args(tmp_path: Path, *extra: str) -> list[str]:
    data = _write_file(tmp_path / "external/one-shot.csv", "title\nAlpha\n")
    return [
        "one-shot",
        "--data",
        str(data),
        "--recipe-name",
        "summary",
        "--prompt-mode",
        "default",
        "--prompt-instructions",
        str(tmp_path / "external/system.txt"),
        "--field",
        "title",
        "--no-structured-output",
        "--api-key-env",
        "GEMINI_API_KEY",
        "--dry-run",
        *extra,
    ]


def _generated_projects(tmp_path: Path) -> list[Path]:
    projects_dir = tmp_path / "genmaster/projects"
    if not projects_dir.exists():
        return []
    return [path for path in projects_dir.iterdir() if path.name.startswith("project-")]


def test_recipe_create_refuses_media_resolution_on_openai(tmp_path: Path) -> None:
    from genmaster.cli.commands.recipe import recipe_app

    _project(tmp_path)
    result = CliRunner().invoke(
        recipe_app,
        _create_args(
            tmp_path, "openai-recipe", "--api-format", "openai-responses", "--model",
            "example-model",
            "--media-resolution", "high"
        ),
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1
    record = json.loads(result.stdout)
    assert "media_resolution" in record["data"]["message"]
    assert not (tmp_path / "genmaster/projects/demo/recipes/openai-recipe").exists()


def test_recipe_create_refuses_strict_schema_without_structured_output(tmp_path: Path) -> None:
    from genmaster.cli.commands.recipe import recipe_app

    _project(tmp_path)
    result = CliRunner().invoke(
        recipe_app,
        _create_args(tmp_path, "strict-only", "--strict-schema"),
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1
    assert "structured output" in json.loads(result.stdout)["data"]["message"]


def test_recipe_create_refuses_strict_schema_on_gemini(tmp_path: Path) -> None:
    from genmaster.cli.commands.recipe import recipe_app

    _project(tmp_path)
    schema = _write_file(tmp_path / "external/schema.json", _NON_STRICT_SCHEMA)
    result = CliRunner().invoke(
        recipe_app,
        [
            "create",
            "demo",
            "gemini-strict",
            "--prompt-mode",
            "default",
            "--prompt-instructions",
            str(tmp_path / "external/system.txt"),
            "--field",
            "title",
            "--structured-output",
            "--schema",
            str(schema),
            "--strict-schema",
            "--api-key-env",
            "GEMINI_API_KEY",
        ],
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1
    assert "strict_schema" in json.loads(result.stdout)["data"]["message"]
    assert not (tmp_path / "genmaster/projects/demo/recipes/gemini-strict").exists()


def test_recipe_create_accepts_thinking_on_openai_compatible(tmp_path: Path) -> None:
    """Contract v2: compatible thinking maps to reasoning_effort, so authoring accepts it."""

    from genmaster.cli.commands.recipe import recipe_app
    from genmaster.project.service import load_recipe_config

    project_root = _project(tmp_path)
    result = CliRunner().invoke(
        recipe_app,
        _create_args(
            tmp_path,
            "compatible-thinking",
            "--api-format",
            "openai-chat",
            "--model",
            "example-model",
            "--thinking-level",
            "low",
        ),
        obj=_context(tmp_path),
    )

    assert result.exit_code == 0, result.stdout
    saved = load_recipe_config(project_root, "compatible-thinking")
    assert saved.generation.thinking_level == "low"


def test_recipe_create_accepts_an_open_thinking_string(tmp_path: Path) -> None:
    """No closed enum: a level outside the old literal set saves verbatim, and the
    literal "none" is a value, not omission."""

    from genmaster.cli.commands.recipe import recipe_app
    from genmaster.project.service import load_recipe_config

    project_root = _project(tmp_path)
    result = CliRunner().invoke(
        recipe_app,
        _create_args(tmp_path, "open-thinking", "--thinking-level", "none"),
        obj=_context(tmp_path),
    )

    assert result.exit_code == 0, result.stdout
    assert load_recipe_config(project_root, "open-thinking").generation.thinking_level == "none"


def test_recipe_create_refuses_an_empty_thinking_level(tmp_path: Path) -> None:
    """An empty string is not omission: it fails with a named correction."""

    from genmaster.cli.commands.recipe import recipe_app

    _project(tmp_path)
    result = CliRunner().invoke(
        recipe_app,
        _create_args(tmp_path, "empty-thinking", "--thinking-level", ""),
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1
    assert "thinking_level" in json.loads(result.stdout)["data"]["message"]
    assert not (tmp_path / "genmaster/projects/demo/recipes/empty-thinking").exists()


def test_recipe_update_validates_the_merged_config_on_a_format_change(tmp_path: Path) -> None:
    from genmaster.cli.commands.recipe import recipe_app
    from genmaster.project.service import load_recipe_config

    project_root = _project(tmp_path)
    created = CliRunner().invoke(
        recipe_app,
        _create_args(tmp_path, "with-media", "--media-resolution", "high"),
        obj=_context(tmp_path),
    )
    assert created.exit_code == 0, created.stdout

    result = CliRunner().invoke(
        recipe_app,
        ["update", "demo", "with-media", "--api-format", "openai-responses", "--model",
            "example-model", "--api-key-env", "OPENAI_API_KEY"],
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1
    assert "media_resolution" in json.loads(result.stdout)["data"]["message"]
    # The refused update wrote nothing: the saved recipe still says gemini.
    assert load_recipe_config(project_root, "with-media").generation.api_format == "gemini"


@pytest.mark.parametrize(
    "removed_flag",
    [["--seed", "7"], ["--cache"], ["--cache-ttl-seconds", "1800"]],
)
def test_recipe_create_no_longer_accepts_seed_or_cache_flags(
    tmp_path: Path, removed_flag: list[str]
) -> None:
    from genmaster.cli.commands.recipe import recipe_app

    _project(tmp_path)
    result = CliRunner().invoke(
        recipe_app,
        _create_args(tmp_path, "demoted", *removed_flag),
        obj=_context(tmp_path),
    )

    assert result.exit_code == 2  # Typer usage error: no such option


def test_strict_grammar_findings_do_not_block_either_openai_format(tmp_path: Path) -> None:
    """The same non-strict-grammar schema saves on both formats for preview warnings."""

    from genmaster.cli.commands.recipe import recipe_app

    _project(tmp_path)
    schema = _write_file(tmp_path / "external/schema.json", _NON_STRICT_SCHEMA)
    common = [
        "--prompt-mode",
        "default",
        "--prompt-instructions",
        str(tmp_path / "external/system.txt"),
        "--field",
        "title",
        "--structured-output",
        "--schema",
        str(schema),
        "--strict-schema",
        "--api-key-env",
        "OPENAI_API_KEY",
    ]
    openai_result = CliRunner().invoke(
        recipe_app,
        [
            "create",
            "demo",
            "openai-strict",
            *common,
            "--api-format",
            "openai-responses",
            "--model",
            "gpt-5.6",
        ],
        obj=_context(tmp_path),
    )
    compatible_result = CliRunner().invoke(
        recipe_app,
        [
            "create",
            "demo",
            "compatible-strict",
            *common,
            "--api-format",
            "openai-chat",
            "--model",
            "example-model",
        ],
        obj=_context(tmp_path),
    )

    assert openai_result.exit_code == 0, openai_result.stdout
    assert compatible_result.exit_code == 0, compatible_result.stdout


def test_run_start_dry_run_refuses_a_demoted_key_recipe_without_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.cli.commands.run import run_app
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    project_root = _project(tmp_path)
    recipe_file = project_root / "recipes/summary/recipe.yaml"
    payload = read_yaml_file(recipe_file)
    payload["generation"]["cache_enabled"] = True
    atomic_write_yaml(recipe_file, payload)

    result = CliRunner().invoke(
        run_app,
        ["start", "demo", "--recipe", "summary", "--dry-run"],
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1
    record = json.loads(result.stdout)
    assert "moved to generation.extra_body" in record["data"]["message"]
    assert not (project_root / "runs").exists() or not list((project_root / "runs").iterdir())


def test_run_start_dry_run_refuses_an_unknown_generation_key(tmp_path: Path) -> None:
    from genmaster.cli.commands.run import run_app
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file

    project_root = _project(tmp_path)
    recipe_file = project_root / "recipes/summary/recipe.yaml"
    payload = read_yaml_file(recipe_file)
    payload["generation"]["temperaturre"] = 0.4
    atomic_write_yaml(recipe_file, payload)

    result = CliRunner().invoke(
        run_app,
        ["start", "demo", "--recipe", "summary", "--dry-run"],
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1
    record = json.loads(result.stdout)
    assert "Unknown generation key" in record["data"]["message"]
    assert "temperaturre" in record["data"]["message"]


def test_one_shot_dry_run_refuses_media_resolution_on_openai_compatible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.cli.commands.run import run_app

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    _project(tmp_path)
    result = CliRunner().invoke(
        run_app,
        _one_shot_args(
            tmp_path, "--api-format", "openai-chat", "--model", "example-model",
            "--media-resolution", "high"
        ),
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1
    record = json.loads(result.stdout)
    assert "media_resolution" in record["data"]["message"]
    assert _generated_projects(tmp_path) == []


def test_one_shot_dry_run_refuses_strict_schema_without_structured_output(tmp_path: Path) -> None:
    from genmaster.cli.commands.run import run_app

    _project(tmp_path)
    result = CliRunner().invoke(
        run_app,
        _one_shot_args(tmp_path, "--strict-schema"),
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1
    assert "structured output" in json.loads(result.stdout)["data"]["message"]


def test_one_shot_dry_run_passes_a_valid_config_without_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.cli.commands.run import run_app

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    _project(tmp_path)
    result = CliRunner().invoke(
        run_app,
        _one_shot_args(tmp_path, "--thinking-level", "low"),
        obj=_context(tmp_path),
    )

    assert result.exit_code == 0, result.stdout
    assert json.loads(result.stdout.splitlines()[-1])["data"] == {"executed": False}
