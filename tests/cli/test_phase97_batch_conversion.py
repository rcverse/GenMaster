"""Known paid batches remain collectible after storage conversion."""

import inspect
import json
from pathlib import Path

import pytest

from genmaster.providers.models import BatchLineResult, BatchState, BatchStatus, ProviderResponse
from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
from genmaster.runs.service import RunCreateRequest, create_run
from genmaster.runs.storage import RunStorage
from tests.cli.test_legacy_conversion import converter
from tests.legacy_runtime import archived_call, create_legacy_run
from tests.legacy_runtime import prepared as prepared
from tests.runs.test_batch import _PreparingConnector


class PaidConnector(_PreparingConnector):
    def submit_batch(self, preparation, *, display_name):
        self.display_name = display_name
        return super().submit_batch(preparation, display_name=display_name)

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
        return b'{"key":"0001","response":"Alpha"}\n{"key":"0002","response":"Beta"}\n'

    def parse_batch_result_line(self, line):
        raw = json.loads(line)
        return BatchLineResult(key=raw["key"], response=ProviderResponse(text=raw["response"]))



def _legacy_submit(root):
    code = """import json, sys
from pathlib import Path
from genmaster.runs.batch import submit_batch_run
""" + inspect.getsource(_PreparingConnector) + """
values = json.load(sys.stdin)
connector = _PreparingConnector()
manifest = submit_batch_run(Path(values['root']), connector).manifest
json.dump({'manifest': manifest.model_dump(mode='json'),
           'create_calls': connector.create_calls,
           'prepare_calls': connector.prepare_calls}, sys.stdout)
"""
    return archived_call(code, {'root': str(root)})

def test_converted_known_paid_batch_collects_without_another_create(prepared):
    workspace, project, _, _, _ = prepared
    root = create_legacy_run(
        RunCreateRequest(project, "summary", "production", "paid", None, execution_mode="batch")
    )
    connector = PaidConnector()
    prior = _legacy_submit(root)
    before = prior["manifest"]
    connector.display_name = before["display_name"]
    converter().convert(workspace, apply=True)
    store = RunStorage(root)
    batch = store.snapshot().batch
    assert batch is not None
    assert batch.provider_name == before["provider_name"]
    assert batch.submission_id == before["submission_id"]
    collected = reconcile_batch_run(root, connector)
    assert collected is not None
    assert collected.state == "collected"
    assert prior["create_calls"] == 1
    assert connector.create_calls == 0
    assert prior["prepare_calls"] == 1
    assert connector.prepare_calls == 0
    assert [job.status for job in store.snapshot().jobs] == ["completed", "completed"]
    assert not (root / "jobs").exists()
    assert not (root / "batch/batch_manifest.json").exists()


def test_converted_partial_collection_keeps_mapping_and_finishes_saved_response(prepared):
    from genmaster.io import atomic_write_json, read_json_file

    workspace, project, _, _, _ = prepared
    root = create_legacy_run(
        RunCreateRequest(project, "summary", "production", "partial-paid", None)
    )
    connector = PaidConnector()
    prior = _legacy_submit(root)
    manifest_path = root / "batch/batch_manifest.json"
    manifest = read_json_file(manifest_path)
    connector.display_name = manifest["display_name"]
    manifest.update(state="collection_failed", collection_attempt_ids={"0001": "attempt_001"})
    atomic_write_json(manifest_path, manifest)
    attempt = root / "jobs/0001/attempts/attempt_001"
    attempt.mkdir(parents=True)
    (attempt / "raw_response.txt").write_text("Alpha")
    (root / "batch/batch_results.jsonl").write_bytes(connector.download_batch_results(None))
    connector.download_calls = 0
    converter().convert(workspace, apply=True)
    store = RunStorage(root)
    assert store.snapshot().attempts[("0001", "attempt_001")].report is None
    result = reconcile_batch_run(root, connector)
    assert result is not None
    assert result.state == "collected"
    assert result.collection_attempt_ids["0001"] == "attempt_001"
    assert prior["create_calls"] == 1
    assert connector.create_calls == 0
    assert connector.download_calls == 0
    assert connector.get_calls == 0
    assert prior["prepare_calls"] == 1
    assert connector.prepare_calls == 0
    assert [job.status for job in store.snapshot().jobs] == ["completed", "completed"]
    assert not (root / "jobs").exists()
    assert not (root / "batch/batch_manifest.json").exists()


def test_fresh_log_batch_has_durable_identity_before_create(prepared):
    workspace, project, _, _, _ = prepared
    root = create_run(RunCreateRequest(project, "summary", "production", "fresh", None))
    converter().convert(workspace, apply=True)
    store = RunStorage(root)

    class Connector(PaidConnector):
        def submit_batch(self, preparation, *, display_name):
            snapshot = store.snapshot()
            assert snapshot.batch is not None
            assert snapshot.batch.state == "submitting"
            assert snapshot.batch.submission_id
            assert snapshot.batch.display_name == display_name
            return super().submit_batch(preparation, display_name=display_name)

    connector = Connector()
    submit_batch_run(root, connector)
    collected = reconcile_batch_run(root, connector)
    assert collected is not None
    assert collected.state == "collected"
    assert connector.create_calls == 1


