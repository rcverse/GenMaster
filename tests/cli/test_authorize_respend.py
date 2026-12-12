"""Resume admission and billing facts shown at the CLI consent gate."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from typer.testing import CliRunner

from genmaster.cli.app import app


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _create_run(tmp_path: Path, *, failed: bool) -> Path:
    from genmaster.errors import ProviderAmbiguousError
    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.providers.models import ProviderResponse
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run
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
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="run-1",
            sample_set_name=None,
        )
    )

    class AmbiguousConnector:
        api_format = "gemini"

        def generate(self, prepared):
            del prepared
            if failed:
                raise ProviderAmbiguousError("request may have been dispatched")
            return ProviderResponse(text="A completed answer")

    execute_run(run_root, AmbiguousConnector(), job_ids=["0001"])
    return run_root


def _create_failed_run(tmp_path: Path) -> Path:
    return _create_run(tmp_path, failed=True)


def _create_completed_run(tmp_path: Path) -> Path:
    return _create_run(tmp_path, failed=False)


def _records(output: str) -> list[dict[str, Any]]:
    return [json.loads(line) for line in output.splitlines()]


def test_resume_help_and_cli_parser_remove_respend_and_old_scopes(tmp_path: Path) -> None:
    runner = CliRunner()
    help_result = runner.invoke(app, ["run", "resume", "--help"])

    assert help_result.exit_code == 0, help_result.stdout
    assert "--authorize-respend" not in help_result.stdout
    assert "unfinished|pending" in help_result.stdout
    assert "--rerun-resolved" in help_result.stdout

    common = ["--workspace", str(tmp_path / "genmaster"), "run", "resume", "demo", "run-1"]
    removed_flag = runner.invoke(app, [*common, "--authorize-respend"])
    assert removed_flag.exit_code == 2
    assert "--authorize-respend" in removed_flag.stderr

    for scope in ("failed", "all"):
        removed_scope = runner.invoke(app, [*common, "--scope", scope])
        assert removed_scope.exit_code == 2
        assert "Invalid value" in removed_scope.stderr


def test_resume_preview_selects_failed_rows_and_reports_billing_facts(
    tmp_path: Path,
) -> None:
    run_root = _create_failed_run(tmp_path)

    invoked = CliRunner().invoke(
        app,
        [
            "--workspace",
            str(tmp_path / "genmaster"),
            "--output",
            "jsonl",
            "run",
            "resume",
            "demo",
            run_root.name,
            "--dry-run",
        ],
    )

    assert invoked.exit_code == 0, invoked.stdout
    records = _records(invoked.stdout)
    plan = next(record["data"] for record in records if record["event"] == "plan")
    assert plan["target_job_ids"] == ["0001", "0002"]
    assert plan["possibly_billed_count"] == 1
    assert sum(plan["failure_reason_counts"].values()) == 1


def test_human_resume_preview_discloses_risk_and_declined_reply_limit(
    tmp_path: Path,
) -> None:
    run_root = _create_failed_run(tmp_path)

    invoked = CliRunner().invoke(
        app,
        [
            "--workspace",
            str(tmp_path / "genmaster"),
            "run",
            "resume",
            "demo",
            run_root.name,
            "--dry-run",
        ],
        env={"COLUMNS": "120", "TERM": "dumb"},
    )

    assert invoked.exit_code == 0, invoked.stdout
    assert "Possibly billed" in invoked.stdout
    assert "Failure reasons" in invoked.stdout
    assert "declined-by-convention" in invoked.stdout
    assert "not proof" in invoked.stdout


def test_resume_consent_prompt_repeats_risk_count(tmp_path: Path, monkeypatch) -> None:
    run_root = _create_failed_run(tmp_path)
    monkeypatch.setattr("genmaster.cli.interaction.stdin_is_interactive", lambda: True)

    invoked = CliRunner().invoke(
        app,
        [
            "--workspace",
            str(tmp_path / "genmaster"),
            "run",
            "resume",
            "demo",
            run_root.name,
        ],
        input="n\n",
        env={"COLUMNS": "120", "TERM": "dumb"},
    )

    assert invoked.exit_code == 0, invoked.stdout
    assert "Possibly billed" in invoked.stdout
    assert "may already have cost money" in invoked.stdout
    assert "Cancelled" in invoked.stdout


def test_resolved_replay_keeps_only_explicit_rerun_opt_in(tmp_path: Path) -> None:
    run_root = _create_completed_run(tmp_path)

    invoked = CliRunner().invoke(
        app,
        [
            "--workspace",
            str(tmp_path / "genmaster"),
            "--output",
            "jsonl",
            "run",
            "resume",
            "demo",
            run_root.name,
            "--job",
            "0001",
            "--rerun-resolved",
            "--dry-run",
        ],
    )

    assert invoked.exit_code == 0, invoked.stdout
    records = _records(invoked.stdout)
    plan = next(record["data"] for record in records if record["event"] == "plan")
    assert plan["target_job_ids"] == ["0001"]
    assert plan["rerun_resolved"] is True
    assert plan["replay_counts"]["completed"] == 1
    assert "authorize" not in json.dumps(plan)
