"""Maintenance refuses real current applications before and after publication."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from genmaster.runs.service import RunCreateRequest
from genmaster.runs.storage import RunStorage
from tests.cli.test_legacy_conversion import converter
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.cli.test_phase97_batch_conversion import _legacy_submit
from tests.cli.test_phase97_conversion import _partial_run
from tests.e2e.test_phase8_processes import wait_until
from tests.legacy_runtime import create_legacy_run, invoke_legacy, preview_legacy
from tests.legacy_runtime import prepared as prepared


@pytest.mark.parametrize("operation", ["start", "resume"])
def test_current_applying_process_blocks_conversion_and_keeps_consumption(
    prepared, tmp_path, operation
):
    workspace, _, _, _, _ = prepared
    if operation == "resume":
        result, records = invoke(workspace, "run", "start", "demo", "--limit", "1", "--yes")
        assert result.exit_code == 0
        arguments = ["run", "resume", "demo", records[-1]["data"]["run_name"]]
    else:
        arguments = ["run", "start", "demo", "--limit", "1"]
    saved = preview(workspace, arguments)
    ready, release, calls = [tmp_path / name for name in ("ready", "release", "calls")]
    worker = tmp_path / "current_worker.py"
    worker.write_text("""
import os
import time
from pathlib import Path
from genmaster.app import plans, runs
from genmaster.cli.app import app
from genmaster.providers.models import ProviderResponse
class Connector:
    api_format = "gemini"
    def generate(self, prepared):
        with Path(os.environ["TEST_CALLS"]).open("a") as handle:
            handle.write("generated\\n")
        return ProviderResponse(text="done")
runs._prepare_run_execution = lambda *a, **k: lambda name: Connector()
consume = plans.consume
def paused(*args, **kwargs):
    Path(os.environ["TEST_READY"]).write_text("locks held")
    deadline = time.monotonic() + 15
    while not Path(os.environ["TEST_RELEASE"]).exists():
        if time.monotonic() > deadline:
            raise RuntimeError("test did not release application")
        time.sleep(.02)
    return consume(*args, **kwargs)
plans.consume = paused
app()
""")
    environment = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONPATH": str(Path(__file__).resolve().parents[2] / "src"),
        "TERM": "dumb",
        "GEMINI_API_KEY": "local-stub-only",
        "TEST_CALLS": str(calls),
        "TEST_READY": str(ready),
        "TEST_RELEASE": str(release),
    }
    process = subprocess.Popen(
        [
            sys.executable,
            str(worker),
            "--workspace",
            str(workspace),
            "--output",
            "jsonl",
            "run",
            "apply",
            "--id",
            saved["plan_id"],
            "--yes",
        ],
        env=environment,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        wait_until(ready.exists)
        before = {str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()}
        for apply in (False, True):
            with pytest.raises(ValueError, match="lock"):
                converter().convert(workspace, apply=apply)
            assert before == {
                str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()
            }
    finally:
        release.write_text("continue")
        output, errors = process.communicate(timeout=10)
    assert process.returncode == 0, errors[-1000:] + output[-1000:]
    assert calls.read_text().splitlines() == ["generated"]

    converter().convert(workspace, apply=True)
    replay, records = invoke(workspace, "run", "apply", "--id", saved["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert records[-1]["data"]["request_reused"] is True
    assert calls.read_text().splitlines() == ["generated"]


def test_reviewed_converter_death_after_retirement_is_identified_on_repeat(
    prepared, monkeypatch
):
    from genmaster.app import runs

    workspace, _, _, _, calls = prepared
    first, records = invoke_legacy(prepared, "run", "start", "demo", "--limit", "1", "--yes")
    assert first.exit_code == 0, first.stdout
    root = Path(records[-1]["data"]["run_path"])
    saved = preview_legacy(prepared, ["run", "resume", "demo", root.name])
    plan = Path(saved["plan_path"])
    original_plan = plan.read_bytes()
    repo = Path(__file__).resolve().parents[2]
    reviewed = subprocess.check_output(
        ["git", "show", "3090206:scripts/storage_conversion.py"], cwd=repo, text=True
    )
    worker = """
