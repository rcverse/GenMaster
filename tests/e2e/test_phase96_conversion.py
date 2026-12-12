"""Conversion refuses real pre-9.6 applications before they publish a run."""

import io
import json
import os
import subprocess
import sys
import tarfile
from pathlib import Path

import pytest

from genmaster.app import runs
from genmaster.runs.storage import read_run_record
from tests.cli.test_legacy_conversion import converter
from tests.cli.test_phase8_confirmation import invoke
from tests.e2e.test_phase8_processes import wait_until
from tests.legacy_runtime import archived_source
from tests.legacy_runtime import prepared as prepared

LEGACY_BASE = "8038f5a"


@pytest.fixture
def legacy_cli(prepared, tmp_path):
    workspace, _, _, _, _ = prepared
    checkout = tmp_path / "legacy-code"
    archive = archived_source(LEGACY_BASE)
    with tarfile.open(fileobj=io.BytesIO(archive)) as source:
        source.extractall(checkout, filter="data")
    ready, release, calls = [tmp_path / name for name in ("ready", "release", "legacy-calls")]
    worker = tmp_path / "legacy_worker.py"
    worker.write_text(
        """import os
import time
from pathlib import Path
from genmaster.app import confirmations, runs, samples
from genmaster.cli.app import app
from genmaster.providers.models import ProviderResponse

class LocalConnector:
    api_format = "gemini"
    def generate(self, request):
        with Path(os.environ["LEGACY_CALLS"]).open("a") as file:
            file.write("generated\\n")
        return ProviderResponse(text="done")

runs._prepare_run_execution = lambda *a, **k: lambda name: LocalConnector()
samples._prepare_run_execution = runs._prepare_run_execution
original = confirmations.write_receipt

def paused_receipt(*args, **kwargs):
    if os.environ.get("LEGACY_PAUSE") == "1":
        Path(os.environ["LEGACY_READY"]).write_text("locked")
    deadline = time.monotonic() + 15
    while (os.environ.get("LEGACY_PAUSE") == "1"
           and not Path(os.environ["LEGACY_RELEASE"]).exists()):
        if time.monotonic() > deadline:
            raise RuntimeError("legacy test was not released")
        time.sleep(.02)
    return original(*args, **kwargs)

confirmations.write_receipt = paused_receipt
app()
"""
    )
    env = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONPATH": str(checkout / "src"),
        "TERM": "dumb",
        "GEMINI_API_KEY": "local-stub-only",
        "LEGACY_READY": str(ready),
        "LEGACY_RELEASE": str(release),
        "LEGACY_CALLS": str(calls),
    }
    command = [sys.executable, str(worker), "--workspace", str(workspace), "--output", "jsonl"]

    def invoke_legacy(*args):
        result = subprocess.run(
            [*command, *args], env=env, capture_output=True, text=True, check=True
        )
        return [json.loads(line) for line in result.stdout.splitlines()]

    return invoke_legacy, command, env, ready, release, calls


