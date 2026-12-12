"""Real CLI mode disclosure, freeze/replay and export evidence against loopback."""

import csv
import json
from pathlib import Path

import pytest

from genmaster.project.paths import read_yaml_file
from genmaster.runs.storage import RunStorage
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.e2e import fake_responses
from tests.e2e.test_responses_wire import loopback as loopback


def _inputs(
    tmp_path: Path,
    url: str,
    *,
    schema_mode: str,
    prompt_mode: str = "default",
) -> tuple[Path, list[str]]:
    source = tmp_path / "source.csv"
    attachment = tmp_path / "paper.pdf"
    attachment.write_text("%PDF made up")
    source.write_text(
        "title,doc,options\n" + "".join(f"ROW-{i},{attachment},\n" for i in range(5))
    )
    instructions = tmp_path / "system_prompt.txt"
    instructions.write_text("Read carefully." if prompt_mode == "default" else "Read {title}.")
    user = tmp_path / ("user_suffix.txt" if prompt_mode == "default" else "prompt.txt")
    user.write_text("Answer briefly." if prompt_mode == "default" else "Summarize {title}.")
    schema = tmp_path / "schema.json"
    schema.write_text(
        json.dumps(
            {"type": "object", "properties": {"answer": {"type": "string"}}, "required": ["answer"]}
        )
    )
    options = [
        "--prompt-mode", prompt_mode, "--prompt-instructions", str(instructions),
        "--prompt-user", str(user), "--field", "title", "--attachment-field", "doc",
        "--api-format", "openai-responses", "--model", "stub-model", "--base-url", url,
        "--api-key-env", "GENMASTER_S5A_DUMMY", "--concurrency", "1", "--retry-count", "0",
        "--thinking-level", "high", "--max-output-tokens", "100",
        "--provider-options-field", "options", "--structured-output", "--schema", str(schema),
        "--schema-mode", schema_mode,
    ]
    return source, options


def _create(workspace: Path, source: Path, options: list[str]) -> None:
    result, _ = invoke(workspace, "project", "create", "demo", "--data", str(source))
    assert result.exit_code == 0, result.stdout
    result, _ = invoke(workspace, "recipe", "create", "demo", "summary", *options)
    assert result.exit_code == 0, result.stdout


def _apply(workspace: Path, plan: dict) -> dict:
    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    return records[-1]["data"]


