"""S5a public format names, endpoint freezing, and saved-preview recovery."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from genmaster.app import runs, samples
from genmaster.cli.commands.recipe import recipe_app
from genmaster.project.paths import atomic_write_yaml, read_yaml_file
from genmaster.project.service import (
    RecipeUpsertRequest,
    create_or_update_recipe,
    load_recipe_config,
    update_project_settings,
)
from genmaster.providers.models import ProviderResponse
from genmaster.providers.openai import DEFAULT_BASE_URL
from genmaster.runs.storage import RunStorage
from tests.cli.test_authoring_contract import (
    _context,
    _create_args,
    _one_shot_args,
    _project,
)
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.runs.storage_support import event_records, replace_event_records


def _update_format(tmp_path: Path, api_format: str, *, base_url: str | None = None) -> None:
    args = [
        "update",
        "demo",
        "summary",
        "--api-format",
        api_format,
        "--model",
        "stub-model",
        "--api-key-env",
        "OPENAI_API_KEY",
    ]
    if base_url is not None:
        args.extend(["--base-url", base_url])
    result = CliRunner().invoke(recipe_app, args, obj=_context(tmp_path))
    assert result.exit_code == 0, result.stdout


def _dummy_execution(monkeypatch: pytest.MonkeyPatch, calls: list[str], api_format: str) -> None:
    class Connector:
        def generate(self, prepared):
            calls.append(prepared.request.job_id)
            return ProviderResponse(text="done")

    setattr(Connector, "api_format", api_format)
    monkeypatch.setattr(runs, "_prepare_run_execution", lambda *a, **k: lambda name: Connector())
    monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)


def test_registry_admits_final_names_responses_endpoint_and_seed() -> None:
    from genmaster.project.models import RecipeGenerationConfig
    from genmaster.providers.keys import suggested_api_key_env
    from genmaster.providers.models import ProviderRequest
    from genmaster.providers.registry import FORMATS, prepare_request, validate_configuration

    assert sorted(FORMATS) == ["gemini", "openai-chat", "openai-responses"]
    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        api_format="openai-responses",
        model="stub",
        base_url="http://127.0.0.1:8767/v1",
        extra_body={"seed": 7},
    )
    validate_configuration(generation, structured_output=False, schema_mode="schema-in-request")
    request = ProviderRequest(
        job_id="0001",
        request_text="row",
        structured_output=False,
        schema=None,
        system_instruction=None,
        file_parts=(),
        extra_body={"seed": 7},
        schema_mode="schema-in-request",
    )
    prepared = prepare_request(request, generation)

    assert prepared.parameters["extra_body"] == {"seed": 7}
    assert suggested_api_key_env("openai-responses") == "OPENAI_API_KEY"
    assert suggested_api_key_env("openai-chat") == "OPENAI_API_KEY"


@pytest.mark.parametrize(
    ("old_name", "new_name"),
    [("openai", "openai-responses"), ("openai-compatible", "openai-chat")],
)
def test_retired_names_fail_authoring_with_the_exact_yaml_remedy(
    tmp_path: Path, old_name: str, new_name: str
) -> None:
    project = _project(tmp_path)
    before = (project / "recipes/summary/recipe.yaml").read_bytes()

    result = CliRunner().invoke(
        recipe_app,
        [
            "update",
            "demo",
            "summary",
            "--api-format",
            old_name,
            "--model",
            "stub-model",
        ],
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1, result.stdout
    message = json.loads(result.stdout)["data"]["message"]
    assert f"generation.api_format: {new_name}" in message
    assert f"--api-format {new_name}" in message
    assert (project / "recipes/summary/recipe.yaml").read_bytes() == before

    payload = read_yaml_file(project / "recipes/summary/recipe.yaml")
    payload["generation"]["api_format"] = old_name
    atomic_write_yaml(project / "recipes/summary/recipe.yaml", payload)
    with pytest.raises(ValueError, match=f"generation.api_format: {new_name}"):
        load_recipe_config(project, "summary")


def test_unapplied_old_name_one_shot_preview_refuses_before_work(tmp_path: Path) -> None:
    _project(tmp_path)
    workspace = tmp_path / "genmaster"
    args = _one_shot_args(tmp_path)[:-1] + [
        "--api-format",
        "openai-responses",
        "--model",
        "stub-model",
    ]
    plan = preview(workspace, ["run", *args])
    path = workspace / "plans" / f"{plan['plan_id']}.jsonl"
    record = json.loads(path.read_text())
    record["arguments"]["api_format"] = "openai"
    path.write_text(json.dumps(record) + "\n")
    before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}

    result, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")

    assert result.exit_code == 1, result.stdout
    assert "preview again" in result.stdout.lower()
    assert "openai-responses" in result.stdout
    assert before == {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}


def test_s5b_admits_strict_grammar_findings_on_both_openai_formats(tmp_path: Path) -> None:
    _project(tmp_path)
    schema = tmp_path / "external/non-strict.json"
    schema.write_text(
        '{"type":"object","properties":{"answer":{"type":"string"}},"required":[]}'
    )
    common = _create_args(tmp_path, "responses") + [
        "--structured-output",
        "--schema",
        str(schema),
        "--strict-schema",
        "--api-format",
        "openai-responses",
        "--model",
        "stub-model",
    ]
    responses = CliRunner().invoke(recipe_app, common, obj=_context(tmp_path))

    assert responses.exit_code == 0, responses.stdout

    chat_args = [item if item != "openai-responses" else "openai-chat" for item in common]
    chat_args[2] = "chat"
    chat = CliRunner().invoke(recipe_app, chat_args, obj=_context(tmp_path))
    assert chat.exit_code == 0, chat.stdout


@pytest.mark.parametrize("api_format", ["openai-responses", "openai-chat"])
def test_omitted_openai_endpoint_resolves_in_preview_and_freeze_not_saved_recipe(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, api_format: str
) -> None:
    project = _project(tmp_path)
    workspace = tmp_path / "genmaster"
    _update_format(tmp_path, api_format)
    monkeypatch.setenv("OPENAI_API_KEY", "dummy-local-only")
    monkeypatch.setenv("OPENAI_BASE_URL", "https://elsewhere.example.test/v1")
    calls: list[str] = []
    _dummy_execution(monkeypatch, calls, api_format)

    plan = preview(workspace, ["run", "start", "demo", "--recipe", "summary"])

    assert load_recipe_config(project, "summary").generation.base_url is None
    assert plan["recipes"][0]["generation"]["base_url"] == DEFAULT_BASE_URL
    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    assert calls == ["0001"]
    run_root = Path(records[-1]["data"]["run_path"])
    frozen = RunStorage(run_root).recipe_config_file("summary")
    assert read_yaml_file(frozen)["generation"]["base_url"] == DEFAULT_BASE_URL
    assert load_recipe_config(project, "summary").generation.base_url is None

    from genmaster.providers.openai import OpenAIConnector
    from genmaster.providers.openai_compatible import OpenAICompatibleConnector
    from genmaster.providers.registry import build_provider_connector
    from genmaster.runs.state import load_run_recipe_configs
    from genmaster.runs.storage import RunPaths

    generation = load_run_recipe_configs(RunPaths.for_root(run_root))["summary"].generation
    connector = build_provider_connector(generation, env_path=project / ".env")
    assert isinstance(connector, (OpenAIConnector, OpenAICompatibleConnector))
    assert str(connector.client.base_url).rstrip("/") == DEFAULT_BASE_URL


@pytest.mark.parametrize("api_format", ["openai-responses", "openai-chat"])
def test_one_shot_default_endpoint_preview_saved_omission_and_frozen_value(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, api_format: str
) -> None:
    _project(tmp_path)
    workspace = tmp_path / "genmaster"
    monkeypatch.setenv("OPENAI_API_KEY", "dummy-local-only")
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-local-only")
    calls: list[str] = []
    _dummy_execution(monkeypatch, calls, api_format)
    args = _one_shot_args(tmp_path)[:-1] + ["--api-format", api_format, "--model", "stub-model"]

    plan = preview(workspace, ["run", *args])

    assert plan["generation"]["base_url"] == DEFAULT_BASE_URL
    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    data = records[-1]["data"]
    generated_project = workspace / "projects" / data["project_name"]
    assert load_recipe_config(generated_project, "summary").generation.base_url is None
    frozen = RunStorage(Path(data["run"]["run_path"])).recipe_config_file("summary")
    assert read_yaml_file(frozen)["generation"]["base_url"] == DEFAULT_BASE_URL


def test_sample_mixed_blank_routing_duplicate_and_frozen_resume_share_endpoint_facts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    project = _project(tmp_path)
    workspace = tmp_path / "genmaster"
    source = tmp_path / "external/source.csv"
    source.write_text("title,which\nAlpha,\nBeta,chat\n")
    (project / "inputs/source.csv").write_text(source.read_text())
    _update_format(tmp_path, "openai-responses")
    create_or_update_recipe(
        project,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="chat",
            prompt_mode="default",
            prompt_paths=[tmp_path / "external/system.txt"],
            selected_fields=["title"],
            api_format="openai-chat",
            model="chat-model",
        ),
    )
    update_project_settings(project, recipe_field="which")
    monkeypatch.setenv("OPENAI_API_KEY", "dummy-local-only")
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-local-only")
    calls: list[str] = []
    _dummy_execution(monkeypatch, calls, "openai-responses")

    plan = preview(workspace, ["run", "start", "demo"])

    assert {name: item["base_url"] for name, item in plan["generations"].items()} == {
        "summary": DEFAULT_BASE_URL,
        "chat": DEFAULT_BASE_URL,
    }
    assert {item["recipe_name"] for item in plan["recipes"]} == {"summary", "chat"}
    created, _ = invoke(workspace, "sample-set", "create", "demo", "pilot", "--rows", "1")
    assert created.exit_code == 0, created.stdout
    sample = preview(
        workspace,
        [
            "sample",
            "run",
            "demo",
            "--sample-set",
            "pilot",
            "--recipe",
            "summary",
            "--recipe",
            "chat",
        ],
    )
    assert [item["generation"]["base_url"] for item in sample["recipes"]] == [
        DEFAULT_BASE_URL,
        DEFAULT_BASE_URL,
    ]

    duplicated = CliRunner().invoke(
        recipe_app, ["duplicate", "demo", "summary", "copy"], obj=_context(tmp_path)
    )
    assert duplicated.exit_code == 0, duplicated.stdout
    assert load_recipe_config(project, "copy").generation.base_url is None

    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    run_name = records[-1]["data"]["run_name"]
    for name in ("summary", "chat"):
        edited = CliRunner().invoke(
            recipe_app,
            [
                "update",
                "demo",
                name,
                "--base-url",
                "https://edited.example.test/v1",
            ],
            obj=_context(tmp_path),
        )
        assert edited.exit_code == 0, edited.stdout
    resume = preview(workspace, ["run", "resume", "demo", run_name, "--rerun-resolved"])
    assert {name: item["base_url"] for name, item in resume["generations"].items()} == {
        "summary": DEFAULT_BASE_URL,
        "chat": DEFAULT_BASE_URL,
    }


@pytest.mark.parametrize(
    "api_format", ["openai", "openai-compatible", "openai-responses", "openai-chat"]
)
def test_old_contract_refuses_before_old_or_new_format_dispatch(
    tmp_path: Path, api_format: str
) -> None:
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths
    from tests.runs.test_contract_gate import _FakeConnector, _stamp_contract_version
    from tests.runs.test_execute import _create_project_and_run

    run_root = _create_project_and_run(tmp_path, structured_output=False)
    paths = RunPaths.for_root(run_root)
    config = read_yaml_file(paths.config_file)
    config["generation"]["api_format"] = api_format
    config["generation"]["model"] = "stub-model"
    atomic_write_yaml(paths.config_file, config)
    _stamp_contract_version(run_root, 3)
    connector = _FakeConnector(api_format)

    with pytest.raises(ValueError, match="create a new run"):
        execute_run(run_root, connector)
    with pytest.raises(ValueError, match="create a new run"):
        submit_batch_run(run_root, connector)  # type: ignore[arg-type]
    assert connector.calls == 0


def _recovery_plan(
    workspace: Path,
    source: Path,
    prompt: Path,
    route: str,
) -> dict[str, Any]:
    args = ["run", "start", "demo", "--limit", "1"]
    if route == "one-shot":
        args = [
            "run",
            *_one_shot_args(source.parent.parent)[:-1],
            "--api-format",
            "openai-responses",
            "--model",
            "stub-model",
        ]
    elif route == "sample":
        result, _ = invoke(workspace, "sample-set", "create", "demo", "pilot", "--rows", "1")
        assert result.exit_code == 0, result.stdout
        args = ["sample", "run", "demo", "--sample-set", "pilot", "--recipe", "summary"]
    elif route == "resume":
        first = preview(workspace, args)
        result, records = invoke(workspace, "run", "apply", "--id", first["plan_id"], "--yes")
        assert result.exit_code == 0, result.stdout
        args = [
            "run",
            "resume",
            "demo",
            records[-1]["data"]["run_name"],
            "--scope",
            "pending",
        ]
    return preview(workspace, args)


@pytest.mark.parametrize("route", ["start", "sample", "one-shot", "resume"])
@pytest.mark.parametrize("lost_applied", [False, True])
def test_old_name_applied_receipt_and_approval_trace_recover_without_new_work(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    route: str,
    lost_applied: bool,
) -> None:
    project = _project(tmp_path)
    workspace = tmp_path / "genmaster"
    source = tmp_path / "external/source.csv"
    prompt = tmp_path / "external/system.txt"
    _update_format(tmp_path, "openai-responses")
    monkeypatch.setenv("OPENAI_API_KEY", "dummy-local-only")
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-local-only")
    calls: list[str] = []
    _dummy_execution(monkeypatch, calls, "openai-responses")
    plan = _recovery_plan(workspace, source, prompt, route)
    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout

    path = workspace / "plans" / f"{plan['plan_id']}.jsonl"
    saved = [json.loads(line) for line in path.read_text().splitlines()]
    roots = [
        Path(root)
        for record in saved
        if record["event"] == "applied"
        for root in record["runs"]
    ]
    if route == "one-shot":
        saved[0]["arguments"]["api_format"] = "openai"
    for root in roots:
        manifest_path = root / "run.json"
        manifest = json.loads(manifest_path.read_text())
        if route == "one-shot" and manifest.get("approval", {}).get("plan_id") == plan["plan_id"]:
            manifest["approval"]["arguments"]["api_format"] = "openai"
        store = RunStorage(root)
        config_path = store.recipe_config_file(store.snapshot().run.recipe_name)
        config = read_yaml_file(config_path)
        config["generation"]["api_format"] = "openai"
        atomic_write_yaml(config_path, config)
        from genmaster.runs import service as run_service
        from genmaster.runs.storage import RunPaths

        manifest["execution_fingerprint"] = run_service._compute_execution_fingerprint(
            RunPaths.for_root(root)
        )
        manifest_path.write_text(json.dumps(manifest))
        events = event_records(root)
        for event in events:
            if event["event"] == "execution_started":
                event["data"]["execution_fingerprint"] = manifest["execution_fingerprint"]
            if route == "one-shot" and event["event"] == "approval_recorded":
                approval = event["data"]["approval"]
                if approval.get("plan_id") == plan["plan_id"]:
                    approval["arguments"]["api_format"] = "openai"
        replace_event_records(root, events)
        shutil.rmtree(root.parents[1] / "recipes/summary")
    if lost_applied:
        saved = [record for record in saved if record["event"] != "applied"]
    path.write_text("".join(json.dumps(record) + "\n" for record in saved))
    source.unlink()
    prompt.unlink()
    from genmaster.runs import service as run_service
    from genmaster.runs.storage import RunPaths

    for root in roots:
        manifest_path = root / "run.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["execution_fingerprint"] = run_service._compute_execution_fingerprint(
            RunPaths.for_root(root)
        )
        manifest_path.write_text(json.dumps(manifest))
    count = len(calls)
    for name in ("_prepare_run_execution", "is_credential_configured", "credential_source"):
        monkeypatch.setattr(
            runs, name, lambda *a, **k: pytest.fail("recovery resolved credentials/client")
        )
    monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)
    before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}

    replay, replay_records = invoke(workspace, "run", "apply", "--id", plan["plan_id"])

    assert replay.exit_code == 0, replay.stdout
    data = replay_records[-1]["data"]
    assert (data["run"] if route == "one-shot" else data)["request_reused"] is True
    assert len(calls) == count
    assert before == {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    assert project.exists()
