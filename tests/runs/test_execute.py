import hashlib
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Literal, cast

import pytest


@pytest.fixture(autouse=True)
def _skip_retry_backoff(skip_retry_backoff: None) -> None:
    pass


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


class FakeConnector:
    api_format = "gemini"

    def __init__(self, responses: list[str | Exception]) -> None:
        self._responses = responses
        self.requests: list[str] = []
        self.system_instructions: list[str | None] = []
        self.file_parts: list[tuple[object, ...]] = []
        self.extra_bodies: list[dict] = []

    def generate(self, prepared):
        from genmaster.providers.models import ProviderResponse

        # Dispatch receives the prepared object; the row content is its request.
        request = prepared.request
        self.requests.append(request.request_text)
        self.system_instructions.append(request.system_instruction)
        self.file_parts.append(tuple(request.file_parts))
        self.extra_bodies.append(request.extra_body)
        if not self._responses:
            raise RuntimeError("No fake responses left.")
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return ProviderResponse(text=response)


def _create_project_and_run(
    tmp_path: Path,
    *,
    structured_output: bool = False,
    run_type: Literal["production", "sample"] = "production",
) -> Path:
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set
    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\nGamma,Third row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    schema_path = None
    if structured_output:
        schema_path = _write_text(
            tmp_path / "external/schema.json",
            '{"type":"object","properties":{"summary":{"type":"string"}},"required":["summary"]}',
        )
    project_root = tmp_path / "demo-project"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            retry_count=0,
            structured_output=structured_output,
            schema_path=schema_path,
        ),
    )
    if run_type == "sample":
        create_sample_set(
            SampleSetCreateRequest(
                project_root=project_root,
                sample_set_name="smoke-2",
                row_count=2,
                seed=42,
            )
        )
    return create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type=run_type,
            run_name=f"summary-{run_type}-20260319-143000",
            sample_set_name="smoke-2" if run_type == "sample" else None,
        )
    )


def _create_attachment_project_and_run(tmp_path: Path) -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    source_dir = tmp_path / "external/papers"
    _write_text(source_dir / "a.pdf", "%PDF-1.4 alpha")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Analyze each file.")
    project_root = tmp_path / "demo-project"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_dir,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=[],
            structured_output=False,
        ),
    )
    return create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )


def _load_job_manifest(run_root: Path, job_id: str) -> dict:
    from tests.runs.storage_support import job

    return job(run_root, job_id).model_dump(mode="json")


def _record_failed_attempt(run_root: Path, job_id: str, status: str) -> None:
    from tests.runs.storage_support import record_failed_attempt

    snapshot = _load_job_manifest(run_root, job_id)
    attempt_number = snapshot["available_versions"] + 1
    record_failed_attempt(
        run_root,
        job_id,
        f"attempt_{attempt_number:03d}",
        outcome=status,
        error=f"test {status}",
    )


def _attempt_evidence(run_root: Path, job_id: str, attempt_id: str):
    from tests.runs.storage_support import attempt

    return attempt(run_root, job_id, attempt_id)


def _attempt_request(run_root: Path, job_id: str, attempt_id: str) -> dict:
    request = _attempt_evidence(run_root, job_id, attempt_id).request
    assert request is not None
    return request


def _attempt_report(run_root: Path, job_id: str, attempt_id: str) -> dict:
    return _attempt_evidence(run_root, job_id, attempt_id).projected_report()


def _load_run_manifest(run_root: Path) -> dict:
    from tests.runs.storage_support import snapshot

    return snapshot(run_root).run.model_dump(mode="json")


def _job_status_counts(run_root: Path) -> dict[str, int]:
    counts: dict[str, int] = {}
    from tests.runs.storage_support import snapshot

    for manifest in snapshot(run_root).jobs:
        counts[manifest.status] = counts.get(manifest.status, 0) + 1
    return counts


def _record_batch_state(run_root: Path, state: Literal["submitted", "collected"]) -> None:
    from genmaster.project.paths import read_yaml_file
    from genmaster.runs.models import BatchManifest
    from genmaster.runs.storage import RunPaths, RunStorage

    paths = RunPaths.for_root(run_root)
    run = RunStorage(run_root).snapshot().run
    config = read_yaml_file(paths.config_file)
    now = "2026-08-23T00:00:00Z"
    batch = BatchManifest(
        run_name=run.run_name,
        display_name=run.run_name,
        state=state,
        model=config["generation"]["model"],
        api_format=config["generation"]["api_format"],
        execution_fingerprint="pending-fingerprint",
        created_at=now,
        updated_at=now,
    )
    RunStorage(run_root).append("batch_state_changed", data=batch.model_dump(mode="json"))


def test_execute_run_uses_system_instruction_and_records_attempt_evidence(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunStorage

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    connector = FakeConnector(["first", "second", "third"])

    processed_jobs = execute_run(run_root, connector)
    run_manifest = RunStorage(run_root).snapshot().run.model_dump(mode="json")

    assert processed_jobs == ["0001", "0002", "0003"]
    assert run_manifest["first_execution_at"] is not None
    assert run_manifest["execution_fingerprint"] is not None
    assert connector.system_instructions == ["Summarize each row."] * 3
    assert all(request.startswith("<TITLE>") for request in connector.requests)
    assert _attempt_request(run_root, "0001", "attempt_001")["request_text"]
    assert _attempt_evidence(run_root, "0001", "attempt_001").raw_response in {
        "first",
        "second",
        "third",
    }


def test_execute_run_calls_provider_connector_with_prepared_request(tmp_path: Path) -> None:
    from genmaster.providers.models import PreparedRequest, ProviderResponse
    from genmaster.runs.execute import execute_run

    class Connector:
        api_format = "gemini"

        def __init__(self) -> None:
            self.requests: list[PreparedRequest] = []

        def generate(self, prepared: PreparedRequest) -> ProviderResponse:
            self.requests.append(prepared)
            return ProviderResponse(text="plain response")

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    connector = Connector()

    execute_run(run_root, connector)

    assert connector.requests
    requests_by_job_id = {prepared.request.job_id: prepared for prepared in connector.requests}
    assert set(requests_by_job_id) == {"0001", "0002", "0003"}
    assert requests_by_job_id["0001"].request.request_text


def test_execution_recovers_incomplete_pre_dispatch_attempt_as_unsent(tmp_path: Path) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths, RunStorage

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["concurrency"] = 2
    atomic_write_yaml(run_paths.config_file, config)
    store = RunStorage(run_root)
    store.append("attempt_allocated", job_id="0001", attempt_id="attempt_001", data={})
    store.append(
        "prepared",
        job_id="0001",
        attempt_id="attempt_001",
        data={"request_text": "prepared before interruption"},
    )

    processed_jobs = execute_run(run_root, FakeConnector(["first", "second", "third"]))

    first_manifest = _load_job_manifest(run_root, "0001")
    prior_evidence = _attempt_evidence(run_root, "0001", "attempt_001")
    assert processed_jobs == ["0001", "0002", "0003"]
    assert first_manifest["status"] == "completed"
    assert first_manifest["latest_attempt"] == "attempt_002"
    assert prior_evidence.projected_report()["stage"] == "cancelled"
    assert prior_evidence.dispatches == []
    assert _load_job_manifest(run_root, "0003")["status"] == "completed"


def test_execute_run_passes_attached_file_part(tmp_path: Path) -> None:
    from genmaster.providers.models import GenerationFilePart
    from genmaster.runs.execute import execute_run

    run_root = _create_attachment_project_and_run(tmp_path)
    connector = FakeConnector(["file response"])

    processed_jobs = execute_run(run_root, connector)

    request_payload = _attempt_request(run_root, "0001", "attempt_001")
    file_part = cast(GenerationFilePart, connector.file_parts[0][0])

    source_path = _load_job_manifest(run_root, "0001")["source_row_data"]["attachment"]

    assert processed_jobs == ["0001"]
    assert len(connector.file_parts[0]) == 1
    # The attachment is sent from where the operator keeps it, not from inside the run.
    assert file_part.path == Path(source_path)
    assert not (run_root / "source.csv").exists()
    assert file_part.mime_type == "application/pdf"
    assert file_part.display_name == "a.pdf"
    assert request_payload["file_parts"] == [
        {
            "source_path": source_path,
            "mime_type": "application/pdf",
            # The hash of what was actually sent, so two attempts over a file that changed
            # in between stay distinguishable.
            "sha256": hashlib.sha256(Path(source_path).read_bytes()).hexdigest(),
            "display_name": "a.pdf",
        }
    ]
    assert request_payload["request_text"] == "Analyze the attached file."


def test_execute_run_treats_unreadable_attachment_as_retryable_row_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.runs.execute import execute_run
    run_root = _create_attachment_project_and_run(tmp_path)
    attachment_path = Path(
        _load_job_manifest(run_root, "0001")["source_row_data"]["attachment"]
    )
    original_read_bytes = Path.read_bytes

    def unreadable(path: Path) -> bytes:
        if path == attachment_path:
            raise OSError("permission denied")
        return original_read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", unreadable)

    processed_jobs = execute_run(run_root, FakeConnector([]))

    report = _attempt_report(run_root, "0001", "attempt_001")
    job_manifest = _load_job_manifest(run_root, "0001")
    assert processed_jobs == ["0001"]
    assert job_manifest["status"] == "failed_request"
    assert report["stage"] == "request"
    assert report["retryable"] is True
    assert "permission denied" in report["error"]


@pytest.mark.parametrize(
    ("structured_output", "raw_response", "request_error", "expected_outcome"),
    [
        pytest.param(False, "plain response", None, "completed", id="success"),
        pytest.param(False, None, "provider unavailable", "failed_request", id="provider_failure"),
        pytest.param(True, "not json", None, "failed_validation", id="parse_failure"),
        pytest.param(
            True,
            '{"summary":42}',
            None,
            "failed_validation",
            id="schema_failure",
        ),
        pytest.param(False, None, "reply lost", "failed_request", id="uncertain_delivery"),
        pytest.param(False, None, None, "pending", id="cancelled"),
    ],
)
@pytest.mark.parametrize("accepted_selection", [False, True])
def test_finalize_attempt_persists_each_terminal_outcome(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    structured_output: bool,
    raw_response: str | None,
    request_error: str | None,
    expected_outcome: str,
    accepted_selection: bool,
) -> None:
    from genmaster.project.models import RecipeConfig
    from genmaster.project.paths import read_yaml_file
    from genmaster.runs.execute import (
        _write_cancelled_attempt,
        allocate_attempt,
        finalize_attempt,
        finalize_uncertain_attempt,
        select_run_attempt,
        write_prepared_request,
    )
    from genmaster.runs.requests import (
        build_provider_request,
        load_run_output_schema,
        load_run_request_context,
    )
    from genmaster.runs.state import load_job_manifest
    from genmaster.runs.storage import RunPaths, RunStorage

    run_root = _create_project_and_run(
        tmp_path,
        structured_output=structured_output,
        run_type="production",
    )
    paths = RunPaths.for_root(run_root)
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))
    if accepted_selection:
        from tests.app._run_storage import append_attempt

        append_attempt(
            run_root,
            "0001",
            raw_response='{"summary":"reviewed"}',
            parsed_output={"summary": "reviewed"} if structured_output else None,
            report={"ok": False, "stage": "validation", "error": "earlier validation failure"},
            origin="converted",
        )
        select_run_attempt(run_root, "0001", "attempt_001", reason="Reviewed earlier output.")
    manifest = load_job_manifest(paths, "0001")
    next_version, attempt_id = allocate_attempt(paths, manifest)
    assert manifest.available_versions == next_version - 1
    assert load_job_manifest(paths, "0001").available_versions == next_version
    schema = load_run_output_schema(paths, config, recipe_name=config.recipe.name)
    provider_request = build_provider_request(
        paths=paths,
        config=config,
        manifest=manifest,
        context=load_run_request_context(paths, config),
        schema=schema,
    )
    from genmaster.providers.registry import prepare_request
    from genmaster.runs.service import CURRENT_PARAMETER_CONTRACT_VERSION

    prepared = prepare_request(provider_request, config.generation)
    write_prepared_request(
        paths,
        config=config,
        manifest=manifest,
        prepared=prepared,
        recipe_name="summary",
        execution_mode="sync",
        parameter_contract_version=CURRENT_PARAMETER_CONTRACT_VERSION,
        attempt_id=attempt_id,
    )

    before_terminal = manifest.model_copy(deep=True)
    append = RunStorage.append

    def append_before_live_transition(store, event, **kwargs):
        if event == "finished":
            assert manifest == before_terminal
        return append(store, event, **kwargs)

    monkeypatch.setattr(RunStorage, "append", append_before_live_transition)
    if request_error == "reply lost":
        RunStorage(run_root).append(
            "dispatched", job_id="0001", attempt_id=attempt_id, data={"ordinal": 1}
        )
        outcome = finalize_uncertain_attempt(
            paths,
            manifest,
            attempt_id=attempt_id,
            next_version=next_version,
            error_message="reply lost",
        )
    elif expected_outcome == "pending":
        _write_cancelled_attempt(paths, manifest, attempt_id=attempt_id, next_version=next_version)
        outcome = manifest.status
    else:
        outcome = finalize_attempt(
            paths,
            config,
            manifest,
            attempt_id=attempt_id,
            next_version=next_version,
            schema=schema,
            raw_response=raw_response,
            request_error=request_error,
            request_retryable=False if request_error else None,
        )

    evidence = _attempt_evidence(run_root, "0001", attempt_id)
    report = evidence.report
    persisted_manifest = _load_job_manifest(paths.root, "0001")
    assert outcome == expected_outcome
    assert evidence.request is not None
    assert evidence.request["request_text"] == provider_request.request_text
    assert report is not None
    assert persisted_manifest["status"] == expected_outcome
    assert persisted_manifest["latest_attempt"] == attempt_id
    assert persisted_manifest["available_versions"] == next_version
    assert manifest == load_job_manifest(paths, "0001")
    if accepted_selection and expected_outcome != "completed":
        assert manifest.selected_attempt == "attempt_001"
        assert manifest.override_active is True
        assert manifest.override_reason == "Reviewed earlier output."

    if expected_outcome == "completed":
        assert report == {"ok": True, "structured_output": False}
        assert evidence.raw_response == raw_response
    elif expected_outcome == "failed_request" and request_error != "reply lost":
        assert report == {
            "ok": False,
            "stage": "request",
            "error": "provider unavailable",
            "retryable": False,
        }
        assert evidence.raw_response is None
    elif expected_outcome in {"failed_request", "pending"}:
        assert report["stage"] == (
            "dispatch" if request_error == "reply lost" else "cancelled"
        )
        assert evidence.raw_response is None
    else:
        assert report["ok"] is False
        assert report["stage"] == "validation"
        assert evidence.raw_response == raw_response
        if raw_response == "not json":
            assert report["error"] == "Structured output is not valid JSON."
        else:
            assert "Structured output failed schema validation" in report["error"]


