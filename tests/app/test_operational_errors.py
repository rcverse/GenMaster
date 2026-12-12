"""Operational evidence must survive typed conversion and durable execution."""

from dataclasses import asdict

import pytest

from genmaster.app import runs
from genmaster.errors import (
    ProviderAmbiguousError,
    ProviderPermanentError,
    ProviderResponseError,
    ProviderRetryableResponseError,
    ProviderTransientError,
)
from genmaster.operational import operational_error
from tests.app.test_runs import (
    _batch_status,
    _create_batch_submitted_run,
    _create_project,
    _create_run,
    _FakeBatchConnector,
)


@pytest.fixture(autouse=True)
def _skip_retry_backoff(skip_retry_backoff: None) -> None:
    pass


@pytest.mark.parametrize(
    "error,subtype,certainty,safety",
    [
        (ProviderTransientError("connect refused"), "transient", "not_sent", "resend_safe"),
        (ProviderAmbiguousError("reply lost"), "ambiguous", "unknown", "requires_approval"),
        (
            ProviderResponseError("unusable response"),
            "response",
            "response_received",
            "requires_approval",
        ),
        (ProviderPermanentError("rejected"), "permanent", "response_received", "not_retryable"),
    ],
)
def test_provider_terminal_conversion_preserves_subtype(error, subtype, certainty, safety):
    converted = runs._expected_app_error(error)
    assert converted.code == "provider_failure"
    assert converted.operational_error is not None
    evidence = asdict(converted.operational_error)
    assert evidence["provider_subtype"] == subtype
    assert evidence["dispatch_certainty"] == certainty
    assert evidence["retry_safety"] == safety


def test_retryable_provider_reply_preserves_receipt_status_cause_and_delay() -> None:
    cause = RuntimeError("service unavailable")
    try:
        raise ProviderRetryableResponseError(
            "service unavailable", status_code=503, retry_after=120
        ) from cause
    except ProviderRetryableResponseError as error:
        evidence = operational_error(error, job="0001")

    assert evidence.provider_subtype == "retryable_response"
    assert evidence.dispatch_certainty == "response_received"
    assert evidence.retry_safety == "bounded_retry"
    assert evidence.provider_error_type == "RuntimeError"
    assert evidence.provider_status_code == 503
    assert evidence.provider_retry_after == 120
    assert evidence.required_permission is None


@pytest.mark.parametrize(
    "error,subtype,certainty,safety",
    [
        (ProviderTransientError("connect refused"), "transient", "not_sent", "resend_safe"),
        (ProviderAmbiguousError("reply lost"), "ambiguous", "unknown", "requires_approval"),
        (
            ProviderResponseError("unusable response"),
            "response",
            "response_received",
            "requires_approval",
        ),
        (ProviderPermanentError("rejected"), "permanent", "response_received", "not_retryable"),
        (RuntimeError("unknown failure"), "unexpected", "unknown", "requires_approval"),
    ],
)
def test_sync_failure_evidence_survives_report_progress_and_inspect(
    tmp_path, monkeypatch, error, subtype, certainty, safety
):
    from tests.app._run_storage import snapshot

    project = _create_project(tmp_path)
    root = _create_run(project, run_name="evidence", run_type="production")

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            raise error

    monkeypatch.setattr(runs, "verify_generation_preflight", lambda **kwargs: None)
    monkeypatch.setattr(runs, "_prepare_run_execution", lambda *a, **kw: lambda name: Connector())
    plan = runs.plan_resume(
        runs.ResumeRunRequest(tmp_path / "genmaster", "demo", root.name, job_ids=["0001"])
    )
    events = []
    runs.execute_resume(plan, events.append)
    evidence_row = snapshot(root).attempts[("0001", "attempt_001")]
    report = evidence_row.report
    assert report is not None
    evidence = report["operational_error"]
    assert evidence["provider_subtype"] == subtype
    assert evidence["dispatch_certainty"] == certainty
    assert evidence["retry_safety"] == safety
    assert (evidence["project"], evidence["run"], evidence["job"]) == ("demo", "evidence", "0001")
    assert evidence["required_permission"] is None
    inspected = runs.inspect_run(
        runs.InspectRunRequest(tmp_path / "genmaster", "demo", root.name, "0001")
    ).inspection
    assert isinstance(inspected, runs.JobInspectionView)
    assert inspected.attempts[0].operational_error is not None
    assert asdict(inspected.attempts[0].operational_error) == evidence
    assert (
        asdict(next(event for event in events if event.kind == "job_failed").operational_error)
        == evidence
    )


def test_batch_ownership_error_carries_identity_without_message_guessing(tmp_path):
    root = _create_batch_submitted_run(tmp_path, _FakeBatchConnector())
    with pytest.raises(runs.AppError) as caught:
        runs.plan_resume(runs.ResumeRunRequest(tmp_path / "genmaster", "demo", root.name))
    error = caught.value
    assert error.code == "active_or_uncertain_batch"
    assert error.details["project"] == "demo"
    assert error.details["run"] == root.name
    assert error.operational_error is not None
    assert error.operational_error.batch_state == "submitted"
    assert (
        runs._expected_app_error(ValueError("batch submission uncertain wording")).code
        == "invalid_request"
    )


