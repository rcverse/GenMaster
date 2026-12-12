"""Removed saved arguments refuse unapplied work and cannot block consumed recovery."""

import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from genmaster.app import runs, samples
from genmaster.cli.app import app
from tests.cli import test_phase8_confirmation
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.cli.test_phase9_saved_plans import one_shot_args
from tests.runs.storage_support import event_records, replace_event_records

prepared = test_phase8_confirmation.prepared


def route_plan(prepared, monkeypatch, route):
    workspace, project, source, prompt, calls = prepared
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe

    schema = source.parent / "schema.json"
    schema.write_text('{"type":"object"}')
    create_or_update_recipe(
        project,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["title"],
            structured_output=True,
            schema_path=schema,
        ),
    )
    args = ["run", "start", "demo", "--limit", "1"]
    if route == "one-shot":
        args = one_shot_args(source, prompt) + ["--structured-output", "--schema", str(schema)]
    elif route == "sample":
        monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)
        result, _ = invoke(workspace, "sample-set", "create", "demo", "pilot", "--rows", "1")
        assert result.exit_code == 0
        args = ["sample", "run", "demo", "--sample-set", "pilot", "--recipe", "summary"]
    elif route == "resume":
        plan = preview(workspace, args)
        result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
        assert result.exit_code == 0, result.stdout
        args = ["run", "resume", "demo", records[-1]["data"]["run_name"]]
    return preview(workspace, args)


@pytest.mark.parametrize(
    "removed", [{"authorize_respend": False}, {"scope": "all"}, {"scope": "failed"}]
)
def test_unapplied_removed_normalized_argument_refuses_before_creating_work(
    prepared, monkeypatch, removed
):
    workspace, _, _, _, calls = prepared
    plan = route_plan(prepared, monkeypatch, "resume")
    path = workspace / "plans" / (plan["plan_id"] + ".jsonl")
    record = json.loads(path.read_text())
    record["arguments"].update(removed)
    path.write_text(json.dumps(record) + "\n")
    before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    count = len(calls)
    result, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 1
    assert "preview again" in result.stdout.lower()
    assert len(calls) == count
    assert before == {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}


@pytest.mark.parametrize("route", ["start", "sample", "one-shot", "resume"])
@pytest.mark.parametrize("lost_applied", [False, True])
def test_raw_receipt_or_surviving_approval_recovers_without_current_request_validation(
    prepared,
    monkeypatch,
    route,
    lost_applied,
):
    workspace, project, source, prompt, calls = prepared
    plan = route_plan(prepared, monkeypatch, route)
    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    path = workspace / "plans" / (plan["plan_id"] + ".jsonl")
    saved = [json.loads(line) for line in path.read_text().splitlines()]
    roots = [
        Path(root) for record in saved if record["event"] == "applied" for root in record["runs"]
    ]
    # Model old request data explicitly, including the default false field that existed on resume.
    removed = {"authorize_respend": False, "scope": "all"} if route == "resume" else {}
    saved[0]["arguments"].update(removed)
    for root in roots:
        manifest_path = root / "run.json"
        manifest = json.loads(manifest_path.read_text())
        if manifest.get("approval", {}).get("plan_id") == plan["plan_id"]:
            manifest["approval"]["arguments"].update(removed)
        manifest_path.write_text(json.dumps(manifest))
        events = event_records(root)
        for event in events:
            if event["event"] == "approval_recorded":
                approval = event["data"]["approval"]
                if approval.get("plan_id") == plan["plan_id"]:
                    approval["arguments"].update(removed)
        replace_event_records(root, events)
    if lost_applied:
        saved = [record for record in saved if record["event"] != "applied"]
    path.write_text("".join(json.dumps(record) + "\n" for record in saved))
    count = len(calls)
    source.unlink()
    prompt.unlink()
    (source.parent / "schema.json").unlink()
    shutil.rmtree(project / "recipes/summary")
    for name in ("_prepare_run_execution", "is_credential_configured", "credential_source"):
        monkeypatch.setattr(
            runs, name, lambda *a, **k: pytest.fail("recovery resolved credentials/client")
        )
    monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)
    before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    replay, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    data = records[-1]["data"]
    assert (data["run"] if route == "one-shot" else data)["request_reused"] is True
    assert len(calls) == count
    assert before == {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}


def _credential_facts(route, plan):
    if route == "one-shot":
        return [plan]
    if route == "resume":
        return [plan]
    return plan["recipes"]


@pytest.mark.parametrize("route", ["start", "sample", "one-shot", "resume"])
def test_recovery_reports_its_credential_as_unchecked_not_missing(
    prepared, monkeypatch, route
):
    workspace, _, _, _, _ = prepared
    plan = route_plan(prepared, monkeypatch, route)
    for facts in _credential_facts(route, plan):
        assert facts["credential_checked"] is True
    result, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout

    replay, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    replayed = next(record["data"] for record in records if record["event"] == "plan")
    for facts in _credential_facts(route, replayed):
        assert facts["credential_checked"] is False

    human = CliRunner().invoke(
        app, ["--workspace", str(workspace), "run", "apply", "--id", plan["plan_id"]]
    )
    assert human.exit_code == 0, human.stdout
    credential_lines = [line for line in human.stdout.splitlines() if "Credential" in line]
    assert credential_lines
    assert all("not checked" in line and "missing" not in line for line in credential_lines)
