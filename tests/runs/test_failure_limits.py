"""S0a: retry coordination and invocation-scoped failure draining."""

import threading
from pathlib import Path

import pytest

from genmaster.errors import ProviderPermanentError, ProviderTransientError
from genmaster.project.paths import atomic_write_yaml, read_yaml_file
from genmaster.project.service import RecipeUpsertRequest
from genmaster.providers.models import ProviderResponse
from genmaster.runs.execute import execute_run
from genmaster.runs.service import RunCreateRequest, create_run
from genmaster.runs.stopping import StopController, stopping_scope
from genmaster.runs.storage import RunPaths
from tests._projects import create_project_with_recipe
from tests.runs.storage_support import attempt, snapshot


def make_run(tmp_path: Path, *, rows=200, concurrency=1, structured=False) -> Path:
    source = tmp_path / "source.csv"
    source.write_text("text\n" + "".join(f"ROW-{n}\n" for n in range(rows)))
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Summarize.")
    schema = tmp_path / "schema.json"
    schema.write_text('{"type":"object"}')
    project = tmp_path / "project"
    create_project_with_recipe(
        project_root=project, project_name="project", source_csv=source,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary", prompt_mode="default", prompt_paths=[prompt],
            selected_fields=["text"], concurrency=concurrency, retry_count=3,
            structured_output=structured, schema_path=schema if structured else None,
        ),
    )
    return create_run(RunCreateRequest(
        project_root=project, recipe_name="summary", run_type="production",
        run_name="test", sample_set_name=None,
    ))


class Reject:
    api_format = "gemini"

    def __init__(self):
        self.calls = 0

    def generate(self, prepared):
        self.calls += 1
        raise ProviderPermanentError("bad setting")


def test_serial_failure_limit_leaves_190_rows_pending_and_records_reason(tmp_path):
    root = make_run(tmp_path)
    connector = Reject()
    events = []
    assert len(execute_run(root, connector, progress_callback=events.append)) == 10
    state = snapshot(root)
    assert connector.calls == 10
    assert state.run.job_counts["pending"] == 190
    assert state.run.execution_stop == {
        "kill_switch_fired": True, "consecutive_failures": 10, "latest_error": "bad setting",
    }
    from genmaster.app.runs import _production_result
    from genmaster.app.samples import _sample_run_item
    assert _production_result(root, processed_job_ids=[]).execution_stop == state.run.execution_stop
    assert _sample_run_item(root).execution_stop == state.run.execution_stop
    assert any(e.kind == "failure_limit_reached" for e in events)
    # A resume is an independent execution, with a fresh counter.
    execute_run(root, connector, job_ids=["0011"])
    assert connector.calls == 11
    assert snapshot(root).run.execution_stop is None


def test_success_resets_streak_and_validation_failures_count(tmp_path):
    root = make_run(tmp_path, rows=25, structured=True)

    class Answers:
        api_format = "gemini"
        calls = 0

        def generate(self, prepared):
            self.calls += 1
            return ProviderResponse(text="{}" if self.calls == 9 else "invalid")

    connector = Answers()
    execute_run(root, connector)
    assert connector.calls == 19  # 8 failures, one success, then 10 failures
    assert snapshot(root).run.job_counts["pending"] == 6


def test_parallel_failure_limit_latches_and_inflight_success_finishes(tmp_path):
    root = make_run(tmp_path, concurrency=3)
    hold = threading.Event()
    release = threading.Event()
    starts = []
    finished = []

    class Parallel:
        api_format = "gemini"
        def generate(self, prepared):
            if "ROW-0\n" in prepared.request.request_text:
                hold.set()
                assert release.wait(10)
                return ProviderResponse(text="ok")
            assert hold.wait(10)
            raise ProviderPermanentError("bad setting")

    def progress(event):
        if event.kind == "job_started":
            starts.append(event.job_id)
        if event.kind == "job_failed":
            finished.append(event.job_id)
        if event.kind == "failure_limit_reached":
            assert len(finished) == 10
            release.set()
        if release.is_set() and event.kind == "job_started":
            pytest.fail("row started after failure trigger")

    execute_run(root, Parallel(), progress_callback=progress)
    assert len(starts) <= 12
    assert snapshot(root).run.job_counts["completed"] == 1
    stop_result = snapshot(root).run.execution_stop
    assert stop_result is not None
    assert stop_result["kill_switch_fired"] is True


