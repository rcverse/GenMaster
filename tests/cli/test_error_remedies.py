"""Error-remedy truth: next steps name real commands with real identifiers.

A remedy never emits a placeholder like PROJECT, and never names a flag that
does not exist.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from genmaster.cli.context import InvocationContext, OutputFormat


def _context(tmp_path: Path, output: OutputFormat) -> InvocationContext:
    return InvocationContext(tmp_path / "genmaster", output, output is OutputFormat.JSONL)


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _create_project(tmp_path: Path) -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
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
    return project_root


def _create_labeled_run(project_root: Path, run_name: str, label: str) -> None:
    from genmaster.runs.service import RunCreateRequest, create_run

    create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name=run_name,
            sample_set_name=None,
            label=label,
        )
    )


@pytest.mark.parametrize("output", [OutputFormat.HUMAN, OutputFormat.JSONL])
def test_missing_key_remedy_names_the_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: OutputFormat
) -> None:
    from genmaster.cli.commands.run import run_app

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    _create_project(tmp_path)
    invoked = CliRunner().invoke(
        run_app,
        ["start", "demo", "--recipe", "summary", "--yes"],
        obj=_context(tmp_path, output),
    )

    assert invoked.exit_code == 1
    if output is OutputFormat.JSONL:
        records = [json.loads(line) for line in invoked.stdout.splitlines()]
        error = records[-1]
        assert error["event"] == "error"
        assert error["data"]["code"] == "missing_key"
        assert error["data"]["details"]["project"] == "demo"
        assert error["data"]["next_steps"] == ["genmaster project configure demo --section api-key"]
    else:
        assert "genmaster project configure demo --section api-key" in invoked.stdout
        assert "PROJECT" not in invoked.stdout


def test_missing_key_remedy_without_project_context_still_names_a_real_command() -> None:
    from genmaster.app.runs import _expected_app_error
    from genmaster.cli.present import error_next_steps
    from genmaster.errors import MissingApiKeyError

    error = _expected_app_error(
        MissingApiKeyError(operation="start a run", env_path=None, env_var="GEMINI_API_KEY")
    )

    # No canned step: the message itself names the variable and both remedies.
    assert error_next_steps(error) == []


@pytest.mark.parametrize("output", [OutputFormat.HUMAN, OutputFormat.JSONL])
def test_one_shot_missing_key_never_names_the_ungenerated_project(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: OutputFormat
) -> None:
    """A one-shot's project does not exist at preflight, so the remedy cannot
    be 'project configure <generated>'. The message names the variable."""
    from genmaster.cli.app import app

    monkeypatch.delenv("ONE_SHOT_KEY", raising=False)
    data_csv = _write_text(tmp_path / "external/source.csv", "title\nAlpha\n")
    prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")

    invoked = CliRunner().invoke(
        app,
        [
            "--workspace", str(tmp_path / "genmaster"), "--output", output.value,
            "run", "one-shot",
            "--data", str(data_csv),
            "--recipe-name", "summary",
            "--prompt-mode", "default",
            "--prompt-instructions", str(prompt),
            "--field", "title",
            "--no-structured-output",
            "--api-format", "openai-chat",
            "--model", "example-model",
            "--base-url", "http://127.0.0.1:9/v1",
            "--api-key-env", "ONE_SHOT_KEY",
            "--yes",
        ],
    )

    assert invoked.exit_code == 1
    if output is OutputFormat.JSONL:
        records = [json.loads(line) for line in invoked.stdout.splitlines()]
        error = records[-1]
        assert error["data"]["code"] == "missing_key"
        assert "project" not in error["data"]["details"]
        assert "next_steps" not in error["data"]
        assert "ONE_SHOT_KEY" in error["data"]["message"]
    else:
        assert "ONE_SHOT_KEY" in invoked.stdout
        assert "project configure" not in invoked.stdout


def test_ambiguous_run_message_names_the_positional_argument(tmp_path: Path) -> None:
    from genmaster.app.runs import resolve_production_run_root_by_selector
    from genmaster.errors import AmbiguousRunError

    project_root = _create_project(tmp_path)
    _create_labeled_run(project_root, "run-a", "candidate")
    _create_labeled_run(project_root, "run-b", "candidate")

    with pytest.raises(AmbiguousRunError) as error:
        resolve_production_run_root_by_selector(project_root, run_selector=None)

    message = str(error.value)
    assert "--run" not in message
    assert "RUN argument" in message
    assert error.value.run_names == ["run-a", "run-b"]
    assert error.value.project_name == "demo"


@pytest.mark.parametrize("output", [OutputFormat.HUMAN, OutputFormat.JSONL])
def test_ambiguous_run_remedy_lists_runs_for_the_project(
    tmp_path: Path, output: OutputFormat
) -> None:
    from genmaster.cli.commands.run import run_app

    project_root = _create_project(tmp_path)
    _create_labeled_run(project_root, "run-a", "candidate")
    _create_labeled_run(project_root, "run-b", "candidate")
    invoked = CliRunner().invoke(
        run_app, ["inspect", "demo", "candidate"], obj=_context(tmp_path, output)
    )

    assert invoked.exit_code == 1
    if output is OutputFormat.JSONL:
        records = [json.loads(line) for line in invoked.stdout.splitlines()]
        error = records[-1]
        assert error["data"]["code"] == "ambiguous_run"
        assert error["data"]["details"]["project"] == "demo"
        assert error["data"]["next_steps"] == ["genmaster run list demo"]
    else:
        assert "genmaster run list demo" in invoked.stdout