@pytest.mark.parametrize("mode", ["schema-in-request", "schema-in-prompt"])
def test_preview_freeze_one_shot_export_and_replay(loopback, mode):
    tmp_path, url = loopback
    answer = '```json\n{"answer":"stub"}\n```'
    fake_responses.SCRIPT["ROW-"] = {"kind": "ok", "text": answer}
    workspace = tmp_path / "workspace"
    source, options = _inputs(tmp_path, url, schema_mode=mode, prompt_mode="customized")
    _create(workspace, source, options)
    normal = preview(workspace, ["run", "start", "demo", "--recipe", "summary"])
    shot = preview(
        workspace, ["run", "one-shot", "--data", str(source), "--recipe-name", "summary", *options]
    )
    assert normal["schema_mode"] == mode
    recipe = normal["recipes"][0]
    assert shot["schema_mode"] == recipe["schema_mode"] == mode
    assert shot["prompt_roles"] == recipe["prompt_roles"]
    assert recipe["prompt_roles"]["schema_block"] == (
        "schema.json" if mode == "schema-in-prompt" else None
    )
    assert any("schema:" in f for f in recipe["request_fields"]) == (mode == "schema-in-request")
    assert "Read {title}" not in json.dumps(normal)
    assert "properties" not in json.dumps(normal)
    result = _apply(workspace, normal)
    root = Path(result["run_path"])
    frozen = read_yaml_file(RunStorage(root).recipe_config_file("summary"))
    assert frozen["schema"]["schema_mode"] == mode
    assert len(fake_responses.CALLS) == 5
    wire = fake_responses.CALLS[0]["json"]
    assert ("format" in wire.get("text", {})) == (mode == "schema-in-request")
    schema = json.loads((tmp_path / "schema.json").read_text())
    expected = "Read ROW-0."
    if mode == "schema-in-prompt":
        expected += (
            "\n\nRespond with only a JSON object that matches this JSON Schema:\n"
            + json.dumps(schema, separators=(",", ":"))
        )
    assert wire["instructions"] == expected
    events = [json.loads(line) for line in (root / "events.jsonl").read_text().splitlines()]
    prepared = next(e["data"] for e in events if e["event"] == "prepared")
    assert prepared["parameters"].get("text", {}).get("format") == wire.get("text", {}).get(
        "format"
    )
    finished = next(e["data"] for e in events if e["event"] == "finished")
    assert finished["extraction"]["step"] == "fenced"
    assert [item["step"] for item in finished["extraction"]["attempts"]] == [
        "direct",
        "fenced",
    ]
    # Live recipe changes and missing originals cannot reinterpret frozen work.
    changed, _ = invoke(
        workspace,
        "recipe",
        "update",
        "demo",
        "summary",
        "--schema-mode",
        "schema-in-request" if mode == "schema-in-prompt" else "schema-in-prompt",
    )
    assert changed.exit_code == 0, changed.stdout
    for name in ["schema.json", "system_prompt.txt", "prompt.txt"]:
        (tmp_path / name).unlink()
    replay_result, replay_records = invoke(workspace, "run", "apply", "--id", normal["plan_id"])
    assert replay_result.exit_code == 0, replay_result.stdout
    # Recovered plan comes from frozen role facts, rather than the live recipe.
    replay_plan = next(r["data"] for r in replay_records if r["event"] == "plan")
    assert replay_plan["recipes"][0]["prompt_roles"] == recipe["prompt_roles"]
    assert len(fake_responses.CALLS) == 5
    inspected, inspection_records = invoke(
        workspace, "run", "inspect", "demo", root.name, "--job", "0001"
    )
    assert inspected.exit_code == 0, inspected.stdout
    inspection = inspection_records[-1]["data"]["inspection"]
    assert inspection["attempts"][0]["extraction"] == finished["extraction"]
    exported, records = invoke(workspace, "run", "export", "demo", root.name, "--format", "csv")
    assert exported.exit_code == 0, exported.stdout
    files = list((root / "exports").glob("*.csv"))
    with files[0].open() as handle:
        header = next(csv.reader(handle))
    assert "answer" in header
    assert "response_text" not in header


def test_prompt_mode_row_json_extras_and_unstructured_text(loopback):
    tmp_path, url = loopback
    fake_responses.SCRIPT["ROW-"] = {"kind": "ok", "text": '{"answer":"stub"}'}
    workspace = tmp_path / "workspace"
    source, options = _inputs(tmp_path, url, schema_mode="schema-in-prompt")
    rows = list(csv.DictReader(source.open()))
    rows[0]["options"] = json.dumps({"text": {"format": {"type": "json_object"}}})
    with source.open("w") as handle:
        writer = csv.DictWriter(handle, fieldnames=["title", "doc", "options"])
        writer.writeheader()
        writer.writerows(rows)
    _create(workspace, source, options)
    plan = preview(workspace, ["run", "start", "demo", "--recipe", "summary"])
    _apply(workspace, plan)
    assert fake_responses.CALLS[0]["json"]["text"]["format"] == {"type": "json_object"}
    assert "schema" not in json.dumps(fake_responses.CALLS[0]["json"]["text"])
    result, _ = invoke(
        workspace,
        "recipe",
        "update",
        "demo",
        "summary",
        "--schema-mode",
        "schema-in-request",
        "--no-structured-output",
        "--clear-schema",
        "--extra-body",
        '{"text":{"format":{"type":"json_object"}}}',
    )
    assert result.exit_code == 0, result.stdout
    duplicated, _ = invoke(workspace, "recipe", "duplicate", "demo", "summary", "text")
    assert duplicated.exit_code == 0, duplicated.stdout
    second = _apply(workspace, preview(workspace, ["run", "start", "demo", "--recipe", "text"]))
    root = Path(second["run_path"])
    result, _ = invoke(workspace, "run", "export", "demo", root.name, "--format", "csv")
    assert result.exit_code == 0, result.stdout
    with next((root / "exports").glob("*.csv")).open() as handle:
        header = next(csv.reader(handle))
    assert "response_text" in header and "answer" not in header


