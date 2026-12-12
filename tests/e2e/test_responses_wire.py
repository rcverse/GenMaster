"""Responses saved-preview, wire, outcome, and export evidence on literal loopback."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from genmaster.project.service import RecipeUpsertRequest
from genmaster.runs.storage import RunStorage
from tests._projects import create_project_with_recipe
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.e2e import fake_responses

SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


@pytest.fixture
def loopback(tmp_path, monkeypatch):
    fake_responses.reset()
    server = fake_responses.serve(0)
    monkeypatch.setenv("GENMASTER_S5A_DUMMY", "dummy-loopback-only")
    yield tmp_path, f"http://127.0.0.1:{server.server_port}/v1"
    server.shutdown()
    server.server_close()
    fake_responses.reset()


def _recipe(tmp_path: Path, url: str, **overrides: Any) -> RecipeUpsertRequest:
    values: dict[str, Any] = {
        "recipe_name": "summary",
        "prompt_mode": "default",
        "prompt_paths": [_write(tmp_path / "external/system.txt", "Summarize each row.")],
        "selected_fields": ["title"],
        "structured_output": True,
        "schema_path": _write(tmp_path / "external/schema.json", json.dumps(SCHEMA)),
        "api_format": "openai-responses",
        "model": "stub-model",
        "base_url": url,
        "api_key_env": "GENMASTER_S5A_DUMMY",
        "concurrency": 1,
    }
    values.update(overrides)
    return RecipeUpsertRequest(**values)


def _project(tmp_path: Path, url: str, source: Path, **overrides: Any) -> Path:
    workspace = tmp_path / "workspace"
    project = workspace / "projects/demo"
    create_project_with_recipe(
        project_root=project,
        project_name="demo",
        source_csv=source,
        recipe=_recipe(tmp_path, url, **overrides),
    )
    return workspace


def _apply(workspace: Path, plan: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    return records[-1]["data"], records


def test_responses_saved_preview_apply_prepared_inspect_export_and_replay(loopback) -> None:
    tmp_path, url = loopback
    attachment = _write(tmp_path / "external/report.pdf", "%PDF-1.4 made up")
    source = _write(
        tmp_path / "external/source.csv", f"title,doc\nROW-WIRE,{attachment}\n"
    )
    workspace = _project(
        tmp_path,
        url,
        source,
        attachment_path_fields=["doc"],
        max_output_tokens=800,
        thinking_level="high",
        strict_schema=True,
        extra_body={
            "seed": 7,
            "service_tier": "flex",
            "reasoning": {"summary": "auto"},
            "text": {"verbosity": "low"},
        },
    )

    plan = preview(workspace, ["run", "start", "demo", "--recipe", "summary"])
    assert plan["recipes"][0]["generation"]["base_url"] == url
    assert fake_responses.CALLS == []
    data, _ = _apply(workspace, plan)

    assert len(fake_responses.CALLS) == 1
    call = fake_responses.CALLS[0]
    assert call["path"] == "/v1/responses"
    body = call["json"]
    assert body["model"] == "stub-model"
    assert body["instructions"] == "Summarize each row."
    assert body["input"][0]["role"] == "user"
    parts = body["input"][0]["content"]
    assert parts[0]["type"] == "input_text"
    assert "ROW-WIRE" in parts[0]["text"]
    assert parts[1]["type"] == "input_file"
    assert parts[1]["filename"] == "report.pdf"
    assert parts[1]["file_data"].startswith("data:application/pdf;base64,")
    assert body["max_output_tokens"] == 800
    assert body["reasoning"] == {"summary": "auto", "effort": "high"}
    assert body["text"]["verbosity"] == "low"
    assert body["text"]["format"]["schema"] == SCHEMA
    assert body["text"]["format"]["strict"] is True
    assert body["seed"] == 7
    assert body["service_tier"] == "flex"
    assert body["store"] is False

    run_root = Path(data["run_path"])
    events = [json.loads(line) for line in (run_root / "events.jsonl").read_text().splitlines()]
    prepared = next(event for event in events if event["event"] == "prepared")
    parameters = prepared["data"]["parameters"]
    assert parameters["max_output_tokens"] == 800
    assert parameters["reasoning"] == {"summary": "auto", "effort": "high"}
    assert parameters["extra_body"] == {"seed": 7, "service_tier": "flex"}
    frozen = RunStorage(run_root).snapshot().run
    assert frozen.parameter_contract_version == 4
    from genmaster.project.paths import read_yaml_file

    config = read_yaml_file(RunStorage(run_root).recipe_config_file("summary"))
    assert config["generation"]["base_url"] == url

    inspected, _ = invoke(workspace, "run", "inspect", "demo", data["run_name"], "--job", "0001")
    assert inspected.exit_code == 0, inspected.stdout
    exported, _ = invoke(
        workspace, "run", "export", "demo", data["run_name"], "--format", "csv"
    )
    assert exported.exit_code == 0, exported.stdout
    replay, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert len(fake_responses.CALLS) == 1


def test_responses_strict_warning_schema_and_complete_extras_matrix_reach_wire(loopback) -> None:
    tmp_path, url = loopback
    non_strict_schema = {
        "type": "object",
        "properties": {"answer": {"allOf": [{"type": "string"}]}},
        "required": ["answer"],
        "additionalProperties": False,
    }
    source = _write(tmp_path / "external/source.csv", "title\nROW-EXTRAS\n")
    workspace = _project(
        tmp_path,
        url,
        source,
        schema_path=_write(tmp_path / "external/non-strict.json", json.dumps(non_strict_schema)),
        strict_schema=True,
        extra_body={
            "reasoning": {"effort": "low", "summary": "auto"},
            "text": {"verbosity": "medium"},
            "max_output_tokens": 256,
            "prompt_cache_key": "cache-b",
            "prompt_cache_options": {"ttl": "1h"},
            "seed": 11,
            "service_tier": "flex",
        },
    )

    plan = preview(workspace, ["run", "start", "demo", "--recipe", "summary"])
    warnings = plan["recipes"][0]["schema_warnings"]
    assert len(warnings) == 1
    assert "$.properties.answer.allOf" in warnings[0]
    data, _ = _apply(workspace, plan)

    assert data["job_counts"] == {"completed": 1}
    assert len(fake_responses.CALLS) == 1
    body = fake_responses.CALLS[0]["json"]
    assert body["text"] == {
        "verbosity": "medium",
        "format": {
            "type": "json_schema",
            "name": "genmaster_output",
            "schema": non_strict_schema,
            "strict": True,
        },
    }
    assert body["reasoning"] == {"effort": "low", "summary": "auto"}
    assert body["max_output_tokens"] == 256
    assert body["prompt_cache_key"] == "cache-b"
    assert body["prompt_cache_options"] == {"ttl": "1h"}
    assert body["seed"] == 11
    assert body["service_tier"] == "flex"
    assert body["store"] is False
    run_root = Path(data["run_path"])
    events = [json.loads(line) for line in (run_root / "events.jsonl").read_text().splitlines()]
    prepared = next(event for event in events if event["event"] == "prepared")
    assert prepared["data"]["parameters"]["extra_body"] == {
        "seed": 11,
        "service_tier": "flex",
    }


def test_responses_outcomes_reach_their_local_states(loopback) -> None:
    tmp_path, url = loopback
    markers = ["ROW-OK", "ROW-PARTIAL", "ROW-REFUSED", "ROW-BAD", "ROW-UNKNOWN", "ROW-TOOL"]
    source = _write(tmp_path / "external/source.csv", "title\n" + "\n".join(markers) + "\n")
    workspace = _project(tmp_path, url, source)
    fake_responses.SCRIPT.update(
        {
            "ROW-PARTIAL": {"kind": "incomplete", "text": '{"answer":"partial"}'},
            "ROW-REFUSED": {"kind": "refused"},
            "ROW-BAD": {"kind": "bad_json"},
            "ROW-UNKNOWN": {"kind": "unknown_status", "text": '{"answer":"unknown"}'},
            "ROW-TOOL": {"kind": "unsupported", "text": '{"answer":"tool"}'},
        }
    )

    plan = preview(workspace, ["run", "start", "demo"])
    data, _ = _apply(workspace, plan)

    assert data["job_counts"] == {
        "completed": 1,
        "failed_validation": 4,
        "failed_request": 1,
    }
    snapshot = RunStorage(Path(data["run_path"])).snapshot()
    statuses = {job.source_row_data["title"]: job.status for job in snapshot.jobs}
    assert statuses == {
        "ROW-OK": "completed",
        "ROW-PARTIAL": "failed_validation",
        "ROW-REFUSED": "failed_validation",
        "ROW-BAD": "failed_validation",
        "ROW-UNKNOWN": "failed_validation",
        "ROW-TOOL": "failed_request",
    }
    evidence = {evidence.job_id: evidence for evidence in snapshot.attempts.values()}
    assert evidence["0002"].raw_response == '{"answer":"partial"}'
    assert evidence["0002"].provider_outcome is not None
    assert evidence["0002"].provider_outcome["kind"] == "incomplete"
    assert evidence["0003"].provider_outcome is not None
    assert evidence["0003"].provider_outcome["kind"] == "refused"
    assert evidence["0005"].provider_outcome is not None
    assert evidence["0005"].provider_outcome["status"] == "mystery"
    assert evidence["0006"].provider_outcome is not None
    assert evidence["0006"].provider_outcome["kind"] == "unsupported"
    assert len(fake_responses.CALLS) == 6


def test_responses_lost_reply_sends_once_and_never_uses_another_protocol(loopback) -> None:
    tmp_path, url = loopback
    source = _write(tmp_path / "external/source.csv", "title\nROW-DROP\n")
    workspace = _project(tmp_path, url, source, structured_output=False, schema_path=None)
    fake_responses.SCRIPT["ROW-DROP"] = {"kind": "drop"}

    plan = preview(workspace, ["run", "start", "demo"])
    data, _ = _apply(workspace, plan)

    assert data["job_counts"] == {"failed_request": 1}
    assert len(fake_responses.CALLS) == 1
    assert fake_responses.CALLS[0]["path"] == "/v1/responses"
    evidence = RunStorage(Path(data["run_path"])).snapshot().attempts[("0001", "attempt_001")]
    assert evidence.projected_report()["possibly_billed"] is True


def test_responses_loopback_report_flags_a_reported_settings_mismatch(loopback) -> None:
    tmp_path, url = loopback
    source = _write(tmp_path / "external/source.csv", "title\nROW-REPORT\n")
    workspace = _project(
        tmp_path,
        url,
        source,
        thinking_level="high",
        max_output_tokens=800,
        strict_schema=True,
    )
    fake_responses.SCRIPT["ROW-REPORT"] = {
        "kind": "ok",
        "applied_settings": {"reasoning": {"effort": "low"}},
    }

    plan = preview(workspace, ["run", "start", "demo"])
    data, _ = _apply(workspace, plan)

    report = {
        "served_model": "stub-model",
        "usage": {"input_tokens": 11, "output_tokens": 13, "reasoning_tokens": 2},
        "applied_settings": {
            "reasoning.effort": "low",
            "text.format.type": "json_schema",
            "text.format.strict": True,
            "max_output_tokens": 800,
        },
    }
    snapshot = RunStorage(Path(data["run_path"])).snapshot()
    evidence = snapshot.attempts[("0001", "attempt_001")]
    assert evidence.provider_report == report
    received = next(event for event in snapshot.events if event.event == "response_received")
    assert received.data["provider_report"] == report

    inspected, _ = invoke(workspace, "run", "inspect", "demo", data["run_name"], "--job", "0001")
    assert inspected.exit_code == 0, inspected.stdout
    assert "reasoning.effort: sent high; provider reported low" in inspected.stdout
    assert len(fake_responses.CALLS) == 1
