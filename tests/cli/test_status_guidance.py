"""Human status names the owning operation without contacting a provider."""

import json

import pytest
from typer.testing import CliRunner

from genmaster.app import runs
from genmaster.cli.app import app
from genmaster.runs.locking import run_mutation_lock
from genmaster.runs.storage import RunStorage
from tests.app.test_runs import _create_batch_submitted_run, _FakeBatchConnector


@pytest.mark.parametrize("state", ["submitted", "prepared", "collection_failed"])
def test_status_explains_local_observation_and_owning_command(tmp_path, monkeypatch, state):
    root = _create_batch_submitted_run(tmp_path, _FakeBatchConnector())
    if state != "submitted":
        with run_mutation_lock(root):
            RunStorage(root).append("batch_state_changed", data={"state": state})
    before = (root / "events.jsonl").read_bytes()
    monkeypatch.setattr(runs, "build_provider_connector", lambda *args, **kwargs:
                        pytest.fail("status constructed a provider"))
    arguments = ["--workspace", str(tmp_path / "genmaster"), "run", "status", "demo", root.name]
    human = CliRunner().invoke(app, arguments)
    assert human.exit_code == 0, human.stdout
    assert "Status does not poll the provider" in human.stdout
    command = (f"genmaster run resume demo {root.name} --dry-run" if state == "prepared"
               else f"genmaster run batch-collect demo {root.name}")
    assert command in " ".join(human.stdout.split())
    protocol = CliRunner().invoke(app, ["--output", "jsonl", *arguments])
    assert protocol.exit_code == 0, protocol.stdout
    record = json.loads(protocol.stdout)
    assert record["event"] == "result"
    assert record["data"]["reconciliation"]["reconciled"] is False
    assert record["data"]["reconciliation"]["manifest"]["state"] == state
    assert (root / "events.jsonl").read_bytes() == before