import json, os, sys, types
from pathlib import Path
import scripts.storage_conversion as current
from scripts.legacy_conversion import convert
values = json.load(sys.stdin)
reviewed = types.ModuleType('reviewed_storage')
reviewed.__file__ = str(Path(values['repo']) / 'scripts/storage_conversion.py')
exec(compile(values['source'], reviewed.__file__, 'exec'), reviewed.__dict__)
current.apply_storage_conversion = reviewed.apply_storage_conversion
unlink = Path.unlink
def retired(path, *args, **kwargs):
    result = unlink(path, *args, **kwargs)
    if path == Path(values['root']) / 'run_manifest.json':
        os._exit(77)
    return result
Path.unlink = retired
convert(Path(values['workspace']), apply=True)
"""
    crashed = subprocess.run(
        [sys.executable, "-c", worker],
        input=json.dumps({"workspace": str(workspace), "root": str(root),
                          "repo": str(repo), "source": reviewed}),
        env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"),
             "PYTHONPATH": str(repo / "src") + os.pathsep + str(repo), "TERM": "dumb"},
        capture_output=True, text=True, check=False,
    )
    assert crashed.returncode == 77, crashed.stderr
    assert (root / "run.json").is_file()
    assert not (root / "run_manifest.json").exists()
    assert plan.read_bytes() == original_plan
    backup = workspace / "legacy-9.7" / plan.relative_to(workspace)
    assert backup.read_bytes() == original_plan
    before = {str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()}
    for apply in (False, True):
        with pytest.raises(ValueError, match="Interrupted.*binding") as refused:
            converter().convert(workspace, apply=apply)
        for path in (root, root / "legacy", plan):
            assert str(path) in str(refused.value)
        assert before == {
            str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()
        }
    monkeypatch.setattr(
        runs, "_prepare_run_execution", lambda *a, **k: pytest.fail("provider setup")
    )
    applied, _ = invoke(workspace, "run", "apply", "--id", saved["plan_id"], "--yes")
    assert applied.exit_code == 1
    assert "preview again" in applied.stdout
    assert "removed resume arguments" in applied.stdout
    assert len(calls) == 1


@pytest.mark.parametrize("operation", ["accept", "skip", "collect"])
def test_conversion_refuses_actual_operator_and_collection_processes(prepared, tmp_path, operation):
    workspace, project, _, _, _ = prepared
    if operation == "collect":
        root = create_legacy_run(
            RunCreateRequest(project, "summary", "production", "collection-owner", None)
        )
        _legacy_submit(root)
        arguments = ["run", "batch-collect", "demo", root.name]
        boundary = "batch_collection_bound"
    else:
        _, root = _partial_run(prepared)
        arguments = ["run", operation, "demo", root.name, "0001"]
        if operation == "accept":
            arguments += ["attempt_001"]
        arguments += ["--reason", "process decision"]
        boundary = "accepted" if operation == "accept" else "skipped"
    converter().convert(workspace, apply=True)
    ready, release, counts = [tmp_path / name for name in ("ready", "release", "counts")]
    repo = Path(__file__).resolve().parents[2]
    worker = """
import json, os, time
from pathlib import Path
from genmaster.app import runs
from genmaster.cli.app import app
from genmaster.providers import registry
from genmaster.runs.storage import RunStorage
from tests.cli.test_phase97_batch_conversion import PaidConnector
root = Path(os.environ['TEST_ROOT'])
connector = PaidConnector()
batch = RunStorage(root).snapshot().batch
if batch:
    connector.display_name = batch.display_name
runs._prepare_run_execution = lambda *a, **k: lambda name: connector
runs.build_provider_connector = lambda *a, **k: connector
def unexpected_adapter(*args, **kwargs):
    raise AssertionError('only the local connector is allowed in this worker')
registry.build_provider_connector = unexpected_adapter
append = RunStorage.append
def paused(self, event, **kwargs):
    if event == os.environ['TEST_BOUNDARY']:
        Path(os.environ['TEST_READY']).write_text('mutation holds run lock')
        deadline = time.monotonic() + 15
        while not Path(os.environ['TEST_RELEASE']).exists():
            if time.monotonic() > deadline:
                raise RuntimeError('test did not release mutation')
            time.sleep(.02)
    return append(self, event, **kwargs)
RunStorage.append = paused
try:
    app()
finally:
    Path(os.environ['TEST_COUNTS']).write_text(json.dumps({
        'create': connector.create_calls, 'prepare': connector.prepare_calls,
        'get': connector.get_calls, 'download': connector.download_calls}))
