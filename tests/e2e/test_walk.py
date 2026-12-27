"""End-to-end CLI walks against the local provider stub at zero cost.

Every test drives the real Typer CLI in-process while the provider side is
``tests/e2e/fake_provider.py`` — a real HTTP server on 127.0.0.1 speaking the
OpenAI chat/completions shape. No paid provider call is ever made.
"""

from __future__ import annotations

import csv
import json
import time
import zipfile
from collections.abc import Iterator, Sequence
from pathlib import Path

import pytest
from typer.testing import CliRunner

from tests.e2e import fake_provider

_ROWS: list[tuple[str, str, str]] = [
    ("ROW-1", "Alpha", "First row"),
    ("ROW-2", "Beta", "Second row"),
    ("ROW-3", "Gamma", "Third row"),
    ("ROW-4", "Delta", "Fourth row"),
]

_SCHEMA = {
    "type": "object",
    "properties": {"summary": {"type": "string"}},
    "required": ["summary"],
    "additionalProperties": False,
}


@pytest.fixture
def stub_port() -> Iterator[int]:
    """Run the fake provider on an ephemeral port, reset around each test."""

    fake_provider.reset()
    server = fake_provider.serve(0)
    try:
        yield server.server_address[1]
    finally:
        server.shutdown()
        server.server_close()
        fake_provider.reset()


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _create_project(
    tmp_path: Path,
    port: int,
    *,
    rows: Sequence[tuple[str, str, str]] = _ROWS,
    structured_output: bool = False,
    retry_count: int = 0,
) -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    external = tmp_path / "external"
    external.mkdir(parents=True, exist_ok=True)
    source_csv = external / "source.csv"
    with source_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "title", "body"])
        writer.writerows(rows)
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
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["id", "title", "body"],
            structured_output=structured_output,
            schema_path=schema_path,
            api_format="openai-chat",
            model="stub-model",
            base_url=f"http://127.0.0.1:{port}/v1",
            api_key_env="OPENAI_API_KEY",
            retry_count=retry_count,
        ),
    )
    return project_root


def _invoke(args: list[str], *, stdin: str | None = None):
    from genmaster.cli.app import app

    return CliRunner().invoke(app, args, input=stdin, catch_exceptions=False)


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


def _job_manifests(run_root: Path) -> dict[str, dict]:
    return {
        job.job_id: job.model_dump(mode="json")
        for job in _run_snapshot(run_root).jobs
    }


def _attempt_event_records(run_root: Path) -> dict[tuple[str, str], list[dict]]:
    """Return each attempt's immutable event records, excluding later run events."""
    snapshot = _run_snapshot(run_root)
    records: dict[tuple[str, str], list[dict]] = {}
    for event in snapshot.events:
        if event.job_id is None or event.attempt_id is None:
            continue
        records.setdefault((event.job_id, event.attempt_id), []).append(
            event.model_dump(mode="json")
        )
    return records


def _only_export(run_root: Path) -> Path:
    exports = sorted((run_root / "exports").glob("*.xlsx"))
    assert len(exports) == 1
    return exports[0]


_OPTIONS_ROWS: list[tuple[str, str, str]] = [
    ("ROW-1", "Alpha", '{"temperature":0.7}'),
    ("ROW-2", "Beta", '{"temperature":0.9}'),
]


def _write_options_source(directory: Path) -> Path:
    """A CSV whose options cells hold a JSON object, written by a real CSV writer."""

    source_csv = directory / "external/source.csv"
    source_csv.parent.mkdir(parents=True, exist_ok=True)
    with source_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["id", "title", "request_options"])
        writer.writerows(_OPTIONS_ROWS)
    return source_csv


def _options_recipe_args(prompt: Path, base_url: str) -> list[str]:
    return [
        "--prompt-mode",
        "default",
        "--prompt-instructions",
        str(prompt),
        "--field",
        "id",
        "--no-structured-output",
        "--api-format",
        "openai-chat",
        "--model",
        "stub-model",
        "--base-url",
        base_url,
        "--api-key-env",
        "OPENAI_API_KEY",
        "--provider-options-field",
        "request_options",
    ]


def _attempt_payload(run_root: Path, job_id: str = "0001") -> dict:
    request = _run_snapshot(run_root).attempts[(job_id, "attempt_001")].request
    assert request is not None
    return request


def _frozen_config(run_root: Path) -> dict:
    from genmaster.project.paths import read_yaml_file
    from genmaster.runs.storage import RunStorage

    store = RunStorage(run_root)
    run = store.snapshot().run
    return read_yaml_file(store.recipe_config_file(run.recipe_name))


