from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from genmaster.cli.context import InvocationContext, OutputFormat


def _context(tmp_path: Path, output: OutputFormat = OutputFormat.JSONL) -> InvocationContext:
    return InvocationContext(tmp_path / "genmaster", output, output is OutputFormat.JSONL)


def _plan(tmp_path: Path):
    from genmaster.app.runs import ProductionRunPlan

    return ProductionRunPlan(
        project_root=tmp_path / "genmaster/projects/demo",
        project_name="demo",
        source_file="source.csv",
        recipe_name="summary",
        run_name="summary-production",
        label=None,
        row_count=2,
        structured_output=False,
        artifact_destination=tmp_path / "genmaster/projects/demo/runs",
        resolution_message="Using summary.",
        recipe_field=None,
        job_limit=None,
        invocation_job_count=2,
        recipe_breakdown=[],
        log_path=Path("runs/summary-production/run.log"),
        schema_mode="schema-in-request",
    )


def _result(tmp_path: Path):
    from genmaster.app.runs import ProductionRunResult

    return ProductionRunResult(
        project_name="demo",
        run_name="summary-production",
        run_path=tmp_path / "genmaster/projects/demo/runs/summary-production",
        log_path=Path("runs/summary-production/run.log"),
        job_counts={"generated": 2},
        processed_job_ids=["0001", "0002"],
        run_state="ready_for_export",
        next_action="export",
        batch_state=None,
        batch_uncertain=False,
    )


