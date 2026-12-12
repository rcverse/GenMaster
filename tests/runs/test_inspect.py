from pathlib import Path

import pytest


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


class FakeConnector:
    api_format = "gemini"

    def __init__(self, responses: list[str | Exception]) -> None:
        self._responses = responses

    def generate(self, prepared):
        from genmaster.providers.models import ProviderResponse

        del prepared
        if not self._responses:
            raise RuntimeError("No fake responses left.")
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return ProviderResponse(text=response)


def _accept_failed_validation(root: Path) -> None:
    from genmaster.runs.execute import select_run_attempt
    from tests.runs.storage_support import event_records, replace_event_records

    records = event_records(root)
    terminal = next(
        record
        for record in records
        if record["event"] == "finished"
        and record["job_id"] == "0001"
        and record["attempt_id"] == "attempt_002"
    )
    terminal["data"]["parsed_output"] = {"summary": 42}
    replace_event_records(root, records)
    select_run_attempt(root, "0001", "attempt_002", reason="Reviewed manually")


def _create_structured_run(tmp_path: Path) -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\nGamma,Third row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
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
            structured_output=True,
            schema_path=schema_path,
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


def _create_structured_run_with_custom_log_path(tmp_path: Path) -> Path:
    from genmaster.project.service import RecipeUpsertRequest, update_project_settings
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\nGamma,Third row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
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
            structured_output=True,
            schema_path=schema_path,
        ),
    )
    update_project_settings(project_root, file_path="logs/custom.log")
    return create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )


def test_load_run_inspection_summarizes_export_readiness_and_notable_jobs(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run, skip_run_job
    from genmaster.runs.inspect import load_run_inspection

    run_root = _create_structured_run(tmp_path)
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
    _accept_failed_validation(run_root)
    skip_run_job(run_root, "0002", reason="Not needed")

    inspection = load_run_inspection(run_root)

    assert inspection["run_name"] == "summary-production-20260319-143000"
    assert inspection["run_type"] == "production"
    assert inspection["recipe_name"] == "summary"
    assert inspection["log_path"].name == "run.log"
    assert inspection["accepted_jobs"] == 2
    assert inspection["required_jobs"] == 2
    assert inspection["export_ready_jobs"] == 2
    assert inspection["partial"] is False
    assert inspection["job_counts"]["failed_validation"] == 1
    assert inspection["job_counts"]["skipped"] == 1
    notable = {job["job_id"]: job for job in inspection["notable_jobs"]}
    assert notable["0001"]["selected_attempt"] == "attempt_002"
    assert notable["0001"]["selected_outcome"] == "failed_validation"
    assert notable["0002"]["status"] == "skipped"
    assert notable["0002"]["last_error"] == "Not needed"


def test_load_job_inspection_includes_attempt_history_and_override_context(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.inspect import load_job_inspection

    run_root = _create_structured_run(tmp_path)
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
    _accept_failed_validation(run_root)

    inspection = load_job_inspection(run_root, "0001")

    assert inspection["job_id"] == "0001"
    assert inspection["status"] == "failed_validation"
    assert inspection["latest_attempt"] == "attempt_002"
    assert inspection["selected_attempt"] == "attempt_002"
    assert inspection["latest_outcome"] == "failed_validation"
    assert inspection["selected_outcome"] == "failed_validation"
    assert inspection["override_active"] is True
    assert inspection["override_reason"] == "Reviewed manually"
    attempts = {attempt["attempt_id"]: attempt for attempt in inspection["attempts"]}
    assert attempts["attempt_001"]["outcome"] == "completed"
    assert attempts["attempt_001"]["is_selected"] is False
    assert attempts["attempt_001"]["attempt_path"].name == "events.jsonl"
    assert attempts["attempt_002"]["outcome"] == "failed_validation"
    assert attempts["attempt_002"]["is_selected"] is True
    assert attempts["attempt_002"]["is_latest"] is True
    assert attempts["attempt_002"]["attempt_path"].name == "events.jsonl"
    assert attempts["attempt_002"]["validation_stage"] == "validation"
    assert attempts["attempt_002"]["validation_error"]


def test_load_run_inspection_uses_project_logging_file_path(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.inspect import load_run_inspection

    run_root = _create_structured_run_with_custom_log_path(tmp_path)
    execute_run(
        run_root,
        FakeConnector(['{"summary":"ok-1"}', '{"summary":"ok-2"}', '{"summary":"ok-3"}']),
    )

    inspection = load_run_inspection(run_root)

    assert inspection["log_path"].relative_to(run_root).as_posix() == "logs/custom.log"


def test_load_job_inspection_reports_cancelled_resume_attempt_as_cancelled(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs import execute as execute_module
    from genmaster.runs.execute import execute_run, resume_run
    from genmaster.runs.inspect import load_job_inspection
    from genmaster.runs.storage import RunPaths

    run_root = _create_structured_run(tmp_path)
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
    # so the attempt is an ordinary cancellation.
    monkeypatch.setattr(execute_module, "build_provider_request", interrupting_build)
    with pytest.raises(KeyboardInterrupt):
        resume_run(
            run_root,
            FakeConnector([]),
            job_ids=["0001"],
            scope="unfinished",
            rerun_resolved=True,

        )

    inspection = load_job_inspection(run_root, "0001")

    assert inspection["status"] == "pending"
    assert inspection["latest_outcome"] == "cancelled"
    assert inspection["selected_outcome"] == "completed"
    attempts = {attempt["attempt_id"]: attempt for attempt in inspection["attempts"]}
    assert attempts["attempt_002"]["outcome"] == "cancelled"
    assert attempts["attempt_002"]["validation_stage"] == "cancelled"


def test_attempt_summary_includes_attachment_metadata_when_present(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.inspect import load_job_inspection
    from tests.runs.storage_support import event_records, replace_event_records

    run_root = _create_structured_run(tmp_path)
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

    sha_hex = "abc1234567890abcdef0123456789abcdef0123456789abcdef0123456789ab"
    records = event_records(run_root)
    prepared = {
        record["attempt_id"]: record
        for record in records
        if record["event"] == "prepared" and record["job_id"] == "0001"
    }
    prepared["attempt_001"]["data"]["file_parts"] = [
        {
            "source_path": "/corpus/paper-a.pdf",
            "display_name": "paper-a.pdf",
            "sha256": sha_hex,
            "mime_type": "application/pdf",
        }
    ]
    prepared["attempt_002"]["data"]["file_parts"] = []
    replace_event_records(run_root, records)

    inspection = load_job_inspection(run_root, "0001")
    by_id = {a["attempt_id"]: a for a in inspection["attempts"]}
    a_payload = by_id["attempt_001"]
    assert a_payload["attachments"] == [
        {"source_path": "/corpus/paper-a.pdf", "display_name": "paper-a.pdf", "sha256": sha_hex}
    ]
    b_payload = by_id["attempt_002"]
    assert b_payload["attachments"] == []


def test_load_job_inspection_rejects_malformed_event_json(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.inspect import load_job_inspection
    from genmaster.runs.storage import RunStorage

    run_root = _create_structured_run(tmp_path)
    execute_run(
        run_root,
        FakeConnector(['{"summary":"ok-1"}', '{"summary":"ok-2"}', '{"summary":"ok-3"}']),
    )
    events_file = RunStorage(run_root).events_file
    content = events_file.read_bytes()
    # Only an invalid final JSON line is repairable; interior damage still refuses.
    lines = content.splitlines(keepends=True)
    events_file.write_bytes(lines[0] + b"{ not json }\n" + b"".join(lines[1:]))

    with pytest.raises(ValueError, match="Malformed record"):
        load_job_inspection(run_root, "0001")


def test_an_attempt_payload_without_the_new_evidence_fields_still_inspects(
    tmp_path: Path,
) -> None:
    """Converted attempts can lack evidence fields that did not exist when written."""

    import json

    from genmaster.runs.inspect import load_job_inspection, load_run_inspection
    from genmaster.runs.service import RunCreateRequest
    from tests.legacy_runtime import archived_call, convert_legacy_run, create_legacy_run

    current_root = _create_structured_run(tmp_path)
    project_root = current_root.parents[1]
    run_root = create_legacy_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143001",
            sample_set_name=None,
        )
    )
    archived_call(
        """import json, sys
from pathlib import Path
from genmaster.runs.execute import execute_run
from genmaster.providers.models import ProviderResponse
root = Path(json.load(sys.stdin)['root'])
class Connector:
    api_format = 'gemini'
    def generate(self, prepared):
        return ProviderResponse(text='{"summary":"completed"}')
execute_run(root, Connector(), job_ids=['0001'])
print(json.dumps({'ok': True}))
""",
        {"root": str(run_root)},
    )
    old_style_payload = {
        "job_id": "0001",
        "prompt_mode": "default",
        "selected_fields": ["title", "body"],
        "system_instruction": "Summarize each row.",
        "request_text": "row text",
        "file_parts": [],
        "api_format": "gemini",
        "extra_body": {},
        "cache": {"enabled": False, "ttl_seconds": None, "cache_key": None},
    }
    payload_file = (
        run_root / "jobs" / "0001" / "attempts" / "attempt_001" / "request_payload.json"
    )
    payload_file.write_text(json.dumps(old_style_payload), encoding="utf-8")
    convert_legacy_run(run_root)

    job_inspection = load_job_inspection(run_root, "0001")
    run_inspection = load_run_inspection(run_root)

    attempt = {a["attempt_id"]: a for a in job_inspection["attempts"]}["attempt_001"]
    assert attempt["outcome"] == "completed"
    assert attempt["attachments"] == []
    assert attempt["provider_report"] is None
    assert attempt["provider_mismatches"] == []
    assert run_inspection["run_name"] == "summary-production-20260319-143001"
    assert run_inspection["job_counts"] == {"completed": 1, "pending": 2}


def test_extraction_evidence_survives_sync_events_folding_and_inspection(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.inspect import load_job_inspection
    from genmaster.runs.storage import RunStorage

    responses = [
        'Before\n```json\n{"summary":"ok-1"}\n```\nAfter',
        "prose only",
        'Before {"summary":"ok-3"} after',
    ]
    run_root = _create_structured_run(tmp_path)
    for job_id, response in zip(("0001", "0002", "0003"), responses, strict=True):
        execute_run(run_root, FakeConnector([response]), job_ids=[job_id])

    snapshot = RunStorage(run_root).snapshot()
    attempts = {
        job_id: snapshot.attempts[(job_id, "attempt_001")]
        for job_id in ("0001", "0002", "0003")
    }
    assert [attempts[job_id].raw_response for job_id in sorted(attempts)] == responses
    assert attempts["0001"].extraction is not None
    assert attempts["0001"].extraction["step"] == "fenced"
    assert attempts["0002"].extraction is not None
    assert attempts["0002"].extraction["step"] is None
    assert [item["step"] for item in attempts["0002"].extraction["attempts"]] == [
        "direct",
        "fenced",
        "outer-object",
    ]
    assert all(item["error"] for item in attempts["0002"].extraction["attempts"])
    assert attempts["0003"].extraction is not None
    assert attempts["0003"].extraction["step"] == "outer-object"

    finished = {
        event.job_id: event.data["extraction"]
        for event in snapshot.events
        if event.event == "finished"
    }
    assert finished == {job_id: evidence.extraction for job_id, evidence in attempts.items()}

    for job_id, evidence in attempts.items():
        inspection = load_job_inspection(run_root, job_id)
        assert inspection["attempts"][0]["extraction"] == evidence.extraction