@pytest.mark.parametrize("kind", ["start", "sample"])
def test_conversion_refuses_legacy_application_before_receipt_or_run(
    prepared, monkeypatch, legacy_cli, kind
):
    workspace, _, _, _, _ = prepared
    invoke_legacy, command, env, ready, release, calls = legacy_cli
    args = ["run", "start", "demo", "--limit", "1"]
    if kind == "sample":
        created, _ = invoke(workspace, "sample-set", "create", "demo", "trial", "--rows", "1")
        assert created.exit_code == 0
        args = ["sample", "run", "demo", "--sample-set", "trial", "--recipe", "summary"]
    preview = subprocess.run(
        [*command, *args, "--dry-run"], env=env, capture_output=True, text=True, check=True
    )
    plan_id = json.loads(preview.stdout.splitlines()[0])["data"]["plan_id"]
    process = subprocess.Popen(
        [*command, "run", "apply", "--id", plan_id, "--yes"],
        env={**env, "LEGACY_PAUSE": "1"},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        wait_until(ready.exists)
        assert not list(workspace.glob("projects/*/runs/*/run_manifest.json"))
        assert not list((workspace / ".confirmations").glob("*.json"))
        before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
        for apply in (False, True):
            with pytest.raises(ValueError, match="lock"):
                converter().convert(workspace, apply=apply)
            assert before == {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    finally:
        release.write_text("continue")
        output, errors = process.communicate(timeout=10)
    assert process.returncode == 0, errors[-500:] + output[-500:]
    assert calls.read_text().splitlines() == ["generated"]
    converter().convert(workspace, apply=True)
    monkeypatch.setattr(
        runs, "_prepare_run_execution", lambda *a, **k: pytest.fail("provider setup")
    )
    replay, records = invoke(workspace, "run", "apply", "--id", plan_id)
    assert replay.exit_code == 0, replay.stdout
    assert records[-1]["data"]["request_reused"] is True
    assert calls.read_text().splitlines() == ["generated"]


@pytest.mark.parametrize("same_intent", [False, True])
def test_token_collision_does_not_assign_unrelated_caller_run(
    prepared, legacy_cli, monkeypatch, same_intent
):
    workspace, _, _, _, calls = prepared
    legacy, _, _, _, _, _ = legacy_cli
    saved = legacy("run", "start", "demo", "--limit", "1", "--dry-run")[0]["data"]
    token = saved["confirmation_token"]
    unrelated = legacy(
        "run",
        "start",
        "demo",
        "--limit",
        "1" if same_intent else "2",
        "--request-id",
        token,
        "--yes",
    )[-1]["data"]
    path = Path(unrelated["run_path"]) / "run_manifest.json"
    assert json.loads(path.read_text())["approval"]["token"] is None
    converter().convert(workspace, apply=True)
    assert read_run_record(path.parent)["plan_id"] is None
    monkeypatch.setattr(runs, "utc_timestamp", lambda: "after-conversion")
    applied, records = invoke(workspace, "run", "apply", "--id", saved["plan_id"], "--yes")
    assert applied.exit_code == 1, applied.stdout
    assert "changed" in applied.stdout
    assert records[-1]["event"] == "error"
    assert len(calls) == 0


def creation_args(kind, source, prompt):
    if kind == "start":
        return ["run", "start", "demo", "--limit", "1", "--request-id", "original-key"]
    return [
        "run",
        "one-shot",
        "--data",
        str(source),
        "--recipe-name",
        "summary",
        "--prompt-mode",
        "customized",
        "--prompt-path",
        str(prompt),
        "--field",
        "title",
        "--request-id",
        "original-key",
    ]


@pytest.mark.parametrize("kind", ["start", "one-shot"])
def test_consumed_legacy_reuse_has_backup_without_replacing_creation(prepared, legacy_cli, kind):
    workspace, _, source, prompt, _ = prepared
    legacy, _, _, _, _, calls = legacy_cli
    args = creation_args(kind, source, prompt)
    first = legacy(*args, "--yes")[-1]["data"]
    original = first["run"] if kind == "one-shot" else first
    saved = legacy(*args, "--dry-run")[0]["data"]
    legacy("run", "apply", "--id", saved["plan_id"], "--yes")
    path = Path(original["run_path"]) / "run_manifest.json"
    before = json.loads(path.read_text())
    assert before["approval"]["token"] is None
    assert before["approval_history"] == []
    converter().convert(workspace, apply=True)
    converted = read_run_record(path.parent)
    plan = workspace / "plans" / f"{saved['plan_id']}.jsonl"
    plan.write_text(plan.read_text().splitlines()[0] + "\n")
    count = calls.read_text()
    replay, records = invoke(workspace, "run", "apply", "--id", saved["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    result = records[-1]["data"]
    assert (result["run"] if kind == "one-shot" else result)["request_reused"] is True
    assert calls.read_text() == count
    assert converted["approval"]["plan_id"] is None
    assert converted["approval"]["approved_at"] == before["approval"]["approved_at"]
    assert converted["approval_history"][-1]["plan_id"] == saved["plan_id"]
    assert read_run_record(path.parent) == converted


@pytest.mark.parametrize("kind", ["start", "one-shot"])
def test_unused_converted_reuse_refuses_changed_contract_and_preserves_creation(
    prepared, legacy_cli, kind
):
    workspace, _, source, prompt, _ = prepared
    legacy, _, _, _, _, calls = legacy_cli
    args = creation_args(kind, source, prompt)
    first = legacy(*args, "--yes")[-1]["data"]
    original = first["run"] if kind == "one-shot" else first
    saved = legacy(*args, "--dry-run")[0]["data"]
    converter().convert(workspace, apply=True)
    path = Path(original["run_path"]) / "run_manifest.json"
    before = read_run_record(path.parent)
    count = calls.read_text()
    applied, records = invoke(workspace, "run", "apply", "--id", saved["plan_id"], "--yes")
    assert applied.exit_code == 1, applied.stdout
    # Unapplied flat one-shot previews stop at S8's request-shape boundary;
    # project starts still reach the historical creation-intent check.
    expected = "preview again" if kind == "one-shot" else "different creation intent"
    assert expected in applied.stdout
    assert records[-1]["event"] == "error"
    after = read_run_record(path.parent)
    assert after == before
    assert calls.read_text() == count


@pytest.mark.parametrize("relative", [".genmaster.lock", "projects/demo/.genmaster.lock"])
def test_conversion_refuses_creation_lock_before_run_exists(prepared, legacy_cli, relative):
    import fcntl

    workspace, _, _, _, _ = prepared
    legacy, _, _, _, _, _ = legacy_cli
    legacy("run", "start", "demo", "--dry-run")
    path = workspace / relative
    with path.open("a+") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
        with pytest.raises(ValueError, match="lock"):
            converter().convert(workspace, apply=True)
        assert before == {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