def test_retry_budget_mixed_causes_records_failed_tries_on_success(tmp_path, monkeypatch):
    from genmaster.errors import ProviderRetryableResponseError
    from genmaster.runs import execute

    root = make_run(tmp_path, rows=1)
    waits = []
    monkeypatch.setattr(
        execute, "_wait_before_call", lambda stop, delay=0: waits.append(delay) or True
    )

    class Mixed:
        api_format = "gemini"
        calls = 0

        def generate(self, prepared):
            self.calls += 1
            if self.calls == 1:
                raise ProviderTransientError("connect")
            if self.calls == 2:
                raise ProviderRetryableResponseError("busy", status_code=429, retry_after=120)
            if self.calls == 3:
                raise ProviderRetryableResponseError("overload", status_code=503, retry_after=1)
            return ProviderResponse(text="ok")

    connector = Mixed()
    execute_run(root, connector)
    evidence = attempt(root, "0001", "attempt_001")
    assert connector.calls == 4
    assert waits == [0, 1, 120, 4]
    assert [d["retry"]["status_code"] for d in evidence.dispatches[1:]] == [None, 429, 503]
    assert [d["retry"]["delay_seconds"] for d in evidence.dispatches[1:]] == [1, 120, 4]
    assert snapshot(root).run.job_counts["completed"] == 1


@pytest.mark.parametrize("budget", [0, 3])
def test_http_exhaustion_no_final_wait(tmp_path, monkeypatch, budget):
    from genmaster.errors import ProviderRetryableResponseError
    from genmaster.runs import execute

    root = make_run(tmp_path, rows=1)
    path = RunPaths.for_root(root).config_file
    config = read_yaml_file(path)
    config["generation"]["retry_count"] = budget
    atomic_write_yaml(path, config)
    waits = []
    monkeypatch.setattr(
        execute, "_wait_before_call", lambda stop, delay=0: waits.append(delay) or True
    )

    class Busy:
        api_format = "gemini"
        calls = 0

        def generate(self, prepared):
            self.calls += 1
            raise ProviderRetryableResponseError("busy", status_code=429, retry_after=None)

    connector = Busy()
    execute_run(root, connector)
    assert connector.calls == budget + 1
    assert waits == ([0] if budget == 0 else [0, 1, 2, 4])
    assert snapshot(root).run.job_counts["failed_request"] == 1
    evidence = attempt(root, "0001", "attempt_001")
    assert len(evidence.dispatches) == budget + 1
    assert evidence.report is not None
    assert evidence.report["operational_error"]["dispatch_certainty"] == "response_received"


@pytest.mark.parametrize("budget", [0, 3])
def test_exhausted_429_cools_down_the_next_row(tmp_path, monkeypatch, budget):
    from types import SimpleNamespace

    from genmaster.errors import ProviderRetryableResponseError
    from genmaster.runs import stopping

    root = make_run(tmp_path, rows=2)
    path = RunPaths.for_root(root).config_file
    config = read_yaml_file(path)
    config["generation"]["retry_count"] = budget
    atomic_write_yaml(path, config)
    clock = [10.0]
    calls = []

    def sleep(seconds):
        clock[0] += seconds

    monkeypatch.setattr(stopping, "time", SimpleNamespace(
        monotonic=lambda: clock[0], sleep=sleep,
    ))

    class BusyFirstRow:
        api_format = "gemini"

        def generate(self, prepared):
            calls.append((prepared.request.job_id, clock[0]))
            if prepared.request.job_id == "0001":
                raise ProviderRetryableResponseError("busy", status_code=429, retry_after=120)
            return ProviderResponse(text="ok")

    execute_run(root, BusyFirstRow())

    assert [job_id for job_id, _ in calls] == ["0001"] * (budget + 1) + ["0002"]
    assert calls[-1][1] - calls[-2][1] >= 120
    assert snapshot(root).run.job_counts == {"failed_request": 1, "completed": 1}