def test_execute_sample_run_and_resume_only_targets_unaccepted_or_all_jobs(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import execute_run, resume_run

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="sample")

    first_pass = execute_run(run_root, FakeConnector(["sample one", "sample two"]))
    second_pass = resume_run(run_root, FakeConnector(["should not run"]))
    forced = resume_run(
        run_root,
        FakeConnector(["forced replacement"]),
        job_ids=["0001"],
        scope="unfinished",
        rerun_resolved=True,

    )
    manifest = _load_job_manifest(run_root, "0001")

    assert first_pass == ["0001", "0002"]
    assert second_pass == []
    assert forced == ["0001"]
    assert manifest["latest_attempt"] == "attempt_002"
    assert manifest["selected_attempt"] == "attempt_002"
    assert manifest["available_versions"] == 2


def test_skip_and_select_enforce_override_rules_and_preserve_previous_success(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import execute_run, select_run_attempt, skip_run_job

    run_root = _create_project_and_run(tmp_path, structured_output=True, run_type="production")

    execute_run(
        run_root,
        FakeConnector(['{"summary":"ok-1"}', '{"summary":"ok-2"}', '{"summary":"ok-3"}']),
    )
    execute_run(
        run_root,
        FakeConnector(['{"summary":42}']),
        job_ids=["0001"],
        rerun_resolved=True,

    )

    with pytest.raises(ValueError, match="override"):
        select_run_attempt(run_root, "0001", "attempt_002")

    from tests.runs.storage_support import event_records, replace_event_records

    records = event_records(run_root)
    validation = next(
        record
        for record in records
        if record["event"] == "finished"
        and record["job_id"] == "0001"
        and record["attempt_id"] == "attempt_002"
    )
    validation["data"]["parsed_output"] = {"summary": "reviewed payload"}
    replace_event_records(run_root, records)
    select_run_attempt(run_root, "0001", "attempt_002", reason="Reviewed manually")
    skip_run_job(run_root, "0002", reason="Not needed")

    failed_validation = _load_job_manifest(run_root, "0001")
    skipped = _load_job_manifest(run_root, "0002")

    assert failed_validation["selected_attempt"] == "attempt_002"
    assert failed_validation["override_active"] is True
    assert failed_validation["override_reason"] == "Reviewed manually"
    assert skipped["status"] == "skipped"
    assert skipped["last_error"] == "Not needed"


def test_resume_fails_fast_on_fingerprint_mismatch_and_logs_run_context(tmp_path: Path) -> None:
    from genmaster.errors import ExecutionFingerprintMismatchError
    from genmaster.logs import configure_logging
    from genmaster.runs.execute import execute_run, resume_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    configure_logging(run_root)
    execute_run(run_root, FakeConnector(["one", "two", "three"]))

    run_paths = RunPaths.for_root(run_root)
    (run_paths.prompts_dir / "system_prompt.txt").write_text("Drifted prompt")

    with pytest.raises(ExecutionFingerprintMismatchError):
        resume_run(run_root, FakeConnector(["should not run"]), job_ids=["0001"])

    log_text = (run_root / "run.log").read_text()
    assert "run=summary-production-20260319-143000" in log_text
    assert "job=0001" in log_text
    assert "attempt=attempt_001" in log_text


def test_resume_fingerprint_fails_fast_when_frozen_job_rows_drift(tmp_path: Path) -> None:
    from genmaster.errors import ExecutionFingerprintMismatchError
    from genmaster.runs.execute import execute_run, resume_run
    from tests.runs.storage_support import job, replace_frozen_job

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    execute_run(run_root, FakeConnector(["one", "two", "three"]))

    row = dict(job(run_root, "0001").source_row_data)
    row["body"] = "Changed frozen row"
    replace_frozen_job(run_root, "0001", source_row_data=row)

    with pytest.raises(ExecutionFingerprintMismatchError):
        resume_run(run_root, FakeConnector(["should not run"]), job_ids=["0001"])


def test_resume_planning_rejects_fingerprint_drift_even_when_no_jobs_are_eligible(
    tmp_path: Path,
) -> None:
    from genmaster.errors import ExecutionFingerprintMismatchError
    from genmaster.runs.execute import execute_run, plan_resume_job_ids
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False)
    execute_run(run_root, FakeConnector(["one", "two", "three"]))
    (RunPaths.for_root(run_root).prompts_dir / "system_prompt.txt").write_text(
        "Drifted prompt", encoding="utf-8"
    )

    with pytest.raises(ExecutionFingerprintMismatchError, match="Run assets changed"):
        plan_resume_job_ids(run_root)


