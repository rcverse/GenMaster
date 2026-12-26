"""Full-log reconstruction stays independent of Jobs in normal operations."""

import json
import threading
from pathlib import Path

import pytest

from genmaster.io import atomic_write_yaml, read_yaml_file
from genmaster.providers.models import BatchLineResult, BatchState, BatchStatus, ProviderResponse
from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
from genmaster.runs.execute import execute_run
from genmaster.runs.export import write_export
from genmaster.runs.storage import RunStorage
from tests.runs.test_batch import _PreparingConnector
from tests.runs.test_export import _create_structured_run


def _sized_run(tmp_path: Path, size: int, *, concurrency: int = 1) -> Path:
    root = _create_structured_run(
        tmp_path,
        source_text="title,body\n" + "".join(f"Row {i},Body {i}\n" for i in range(size)),
    )
    config_file = RunStorage(root).recipe_config_file("summary")
    config = read_yaml_file(config_file)
    config["generation"]["concurrency"] = concurrency
    atomic_write_yaml(config_file, config)
    return root


def _count_builds(patch, root: Path):
    original = RunStorage._uncached_snapshot
    builds = []
    lock = threading.Lock()

    def reading(self):
        snapshot = original(self)
        if self.root == root:
            with lock:
                builds.append(len(snapshot.events))
        return snapshot

    patch.setattr(RunStorage, "_uncached_snapshot", reading)
    return builds


class _Connector:
    api_format = "gemini"

    def generate(self, prepared):
        return ProviderResponse(
            text=json.dumps({"summary": prepared.request.job_id, "label": "local"})
        )


class _CollectionConnector(_PreparingConnector):
    get_calls: int
    download_calls: int

    def __init__(self, size: int):
        super().__init__()
        self.size = size
        self.display_name = ""

    def get_batch(self, provider_name):
        self.get_calls += 1
        return BatchStatus(
            provider_name=provider_name,
            display_name=self.display_name,
            raw_state="JOB_STATE_SUCCEEDED",
            state=BatchState.SUCCEEDED,
            output_file_name="files/results",
        )

    def download_batch_results(self, status):
        self.download_calls += 1
        return "".join(
            json.dumps({
                "key": f"{i + 1:04d}",
                "text": json.dumps({"summary": f"{i + 1:04d}", "label": "local"}),
            }) + "\n"
            for i in range(self.size)
        ).encode()

    def parse_batch_result_line(self, line):
        record = json.loads(line)
        return BatchLineResult(key=record["key"], response=ProviderResponse(text=record["text"]))


def _assert_completed(root: Path, size: int, *, batch: bool = False) -> None:
    snapshot = RunStorage(root).snapshot()
    assert snapshot.run.job_counts == {"completed": size}
    assert [event.seq for event in snapshot.events] == list(range(1, len(snapshot.events) + 1))
    for job in snapshot.jobs:
        assert job.available_versions == 1
        assert job.selected_attempt == "attempt_001"
        evidence = snapshot.attempts[(job.job_id, "attempt_001")]
        assert evidence.parsed_output == {"summary": job.job_id, "label": "local"}
        assert evidence.report is not None and evidence.report["ok"]
        events = [
            event.event
            for event in snapshot.events
            if event.job_id == job.job_id and event.attempt_id == "attempt_001"
        ]
        if batch:
            assert events == [
                "batch_collection_bound",
                "attempt_allocated",
                "response_received",
                "finished",
                "batch_state_changed",
            ]
            assert evidence.prepared_seq is not None
            assert evidence.provider_key == job.job_id
        else:
            assert events == [
                "attempt_allocated", "prepared", "dispatched", "response_received", "finished"
            ]


def test_export_builds_do_not_grow_per_job(tmp_path, monkeypatch, record_property):
    counts = []
    for size in (2, 12):
        root = _sized_run(tmp_path / str(size), size)
        execute_run(root, _Connector())
        with monkeypatch.context() as patch:
            builds = _count_builds(patch, root)
            output = write_export(root, format="jsonl").path
        rows = [json.loads(line) for line in output.read_text().splitlines()]
        assert rows == [
            {"title": f"Row {i}", "Summary": f"{i + 1:04d}", "genmaster_status": "completed"}
            for i in range(size)
        ]
        counts.append(len(builds))
    record_property("snapshot_builds", counts)
    assert counts[0] >= 1, counts
    assert counts[1] == counts[0], counts


