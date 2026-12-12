"""S0b failed-state projection and billing-risk evidence, without provider spend."""

import pytest

from genmaster.errors import (
    ProviderAmbiguousError,
    ProviderPermanentError,
    ProviderResponseError,
    ProviderRetryableResponseError,
    ProviderTransientError,
)
from genmaster.runs.execute import execute_run
from genmaster.runs.models import AttemptEvidence
from genmaster.runs.storage import RunStorage
from tests.runs.storage_support import attempt, snapshot
from tests.runs.test_failure_limits import make_run


class Connector:
    api_format = "gemini"

    def __init__(self, errors):
        self.errors = iter(errors)
        self.calls = 0

    def generate(self, prepared):
        self.calls += 1
        raise next(self.errors)


def error_for(status):
    class HTTPError(Exception):
        status_code = status

    error = (
        ProviderPermanentError("declined") if status == 400 else ProviderAmbiguousError("uncertain")
    )
    error.__cause__ = HTTPError("status")
    return error


@pytest.mark.parametrize(
    "error,billed",
    [
        (ProviderTransientError("connect"), False),
        (error_for(400), False),
        (ProviderRetryableResponseError("rate limited", status_code=429, retry_after=None), False),
        (ProviderRetryableResponseError("overloaded", status_code=503, retry_after=1), True),
        (error_for(408), True),
        (error_for(409), True),
        (error_for(425), True),
        (error_for(500), True),
        (error_for(502), True),
        (error_for(503), True),
        (error_for(504), True),
        (ProviderResponseError("unreadable reply"), True),
        (ProviderAmbiguousError("read timeout"), True),
    ],
)
def test_every_failed_attempt_projects_failed_request_and_billing_risk(
    tmp_path, monkeypatch, error, billed
):
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.storage import RunPaths

    root = make_run(tmp_path, rows=1)
    config_path = RunPaths.for_root(root).config_file
    config = read_yaml_file(config_path)
    config["generation"]["retry_count"] = 0
    atomic_write_yaml(config_path, config)
    connector = Connector([error])
    execute_run(root, connector)
    assert connector.calls == 1
    assert snapshot(root).run.job_counts == {"failed_request": 1}
    evidence = attempt(root, "0001", "attempt_001")
    assert evidence.projected_report()["possibly_billed"] is billed


def test_uncertain_try_survives_final_unsent_failure(tmp_path, monkeypatch):
    from genmaster.runs import execute

    monkeypatch.setattr(execute, "_wait_before_call", lambda stop, delay=0: True)
    root = make_run(tmp_path, rows=1)
    connector = Connector(
        [
            ProviderRetryableResponseError("overload", status_code=503, retry_after=1),
            ProviderTransientError("connect"),
            ProviderTransientError("connect"),
            ProviderTransientError("connect"),
        ]
    )
    execute_run(root, connector)
    assert connector.calls == 4
    evidence = attempt(root, "0001", "attempt_001")
    assert evidence.projected_report()["possibly_billed"] is True


def test_crash_projection_keeps_raw_dispatch_stage_and_risk():
    before = AttemptEvidence("0001", "attempt_001")
    assert before.projected_report()["stage"] == "cancelled"
    assert before.projected_report()["possibly_billed"] is False
    after = AttemptEvidence("0001", "attempt_001", dispatches=[{"ordinal": 1}])
    assert after.projected_report()["stage"] == "dispatch"
    assert after.projected_report()["possibly_billed"] is True


def test_resume_selects_every_failure_counts_distinct_limited_rows_and_full_history(tmp_path):
    from genmaster.app.runs import plan_resume_run_jobs
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.storage import RunPaths

    root = make_run(tmp_path, rows=3)
    path = RunPaths.for_root(root).config_file
    config = read_yaml_file(path)
    config["generation"]["retry_count"] = 0
    atomic_write_yaml(path, config)
    execute_run(root, Connector([ProviderAmbiguousError("read timeout")]), job_ids=["0001"])
    execute_run(root, Connector([ProviderTransientError("connect")]), job_ids=["0001"])
    execute_run(root, Connector([error_for(400)]), job_ids=["0002"])
    plan = plan_resume_run_jobs(root.parents[1], run_name=root.name, job_ids=None)
    assert plan.target_job_ids == ["0001", "0002", "0003"]
    assert plan.possibly_billed_count == 1
    assert sum(plan.failure_reason_counts.values()) == 2
    assert plan.failure_reason_counts["rejected"] == 1
    selected = plan_resume_run_jobs(
        root.parents[1],
        run_name=root.name,
        job_ids=["0001", "0001", "0002"],
        limit=1,
    )
    assert selected.target_job_ids == ["0001"]
    assert selected.possibly_billed_count == 1
    pending = plan_resume_run_jobs(
        root.parents[1], run_name=root.name, job_ids=None, scope="pending"
    )
    assert pending.target_job_ids == ["0003"]
    assert pending.possibly_billed_count == 0
    assert pending.failure_reason_counts == {}


def test_converted_unknown_status_is_projected_as_failed_request(tmp_path):
    root = make_run(tmp_path, rows=1)
    RunStorage(root).append(
        "converted_job_state",
        job_id="0001",
        origin="converted",
        data={"status": "dispatch_unknown"},
    )
    assert snapshot(root).run.job_counts == {"failed_request": 1}


def test_all_failure_reasons_have_explicit_coverage():
    from genmaster.runs.models import failure_reason

    assert failure_reason({"stage": "validation"}) == "invalid_answer"
    assert failure_reason({"operational_error": {"provider_status_code": 400}}) == "rejected"
    assert failure_reason({"operational_error": {"provider_status_code": 429}}) == "rate_limited"
    assert (
        failure_reason({"operational_error": {"provider_error_type": "ReadTimeout"}}) == "timed_out"
    )
    assert failure_reason({"stage": "dispatch"}) == "other"


def test_upload_503_before_generation_is_not_possibly_billed(tmp_path):
    from genmaster.errors import ProviderUploadError

    class UploadStatus(Exception):
        status_code = 503

    error = ProviderUploadError("upload failed before generation")
    error.__cause__ = UploadStatus("unavailable")
    root = make_run(tmp_path, rows=1)
    execute_run(root, Connector([error]))
    report = attempt(root, "0001", "attempt_001").projected_report()
    assert report["operational_error"]["dispatch_certainty"] == "not_sent"
    assert report["possibly_billed"] is False
