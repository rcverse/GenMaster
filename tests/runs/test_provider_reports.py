"""Provider reports persist as response evidence and derive read-time findings."""

from pathlib import Path
from typing import Any

import pytest

from genmaster.errors import ProviderPermanentError
from genmaster.project.paths import atomic_write_yaml, read_yaml_file
from genmaster.providers.models import ProviderResponse
from genmaster.runs.execute import execute_run
from genmaster.runs.inspect import load_job_inspection, load_run_inspection
from genmaster.runs.storage import RunPaths, RunStorage
from tests.runs.test_inspect import _create_structured_run


class _Connector:
    api_format = "openai-responses"

    def __init__(self, responses: list[ProviderResponse | Exception]) -> None:
        self._responses = list(responses)

    def generate(self, prepared) -> ProviderResponse:
        del prepared
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


def _responses_run(tmp_path: Path, **generation: Any) -> Path:
    run_root = _create_structured_run(tmp_path)
    config_path = RunPaths.for_root(run_root).config_file
    config = read_yaml_file(config_path)
    config["generation"].update(
        {
            "api_format": "openai-responses",
            "model": "requested-model",
            "concurrency": 1,
            **generation,
        }
    )
    atomic_write_yaml(config_path, config)
    return run_root


def test_failed_validation_keeps_report_and_run_summary_exposes_partial_coverage(
    tmp_path: Path,
) -> None:
    report = {
        "served_model": "other-model",
        "usage": {"input_tokens": 3, "output_tokens": 5, "reasoning_tokens": 0},
        "applied_settings": {"max_output_tokens": 4, "temperature": 0.2},
    }
    run_root = _responses_run(tmp_path, extra_body={"max_output_tokens": 4})

    execute_run(
        run_root,
        _Connector(
            [
                ProviderResponse(text='{"summary":"ok"}'),
                ProviderResponse(text='{"summary":42}', provider_report=report),
                ProviderPermanentError("provider rejected the row"),
            ]
        ),
    )

    snapshot = RunStorage(run_root).snapshot()
    first = snapshot.attempts[("0001", "attempt_001")]
    failed = snapshot.attempts[("0002", "attempt_001")]
    request_failure = snapshot.attempts[("0003", "attempt_001")]
    assert first.provider_report is None
    assert failed.raw_response == '{"summary":42}'
    assert failed.provider_report == report
    assert request_failure.provider_report is None
    received = next(
        event
        for event in snapshot.events
        if event.event == "response_received" and event.job_id == "0002"
    )
    assert received.data["provider_report"] == report

    job = load_job_inspection(run_root, "0002")
    attempt = job["attempts"][0]
    assert attempt["provider_report"] == report
    assert attempt["provider_mismatches"] == [
        "served_model: sent requested-model; provider reported other-model",
        "output_tokens: sent max_output_tokens 4; provider reported 5",
    ]

    run = load_run_inspection(run_root)
    assert run["provider_report_summary"] == {
        "attempt_count": 3,
        "reported_attempt_count": 1,
        "missing_attempt_count": 2,
        "usage_totals": {
            "input_tokens": {
                "total": 3,
                "reported_attempt_count": 1,
                "missing_attempt_count": 2,
            },
            "output_tokens": {
                "total": 5,
                "reported_attempt_count": 1,
                "missing_attempt_count": 2,
            },
            "reasoning_tokens": {
                "total": 0,
                "reported_attempt_count": 1,
                "missing_attempt_count": 2,
            },
        },
        "mismatching_row_count": 1,
    }


def test_reported_settings_compare_only_where_the_request_sent_a_value(tmp_path: Path) -> None:
    run_root = _responses_run(
        tmp_path,
        thinking_level="high",
        extra_body={"max_output_tokens": 4},
    )
    report = {
        "served_model": "requested-model",
        "applied_settings": {
            "reasoning.effort": "low",
            "text.format.type": "json_schema",
            "text.format.strict": False,
            "max_output_tokens": 4,
            # The server may report a default for a setting the request omitted.
            "temperature": 0.2,
        },
    }

    execute_run(
        run_root,
        _Connector(
            [ProviderResponse(text='{"summary":"ok"}', provider_report=report)]
        ),
        job_ids=["0001"],
    )

    attempt = load_job_inspection(run_root, "0001")["attempts"][0]
    assert attempt["provider_report"] == report
    assert attempt["provider_mismatches"] == [
        "reasoning.effort: sent high; provider reported low"
    ]


def test_repeated_inspection_reads_derive_without_double_counting(tmp_path: Path) -> None:
    report = {"usage": {"input_tokens": 2, "output_tokens": 3}}
    run_root = _responses_run(tmp_path)
    execute_run(
        run_root,
        _Connector([ProviderResponse(text='{"summary":"ok"}', provider_report=report)]),
        job_ids=["0001"],
    )

    first = load_run_inspection(run_root)["provider_report_summary"]
    second = load_run_inspection(run_root)["provider_report_summary"]

    assert first == second
    assert first["usage_totals"]["output_tokens"]["total"] == 3
    assert first["reported_attempt_count"] == 1