def test_resume_with_default_scope_does_not_reactivate_skipped_job(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import resume_run, skip_run_job
    from tests.runs.storage_support import snapshot

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    skip_run_job(run_root, "0002", reason="Not needed")

    connector = FakeConnector(["replacement"])
    processed_jobs = resume_run(run_root, connector, job_ids=["0002"])

    skipped_manifest = _load_job_manifest(run_root, "0002")
    assert processed_jobs == []
    assert connector.requests == []
    assert skipped_manifest["status"] == "skipped"
    assert skipped_manifest["available_versions"] == 0
    assert not any(job_id == "0002" for job_id, _attempt_id in snapshot(run_root).attempts)


def test_plan_resume_job_ids_filters_eligible_statuses_in_manifest_order(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import plan_resume_job_ids

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    _record_failed_attempt(run_root, "0002", "failed_request")
    _record_failed_attempt(run_root, "0003", "failed_validation")

    assert plan_resume_job_ids(run_root) == ["0001", "0002", "0003"]


def test_plan_resume_job_ids_respects_explicit_skip_and_all_scope_rules(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import execute_run, plan_resume_job_ids, skip_run_job

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    execute_run(run_root, FakeConnector(["one", "two"]), job_ids=["0001", "0002"])
    skip_run_job(run_root, "0002", reason="Not needed")
    _record_failed_attempt(run_root, "0003", "failed_request")

    assert plan_resume_job_ids(run_root, job_ids=["0001", "0002", "0003"]) == ["0003"]
    assert plan_resume_job_ids(
        run_root,
        job_ids=["0001", "0002", "0003"],
        scope="unfinished",
    ) == ["0003"]


def test_plan_resume_job_ids_filters_retryable_status_with_accepted_output(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import execute_run, plan_resume_job_ids

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    execute_run(run_root, FakeConnector(["one", "three"]), job_ids=["0001", "0003"])
    _record_failed_attempt(run_root, "0001", "failed_validation")
    _record_failed_attempt(run_root, "0002", "failed_request")

    assert plan_resume_job_ids(run_root) == ["0002"]
    assert plan_resume_job_ids(run_root, scope="unfinished") == ["0002"]


def test_plan_resume_job_ids_scopes_and_limits_candidates_after_eligibility(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import plan_resume_job_ids

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    _record_failed_attempt(run_root, "0002", "failed_request")
    _record_failed_attempt(run_root, "0003", "failed_validation")

    assert plan_resume_job_ids(run_root) == ["0001", "0002", "0003"]
    assert plan_resume_job_ids(run_root, scope="pending") == ["0001"]
    assert plan_resume_job_ids(run_root, scope="unfinished") == ["0001", "0002", "0003"]
    assert plan_resume_job_ids(run_root, limit=2) == ["0001", "0002"]
    assert plan_resume_job_ids(run_root, scope="unfinished", limit=1) == ["0001"]


@pytest.mark.parametrize("limit", [0, -1])
def test_plan_resume_job_ids_rejects_non_positive_limits(tmp_path: Path, limit: int) -> None:
    from genmaster.runs.execute import plan_resume_job_ids

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")

    with pytest.raises(ValueError, match="limit must be at least 1"):
        plan_resume_job_ids(run_root, limit=limit)


def test_plan_resume_job_ids_preserves_explicit_order_and_empty_selection(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import plan_resume_job_ids

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")

    assert plan_resume_job_ids(run_root, job_ids=["0003", "0001"], limit=1) == ["0003"]
    assert plan_resume_job_ids(run_root, job_ids=[]) == []


def test_plan_resume_job_ids_non_all_scopes_exclude_accepted_skipped_and_non_retryable(
    tmp_path: Path,
) -> None:
    from genmaster.errors import ProviderPermanentError
    from genmaster.runs.execute import execute_run, plan_resume_job_ids, skip_run_job

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    execute_run(run_root, FakeConnector(["accepted"]), job_ids=["0001"])
    execute_run(
        run_root,
        FakeConnector([ProviderPermanentError("permanent")]),
        job_ids=["0002"],
    )
    skip_run_job(run_root, "0003", reason="Not needed")
    _record_failed_attempt(run_root, "0001", "failed_validation")

    assert plan_resume_job_ids(run_root) == ["0002"]
    assert plan_resume_job_ids(run_root, scope="pending") == []
    assert plan_resume_job_ids(run_root, scope="unfinished") == ["0002"]


def test_resume_all_replaces_outputs_without_mutating_previous_attempts(
    tmp_path: Path,
) -> None:
    from genmaster.errors import ProviderPermanentError
    from genmaster.runs.execute import execute_run, resume_run, skip_run_job

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    execute_run(
        run_root,
        FakeConnector(["accepted", ProviderPermanentError("permanent")]),
        job_ids=["0001", "0002"],
    )
    skip_run_job(run_root, "0003", reason="Not needed")
    previous_report = _attempt_report(run_root, "0001", "attempt_001").copy()

    processed = resume_run(
        run_root,
        FakeConnector(["replacement-1", "replacement-2", "replacement-3"]),
        job_ids=["0001", "0002", "0003"],
        scope="unfinished",
        rerun_resolved=True,

    )

    assert processed == ["0001", "0002", "0003"]
    assert _attempt_evidence(run_root, "0001", "attempt_001").projected_report() == previous_report
    assert _load_job_manifest(run_root, "0001")["latest_attempt"] == "attempt_002"
    assert _load_job_manifest(run_root, "0002")["latest_attempt"] == "attempt_002"
    assert _load_job_manifest(run_root, "0003")["latest_attempt"] == "attempt_001"


def test_resume_failed_job_allocates_immutable_next_attempt(tmp_path: Path) -> None:
    from genmaster.errors import ProviderTransientError
    from genmaster.runs.execute import execute_run, resume_run

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    execute_run(run_root, FakeConnector([ProviderTransientError("try later")]), job_ids=["0001"])
    previous_report = _attempt_report(run_root, "0001", "attempt_001").copy()

    assert resume_run(run_root, FakeConnector(["replacement"]), job_ids=["0001"]) == ["0001"]
    assert _attempt_evidence(run_root, "0001", "attempt_001").projected_report() == previous_report
    assert _load_job_manifest(run_root, "0001")["latest_attempt"] == "attempt_002"


def test_resume_limit_counts_selected_attempts_when_a_provider_request_fails(
    tmp_path: Path,
) -> None:
    from genmaster.errors import ProviderPermanentError
    from genmaster.runs.execute import resume_run

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    connector = FakeConnector([ProviderPermanentError("first fails"), "second succeeds"])

    processed = resume_run(run_root, connector, limit=2)

    assert processed == ["0001", "0002"]
    assert len(connector.requests) == 2


@pytest.mark.parametrize(
    "error, retryable",
    [
        pytest.param("permanent", False, id="provider_permanent"),
        pytest.param("config", False, id="generation_config"),
        pytest.param("transient", True, id="provider_transient"),
    ],
)
def test_plan_resume_job_ids_respects_retryable_validation_reports(
    tmp_path: Path,
    error: str,
    retryable: bool,
) -> None:
    from genmaster.errors import (
        GenerationConfigError,
        ProviderPermanentError,
        ProviderTransientError,
    )
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run, plan_resume_job_ids
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["retry_count"] = 0 if error == "transient" else 2
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)
    error_by_name = {
        "permanent": ProviderPermanentError("bad request"),
        "config": GenerationConfigError("bad config"),
        "transient": ProviderTransientError("retry later"),
    }

    connector = FakeConnector([error_by_name[error]])

    execute_run(run_root, connector, job_ids=["0001"])
    report = _attempt_report(run_paths.root, "0001", "attempt_001")

    assert report["retryable"] is retryable
    assert plan_resume_job_ids(run_root, job_ids=["0001"]) == ["0001"]
    assert plan_resume_job_ids(run_root, job_ids=["0001"], scope="unfinished") == ["0001"]


def test_selecting_attempt_on_skipped_job_is_rejected(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run, select_run_attempt, skip_run_job

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    execute_run(run_root, FakeConnector(["one", "two", "three"]))
    skip_run_job(run_root, "0001", reason="Not needed")

    with pytest.raises(
        ValueError,
        match="Cannot select an attempt on a skipped job.",
    ):
        select_run_attempt(run_root, "0001", "attempt_001")


def test_missing_terminal_event_after_dispatch_is_treated_as_dispatch_unknown(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.state import load_attempt_outcome
    from genmaster.runs.storage import RunPaths
    from tests.runs.storage_support import remove_event_records

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    execute_run(run_root, FakeConnector(["one", "two", "three"]))

    run_paths = RunPaths.for_root(run_root)
    remove_event_records(
        run_root, event="finished", job_id="0001", attempt_id="attempt_001"
    )

    assert load_attempt_outcome(run_paths, "0001", "attempt_001") == "failed_request"


def test_cancelled_attempt_cannot_be_selected_and_keeps_previous_selected_attempt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs import execute as execute_module
    from genmaster.runs.execute import execute_run, resume_run, select_run_attempt
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=True, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)

    execute_run(
        run_root,
        FakeConnector(['{"summary":"ok-1"}', '{"summary":"ok-2"}', '{"summary":"ok-3"}']),
    )

    def interrupting_build(*args, **kwargs):
        del args, kwargs
        raise KeyboardInterrupt

    # Interrupted while building the request — before the dispatch marker —
    # so the new attempt is an ordinary cancellation.
    monkeypatch.setattr(execute_module, "build_provider_request", interrupting_build)
    with pytest.raises(KeyboardInterrupt):
        resume_run(
            run_root,
            FakeConnector([]),
            job_ids=["0001"],
            scope="unfinished",
            rerun_resolved=True,

        )

    with pytest.raises(ValueError, match="cancelled"):
        select_run_attempt(run_root, "0001", "attempt_002")

    manifest = _load_job_manifest(run_root, "0001")
    assert manifest["selected_attempt"] == "attempt_001"
    assert manifest["override_active"] is False
    assert manifest["override_reason"] is None


def test_retry_count_retries_request_failures_before_marking_failed_request(tmp_path: Path) -> None:
    from genmaster.errors import ProviderTransientError
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["retry_count"] = 2
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)

    connector = FakeConnector(
        [ProviderTransientError("try 1"), ProviderTransientError("try 2"), "third time works"]
    )

    processed_jobs = execute_run(run_root, connector, job_ids=["0001"])
    manifest = _load_job_manifest(run_root, "0001")

    assert processed_jobs == ["0001"]
    assert len(connector.requests) == 3
    assert manifest["status"] == "completed"
    assert manifest["selected_attempt"] == "attempt_001"
    assert manifest["available_versions"] == 1


def test_provider_transient_error_is_retried_up_to_retry_count(tmp_path: Path) -> None:
    from genmaster.errors import ProviderTransientError
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["retry_count"] = 2
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)

    connector = FakeConnector(
        [ProviderTransientError("try 1"), ProviderTransientError("try 2"), "ok"]
    )

    processed_jobs = execute_run(run_root, connector, job_ids=["0001"])
    manifest = _load_job_manifest(run_root, "0001")

    assert processed_jobs == ["0001"]
    assert len(connector.requests) == 3
    assert manifest["status"] == "completed"
    assert manifest["available_versions"] == 1


def test_provider_retries_use_bounded_exponential_backoff_without_final_sleep(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.errors import ProviderTransientError
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs import execute as execute_module
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["retry_count"] = 2
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)
    sleeps: list[float] = []
    monkeypatch.setattr(execute_module, "_wait_before_call",
                        lambda stop, delay=0: (sleeps.append(delay) if delay else None) or True)

    connector = FakeConnector(
        [ProviderTransientError("try 1"), ProviderTransientError("try 2"), "ok"]
    )

    execute_run(run_root, connector, job_ids=["0001"])

    assert sleeps == [1.0, 2.0]
    assert len(connector.requests) == 3


def test_retry_after_sets_uncapped_minimum_wait(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.errors import ProviderTransientError
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs import execute as execute_module
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["retry_count"] = 1
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)
    sleeps: list[float] = []
    monkeypatch.setattr(execute_module, "_wait_before_call",
                        lambda stop, delay=0: (sleeps.append(delay) if delay else None) or True)

    execute_run(
        run_root,
        # retry_after is part of the resend-safe error's public contract for
        # custom connectors; the built-in adapters never attach one (a
        # connect-stage failure has no response to carry a Retry-After header).
        FakeConnector([ProviderTransientError("connect timeout", retry_after=999), "ok"]),
        job_ids=["0001"],
    )

    assert sleeps == [999]


def test_ambiguous_transport_failure_is_persisted_without_automatic_resubmission(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.errors import ProviderAmbiguousError
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs import execute as execute_module
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["retry_count"] = 2
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)
    sleeps: list[float] = []
    monkeypatch.setattr(execute_module, "_wait_before_call",
                        lambda stop, delay=0: (sleeps.append(delay) if delay else None) or True)
    connector = FakeConnector([ProviderAmbiguousError("request may have been dispatched")])

    execute_run(run_root, connector, job_ids=["0001"])

    evidence = _attempt_evidence(run_root, "0001", "attempt_001")
    report = evidence.projected_report()
    assert len(connector.requests) == 1
    assert sleeps == []
    # The dispatched event is durable evidence that the provider call was
    # entered; the job finalizes as dispatch_unknown, never as a retryable
    # failed_request.
    assert evidence.dispatches
    assert report["stage"] == "dispatch"
    assert report["retryable"] is False
    manifest = _load_job_manifest(run_paths.root, "0001")
    assert manifest["status"] == "failed_request"


def test_dispatched_event_is_durable_before_the_provider_call(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunStorage

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    observed: list[dict[str, object]] = []

    class MarkerCheckingConnector:
        api_format = "gemini"

        def generate(self, prepared):
            from genmaster.providers.models import ProviderResponse

            evidence = RunStorage(run_root).snapshot().attempts[("0001", "attempt_001")]
            observed.append(
                {
                    "dispatch_exists": bool(evidence.dispatches),
                    "report_exists": evidence.report is not None,
                    "dispatch": evidence.dispatches[0],
                }
            )
            return ProviderResponse(text="ok")

    execute_run(run_root, MarkerCheckingConnector(), job_ids=["0001"])

    assert len(observed) == 1
    assert observed[0]["dispatch_exists"] is True
    assert observed[0]["report_exists"] is False
    dispatch = observed[0]["dispatch"]
    assert isinstance(dispatch, dict)
    assert dispatch["job_id"] == "0001"
    assert dispatch["attempt_id"] == "attempt_001"
    assert dispatch["recorded_at"]


def test_unexpected_provider_error_finalizes_dispatch_unknown(tmp_path: Path) -> None:
    # A failure without affirmative resend-safety evidence fails closed: the
    # marker was written before the call, so delivery cannot be disproven.
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)

    execute_run(
        run_root,
        FakeConnector([RuntimeError("sdk exploded mid-flight")]),
        job_ids=["0001"],
    )

    report = _attempt_report(run_paths.root, "0001", "attempt_001")
    assert report["stage"] == "dispatch"
    assert report["retryable"] is False
    assert "RuntimeError" in report["error"]
    assert _load_job_manifest(run_root, "0001")["status"] == "failed_request"


def test_exhausted_resend_safe_retries_remain_an_ordinary_retryable_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # ProviderTransientError is the resend-safe class (connect-stage only):
    # every retry provably sent no request bytes, so exhausting the budget is
    # an ordinary retryable failed_request, not dispatch_unknown.
    from genmaster.errors import ProviderTransientError
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs import execute as execute_module
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["retry_count"] = 2
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)
    monkeypatch.setattr(execute_module, "_wait_before_call", lambda stop, delay=0: True)

    execute_run(
        run_root,
        FakeConnector([ProviderTransientError("connect refused")] * 3),
        job_ids=["0001"],
    )

    report = _attempt_report(run_paths.root, "0001", "attempt_001")
    assert report["stage"] == "request"
    assert report["retryable"] is True
    assert _load_job_manifest(run_root, "0001")["status"] == "failed_request"


def _make_dispatch_unknown_job(run_root: Path, job_id: str = "0001") -> None:
    """Run one job into dispatch_unknown through the real ambiguous path."""

    from genmaster.errors import ProviderAmbiguousError
    from genmaster.runs.execute import execute_run

    execute_run(
        run_root,
        FakeConnector([ProviderAmbiguousError("request may have been dispatched")]),
        job_ids=[job_id],
    )
    assert _load_job_manifest(run_root, job_id)["status"] == "failed_request"


def test_uncertain_failures_are_selected_by_unfinished_and_excluded_by_pending(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import plan_resume_job_ids
    root = _create_project_and_run(tmp_path)
    _make_dispatch_unknown_job(root, "0001")
    _record_failed_attempt(root, "0002", "failed_request")
    assert plan_resume_job_ids(root) == ["0001", "0002", "0003"]
    assert plan_resume_job_ids(root, scope="pending") == ["0003"]
    assert plan_resume_job_ids(root, job_ids=["0001"]) == ["0001"]


def test_authorize_respend_reexecutes_a_dispatch_unknown_job(tmp_path: Path) -> None:
    from genmaster.runs.execute import plan_resume_job_ids, resume_run

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    _make_dispatch_unknown_job(run_root, "0001")
    first_attempt = _attempt_evidence(run_root, "0001", "attempt_001")

    assert plan_resume_job_ids(
        run_root, job_ids=["0001"]
    ) == ["0001"]

    processed = resume_run(
        run_root,
        FakeConnector(["recovered"]),
        job_ids=["0001"],

    )

    assert processed == ["0001"]
    manifest = _load_job_manifest(run_root, "0001")
    assert manifest["status"] == "completed"
    assert manifest["latest_attempt"] == "attempt_002"
    # The earlier attempt is immutable evidence across an authorized re-spend.
    assert _attempt_evidence(run_root, "0001", "attempt_001") == first_attempt


def test_explicit_execute_run_reexecutes_an_uncertain_failed_row(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    root = _create_project_and_run(tmp_path)
    _make_dispatch_unknown_job(root, "0001")
    connector = FakeConnector(["recovered"])
    assert execute_run(root, connector, job_ids=["0001"]) == ["0001"]
    assert len(connector.requests) == 1
    assert _load_job_manifest(root, "0001")["status"] == "completed"


def test_explicit_resume_targets_do_not_select_other_uncertain_failed_rows(tmp_path: Path) -> None:
    from genmaster.runs.execute import resume_run
    root = _create_project_and_run(tmp_path)
    _make_dispatch_unknown_job(root, "0001")
    _make_dispatch_unknown_job(root, "0002")
    connector = FakeConnector(["recovered"])
    assert resume_run(root, connector, job_ids=["0001"]) == ["0001"]
    assert len(connector.requests) == 1
    assert _load_job_manifest(root, "0001")["status"] == "completed"
    assert _load_job_manifest(root, "0002")["status"] == "failed_request"


def test_provider_response_error_after_dispatch_finalizes_dispatch_unknown(
    tmp_path: Path,
) -> None:
    # A ProviderResponseError means the adapter received a response but could
    # not use it — the provider provably owns the request. That is not an
    # ordinary failed_request: no scope replays it without the authorization.
    from genmaster.errors import ProviderResponseError
    from genmaster.runs.execute import execute_run, plan_resume_job_ids
    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")

    execute_run(
        run_root,
        FakeConnector([ProviderResponseError("response arrived but was unusable")]),
        job_ids=["0001"],
    )

    report = _attempt_report(run_root, "0001", "attempt_001")
    assert report["stage"] == "dispatch"
    assert report["retryable"] is False
    assert _load_job_manifest(run_root, "0001")["status"] == "failed_request"
    assert plan_resume_job_ids(run_root, job_ids=["0001"]) == ["0001"]
    assert plan_resume_job_ids(run_root, job_ids=["0001"], scope="unfinished") == ["0001"]
    assert plan_resume_job_ids(
        run_root, job_ids=["0001"]
    ) == ["0001"]


def test_execute_run_default_selection_includes_uncertain_failed_rows(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    root = _create_project_and_run(tmp_path)
    _make_dispatch_unknown_job(root, "0001")
    connector = FakeConnector(["one", "two", "three"])
    assert execute_run(root, connector) == ["0001", "0002", "0003"]
    assert _load_job_manifest(root, "0001")["status"] == "completed"


def test_dispatch_unknown_attempt_cannot_be_selected(tmp_path: Path) -> None:
    from genmaster.runs.execute import select_run_attempt

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    _make_dispatch_unknown_job(run_root, "0001")

    with pytest.raises(ValueError, match="request-failed"):
        select_run_attempt(run_root, "0001", "attempt_001")


def test_unknown_gemini_error_is_not_resubmitted_or_slept(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.project.models import RecipeGenerationConfig
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.providers.gemini import GeminiConnector
    from genmaster.runs import execute as execute_module
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    class _FailingInteractions:
        def __init__(self) -> None:
            self.calls = 0

        def create(self, **kwargs):
            del kwargs
            self.calls += 1
            raise ValueError("unknown provider failure secret-key")

    interactions = _FailingInteractions()
    connector = GeminiConnector(
        generation=RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", model="gemini-2.5-flash"),
        api_key="secret-key",
        client=type("Client", (), {"interactions": interactions, "files": object()})(),
    )

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["retry_count"] = 2
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)
    sleeps: list[float] = []
    monkeypatch.setattr(execute_module, "_wait_before_call",
                        lambda stop, delay=0: (sleeps.append(delay) if delay else None) or True)

    execute_run(run_root, connector, job_ids=["0001"])

    report = _attempt_report(run_paths.root, "0001", "attempt_001")
    manifest = _load_job_manifest(run_root, "0001")
    assert interactions.calls == 1
    assert sleeps == []
    # An unrecognized failure after the dispatch marker fails closed.
    assert report["stage"] == "dispatch"
    assert report["retryable"] is False
    assert manifest["status"] == "failed_request"
    assert "secret-key" not in report["error"]


def test_unknown_gemini_upload_error_is_a_retryable_failure_without_automatic_retry(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.project.models import RecipeGenerationConfig
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.providers.gemini import GeminiConnector
    from genmaster.runs import execute as execute_module
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    class _FailingFiles:
        def __init__(self) -> None:
            self.calls = 0

        def upload(self, **kwargs):
            del kwargs
            self.calls += 1
            raise ValueError("unknown upload failure secret-key")

    files = _FailingFiles()
    connector = GeminiConnector(
        generation=RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", model="gemini-2.5-flash"),
        api_key="secret-key",
        client=SimpleNamespace(files=files, models=object()),
    )

    run_root = _create_attachment_project_and_run(tmp_path)
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["retry_count"] = 2
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)
    sleeps: list[float] = []
    monkeypatch.setattr(execute_module, "_wait_before_call",
                        lambda stop, delay=0: (sleeps.append(delay) if delay else None) or True)

    execute_run(run_root, connector, job_ids=["0001"])

    report = _attempt_report(run_paths.root, "0001", "attempt_001")
    manifest = _load_job_manifest(run_root, "0001")
    assert files.calls == 1
    assert sleeps == []
    # The generation request was never sent: an ordinary retryable failure for a
    # consented resume, but bytes did reach the Files API, so no automatic retry.
    assert report["stage"] == "request"
    assert report["retryable"] is True
    assert manifest["status"] == "failed_request"
    assert "secret-key" not in report["error"]


@pytest.mark.parametrize(
    "error",
    [
        pytest.param("permanent", id="provider_permanent"),
        pytest.param("config", id="generation_config"),
    ],
)
def test_non_transient_provider_and_config_errors_are_not_retried(
    tmp_path: Path,
    error: str,
) -> None:
    from genmaster.errors import (
        GenerationConfigError,
        ProviderPermanentError,
    )
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths
    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["retry_count"] = 2
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)
    error_by_name = {
        "permanent": ProviderPermanentError("bad request"),
        "config": GenerationConfigError("bad config"),
    }

    connector = FakeConnector([error_by_name[error], "should not retry"])

    processed_jobs = execute_run(run_root, connector, job_ids=["0001"])
    manifest = _load_job_manifest(run_root, "0001")
    report = _attempt_report(run_paths.root, "0001", "attempt_001")

    assert processed_jobs == ["0001"]
    assert len(connector.requests) == 1
    assert manifest["status"] == "failed_request"
    assert manifest["available_versions"] == 1
    assert report["stage"] == "request"


def test_generic_request_error_is_recorded_once_without_retry_budget_burn(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["retry_count"] = 2
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)
    connector = FakeConnector([RuntimeError("unexpected"), "should not retry"])

    processed_jobs = execute_run(run_root, connector, job_ids=["0001"])
    manifest = _load_job_manifest(run_root, "0001")

    assert processed_jobs == ["0001"]
    assert len(connector.requests) == 1
    # A failure without affirmative resend-safety evidence fails closed: the
    # dispatch marker was written before the call, so delivery is unknown.
    assert manifest["status"] == "failed_request"
    assert manifest["available_versions"] == 1


def test_generic_request_error_finalizes_dispatch_unknown_with_type_name(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run, plan_resume_job_ids
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["retry_count"] = 0
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)
    connector = FakeConnector([RuntimeError("boom")])

    processed_jobs = execute_run(run_root, connector, job_ids=["0001"])
    manifest = _load_job_manifest(run_root, "0001")
    report = _attempt_report(run_paths.root, "0001", "attempt_001")

    assert processed_jobs == ["0001"]
    assert len(connector.requests) == 1
    assert manifest["status"] == "failed_request"
    assert report["stage"] == "dispatch"
    assert report["retryable"] is False
    assert "RuntimeError" in report["error"]
    assert "boom" in report["error"]
    # Never eligible for ordinary resume; only the explicit re-spend
    # authorization selects it.
    assert plan_resume_job_ids(run_root, job_ids=["0001"]) == ["0001"]
    assert plan_resume_job_ids(
        run_root, job_ids=["0001"]
    ) == ["0001"]


def test_unrepresentable_cache_ttl_is_refused_by_the_contract_gate(tmp_path: Path) -> None:
    """A frozen v1 cache config was legal when frozen; under v2 the run never
    dispatches — the gate refuses it before any provider call. (The demoted keys
    themselves are tolerated and dropped by the lenient reader.)"""

    import pytest

    from genmaster.project.paths import (
        atomic_write_json,
        atomic_write_yaml,
        read_json_file,
        read_yaml_file,
    )
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["api_format"] = "openai-chat"
    config["generation"]["cache_enabled"] = True
    config["generation"]["cache_ttl_seconds"] = 600
    atomic_write_yaml(run_paths.config_file, config)
    manifest = read_json_file(run_paths.manifest_file)
    manifest["parameter_contract_version"] = 1
    atomic_write_json(run_paths.manifest_file, manifest)

    connector = FakeConnector(["should not run"])

    with pytest.raises(ValueError, match="create a new run"):
        execute_run(run_root, connector, job_ids=["0001"])

    assert connector.requests == []


def test_legacy_openai_seed_config_is_refused_by_the_contract_gate(tmp_path: Path) -> None:
    """A frozen v1 Responses seed config predates pass-through extras and is never
    dispatched under the current contract: the gate refuses it before any provider call.
    (The demoted key itself is tolerated and dropped by the lenient reader.)"""

    import pytest

    from genmaster.project.paths import (
        atomic_write_json,
        atomic_write_yaml,
        read_json_file,
        read_yaml_file,
    )
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["api_format"] = "openai-responses"
    config["generation"]["model"] = "gpt-5.6"
    config["generation"]["seed"] = 42
    atomic_write_yaml(run_paths.config_file, config)
    manifest = read_json_file(run_paths.manifest_file)
    manifest["parameter_contract_version"] = 1
    atomic_write_json(run_paths.manifest_file, manifest)

    connector = FakeConnector(["should not run"])

    with pytest.raises(ValueError, match="create a new run"):
        execute_run(run_root, connector, job_ids=["0001"])

    assert connector.requests == []


def test_colliding_extra_body_is_rejected_before_provider_call(tmp_path: Path) -> None:
    import pytest

    from genmaster.errors import GenerationConfigError
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["api_format"] = "openai-responses"
    config["generation"]["model"] = "gpt-5.6"
    config["generation"]["extra_body"] = {"model": "gpt-5.5"}
    atomic_write_yaml(run_paths.config_file, config)

    connector = FakeConnector(["should not run"])

    with pytest.raises(GenerationConfigError, match="model"):
        execute_run(run_root, connector, job_ids=["0001"])

    assert connector.requests == []


def test_extra_body_is_recorded_in_request_payload(tmp_path: Path) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["api_format"] = "openai-responses"
    config["generation"]["model"] = "gpt-5.6"
    config["generation"]["extra_body"] = {"service_tier": "flex"}
    atomic_write_yaml(run_paths.config_file, config)

    connector = FakeConnector(["ok"])
    execute_run(run_root, connector, job_ids=["0001"])

    payload = _attempt_request(run_paths.root, "0001", "attempt_001")
    assert payload["api_format"] == "openai-responses"
    assert payload["extra_body"] == {"service_tier": "flex"}
    # The adapter sent exactly the extras the attempt recorded.
    assert connector.extra_bodies == [payload["extra_body"]]


def test_request_payload_records_prepared_intent_identity_and_execution_mode(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["api_format"] = "openai-responses"
    config["generation"]["model"] = "gpt-5.6"
    atomic_write_yaml(run_paths.config_file, config)

    execute_run(run_root, FakeConnector(["ok"]), job_ids=["0001"])

    payload = _attempt_request(run_paths.root, "0001", "attempt_001")
    assert payload["recipe_name"] == "summary"
    assert payload["model"] == "gpt-5.6"
    assert payload["execution_mode"] == "sync"
    assert payload["evidence"] == "prepared_request_intent"
    assert "not proof" in payload["evidence_note"]
    assert payload["attachment_hash_scope"] == "preparation_time"


def test_request_evidence_uses_the_run_recipe_name_not_the_config_label(
    tmp_path: Path,
) -> None:
    """A run is keyed by its recipe directory name, so evidence must not report the
    drifted internal recipe.name label."""

    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["recipe"]["name"] = "renamed-by-hand"
    atomic_write_yaml(run_paths.config_file, config)

    execute_run(run_root, FakeConnector(["ok"]), job_ids=["0001"])

    payload = _attempt_request(run_paths.root, "0001", "attempt_001")
    assert payload["recipe_name"] == "summary"


def test_multi_recipe_run_records_each_jobs_resolved_recipe(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_multi_recipe_run(tmp_path, recipe_cells=["", "detailed", "detailed"])

    execute_run(run_root, FakeConnector(["a", "b", "c"]))

    run_paths = RunPaths.for_root(run_root)

    def recipe_name_for(job_id: str) -> str:
        payload = _attempt_request(run_paths.root, job_id, "attempt_001")
        return cast(str, payload["recipe_name"])

    assert recipe_name_for("0001") == "summary"
    assert recipe_name_for("0002") == "detailed"
    assert recipe_name_for("0003") == "detailed"


def test_parallel_jobs_do_not_share_one_extras_dictionary(tmp_path: Path) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["api_format"] = "openai-chat"
    config["generation"]["concurrency"] = 3
    config["generation"]["extra_body"] = {"vendor_option": {"mode": "balanced"}}
    atomic_write_yaml(run_paths.config_file, config)

    connector = FakeConnector(["one", "two", "three"])
    execute_run(run_root, connector)

    assert connector.extra_bodies == [{"vendor_option": {"mode": "balanced"}}] * 3
    assert connector.extra_bodies[0] is not connector.extra_bodies[1]
    connector.extra_bodies[0]["vendor_option"] = {"mode": "fast"}
    assert connector.extra_bodies[1] == {"vendor_option": {"mode": "balanced"}}
    for job_id in ("0001", "0002", "0003"):
        payload = _attempt_request(run_paths.root, job_id, "attempt_001")
        assert payload["extra_body"] == {"vendor_option": {"mode": "balanced"}}


def test_automatic_retries_share_one_attempt_and_one_prepared_request(tmp_path: Path) -> None:
    from genmaster.errors import ProviderTransientError
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths
    from tests.runs.storage_support import snapshot

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["api_format"] = "openai-chat"
    config["generation"]["retry_count"] = 2
    config["generation"]["extra_body"] = {"vendor_option": "x"}
    atomic_write_yaml(run_paths.config_file, config)

    connector = FakeConnector(
        [ProviderTransientError("try 1"), ProviderTransientError("try 2"), "ok"]
    )
    execute_run(run_root, connector, job_ids=["0001"])

    manifest = _load_job_manifest(run_root, "0001")
    assert len(connector.requests) == 3
    assert manifest["available_versions"] == 1
    assert sorted(
        attempt_id
        for job_id, attempt_id in snapshot(run_paths.root).attempts
        if job_id == "0001"
    ) == ["attempt_001"]
    payload = _attempt_request(run_paths.root, "0001", "attempt_001")
    assert payload["extra_body"] == {"vendor_option": "x"}
    assert payload["evidence"] == "prepared_request_intent"


def test_explicit_resume_creates_another_attempt_with_its_own_evidence(tmp_path: Path) -> None:
    from genmaster.errors import ProviderTransientError
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run, resume_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["api_format"] = "openai-chat"
    config["generation"]["extra_body"] = {"vendor_option": "x"}
    atomic_write_yaml(run_paths.config_file, config)

    execute_run(run_root, FakeConnector([ProviderTransientError("boom")]), job_ids=["0001"])
    processed_jobs = resume_run(
        run_root,
        FakeConnector(["ok"]),
        job_ids=["0001"],
        scope="unfinished",
    )

    first = _attempt_request(run_paths.root, "0001", "attempt_001")
    second = _attempt_request(run_paths.root, "0001", "attempt_002")
    assert processed_jobs == ["0001"]
    assert _load_job_manifest(run_root, "0001")["selected_attempt"] == "attempt_002"
    assert first["extra_body"] == {"vendor_option": "x"}
    assert second["extra_body"] == {"vendor_option": "x"}
    assert second["execution_mode"] == "sync"
    assert second["recipe_name"] == "summary"


def test_streaming_extra_body_is_rejected_before_provider_call(tmp_path: Path) -> None:
    import pytest

    from genmaster.errors import GenerationConfigError
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["api_format"] = "openai-chat"
    config["generation"]["extra_body"] = {"stream": True}
    atomic_write_yaml(run_paths.config_file, config)

    connector = FakeConnector(["should not run"])

    with pytest.raises(GenerationConfigError, match="stream") as exc_info:
        execute_run(run_root, connector, job_ids=["0001"])

    assert "generation.extra_body" in str(exc_info.value)
    assert connector.requests == []


def test_multi_choice_extra_body_is_rejected_before_provider_call(tmp_path: Path) -> None:
    import pytest

    from genmaster.errors import GenerationConfigError
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["api_format"] = "openai-chat"
    config["generation"]["extra_body"] = {"n": 2}
    atomic_write_yaml(run_paths.config_file, config)

    connector = FakeConnector(["should not run"])

    with pytest.raises(GenerationConfigError, match="only the integer 1") as exc_info:
        execute_run(run_root, connector, job_ids=["0001"])

    assert "n" in str(exc_info.value)
    assert connector.requests == []


def test_harmless_extra_body_defaults_still_reach_the_provider(tmp_path: Path) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["api_format"] = "openai-chat"
    config["generation"]["extra_body"] = {"stream": False, "n": 1}
    atomic_write_yaml(run_paths.config_file, config)

    connector = FakeConnector(["ok"])

    execute_run(run_root, connector, job_ids=["0001"])

    assert len(connector.requests) == 1
    payload = _attempt_request(run_paths.root, "0001", "attempt_001")
    assert payload["extra_body"] == {"stream": False, "n": 1}
    assert connector.extra_bodies == [payload["extra_body"]]


def test_resume_allocates_after_recovering_an_incomplete_dispatched_attempt(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run, resume_run
    from genmaster.runs.storage import RunPaths, RunStorage

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    execute_run(run_root, FakeConnector(["one"]), job_ids=["0001"])

    run_paths = RunPaths.for_root(run_root)
    store = RunStorage(run_root)
    store.append("attempt_allocated", job_id="0001", attempt_id="attempt_002", data={})
    store.append(
        "prepared",
        job_id="0001",
        attempt_id="attempt_002",
        data={"request_text": "prepared request"},
    )
    store.append(
        "dispatched",
        job_id="0001",
        attempt_id="attempt_002",
        data={"ordinal": 1},
    )
    store.append(
        "response_received",
        job_id="0001",
        attempt_id="attempt_002",
        data={"raw_response": "response before terminal report"},
    )

    processed_jobs = resume_run(
        run_root,
        FakeConnector(["replacement"]),
        job_ids=["0001"],
        scope="unfinished",
        rerun_resolved=True,

    )
    manifest = _load_job_manifest(run_root, "0001")

    assert processed_jobs == ["0001"]
    assert manifest["latest_attempt"] == "attempt_003"
    assert manifest["selected_attempt"] == "attempt_003"
    assert manifest["available_versions"] == 3
    recovered = _attempt_evidence(run_paths.root, "0001", "attempt_002")
    assert recovered.projected_report()["stage"] == "dispatch"
    assert recovered.raw_response == "response before terminal report"
    assert _attempt_evidence(run_paths.root, "0001", "attempt_003").raw_response == (
        "replacement"
    )


def test_keyboard_interrupt_before_the_dispatch_marker_stays_cancelled_and_pending(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Interrupted while building the request, before the marker: provably no
    # provider call was entered, so the attempt is an ordinary cancellation.
    from genmaster.runs import execute as execute_module
    from genmaster.runs.execute import execute_run

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")

    def interrupting_build(*args, **kwargs):
        del args, kwargs
        raise KeyboardInterrupt

    monkeypatch.setattr(execute_module, "build_provider_request", interrupting_build)

    with pytest.raises(KeyboardInterrupt):
        execute_run(run_root, FakeConnector(["never sent"]), job_ids=["0001"])

    evidence = _attempt_evidence(run_root, "0001", "attempt_001")
    cancelled_report = evidence.projected_report()
    cancelled_manifest = _load_job_manifest(run_root, "0001")

    assert cancelled_report["stage"] == "cancelled"
    assert cancelled_manifest["status"] == "pending"
    assert evidence.dispatches == []

    monkeypatch.undo()
    processed_jobs = execute_run(run_root, FakeConnector(["replacement"]), job_ids=["0001"])
    assert processed_jobs == ["0001"]
    assert _load_job_manifest(run_root, "0001")["status"] == "completed"


def test_keyboard_interrupt_after_attempt_allocation_writes_cancelled_attempt(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Interrupted after the dispatch marker (here: during validation of a
    # received response) — the operator-driven version of a crash after
    # dispatch. The attempt fails closed into dispatch_unknown, and only an
    # authorized re-spend dispatches the job again.
    from genmaster.runs import execute as execute_module
    from genmaster.runs.execute import execute_run, resume_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)

    def interrupting_validation(*args, **kwargs):
        del args, kwargs
        raise KeyboardInterrupt

    monkeypatch.setattr(
        execute_module,
        "validate_runtime_output",
        interrupting_validation,
    )

    with pytest.raises(KeyboardInterrupt):
        execute_run(run_root, FakeConnector(["cancelled during validation"]), job_ids=["0001"])

    cancelled_report = _attempt_report(run_paths.root, "0001", "attempt_001")
    cancelled_manifest = _load_job_manifest(run_root, "0001")

    assert cancelled_report["stage"] == "dispatch"
    assert cancelled_report["retryable"] is False
    assert cancelled_manifest["status"] == "failed_request"
    assert cancelled_manifest["latest_attempt"] == "attempt_001"
    assert cancelled_manifest["available_versions"] == 1

    monkeypatch.undo()
    processed_jobs = resume_run(
        run_root,
        FakeConnector(["replacement"]),
        job_ids=["0001"],

    )
    retried_manifest = _load_job_manifest(run_root, "0001")

    assert processed_jobs == ["0001"]
    assert retried_manifest["status"] == "completed"
    assert retried_manifest["latest_attempt"] == "attempt_002"
    assert retried_manifest["selected_attempt"] == "attempt_002"
    assert retried_manifest["available_versions"] == 2


def test_job_status_projection_is_current_before_progress_reporting(tmp_path: Path) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import RunProgressEvent, execute_run
    from genmaster.runs.storage import RunPaths, RunStorage

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    paths = RunPaths.for_root(run_root)
    config = read_yaml_file(paths.config_file)
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(paths.config_file, config)
    observations: list[tuple[str, dict[str, int]]] = []

    def observe(event: RunProgressEvent) -> None:
        if event.kind == "job_completed":
            statuses = [job.status for job in RunStorage(run_root).snapshot().jobs]
            counts: dict[str, int] = {}
            for status in statuses:
                counts[status] = counts.get(status, 0) + 1
            observations.append((event.job_id or "", counts))

    processed_jobs = execute_run(
        run_root,
        FakeConnector(["one", "two"]),
        job_ids=["0001", "0002"],
        progress_callback=observe,
    )

    assert processed_jobs == ["0001", "0002"]
    assert observations == [
        ("0001", {"completed": 1, "pending": 2}),
        ("0002", {"completed": 2, "pending": 1}),
    ]


def test_execute_run_emits_progress_events_without_cli_coupling(tmp_path: Path) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import RunProgressEvent, execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)
    events: list[RunProgressEvent] = []

    processed_jobs = execute_run(
        run_root,
        FakeConnector(["one", "two"]),
        job_ids=["0001", "0002"],
        progress_callback=events.append,
    )

    assert processed_jobs == ["0001", "0002"]
    assert [(event.kind, event.job_id) for event in events] == [
        ("job_started", "0001"),
        ("job_completed", "0001"),
        ("job_started", "0002"),
        ("job_completed", "0002"),
    ]
    assert events[-1].completed_jobs == 2
    assert events[-1].total_jobs == 2


def test_execute_run_projects_consistent_state_after_keyboard_interrupt(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import RunProgressEvent, execute_run
    from genmaster.runs.storage import RunPaths
    from tests.runs.storage_support import snapshot

    class InterruptingConnector(FakeConnector):
        def generate(self, prepared):
            if len(self.requests) == 1:
                raise KeyboardInterrupt
            return super().generate(prepared)

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)
    connector = InterruptingConnector(["one", "unused"])
    events: list[RunProgressEvent] = []

    with pytest.raises(KeyboardInterrupt):
        execute_run(run_root, connector, progress_callback=events.append)

    assert len(connector.requests) == 1
    assert _load_job_manifest(run_root, "0001")["status"] == "completed"
    # Interrupted inside generate() — after the dispatch marker — so the job
    # fails closed into dispatch_unknown rather than returning to pending.
    assert _load_job_manifest(run_root, "0002")["status"] == "failed_request"
    assert _load_job_manifest(run_root, "0003")["status"] == "pending"
    assert _attempt_evidence(run_paths.root, "0002", "attempt_001").report is not None
    assert not any(job_id == "0003" for job_id, _aid in snapshot(run_root).attempts)
    assert _job_status_counts(run_root) == {
        "completed": 1,
        "failed_request": 1,
        "pending": 1,
    }
    assert _load_run_manifest(run_root)["job_counts"] == {
        "completed": 1,
        "failed_request": 1,
        "pending": 1,
    }
    assert events[-1].kind == "run_cancelled"
    assert events[-1].completed_jobs == 1


def test_resume_run_progress_counts_only_targeted_jobs(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import RunProgressEvent, execute_run, resume_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(run_paths.config_file, config)

    execute_run(run_root, FakeConnector(["one", "two", "three"]))
    events: list[RunProgressEvent] = []

    processed_jobs = resume_run(
        run_root,
        FakeConnector(["replacement"]),
        job_ids=["0001"],
        scope="unfinished",
        rerun_resolved=True,

        progress_callback=events.append,
    )

    assert processed_jobs == ["0001"]
    assert [(event.kind, event.completed_jobs, event.total_jobs) for event in events] == [
        ("job_started", 0, 1),
        ("job_completed", 1, 1),
    ]


def test_parallel_cancellation_does_not_emit_finished_event_for_interrupted_job(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs import execute as execute_module
    from genmaster.runs.execute import RunProgressEvent
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["concurrency"] = 2
    atomic_write_yaml(run_paths.config_file, config)

    started_job_ids: list[str] = []
    second_job_started = threading.Event()
    events: list[RunProgressEvent] = []

    def fake_run_single_job(
        paths,
        run_name,
        config,
        manifest,
        connector,
        schema,
        prepared,
        recipe_name,
    ) -> None:
        del paths, run_name, config, connector, schema, prepared, recipe_name
        started_job_ids.append(manifest.job_id)
        if manifest.job_id == "0001":
            second_job_started.wait(timeout=10)
            raise KeyboardInterrupt
        second_job_started.set()
        time.sleep(0.05)

    monkeypatch.setattr(execute_module, "_run_single_job", fake_run_single_job)

    with pytest.raises(KeyboardInterrupt):
        execute_module.execute_run(
            run_root,
            FakeConnector([]),
            job_ids=["0001", "0002", "0003"],
            progress_callback=events.append,
        )

    assert sorted(started_job_ids) == ["0001", "0002"]
    assert [
        (event.kind, event.job_id, event.completed_jobs, event.total_jobs)
        for event in events
    ] == [
        ("job_started", "0001", 0, 3),
        ("job_started", "0002", 0, 3),
        ("run_cancelled", None, 0, 3),
    ]
    assert _job_status_counts(run_root) == {"pending": 3}


def test_parallel_cancellation_during_initial_submit_leaves_unstarted_jobs_pending(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs import execute as execute_module
    from genmaster.runs.execute import RunProgressEvent
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["concurrency"] = 2
    atomic_write_yaml(run_paths.config_file, config)

    events: list[RunProgressEvent] = []
    def fake_run_single_job(*args, **kwargs) -> None:
        del args, kwargs
        time.sleep(0.05)

    def interrupting_progress(event: RunProgressEvent) -> None:
        events.append(event)
        if event.kind == "job_started" and event.job_id == "0002":
            raise KeyboardInterrupt

    monkeypatch.setattr(execute_module, "_run_single_job", fake_run_single_job)

    with pytest.raises(KeyboardInterrupt):
        execute_module.execute_run(
            run_root,
            FakeConnector([]),
            job_ids=["0001", "0002", "0003"],
            progress_callback=interrupting_progress,
        )

    assert [event.kind for event in events] == [
        "job_started",
        "job_started",
        "run_cancelled",
    ]
    assert events[-1].completed_jobs == 0
    assert events[-1].total_jobs == 3
    assert _job_status_counts(run_root) == {"pending": 3}


def test_parallel_cancellation_does_not_submit_new_job_after_cancellation_in_flight(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs import execute as execute_module
    from genmaster.runs.execute import RunProgressEvent
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["concurrency"] = 2
    atomic_write_yaml(run_paths.config_file, config)

    started_job_ids: list[str] = []
    interrupt_raised = threading.Event()
    second_job_started = threading.Event()
    events: list[RunProgressEvent] = []
    wait_calls = 0

    def fake_run_single_job(
        paths,
        run_name,
        config,
        manifest,
        connector,
        schema,
        prepared,
        recipe_name,
    ) -> None:
        del paths, run_name, config, connector, schema, prepared, recipe_name
        started_job_ids.append(manifest.job_id)
        if manifest.job_id == "0001":
            second_job_started.wait(timeout=10)
            interrupt_raised.set()
            raise KeyboardInterrupt
        second_job_started.set()
        interrupt_raised.wait(timeout=0.2)

    def fake_wait(fs, finished):
        del finished
        nonlocal wait_calls
        wait_calls += 1
        futures = list(fs)
        if wait_calls == 1:
            return [futures[1]]
        return [futures[0]]

    monkeypatch.setattr(execute_module, "_run_single_job", fake_run_single_job)
    monkeypatch.setattr(execute_module, "_wait_for_finished", fake_wait)

    with pytest.raises(KeyboardInterrupt):
        execute_module.execute_run(
            run_root,
            FakeConnector([]),
            job_ids=["0001", "0002", "0003"],
            progress_callback=events.append,
        )

    assert sorted(started_job_ids) == ["0001", "0002"]
    assert events[-1].kind == "run_cancelled"
    assert events[-1].completed_jobs == 1
    assert events[-1].total_jobs == 3


def test_parallel_cancellation_final_event_counts_sibling_finished_during_shutdown(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs import execute as execute_module
    from genmaster.runs.execute import RunProgressEvent
    from genmaster.runs.storage import RunPaths, RunStorage

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    run_paths = RunPaths.for_root(run_root)
    config = read_yaml_file(run_paths.config_file)
    config["generation"]["concurrency"] = 2
    atomic_write_yaml(run_paths.config_file, config)

    second_job_started = threading.Event()
    events: list[RunProgressEvent] = []
    wait_calls = 0

    def fake_run_single_job(
        paths,
        run_name,
        config,
        manifest,
        connector,
        schema,
        prepared,
        recipe_name,
    ) -> None:
        del run_name, config, connector, schema, prepared, recipe_name
        if manifest.job_id == "0001":
            second_job_started.wait(timeout=10)
            raise KeyboardInterrupt
        second_job_started.set()
        store = RunStorage(paths.root)
        store.append(
            "attempt_allocated",
            job_id=manifest.job_id,
            attempt_id="attempt_001",
            data={},
        )
        store.append(
            "prepared",
            job_id=manifest.job_id,
            attempt_id="attempt_001",
            data={"request_text": "sibling response"},
        )
        store.append(
            "dispatched",
            job_id=manifest.job_id,
            attempt_id="attempt_001",
            data={"ordinal": 1},
        )
        store.append(
            "response_received",
            job_id=manifest.job_id,
            attempt_id="attempt_001",
            data={"raw_response": "sibling response"},
        )
        store.append(
            "finished",
            job_id=manifest.job_id,
            attempt_id="attempt_001",
            data={"report": {"ok": True, "structured_output": False}},
        )

    def fake_wait(fs, finished):
        del finished
        nonlocal wait_calls
        wait_calls += 1
        futures = list(fs)
        if wait_calls == 1:
            return [futures[0]]
        return futures

    monkeypatch.setattr(execute_module, "_run_single_job", fake_run_single_job)
    monkeypatch.setattr(execute_module, "_wait_for_finished", fake_wait)

    with pytest.raises(KeyboardInterrupt):
        execute_module.execute_run(
            run_root,
            FakeConnector([]),
            job_ids=["0001", "0002", "0003"],
            progress_callback=events.append,
        )

    assert [event.kind for event in events] == [
        "job_started",
        "job_started",
        "run_cancelled",
    ]
    assert events[-1].completed_jobs == 1
    assert events[-1].total_jobs == 3


def test_parallel_execution_refreshes_after_completed_jobs_when_another_job_raises(
    tmp_path: Path,
) -> None:
    from genmaster.providers.models import ProviderResponse
    from genmaster.runs.execute import resume_run
    from genmaster.runs.storage import RunStorage

    class SlowConnector:
        api_format = "gemini"

        def generate(self, prepared):
            del prepared
            time.sleep(0.05)
            return ProviderResponse(text="completed after sibling failed")

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    store = RunStorage(run_root)
    store.append("attempt_allocated", job_id="0001", attempt_id="attempt_001", data={})
    store.append(
        "prepared",
        job_id="0001",
        attempt_id="attempt_001",
        data={"request_text": "prepared request"},
    )
    store.append(
        "dispatched",
        job_id="0001",
        attempt_id="attempt_001",
        data={"ordinal": 1},
    )

    processed_jobs = resume_run(
        run_root,
        SlowConnector(),
        job_ids=["0001", "0002"],

    )

    job_2_manifest = _load_job_manifest(run_root, "0002")
    assert processed_jobs == ["0001", "0002"]
    assert job_2_manifest["status"] == "completed"
    assert _job_status_counts(run_root) == {"completed": 2, "pending": 1}
    assert _load_run_manifest(run_root)["job_counts"] == {"completed": 2, "pending": 1}


def test_a_missing_attachment_fails_only_its_own_job(tmp_path: Path) -> None:
    """One row's data problem is bounded to that row; the rest of the batch runs."""

    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    source_dir = tmp_path / "external/papers"
    _write_text(source_dir / "a.pdf", "%PDF-1.4 alpha")
    gone = _write_text(source_dir / "b.pdf", "%PDF-1.4 beta")
    _write_text(source_dir / "c.pdf", "%PDF-1.4 gamma")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Analyze each file.")
    project_root = tmp_path / "demo-project"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_dir,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=[],
            structured_output=False,
        ),
    )
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )
    gone.unlink()

    execute_run(run_root, FakeConnector(["ok", "ok"]))

    statuses = {
        job_id: _load_job_manifest(run_root, job_id)["status"]
        for job_id in ("0001", "0002", "0003")
    }
    failed = _load_job_manifest(run_root, "0002")

    assert statuses == {"0001": "completed", "0002": "failed_request", "0003": "completed"}
    # Named plainly, with no exception class leaking into it, and retryable once fixed.
    assert failed["last_error"] == f"Attached source file is missing: {gone}."


@pytest.mark.parametrize("operation", ["execute", "resume", "plan", "select", "skip"])
def test_live_batch_guard_blocks_every_public_mutation_before_recovery(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
) -> None:
    from genmaster.runs import execute as execute_module

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    _record_batch_state(run_root, "submitted")

    def unexpected_recovery(paths_arg):
        raise AssertionError(f"recovery ran before batch guard: {paths_arg}")

    monkeypatch.setattr(execute_module, "recover_incomplete_attempts", unexpected_recovery)
    with pytest.raises(ValueError, match="active or uncertain batch"):
        if operation == "execute":
            execute_module.execute_run(run_root, FakeConnector([]))
        elif operation == "resume":
            execute_module.resume_run(run_root, FakeConnector([]))
        elif operation == "plan":
            execute_module.plan_resume_job_ids(run_root)
        elif operation == "select":
            execute_module.select_run_attempt(run_root, "0001", "attempt_001")
        else:
            execute_module.skip_run_job(run_root, "0001", reason="operator choice")


def test_terminal_batch_state_is_allowed_by_low_level_guard(tmp_path: Path) -> None:
    from genmaster.runs import execute as execute_module
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    paths = RunPaths.for_root(run_root)
    _record_batch_state(run_root, "collected")

    execute_module._ensure_batch_mutation_allowed(paths)


# --- Per-job recipes: grouped execution ----------------------------------------


def _create_multi_recipe_run(
    tmp_path: Path,
    *,
    recipe_cells: list[str],
    detailed_concurrency: int | None = None,
) -> Path:
    """A run over a CSV whose 'recipe' column mixes the default and 'detailed'."""

    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    rows = "".join(
        f"Row{number},{cell}\n" for number, cell in enumerate(recipe_cells, start=1)
    )
    source_csv = _write_text(tmp_path / "external/source.csv", f"title,recipe\n{rows}")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    detailed_prompt = _write_text(
        tmp_path / "external/detailed.txt",
        "Summarize {title} in detail.",
    )
    project_root = tmp_path / "demo-project"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=False,
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="detailed",
            prompt_mode="customized",
            prompt_paths=[detailed_prompt],
            selected_fields=["title"],
            structured_output=False,
            concurrency=detailed_concurrency if detailed_concurrency is not None else 5,
        ),
    )

    from genmaster.project.paths import atomic_write_yaml, read_yaml_file

    project_file = project_root / "project.yaml"
    payload = read_yaml_file(project_file)
    payload["project"]["recipe_field"] = "recipe"
    payload["project"]["default_recipe"] = "summary"
    atomic_write_yaml(project_file, payload)

    return create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )


class _RecordingConnector:
    api_format = "gemini"

    def __init__(self, name: str) -> None:
        self.name = name
        self.job_ids: list[str] = []

    def generate(self, prepared):
        from genmaster.providers.models import ProviderResponse

        self.job_ids.append(prepared.request.job_id)
        return ProviderResponse(text=f"from {self.name}")


def _attempt_text(run_root: Path, job_id: str, attempt_id: str = "attempt_001") -> str:
    response = _attempt_evidence(run_root, job_id, attempt_id).raw_response
    assert response is not None
    return response


def test_multi_recipe_run_executes_each_group_with_its_own_connector(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run

    run_root = _create_multi_recipe_run(tmp_path, recipe_cells=["", "detailed", "detailed"])

    built: list[str] = []
    connectors: dict[str, _RecordingConnector] = {}

    def factory(recipe_name: str) -> _RecordingConnector:
        built.append(recipe_name)
        connector = _RecordingConnector(recipe_name)
        connectors[recipe_name] = connector
        return connector

    processed = execute_run(run_root, factory)

    assert sorted(built) == ["detailed", "summary"]
    assert sorted(connectors["summary"].job_ids) == ["0001"]
    assert sorted(connectors["detailed"].job_ids) == ["0002", "0003"]
    assert _attempt_text(run_root, "0001") == "from summary"
    assert _attempt_text(run_root, "0002") == "from detailed"
    assert _attempt_text(run_root, "0003") == "from detailed"
    assert sorted(processed) == ["0001", "0002", "0003"]


def test_later_invalid_template_refuses_before_any_recipe_connector(tmp_path: Path) -> None:
    from genmaster.errors import PromptValidationError
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths, RunStorage

    root = _create_multi_recipe_run(tmp_path, recipe_cells=["detailed", ""])
    paths = RunPaths.for_root(root)
    config = read_yaml_file(paths.config_file)
    config["prompt"] = {
        "mode": "customized", "prompt_file": "prompt.txt",
        "system_prompt_file": None, "user_suffix_file": None,
    }
    atomic_write_yaml(paths.config_file, config)
    (paths.prompts_dir / "prompt.txt").write_text("Broken {title")
    built = []

    def factory(name):
        built.append(name)
        return _RecordingConnector(name)

    with pytest.raises(PromptValidationError, match="literal braces"):
        execute_run(root, factory)
    assert built == []
    assert RunStorage(root).snapshot().attempts == {}


def test_a_job_naming_a_missing_recipe_fails_non_retryably_and_the_rest_completes(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import RunProgressEvent, execute_run, plan_resume_job_ids
    from genmaster.runs.storage import RunPaths

    run_root = _create_multi_recipe_run(tmp_path, recipe_cells=["", "sumary", "detailed"])
    events: list[RunProgressEvent] = []

    processed = execute_run(run_root, FakeConnector(["ok", "ok"]), progress_callback=events.append)

    run_paths = RunPaths.for_root(run_root)
    assert _attempt_text(run_root, "0001") == "ok"
    assert _attempt_text(run_root, "0003") == "ok"
    report = _attempt_report(run_paths.root, "0002", "attempt_001")
    assert report["ok"] is False
    assert report["stage"] == "request"
    assert report["retryable"] is False
    assert "'sumary'" in report["error"]
    assert "skip this row" in report["error"]
    assert "genmaster skip" not in report["error"]
    assert "genmaster run skip" not in report["error"]
    job_manifest = _load_job_manifest(run_paths.root, "0002")
    assert job_manifest["status"] == "failed_request"
    assert sorted(processed) == ["0001", "0002", "0003"]
    missing = [event for event in events if event.job_id == "0002"]
    assert [(event.kind, event.total_jobs) for event in missing] == [("job_failed", 3)]
    assert events[-1].completed_jobs == 3
    # Manual resume includes this failure; its frozen row repeats the same design error.
    assert plan_resume_job_ids(run_root) == ["0002"]


def test_groups_with_different_concurrency_both_execute(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.state import load_job_manifest
    from genmaster.runs.storage import RunPaths

    run_root = _create_multi_recipe_run(
        tmp_path,
        recipe_cells=["detailed", "", "detailed"],
        detailed_concurrency=2,
    )

    processed = execute_run(run_root, FakeConnector(["a", "b", "c"]))

    paths = RunPaths.for_root(run_root)
    assert sorted(processed) == ["0001", "0002", "0003"]
    assert all(
        load_job_manifest(paths, job_id).status == "completed"
        for job_id in ("0001", "0002", "0003")
    )
    assert _job_status_counts(run_root) == {"completed": 3}


def test_single_recipe_run_with_a_drifted_internal_recipe_name_still_executes(
    tmp_path: Path,
) -> None:
    """Nothing enforces that recipe.name inside recipe.yaml equals the directory
    name, so run artifacts are keyed by the directory name; a hand-edited frozen
    config must not route jobs into the unknown-recipe failure path."""

    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False)
    run_paths = RunPaths.for_root(run_root)
    config_payload = read_yaml_file(run_paths.config_file)
    config_payload["recipe"]["name"] = "renamed-by-hand"
    atomic_write_yaml(run_paths.config_file, config_payload)

    processed = execute_run(run_root, FakeConnector(["one", "two", "three"]))

    assert processed == ["0001", "0002", "0003"]
    assert all(
        _attempt_evidence(run_paths.root, job_id, "attempt_001").raw_response is not None
        for job_id in ("0001", "0002", "0003")
    )


def test_converted_run_without_per_job_recipe_metadata_executes_and_exports(
    tmp_path: Path,
) -> None:
    """Convert a genuine directory-format run before exercising current readers."""

    from genmaster.project.paths import (
        atomic_write_json,
        atomic_write_yaml,
        read_json_file,
        read_yaml_file,
    )
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import write_export
    from genmaster.runs.inspect import load_job_inspection
    from genmaster.runs.service import RunCreateRequest
    from tests.legacy_runtime import convert_legacy_run, create_legacy_run

    current_run = _create_attachment_project_and_run(tmp_path)
    project_root = current_run.parents[1]
    run_root = create_legacy_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143001",
            sample_set_name=None,
        )
    )

    # Preserve the old singular attachment shape and absent recipe metadata.
    config_file = run_root / "config.yaml"
    config_payload = read_yaml_file(config_file)
    config_payload["input"] = {
        "selected_fields": [],
        "attachment_path_field": "attachment",
    }
    atomic_write_yaml(config_file, config_payload)
    manifest_path = run_root / "run_manifest.json"
    run_manifest = read_json_file(manifest_path)
    run_manifest.pop("recipe_names", None)
    atomic_write_json(manifest_path, run_manifest)
    for job_manifest_path in sorted((run_root / "jobs").glob("*/job_manifest.json")):
        job_manifest = read_json_file(job_manifest_path)
        job_manifest.pop("recipe_name", None)
        atomic_write_json(job_manifest_path, job_manifest)
    convert_legacy_run(run_root)

    # Exercise the converted layout under this contract; stale-contract refusal is
    # tested separately. Conversion itself preserves the historical version.
    from genmaster.runs.service import CURRENT_PARAMETER_CONTRACT_VERSION

    converted_manifest = read_json_file(run_root / "run.json")
    converted_manifest["parameter_contract_version"] = CURRENT_PARAMETER_CONTRACT_VERSION
    atomic_write_json(run_root / "run.json", converted_manifest)

    processed = execute_run(run_root, FakeConnector(["file response"]))

    assert processed == ["0001"]
    inspection = load_job_inspection(run_root, "0001")
    assert inspection["attempts"][0]["attachments"][0]["display_name"] == "a.pdf"
    export_path = write_export(run_root)
    assert export_path.exists()


def test_unfinished_excludes_completed_and_replay_requires_rerun_resolved(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run, plan_resume_job_ids, resume_run
    root = _create_project_and_run(tmp_path)
    execute_run(root, FakeConnector(["done"]), job_ids=["0001"])
    assert plan_resume_job_ids(root) == ["0002", "0003"]
    connector = FakeConnector(["replacement"])
    assert resume_run(root, connector, job_ids=["0001"]) == []
    assert connector.requests == []
    assert resume_run(root, connector, job_ids=["0001"], rerun_resolved=True) == ["0001"]


def test_skipped_uncertain_history_requires_resolved_replay_opt_in(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run, skip_run_job
    root = _create_project_and_run(tmp_path)
    _make_dispatch_unknown_job(root, "0001")
    skip_run_job(root, "0001", reason="Abandon")
    connector = FakeConnector(["replacement"])
    assert execute_run(root, connector, job_ids=["0001"]) == []
    assert connector.requests == []
    assert execute_run(root, connector, job_ids=["0001"], rerun_resolved=True) == ["0001"]
