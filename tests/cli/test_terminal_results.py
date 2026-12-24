"""Terminal-result contract: dry-run and cancellation outcomes render in both modes.

Every CLI terminal value inhabits the shared typed result surface. A dry run
emits a plan and a not-executed result; a declined permission prompt ends in a
cancelled result. Cancellation is a human-only terminal outcome: JSONL mode
forces --no-input, so the same invocation without the permission flag ends in
the permission-required error record — pinned here per command. The cancelled
shapes are pinned at the serializer for protocol stability.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner

from genmaster.cli.context import InvocationContext, OutputFormat


@pytest.fixture(autouse=True)
def isolate_preview_storage(monkeypatch):
    # These adapter tests deliberately supply synthetic plans without approval
    # metadata. Storage and apply are exercised by the phase-9 real CLI tests.
    monkeypatch.setattr("genmaster.app.plans.save_preview", lambda plan, headless: plan)


def _context(tmp_path: Path, output: OutputFormat) -> InvocationContext:
    return InvocationContext(tmp_path / "genmaster", output, output is OutputFormat.JSONL)


def _interactive_stdin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("genmaster.cli.interaction.stdin_is_interactive", lambda: True)


def _production_plan(tmp_path: Path):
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


def _one_shot_plan(tmp_path: Path):
    from genmaster.app.runs import WrapperRunPlan
    from genmaster.project.models import RecipeGenerationConfig

    return WrapperRunPlan(
        project_root=tmp_path / "genmaster/projects/generated",
        project_name="generated",
        source_csv=Path("source.csv"),
        recipe_name="summary",
        run_name="one-shot-run",
        prompt_mode="default",
        prompt_paths=[Path("system.txt")],
        selected_fields=["title"],
        structured_output=False,
        schema_path=None,
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="example-model"),
        row_count=2, source_row_count=2,
        artifact_destination=Path("runs"),
        schema_mode="schema-in-request",
    )


def _resume_plan(tmp_path: Path):
    from genmaster.app.runs import ResumeRunPlan

    return ResumeRunPlan(
        run_root=tmp_path / "genmaster/projects/demo/runs/run-1",
        run_name="run-1",
        recipe_name="summary",
        resolution_message="Using run-1.",
        scope="unfinished",
        limit=None,
        target_job_ids=["0001"],
        log_path=Path("runs/run-1/run.log"),
    )


def _sample_plan(tmp_path: Path):
    from genmaster.app.samples import SampleRunPlan

    return SampleRunPlan(
        project_root=tmp_path / "genmaster/projects/demo",
        project_name="demo",
        source_file="source.csv",
        sample_set_name="baseline",
        recipe_names=["summary"],
        recipes=[],
        planned_run_names={"summary": "summary-sample-1"},
        selected_row_count=2,
        total_jobs=2,
        structured_outputs={},
        compare_destination=None,
        run_artifacts_destination=tmp_path / "genmaster/projects/demo/runs",
        sample_set_message="Using baseline.",
        recipe_message=None,
    )


_ONE_SHOT_ARGS = [
    "one-shot",
    "--data",
    "source.csv",
    "--recipe-name",
    "summary",
    "--prompt-mode",
    "default",
    "--prompt-instructions",
    "system.txt",
    "--field",
    "title",
    "--no-structured-output",
]


def _assert_terminal(
    invoked, output: OutputFormat, expected_data: dict[str, object], human_line: str
) -> None:
    assert invoked.exit_code == 0, invoked.stdout
    if output is OutputFormat.JSONL:
        records = [json.loads(line) for line in invoked.stdout.splitlines()]
        assert [record["event"] for record in records] == ["plan", "result"]
        assert records[-1]["data"] == expected_data
    else:
        assert human_line in invoked.stdout
        assert "No human result renderer" not in invoked.stdout


@pytest.mark.parametrize("output", [OutputFormat.HUMAN, OutputFormat.JSONL])
def test_run_start_dry_run_reports_not_executed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: OutputFormat
) -> None:
    from genmaster.app import runs
    from genmaster.cli.commands.run import run_app

    monkeypatch.setattr(runs, "plan_run_start", lambda request: _production_plan(tmp_path))
    monkeypatch.setattr(
        runs,
        "execute_run_start",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not execute")),
    )
    invoked = CliRunner().invoke(
        run_app, ["start", "demo", "--dry-run"], obj=_context(tmp_path, output)
    )

    _assert_terminal(invoked, output, {"executed": False}, "nothing was executed")


@pytest.mark.parametrize("output", [OutputFormat.HUMAN, OutputFormat.JSONL])
def test_one_shot_dry_run_reports_not_executed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: OutputFormat
) -> None:
    from genmaster.app import runs
    from genmaster.cli.commands.run import run_app

    monkeypatch.setattr(runs, "plan_one_shot", lambda request: _one_shot_plan(tmp_path))
    monkeypatch.setattr(
        runs,
        "execute_one_shot",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not execute")),
    )
    invoked = CliRunner().invoke(
        run_app, [*_ONE_SHOT_ARGS, "--dry-run"], obj=_context(tmp_path, output)
    )

    _assert_terminal(invoked, output, {"executed": False}, "nothing was executed")


@pytest.mark.parametrize("output", [OutputFormat.HUMAN, OutputFormat.JSONL])
def test_resume_dry_run_reports_not_executed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: OutputFormat
) -> None:
    from genmaster.app import runs
    from genmaster.cli.commands.run import run_app

    monkeypatch.setattr(runs, "plan_resume", lambda request: _resume_plan(tmp_path))
    monkeypatch.setattr(
        runs,
        "execute_resume",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not execute")),
    )
    invoked = CliRunner().invoke(
        run_app, ["resume", "demo", "run-1", "--dry-run"], obj=_context(tmp_path, output)
    )

    _assert_terminal(invoked, output, {"executed": False}, "nothing was executed")


@pytest.mark.parametrize("output", [OutputFormat.HUMAN, OutputFormat.JSONL])
def test_sample_run_dry_run_reports_not_executed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, output: OutputFormat
) -> None:
    from genmaster.app import samples
    from genmaster.cli.commands.sample import sample_app

    monkeypatch.setattr(samples, "plan_sample_run", lambda request: _sample_plan(tmp_path))
    monkeypatch.setattr(
        samples,
        "execute_sample_run",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("must not execute")),
    )
    invoked = CliRunner().invoke(
        sample_app, ["run", "demo", "--dry-run"], obj=_context(tmp_path, output)
    )

    _assert_terminal(invoked, output, {"executed": False}, "nothing was executed")


def test_run_start_permission_declined_reports_cancellation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs
    from genmaster.cli.commands.run import run_app

    monkeypatch.setattr(runs, "plan_run_start", lambda request: _production_plan(tmp_path))
    _interactive_stdin(monkeypatch)
    invoked = CliRunner().invoke(
        run_app, ["start", "demo"], obj=_context(tmp_path, OutputFormat.HUMAN), input="n\n"
    )

    assert invoked.exit_code == 0, invoked.stdout
    assert "Cancelled — nothing was executed." in invoked.stdout


def test_one_shot_permission_declined_reports_cancellation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs
    from genmaster.cli.commands.run import run_app

    monkeypatch.setattr(runs, "plan_one_shot", lambda request: _one_shot_plan(tmp_path))
    _interactive_stdin(monkeypatch)
    invoked = CliRunner().invoke(
        run_app,
        _ONE_SHOT_ARGS,
        obj=_context(tmp_path, OutputFormat.HUMAN),
        input="n\n",
    )

    assert invoked.exit_code == 0, invoked.stdout
    assert "Cancelled — nothing was executed." in invoked.stdout


def test_resume_permission_declined_reports_cancellation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs
    from genmaster.cli.commands.run import run_app

    monkeypatch.setattr(runs, "plan_resume", lambda request: _resume_plan(tmp_path))
    _interactive_stdin(monkeypatch)
    invoked = CliRunner().invoke(
        run_app,
        ["resume", "demo", "run-1"],
        obj=_context(tmp_path, OutputFormat.HUMAN),
        input="n\n",
    )

    assert invoked.exit_code == 0, invoked.stdout
    assert "Cancelled — nothing was executed." in invoked.stdout


def test_sample_run_permission_declined_reports_cancellation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import samples
    from genmaster.cli.commands.sample import sample_app

    monkeypatch.setattr(samples, "plan_sample_run", lambda request: _sample_plan(tmp_path))
    _interactive_stdin(monkeypatch)
    invoked = CliRunner().invoke(
        sample_app, ["run", "demo"], obj=_context(tmp_path, OutputFormat.HUMAN), input="n\n"
    )

    assert invoked.exit_code == 0, invoked.stdout
    assert "Cancelled — nothing was executed." in invoked.stdout


def test_project_reset_declined_reports_cancellation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.cli.commands.project import project_app

    _interactive_stdin(monkeypatch)
    invoked = CliRunner().invoke(
        project_app, ["reset", "demo"], obj=_context(tmp_path, OutputFormat.HUMAN), input="n\n"
    )

    assert invoked.exit_code == 0, invoked.stdout
    assert "Cancelled — nothing was changed." in invoked.stdout


def test_project_remove_declined_reports_cancellation(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.cli.commands.project import project_app

    _interactive_stdin(monkeypatch)
    invoked = CliRunner().invoke(
        project_app, ["remove", "demo"], obj=_context(tmp_path, OutputFormat.HUMAN), input="n\n"
    )

    assert invoked.exit_code == 0, invoked.stdout
    assert "Cancelled — nothing was changed." in invoked.stdout


def test_typed_terminal_results_keep_their_jsonl_shapes() -> None:
    from genmaster.cli.jsonl import to_json_value
    from genmaster.cli.results import CancelledResult, DryRunResult, ExecutionCancelledResult

    assert to_json_value(DryRunResult()) == {"executed": False}
    assert to_json_value(ExecutionCancelledResult()) == {"executed": False, "cancelled": True}
    assert to_json_value(CancelledResult()) == {"cancelled": True}


def _assert_permission_required(invoked, flag: str, *, planned: bool) -> None:
    assert invoked.exit_code == 1, invoked.stdout
    records = [json.loads(line) for line in invoked.stdout.splitlines()]
    expected_events = ["plan", "error"] if planned else ["error"]
    assert [record["event"] for record in records] == expected_events
    assert records[-1]["data"]["code"] == "invalid_request"
    assert records[-1]["data"]["details"] == {"required_flag": flag}


def test_one_shot_jsonl_without_permission_ends_in_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs
    from genmaster.cli.commands.run import run_app

    monkeypatch.setattr(runs, "plan_one_shot", lambda request: _one_shot_plan(tmp_path))
    invoked = CliRunner().invoke(
        run_app, _ONE_SHOT_ARGS, obj=_context(tmp_path, OutputFormat.JSONL)
    )

    _assert_permission_required(invoked, "--yes", planned=True)


def test_resume_jsonl_without_permission_ends_in_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs
    from genmaster.cli.commands.run import run_app

    monkeypatch.setattr(runs, "plan_resume", lambda request: _resume_plan(tmp_path))
    invoked = CliRunner().invoke(
        run_app, ["resume", "demo", "run-1"], obj=_context(tmp_path, OutputFormat.JSONL)
    )

    _assert_permission_required(invoked, "--yes", planned=True)


def test_sample_run_jsonl_without_permission_ends_in_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import samples
    from genmaster.cli.commands.sample import sample_app

    monkeypatch.setattr(samples, "plan_sample_run", lambda request: _sample_plan(tmp_path))
    invoked = CliRunner().invoke(
        sample_app, ["run", "demo"], obj=_context(tmp_path, OutputFormat.JSONL)
    )

    _assert_permission_required(invoked, "--yes", planned=True)


def test_project_reset_jsonl_without_force_ends_in_error(tmp_path: Path) -> None:
    from genmaster.cli.commands.project import project_app

    invoked = CliRunner().invoke(
        project_app, ["reset", "demo"], obj=_context(tmp_path, OutputFormat.JSONL)
    )

    _assert_permission_required(invoked, "--force", planned=False)


def test_project_remove_jsonl_without_force_ends_in_error(tmp_path: Path) -> None:
    from genmaster.cli.commands.project import project_app

    invoked = CliRunner().invoke(
        project_app, ["remove", "demo"], obj=_context(tmp_path, OutputFormat.JSONL)
    )

    _assert_permission_required(invoked, "--force", planned=False)


@pytest.mark.parametrize("output", [OutputFormat.HUMAN, OutputFormat.JSONL])
def test_result_rejects_bare_mappings(tmp_path: Path, output: OutputFormat) -> None:
    from typing import Any, cast

    from genmaster.cli.commands._shared import CommandOutput

    command_output = CommandOutput(_context(tmp_path, output), "run.start")
    # Intentionally mistyped: proves the runtime guard catches what pyright rejects.
    bare_mapping = cast(Any, {"executed": False})
    with pytest.raises(TypeError, match="typed"):
        command_output.result(bare_mapping, title="GenMaster · Test")