def test_cooldown_gates_all_calls_and_manual_stop_interrupts_wait(monkeypatch):
    from genmaster.runs import stopping

    clock = [10.0]
    waits = []
    monkeypatch.setattr(stopping.time, "monotonic", lambda: clock[0])

    def sleep(seconds):
        waits.append(seconds)
        clock[0] += seconds

    monkeypatch.setattr(stopping.time, "sleep", sleep)
    controller = StopController()
    controller.pause_calls(120)
    assert controller.wait_before_call()
    assert clock[0] == pytest.approx(130)
    assert waits
    controller.pause_calls(120)
    monkeypatch.setattr(stopping.time, "sleep", lambda seconds: controller.drain())
    assert not controller.wait_before_call()
    assert clock[0] == pytest.approx(130)


def test_manual_stop_during_backoff_prevents_another_dispatch(tmp_path, monkeypatch):
    from genmaster.runs import execute

    root = make_run(tmp_path, rows=1)
    class Connect:
        api_format = "gemini"
        calls = 0

        def generate(self, prepared):
            self.calls += 1
            raise ProviderTransientError("connect")

    connector = Connect()
    with stopping_scope() as stop:
        def wait(controller, delay=0):
            if delay:
                stop.drain()
            return not stop.draining
        monkeypatch.setattr(execute, "_wait_before_call", wait)
        execute_run(root, connector)
    assert connector.calls == 1
    assert len(attempt(root, "0001", "attempt_001").dispatches) == 1


def test_failure_streak_spans_unknown_rows_and_recipe_groups(tmp_path):
    from tests.runs.test_execute import _create_multi_recipe_run

    root = _create_multi_recipe_run(
        tmp_path,
        recipe_cells=["missing"] * 6 + ["detailed"] * 4 + [""] * 20,
        detailed_concurrency=1,
    )
    connector = Reject()
    execute_run(root, connector)
    assert connector.calls == 4
    assert snapshot(root).run.job_counts == {"failed_request": 10, "pending": 20}


def test_row_data_failures_stop_without_contacting_connector(tmp_path):
    root = make_run(tmp_path, rows=30)
    path = RunPaths.for_root(root).config_file
    config = read_yaml_file(path)
    config["input"]["attachment_path_fields"] = ["text"]  # relative paths fail each row
    atomic_write_yaml(path, config)
    connector = Reject()
    execute_run(root, connector)
    assert connector.calls == 0
    assert snapshot(root).run.job_counts == {"failed_request": 10, "pending": 20}


def test_shared_cooldown_holds_fresh_and_retry_workers_without_cancelling_inflight(monkeypatch):
    from types import SimpleNamespace

    from genmaster.runs import stopping

    clock = [10.0]
    waiting = threading.Barrier(3)
    release = threading.Event()
    entered = []
    controller = StopController()

    def sleep(seconds):
        waiting.wait(timeout=10)
        assert release.wait(10)

    monkeypatch.setattr(stopping, "time", SimpleNamespace(
        monotonic=lambda: clock[0], sleep=sleep,
    ))
    controller.pause_calls(120)

    def worker(kind, delay):
        if controller.wait_before_call(delay):
            entered.append(kind)

    fresh = threading.Thread(target=worker, args=("fresh", 0))
    retry = threading.Thread(target=worker, args=("retry", 4))
    fresh.start()
    retry.start()
    waiting.wait(timeout=10)
    assert entered == []
    # An already-sent call may finish; the cooldown never sets the drain latch.
    assert not controller.draining
    clock[0] = 130
    release.set()
    fresh.join(timeout=10)
    retry.join(timeout=10)
    assert sorted(entered) == ["fresh", "retry"]