def test_cli_only_options_column_walkthrough(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stub_port: int,
) -> None:
    """Phase-4 acceptance, CLI only: create, select the column, dry-run, run, clear, re-run."""

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    source_csv = _write_options_source(tmp_path)
    prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    base_url = f"http://127.0.0.1:{stub_port}/v1"
    project_root = tmp_path / "genmaster/projects/demo"

    created_project = _invoke(["project", "create", "demo", "--data", str(source_csv)])
    assert created_project.exit_code == 0, created_project.stdout
    created_recipe = _invoke(
        ["recipe", "create", "demo", "summary", *_options_recipe_args(prompt, base_url)]
    )
    assert created_recipe.exit_code == 0, created_recipe.stdout
    assert "request_options" in created_recipe.stdout

    # A dry run reports the configured column and writes nothing.
    dry = _invoke(
        [
            "--output",
            "jsonl",
            "run",
            "start",
            "demo",
            "--recipe",
            "summary",
            "--dry-run",
        ]
    )
    assert dry.exit_code == 0, dry.stdout
    plan = json.loads(dry.stdout.splitlines()[0])
    assert plan["event"] == "plan"
    assert plan["data"]["recipes"][0]["provider_options_field"] == "request_options"
    assert not (project_root / "runs").exists() or list((project_root / "runs").iterdir()) == []

    first = _invoke(["run", "start", "demo", "--recipe", "summary", "--yes"])
    assert first.exit_code == 0, first.stdout
    # Each row sent its own extras to the stub (jobs run concurrently, so order is not fixed).
    assert sorted(float(call["temperature"]) for call in fake_provider.CALLS) == [0.7, 0.9]

    run_root = _production_run_root(project_root)
    assert _frozen_config(run_root)["input"]["provider_options_field"] == "request_options"
    payload = _attempt_payload(run_root)
    assert payload["provider_options_field"] == "request_options"
    assert payload["extra_body"] == {"temperature": 0.7}

    cleared = _invoke(["recipe", "update", "demo", "summary", "--clear-provider-options-field"])
    assert cleared.exit_code == 0, cleared.stdout

    # Run names are second-resolution timestamps, so wait for a new one.
    time.sleep(1.1)
    second = _invoke(["run", "start", "demo", "--recipe", "summary", "--yes"])
    assert second.exit_code == 0, second.stdout
    assert len(fake_provider.CALLS) == 4
    # The new run carries the recipe defaults only: no row override survives the clear.
    assert all("temperature" not in call for call in fake_provider.CALLS[2:])
    new_runs = sorted(
        path
        for path in (project_root / "runs").iterdir()
        if path.is_dir() and "-production-" in path.name
    )
    assert len(new_runs) == 2
    assert _frozen_config(new_runs[1])["input"]["provider_options_field"] is None
    assert "provider_options_field" not in _attempt_payload(new_runs[1])


def test_one_shot_options_column_walkthrough(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stub_port: int,
) -> None:
    """One-shot yields the same behavior, and the flag reaches the generated recipe."""

    from genmaster.project.paths import read_yaml_file

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    source_csv = _write_options_source(tmp_path)
    prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    base_url = f"http://127.0.0.1:{stub_port}/v1"
    one_shot = [
        "run",
        "one-shot",
        "--data",
        str(source_csv),
        "--recipe-name",
        "summary",
        *_options_recipe_args(prompt, base_url),
    ]

    dry = _invoke(["--output", "jsonl", *one_shot, "--dry-run"])

    assert dry.exit_code == 0, dry.stdout
    plan = json.loads(dry.stdout.splitlines()[0])
    assert plan["data"]["provider_options_field"] == "request_options"
    assert not (tmp_path / "genmaster/projects").exists()
    assert Path(plan["data"]["plan_path"]).is_file()

    executed = _invoke(["run", "apply", "--id", plan["data"]["plan_id"], "--yes"])

    assert executed.exit_code == 0, executed.stdout
    assert sorted(float(call["temperature"]) for call in fake_provider.CALLS) == [0.7, 0.9]
    generated = next((tmp_path / "genmaster/projects").iterdir())
    recipe_file = generated / "recipes/summary/recipe.yaml"

    assert read_yaml_file(recipe_file)["input"]["provider_options_field"] == "request_options"
    run_root = _production_run_root(generated)
    assert _frozen_config(run_root)["input"]["provider_options_field"] == "request_options"