def test_run_start_jsonl_event_order(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import runs
    from genmaster.cli.commands.run import run_app

    plan = _plan(tmp_path)
    result_value = _result(tmp_path)
    monkeypatch.setattr(runs, "plan_run_start", lambda request: plan)

    def execute(value, progress_callback=None):
        assert value is plan
        assert progress_callback is not None
        assert result_value.log_path is not None
        progress_callback(
            runs.ExecutionProgressEvent(
                kind="job_completed",
                run_root=result_value.run_path,
                run_name=result_value.run_name,
                run_type="production",
                total_jobs=2,
                completed_jobs=1,
                job_id="0001",
                failure_detail=None,
                log_path=result_value.log_path,
                job_status="completed",
            )
        )
        return result_value

    monkeypatch.setattr(runs, "execute_run_start", execute)
    invoked = CliRunner().invoke(
        run_app,
        ["start", "demo", "--recipe", "summary", "--yes"],
        obj=_context(tmp_path),
    )

    assert invoked.exit_code == 0, invoked.stdout
    records = [json.loads(line) for line in invoked.stdout.splitlines()]
    assert [record["event"] for record in records] == ["plan", "progress", "result"]
    assert records[1]["data"]["job_status"] == "completed"
    assert records[-1]["data"]["run_state"] == "ready_for_export"
    # Removed as a bug fix: the field named a path the command never wrote.
    assert "export_path" not in records[-1]["data"]


def test_run_start_dry_run_stops_after_plan(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import runs
    from genmaster.cli.commands.run import run_app

    monkeypatch.setattr("genmaster.app.plans.save_preview", lambda plan, **options: plan)
    monkeypatch.setattr(runs, "plan_run_start", lambda request, **options: _plan(tmp_path))
    monkeypatch.setattr(
        runs,
        "execute_run_start",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not execute")),
    )
    invoked = CliRunner().invoke(
        run_app,
        ["start", "demo", "--dry-run"],
        obj=_context(tmp_path),
    )

    assert invoked.exit_code == 0
    records = [json.loads(line) for line in invoked.stdout.splitlines()]
    assert [record["event"] for record in records] == ["plan", "result"]
    assert records[-1]["data"] == {"executed": False}


def test_run_start_jsonl_without_permission_ends_in_error(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import runs
    from genmaster.cli.commands.run import run_app

    monkeypatch.setattr(runs, "plan_run_start", lambda request: _plan(tmp_path))
    invoked = CliRunner().invoke(
        run_app,
        ["start", "demo"],
        obj=_context(tmp_path),
        input="",
    )

    assert invoked.exit_code == 1
    records = [json.loads(line) for line in invoked.stdout.splitlines()]
    assert [record["event"] for record in records] == ["plan", "error"]
    assert records[-1]["data"]["details"] == {"required_flag": "--yes"}


def test_export_passes_partial_permission_and_returns_zero(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import runs
    from genmaster.cli.commands.run import run_app

    captured: list[runs.ExportRunRequest] = []

    def export(request: runs.ExportRunRequest) -> runs.ExportResult:
        captured.append(request)
        return runs.ExportResult(
            "demo",
            "run-1",
            Path("exports/results.csv"),
            True,
            {"failed": 1, "generated": 1},
            "needs_attention",
            "resolve",
            2,
            1,
            {"failed": 1},
            {"failed": 1, "generated": 1},
            "genmaster_status",
        )

    monkeypatch.setattr(runs, "export_run", export)
    invoked = CliRunner().invoke(
        run_app,
        ["export", "demo", "run-1", "--allow-partial"],
        obj=_context(tmp_path),
    )

    assert invoked.exit_code == 0
    assert captured[0].allow_partial is True
    assert json.loads(invoked.stdout)["data"]["partial"] is True


def test_run_leaf_help_has_examples() -> None:
    from genmaster.cli.commands.run import run_app

    runner = CliRunner()
    leaves = [
        "start",
        "one-shot",
        "list",
        "status",
        "batch-collect",
        "inspect",
        "resume",
        "accept",
        "skip",
        "export",
        "label",
    ]
    for leaf in leaves:
        result = runner.invoke(run_app, [leaf, "--help"])
        assert result.exit_code == 0, (leaf, result.stderr)
        assert "Examples" in result.stdout

def _write_file(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _one_shot_args(tmp_path: Path, data: Path, prompt: Path, *extra: str) -> list[str]:
    return [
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
        "openai-chat",
        "--model",
        "example-model",
        "--api-key-env",
        "OPENAI_API_KEY",
        *extra,
    ]


def test_one_shot_dry_run_validates_the_options_column_without_credentials(
    tmp_path: Path, monkeypatch
) -> None:
    from genmaster.cli.commands.run import run_app

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    data = _write_file(tmp_path / "data.csv", "title,request_options\nAlpha,\n")
    prompt = _write_file(tmp_path / "system.txt", "Summarize.")

    invoked = CliRunner().invoke(
        run_app,
        [
            *_one_shot_args(
                tmp_path, data, prompt, "--provider-options-field", "request_options", "--dry-run"
            )
        ],
        obj=_context(tmp_path),
    )

    assert invoked.exit_code == 0, invoked.stdout
    records = [json.loads(line) for line in invoked.stdout.splitlines()]
    assert [record["event"] for record in records] == ["plan", "result"]
    assert records[0]["data"]["provider_options_field"] == "request_options"
    # Only the saved preview exists; no generated project or receipt was created.
    assert not (tmp_path / "genmaster/projects").exists()
    assert not (tmp_path / "genmaster/.confirmations").exists()
    assert Path(records[0]["data"]["plan_path"]).is_file()


def test_one_shot_rejects_a_missing_options_column_before_writing(
    tmp_path: Path, monkeypatch
) -> None:
    from genmaster.cli.commands.run import run_app

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    data = _write_file(tmp_path / "data.csv", "title\nAlpha\n")
    prompt = _write_file(tmp_path / "system.txt", "Summarize.")

    invoked = CliRunner().invoke(
        run_app,
        [*_one_shot_args(tmp_path, data, prompt, "--provider-options-field", "request_options")],
        obj=_context(tmp_path),
    )

    assert invoked.exit_code == 1
    record = json.loads(invoked.stdout)
    assert record["event"] == "error"
    assert "request_options" in record["data"]["message"]
    assert "--provider-options-field" in record["data"]["message"]
    assert not (tmp_path / "genmaster").exists()


def test_one_shot_accepts_the_options_column_on_gemini(tmp_path: Path, monkeypatch) -> None:
    from genmaster.cli.commands.run import run_app

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    data = _write_file(tmp_path / "data.csv", "title,request_options\nAlpha,\n")
    prompt = _write_file(tmp_path / "system.txt", "Summarize.")

    invoked = CliRunner().invoke(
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
            "--provider-options-field",
            "request_options",
            "--api-key-env",
            "GEMINI_API_KEY",
            "--dry-run",
        ],
        obj=_context(tmp_path),
    )

    assert invoked.exit_code == 0, invoked.stdout
    records = [json.loads(line) for line in invoked.stdout.splitlines()]
    assert [record["event"] for record in records] == ["plan", "result"]
    assert records[0]["data"]["provider_options_field"] == "request_options"
    assert not (tmp_path / "genmaster/projects").exists()
    assert not (tmp_path / "genmaster/.confirmations").exists()
    assert Path(records[0]["data"]["plan_path"]).is_file()


@pytest.mark.parametrize(
    ("api_format", "match"),
    [("gemini", "provider_options_field"), ("openai-chat", "gemini API format")],
)
def test_one_shot_batch_with_the_options_column_never_proceeds(
    tmp_path: Path, monkeypatch, api_format: str, match: str
) -> None:
    from genmaster.cli.commands.run import run_app

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    data = _write_file(tmp_path / "data.csv", "title,request_options\nAlpha,\n")
    prompt = _write_file(tmp_path / "system.txt", "Summarize.")
    args = [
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
        api_format,
        "--model",
        "example-model",
        "--provider-options-field",
        "request_options",
        "--api-key-env",
        "GEMINI_API_KEY",
        "--batch",
        "--yes",
    ]

    invoked = CliRunner().invoke(run_app, args, obj=_context(tmp_path))

    assert invoked.exit_code == 1
    record = json.loads(invoked.stdout)
    assert record["event"] == "error"
    assert match in record["data"]["message"]
    assert not (tmp_path / "genmaster").exists()


@pytest.mark.parametrize("route", ["--dry-run", "--yes"])
def test_run_start_refuses_a_job_limit_on_a_batch_run_before_any_plan_or_run(
    tmp_path: Path, monkeypatch, route: str
) -> None:
    # A batch submits the whole run, so a limit the preview shows could never bind.
    from genmaster.cli.app import app

    monkeypatch.setenv("WALK_STUB_KEY", "dummy-not-a-key")

    workspace = tmp_path / "genmaster"
    data = _write_file(tmp_path / "data.csv", "answer\nred\nblue\ngreen\n")
    prompt = _write_file(tmp_path / "system.txt", "Name the colour.")

    def gm(*args: str):
        return CliRunner().invoke(
            app, ["--workspace", str(workspace), "--output", "jsonl", *args]
        )

    assert gm("project", "create", "demo", "--data", str(data)).exit_code == 0
    created = gm(
        "recipe", "create", "demo", "gem", "--prompt-mode", "default",
        "--prompt-instructions", str(prompt), "--field", "answer", "--no-structured-output",
        "--api-format", "gemini", "--model", "stub-gemini",
        "--base-url", "http://127.0.0.1:9", "--api-key-env", "WALK_STUB_KEY",
    )
    assert created.exit_code == 0, created.stdout

    invoked = gm("run", "start", "demo", "--recipe", "gem", "--batch", "--limit", "1", route)

    assert invoked.exit_code == 1, invoked.stdout
    record = json.loads(invoked.stdout.splitlines()[-1])
    assert record["event"] == "error"
    assert "--limit" in record["data"]["message"]
    assert "--batch" in record["data"]["message"]
    assert "run start demo --recipe gem --limit N --dry-run" in record["data"]["message"]
    assert not (workspace / "plans").exists() or not any((workspace / "plans").iterdir())
    assert not any((workspace / "projects/demo/runs").glob("*"))


def test_one_shot_requires_api_key_env(tmp_path: Path, monkeypatch) -> None:
    from genmaster.cli.commands.run import run_app

    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    data = _write_file(tmp_path / "data.csv", "title\nAlpha\n")
    prompt = _write_file(tmp_path / "system.txt", "Summarise.")

    args = _one_shot_args(tmp_path, data, prompt, "--dry-run")
    del args[args.index("--api-key-env"):args.index("--api-key-env") + 2]
    invoked = CliRunner().invoke(run_app, args, obj=_context(tmp_path))

    assert invoked.exit_code != 0
    assert "--api-key-env" in invoked.output