"""
    environment = {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "PYTHONPATH": str(repo / "src") + os.pathsep + str(repo), "TERM": "dumb",
        "GEMINI_API_KEY": "local-stub-only", "TEST_ROOT": str(root),
        "TEST_READY": str(ready), "TEST_RELEASE": str(release), "TEST_COUNTS": str(counts),
        "TEST_BOUNDARY": boundary,
    }
    process = subprocess.Popen(
        [sys.executable, "-c", worker, "--workspace", str(workspace),
         "--output", "jsonl", *arguments],
        env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
        stderr=subprocess.PIPE, text=True,
    )
    try:
        wait_until(ready.exists)
        before = {str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()}
        for apply in (False, True):
            with pytest.raises(ValueError, match="lock"):
                converter().convert(workspace, apply=apply)
            assert before == {
                str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()
            }
    finally:
        release.write_text("continue")
        output, errors = process.communicate(timeout=10)
    assert process.returncode == 0, errors[-1000:] + output[-1000:]
    assert json.loads(output.splitlines()[-1])["event"] == "result"
    observed = json.loads(counts.read_text())
    assert observed["create"] == observed["prepare"] == 0
    snapshot = RunStorage(root).snapshot()
    if operation == "collect":
        assert observed["get"] == observed["download"] == 1
        assert snapshot.batch is not None and snapshot.batch.state == "collected"
    else:
        assert observed["get"] == observed["download"] == 0
        assert any(event.event == boundary and event.data["reason"] == "process decision"
                   for event in snapshot.events)


@pytest.mark.parametrize("boundary", ["publication", "plan_append"])
def test_current_converter_process_death_is_refusal_or_complete_repeat(
    prepared, monkeypatch, boundary
):
    from genmaster.app import runs

    workspace, _, _, _, calls = prepared
    creation, root = _partial_run(prepared)
    resume = preview_legacy(prepared, ["run", "resume", "demo", root.name])
    plan = Path(resume["plan_path"])
    repo = Path(__file__).resolve().parents[2]
    worker = """
import json, os, sys
from pathlib import Path
from scripts.legacy_conversion import convert
values = json.load(sys.stdin)
root, plan = Path(values['root']), Path(values['plan'])
if values['boundary'] == 'publication':
    replace = os.replace
    def before_marker(source, target):
        if Path(target) == root / 'run.json':
            os._exit(77)
        return replace(source, target)
    os.replace = before_marker
else:
    fsync = os.fsync
    identity = plan.stat()
    def after_binding(fd):
        result = fsync(fd)
        written = os.fstat(fd)
        if (written.st_ino, written.st_dev) == (identity.st_ino, identity.st_dev):
            os._exit(77)
        return result
    os.fsync = after_binding
convert(Path(values['workspace']), apply=True)
"""
    crashed = subprocess.run(
        [sys.executable, "-c", worker],
        input=json.dumps({"workspace": str(workspace), "root": str(root),
                          "plan": str(plan), "boundary": boundary}),
        env={"PATH": os.environ.get("PATH", "/usr/bin:/bin"), "TERM": "dumb",
             "PYTHONPATH": str(repo / "src") + os.pathsep + str(repo)},
        capture_output=True, text=True, check=False,
    )
    assert crashed.returncode == 77, crashed.stderr
    assert (root / "legacy/run_manifest.json").is_file()
    before = {str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()}
    for apply in (False, True):
        if boundary == "publication":
            with pytest.raises(ValueError, match="Interrupted") as refused:
                converter().convert(workspace, apply=apply)
            assert str(root) in str(refused.value)
        else:
            assert converter().convert(workspace, apply=apply) == []
        assert before == {
            str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()
        }
    monkeypatch.setattr(
        runs, "_prepare_run_execution", lambda *a, **k: pytest.fail("provider setup")
    )
    replay, records = invoke(workspace, "run", "apply", "--id", creation["plan_id"])
    assert replay.exit_code == (1 if boundary == "publication" else 0), replay.stdout
    if boundary == "plan_append":
        assert records[-1]["data"]["request_reused"] is True
        assert json.loads(plan.read_text().splitlines()[-1])["event"] == "storage_converted"
        unapproved, _ = invoke(workspace, "run", "apply", "--id", resume["plan_id"])
        assert unapproved.exit_code == 1
    assert len(calls) == 1
