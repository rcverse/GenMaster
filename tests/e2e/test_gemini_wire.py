"""End-to-end CLI walks against the Gemini wire stub at zero cost.

Every test drives the real Typer CLI in-process while the provider side is
``tests/e2e/fake_gemini.py`` — a real HTTP server on 127.0.0.1 speaking the
Gemini Developer API wire shapes. Each project's recipe sets
``base_url="http://127.0.0.1:<port>"``, which the connector passes to the
real ``google-genai`` SDK as ``HttpOptions(base_url=...)``, so request
serialization and response parsing are exercised end to end. No paid
provider call is ever made.
"""

from __future__ import annotations

import csv
import json
import shlex
from collections.abc import Iterator, Sequence
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from tests.e2e import fake_gemini

_ROWS: list[tuple[str, str, str, str]] = [
    ("ROW-1", "Alpha", "First row", ""),
    ("ROW-2", "Beta", "Second row", "__ATTACHMENT__"),
    ("ROW-3", "Gamma", "Third row", ""),
    ("ROW-4", "Delta", "Fourth row", ""),
]

_SCHEMA = {
    "type": "object",
    "properties": {"summary": {"type": "string"}},
    "required": ["summary"],
    "additionalProperties": False,
}

_ATTACHMENT_TEXT = "attachment bytes for ROW-2"


@pytest.fixture
def gemini_stub() -> Iterator[int]:
    """Run the Gemini stub and yield its port.

    Recipes under test point ``base_url`` at this port, so the connector's
    own ``HttpOptions`` routes traffic here. Real SDK, real serialization,
    real HTTP — only the destination changes.
    """

    fake_gemini.reset()
    server = fake_gemini.serve(0)
    port = server.server_address[1]

    try:
        yield port
    finally:
        server.shutdown()
        server.server_close()
        fake_gemini.reset()


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _create_project(
    tmp_path: Path,
    *,
    base_url: str,
    rows: Sequence[Sequence[str]] = (),
    structured_output: bool = False,
    schema_mode: str = "schema-in-request",
    with_attachment: bool = False,
    extra_body: dict[str, Any] | None = None,
    provider_options_field: str | None = None,
    row_options: Sequence[str] = (),
    thinking_level: str | None = None,
    max_output_tokens: int | None = None,
) -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    external = tmp_path / "external"
    external.mkdir(parents=True, exist_ok=True)
    source_csv = external / "source.csv"
    rows = rows or [
        (row_id, title, body, str(external / "attachment.txt") if marker else "")
        for row_id, title, body, marker in _ROWS
    ]
    headers = ["id", "title", "body", "attachment"] if with_attachment else ["id", "title", "body"]
    if provider_options_field is not None:
        headers.append(provider_options_field)
    with source_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        for index, row in enumerate(rows):
            values = list(row if with_attachment else row[:3])
            if provider_options_field is not None:
                values.append(row_options[index] if index < len(row_options) else "")
            writer.writerow(values)
    if with_attachment:
        _write_text(external / "attachment.txt", _ATTACHMENT_TEXT)
    system_prompt = _write_text(external / "system.txt", "Summarize each row.")
    schema_path = None
    if structured_output:
        schema_path = _write_text(external / "schema.json", json.dumps(_SCHEMA))
    project_root = tmp_path / "genmaster" / "projects" / "demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["id", "title", "body"],
            structured_output=structured_output,
            schema_mode=schema_mode,  # type: ignore[arg-type]
            schema_path=schema_path,
            api_format="gemini",
            model="stub-gemini",
            base_url=base_url,
            max_output_tokens=max_output_tokens,
            thinking_level=thinking_level,
            extra_body=extra_body or {},
            attachment_path_fields=["attachment"] if with_attachment else [],
            provider_options_field=provider_options_field,
        ),
    )
    return project_root


def _invoke(args: list[str], *, stdin: str | None = None):
    from genmaster.cli.app import app

    return CliRunner().invoke(app, args, input=stdin, catch_exceptions=False)


def _only_run_root(project_root: Path) -> Path:
    runs = [path for path in (project_root / "runs").iterdir() if path.is_dir()]
    assert len(runs) == 1
    return runs[0]


def _production_run_root(project_root: Path) -> Path:
    runs = [
        path
        for path in (project_root / "runs").iterdir()
        if path.is_dir() and "-production-" in path.name
    ]
    assert len(runs) == 1
    return runs[0]


def _run_snapshot(run_root: Path):
    from genmaster.runs.storage import RunStorage

    return RunStorage(run_root).snapshot()


def _run_record(run_root: Path) -> dict[str, Any]:
    return _run_snapshot(run_root).run.model_dump(mode="json")


def _batch_record(run_root: Path) -> dict[str, Any]:
    batch = _run_snapshot(run_root).batch
    assert batch is not None
    return batch.model_dump(mode="json")


def _change_batch_state(run_root: Path, **updates: Any) -> None:
    from genmaster.runs.storage import RunStorage

    RunStorage(run_root).append("batch_state_changed", data=updates)


def _job_manifests(run_root: Path) -> dict[str, dict]:
    return {
        job.job_id: job.model_dump(mode="json")
        for job in _run_snapshot(run_root).jobs
    }


def _attempt_count(run_root: Path, job_id: str) -> int:
    return sum(candidate_job == job_id for candidate_job, _ in _run_snapshot(run_root).attempts)


def _recipe_config(run_root: Path):
    from genmaster.project.paths import read_yaml_file
    from genmaster.runs.storage import RunStorage

    store = RunStorage(run_root)
    run = store.snapshot().run
    return read_yaml_file(store.recipe_config_file(run.recipe_name))


def _only_export(run_root: Path) -> Path:
    exports = sorted((run_root / "exports").glob("*.xlsx"))
    assert len(exports) == 1
    return exports[0]


def _calls(method: str, path_prefix: str) -> list[dict[str, Any]]:
    return [
        call
        for call in fake_gemini.CALLS
        if call["method"] == method and call["path"].startswith(path_prefix)
    ]


def test_sync_run_uploads_a_binary_attachment_and_completes(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    gemini_stub: int,
) -> None:
    # Image bytes are not UTF-8; the stub must record and accept them like text.
    from tests.e2e.operator_walk import PIXEL

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    image = tmp_path / "external" / "pixel.png"
    image.parent.mkdir(parents=True, exist_ok=True)
    image.write_bytes(PIXEL)
    project_root = _create_project(
        tmp_path,
        base_url=f"http://127.0.0.1:{gemini_stub}",
        rows=[("ROW-1", "Alpha", "First row", str(image))],
        with_attachment=True,
    )

    result = _invoke(
        ["--output", "jsonl", "run", "start", "demo", "--recipe", "summary", "--yes"]
    )

    assert result.exit_code == 0, result.stdout
    assert json.loads(result.stdout.splitlines()[-1])["data"]["job_counts"] == {
        "completed": 1
    }
    finalized = [
        call
        for call in _calls("POST", "/upload/v1beta/files")
        if call["headers"].get("X-Goog-Upload-Command") == "upload, finalize"
    ]
    assert [call["body"] for call in finalized] == [PIXEL]
    assert _production_run_root(project_root).is_dir()


def test_sync_upload_failure_before_generation_is_an_ordinary_retryable_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    gemini_stub: int,
) -> None:
    # No generation request left GenMaster, so no re-spend permission is needed.
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}", with_attachment=True)
    fake_gemini.UPLOAD_SCRIPT["attachment"] = {"status": 500, "message": "upload broke"}

    result = _invoke(
        ["--output", "jsonl", "run", "start", "demo", "--recipe", "summary", "--yes"]
    )

    assert result.exit_code == 0, result.stdout
    data = json.loads(result.stdout.splitlines()[-1])["data"]
    assert data["job_counts"] == {"completed": 3, "failed_request": 1}
    assert len(_calls("POST", "/v1beta/interactions")) == 3
    fake_gemini.UPLOAD_SCRIPT.clear()
    run_name = data["run_name"]
    preview = _invoke(
        ["--output", "jsonl", "run", "resume", "demo", run_name,
         "--scope", "unfinished", "--dry-run"]
    )
    assert preview.exit_code == 0, preview.stdout
    plan = json.loads(preview.stdout.splitlines()[0])["data"]
    applied = _invoke(["--output", "jsonl", "run", "apply", "--id", plan["plan_id"], "--yes"])
    assert applied.exit_code == 0, applied.stdout
    assert json.loads(applied.stdout.splitlines()[-1])["data"]["job_counts"] == {"completed": 4}


