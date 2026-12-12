"""Saved plans are the sole preview approval and consumption record."""

import json
import shutil
from pathlib import Path

import pytest

from genmaster.app import runs
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.cli.test_phase8_confirmation import prepared as prepared


def records(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_preview_records_protocol_forecast_and_only_plan(prepared):
    workspace, _, _, _, calls = prepared
    before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    result, output = invoke(workspace, "run", "start", "demo", "--dry-run")
    assert result.exit_code == 0, result.stdout
    assert output[0]["protocol"] == "genmaster/v3"
    plan = output[0]["data"]
    path = workspace / "plans" / f"{plan['plan_id']}.jsonl"
    saved = records(path)
    assert len(saved) == 1
    assert saved[0]["event"] == "previewed"
    assert saved[0]["format"] == 1
    assert len(saved[0]["intent_fingerprint"]) == 64
    assert saved[0]["forecast"] == output[0]
    assert saved[0]["forecast"]["protocol"] == "genmaster/v3"
    assert "confirmation_token" not in plan
    assert "request_id" not in plan
    assert {
        str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file() and p != path
    } == before
    assert calls == []


@pytest.mark.parametrize(
    "args",
    [
        ["run", "start", "demo", "--confirm", "old"],
        ["run", "start", "demo", "--request-id", "old"],
        ["run", "one-shot", "--confirm", "old"],
        ["run", "one-shot", "--request-id", "old"],
        ["run", "resume", "demo", "old", "--confirm", "old"],
        ["run", "resume", "demo", "old", "--adopt-batch", "old"],
        ["sample", "run", "demo", "--confirm", "old"],
    ],
)
def test_removed_flags_fail_before_planning(prepared, args):
    workspace, _, _, _, calls = prepared
    before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    result, _ = invoke(workspace, *args)
    assert result.exit_code == 2
    assert {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()} == before
    assert calls == []


def test_applied_record_and_published_run_survive_pre_dispatch_crash(prepared, monkeypatch):
    workspace, _, _, _, calls = prepared
    plan = preview(workspace, ["run", "start", "demo"])
    path = Path(plan["plan_path"])
    original = runs._prepare_run_execution

    def crash(*args, **kwargs):
        assert records(path)[1]["event"] == "applied"
        raise KeyboardInterrupt

    monkeypatch.setattr(runs, "_prepare_run_execution", crash)
    first, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert first.exit_code != 0
    applied = records(path)[1]
    assert (Path(applied["runs"][0]) / "run.json").is_file()
    monkeypatch.setattr(runs, "_prepare_run_execution", original)
    replay, output = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert output[-1]["data"]["request_reused"] is True
    assert output[-1]["data"]["processed_job_ids"] == []
    assert calls == []
    assert len([r for r in records(path) if r["event"] == "applied"]) == 1


def test_missing_plan_refuses_even_with_surviving_trace(prepared):
    workspace, _, _, _, calls = prepared
    plan = preview(workspace, ["run", "start", "demo"])
    first, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert first.exit_code == 0
    Path(plan["plan_path"]).unlink()
    replay, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert replay.exit_code == 1
    assert "missing" in replay.stdout.lower()
    assert len(calls) == 2


def test_reset_cannot_replace_applied_run(prepared):
    workspace, project, _, _, calls = prepared
    plan = preview(workspace, ["run", "start", "demo"])
    first, output = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert first.exit_code == 0
    shutil.rmtree(output[-1]["data"]["run_path"])
    replay, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert replay.exit_code == 1
    assert not list((project / "runs").glob("*/run.json"))
    assert len(calls) == 2


@pytest.mark.parametrize("state", ["submitting", "submission_unknown"])
def test_legacy_uncertain_collection_refuses_before_setup(prepared, monkeypatch, state):
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests.cli._run_storage import append_legacy_uncertain_batch

    workspace, project, _, _, calls = prepared
    root = create_run(RunCreateRequest(project, "summary", "production", "legacy", None))
    append_legacy_uncertain_batch(root, state=state)
    events_path = root / "events.jsonl"
    before = events_path.read_bytes()
    monkeypatch.setattr(
        runs, "build_provider_connector", lambda *a, **k: pytest.fail("provider setup")
    )
    result, _ = invoke(workspace, "run", "batch-collect", "demo", "legacy")
    assert result.exit_code == 1
    assert state in result.stdout
    assert "legacy" in result.stdout
    assert "pre-release GenMaster" in result.stdout
    assert events_path.read_bytes() == before
    assert calls == []


@pytest.mark.parametrize("kind", ["start", "one-shot", "resume", "sample"])
@pytest.mark.parametrize("change", ["source", "recipe", "options"])
def test_unused_apply_refuses_each_commands_drift(prepared, monkeypatch, kind, change):
    from genmaster.app import samples
    from tests.cli.test_phase9_saved_plans import one_shot_args

    workspace, project, source, prompt, calls = prepared
    args = ["run", "start", "demo"]
    if kind == "one-shot":
        args = one_shot_args(source, prompt)
    elif kind == "sample":
        monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)
        invoke(workspace, "sample-set", "create", "demo", "trial", "--rows", "1")
        args = ["sample", "run", "demo", "--sample-set", "trial", "--recipe", "summary"]
    elif kind == "resume":
        _, output = invoke(workspace, "run", "start", "demo", "--limit", "1", "--yes")
        root = Path(output[-1]["data"]["run_path"])
        args = ["run", "resume", "demo", root.name]
    plan = preview(workspace, args)
    path = Path(plan["plan_path"])
    if change == "options":
        saved = json.loads(path.read_text())
        field, value = (
            ("concurrency", 1)
            if kind == "one-shot"
            else (("recipe_names", ["summary", "summary"]) if kind == "sample" else ("limit", 1))
        )
        saved["arguments"][field] = value
        path.write_text(json.dumps(saved) + "\n")
    elif kind == "one-shot":
        (source if change == "source" else prompt).write_text(
            "title\nChanged\n" if change == "source" else "Changed prompt."
        )
    elif kind == "resume":
        root = Path(plan["run_root"])
        if change == "source":
            from tests.cli._run_storage import change_frozen_job_source

            change_frozen_job_source(root)
        else:
            from genmaster.runs.storage import RunPaths

            next(RunPaths.for_root(root).prompts_dir.rglob("*.txt")).write_text(
                "Changed prompt."
            )
    else:
        target = (
            project / "inputs/source.csv"
            if change == "source"
            else next((project / "recipes/summary").rglob("*.txt"))
        )
        target.write_text("title\nChanged\n" if change == "source" else "Changed prompt.")
    before = len(calls)
    applied, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert applied.exit_code == 1, applied.stdout
    assert len(calls) == before
    assert len(records(path)) == 1


