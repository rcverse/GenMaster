"""Saved previews and short apply commands use the existing consumption boundary."""

import json
import shutil
from pathlib import Path

import pytest

from genmaster.app import runs, samples
from tests.cli import test_phase8_confirmation
from tests.cli.test_phase8_confirmation import invoke, preview

prepared = test_phase8_confirmation.prepared


def one_shot_args(source, prompt):
    return [
        "run",
        "one-shot",
        "--data",
        str(source),
        "--recipe-name",
        "summary",
        "--prompt-mode",
        "default",
        "--prompt-instructions",
        str(prompt),
        "--field",
        "title",
        "--api-key-env",
        "GEMINI_API_KEY",
    ]


@pytest.mark.parametrize("kind", ["start", "one-shot", "sample", "resume"])
def test_saved_preview_applies_and_recovers_without_permission_or_provider_setup(
    prepared, monkeypatch, kind
):
    workspace, project, source, prompt, calls = prepared
    args = ["run", "start", "demo", "--limit", "1"]
    if kind == "one-shot":
        args = one_shot_args(source, prompt)
    elif kind == "sample":
        monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)
        result, _ = invoke(workspace, "sample-set", "create", "demo", "trial", "--rows", "1")
        assert result.exit_code == 0
        args = ["sample", "run", "demo", "--sample-set", "trial", "--recipe", "summary"]
    elif kind == "resume":
        result, records = invoke(workspace, *args, "--yes")
        assert result.exit_code == 0
        args = ["run", "resume", "demo", records[-1]["data"]["run_name"]]
    before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    plan = preview(workspace, args)
    plan_path = workspace / "plans" / (plan["plan_id"] + ".jsonl")
    assert plan_path.is_file()
    saved = json.loads(plan_path.read_text())
    assert saved["id"] == plan["plan_id"]
    assert saved["forecast"]["data"]["execution_line"] == plan["execution_line"]
    assert all(Path(name).read_bytes() == data for name, data in before.items())
    assert not (workspace / ".confirmations").exists()
    refused, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert refused.exit_code == 1
    assert "--yes" in refused.stdout
    applied, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert applied.exit_code == 0, applied.stdout
    count = len(calls)
    source.unlink()
    prompt.unlink()
    shutil.rmtree(project / "recipes/summary")
    monkeypatch.setattr(
        runs, "_prepare_run_execution", lambda *a, **k: pytest.fail("provider setup")
    )
    monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)
    replay, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert len(calls) == count
    assert records[-1]["command"] == "run.apply"


def test_saved_apply_drift_and_preview_do_not_consume_or_write(prepared):
    workspace, project, _, _, calls = prepared
    plan = preview(workspace, ["run", "start", "demo"])
    before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    dry, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--dry-run")
    assert dry.exit_code == 0, dry.stdout
    assert before == {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    (project / "inputs/source.csv").write_text("title\nChanged\n")
    result, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 1
    assert "changed" in result.stdout.lower()
    assert calls == []
    assert not (workspace / ".confirmations").exists()


def test_saved_apply_missing_run_refuses_replacement(prepared):
    workspace, _, _, _, calls = prepared
    plan = preview(workspace, ["run", "start", "demo"])
    first, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert first.exit_code == 0
    shutil.rmtree(records[-1]["data"]["run_path"])
    replay, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert replay.exit_code == 1
    assert "missing" in replay.stdout.lower()
    assert len(calls) == 2


@pytest.mark.parametrize("kind", ["start", "one-shot", "sample"])
def test_unused_preview_refuses_after_contract_change(prepared, monkeypatch, kind):
    from genmaster.runs import service

    workspace, _, source, prompt, calls = prepared
    args = ["run", "start", "demo"]
    if kind == "one-shot":
        args = one_shot_args(source, prompt)
    elif kind == "sample":
        result, _ = invoke(workspace, "sample-set", "create", "demo", "trial", "--rows", "1")
        assert result.exit_code == 0
        args = ["sample", "run", "demo", "--sample-set", "trial", "--recipe", "summary"]
    plan = preview(workspace, args)
    monkeypatch.setattr(service, "CURRENT_PARAMETER_CONTRACT_VERSION",
                        service.CURRENT_PARAMETER_CONTRACT_VERSION + 1)
    result, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 1, result.stdout
    assert "changed" in result.stdout.lower()
    assert calls == []
    assert len(Path(plan["plan_path"]).read_text().splitlines()) == 1


@pytest.mark.parametrize("plan_id", ["missing", "../escape"])
def test_unknown_or_invalid_plan_id_is_a_clean_error(prepared, plan_id):
    workspace, _, _, _, calls = prepared
    result, records = invoke(workspace, "run", "apply", "--id", plan_id, "--yes")
    assert result.exit_code == 1
    assert records[-1]["event"] == "error"
    assert calls == []


def test_apply_rechecks_drift_after_permission_before_consumption(prepared, monkeypatch):
    from genmaster.cli.commands import run as commands

    workspace, project, _, _, calls = prepared
    plan = preview(workspace, ["run", "start", "demo"])

    def permission(*args, **kwargs):
        (project / "inputs/source.csv").write_text("title\nChanged after approval\n")
        return True

    monkeypatch.setattr(commands, "require_permission", permission)
    result, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 1
    assert "changed" in result.stdout.lower()
    assert not list((workspace / ".confirmations").glob("*.jsonl"))
    assert calls == []


def test_saved_replay_permission_remains_an_exact_job_set(prepared):
    workspace, project, _, _, calls = prepared
    first, records = invoke(workspace, "run", "start", "demo", "--yes")
    assert first.exit_code == 0
    root = Path(records[-1]["data"]["run_path"])
    plan = preview(
        workspace,
        [
            "run",
            "resume",
            "demo",
            root.name,
            "--job",
            "0001",
            "--rerun-resolved",
        ],
    )
    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    assert records[-1]["data"]["processed_job_ids"] == ["0001"]
    assert len(calls) == 3
    from tests.cli._run_storage import snapshot

    evidence = snapshot(root).attempts
    assert sum(job_id == "0001" for job_id, _ in evidence) == 2
    assert sum(job_id == "0002" for job_id, _ in evidence) == 1

    # Folded approval history still recovers this application after its workspace
    # receipt is lost, without touching job 0002 or buying again.
    Path(plan["plan_path"]).write_text(Path(plan["plan_path"]).read_text().splitlines()[0] + "\n")
    replay, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert records[-1]["data"]["request_reused"] is True
    assert len(calls) == 3