def test_sync_run_over_interactions_wire_with_attachment(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    gemini_stub: int,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project_root = _create_project(
        tmp_path,
        base_url=f"http://127.0.0.1:{gemini_stub}",
        structured_output=True,
        with_attachment=True,
    )

    result = _invoke(
        ["sample-set", "create", "demo", "smoke-2", "--rows", "2", "--seed", "42"]
    )
    assert result.exit_code == 0, result.stdout

    result = _invoke(
        ["sample", "run", "demo", "--sample-set", "smoke-2", "--recipe", "summary", "--yes"],
    )
    assert result.exit_code == 0, result.stdout

    result = _invoke(["run", "start", "demo", "--recipe", "summary", "--yes"])
    assert result.exit_code == 0, result.stdout

    # Wire-level request shape: every generation hit POST /v1beta/interactions
    # as a real SDK-serialized Interactions request (2 sample + 4 production).
    interactions = _calls("POST", "/v1beta/interactions")
    assert len(interactions) == 6
    for call in interactions:
        body = call["json"]
        assert body["model"] == "stub-gemini"
        assert body["store"] is False
        assert body["system_instruction"] == "Summarize each row."
        formats = body["response_format"]
        assert formats[0]["mime_type"] == "application/json"
        assert formats[0]["schema"] == _SCHEMA

    # The attachment row went through the resumable-upload protocol: an
    # initiate POST with X-Goog-Upload-* headers, then the raw bytes, and the
    # interaction then referenced the uploaded file by URI as a document part.
    uploads_initiated = [
        call
        for call in _calls("POST", "/upload/v1beta/files")
        if call["headers"].get("X-Goog-Upload-Command") == "start"
    ]
    uploads_finalized = [
        call
        for call in _calls("POST", "/upload/v1beta/files")
        if call["headers"].get("X-Goog-Upload-Command") == "upload, finalize"
    ]
    assert len(uploads_initiated) == len(uploads_finalized) >= 1
    for call in uploads_initiated:
        assert call["headers"]["X-Goog-Upload-Protocol"] == "resumable"
    for call in uploads_finalized:
        assert call["body"] == _ATTACHMENT_TEXT.encode()

    attachment_calls = [
        call for call in interactions if isinstance(call["json"]["input"], list)
    ]
    assert len(attachment_calls) == len(uploads_initiated)
    for call in attachment_calls:
        # The SDK wraps a bare content list into one user_input turn.
        turn = call["json"]["input"][0]
        assert turn["type"] == "user_input"
        parts = turn["content"]
        assert parts[0]["type"] == "text"
        document = parts[1]
        assert document["type"] == "document"
        assert document["mime_type"] == "text/plain"
        assert document["uri"].startswith("https://files.stub.local/v1beta/files/")

    # The sync path deletes every upload after the interaction call.
    deleted = {call["path"] for call in _calls("DELETE", "/v1beta/files/")}
    assert len(deleted) == len(uploads_finalized)

    run_root = _production_run_root(project_root)
    manifests = _job_manifests(run_root)
    assert len(manifests) == 4
    assert {manifest["status"] for manifest in manifests.values()} == {"completed"}

    result = _invoke(["run", "inspect", "demo", run_root.name])
    assert result.exit_code == 0, result.stdout

    result = _invoke(["run", "export", "demo", run_root.name])
    assert result.exit_code == 0, result.stdout
    assert _only_export(run_root).is_file()


def test_sync_extras_saved_preview_apply_inspect_export_and_replay(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    gemini_stub: int,
) -> None:
    """Native, residual, composed and row-replaced extras agree from preview to wire."""

    from genmaster.project.paths import read_yaml_file

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    recipe_extras = {
        "generation_config": {"temperature": 0.2, "stop_sequences": ["RECIPE"]},
        "service_tier": "flex",
        "vendor_option": {"mode": "kept"},
    }
    project_root = _create_project(
        tmp_path,
        base_url=f"http://127.0.0.1:{gemini_stub}",
        extra_body=recipe_extras,
        provider_options_field="request_options",
        row_options=[
            "",
            '{"generation_config":{"stop_sequences":["ROW"]},'
            '"service_tier":"priority"}',
            "",
            "",
        ],
        thinking_level="low",
        max_output_tokens=64,
    )

    preview = _invoke(
        ["--output", "jsonl", "run", "start", "demo", "--recipe", "summary", "--dry-run"]
    )
    assert preview.exit_code == 0, preview.stdout
    forecast = json.loads(preview.stdout.splitlines()[0])["data"]
    request_fields = forecast["recipes"][0]["request_fields"]
    assert "generation_config.temperature=0.2" in request_fields
    assert 'generation_config.stop_sequences=["RECIPE"]' in request_fields
    assert "generation_config.thinking_level=low" in request_fields
    assert "generation_config.max_output_tokens=64" in request_fields
    assert "service_tier=flex" in request_fields
    assert "vendor_option.mode=kept" in request_fields
    assert "rows may add or replace fields from request_options" in request_fields

    applied = _invoke(
        ["--output", "jsonl", "run", "apply", "--id", forecast["plan_id"], "--yes"]
    )
    assert applied.exit_code == 0, applied.stdout
    interactions = _calls("POST", "/v1beta/interactions")
    assert len(interactions) == 4
    default_bodies = [
        call["json"] for call in interactions if call["json"]["service_tier"] == "flex"
    ]
    row_bodies = [
        call["json"] for call in interactions if call["json"]["service_tier"] == "priority"
    ]
    assert len(default_bodies) == 3
    assert len(row_bodies) == 1
    for body in default_bodies:
        assert body["generation_config"] == {
            "temperature": 0.2,
            "stop_sequences": ["RECIPE"],
            "thinking_level": "low",
            "max_output_tokens": 64,
        }
        assert body["vendor_option"] == {"mode": "kept"}
    assert row_bodies[0]["generation_config"] == {
        "stop_sequences": ["ROW"],
        "thinking_level": "low",
        "max_output_tokens": 64,
    }
    assert "temperature" not in row_bodies[0]["generation_config"]
    assert row_bodies[0]["vendor_option"] == {"mode": "kept"}

    run_root = _production_run_root(project_root)
    attempts = _run_snapshot(run_root).attempts
    expected_report = {
        "served_model": "stub-gemini",
        "usage": {"input_tokens": 11, "output_tokens": 13, "reasoning_tokens": 2},
    }
    assert attempts[("0001", "attempt_001")].provider_report == expected_report
    default_evidence = attempts[("0001", "attempt_001")].request
    row_evidence = attempts[("0002", "attempt_001")].request
    assert default_evidence is not None
    assert row_evidence is not None
    assert default_evidence["extra_body"] == recipe_extras
    assert row_evidence["extra_body"] == {
        "generation_config": {"stop_sequences": ["ROW"]},
        "service_tier": "priority",
        "vendor_option": {"mode": "kept"},
    }
    assert row_evidence["parameters"] == {
        "service_tier": "priority",
        "extra_body": {
            "generation_config": {
                "stop_sequences": ["ROW"],
                "thinking_level": "low",
                "max_output_tokens": 64,
            },
            "vendor_option": {"mode": "kept"},
        },
    }
    for key, value in row_evidence["parameters"].items():
        if key == "extra_body":
            for extra_key, extra_value in value.items():
                assert row_bodies[0][extra_key] == extra_value
        else:
            assert row_bodies[0][key] == value
    frozen_recipe = read_yaml_file(project_root / "recipes/summary/recipe.yaml")
    assert frozen_recipe["generation"]["extra_body"] == recipe_extras

    result = _invoke(["run", "inspect", "demo", run_root.name])
    assert result.exit_code == 0, result.stdout
    result = _invoke(["run", "export", "demo", run_root.name])
    assert result.exit_code == 0, result.stdout
    assert _only_export(run_root).is_file()
    replay = _invoke(
        ["--output", "jsonl", "run", "apply", "--id", forecast["plan_id"], "--yes"]
    )
    assert replay.exit_code == 0, replay.stdout
    assert json.loads(replay.stdout.splitlines()[-1])["data"]["request_reused"] is True
    assert len(_calls("POST", "/v1beta/interactions")) == 4


def test_prompt_mode_json_extra_saved_preview_apply_and_replay(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    gemini_stub: int,
) -> None:
    """Prompt mode sends the schema-free JSON response format and no schema field."""

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    response_format = [{"type": "text", "mime_type": "application/json"}]
    project_root = _create_project(
        tmp_path,
        base_url=f"http://127.0.0.1:{gemini_stub}",
        structured_output=True,
        schema_mode="schema-in-prompt",
        extra_body={"response_format": response_format},
    )
    for row_id, title, _body, _marker in _ROWS:
        fake_gemini.SCRIPT[row_id] = {
            "kind": "ok",
            "text": json.dumps({"summary": f"summary::{title}"}),
        }

    preview = _invoke(
        ["--output", "jsonl", "run", "start", "demo", "--recipe", "summary", "--dry-run"]
    )
    assert preview.exit_code == 0, preview.stdout
    forecast = json.loads(preview.stdout.splitlines()[0])["data"]
    request_fields = forecast["recipes"][0]["request_fields"]
    assert "response_format.type=text" in request_fields
    assert "response_format.mime_type=application/json" in request_fields
    assert not any("schema" in field for field in request_fields)

    applied = _invoke(
        ["--output", "jsonl", "run", "apply", "--id", forecast["plan_id"], "--yes"]
    )
    assert applied.exit_code == 0, applied.stdout
    interactions = _calls("POST", "/v1beta/interactions")
    assert len(interactions) == 4
    schema_json = json.dumps(_SCHEMA, separators=(",", ":"))
    for call in interactions:
        body = call["json"]
        assert body["response_format"] == response_format
        assert "schema" not in body["response_format"][0]
        assert "response_mime_type" not in body
        assert "Respond with only a JSON object" in body["system_instruction"]
        assert schema_json in body["system_instruction"]

    run_root = _production_run_root(project_root)
    evidence = _run_snapshot(run_root).attempts[("0001", "attempt_001")].request
    assert evidence is not None
    assert evidence["parameters"] == {"extra_body": {"response_format": response_format}}
    result = _invoke(["run", "inspect", "demo", run_root.name])
    assert result.exit_code == 0, result.stdout
    result = _invoke(["run", "export", "demo", run_root.name])
    assert result.exit_code == 0, result.stdout
    assert _only_export(run_root).is_file()
    replay = _invoke(
        ["--output", "jsonl", "run", "apply", "--id", forecast["plan_id"], "--yes"]
    )
    assert replay.exit_code == 0, replay.stdout
    assert len(_calls("POST", "/v1beta/interactions")) == 4


def test_interactions_500_surfaces_dispatch_unknown_then_authorized_resume_recovers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    gemini_stub: int,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project_root = _create_project(
        tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}"
    )
    fake_gemini.SCRIPT["ROW-3"] = {"kind": "http_error", "status": 500, "message": "boom"}

    result = _invoke(["run", "start", "demo", "--recipe", "summary", "--yes"])
    assert result.exit_code == 0, result.stdout

    run_root = _production_run_root(project_root)
    manifests = _job_manifests(run_root)
    statuses = sorted(manifest["status"] for manifest in manifests.values())
    assert statuses == ["completed", "completed", "completed", "failed_request"]

    evidence = _run_snapshot(run_root).attempts[
        ("0003", "attempt_001")
    ].projected_report()["operational_error"]
    assert evidence["provider_subtype"] == "ambiguous"
    assert evidence["provider_status_code"] == 500
    assert evidence["dispatch_certainty"] == "response_received"
    assert evidence["required_permission"] is None
    assert evidence["job"] == "0003"

    fake_gemini.SCRIPT["ROW-3"] = {"kind": "ok"}
    result = _invoke(["run", "resume", "demo", run_root.name, "--yes"])
    assert result.exit_code == 0, result.stdout
    assert {m["status"] for m in _job_manifests(run_root).values()} == {"completed"}
    assert len(_calls("POST", "/v1beta/interactions")) == 5