@pytest.mark.parametrize("kind", ["one-shot", "resume", "sample"])
def test_crash_before_dispatch_recovers_without_setup_for_each_command(prepared, monkeypatch, kind):
    from genmaster.app import samples
    from tests.cli.test_phase9_saved_plans import one_shot_args

    workspace, _, source, prompt, calls = prepared
    if kind == "one-shot":
        args = one_shot_args(source, prompt)
    elif kind == "resume":
        _, output = invoke(workspace, "run", "start", "demo", "--limit", "1", "--yes")
        args = ["run", "resume", "demo", output[-1]["data"]["run_name"]]
    else:
        invoke(workspace, "sample-set", "create", "demo", "trial", "--rows", "1")
        args = ["sample", "run", "demo", "--sample-set", "trial", "--recipe", "summary"]
    plan = preview(workspace, args)
    path = Path(plan["plan_path"])

    def crash(*a, **k):
        assert records(path)[1]["event"] == "applied"
        raise KeyboardInterrupt

    monkeypatch.setattr(runs if kind != "sample" else samples, "_prepare_run_execution", crash)
    first, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert first.exit_code != 0
    count = len(calls)
    replay, output = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    data = output[-1]["data"]
    assert (data["run"] if kind == "one-shot" else data)["request_reused"] is True
    assert len(calls) == count


def test_interactive_apply_records_actual_route_without_extra_trace_field(prepared, monkeypatch):
    from genmaster.cli.commands import run as commands

    workspace, _, _, _, _ = prepared
    plan = preview(workspace, ["run", "start", "demo"])
    monkeypatch.setattr(commands, "require_permission", lambda *a, **k: True)
    first, output = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert first.exit_code == 0, first.stdout
    assert records(Path(plan["plan_path"]))[1]["route"] == "interactive"
    from tests.cli._run_storage import snapshot

    manifest = snapshot(Path(output[-1]["data"]["run_path"])).run
    assert manifest.approval is not None
    assert manifest.approval["route"] == "plan"
    assert "application_route" not in manifest.approval


@pytest.mark.parametrize("kind", ["start", "one-shot", "resume", "sample"])
def test_locked_recheck_refuses_drift_before_applied_record(prepared, monkeypatch, kind):
    from contextlib import contextmanager

    from genmaster.app import samples
    from tests.cli.test_phase9_saved_plans import one_shot_args

    workspace, project, source, prompt, calls = prepared
    args = ["run", "start", "demo"]
    if kind == "one-shot":
        args = one_shot_args(source, prompt)
        module, name, target = runs, "local_mutation_lock", prompt
    elif kind == "sample":
        monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)
        invoke(workspace, "sample-set", "create", "demo", "trial", "--rows", "1")
        args = ["sample", "run", "demo", "--sample-set", "trial", "--recipe", "summary"]
        module, name, target = samples, "project_mutation_lock", project / "inputs/source.csv"
    elif kind == "resume":
        from genmaster.runs.storage import RunPaths

        _, output = invoke(workspace, "run", "start", "demo", "--limit", "1", "--yes")
        root = Path(output[-1]["data"]["run_path"])
        args = ["run", "resume", "demo", root.name]
        module, name, target = (
            runs,
            "run_mutation_lock",
            next(RunPaths.for_root(root).prompts_dir.rglob("*.txt")),
        )
    else:
        module, name, target = (
            runs.run_service,
            "project_mutation_lock",
            project / "inputs/source.csv",
        )
    plan = preview(workspace, args)
    original = getattr(module, name)

    @contextmanager
    def changed_under_lock(*args, **kwargs):
        with original(*args, **kwargs):
            target.write_text(
                "title\nChanged under mutation lock\n"
                if target.suffix == ".csv"
                else "Changed under mutation lock."
            )
            yield

    monkeypatch.setattr(module, name, changed_under_lock)
    count = len(calls)
    applied, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert applied.exit_code == 1, applied.stdout
    assert "changed" in applied.stdout.lower()
    assert len(records(Path(plan["plan_path"]))) == 1
    assert len(calls) == count