@pytest.mark.parametrize("concurrency", [1, 3])
def test_execution_builds_do_not_grow_per_job(
    tmp_path, monkeypatch, concurrency, record_property
):
    counts = []
    for size in (2, 12):
        root = _sized_run(tmp_path / str(size), size, concurrency=concurrency)
        events = []
        barrier = threading.Barrier(min(size, concurrency))

        class Connector(_Connector):
            def generate(self, prepared):
                if int(prepared.request.job_id) <= barrier.parties:
                    barrier.wait(timeout=10)
                return super().generate(prepared)

        with monkeypatch.context() as patch:
            builds = _count_builds(patch, root)
            processed = execute_run(root, Connector(), progress_callback=events.append)
        assert processed == [f"{i + 1:04d}" for i in range(size)]
        assert len([event for event in events if event.kind == "job_completed"]) == size
        _assert_completed(root, size)
        counts.append(len(builds))
    record_property("snapshot_builds", counts)
    assert counts[0] >= 1, counts
    assert counts[1] == counts[0], counts


@pytest.mark.parametrize("output", ["jsonl", "human"])
def test_cli_progress_builds_do_not_grow_per_job(tmp_path, monkeypatch, output, record_property):
    import shutil

    from typer.testing import CliRunner

    from genmaster.app import runs
    from genmaster.cli.app import app

    monkeypatch.setattr(runs, "verify_generation_preflight", lambda **kwargs: None)
    monkeypatch.setattr(runs, "_prepare_run_execution", lambda *a, **k: lambda name: _Connector())
    counts = []
    for size in (2, 12):
        root = _sized_run(tmp_path / str(size), size)
        workspace = tmp_path / str(size) / "genmaster"
        project = workspace / "projects" / root.parents[1].name
        project.parent.mkdir(parents=True)
        shutil.move(str(root.parents[1]), project)
        root = project / "runs" / root.name
        with monkeypatch.context() as patch:
            builds = _count_builds(patch, root)
            result = CliRunner().invoke(app, [
                "--workspace", str(workspace), "--output", output, "--no-input",
                "run", "resume", root.parents[1].name, root.name, "--yes",
            ], env={"TERM": "dumb"})
        assert result.exit_code == 0, result.stdout + result.stderr
        _assert_completed(root, size)
        if output == "jsonl":
            events = [json.loads(line) for line in result.stdout.splitlines()]
            finished = [e for e in events if e["event"] == "progress"
                        and e["data"]["kind"] == "job_completed"]
            assert len(finished) == size
            assert all(e["data"]["job_status"] == "completed" for e in finished)
        counts.append(len(builds))
    record_property("cli_progress_snapshot_builds", counts)
    assert counts[0] >= 1, counts
    assert counts[1] == counts[0], counts