def test_interactions_incomplete_keeps_the_partial_text_as_failed_validation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    gemini_stub: int,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project_root = _create_project(
        tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}"
    )
    fake_gemini.SCRIPT["ROW-3"] = {"kind": "incomplete_status", "text": "partial gamma"}

    result = _invoke(["run", "start", "demo", "--recipe", "summary", "--yes"])
    assert result.exit_code == 0, result.stdout

    run_root = _production_run_root(project_root)
    manifests = _job_manifests(run_root)
    statuses = sorted(manifest["status"] for manifest in manifests.values())
    assert statuses == ["completed", "completed", "completed", "failed_validation"]

    evidence = _run_snapshot(run_root).attempts[("0003", "attempt_001")]
    assert evidence.raw_response == "partial gamma"
    outcome = evidence.provider_outcome
    assert outcome is not None
    assert outcome["kind"] == "incomplete"
    assert outcome["status"] == "incomplete"
    assert outcome["response_id"] is not None

    # The cut-off row is never silently exported; a plain export refuses.
    result = _invoke(["run", "export", "demo", run_root.name])
    assert result.exit_code == 1
    assert "--allow-partial" in result.stdout

    # A resume re-sends the failed row once the stub answers completely.
    fake_gemini.SCRIPT["ROW-3"] = {"kind": "ok"}
    result = _invoke(["run", "resume", "demo", run_root.name, "--yes"])
    assert result.exit_code == 0, result.stdout
    assert {m["status"] for m in _job_manifests(run_root).values()} == {"completed"}
    assert len(_calls("POST", "/v1beta/interactions")) == 5


def test_interactions_incomplete_without_text_is_a_failed_request(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    gemini_stub: int,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project_root = _create_project(
        tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}"
    )
    fake_gemini.SCRIPT["ROW-3"] = {"kind": "incomplete_status", "text": ""}

    result = _invoke(["run", "start", "demo", "--recipe", "summary", "--yes"])
    assert result.exit_code == 0, result.stdout

    run_root = _production_run_root(project_root)
    manifests = _job_manifests(run_root)
    statuses = sorted(manifest["status"] for manifest in manifests.values())
    assert statuses == ["completed", "completed", "completed", "failed_request"]

    evidence = _run_snapshot(run_root).attempts[("0003", "attempt_001")]
    outcome = evidence.provider_outcome
    assert outcome is not None
    assert outcome["kind"] == "incomplete"
    assert not evidence.raw_response


def _submit_batch(project_root: Path) -> Path:
    result = _invoke(["run", "start", "demo", "--recipe", "summary", "--batch", "--yes"])
    assert result.exit_code == 0, result.stdout
    assert "submitted" in result.stdout
    return _production_run_root(project_root)


@pytest.mark.parametrize("historical", [False, True])
def test_batch_lifecycle_over_the_wire(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    gemini_stub: int,
    historical: bool,
) -> None:
    import time

    from genmaster.project.paths import atomic_write_json
    from genmaster.runs.storage import RunStorage

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project_root = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")

    run_root = _submit_batch(project_root)
    manifest = _batch_record(run_root)
    assert manifest["state"] == "submitted"
    assert manifest["provider_name"] == "batches/1"

    # The batch input JSONL was uploaded through the resumable protocol and
    # the create call referenced it by file name on the wire.
    input_jsonl = (run_root / "batch" / "batch_input.jsonl").read_text()
    input_uploads = [
        call
        for call in _calls("POST", "/upload/v1beta/files")
        if call["headers"].get("X-Goog-Upload-Command") == "upload, finalize"
    ]
    assert [call["body"].decode() for call in input_uploads] == [input_jsonl]
    creates = _calls("POST", "/v1beta/models/stub-gemini:batchGenerateContent")
    assert len(creates) == 1
    assert creates[0]["json"]["batch"]["inputConfig"] == {"fileName": "files/1"}
    assert creates[0]["json"]["batch"]["displayName"] == manifest["display_name"]

    # Submission allocates no attempts; every job stays pending.
    for job_id in ("0001", "0002", "0003", "0004"):
        assert _attempt_count(run_root, job_id) == 0

    if historical:
        run_manifest = json.loads(RunStorage(run_root).run_file.read_text())
        run_manifest["parameter_contract_version"] = 1
        atomic_write_json(RunStorage(run_root).run_file, run_manifest)

    sleeps: list[float] = []
    monkeypatch.setattr(time, "sleep", lambda seconds: sleeps.append(seconds))
    result = _invoke(["run", "batch-collect", "demo", run_root.name, "--wait"])

    # PENDING (create) -> RUNNING (entry reconcile) -> SUCCEEDED (wait).
    assert result.exit_code == 0, result.stdout
    assert sleeps == [30.0]
    assert "collected" in result.stdout
    # Polling never resubmits.
    assert len(_calls("POST", "/v1beta/models/stub-gemini:batchGenerateContent")) == 1
    gets = _calls("GET", "/v1beta/batches/1")
    assert len(gets) == 2

    # The collected artifact is byte-identical to what the stub served.
    downloads = [call for call in _calls("GET", "/v1beta/files/") if ":download" in call["path"]]
    assert len(downloads) == 1
    result_name = downloads[0]["path"].split("?")[0][len("/v1beta/") : -len(":download")]
    results_text = (run_root / "batch" / "batch_results.jsonl").read_text()
    assert results_text == fake_gemini.file_content(result_name).decode()
    result_lines = [json.loads(line) for line in results_text.splitlines()]
    assert {line["key"] for line in result_lines} == {"0001", "0002", "0003", "0004"}
    for line in result_lines:
        text = line["response"]["candidates"][0]["content"]["parts"][0]["text"]
        assert text.startswith("batch::")

    run_manifest = _run_record(run_root)
    assert run_manifest["job_counts"] == {"completed": 4}
    manifests = _job_manifests(run_root)
    assert {manifest["status"] for manifest in manifests.values()} == {"completed"}
    expected_report = {
        "served_model": "stub-gemini",
        "usage": {"input_tokens": 11, "output_tokens": 13, "reasoning_tokens": 2},
    }
    reports = [
        evidence.provider_report
        for evidence in _run_snapshot(run_root).attempts.values()
    ]
    assert reports == [expected_report] * 4

    # Terminal collection cleaned the batch input upload up over the wire.
    assert _calls("DELETE", "/v1beta/files/1")

    result = _invoke(["run", "inspect", "demo", run_root.name])
    assert result.exit_code == 0, result.stdout

    result = _invoke(["run", "export", "demo", run_root.name])
    assert result.exit_code == 0, result.stdout
    assert _only_export(run_root).is_file()


def test_batch_terminal_failure_keeps_jobs_pending(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    gemini_stub: int,
) -> None:
    import time


    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project_root = _create_project(
        tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}"
    )
    fake_gemini.BATCH_STATES[:] = ["JOB_STATE_PENDING", "JOB_STATE_FAILED"]

    run_root = _submit_batch(project_root)
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    result = _invoke(["run", "batch-collect", "demo", run_root.name, "--wait"])

    assert result.exit_code == 1, result.stdout
    manifest = _batch_record(run_root)
    assert manifest["state"] == "failed"
    # A terminal provider failure downloads nothing and finalizes nothing.
    assert not [call for call in _calls("GET", "/v1beta/files/") if ":download" in call["path"]]
    for job_id in ("0001", "0002", "0003", "0004"):
        assert _attempt_count(run_root, job_id) == 0


