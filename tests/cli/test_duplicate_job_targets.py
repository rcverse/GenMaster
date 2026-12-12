"""Repeated targets buy one Attempt per Job, including under parallel recipes."""

import threading

import pytest

from genmaster.app import runs
from genmaster.io import atomic_write_yaml, read_yaml_file
from genmaster.project.paths import ProjectPaths
from genmaster.providers.models import ProviderResponse
from genmaster.runs.execute import execute_run
from genmaster.runs.service import RunCreateRequest, create_run
from genmaster.runs.storage import RunStorage
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.cli.test_phase8_confirmation import prepared as prepared


def _pending_run(prepared):
    _, project, _, _, _ = prepared
    recipe_file = ProjectPaths.for_root(project).recipe_config_file("summary")
    config = read_yaml_file(recipe_file)
    config["generation"]["concurrency"] = 2
    atomic_write_yaml(recipe_file, config)
    return create_run(RunCreateRequest(project, "summary", "production", "duplicates", None))


def _ordered_duplicate_connector(root, monkeypatch, calls):
    """Force a second worker to allocate while the first is inside the provider."""
    invoking_thread = threading.current_thread()
    entered = threading.Event()
    second_allocated = threading.Event()
    lock = threading.Lock()
    allocations = 0
    append = RunStorage.append

    def allocating(self, event, **kwargs):
        nonlocal allocations
        ordinal = 0
        if self.root == root and event == "attempt_allocated":
            with lock:
                allocations += 1
                ordinal = allocations
            if ordinal == 2:
                assert entered.wait(timeout=5), "first worker never entered the provider"
        result = append(self, event, **kwargs)
        if ordinal == 2:
            second_allocated.set()
        return result

    monkeypatch.setattr(RunStorage, "append", allocating)

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            calls.append(prepared)
            if threading.current_thread() is not invoking_thread:
                entered.set()
                assert second_allocated.wait(timeout=5), "second allocation never arrived"
            return ProviderResponse(text="done")

    return Connector()


def _assert_one_attempt(root):
    snapshot = RunStorage(root).snapshot()
    assert snapshot.run.job_counts == {"completed": 1, "pending": 1}
    assert snapshot.jobs[0].available_versions == 1
    assert snapshot.jobs[0].selected_attempt == "attempt_001"
    assert snapshot.attempts[("0001", "attempt_001")].report == {
        "ok": True, "structured_output": False
    }
    assert [event.seq for event in snapshot.events] == list(range(1, len(snapshot.events) + 1))
    assert len([event for event in snapshot.events if event.event == "attempt_allocated"]) == 1
    assert len([event for event in snapshot.events if event.event == "dispatched"]) == 1


@pytest.mark.parametrize("route", ["saved", "direct"])
def test_repeated_cli_target_previews_and_executes_once(prepared, monkeypatch, route):
    workspace, _, _, _, calls = prepared
    root = _pending_run(prepared)
    connector = _ordered_duplicate_connector(root, monkeypatch, calls)
    monkeypatch.setattr(runs, "_prepare_run_execution", lambda *a, **k: lambda n: connector)
    args = ["run", "resume", "demo", root.name, "--job", "0001", "--job", "0001"]
    if route == "saved":
        before = RunStorage(root).events_file.read_bytes()
        plan = preview(workspace, args)
        assert plan["target_job_ids"] == ["0001"]
        assert calls == []
        assert RunStorage(root).events_file.read_bytes() == before
        result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    else:
        result, records = invoke(workspace, *args, "--yes")
    assert result.exit_code == 0, result.stdout
    assert len(calls) == 1
    assert records[-1]["data"]["processed_job_ids"] == ["0001"]
    _assert_one_attempt(root)
    status, _ = invoke(workspace, "run", "status", "demo", root.name)
    assert status.exit_code == 0, status.stdout
    if route == "saved":
        before = RunStorage(root).events_file.read_bytes()
        replay, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
        assert replay.exit_code == 0, replay.stdout
        assert records[-1]["data"]["request_reused"] is True
        assert len(calls) == 1
        assert RunStorage(root).events_file.read_bytes() == before


def test_repeated_targets_are_unique_before_limit(prepared):
    workspace, _, _, _, calls = prepared
    root = _pending_run(prepared)
    plan = preview(workspace, [
        "run", "resume", "demo", root.name,
        "--job", "0002", "--job", "0002", "--job", "0001", "--limit", "2",
    ])
    assert plan["target_job_ids"] == ["0002", "0001"]
    assert calls == []


def test_locked_execution_does_not_schedule_a_job_twice(prepared, monkeypatch):
    _, _, _, _, calls = prepared
    root = _pending_run(prepared)
    connector = _ordered_duplicate_connector(root, monkeypatch, calls)
    processed = execute_run(root, connector, job_ids=["0001", "0001"])
    assert len(calls) == 1
    assert processed == ["0001"]
    _assert_one_attempt(root)