def test_golden_path_sample_run_status_inspect_export(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stub_port: int,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    project_root = _create_project(tmp_path, stub_port)

    result = _invoke(
        ["sample-set", "create", "demo", "smoke-2", "--rows", "2", "--seed", "42"]
    )
    assert result.exit_code == 0, result.stdout

    result = _invoke(
        ["sample", "run", "demo", "--sample-set", "smoke-2", "--recipe", "summary", "--yes"],
    )
    assert result.exit_code == 0, result.stdout
    assert len(fake_provider.CALLS) == 2

    result = _invoke(["run", "start", "demo", "--recipe", "summary", "--yes"])
    assert result.exit_code == 0, result.stdout
    # Every generation request hit the stub: 2 sample jobs + 4 production jobs.
    assert len(fake_provider.CALLS) == 6

    run_root = _production_run_root(project_root)
    manifests = _job_manifests(run_root)
    assert len(manifests) == 4
    assert {manifest["status"] for manifest in manifests.values()} == {"completed"}

    result = _invoke(["run", "status", "demo", run_root.name])
    assert result.exit_code == 0, result.stdout

    result = _invoke(["run", "inspect", "demo", run_root.name])
    assert result.exit_code == 0, result.stdout

    result = _invoke(["run", "export", "demo", run_root.name])
    assert result.exit_code == 0, result.stdout
    assert _only_export(run_root).is_file()


def test_result_path_fields_name_real_files(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stub_port: int,
) -> None:
    """Every path a terminal result names must exist on disk (the phantom-path tripwire)."""

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    _create_project(tmp_path, stub_port)

    started = _invoke(
        ["--output", "jsonl", "run", "start", "demo", "--recipe", "summary", "--yes"]
    )
    assert started.exit_code == 0, started.stdout
    start_result = [
        json.loads(line) for line in started.stdout.splitlines() if '"event":"result"' in line
    ][0]
    data = start_result["data"]
    assert Path(data["run_path"]).is_dir()
    assert Path(data["log_path"]).is_file()
    # Removed as a bug fix: execution results never name an export that may not exist.
    assert "export_path" not in data

    exported = _invoke(["--output", "jsonl", "run", "export", "demo", Path(data["run_path"]).name])
    assert exported.exit_code == 0, exported.stdout
    export_result = [
        json.loads(line) for line in exported.stdout.splitlines() if '"event":"result"' in line
    ][0]
    assert Path(export_result["data"]["export_path"]).is_file()


def test_injected_500_lands_dispatch_unknown_and_only_authorized_resume_recovers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stub_port: int,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    project_root = _create_project(tmp_path, stub_port)
    fake_provider.SCRIPT["ROW-3"] = {"kind": "http_error", "status": 500, "message": "boom"}

    result = _invoke(["run", "start", "demo", "--recipe", "summary", "--yes"])
    assert result.exit_code == 0, result.stdout
    # The 500 is never auto-retried: the status reply proves the provider
    # received the request bytes, so the job is dispatch_unknown.
    assert len(fake_provider.CALLS) == 4

    run_root = _production_run_root(project_root)
    manifests = _job_manifests(run_root)
    statuses = sorted(manifest["status"] for manifest in manifests.values())
    assert statuses == ["completed", "completed", "completed", "failed_request"]
    unknown_job_id = next(
        job_id
        for job_id, manifest in manifests.items()
        if manifest["status"] == "failed_request"
    )
    attempt = _run_snapshot(run_root).attempts[(unknown_job_id, "attempt_001")]
    request_payload = attempt.request
    assert request_payload is not None
    assert "ROW-3" in request_payload["request_text"]
    assert attempt.dispatches

    attempts_before = _attempt_event_records(run_root)

    fake_provider.SCRIPT["ROW-3"] = {"kind": "ok"}
    plan = _invoke(["run", "resume", "demo", run_root.name, "--dry-run"])
    assert plan.exit_code == 0, plan.stdout
    assert "may already have cost money" in plan.stdout
    result = _invoke(["run", "resume", "demo", run_root.name, "--yes"])
    assert result.exit_code == 0, result.stdout
    assert len(fake_provider.CALLS) == 5

    attempts_after = _attempt_event_records(run_root)
    assert len(attempts_after) > len(attempts_before)
    for attempt_identity, records in attempts_before.items():
        assert attempts_after[attempt_identity] == records

    manifests = _job_manifests(run_root)
    assert {manifest["status"] for manifest in manifests.values()} == {"completed"}

    result = _invoke(["run", "export", "demo", run_root.name])
    assert result.exit_code == 0, result.stdout
    assert _only_export(run_root).is_file()


def test_429_retries_within_budget_then_resumes_as_failed_request(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stub_port: int,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    project_root = _create_project(tmp_path, stub_port, retry_count=1)
    fake_provider.SCRIPT["ROW-3"] = {
        "kind": "http_error",
        "status": 429,
        "headers": {"Retry-After": "1"},
    }
    from genmaster.runs import execute
    waits: list[float] = []
    monkeypatch.setattr(
        execute, "_wait_before_call",
        lambda stop, delay=0: (waits.append(delay) if delay else None) or True
    )

    result = _invoke(["run", "start", "demo", "--recipe", "summary", "--yes"])

    assert result.exit_code == 0, result.stdout
    assert waits == [1]
    assert len(fake_provider.CALLS) == 5
    run_root = _production_run_root(project_root)
    attempt = _run_snapshot(run_root).attempts[("0003", "attempt_001")]
    assert len(attempt.dispatches) == 2
    evidence = attempt.projected_report()["operational_error"]
    assert evidence["provider_subtype"] == "retryable_response"
    assert evidence["provider_status_code"] == 429
    assert evidence["dispatch_certainty"] == "response_received"
    assert evidence["retry_safety"] == "bounded_retry"
    assert evidence["required_permission"] is None
    statuses = sorted(manifest["status"] for manifest in _job_manifests(run_root).values())
    assert statuses == ["completed", "completed", "completed", "failed_request"]

    fake_provider.SCRIPT["ROW-3"] = {"kind": "ok"}
    result = _invoke(["run", "resume", "demo", run_root.name, "--yes"])
    assert result.exit_code == 0, result.stdout
    assert len(fake_provider.CALLS) == 6
    assert {m["status"] for m in _job_manifests(run_root).values()} == {"completed"}


def test_malformed_structured_output_fails_one_job_and_blocks_clean_export(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stub_port: int,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    project_root = _create_project(tmp_path, stub_port, structured_output=True)
    fake_provider.SCRIPT["ROW-2"] = {"kind": "bad_json"}

    result = _invoke(["run", "start", "demo", "--recipe", "summary", "--yes"])

    assert result.exit_code == 0, result.stdout
    run_root = _production_run_root(project_root)
    manifests = _job_manifests(run_root)
    statuses = sorted(manifest["status"] for manifest in manifests.values())
    assert statuses == ["completed", "completed", "completed", "failed_validation"]

    result = _invoke(["run", "inspect", "demo", run_root.name])
    assert result.exit_code == 0, result.stdout
    assert "failed_validation" in result.stdout

    # A confirmed partial export writes the workbook and exits 0.
    result = _invoke(["run", "export", "demo", run_root.name, "--allow-partial"])
    assert result.exit_code == 0, result.stdout
    assert _only_export(run_root).is_file()


def test_export_hygiene_no_tmp_files_and_no_formulas(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stub_port: int,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    adversarial = "=cmd|' /c calc'!A1"
    project_root = _create_project(
        tmp_path,
        stub_port,
        rows=[("ROW-1", "Alpha", adversarial), ("ROW-2", "Beta", "Second row")],
    )

    result = _invoke(["run", "start", "demo", "--recipe", "summary", "--yes"])
    assert result.exit_code == 0, result.stdout
    run_root = _production_run_root(project_root)
    result = _invoke(["run", "export", "demo", run_root.name])
    assert result.exit_code == 0, result.stdout

    assert not [path for path in project_root.iterdir() if path.name.startswith("tmp-")]

    export_path = _only_export(run_root)
    with zipfile.ZipFile(export_path) as archive:
        sheet_xml = archive.read("xl/worksheets/sheet1.xml").decode("utf-8")
        all_xml = "\n".join(
            archive.read(name).decode("utf-8")
            for name in archive.namelist()
            if name.endswith(".xml")
        )
    # The CSV formula-injection guarantee: no cell is stored as a formula,
    # and the adversarial payload survives as plain text.
    assert "<f>" not in sheet_xml
    assert adversarial in all_xml


def test_two_processes_apply_one_plan_create_and_dispatch_once(tmp_path, monkeypatch, stub_port):
    import subprocess
    import sys
    from concurrent.futures import ThreadPoolExecutor

    monkeypatch.setenv("OPENAI_API_KEY", "local-stub-only")
    project_root = _create_project(tmp_path, stub_port)
    monkeypatch.chdir(tmp_path)
    saved = _invoke(["--output", "jsonl", "run", "start", "demo", "--dry-run"])
    assert saved.exit_code == 0, saved.stdout
    plan_id = json.loads(saved.stdout.splitlines()[0])["data"]["plan_id"]
    command = [
        sys.executable,
        "-c",
        "from genmaster.cli.app import app; app()",
        "--workspace",
        str(tmp_path / "genmaster"),
        "--output",
        "jsonl",
        "run",
        "apply",
        "--id",
        plan_id,
        "--yes",
    ]
    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [
            pool.submit(subprocess.run, command, capture_output=True, text=True, timeout=30)
            for _ in range(2)
        ]
        results = [future.result() for future in futures]
    for result in results:
        assert result.returncode == 0, result.stdout + result.stderr
    records = [json.loads(result.stdout.splitlines()[-1])["data"] for result in results]
    assert records[0]["run_name"] == records[1]["run_name"]
    assert sorted(record["request_reused"] for record in records) == [False, True]
    assert len(list((project_root / "runs").iterdir())) == 1
    assert len(fake_provider.CALLS) == len(_ROWS)


def test_chat_loopback_provider_report_and_model_mismatch_reach_inspection(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stub_port: int,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "local-stub-only")
    fake_provider.SCRIPT["ROW-REPORT"] = {"kind": "ok", "model": "other-model"}
    project_root = _create_project(
        tmp_path,
        stub_port,
        rows=[("ROW-REPORT", "Alpha", "First row")],
    )
    monkeypatch.chdir(tmp_path)

    saved = _invoke(["--output", "jsonl", "run", "start", "demo", "--dry-run"])
    assert saved.exit_code == 0, saved.stdout
    plan_id = json.loads(saved.stdout.splitlines()[0])["data"]["plan_id"]
    applied = _invoke(["--output", "jsonl", "run", "apply", "--id", plan_id, "--yes"])
    assert applied.exit_code == 0, applied.stdout
    result = json.loads(applied.stdout.splitlines()[-1])["data"]

    run_root = _production_run_root(project_root)
    evidence = _run_snapshot(run_root).attempts[("0001", "attempt_001")]
    assert evidence.provider_report == {
        "served_model": "other-model",
        "usage": {"input_tokens": 1, "output_tokens": 1, "reasoning_tokens": 0},
    }

    inspected = _invoke(
        ["--output", "jsonl", "run", "inspect", "demo", result["run_name"], "--job", "0001"]
    )
    assert inspected.exit_code == 0, inspected.stdout
    inspection = json.loads(inspected.stdout)["data"]["inspection"]
    attempt = inspection["attempts"][0]
    assert attempt["provider_report"] == {
        "served_model": "other-model",
        "usage": {"input_tokens": 1, "output_tokens": 1, "reasoning_tokens": 0},
    }
    assert attempt["provider_mismatches"] == [
        "served_model: sent stub-model; provider reported other-model"
    ]
    assert len(fake_provider.CALLS) == 1


@pytest.mark.parametrize("command", ["inspect", "resolve"])
def test_missing_row_recipe_remains_readable(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    stub_port: int,
    command: str,
) -> None:
    from genmaster.cli import interaction

    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("OPENAI_API_KEY", "local-stub-only")
    _create_project(
        tmp_path, stub_port, rows=[("ROW-1", "Alpha", ""), ("ROW-2", "Beta", "sumary")]
    )
    configured = _invoke(
        ["project", "update", "demo", "--default-recipe", "summary", "--recipe-field", "body"]
    )
    assert configured.exit_code == 0, configured.stdout
    saved = _invoke(["--output", "jsonl", "run", "start", "demo", "--dry-run"])
    assert saved.exit_code == 0, saved.stdout
    plan_id = json.loads(saved.stdout.splitlines()[0])["data"]["plan_id"]
    applied = _invoke(["--output", "jsonl", "run", "apply", "--id", plan_id, "--yes"])
    assert applied.exit_code == 0, applied.stdout
    result = json.loads(applied.stdout.splitlines()[-1])["data"]
    assert result["job_counts"] == {"completed": 1, "failed_request": 1}
    assert len(fake_provider.CALLS) == 1

    run = result["run_name"]
    if command == "inspect":
        inspected = _invoke(["--output", "jsonl", "run", "inspect", "demo", run, "--job", "0002"])
        assert inspected.exit_code == 0, inspected.stdout
        job = json.loads(inspected.stdout)["data"]["inspection"]
        assert job["recipe_name"] == "sumary"
        assert job["status"] == "failed_request"
        assert "sumary" in job["attempts"][0]["validation_error"]
        assert job["exportable"] is False
    else:
        def select_one(message, choices, **_kwargs):
            offered = [choice.value for choice in choices]
            if message == "Which run?":
                assert offered == [run]
                return run
            assert "request_failures" in offered
            return "exit"

        monkeypatch.setattr(interaction, "stdin_is_interactive", lambda: True)
        monkeypatch.setattr(interaction, "select_one", select_one)
        resolved = _invoke(["run", "resolve", "demo"])
        assert resolved.exit_code == 0, resolved.stdout

    assert len(fake_provider.CALLS) == 1
