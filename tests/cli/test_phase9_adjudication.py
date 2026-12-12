"""External-review counterexamples through the real CLI, without provider contact."""

import json
from dataclasses import replace
from pathlib import Path

import pytest
from typer.testing import CliRunner

from genmaster.app import plans, runs
from genmaster.cli.app import app
from genmaster.runs.service import RunCreateRequest, create_run
from tests.cli import test_phase8_confirmation
from tests.cli._run_storage import (
    append_legacy_uncertain_batch,
    set_parameter_contract_version,
)
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.cli.test_phase9_saved_plans import one_shot_args

prepared = test_phase8_confirmation.prepared


def files(root):
    return {str(path): path.read_bytes() for path in root.rglob("*") if path.is_file()}


@pytest.mark.parametrize("output", ["human", "jsonl"])
@pytest.mark.parametrize("job", [False, True])
def test_stale_legacy_batch_inspection_names_its_legacy_state(
    prepared, monkeypatch, output, job
):
    workspace, project, _, _, calls = prepared
    root = create_run(RunCreateRequest(project, "summary", "production", "historical", None))
    set_parameter_contract_version(root, 1)
    append_legacy_uncertain_batch(root, recovery_match_count=2)
    monkeypatch.setattr(
        runs, "build_provider_connector", lambda *a, **k: pytest.fail("provider setup")
    )
    before = files(workspace)
    result = CliRunner().invoke(
        app,
        [
            "--workspace",
            str(workspace),
            "--output",
            output,
            "run",
            "inspect",
            "demo",
            root.name,
            *(["--job", "0001"] if job else []),
        ],
    )
    assert result.exit_code == 0, result.stdout
    if output == "jsonl":
        inspection = json.loads(result.stdout.splitlines()[-1])["data"]["inspection"]
        assert inspection["dispatch_contract_current"] is False
        assert inspection["provider_owned"] is True
        steps = " ".join(inspection["next_steps"])
    else:
        steps = " ".join(result.stdout.split())
    assert "pre-release GenMaster" in steps
    assert "legacy" in steps
    assert "--adopt-batch" not in steps
    assert "batch-collect demo historical" not in steps
    assert "--abandon-batch" not in steps
    assert "--authorize-respend" not in steps
    assert "--yes" not in steps
    assert files(workspace) == before
    assert calls == []


@pytest.mark.parametrize("kind", ["empty_resume", "keyed_start", "keyed_one_shot"])
def test_unused_noop_saved_apply_requires_approval_before_receipt_or_history(
    prepared, monkeypatch, kind
):
    workspace, project, source, prompt, calls = prepared
    args = ["run", "start", "demo"]
    if kind == "keyed_one_shot":
        args = one_shot_args(source, prompt)
    if kind == "empty_resume":
        first, records = invoke(workspace, *args, "--yes")
        assert first.exit_code == 0
        args = ["run", "resume", "demo", records[-1]["data"]["run_name"]]
    saved = preview(workspace, args)
    if kind != "empty_resume":
        planned, _ = plans.load_application(workspace, saved["plan_id"])
        planned = replace(planned, approval=None)
        if kind == "keyed_one_shot":
            assert isinstance(planned, runs.WrapperRunPlan)
            runs._execute_one_shot(planned)
        else:
            assert isinstance(planned, runs.ProductionRunPlan)
            runs._execute_run_start(planned)
    count = len(calls)
    monkeypatch.setattr(
        runs, "_prepare_run_execution", lambda *a, **k: pytest.fail("provider setup")
    )
    before = files(workspace)
    refused, records = invoke(workspace, "run", "apply", "--id", saved["plan_id"])
    assert refused.exit_code == 1, refused.stdout
    assert records[-1]["event"] == "error"
    assert "--yes" in refused.stdout
    assert files(workspace) == before
    assert not list((workspace / ".confirmations").glob("*.json"))
    assert len(calls) == count
    approved, records = invoke(workspace, "run", "apply", "--id", saved["plan_id"], "--yes")
    assert approved.exit_code == 0, approved.stdout
    assert len(calls) == count
    receipt = Path(saved["plan_path"])
    assert json.loads(receipt.read_text().splitlines()[1])["event"] == "applied"
    replay, records = invoke(workspace, "run", "apply", "--id", saved["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert len(calls) == count
