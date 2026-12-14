"""Plan records report credential presence per recipe, without building a client.

`credential_configured` is a boolean sourced from the same key lookup the
preflight uses; the key value never appears, and planning never constructs a
provider connector.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner, Result

from genmaster.cli.app import app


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


def _create_recipe_with_custom_key(project_root: Path) -> None:
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe

    review_prompt = _write_text(
        project_root.parents[2] / "external/review.txt", "Review {title}."
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            recipe_name="review",
            prompt_mode="customized",
            prompt_paths=[review_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
            api_key_env="REVIEW_API_KEY",
        ),
    )


def _plan_record(invoked: Result) -> dict[str, Any]:
    assert invoked.exit_code == 0, invoked.stdout + invoked.stderr
    records = [json.loads(line) for line in invoked.stdout.splitlines()]
    plans = [record for record in records if record["event"] == "plan"]
    assert len(plans) == 1
    return plans[0]["data"]


def test_run_start_plan_reports_credential_absence_without_a_client(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(
        "genmaster.app.runs.build_provider_connector",
        lambda *args, **kwargs: (_ for _ in ()).throw(
            AssertionError("planning must not build a provider client")
        ),
    )
    _create_project(tmp_path)

    invoked = CliRunner().invoke(
        app,
        ["--workspace", str(tmp_path / "genmaster"), "--output", "jsonl",
         "run", "start", "demo", "--recipe", "summary", "--dry-run"],
    )

    plan = _plan_record(invoked)
    assert plan["recipes"][0]["credential_configured"] is False


def test_run_start_plan_reports_credential_presence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "test-key-never-sent")
    _create_project(tmp_path)

    invoked = CliRunner().invoke(
        app,
        ["--workspace", str(tmp_path / "genmaster"), "--output", "jsonl",
         "run", "start", "demo", "--recipe", "summary", "--dry-run"],
    )

    plan = _plan_record(invoked)
    assert plan["recipes"][0]["credential_configured"] is True
    assert "test-key-never-sent" not in invoked.stdout


def test_run_start_plan_human_screen_marks_a_missing_credential(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    _create_project(tmp_path)

    invoked = CliRunner().invoke(
        app,
        ["--workspace", str(tmp_path / "genmaster"),
         "run", "start", "demo", "--recipe", "summary", "--dry-run"],
    )

    assert invoked.exit_code == 0, invoked.stdout
    assert "GEMINI_API_KEY missing" in " ".join(invoked.stdout.split())


def test_one_shot_plan_reports_credential_presence(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("ONE_SHOT_KEY", raising=False)
    data_csv = _write_text(tmp_path / "external/source.csv", "title\nAlpha\n")
    prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")

    args = [
        "--workspace", str(tmp_path / "genmaster"), "--output", "jsonl",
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
        "--dry-run",
    ]
    absent = _plan_record(CliRunner().invoke(app, args))
    assert absent["credential_configured"] is False

    monkeypatch.setenv("ONE_SHOT_KEY", "test-key-never-sent")
    present = _plan_record(CliRunner().invoke(app, args))
    assert present["credential_configured"] is True


def test_sample_plan_reports_credential_presence_per_recipe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("REVIEW_API_KEY", "test-key-never-sent")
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

    plan = _plan_record(invoked)
    configured = {item["recipe_name"]: item["credential_configured"] for item in plan["recipes"]}
    assert configured == {"summary": False, "review": True}
    assert "test-key-never-sent" not in invoked.stdout


def test_resume_plan_reports_credential_presence_per_recipe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.runs.service import RunCreateRequest, create_run

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    project_root = _create_project(tmp_path)
    create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="run-1",
            sample_set_name=None,
        )
    )

    invoked = CliRunner().invoke(
        app,
        ["--workspace", str(tmp_path / "genmaster"), "--output", "jsonl",
         "run", "resume", "demo", "run-1", "--dry-run"],
    )

    plan = _plan_record(invoked)
    assert plan["credential_configured"] == {"summary": False}


def test_plans_say_where_the_key_was_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # The project's .env wins over the process environment, so a stale project key would be
    # used unseen; the source lets the user check it at consent time.
    from genmaster.runs.service import RunCreateRequest, create_run

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    project_root = _create_project(tmp_path)
    workspace = ["--workspace", str(tmp_path / "genmaster"), "--output", "jsonl"]
    start = [*workspace, "run", "start", "demo", "--recipe", "summary", "--dry-run"]

    def source() -> Any:
        return _plan_record(CliRunner().invoke(app, start))["recipes"][0]["credential_source"]

    assert source() is None
    monkeypatch.setenv("GEMINI_API_KEY", "env-key-never-sent")
    assert source() == "environment"
    _write_text(project_root / ".env", "GEMINI_API_KEY=project-key-never-sent\n")
    assert source() == "project"

    human = CliRunner().invoke(
        app, ["--workspace", str(tmp_path / "genmaster"),
              "run", "start", "demo", "--recipe", "summary", "--dry-run"])
    assert "GEMINI_API_KEY found in the project's .env" in " ".join(human.stdout.split())

    create_run(RunCreateRequest(project_root=project_root, recipe_name="summary",
                                run_type="production", run_name="run-1", sample_set_name=None))
    resume = _plan_record(CliRunner().invoke(
        app, [*workspace, "run", "resume", "demo", "run-1", "--dry-run"]))
    assert resume["credential_source"] == {"summary": "project"}

    data_csv = _write_text(tmp_path / "external/one.csv", "title\nAlpha\n")
    prompt = _write_text(tmp_path / "external/one.txt", "Summarize each row.")
    monkeypatch.setenv("ONE_SHOT_KEY", "env-key-never-sent")
    one_shot = _plan_record(CliRunner().invoke(app, [
        *workspace, "run", "one-shot", "--data", str(data_csv), "--recipe-name", "solo",
        "--prompt-mode", "default", "--prompt-instructions", str(prompt), "--field", "title",
        "--no-structured-output", "--api-format", "openai-chat", "--model", "m",
        "--base-url", "http://127.0.0.1:9/v1", "--api-key-env", "ONE_SHOT_KEY", "--dry-run"]))
    assert one_shot["credential_source"] == "environment"


def test_sample_plan_says_where_each_recipes_key_was_found(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setenv("REVIEW_API_KEY", "test-key-never-sent")
    project_root = _create_project(tmp_path)
    _create_recipe_with_custom_key(project_root)
    create_sample_set(SampleSetCreateRequest(
        project_root=project_root, sample_set_name="smoke", row_count=2, seed=42))

    plan = _plan_record(CliRunner().invoke(app, [
        "--workspace", str(tmp_path / "genmaster"), "--output", "jsonl",
        "sample", "run", "demo", "--sample-set", "smoke",
        "--recipe", "summary", "--recipe", "review", "--dry-run"]))

    sources = {item["recipe_name"]: item["credential_source"] for item in plan["recipes"]}
    assert sources == {"summary": None, "review": "environment"}