def _archived_collect(root, *, interrupted):
    code = """import json, sys
from pathlib import Path
from genmaster.runs import batch
from genmaster.providers.models import BatchStatus, BatchState, BatchLineResult, ProviderResponse
""" + inspect.getsource(_PreparingConnector) + """
values = json.load(sys.stdin)
root = Path(values['root'])
class Collector(_PreparingConnector):
    def get_batch(self, provider_name):
        from genmaster.project.paths import read_json_file
        display = read_json_file(root / 'batch/batch_manifest.json')['display_name']
        return BatchStatus(provider_name, display, 'JOB_STATE_SUCCEEDED',
                           BatchState.SUCCEEDED, 'files/results')
    def download_batch_results(self, status):
        return b'{"key":"0001","response":"Alpha"}\\n{"key":"0002","response":"Beta"}\\n'
    def parse_batch_result_line(self, line):
        raw = json.loads(line)
        return BatchLineResult(key=raw['key'], response=ProviderResponse(text=raw['response']))
if values['interrupted']:
    def interrupted(*args, **kwargs):
        raise RuntimeError('stop after request artifacts')
    batch.finalize_attempt = interrupted
try:
    result = batch.reconcile_batch_run(root, Collector())
except RuntimeError as error:
    assert str(error) == 'stop after request artifacts'
json.dump({'requests': {str(path.relative_to(root)): json.loads(path.read_text())
                       for path in root.glob('jobs/*/attempts/*/request_payload.json')}},
          sys.stdout)
"""
    return archived_call(code, {"root": str(root), "interrupted": interrupted})["requests"]


@pytest.mark.parametrize("interrupted", [False, True])
def test_converted_batch_keeps_actual_archived_collection_request_evidence(prepared, interrupted):
    from genmaster.io import atomic_write_yaml, read_yaml_file

    workspace, project, _, _, _ = prepared
    attachment = project / "input-image.png"
    attachment.write_bytes(b"\x89PNG\r\nlocal fixture")
    (project / "inputs/source.csv").write_text(f"title,attachment\nAlpha,{attachment}\nBeta,\n")
    config = project / "recipes/summary/recipe.yaml"
    raw = read_yaml_file(config)
    raw["input"]["attachment_path_fields"] = ["attachment"]
    atomic_write_yaml(config, raw)
    root = create_legacy_run(
        RunCreateRequest(project, "summary", "production", "recorded-preparation", None)
    )
    _legacy_submit(root)
    requests = _archived_collect(root, interrupted=interrupted)
    assert requests
    original_bytes = {name: (root / name).read_bytes() for name in requests}
    converter().convert(workspace, apply=True)
    store = RunStorage(root)
    snapshot = store.snapshot()
    for filename, original in requests.items():
        parts = Path(filename).parts
        job_id, attempt_id = parts[1], parts[3]
        evidence = snapshot.attempts[(job_id, attempt_id)]
        assert evidence.prepared_seq is not None
        assert evidence.request is not None
        assert original["extra_body"] == {}
        assert original["attachment_hash_scope"] == "preparation_time"
        if job_id == "0001":
            assert original["file_parts"][0]["source_path"] == str(attachment)
            assert original["file_parts"][0]["sha256"]
            assert "resolution" not in original["file_parts"][0]
        for key, value in original.items():
            if key != "source_row_data":  # Frozen row reference replaces the redundant copy.
                assert evidence.request.get(key) == value, key
        assert "source_row_data" not in evidence.request
        assert (root / "legacy" / filename).read_bytes() == original_bytes[filename]
        prepared = next(event for event in snapshot.events if event.seq == evidence.prepared_seq)
        assert prepared.event == "batch_request_prepared"
        assert prepared.data == evidence.request
    if interrupted:
        connector = PaidConnector()
        collected = reconcile_batch_run(root, connector)
        assert collected is not None and collected.state == "collected"
        assert connector.create_calls == connector.prepare_calls == connector.download_calls == 0
        collected_batch = store.snapshot().batch
        assert collected_batch is not None
        assert collected_batch.collection_attempt_ids["0001"] == "attempt_001"


def test_batch_conversion_refuses_conflicting_surviving_request_intent(prepared):
    workspace, project, _, _, _ = prepared
    root = create_legacy_run(
        RunCreateRequest(project, "summary", "production", "conflicting-preparation", None)
    )
    _legacy_submit(root)
    requests = _archived_collect(root, interrupted=True)
    filename, request = next(iter(requests.items()))
    request["request_text"] = "conflicting paid request evidence"
    (root / filename).write_text(json.dumps(request))
    before = {str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()}
    for apply in (False, True):
        with pytest.raises(ValueError, match="Batch collection request differs.*request_text"):
            converter().convert(workspace, apply=apply)
        assert before == {
            str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()
        }