def test_batch_malformed_result_line_refuses_collection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    gemini_stub: int,
) -> None:
    import time


    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project_root = _create_project(
        tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}"
    )
    # Neither "response" nor "error": fails the connector's documented
    # response-or-error envelope validation.
    fake_gemini.RESULT_LINE_OVERRIDES["0002"] = '{"key":"0002"}'

    run_root = _submit_batch(project_root)
    monkeypatch.setattr(time, "sleep", lambda seconds: None)
    result = _invoke(["run", "batch-collect", "demo", run_root.name, "--wait"])

    assert result.exit_code == 1, result.stdout
    manifest = _batch_record(run_root)
    assert manifest["state"] == "collection_failed"
    assert "expected exactly one response or error" in manifest["last_error"]
    # The raw results artifact is still persisted for inspection...
    results_text = (run_root / "batch" / "batch_results.jsonl").read_text()
    assert '{"key":"0002"}' in results_text
    # ...but no job was finalized from a partially valid download.
    for job_id in ("0001", "0002", "0003", "0004"):
        assert _attempt_count(run_root, job_id) == 0


def test_batch_list_exhausts_sdk_wire_pages(tmp_path, monkeypatch, gemini_stub):
    from genmaster.project.service import load_recipe_config
    from genmaster.providers.gemini import GeminiConnector

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    roots = [_submit_batch(project)]
    from genmaster.app import runs as app_runs

    for index in range(2):
        monkeypatch.setattr(app_runs, "utc_timestamp", lambda i=index: f"20261005-13000{i}")
        result = _invoke(["run", "start", "demo", "--batch", "--yes"])
        assert result.exit_code == 0, result.stdout
    fake_gemini.BATCH_LIST_PAGE_SIZE = 1
    connector = GeminiConnector(
        generation=load_recipe_config(project, "summary").generation, api_key="test-key"
    )
    matches = connector.list_batches_by_display_name(
        _batch_record(roots[0])["display_name"]
    )
    assert len(matches) == 1
    assert (
        len(
            [
                c
                for c in _calls("GET", "/v1beta/batches")
                if c["path"].split("?")[0] == "/v1beta/batches"
            ]
        )
        == 3
    )


@pytest.mark.parametrize("state", ["preparing", "prepared"])
def test_resume_interrupted_batch_uses_batch_create(tmp_path, monkeypatch, gemini_stub, state):
    from genmaster.runs import batch

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    original = batch._submit_prepared_batch
    if state == "prepared":

        def interrupt(*args, **kwargs):
            raise KeyboardInterrupt

        monkeypatch.setattr(batch, "_submit_prepared_batch", interrupt)
    else:
        from genmaster.providers.gemini import GeminiConnector

        prepare = GeminiConnector.prepare_batch

        def interrupt(*args, **kwargs):
            raise KeyboardInterrupt

        monkeypatch.setattr(GeminiConnector, "prepare_batch", interrupt)
    _invoke(["run", "start", "demo", "--batch", "--yes"])
    root = _production_run_root(project)
    if state == "prepared":
        monkeypatch.setattr(batch, "_submit_prepared_batch", original)
    else:
        monkeypatch.setattr(GeminiConnector, "prepare_batch", prepare)
    result = _invoke(["run", "resume", "demo", root.name, "--yes"])
    assert result.exit_code == 0, result.stdout
    assert len(_calls("POST", "/v1beta/models/stub-gemini:batchGenerateContent")) == 1
    assert _calls("POST", "/v1beta/interactions") == []


def _uncertain_batch(tmp_path, monkeypatch, gemini_stub, creates):
    from genmaster.errors import ProviderAmbiguousError
    from genmaster.providers.gemini import GeminiConnector

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    submit = GeminiConnector.submit_batch

    def lost_reply(self, preparation, *, display_name):
        for _ in range(creates):
            submit(self, preparation, display_name=display_name)
        raise ProviderAmbiguousError("lost create reply")

    monkeypatch.setattr(GeminiConnector, "submit_batch", lost_reply)
    result = _invoke(["run", "start", "demo", "--batch", "--yes"])
    assert result.exit_code == 1, result.stdout
    monkeypatch.setattr(GeminiConnector, "submit_batch", submit)
    return _production_run_root(project)


def test_zero_match_abandon_requires_yes_and_records_attestation(
    tmp_path, monkeypatch, gemini_stub
):
    root = _uncertain_batch(tmp_path, monkeypatch, gemini_stub, 0)
    _invoke(["run", "batch-collect", "demo", root.name])
    args = ["--no-input", "run", "resume", "demo", root.name, "--abandon-batch"]
    refused = _invoke(args)
    assert refused.exit_code == 1
    assert "--yes" in refused.stdout
    assert _calls("POST", "/v1beta/interactions") == []
    result = _invoke(args + ["--yes"])
    assert result.exit_code == 0, result.stdout
    manifest = _batch_record(root)
    assert manifest["state"] == "abandoned"
    assert "no live batch" in manifest["abandonment_attestation"]
    assert len(_calls("POST", "/v1beta/interactions")) == 4
    assert _calls("POST", "/v1beta/models/stub-gemini:batchGenerateContent") == []


def test_collection_failed_resume_recovers_local_results_without_spend(
    tmp_path, monkeypatch, gemini_stub
):
    from genmaster.runs import batch

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    root = _submit_batch(project)
    finalize = batch.finalize_attempt

    def disk_failure(*args, **kwargs):
        raise OSError("injected local ingestion failure")

    monkeypatch.setattr(batch, "finalize_attempt", disk_failure)
    _invoke(["run", "batch-collect", "demo", root.name])
    _invoke(["run", "batch-collect", "demo", root.name])
    assert _batch_record(root)["state"] == "collection_failed"
    evidence = _batch_record(root)["operational_error"]
    assert evidence["kind"] == "collection_failure"
    assert evidence["provider_subtype"] is None
    assert evidence["provider_error_type"] is None
    assert evidence["provider_status_code"] is None
    assert evidence["dispatch_certainty"] == "response_received"
    assert evidence["required_permission"] == "--abandon-batch --yes"
    monkeypatch.setattr(batch, "finalize_attempt", finalize)
    downloads = len([c for c in fake_gemini.CALLS if ":download" in c["path"]])
    result = _invoke(["run", "batch-collect", "demo", root.name])
    assert result.exit_code == 0, result.stdout
    assert _batch_record(root)["state"] == "collected"
    assert len([c for c in fake_gemini.CALLS if ":download" in c["path"]]) == downloads
    assert _calls("POST", "/v1beta/interactions") == []
    assert len(fake_gemini.batch_names()) == 1
    assert _attempt_count(root, "0001") == 1