@pytest.mark.parametrize("kind", ["sample", "resume"])
@pytest.mark.parametrize("mode", ["schema-in-request", "schema-in-prompt"])
def test_sample_and_frozen_resume_disclose_schema_mode(tmp_path, kind, mode):
    from genmaster.runs.service import RunCreateRequest, create_run

    source, options = _inputs(tmp_path, "http://127.0.0.1:8767/v1", schema_mode=mode)
    workspace = tmp_path / "workspace"
    _create(workspace, source, options)
    if kind == "sample":
        result, _ = invoke(workspace, "sample-set", "create", "demo", "trial", "--rows", "1")
        assert result.exit_code == 0, result.stdout
        plan = preview(
            workspace, ["sample", "run", "demo", "--sample-set", "trial", "--recipe", "summary"]
        )
        recipe = plan["recipes"][0]
        assert recipe["schema_mode"] == mode
        roles = recipe["prompt_roles"]
        fields = recipe["request_fields"]
    else:
        root = create_run(
            RunCreateRequest(workspace / "projects/demo", "summary", "production", "frozen", None)
        )
        result, _ = invoke(
            workspace,
            "recipe",
            "update",
            "demo",
            "summary",
            "--schema-mode",
            "schema-in-request" if mode == "schema-in-prompt" else "schema-in-prompt",
        )
        assert result.exit_code == 0, result.stdout
        plan = preview(workspace, ["run", "resume", "demo", root.name])
        roles = plan["prompt_roles"]["summary"]
        fields = plan["request_fields"]["summary"]
    assert roles["schema_block"] == ("schema.json" if mode == "schema-in-prompt" else None)
    assert any("schema:" in field for field in fields) == (mode == "schema-in-request")


@pytest.mark.parametrize("mode", ["schema-in-request", "schema-in-prompt"])
@pytest.mark.parametrize(
    ("answer", "expected_status", "expected_step"),
    [
        ('{"answer":"stub"}', "completed", "direct"),
        ('```json\n{"answer":"stub"}\n```', "completed", "fenced"),
        ('Before {"answer":"stub"} after', "completed", "outer-object"),
        ("not JSON", "failed_validation", None),
    ],
)
def test_s4b_extraction_modes_and_raw_answer_evidence(
    loopback, mode, answer, expected_status, expected_step
):
    tmp_path, url = loopback
    fake_responses.SCRIPT["ROW-"] = {"kind": "ok", "text": answer}
    source, options = _inputs(tmp_path, url, schema_mode=mode)
    workspace = tmp_path / "workspace"
    _create(workspace, source, options)
    result = _apply(
        workspace,
        preview(workspace, ["run", "start", "demo", "--recipe", "summary", "--limit", "1"]),
    )
    root = Path(result["run_path"])
    snapshot = RunStorage(root).snapshot()
    assert snapshot.jobs[0].status == expected_status
    attempt = next(iter(snapshot.attempts.values()))
    assert attempt.raw_response == answer
    assert attempt.extraction is not None
    assert attempt.extraction["step"] == expected_step
    if expected_status == "failed_validation":
        assert [item["step"] for item in attempt.extraction["attempts"]] == [
            "direct",
            "fenced",
            "outer-object",
        ]
        assert all(item["error"] for item in attempt.extraction["attempts"])
    else:
        assert attempt.parsed_output == {"answer": "stub"}