@pytest.mark.parametrize("limit_field", ["max_tokens", "max_completion_tokens"])
def test_chat_native_extra_limit_is_compared_with_reported_output(
    tmp_path: Path, limit_field: str,
) -> None:
    run_root = _responses_run(tmp_path, extra_body={limit_field: 4})
    config_path = RunPaths.for_root(run_root).config_file
    config = read_yaml_file(config_path)
    config["generation"]["api_format"] = "openai-chat"
    atomic_write_yaml(config_path, config)
    connector = _Connector([
        ProviderResponse(
            text='{"summary":"ok"}', provider_report={"usage": {"output_tokens": 5}},
        ),
    ])
    connector.api_format = "openai-chat"

    execute_run(run_root, connector, job_ids=["0001"])

    evidence = RunStorage(run_root).snapshot().attempts[("0001", "attempt_001")]
    assert evidence.request is not None
    assert evidence.request["parameters"][limit_field] == 4
    attempt = load_job_inspection(run_root, "0001")["attempts"][0]
    assert attempt["provider_mismatches"] == [
        f"output_tokens: sent {limit_field} 4; provider reported 5",
    ]
    summary = load_run_inspection(run_root)["provider_report_summary"]
    assert summary["mismatching_row_count"] == 1


def test_unselected_attempt_reports_sum_once_and_mismatch_rows_count_once(
    tmp_path: Path,
) -> None:
    run_root = _responses_run(tmp_path)
    reports = [
        {
            "served_model": "older-model",
            "usage": {"input_tokens": 1, "output_tokens": 2},
        },
        {
            "served_model": "newer-model",
            "usage": {"input_tokens": 3, "output_tokens": 4},
        },
    ]

    execute_run(
        run_root,
        _Connector([ProviderResponse(text='{"summary":"old"}', provider_report=reports[0])]),
        job_ids=["0001"],
    )
    execute_run(
        run_root,
        _Connector([ProviderResponse(text='{"summary":"new"}', provider_report=reports[1])]),
        job_ids=["0001"],
        rerun_resolved=True,
    )

    job = load_job_inspection(run_root, "0001")
    assert [attempt["provider_report"] for attempt in job["attempts"]] == reports
    assert all(
        len(attempt["provider_mismatches"]) == 1 for attempt in job["attempts"]
    )
    summary = load_run_inspection(run_root)["provider_report_summary"]
    assert summary["usage_totals"]["input_tokens"]["total"] == 4
    assert summary["usage_totals"]["output_tokens"]["total"] == 6
    assert summary["mismatching_row_count"] == 1


def test_collection_reentry_cannot_replace_an_immutable_provider_report(tmp_path: Path) -> None:
    import pytest

    from genmaster.runs.execute import finalize_attempt
    from genmaster.runs.state import load_run_recipe_configs

    run_root = _responses_run(tmp_path)
    execute_run(
        run_root,
        _Connector(
            [
                ProviderResponse(
                    text='{"summary":"ok"}',
                    provider_report={"served_model": "first-model"},
                )
            ]
        ),
        job_ids=["0001"],
    )
    snapshot = RunStorage(run_root).snapshot()
    evidence = snapshot.attempts[("0001", "attempt_001")]
    manifest = next(job for job in snapshot.jobs if job.job_id == "0001")
    configs = load_run_recipe_configs(RunPaths.for_root(run_root))

    with pytest.raises(ValueError, match="immutable received evidence"):
        finalize_attempt(
            RunPaths.for_root(run_root),
            configs["summary"],
            manifest,
            attempt_id="attempt_001",
            next_version=1,
            schema=None,
            prior_evidence=evidence,
            raw_response=evidence.raw_response,
            provider_report={"served_model": "changed-model"},
        )


@pytest.mark.parametrize(
    ("sent", "served", "same"),
    [
        ("gpt-4o", "gpt-4o", True),
        ("gpt-4o", "gpt-4o-2024-08-06", True),
        ("claude-haiku-4-5", "claude-haiku-4-5-20251001", True),
        ("gpt-4", "gpt-4-0613", True),
        ("gemini-3.8-flash", "gemini-3.8-flash-001", True),
        ("gemini-flash-latest", "gemini-flash-preview-09-2025", False),
        ("gemini-flash-preview", "gemini-flash-preview-09-2025", True),
        ("gemini-pro-preview", "models/gemini-pro-preview-05-06", True),
        ("models/gemini-3.8-flash", "gemini-3.8-flash", True),
        ("mistral-large-latest", "mistral-large-2411", True),
        ("m-latest", "m-latest-001", True),
        ("m", "m-2019-12-31", True),
        # Another model, however close its name, or a number that is no date.
        ("m", "m-4096", False),
        ("m", "m-20260230", False),
        ("m", "m-2048", False),
        ("m", "m-19990101", False),
        ("claude-opus-5", "claude-opus-5-6", False),
        ("gpt-4o", "gpt-4o-mini", False),
        ("gpt-4o", "gpt-4o-mini-2024-07-18", False),
        ("gpt-4o-2024-08-06", "gpt-4o-2024-11-20", False),
        ("gpt-4o-2024-08-06", "gpt-4o", False),
        ("gemini-3", "gemini-3.5", False),
        ("model", "model-20-40", False),
        ("a.b", "axb-001", False),
    ],
)
def test_only_a_date_or_a_three_digit_version_makes_it_the_same_model(
    sent: str, served: str, same: bool
) -> None:
    from genmaster.runs.inspect import provider_report_mismatches
    from genmaster.runs.models import AttemptEvidence

    evidence = AttemptEvidence("0001", "attempt_001")
    evidence.request = {"model": sent}
    evidence.provider_report = {"served_model": served}
    expected = [] if same else [f"served_model: sent {sent}; provider reported {served}"]
    assert provider_report_mismatches(evidence) == expected