def test_collection_failed_resume_never_dispatches_and_abandon_has_own_attestation(
    tmp_path, monkeypatch, gemini_stub
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    fake_gemini.RESULT_LINE_OVERRIDES["0002"] = '{"key":"0002"}'
    root = _submit_batch(project)
    _invoke(["run", "batch-collect", "demo", root.name])
    _invoke(["run", "batch-collect", "demo", root.name])
    result = _invoke(["run", "batch-collect", "demo", root.name])
    assert result.exit_code == 1, result.stdout
    assert _calls("POST", "/v1beta/interactions") == []
    result = _invoke(["run", "resume", "demo", root.name, "--abandon-batch", "--yes"])
    assert result.exit_code == 0, result.stdout
    manifest = _batch_record(root)
    assert manifest["state"] == "abandoned"
    assert "Provider work succeeded" in manifest["abandonment_attestation"]
    assert len(_calls("POST", "/v1beta/interactions")) == 4
    assert len(fake_gemini.batch_names()) == 1


@pytest.mark.parametrize("output", ["human", "jsonl"])
def test_status_wait_timeout_reports_progress_and_keeps_ownership(
    tmp_path, monkeypatch, gemini_stub, output
):
    from genmaster.app import runs

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    fake_gemini.BATCH_STATES[:] = ["JOB_STATE_RUNNING"] * 10
    root = _submit_batch(project)
    now = [0.0]
    monkeypatch.setattr(runs.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(runs.time, "sleep", lambda seconds: now.__setitem__(0, now[0] + seconds))
    result = _invoke(
        [
            "--output",
            output,
            "run",
            "batch-collect",
            "demo",
            root.name,
            "--wait",
            "--timeout-minutes",
            "0.5",
        ]
    )
    assert result.exit_code == 1, result.stdout
    if output == "jsonl":
        records = [json.loads(line) for line in result.stdout.splitlines()]
        assert [r["event"] for r in records] == ["progress", "result"]
        assert records[-1]["data"]["wait_result"]["outcome"] == "timeout"
        assert records[-1]["data"]["summary"]["run_state"] == "submitted"
    else:
        assert "Batch poll:" in result.stdout
        assert "timeout" in result.stdout
    assert len(_calls("GET", "/v1beta/batches/1")) == 1
    assert len(fake_gemini.batch_names()) == 1


def test_delayed_batch_visibility_never_authorizes_resubmission(tmp_path, monkeypatch, gemini_stub):
    root = _uncertain_batch(tmp_path, monkeypatch, gemini_stub, 1)
    fake_gemini.BATCH_LIST_HIDDEN_POLLS = 1
    first = _invoke(["run", "batch-collect", "demo", root.name])
    assert first.exit_code == 0, first.stdout
    assert _batch_record(root)["state"] == "submission_unknown"
    second = _invoke(["run", "batch-collect", "demo", root.name])
    assert second.exit_code == 0, second.stdout
    assert _batch_record(root)["provider_name"] == "batches/1"
    assert len(fake_gemini.batch_names()) == 1


@pytest.mark.parametrize(
    "options",
    [
        ["--adopt-batch", "batches/missing"],
        ["--adopt-batch", "batches/1", "--abandon-batch", "--yes"],
        ["--abandon-batch", "--yes"],
        ["--adopt-batch", "batches/1", "--job", "0001"],
    ],
)
def test_uncertain_batch_invalid_choices_never_spend(tmp_path, monkeypatch, gemini_stub, options):
    root = _uncertain_batch(tmp_path, monkeypatch, gemini_stub, 2)
    result = _invoke(["run", "resume", "demo", root.name] + options)
    assert result.exit_code == (2 if "--adopt-batch" in options else 1), result.stdout
    assert len(fake_gemini.batch_names()) == 2
    assert _calls("POST", "/v1beta/interactions") == []


def test_batch_state_drift_refuses_planned_abandonment(tmp_path, monkeypatch, gemini_stub):
    from genmaster.app import runs
    from genmaster.app.errors import AppError
    from genmaster.runs.storage import RunStorage

    root = _uncertain_batch(tmp_path, monkeypatch, gemini_stub, 0)
    _invoke(["run", "batch-collect", "demo", root.name])
    plan = runs.plan_resume(
        runs.ResumeRunRequest(tmp_path / "genmaster", "demo", root.name, abandon_batch=True)
    )
    RunStorage(root).append(
        "batch_state_changed",
        data={"state": "submitted", "provider_name": "batches/other"},
    )
    with pytest.raises(AppError, match="changed after planning"):
        runs.execute_resume(plan)
    assert _calls("POST", "/v1beta/interactions") == []


@pytest.mark.parametrize(
    "args",
    [
        ["--timeout-minutes", "1"],
        ["--wait", "--timeout-minutes", "0"],
        ["--wait", "--timeout-minutes", "nan"],
    ],
)
def test_invalid_wait_timeout_fails_before_provider_contact(
    tmp_path, monkeypatch, gemini_stub, args
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    root = _submit_batch(project)
    count = len(fake_gemini.CALLS)
    result = _invoke(["run", "batch-collect", "demo", root.name] + args)
    assert result.exit_code == 1, result.stdout
    assert len(fake_gemini.CALLS) == count


def test_abandon_partial_collection_authorizes_only_recorded_unresolved_batch_jobs(
    tmp_path, monkeypatch, gemini_stub
):
    from genmaster.runs import batch

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    root = _submit_batch(project)
    finalize = batch.finalize_attempt

    def partial_failure(*args, **kwargs):
        if kwargs["attempt_id"] and args[2].job_id == "0002":
            raise OSError("injected partial collection failure")
        return finalize(*args, **kwargs)

    monkeypatch.setattr(batch, "finalize_attempt", partial_failure)
    _invoke(["run", "batch-collect", "demo", root.name])
    _invoke(["run", "batch-collect", "demo", root.name])
    assert _batch_record(root)["state"] == "collection_failed"
    result = _invoke(["run", "resume", "demo", root.name, "--abandon-batch", "--yes"])
    assert result.exit_code == 0, result.stdout
    assert len(_calls("POST", "/v1beta/interactions")) == 3
    assert {m["status"] for m in _job_manifests(root).values()} == {"completed"}
    assert _attempt_count(root, "0001") == 1


@pytest.mark.parametrize("output", ["human", "jsonl"])
def test_wait_lock_contention_has_one_clean_terminal_error(
    tmp_path, monkeypatch, gemini_stub, output
):
    from genmaster.app import runs
    from genmaster.runs.locking import run_mutation_lock

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    fake_gemini.BATCH_STATES[:] = ["JOB_STATE_RUNNING"] * 5
    root = _submit_batch(project)
    reconcile = runs.reconcile_batch_run
    calls = [0]
    monkeypatch.setattr(runs.time, "sleep", lambda seconds: None)

    def busy_after_first_poll(run_root, connector):
        calls[0] += 1
        if calls[0] == 1:
            return reconcile(run_root, connector)
        from genmaster.runs import locking

        monkeypatch.setattr(locking, "DEFAULT_LOCK_TIMEOUT_SECONDS", 0)
        with run_mutation_lock(run_root):
            return reconcile(run_root, connector)

    monkeypatch.setattr(runs, "reconcile_batch_run", busy_after_first_poll)
    result = _invoke(["--output", output, "run", "batch-collect", "demo", root.name, "--wait"])
    assert result.exit_code == 1, result.stdout
    assert "Unexpected error" not in result.stdout
    assert "Local mutation lock" in result.stdout
    if output == "jsonl":
        records = [json.loads(line) for line in result.stdout.splitlines()]
        assert [r["event"] for r in records] == ["progress", "error"]
        assert records[-1]["data"]["code"] != "unexpected_error"


def test_batch_abandonment_does_not_reuse_consent_for_competing_dispatch(
    tmp_path, monkeypatch, gemini_stub
):
    from contextlib import contextmanager

    from genmaster.app import runs
    from genmaster.project.models import RecipeConfig
    from genmaster.providers.gemini import GeminiConnector
    from genmaster.runs import batch
    from genmaster.runs.execute import resume_run
    from genmaster.runs.locking import LocalMutationLockError, run_mutation_lock

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    fake_gemini.RESULT_LINE_OVERRIDES["0001"] = (
        '{"key":"0001","error":{"message":"batch-line request failed"}}'
    )
    root = _submit_batch(project)
    finalize = batch.finalize_attempt

    def partial_failure(*args, **kwargs):
        if args[2].job_id == "0002":
            raise OSError("injected partial collection failure")
        return finalize(*args, **kwargs)

    monkeypatch.setattr(batch, "finalize_attempt", partial_failure)
    _invoke(["run", "batch-collect", "demo", root.name])
    _invoke(["run", "batch-collect", "demo", root.name])
    manifest = _batch_record(root)
    assert manifest["state"] == "collection_failed"
    assert manifest["collection_attempt_ids"]["0001"] == "attempt_001"
    assert _job_manifests(root)["0001"]["status"] == "failed_request"

    # Exercise competing generation through the real SDK and the loopback stub.
    fake_gemini.SCRIPT["ROW-1"] = {"kind": "http_error", "status": 500}
    config = RecipeConfig.model_validate(_recipe_config(root))
    competitor = GeminiConnector(generation=config.generation, api_key="test-key")
    generate = GeminiConnector.generate

    def dispatch_under_durable_abandonment(self, prepared):
        assert _batch_record(root)["state"] == "abandoned"
        with pytest.raises(LocalMutationLockError):
            with run_mutation_lock(root, timeout=0):
                pass
        return generate(self, prepared)

    monkeypatch.setattr(GeminiConnector, "generate", dispatch_under_durable_abandonment)
    real_lock = runs.run_mutation_lock
    competing_results = []

    @contextmanager
    def compete_at_abandonment_unlock(run_root):
        with real_lock(run_root):
            yield
        if _batch_record(root)["state"] == "abandoned":
            # The attested sync attempt finished before any competing call enters.
            evidence = _run_snapshot(root).attempts[("0001", "attempt_002")]
            assert evidence.report is not None
            assert evidence.dispatches
            competing_results.append(resume_run(root, competitor, job_ids=["0001"]))

    monkeypatch.setattr(runs, "run_mutation_lock", compete_at_abandonment_unlock)
    result = _invoke(["run", "resume", "demo", root.name, "--abandon-batch", "--yes"])
    assert result.exit_code == 0, result.stdout
    # An independent manual resume after unlock may create another failed-row attempt.
    assert competing_results == [["0001"]]
    row_one_calls = [
        call for call in _calls("POST", "/v1beta/interactions")
        if "ROW-1" in call["body"].decode()
    ]
    assert len(row_one_calls) == 2
    assert _attempt_count(root, "0001") == 3
    assert _job_manifests(root)["0001"]["status"] == "failed_request"
    assert len(fake_gemini.batch_names()) == 1


@pytest.mark.parametrize("output", ["human", "jsonl"])
@pytest.mark.parametrize(
    "state", ["prepared", "submitted", "submission_unknown", "collection_failed"]
)
def test_batch_reads_are_pure_over_wire(tmp_path, monkeypatch, gemini_stub, output, state):
    from genmaster.runs.storage import RunStorage

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    root = _submit_batch(project)
    RunStorage(root).append("batch_state_changed", data={"state": state})
    before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    calls = len(fake_gemini.CALLS)
    prefix = ["--output", output]
    for suffix in [
        ["inspect", "demo", root.name],
        ["inspect", "demo", root.name, "--job", "0001"],
        ["resume", "demo", root.name, "--dry-run"],
    ]:
        result = _invoke(prefix + ["run"] + suffix)
        assert result.exit_code == (
            1
            if state in {"submitted", "submission_unknown", "collection_failed"}
            and suffix[0] == "resume"
            else 0
        ), result.stdout
    assert len(fake_gemini.CALLS) == calls
    assert {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    } == before


def test_multimatch_status_supersedes_submission_error_permission(
    tmp_path, monkeypatch, gemini_stub
):
    root = _uncertain_batch(tmp_path, monkeypatch, gemini_stub, 2)
    assert (
        _batch_record(root)["operational_error"]["required_permission"]
        == "--abandon-batch --yes"
    )
    calls = len(fake_gemini.CALLS)
    result = _invoke(["--output", "jsonl", "run", "batch-collect", "demo", root.name, "--wait"])
    assert result.exit_code == 1, result.stdout
    record = json.loads(result.stdout.splitlines()[-1])["data"]
    assert record["wait_result"]["outcome"] == "unresolved"
    manifest = record["wait_result"]["manifest"]
    assert manifest["recovery_match_count"] == 2
    assert manifest["operational_error"] is None
    assert record["wait_result"]["operational_error"] is None
    assert _batch_record(root)["operational_error"] is None
    assert len(_calls("POST", "/v1beta/models/stub-gemini:batchGenerateContent")) == 2
    assert _calls("POST", "/v1beta/interactions") == []
    assert all(call["method"] == "GET" for call in fake_gemini.CALLS[calls:])
    refused = _invoke(["run", "resume", "demo", root.name, "--abandon-batch", "--dry-run"])
    assert refused.exit_code == 1
    assert "zero-match" in refused.stdout


@pytest.mark.parametrize("command", ["start", "one-shot"])
@pytest.mark.parametrize("output", ["human", "jsonl"])
@pytest.mark.parametrize("failure", ["prepare", "create"])
def test_submission_failed_projection_and_consent_recovery(
    tmp_path, monkeypatch, gemini_stub, command, output, failure
):
    from genmaster.app import resolution
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    if failure == "prepare":
        fake_gemini.UPLOAD_SCRIPT[""] = {"status": 400, "message": "input rejected"}
    else:
        monkeypatch.setattr(fake_gemini, "BATCH_CREATE_ERROR",
                            {"status": 400, "message": "batch rejected"}, raising=False)
    if command == "start":
        args = ["run", "start", "demo", "--recipe", "summary", "--batch", "--yes"]
    else:
        args = ["run", "one-shot", "--data", str(tmp_path / "external/source.csv"),
                "--recipe-name", "summary", "--prompt-mode", "default",
                "--prompt-instructions", str(tmp_path / "external/system.txt"),
                "--field", "id", "--field", "title", "--field", "body",
                "--no-structured-output", "--api-format", "gemini", "--model", "stub-gemini",
                "--base-url", f"http://127.0.0.1:{gemini_stub}",
                "--api-key-env", "GEMINI_API_KEY", "--batch", "--yes"]
    result = _invoke(["--output", output, *args])
    assert result.exit_code == 1, result.stdout
    if command == "start":
        root = _production_run_root(project)
    else:
        roots = list((tmp_path / "genmaster/projects").glob("*/runs/*/run.json"))
        assert len(roots) == 1
        root = roots[0].parent
    manifest = _batch_record(root)
    assert manifest["state"] == "submission_failed"
    assert manifest["provider_name"] is None
    assert fake_gemini.batch_names() == []
    assert len(_calls("POST", "/v1beta/models/stub-gemini:batchGenerateContent")) == (
        1 if failure == "create" else 0
    )
    assert _calls("POST", "/v1beta/interactions") == []
    if output == "jsonl":
        data = json.loads(result.stdout.splitlines()[-1])["data"]
        data = data["run"] if command == "one-shot" else data
        assert data["run_state"] == "submission_failed"
        assert data["job_counts"] == {"pending": 4}
        assert data["batch_uncertain"] is False
        assert data["next_action"] == "resume"
        assert data["batch"]["uncertain"] is False
        assert data["batch"]["submitted_job_count"] == 0
    else:
        assert "submission_failed" in result.stdout
        assert "pending" in result.stdout
        assert "run resume" in result.stdout
        submitted = next(line for line in result.stdout.splitlines() if "Submitted jobs" in line)
        assert "0" in submitted
    fake_gemini.UPLOAD_SCRIPT.clear()
    monkeypatch.setattr(fake_gemini, "BATCH_CREATE_ERROR", None, raising=False)
    project_name = root.parents[1].name
    view = resolution.show_resolution(tmp_path / "genmaster", project_name, root.name)
    assert view.provider_owned is False
    assert view.next_action == "resume"
    assert "resume" in resolution.show_resolution_job(
        tmp_path / "genmaster", project_name, root.name, "0001"
    ).actions
    calls = len(fake_gemini.CALLS)
    prefix = ["--output", "jsonl", "run", "resume", project_name, root.name]
    preview = _invoke(prefix + ["--dry-run"])
    assert preview.exit_code == 0, preview.stdout
    assert json.loads(preview.stdout.splitlines()[0])["data"]["target_job_ids"] == [
        "0001", "0002", "0003", "0004"
    ]
    refused = _invoke(prefix)
    assert refused.exit_code == 1
    assert "--yes" in refused.stdout
    assert len(fake_gemini.CALLS) == calls
    resumed = _invoke(prefix + ["--yes"])
    assert resumed.exit_code == 0, resumed.stdout
    data = json.loads(resumed.stdout.splitlines()[-1])["data"]
    assert data["run_state"] == "submission_failed"  # Historical batch state stays raw.
    assert data["job_counts"] == {"completed": 4}
    assert data["next_action"] == "export"
    assert len(_calls("POST", "/v1beta/interactions")) == 4
    assert fake_gemini.batch_names() == []


def test_all_row_preparation_failure_errors_without_batch_state(tmp_path, monkeypatch, gemini_stub):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    rows = [(f"ROW-{n}", "title", "body", str(tmp_path / f"missing-{n}.txt")) for n in range(4)]
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}",
                              rows=rows, with_attachment=True)
    result = _invoke(["--output", "jsonl", "run", "start", "demo", "--batch", "--yes"])
    assert result.exit_code == 1, result.stdout
    records = [json.loads(line) for line in result.stdout.splitlines()]
    assert records[-1]["event"] == "error"
    assert "No runnable jobs remain" in records[-1]["data"]["message"]
    root = _production_run_root(project)
    assert _run_snapshot(root).batch is None
    assert {job["status"] for job in _job_manifests(root).values()} == {"failed_request"}
    assert fake_gemini.CALLS == []


@pytest.mark.parametrize("structured", [False, True])
@pytest.mark.parametrize("kind", ["incomplete", "refused"])
def test_outcome_remedy_matches_exportable_acceptance(
    tmp_path, monkeypatch, gemini_stub, structured, kind
):
    from dataclasses import replace

    from genmaster.providers.gemini import GeminiConnector
    from genmaster.providers.models import OutcomeKind, ProviderOutcome

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(
        tmp_path,
        base_url=f"http://127.0.0.1:{gemini_stub}",
        structured_output=structured,
        rows=[_ROWS[0]],
    )
    generate = GeminiConnector.generate

    def with_outcome(self, prepared):
        response = generate(self, prepared)
        return replace(response, outcome=ProviderOutcome(kind=OutcomeKind(kind), status=kind))

    monkeypatch.setattr(GeminiConnector, "generate", with_outcome)
    result = _invoke(["run", "start", "demo", "--limit", "1", "--yes"])
    assert result.exit_code == 0, result.stdout
    root = _production_run_root(project)
    job = _job_manifests(root)["0001"]
    assert job["status"] == "failed_validation"
    # The stored message says what can be done; the inspection gives the commands for it.
    shown = _invoke(["--output", "jsonl", "run", "inspect", "demo", root.name, "--job", "0001"])
    steps = json.loads(shown.stdout.splitlines()[-1])["data"]["inspection"]["next_steps"]
    routes = [step.split()[2] for step in steps]
    if structured:
        assert routes == ["resume", "skip"]
        assert "Accept it" not in job["last_error"]
        assert "new run" in job["last_error"]
    else:
        assert routes == ["resume", "accept", "skip"]
        assert "Accept it" in job["last_error"]
        accepted = _invoke(shlex.split(steps[1].replace("TEXT", "reviewed"))[1:])
        assert accepted.exit_code == 0, accepted.stdout
        exported = _invoke(["run", "export", "demo", root.name])
        assert exported.exit_code == 0, exported.stdout
    assert len(_calls("POST", "/v1beta/interactions")) == 1


def test_structured_accept_refuses_missing_payload_and_preserves_legacy_exits(
    tmp_path, monkeypatch, gemini_stub
):
    from genmaster.runs.storage import RunStorage

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(
        tmp_path,
        base_url=f"http://127.0.0.1:{gemini_stub}",
        structured_output=True,
        rows=[_ROWS[0]],
    )
    fake_gemini.SCRIPT["ROW-1"] = {"kind": "bad_json"}
    assert _invoke(["run", "start", "demo", "--limit", "1", "--yes"]).exit_code == 0
    root = _production_run_root(project)
    store = RunStorage(root)
    before = store.jobs_file.read_bytes()
    result = _invoke(
        [
            "--output",
            "jsonl",
            "run",
            "accept",
            "demo",
            root.name,
            "0001",
            "attempt_001",
            "--reason",
            "reviewed",
        ]
    )
    assert result.exit_code == 1, result.stdout
    assert "export payload" in result.stdout
    assert store.jobs_file.read_bytes() == before

    # Older versions allowed this selection. There is no migration; explicit
    # resolved replay and skip remain its supported exits.
    store.append(
        "converted_job_state",
        origin="converted",
        job_id="0001",
        data={
            "selected_attempt": "attempt_001",
            "override_active": True,
            "override_reason": "old acceptance",
        },
    )
    fake_gemini.SCRIPT.clear()
    replay = _invoke(
        [
            "run",
            "resume",
            "demo",
            root.name,
            "--job",
            "0001",
            "--rerun-resolved",
            "--yes",
        ]
    )
    assert replay.exit_code == 0, replay.stdout
    assert _job_manifests(root)["0001"]["status"] == "completed"
    store.append(
        "converted_job_state",
        origin="converted",
        job_id="0001",
        data={"selected_attempt": "attempt_001", "override_active": True},
    )
    assert (
        _invoke(["run", "skip", "demo", root.name, "0001", "--reason", "omit old result"]).exit_code
        == 0
    )


@pytest.mark.parametrize("output", ["human", "jsonl"])
@pytest.mark.parametrize("state", ["submitted", "collection_failed"])
def test_batch_local_commands_never_refresh_provider(
    tmp_path, monkeypatch, gemini_stub, output, state
):
    from genmaster.app import resolution

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    root = _submit_batch(project)
    _change_batch_state(root, state=state)
    before = _batch_record(root)
    calls = len(fake_gemini.CALLS)
    prefix = ["--output", output, "run"]
    assert _invoke(prefix + ["status", "demo", root.name]).exit_code == 0
    assert _invoke(prefix + ["label", "demo", root.name, "local label"]).exit_code == 0
    resolution.list_resolution_runs(tmp_path / "genmaster", "demo")
    resolution.show_resolution(tmp_path / "genmaster", "demo", root.name)
    resolution.show_resolution_job(tmp_path / "genmaster", "demo", root.name, "0001")
    for args in [
        ["accept", "demo", root.name, "0001", "attempt_001", "--reason", "reviewed"],
        ["skip", "demo", root.name, "0001", "--reason", "omit"],
        ["export", "demo", root.name, "--allow-partial"],
        ["resume", "demo", root.name, "--dry-run"],
    ]:
        result = _invoke(prefix + args)
        assert result.exit_code == 1, result.stdout
        assert "batch-collect" in result.stdout
    assert len(fake_gemini.CALLS) == calls
    assert _batch_record(root) == before
    assert _run_record(root)["label"] == "local label"


def test_batch_collect_is_the_retrieval_owner_and_refuses_sync(tmp_path, monkeypatch, gemini_stub):
    import time


    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    root = _submit_batch(project)
    calls = len(fake_gemini.CALLS)
    monkeypatch.setattr(time, "sleep", lambda _: None)
    result = _invoke(["--output", "jsonl", "run", "batch-collect", "demo", root.name, "--wait"])
    assert result.exit_code == 0, result.stdout
    assert json.loads(result.stdout.splitlines()[-1])["command"] == "run.batch-collect"
    assert _batch_record(root)["state"] == "collected"
    assert all(call["method"] in {"GET", "DELETE"} for call in fake_gemini.CALLS[calls:])
    assert _invoke(["run", "export", "demo", root.name]).exit_code == 0
    # A separate synchronous run has nothing to retrieve.
    from genmaster.app import runs
    monkeypatch.setattr(runs, "utc_timestamp", lambda: "sync-test")
    sync = _invoke(["run", "start", "demo", "--yes"])
    assert sync.exit_code == 0, sync.stdout
    sync_root = project / "runs/summary-production-sync-test"
    calls = len(fake_gemini.CALLS)
    refused = _invoke(["--output", "jsonl", "run", "batch-collect", "demo", sync_root.name])
    assert refused.exit_code == 1, refused.stdout
    assert "run status" in refused.stdout
    assert len(fake_gemini.CALLS) == calls


@pytest.mark.parametrize("create_happened", [False, True])
def test_submission_id_is_durable_before_create_and_survives_crash(
    tmp_path, monkeypatch, gemini_stub, create_happened
):
    from genmaster.providers.gemini import GeminiConnector

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    submit = GeminiConnector.submit_batch
    observed = []

    def crash(self, preparation, *, display_name):
        root = _production_run_root(project)
        manifest = _batch_record(root)
        assert manifest["state"] == "submitting"
        assert manifest["submission_id"]
        assert manifest["submission_id"] in display_name
        assert manifest["display_name"] == display_name
        observed.append(manifest["submission_id"])
        if create_happened:
            submit(self, preparation, display_name=display_name)
        raise KeyboardInterrupt

    monkeypatch.setattr(GeminiConnector, "submit_batch", crash)
    _invoke(["run", "start", "demo", "--batch", "--yes"])
    monkeypatch.setattr(GeminiConnector, "submit_batch", submit)
    root = _production_run_root(project)
    result = _invoke(["run", "batch-collect", "demo", root.name])
    assert result.exit_code == 0, result.stdout
    manifest = _batch_record(root)
    assert manifest["submission_id"] == observed[0]
    assert manifest["state"] == ("submitted" if create_happened else "submission_unknown")
    assert len(fake_gemini.batch_names()) == int(create_happened)
    assert _calls("POST", "/v1beta/interactions") == []


def test_submission_identity_separates_same_named_runs_and_refuses_modern_adopt(
    tmp_path, monkeypatch, gemini_stub
):
    from genmaster.app import runs

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    monkeypatch.setattr(runs, "utc_timestamp", lambda: "same-name")
    manifests = []
    roots = []
    for directory in [tmp_path / "first", tmp_path / "second"]:
        project = _create_project(directory, base_url=f"http://127.0.0.1:{gemini_stub}")
        monkeypatch.chdir(directory)
        root = _submit_batch(project)
        roots.append(root)
        manifests.append(_batch_record(root))
    assert roots[0].name == roots[1].name
    assert manifests[0]["display_name"] != manifests[1]["display_name"]
    assert manifests[0]["submission_id"] != manifests[1]["submission_id"]
    calls = len(fake_gemini.CALLS)
    result = _invoke(["run", "resume", "demo", roots[1].name, "--adopt-batch", "batches/2"])
    assert result.exit_code == 2
    assert len(fake_gemini.CALLS) == calls


def test_phase7_help_retires_status_wait_and_operator_adoption():
    for command in ["status", "resume", "batch-collect", "label"]:
        result = _invoke(["run", command, "--help"])
        assert result.exit_code == 0
        if command == "status":
            assert "--wait" not in result.stdout
            assert "--timeout-minutes" not in result.stdout
        elif command == "resume":
            assert "--adopt-batch" not in result.stdout
        elif command == "batch-collect":
            assert "--wait" in result.stdout
            assert "--timeout-minutes" in result.stdout
            assert "Examples" in result.stdout
        else:
            assert "Unique human-readable label" not in result.stdout
    assert _invoke(["run", "status", "demo", "missing", "--wait"]).exit_code == 2


def test_batch_create_rejection_names_uploaded_file_expiry_without_sdk_retry(
    tmp_path, monkeypatch, gemini_stub
):

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    monkeypatch.setattr(
        fake_gemini, "BATCH_CREATE_ERROR", {"status": 400, "message": "input file expired"}
    )
    result = _invoke(["run", "start", "demo", "--batch", "--yes"])
    assert result.exit_code == 1
    root = _production_run_root(project)
    manifest = _batch_record(root)
    assert "48 hours" in manifest["last_error"]
    assert "resubmission" in manifest["last_error"]
    assert len(_calls("POST", "/v1beta/models/stub-gemini:batchGenerateContent")) == 1


def test_batch_collect_wait_on_abandoned_work_stops_without_spend(
    tmp_path, monkeypatch, gemini_stub
):
    from genmaster.app import runs

    root = _uncertain_batch(tmp_path, monkeypatch, gemini_stub, 0)
    assert _invoke(["run", "batch-collect", "demo", root.name]).exit_code == 0
    assert _invoke(["run", "resume", "demo", root.name, "--abandon-batch", "--yes"]).exit_code == 0
    now = [0.0]
    monkeypatch.setattr(runs.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(runs.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    calls = len(_calls("POST", "/v1beta/interactions"))
    result = _invoke(["--output", "jsonl", "run", "batch-collect", "demo", root.name,
                      "--wait", "--timeout-minutes", "0.5"])
    assert result.exit_code == 1, result.stdout
    data = json.loads(result.stdout.splitlines()[-1])["data"]
    assert data["wait_result"]["outcome"] == "unresolved"
    assert "abandoned" in data["wait_result"]["note"]
    assert now[0] == 0.0
    assert len(_calls("POST", "/v1beta/interactions")) == calls
    assert fake_gemini.batch_names() == []


@pytest.mark.parametrize("case,expected", [
    ("prepared", True), ("submitted", True), ("wait_success", True),
    ("wait_errors", False), ("wait_success_then_error", True),
])
def test_collection_reconciled_means_a_successful_pass(
    tmp_path, monkeypatch, gemini_stub, case, expected
):
    from genmaster.app import runs

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    fake_gemini.BATCH_STATES[:] = ["JOB_STATE_RUNNING"] * 10
    root = _submit_batch(project)
    if case == "prepared":
        _change_batch_state(root, state="prepared", provider_name=None)
    if "error" in case:
        get = fake_gemini.Handler._handle_batch_get
        polls = [0]

        def scripted_get(self, name):
            polls[0] += 1
            if case == "wait_success_then_error" and polls[0] == 1:
                get(self, name)
            else:
                self._send_error(503, "injected provider observation failure")

        monkeypatch.setattr(fake_gemini.Handler, "_handle_batch_get", scripted_get)
    now = [0.0]
    monkeypatch.setattr(runs.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(runs.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    calls = len(fake_gemini.CALLS)
    args = ["--output", "jsonl", "run", "batch-collect", "demo", root.name]
    if case.startswith("wait"):
        args += ["--wait", "--timeout-minutes", "1"]
    result = _invoke(args)
    assert result.exit_code == (1 if case.startswith("wait") else 0), result.stdout
    data = json.loads(result.stdout.splitlines()[-1])["data"]
    assert data["reconciliation"]["reconciled"] is expected
    assert len(fake_gemini.batch_names()) == 1
    assert all(call["method"] == "GET" for call in fake_gemini.CALLS[calls:])
    if case == "prepared":
        assert len(fake_gemini.CALLS) == calls
    if case.startswith("wait"):
        assert data["wait_result"]["outcome"] == "timeout"
        assert data["wait_result"]["reconciled"] is expected


@pytest.mark.parametrize("batch", [False, True])
def test_confirmed_start_replay_does_not_repeat_wire_dispatch(
    tmp_path, monkeypatch, gemini_stub, batch
):

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "local-stub-only")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    args = ["--output", "jsonl", "run", "start", "demo"] + (["--batch"] if batch else [])
    preview = _invoke([*args, "--dry-run"])
    assert preview.exit_code == 0, preview.stdout
    token = json.loads(preview.stdout.splitlines()[0])["data"]["plan_id"]
    result = _invoke(["--output", "jsonl", "run", "apply", "--id", token, "--yes"])
    assert result.exit_code == 0, result.stdout
    calls = len(fake_gemini.CALLS)
    reused = _invoke(["--output", "jsonl", "run", "apply", "--id", token, "--yes"])
    assert reused.exit_code == 0, reused.stdout
    assert len(fake_gemini.CALLS) == calls
    manifest = _run_record(_production_run_root(project))
    assert manifest["approval"]["plan_id"] == token
    assert manifest["execution_mode"] == ("batch" if batch else "sync")


@pytest.mark.parametrize("state", ["preparing", "prepared"])
def test_confirmed_batch_reentry_is_applied_once(tmp_path, monkeypatch, gemini_stub, state):
    from genmaster.providers.gemini import GeminiConnector
    from genmaster.runs import batch

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "local-stub-only")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    original = (
        batch._submit_prepared_batch if state == "prepared" else GeminiConnector.prepare_batch
    )

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    if state == "prepared":
        monkeypatch.setattr(batch, "_submit_prepared_batch", interrupt)
    else:
        monkeypatch.setattr(GeminiConnector, "prepare_batch", interrupt)
    _invoke(["run", "start", "demo", "--batch", "--yes"])
    root = _production_run_root(project)
    if state == "prepared":
        monkeypatch.setattr(batch, "_submit_prepared_batch", original)
    else:
        monkeypatch.setattr(GeminiConnector, "prepare_batch", original)
    args = ["--output", "jsonl", "run", "resume", "demo", root.name]
    preview = _invoke([*args, "--dry-run"])
    assert preview.exit_code == 0, preview.stdout
    token = json.loads(preview.stdout.splitlines()[0])["data"]["plan_id"]
    result = _invoke(["--output", "jsonl", "run", "apply", "--id", token, "--yes"])
    assert result.exit_code == 0, result.stdout
    calls = len(fake_gemini.CALLS)
    replay = _invoke(["--output", "jsonl", "run", "apply", "--id", token, "--yes"])
    assert replay.exit_code == 0, replay.stdout
    assert json.loads(replay.stdout.splitlines()[-1])["data"]["request_reused"] is True
    assert len(fake_gemini.CALLS) == calls
    assert len(_calls("POST", "/v1beta/models/stub-gemini:batchGenerateContent")) == 1


def test_confirmed_abandonment_replay_does_not_repeat_sync_spend(
    tmp_path, monkeypatch, gemini_stub
):

    root = _uncertain_batch(tmp_path, monkeypatch, gemini_stub, creates=0)
    collected = _invoke(["run", "batch-collect", "demo", root.name])
    assert collected.exit_code == 0, collected.stdout
    args = ["--output", "jsonl", "run", "resume", "demo", root.name, "--abandon-batch"]
    preview = _invoke([*args, "--dry-run"])
    assert preview.exit_code == 0, preview.stdout
    token = json.loads(preview.stdout.splitlines()[0])["data"]["plan_id"]
    result = _invoke(["--output", "jsonl", "run", "apply", "--id", token, "--yes"])
    assert result.exit_code == 0, result.stdout
    calls = len(fake_gemini.CALLS)
    replay = _invoke(["--output", "jsonl", "run", "apply", "--id", token, "--yes"])
    assert replay.exit_code == 0, replay.stdout
    assert json.loads(replay.stdout.splitlines()[-1])["data"]["request_reused"] is True
    assert len(fake_gemini.CALLS) == calls
    assert _run_record(root)["approval_history"][-1]["plan_id"] == token


def test_execution_mode_reports_sync_after_failed_batch_recovery(
    tmp_path, monkeypatch, gemini_stub
):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "local-stub-only")
    project = _create_project(tmp_path, base_url=f"http://127.0.0.1:{gemini_stub}")
    fake_gemini.BATCH_CREATE_ERROR = {"status": 400, "message": "rejected"}
    started = _invoke(["run", "start", "demo", "--batch", "--yes"])
    assert started.exit_code == 1, started.stdout
    root = _production_run_root(project)
    resumed = _invoke(["run", "resume", "demo", root.name, "--yes"])
    assert resumed.exit_code == 0, resumed.stdout
    status = _invoke(["--output", "jsonl", "run", "status", "demo", root.name])
    summary = json.loads(status.stdout.splitlines()[-1])["data"]["summary"]
    assert summary["run_state"] == "submission_failed"
    assert summary["execution_mode"] == "sync"
    assert _run_record(root)["execution_mode"] == "sync"


@pytest.mark.parametrize('batch', [False, True])
def test_customized_two_templates_saved_preview_matches_wire_and_evidence(
    tmp_path, monkeypatch, gemini_stub, batch,
):
    from genmaster.runs.storage import RunStorage

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('GEMINI_API_KEY', 'dummy-local-key')
    project = _create_project(tmp_path, base_url=f'http://127.0.0.1:{gemini_stub}',
                              rows=[('ROW-1', 'Alpha', 'First row')])
    instructions = _write_text(tmp_path / 'instructions.txt', '  Rule {body}. {{title}}\n')
    user = _write_text(tmp_path / 'user.txt', '  Read {title}.\n')
    changed = _invoke(['--output', 'jsonl', 'recipe', 'update', 'demo', 'summary',
        '--prompt-mode', 'customized', '--prompt-instructions', str(instructions),
        '--prompt-user', str(user)])
    assert changed.exit_code == 0, changed.output
    args = ['--output', 'jsonl', 'run', 'start', 'demo', '--recipe', 'summary']
    if batch:
        args += ['--batch']
    preview = _invoke([*args, '--dry-run'])
    assert preview.exit_code == 0, preview.output
    forecast = json.loads(preview.stdout.splitlines()[0])['data']
    assert forecast['recipes'][0]['selected_fields'] == ['body', 'title']
    applied = _invoke(['--output', 'jsonl', 'run', 'apply', '--id', forecast['plan_id'], '--yes'])
    assert applied.exit_code == 0, applied.output
    root = _production_run_root(project)
    if batch:
        wire = json.loads((root / 'batch/batch_input.jsonl').read_text())['request']
        assert wire['system_instruction'] == {'parts': [{'text': '  Rule First row. {title}\n'}]}
        assert wire['contents'] == [{'role': 'user', 'parts': [{'text': '  Read Alpha.\n'}]}]
        uploads = [call['body'].decode() for call in _calls('POST', '/upload/v1beta/files')
                   if call['headers'].get('X-Goog-Upload-Command') == 'upload, finalize']
        assert uploads == [(root / 'batch/batch_input.jsonl').read_text()]
        import time
        monkeypatch.setattr(time, 'sleep', lambda seconds: None)
        collected = _invoke(['run', 'batch-collect', 'demo', root.name, '--wait'])
        assert collected.exit_code == 0, collected.output
    else:
        wire = _calls('POST', '/v1beta/interactions')[0]['json']
        assert wire['system_instruction'] == '  Rule First row. {title}\n'
        assert wire['input'] == '  Read Alpha.\n'
    attempts = RunStorage(root).snapshot().attempts
    evidence = next(iter(attempts.values())).request
    assert evidence is not None
    assert evidence['system_instruction'] == '  Rule First row. {title}\n'
    assert evidence['request_text'] == '  Read Alpha.\n'
