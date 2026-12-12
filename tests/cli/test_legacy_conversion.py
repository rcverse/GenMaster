"""Repository converter preserves paid identities and leaves originals available."""

import importlib.util
import json
from pathlib import Path

import pytest

from genmaster.app import plans
from genmaster.runs.storage import read_run_record
from tests.cli.test_phase8_confirmation import invoke
from tests.legacy_runtime import (
    create_legacy_run,
    historical_creation_intent,
    invoke_legacy,
    preview_legacy,
)
from tests.legacy_runtime import prepared as prepared

SCRIPT = Path(__file__).resolve().parents[2] / "scripts/legacy_conversion.py"


def converter():
    spec = importlib.util.spec_from_file_location("legacy_conversion", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def legacy_paid_plan(workspace, plan):
    path = Path(plan["plan_path"])
    items = [json.loads(line) for line in path.read_text().splitlines()]
    first, applied = items[:2]
    token = "a" * 32 + "-" + plan["plan_id"]
    old_args = {"command": first["command"], **first["arguments"], "request_id": None}
    old_plan = workspace / ".plans" / f"{plan['plan_id']}.json"
    old_receipt = workspace / ".confirmations" / f"{token}.json"
    old_plan.parent.mkdir(exist_ok=True)
    old_receipt.parent.mkdir(exist_ok=True)
    old_forecast = {
        **first["forecast"]["data"],
        "confirmation_token": token,
        "request_id": None,
        "plan_path": str(old_plan),
        "approval": {
            "token": None,
            "route": "pending",
            "command": first["command"],
            "invocation": old_args,
            "intent_fingerprint": "a" * 32,
        },
    }
    old_plan.write_text(
        json.dumps(
            {
                "created_at": first["created_at"],
                "invocation": old_args,
                "confirmation_token": token,
                "preview": old_forecast,
            }
        )
    )
    receipt = {
        "token": token,
        "route": f"confirmed: {token}",
        "command": first["command"],
        "invocation": old_args,
        "intent_fingerprint": "a" * 32,
        "approved_at": applied["at"],
        "run_roots": applied["runs"],
    }
    old_receipt.write_text(json.dumps(receipt))
    manifest_path = Path(applied["runs"][0]) / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["request_id"] = token
    manifest.pop("plan_id", None)
    manifest["request_scope"] = "project"
    manifest["approval"] = receipt
    manifest_path.write_text(json.dumps(manifest))
    path.unlink()
    return old_plan, old_receipt, manifest_path


def test_conversion_dry_run_backup_idempotence_and_replay(prepared, monkeypatch):
    workspace, project, _, _, calls = prepared
    plan = preview_legacy(prepared, ["run", "start", "demo"])
    result, _ = invoke_legacy(prepared, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0
    paths = legacy_paid_plan(workspace, plan)
    before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    module = converter()
    changes = module.convert(workspace, apply=False)
    assert changes
    assert before == {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    module.convert(workspace, apply=True)
    for path in paths:
        assert (workspace / "legacy-9.6" / path.relative_to(workspace)).read_bytes() == before[
            str(path)
        ]
    assert module.convert(workspace, apply=True) == []
    saved = json.loads(Path(plan["plan_path"]).read_text().splitlines()[0])
    assert saved["forecast"]["data"]["approval"]["route"] == "pending"
    import shutil

    shutil.rmtree(project / "recipes")
    replay, output = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert output[-1]["data"]["request_reused"] is True
    assert len(calls) == 2


def test_token_only_receipt_becomes_recovery_only_plan(prepared):
    workspace, _, _, _, calls = prepared
    plan = preview_legacy(prepared, ["run", "start", "demo"])
    invoke_legacy(prepared, "run", "apply", "--id", plan["plan_id"], "--yes")
    old_plan, _, _ = legacy_paid_plan(workspace, plan)
    old_plan.unlink()
    converter().convert(workspace, apply=True)
    items = [json.loads(line) for line in Path(plan["plan_path"]).read_text().splitlines()]
    assert items[0]["event"] == "applied"
    replay, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert len(calls) == 2


def test_conversion_refuses_held_run_lock_without_writes(prepared):
    from genmaster.runs.locking import run_mutation_lock

    workspace, _, _, _, _ = prepared
    plan = preview_legacy(prepared, ["run", "start", "demo"])
    _, output = invoke_legacy(prepared, "run", "apply", "--id", plan["plan_id"], "--yes")
    root = Path(output[-1]["data"]["run_path"])
    legacy_paid_plan(workspace, plan)
    with run_mutation_lock(root):
        before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
        with pytest.raises(ValueError, match="lock"):
            converter().convert(workspace, apply=True)
        assert before == {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}


def test_unused_converted_plan_requires_a_current_contract_preview(prepared, monkeypatch):
    from genmaster.app import runs
    from genmaster.runs.service import fingerprint_intent

    workspace, project, _, _, calls = prepared
    plan = preview_legacy(prepared, ["run", "start", "demo"])
    path = Path(plan["plan_path"])
    current = json.loads(path.read_text())
    request = runs.StartRunRequest(workspace, "demo")
    planned = runs.plan_run_start(request)
    old_args = {"command": "run.start", **current["arguments"], "request_id": None}
    intent = historical_creation_intent(
        project, recipe_name=planned.recipe_name, invocation=plans.normalized_arguments(request)
    )
    digest = fingerprint_intent({"invocation": old_args, "intent": intent})[:32]
    legacy = workspace / ".plans" / f"{plan['plan_id']}.json"
    legacy.parent.mkdir()
    legacy.write_text(
        json.dumps(
            {
                "created_at": current["created_at"],
                "invocation": old_args,
                "confirmation_token": digest + "-" + plan["plan_id"],
                "preview": plan,
            }
        )
    )
    path.unlink()
    module = converter()
    module.convert(workspace, apply=True)
    applied, output = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert applied.exit_code == 1, applied.stdout
    assert "changed" in applied.stdout.lower()
    assert calls == []
    assert output[-1]["event"] == "error"


def test_conversion_preserves_sample_members_and_comparison(prepared, monkeypatch):
    import shutil

    from genmaster.app import runs, samples

    workspace, project, _, _, calls = prepared
    shutil.copytree(project / "recipes/summary", project / "recipes/other")
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file

    path = project / "recipes/other/recipe.yaml"
    recipe = read_yaml_file(path)
    recipe["recipe"]["name"] = "other"
    atomic_write_yaml(path, recipe)
    monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)
    invoke(workspace, "sample-set", "create", "demo", "trial", "--rows", "1")
    plan = preview_legacy(
        prepared,
        [
            "sample",
            "run",
            "demo",
            "--sample-set",
            "trial",
            "--recipe",
            "summary",
            "--recipe",
            "other",
        ],
    )
    first, output = invoke_legacy(prepared, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert first.exit_code == 0
    comparison = output[-1]["data"]["comparison_path"]
    _, receipt, _ = legacy_paid_plan(workspace, plan)
    value = json.loads(receipt.read_text())
    value["comparison_root"] = str(Path(comparison).parent)
    receipt.write_text(json.dumps(value))
    converter().convert(workspace, apply=True)
    shutil.rmtree(project / "inputs/sample_sets")
    replay, output = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert output[-1]["data"]["comparison_path"] == comparison
    assert len(output[-1]["data"]["runs"]) == 2
    assert len(calls) == 2


def test_caller_chosen_key_without_a_plan_is_dropped(prepared):
    workspace, _, _, _, _ = prepared
    _, output = invoke_legacy(prepared, "run", "start", "demo", "--yes")
    path = Path(output[-1]["data"]["run_path"]) / "run_manifest.json"
    value = json.loads(path.read_text())
    value.pop("plan_id")
    value["request_id"] = "a" * 32 + "-" + "b" * 16
    path.write_text(json.dumps(value))
    converter().convert(workspace, apply=True)
    assert read_run_record(path.parent)["plan_id"] is None


def test_conversion_refuses_legacy_uncertain_batch(prepared):
    from genmaster.io import utc_now
    from genmaster.runs.models import BatchManifest
    from genmaster.runs.service import RunCreateRequest

    workspace, project, _, _, _ = prepared
    root = create_legacy_run(RunCreateRequest(project, "summary", "production", "legacy", None))
    path = root / "batch/batch_manifest.json"
    path.parent.mkdir()
    path.write_text(
        BatchManifest(
            run_name="legacy",
            display_name="legacy",
            state="submission_unknown",
            model="stub",
            api_format="gemini",
            execution_fingerprint="old",
            created_at=utc_now(),
            updated_at=utc_now(),
        ).model_dump_json()
    )
    before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    with pytest.raises(ValueError, match="8038f5a"):
        converter().convert(workspace, apply=True)
    assert before == {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}


def test_unused_converted_caller_key_plan_requires_a_current_contract_preview(
    prepared, monkeypatch,
):
    from genmaster.app import runs
    from genmaster.runs.service import fingerprint_intent

    workspace, project, _, _, calls = prepared
    _, output = invoke_legacy(prepared, "run", "start", "demo", "--yes")
    root = Path(output[-1]["data"]["run_path"])
    plan = preview_legacy(prepared, ["run", "start", "demo"])
    path = Path(plan["plan_path"])
    saved = json.loads(path.read_text())
    old_args = {"command": "run.start", **saved["arguments"], "request_id": "caller-key"}
    request = runs.StartRunRequest(workspace, "demo")
    normalized = plans.normalized_arguments(request)
    intent = historical_creation_intent(
        project, recipe_name="summary", invocation=normalized
    )
    digest = fingerprint_intent({"invocation": old_args, "intent": intent})[:32]
    plan["existing_run_root"] = str(root)
    manifest_path = root / "run_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest.pop("plan_id")
    manifest["request_id"] = "caller-key"
    manifest["creation_intent_fingerprint"] = historical_creation_intent(
        project, recipe_name="summary", invocation={**normalized, "recipe_name": "summary"}
    )
    manifest_path.write_text(json.dumps(manifest))
    legacy = workspace / ".plans" / f"{plan['plan_id']}.json"
    legacy.parent.mkdir()
    legacy.write_text(
        json.dumps(
            {
                "created_at": saved["created_at"],
                "invocation": old_args,
                "confirmation_token": digest + "-" + plan["plan_id"],
                "preview": plan,
            }
        )
    )
    path.unlink()
    converter().convert(workspace, apply=True)
    refused, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert refused.exit_code == 1  # Unused reuse still needs real approval.
    applied, result = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert applied.exit_code == 1, applied.stdout
    assert "different creation intent" in applied.stdout
    assert result[-1]["event"] == "error"
    assert len(calls) == 2


@pytest.mark.parametrize("kind", ["one-shot", "resume"])
def test_conversion_recovers_wrapper_and_resume_history(prepared, kind):
    from tests.cli.test_phase9_saved_plans import one_shot_args

    workspace, _, source, prompt, calls = prepared
    if kind == "one-shot":
        args = one_shot_args(source, prompt)
        args[args.index("default")] = "customized"
        args[args.index("--prompt-instructions")] = "--prompt-path"
    else:
        _, output = invoke_legacy(prepared, "run", "start", "demo", "--limit", "1", "--yes")
        args = ["run", "resume", "demo", output[-1]["data"]["run_name"]]
    plan = preview_legacy(prepared, args)
    first, output = invoke_legacy(prepared, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert first.exit_code == 0
    _, receipt_path, manifest_path = legacy_paid_plan(workspace, plan)
    if kind == "resume":
        value = json.loads(manifest_path.read_text())
        value["approval"] = None
        value["approval_history"] = [json.loads(receipt_path.read_text())]
        value["request_id"] = None
        manifest_path.write_text(json.dumps(value))
    count = len(calls)
    converter().convert(workspace, apply=True)
    replay, output = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    data = output[-1]["data"]
    assert (data["run"] if kind == "one-shot" else data)["request_reused"] is True
    assert len(calls) == count