def test_old_attempt_has_no_invented_provider_subtype(tmp_path):
    from tests.app._run_storage import append_attempt

    project = _create_project(tmp_path)
    root = _create_run(project, run_name="old", run_type="production")
    append_attempt(
        root,
        "0001",
        dispatched=True,
        report={"ok": False, "stage": "dispatch", "retryable": False, "error": "old"},
        origin="converted",
    )
    inspected = runs.inspect_run(
        runs.InspectRunRequest(tmp_path / "genmaster", "demo", root.name, "0001")
    ).inspection
    assert isinstance(inspected, runs.JobInspectionView)
    assert inspected.attempts[0].operational_error is None


def test_batch_submission_error_preserves_respend_permission_and_subtype(tmp_path, monkeypatch):
    from tests.app._run_storage import snapshot

    _create_project(tmp_path)
    connector = _FakeBatchConnector()

    def lost_reply(*args, **kwargs):
        raise ProviderTransientError("connect failure during submission")

    connector.submit_batch = lost_reply
    monkeypatch.setattr(runs, "verify_generation_preflight", lambda **kwargs: None)
    monkeypatch.setattr(runs, "build_provider_connector", lambda *a, **kw: connector)
    result = runs.execute_run_start(
        runs.plan_run_start(
            runs.StartRunRequest(tmp_path / "genmaster", "demo", "summary", batch=True)
        )
    )
    assert result.batch is not None
    assert result.batch.operational_error is not None
    assert result.batch.state == "submission_unknown"
    persisted = snapshot(result.run_path).batch
    assert persisted is not None and persisted.operational_error is not None
    evidence = asdict(persisted.operational_error)
    assert evidence["provider_subtype"] == "transient"
    assert evidence["retry_safety"] == "requires_authorization"
    assert evidence["required_permission"] == "--abandon-batch --yes"
    assert asdict(result.batch.operational_error) == evidence


def test_failed_provider_poll_is_not_generation_resend_evidence(tmp_path, monkeypatch):
    connector = _FakeBatchConnector(get_script=[ProviderTransientError("status unavailable")])
    root = _create_batch_submitted_run(tmp_path, connector)
    monkeypatch.setattr(runs, "build_provider_connector", lambda *a, **kw: connector)
    result = runs.collect_run_batch(runs.RunRequest(tmp_path / "genmaster", "demo", root.name))
    evidence = result.reconciliation.operational_error
    assert evidence is not None
    assert evidence.provider_subtype == "transient"
    assert evidence.operation == "batch_status"
    assert evidence.retry_safety == "unavailable"
    assert evidence.required_permission is None


def test_wait_setup_failure_retains_structure_next_to_note(tmp_path, monkeypatch):
    root = _create_batch_submitted_run(tmp_path, _FakeBatchConnector())

    def rejected(*args, **kwargs):
        raise ProviderPermanentError("status client rejected")

    monkeypatch.setattr(runs, "build_provider_connector", rejected)
    result = runs.wait_for_batch_run(root, env_path=None)
    assert result.outcome == "permanent_failure"
    assert result.operational_error is not None
    assert result.operational_error.provider_subtype == "permanent"
    assert result.operational_error.project == "demo"
    assert result.operational_error.run == root.name
    assert result.operational_error.retry_safety == "unavailable"


def test_collection_failure_resume_returns_structured_paid_work_evidence(tmp_path, monkeypatch):
    from genmaster.runs import batch
    from genmaster.runs.storage import RunPaths
    from tests.app._run_storage import append_batch_state

    connector = _FakeBatchConnector(
        get_script=[_batch_status(raw_state="JOB_STATE_SUCCEEDED", state="SUCCEEDED",
                                 output_file_name="files/results")],
        results_text='{"key":"0001","response":{"text":"one"}}\n'
                     '{"key":"0002","response":{"text":"two"}}\n'
                     '{"key":"0003","response":{"text":"three"}}\n',
    )
    root = _create_batch_submitted_run(tmp_path, connector)
    paths = RunPaths.for_root(root)
    append_batch_state(root, state="collection_failed")

    def malformed(*args, **kwargs):
        raise ProviderResponseError("malformed preserved results")

    monkeypatch.setattr(batch, "_collect_batch_run", malformed)
    paths.batch_results_file.write_text("malformed")
    monkeypatch.setattr(runs, "build_provider_connector", lambda *a, **kw: connector)
    result = runs.collect_run_batch(runs.RunRequest(tmp_path / "genmaster", "demo", root.name))
    assert result.reconciliation.manifest is not None
    evidence = result.reconciliation.manifest.operational_error
    assert evidence is not None
    assert evidence.kind == "collection_failure"
    assert evidence.provider_subtype == "response"
    assert evidence.required_permission == "--abandon-batch --yes"
