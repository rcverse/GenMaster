"""S5b strict-schema warnings across fresh, applied, and replayed preview routes."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from genmaster.app import runs, samples
from genmaster.cli.app import app
from genmaster.cli.commands.recipe import recipe_app
from genmaster.project.paths import atomic_write_yaml, read_yaml_file
from genmaster.project.service import RecipeUpsertRequest
from genmaster.providers.models import ProviderResponse
from genmaster.types import ApiFormat
from tests._projects import create_project_with_recipe
from tests.cli.test_authoring_contract import _context
from tests.cli.test_authoring_contract import _project as _plain_project
from tests.cli.test_phase8_confirmation import invoke, preview

SOURCE = "https://developers.openai.com/api/docs/guides/structured-outputs"
SCHEMA = {
    "type": "object",
    "properties": {"answer": {"allOf": [{"type": "string"}]}},
    "required": ["answer"],
    "additionalProperties": False,
}
ROUTES = ["start", "sample", "one-shot", "resume"]
FORMATS = ["openai-responses", "openai-chat"]


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _project(tmp_path: Path, api_format: ApiFormat) -> Path:
    source = _write(tmp_path / "external/source.csv", "title\nAlpha\n")
    prompt = _write(tmp_path / "external/system.txt", "Summarize each row.")
    schema = _write(tmp_path / "external/schema.json", json.dumps(SCHEMA))
    workspace = tmp_path / "genmaster"
    create_project_with_recipe(
        project_root=workspace / "projects/demo",
        project_name="demo",
        source_csv=source,
        recipe=RecipeUpsertRequest(
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["title"],
            structured_output=True,
            schema_path=schema,
            api_format=api_format,
            model="stub-model",
            base_url="https://example.test/v1",
            api_key_env="GENMASTER_S5B_DUMMY",
            strict_schema=True,
            concurrency=1,
        ),
    )
    return workspace


def _dummy_execution(
    monkeypatch: pytest.MonkeyPatch, calls: list[str], api_format: ApiFormat
) -> None:
    class Connector:
        def generate(self, prepared):
            calls.append(prepared.request.job_id)
            return ProviderResponse(text='{"answer":"ok"}')

    setattr(Connector, "api_format", api_format)
    monkeypatch.setattr(runs, "_prepare_run_execution", lambda *a, **k: lambda name: Connector())
    monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)


def _one_shot_args(tmp_path: Path, api_format: ApiFormat) -> list[str]:
    source = _write(tmp_path / "external/one-shot.csv", "title\nAlpha\n")
    return [
        "run",
        "one-shot",
        "--data",
        str(source),
        "--recipe-name",
        "summary",
        "--prompt-mode",
        "default",
        "--prompt-instructions",
        str(tmp_path / "external/system.txt"),
        "--field",
        "title",
        "--structured-output",
        "--schema",
        str(tmp_path / "external/schema.json"),
        "--api-format",
        api_format,
        "--model",
        "stub-model",
        "--base-url",
        "https://example.test/v1",
        "--api-key-env",
        "GENMASTER_S5B_DUMMY",
        "--strict-schema",
        "--concurrency",
        "1",
    ]


def _apply(workspace: Path, plan: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    return records[-1]["data"], records


def _route_args(workspace: Path, tmp_path: Path, route: str, api_format: ApiFormat) -> list[str]:
    if route == "one-shot":
        return _one_shot_args(tmp_path, api_format)
    if route == "sample":
        result, _ = invoke(workspace, "sample-set", "create", "demo", "pilot", "--rows", "1")
        assert result.exit_code == 0, result.stdout
        return ["sample", "run", "demo", "--sample-set", "pilot", "--recipe", "summary"]
    if route == "resume":
        first = preview(workspace, ["run", "start", "demo", "--recipe", "summary"])
        data, _ = _apply(workspace, first)
        return ["run", "resume", "demo", data["run_name"], "--scope", "pending"]
    return ["run", "start", "demo", "--recipe", "summary"]


def _warnings(plan: dict[str, Any], route: str) -> list[str]:
    if route == "one-shot":
        return plan["schema_warnings"]
    if route == "resume":
        return plan["schema_warnings"]["summary"]
    return plan["recipes"][0]["schema_warnings"]


def _assert_warning(warnings: list[str]) -> None:
    assert len(warnings) == 1
    warning = warnings[0]
    assert "OpenAI" in warning
    assert SOURCE in warning
    assert "allOf" in warning
    assert "schema path $.properties.answer.allOf:" in warning
    assert "chosen endpoint and model" in warning


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("api_format", FORMATS)
def test_every_jsonl_preview_route_carries_strict_warnings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    route: str,
    api_format: ApiFormat,
) -> None:
    workspace = _project(tmp_path, api_format)
    monkeypatch.setenv("GENMASTER_S5B_DUMMY", "dummy-local-only")
    calls: list[str] = []
    _dummy_execution(monkeypatch, calls, api_format)

    plan = preview(workspace, _route_args(workspace, tmp_path, route, api_format))

    _assert_warning(_warnings(plan, route))


@pytest.mark.parametrize("route", ROUTES)
def test_every_human_preview_route_renders_strict_warnings(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    route: str,
) -> None:
    workspace = _project(tmp_path, "openai-responses")
    monkeypatch.setenv("GENMASTER_S5B_DUMMY", "dummy-local-only")
    calls: list[str] = []
    _dummy_execution(monkeypatch, calls, "openai-responses")
    args = _route_args(workspace, tmp_path, route, "openai-responses")

    result = CliRunner().invoke(
        app,
        ["--workspace", str(workspace), *args, "--dry-run"],
        env={"COLUMNS": "240", "TERM": "dumb"},
    )

    assert result.exit_code == 0, result.stdout
    assert "Schema warnings" in result.stdout
    assert "OpenAI" in result.stdout
    assert "$.properties.answer.allOf" in result.stdout


@pytest.mark.parametrize("route", ROUTES)
def test_applied_preview_replay_rebuilds_warnings_from_frozen_configuration(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    route: str,
) -> None:
    workspace = _project(tmp_path, "openai-responses")
    monkeypatch.setenv("GENMASTER_S5B_DUMMY", "dummy-local-only")
    calls: list[str] = []
    _dummy_execution(monkeypatch, calls, "openai-responses")
    plan = preview(workspace, _route_args(workspace, tmp_path, route, "openai-responses"))
    data, _ = _apply(workspace, plan)
    project_name = data["project_name"] if route == "one-shot" else "demo"
    recipe_path = workspace / "projects" / project_name / "recipes/summary/recipe.yaml"
    saved = read_yaml_file(recipe_path)
    saved["generation"]["strict_schema"] = False
    atomic_write_yaml(recipe_path, saved)
    (tmp_path / "external/system.txt").unlink()
    (tmp_path / "external/schema.json").unlink()
    call_count = len(calls)

    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"])

    assert result.exit_code == 0, result.stdout
    replayed = next(record["data"] for record in records if record["event"] == "plan")
    _assert_warning(_warnings(replayed, route))
    assert len(calls) == call_count


@pytest.mark.parametrize(
    ("schema", "message"),
    [
        ({"type": "object", "required": "answer"}, "valid JSON Schema"),
        ({"type": "array", "items": {"type": "string"}}, "object schema root"),
    ],
)
def test_general_schema_errors_remain_hard_authoring_errors(
    tmp_path: Path,
    schema: dict[str, Any],
    message: str,
) -> None:
    project = _plain_project(tmp_path)
    schema_path = _write(tmp_path / "external/invalid.json", json.dumps(schema))

    result = CliRunner().invoke(
        recipe_app,
        [
            "create",
            "demo",
            "invalid",
            "--prompt-mode",
            "default",
            "--prompt-instructions",
            str(tmp_path / "external/system.txt"),
            "--field",
            "title",
            "--structured-output",
            "--schema",
            str(schema_path),
            "--strict-schema",
            "--api-format",
            "openai-responses",
            "--model",
            "stub-model",
            "--api-key-env",
            "OPENAI_API_KEY",
        ],
        obj=_context(tmp_path),
    )

    assert result.exit_code == 1, result.stdout
    assert message in json.loads(result.stdout)["data"]["message"]
    assert not (project / "recipes/invalid").exists()