def test_collection_upgrade_keeps_old_null_outcome_immutable(tmp_path, monkeypatch):
    from genmaster.providers.models import OutcomeKind, ProviderOutcome

    root = _sized_run(tmp_path, 2)
    connector = _CollectionConnector(2)
    submitted = submit_batch_run(root, connector)
    connector.display_name = submitted.manifest.display_name
    original = RunStorage.append

    def interrupted(self, event, **kwargs):
        if event == "finished":
            raise KeyboardInterrupt
        return original(self, event, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(RunStorage, "append", interrupted)
        with pytest.raises(KeyboardInterrupt):
            reconcile_batch_run(root, connector)
    before = RunStorage(root).snapshot().attempts[("0001", "attempt_001")]
    assert before.raw_response is not None and before.provider_outcome is None
    parse = connector.parse_batch_result_line

    def upgraded(line):
        result = parse(line)
        assert result.response is not None
        return BatchLineResult(key=result.key, response=ProviderResponse(
            text=result.response.text, outcome=ProviderOutcome(OutcomeKind.COMPLETED, "STOP"),
        ))

    monkeypatch.setattr(connector, "parse_batch_result_line", upgraded)
    result = reconcile_batch_run(root, connector)
    assert result is not None and result.state == "collection_failed"
    assert "immutable received evidence" in (result.last_error or "")
    after = RunStorage(root).snapshot().attempts[("0001", "attempt_001")]
    assert after.raw_response == before.raw_response and after.provider_outcome is None
    assert after.report is None and connector.create_calls == 1


def test_collection_passes_provider_outcome_to_finalization(tmp_path):
    from genmaster.providers.models import OutcomeKind, ProviderOutcome

    class Connector(_CollectionConnector):
        def parse_batch_result_line(self, line):
            result = super().parse_batch_result_line(line)
            assert result.response is not None
            return BatchLineResult(key=result.key, response=ProviderResponse(
                text=result.response.text,
                outcome=ProviderOutcome(OutcomeKind.INCOMPLETE, status="MAX_TOKENS"),
            ))

    root = _sized_run(tmp_path, 2)
    connector = Connector(2)
    submitted = submit_batch_run(root, connector)
    connector.display_name = submitted.manifest.display_name
    result = reconcile_batch_run(root, connector)
    assert result is not None and result.state == "collected"
    snapshot = RunStorage(root).snapshot()
    assert snapshot.run.job_counts == {"failed_validation": 2}
    assert all(job.selected_attempt is None for job in snapshot.jobs)
    for evidence in snapshot.attempts.values():
        assert evidence.provider_outcome is not None
        assert evidence.provider_outcome["status"] == "MAX_TOKENS"
    assert connector.create_calls == 1


def test_collection_builds_do_not_grow_per_job(tmp_path, monkeypatch, record_property):
    counts = []
    for size in (2, 12):
        root = _sized_run(tmp_path / str(size), size)

        connector = _CollectionConnector(size)
        submitted = submit_batch_run(root, connector)
        connector.display_name = submitted.manifest.display_name
        with monkeypatch.context() as patch:
            builds = _count_builds(patch, root)
            result = reconcile_batch_run(root, connector)
        assert result is not None and result.state == "collected"
        assert connector.create_calls == connector.get_calls == connector.download_calls == 1
        _assert_completed(root, size, batch=True)
        counts.append(len(builds))
    record_property("snapshot_builds", counts)
    assert counts[0] >= 1, counts
    assert counts[1] == counts[0], counts


def test_batch_preparation_builds_do_not_grow_per_job(
    tmp_path, monkeypatch, record_property
):
    counts = []
    for size in (2, 12):
        root = _sized_run(tmp_path / str(size), size)

        class Connector(_PreparingConnector):
            def prepare_batch(self, requests, *, jsonl_path, record_upload):
                snapshot = RunStorage(root).snapshot()
                events = [
                    event for event in snapshot.events
                    if event.event == "batch_request_prepared"
                ]
                assert [event.job_id for event in events] == [
                    f"{i + 1:04d}" for i in range(size)
                ]
                for event, prepared in zip(events, requests, strict=True):
                    request = prepared.request
                    assert event.key == request.job_id
                    assert event.data["recipe_name"] == snapshot.run.recipe_name
                    assert event.data["request_text"] == request.request_text
                    assert event.data["system_instruction"] == request.system_instruction
                    assert event.data["parameters"] == prepared.parameters
                    assert event.data["evidence"] == "prepared_request_intent"
                return super().prepare_batch(
                    requests, jsonl_path=jsonl_path, record_upload=record_upload
                )

        connector = Connector()
        with monkeypatch.context() as patch:
            builds = _count_builds(patch, root)
            submitted = submit_batch_run(root, connector)
        assert submitted.manifest.state == "submitted"
        assert connector.prepare_calls == connector.create_calls == 1
        snapshot = RunStorage(root).snapshot()
        assert [event.seq for event in snapshot.events] == list(
            range(1, len(snapshot.events) + 1)
        )
        assert len([
            event for event in snapshot.events if event.event == "batch_request_prepared"
        ]) == size
        counts.append(len(builds))
    record_property("snapshot_builds", counts)
    assert counts[0] >= 1, counts
    assert counts[1] == counts[0], counts


@pytest.mark.parametrize("changed_response", [False, True])
def test_collection_reentry_preserves_the_received_response(
    tmp_path, monkeypatch, changed_response
):
    class FencedConnector(_CollectionConnector):
        def parse_batch_result_line(self, line):
            result = super().parse_batch_result_line(line)
            if result.key != "0001" or result.response is None:
                return result
            return BatchLineResult(
                key=result.key,
                response=ProviderResponse(
                    text=f"```json\n{result.response.text}\n```",
                    outcome=result.response.outcome,
                ),
            )

    root = _sized_run(tmp_path, 2)
    connector = FencedConnector(2)
    submitted = submit_batch_run(root, connector)
    connector.display_name = submitted.manifest.display_name
    original = RunStorage.append

    def interrupt_terminal(self, event, **kwargs):
        if event == "finished" and kwargs.get("job_id") == "0001":
            raise KeyboardInterrupt
        return original(self, event, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(RunStorage, "append", interrupt_terminal)
        with pytest.raises(KeyboardInterrupt):
            reconcile_batch_run(root, connector)
    store = RunStorage(root)
    before = store.events_file.read_bytes()
    received = store.snapshot().attempts[("0001", "attempt_001")].raw_response
    if changed_response:
        results_file = store.batch_dir / "batch_results.jsonl"
        lines = [json.loads(line) for line in results_file.read_text().splitlines()]
        lines[0]["text"] = '{"summary":"changed","label":"local"}'
        results_file.write_text("".join(json.dumps(line) + "\n" for line in lines))
    result = reconcile_batch_run(root, connector)
    assert result is not None
    if changed_response:
        assert result.state == "collection_failed"
        assert "immutable received evidence" in (result.last_error or "")
    else:
        assert result.state == "collected"
        _assert_completed(root, 2, batch=True)
        extraction = store.snapshot().attempts[("0001", "attempt_001")].extraction
        assert extraction is not None
        assert extraction["step"] == "fenced"
    snapshot = store.snapshot()
    assert store.events_file.read_bytes().startswith(before)
    assert snapshot.attempts[("0001", "attempt_001")].raw_response == received
    assert snapshot.jobs[0].available_versions == 1
    assert len([
        event for event in snapshot.events
        if event.event == "response_received" and event.job_id == "0001"
    ]) == 1
    assert len([
        event for event in snapshot.events
        if event.event == "finished" and event.job_id == "0001"
    ]) <= 1
    assert connector.create_calls == connector.get_calls == connector.download_calls == 1


def test_failed_parallel_completion_reports_durable_state(tmp_path, monkeypatch):
    from genmaster.runs.execute import resume_run

    root = _sized_run(tmp_path, 2, concurrency=2)
    execute_run(root, _Connector())
    original = RunStorage.append

    def refused_completion(self, event, **kwargs):
        if (
            event == "finished"
            and kwargs.get("job_id") == "0001"
            and kwargs.get("attempt_id") == "attempt_002"
        ):
            raise OSError("terminal write failed")
        return original(self, event, **kwargs)

    monkeypatch.setattr(RunStorage, "append", refused_completion)
    events = []
    with pytest.raises(OSError, match="terminal write failed"):
        resume_run(
            root, _Connector(), job_ids=["0001", "0002"], rerun_resolved=True,
            progress_callback=events.append,
        )
    snapshot = RunStorage(root).snapshot()
    # Its response was saved, so the row is read from it and the event says the same.
    assert snapshot.jobs[0].status == "completed"
    assert snapshot.jobs[0].selected_attempt == "attempt_002"
    assert snapshot.jobs[1].status == "completed"
    assert any(event.job_id == "0001" and event.kind == "job_completed" for event in events)
    assert not any(event.job_id == "0001" and event.kind == "job_failed" for event in events)


def test_first_application_lookup_cost_tracks_runs_and_history(
    tmp_path, monkeypatch, record_property
):
    from genmaster.app import runs
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests.cli.test_phase8_confirmation import invoke, preview

    monkeypatch.setenv("GEMINI_API_KEY", "local-stub-only")
    monkeypatch.setattr(runs, "_prepare_run_execution", lambda *a, **k: lambda n: _Connector())
    measurements = {}
    original = RunStorage._uncached_snapshot
    for run_count in (1, 3):
        for size in (2, 12):
            workspace = tmp_path / f"{run_count}-{size}" / "workspace"
            root = _sized_run(workspace / "projects", size)
            roots = [root]
            for index in range(1, run_count):
                roots.append(create_run(RunCreateRequest(
                    root.parents[1], "summary", "production", f"history-{index}", None
                )))
            for existing in roots:
                execute_run(existing, _Connector())
            plan = preview(workspace, ["run", "start", "demo-project", "--limit", "1"])
            builds = []

            def reading(self):
                snapshot = original(self)
                if self.root in roots:
                    builds.append(len(snapshot.events))
                return snapshot

            with monkeypatch.context() as patch:
                patch.setattr(RunStorage, "_uncached_snapshot", reading)
                result, records = invoke(
                    workspace, "run", "apply", "--id", plan["plan_id"], "--yes"
                )
            assert result.exit_code == 0, result.stdout
            assert records[-1]["data"]["request_reused"] is False
            measurements[run_count, size] = (len(builds), sum(builds))
    record_property("lookup_builds_and_events", str(measurements))
    for run_count in (1, 3):
        small, large = measurements[run_count, 2], measurements[run_count, 12]
        assert large[0] == small[0]
        assert large[1] > small[1]
    assert measurements[3, 2][0] > measurements[1, 2][0]


def test_collection_ledger_work_is_bounded(tmp_path, monkeypatch, record_property):
    from genmaster.runs import batch
    from genmaster.runs.models import BatchManifest

    measurements = []
    original_dump = BatchManifest.model_dump
    original_copy = BatchManifest.model_copy
    original_collect = batch._collect_batch_run
    for size in (2, 12):
        root = _sized_run(tmp_path / str(size), size)
        connector = _CollectionConnector(size)
        submitted = submit_batch_run(root, connector)
        connector.display_name = submitted.manifest.display_name
        work = {
            "dumps": 0, "copies": 0, "request_visits": 0,
            "prefix_sorts": 0, "collected_comparisons": 0,
        }

        class ComparedIds(list):
            def __contains__(self, value):
                for item in self:
                    work["collected_comparisons"] += 1
                    if item == value:
                        return True
                return False

        def dump(self, **kwargs):
            work["dumps"] += 1
            work["request_visits"] += len(self.requests)
            values = original_dump(self, **kwargs)
            values["collected_job_ids"] = ComparedIds(values["collected_job_ids"])
            return values

        def copy(self, **kwargs):
            work["copies"] += 1
            work["request_visits"] += len(self.requests)
            return original_copy(self, **kwargs)

        class CollectedIds(list):
            def sort(self, **kwargs):
                work["prefix_sorts"] += 1
                return super().sort(**kwargs)

        def collect(run_root, paths, provider, manifest):
            manifest.collected_job_ids = CollectedIds(manifest.collected_job_ids)
            return original_collect(run_root, paths, provider, manifest)

        with monkeypatch.context() as patch:
            patch.setattr(BatchManifest, "model_dump", dump)
            patch.setattr(BatchManifest, "model_copy", copy)
            patch.setattr(batch, "_collect_batch_run", collect)
            result = reconcile_batch_run(root, connector)
        assert result is not None and result.state == "collected"
        assert result.collected_job_ids == [f"{i + 1:04d}" for i in range(size)]
        assert result.collection_attempt_ids == {
            f"{i + 1:04d}": "attempt_001" for i in range(size)
        }
        _assert_completed(root, size, batch=True)
        assert connector.create_calls == connector.get_calls == connector.download_calls == 1
        measurements.append(work)
    record_property("collection_ledger_work", measurements)
    assert measurements[1]["dumps"] == measurements[0]["dumps"], measurements
    assert measurements[1]["copies"] == measurements[0]["copies"] == 0, measurements
    assert [m["prefix_sorts"] for m in measurements] == [0, 0], measurements
    assert [m["collected_comparisons"] for m in measurements] == [0, 0], measurements
    assert measurements[1]["request_visits"] == 6 * measurements[0]["request_visits"], measurements


@pytest.mark.parametrize("checkpoint", [
    "batch_collection_bound", "attempt_allocated", "response_received", "finished",
    "job_collected", "batch_collected",
])
@pytest.mark.parametrize("after", [False, True])
def test_collection_interruption_preserves_binding_and_event_order(
    tmp_path, monkeypatch, checkpoint, after
):
    root = _sized_run(tmp_path, 3)
    connector = _CollectionConnector(3)
    submitted = submit_batch_run(root, connector)
    connector.display_name = submitted.manifest.display_name
    original_append = RunStorage.append
    interrupted = False

    def append(self, event, **kwargs):
        nonlocal interrupted
        target = (
            event == "batch_state_changed" and kwargs["data"].get("collected")
            if checkpoint == "job_collected"
            else event == "batch_state_changed" and kwargs["data"].get("state") == "collected"
            if checkpoint == "batch_collected"
            else event == checkpoint
        )
        target = target and (kwargs.get("job_id") == "0001" or checkpoint == "batch_collected")
        if target and not interrupted:
            interrupted = True
            if after:
                original_append(self, event, **kwargs)
            raise KeyboardInterrupt
        return original_append(self, event, **kwargs)

    with monkeypatch.context() as patch:
        patch.setattr(RunStorage, "append", append)
        with pytest.raises(KeyboardInterrupt):
            reconcile_batch_run(root, connector)
    store = RunStorage(root)
    before = store.events_file.read_bytes()
    batch = store.snapshot().batch
    assert batch is not None and batch.state in {"collecting", "collected"}
    result = reconcile_batch_run(root, connector)
    assert result is not None and result.state == "collected"
    assert result.collected_job_ids == ["0001", "0002", "0003"]
    assert store.events_file.read_bytes().startswith(before)
    _assert_completed(root, 3, batch=True)
    events = store.snapshot().events
    final = next(e.seq for e in events if e.event == "batch_state_changed"
                 and e.data.get("state") == "collected")
    for job_id in result.collected_job_ids:
        ordered = [e.seq for e in events if e.job_id == job_id and (
            e.event in {
                "batch_collection_bound", "attempt_allocated", "response_received", "finished"
            }
            or e.data.get("collected")
        )]
        assert len(ordered) == 5 and ordered == sorted(ordered)
        assert ordered[-1] < final
    assert connector.create_calls == connector.get_calls == connector.download_calls == 1
