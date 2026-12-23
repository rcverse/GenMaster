from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import pytest


@dataclass(frozen=True)
class _Result:
    path: Path
    values: list[int]
    enabled: bool
    optional: str | None = None


def test_jsonl_writer_serializes_typed_records(
    capsys: pytest.CaptureFixture[str], monkeypatch
) -> None:
    from genmaster.cli.jsonl import JsonlWriter

    monkeypatch.setattr("genmaster.io.utc_now", lambda: "2026-10-06T00:00:00Z")
    writer = JsonlWriter("sample.run")
    writer.plan({"runs": [_Result(Path("runs/one"), [1, 2], True)]})
    writer.progress(_Result(Path("runs/one"), [1], True))
    writer.result({"executed": True, "result": _Result(Path("runs/one"), [1, 2], True)})

    records = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert records == [
        {
            "protocol": "genmaster/v3",
            "command": "sample.run",
            "event": "plan",
            "data": {
                "runs": [
                    {
                        "path": "runs/one",
                        "values": [1, 2],
                        "enabled": True,
                        "optional": None,
                    }
                ]
            },
        },
        {
            "protocol": "genmaster/v3",
            "command": "sample.run",
            "event": "progress",
            "data": {
                "path": "runs/one",
                "observed_at": "2026-10-06T00:00:00Z",
                "values": [1],
                "enabled": True,
                "optional": None,
            },
        },
        {
            "protocol": "genmaster/v3",
            "command": "sample.run",
            "event": "result",
            "data": {
                "executed": True,
                "result": {
                    "path": "runs/one",
                    "values": [1, 2],
                    "enabled": True,
                    "optional": None,
                },
            },
        },
    ]


def test_jsonl_writer_allows_exactly_one_terminal_record() -> None:
    from genmaster.cli.jsonl import JsonlWriter

    writer = JsonlWriter("project.show")
    writer.result({"project": "demo"})

    with pytest.raises(RuntimeError, match="terminal record"):
        writer.error(code="invalid_request", message="late failure")

    with pytest.raises(RuntimeError, match="terminal record"):
        writer.progress({"kind": "late"})


def test_jsonl_error_has_stable_typed_payload(capsys: pytest.CaptureFixture[str]) -> None:
    from genmaster.cli.jsonl import JsonlWriter

    JsonlWriter("run.start").error(
        code="provider_error",
        message="Provider rejected the request.",
        details={"job_ids": ["0001"], "retryable": True},
        next_steps=["genmaster run resume demo run-1 --yes"],
    )

    record = json.loads(capsys.readouterr().out)
    assert record["event"] == "error"
    assert record["data"] == {
        "code": "provider_error",
        "message": "Provider rejected the request.",
        "details": {"job_ids": ["0001"], "retryable": True},
        "next_steps": ["genmaster run resume demo run-1 --yes"],
    }


_THINKING_LEVEL_400 = (
    "400 INVALID_ARGUMENT. {'error': {'code': 400, 'message': 'Thinking level MINIMAL "
    "is not supported for this model. Please retry with other thinking level.', "
    "'status': 'INVALID_ARGUMENT'}}"
)


def test_jsonl_error_serializes_optional_error_context(capsys: pytest.CaptureFixture[str]) -> None:
    from genmaster.cli.jsonl import JsonlWriter

    JsonlWriter("run.start").error(
        code="provider_failure",
        message=_THINKING_LEVEL_400,
        error_context={
            "category": "Unsupported thinking level",
            "why": "Thinking levels are per-model on Gemini 3.",
            "next_steps": ["Set thinking_level to an accepted level."],
        },
    )

    record = json.loads(capsys.readouterr().out)
    assert record["event"] == "error"
    assert record["data"]["code"] == "provider_failure"
    assert record["data"]["message"] == _THINKING_LEVEL_400
    assert record["data"]["error_context"] == {
        "category": "Unsupported thinking level",
        "why": "Thinking levels are per-model on Gemini 3.",
        "next_steps": ["Set thinking_level to an accepted level."],
    }


def test_jsonl_error_omits_error_context_when_absent(capsys: pytest.CaptureFixture[str]) -> None:
    from genmaster.cli.jsonl import JsonlWriter

    JsonlWriter("run.start").error(code="provider_failure", message="Provider rejected.")

    record = json.loads(capsys.readouterr().out)
    assert "error_context" not in record["data"]


def test_command_output_fail_infers_error_context_from_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import typer

    from genmaster.app.errors import PROVIDER_FAILURE, AppError
    from genmaster.cli.commands._shared import CommandOutput
    from genmaster.cli.context import InvocationContext, OutputFormat

    output = CommandOutput(
        InvocationContext(tmp_path / "genmaster", OutputFormat.JSONL, True), "run.start"
    )
    with pytest.raises(typer.Exit):
        output.fail(AppError(PROVIDER_FAILURE, _THINKING_LEVEL_400))

    record = json.loads(capsys.readouterr().out)
    assert record["data"]["error_context"]["category"] == "Unsupported thinking level"
    why = record["data"]["error_context"]["why"]
    assert "provider" in why
    assert "Gemini" not in why
    assert record["data"]["error_context"]["next_steps"]


def test_command_output_fail_without_trigger_writes_no_error_context(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import typer

    from genmaster.app.errors import PROVIDER_FAILURE, AppError
    from genmaster.cli.commands._shared import CommandOutput
    from genmaster.cli.context import InvocationContext, OutputFormat

    output = CommandOutput(
        InvocationContext(tmp_path / "genmaster", OutputFormat.JSONL, True), "run.start"
    )
    with pytest.raises(typer.Exit):
        output.fail(AppError(PROVIDER_FAILURE, "provider timed out"))

    record = json.loads(capsys.readouterr().out)
    assert record["data"]["code"] == "provider_failure"
    assert "error_context" not in record["data"]


def _one_shot_plan(tmp_path: Path, *, provider_options_field: str | None):
    from genmaster.app.runs import WrapperRunPlan
    from genmaster.project.models import RecipeGenerationConfig

    return WrapperRunPlan(
        project_root=tmp_path / "genmaster/projects/generated",
        project_name="generated",
        source_csv=Path("source.csv"),
        recipe_name="summary",
        run_name="one-shot-run",
        prompt_mode="default",
        prompt_paths=[Path("system.txt")],
        selected_fields=["title"],
        structured_output=False,
        schema_path=None,
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="example-model"
        ),
        row_count=2, source_row_count=2,
        artifact_destination=Path("runs"),
        attachment_path_fields=["attachment"],
        provider_options_field=provider_options_field,
        schema_mode="schema-in-request",
    )


def test_jsonl_one_shot_plan_adds_the_provider_options_field(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from genmaster.cli.jsonl import JsonlWriter

    writer = JsonlWriter("run.one-shot")
    writer.plan(_one_shot_plan(tmp_path, provider_options_field="request_options"))
    writer.result({"executed": False})

    plan = json.loads(capsys.readouterr().out.splitlines()[0])

    assert plan["data"]["provider_options_field"] == "request_options"
    # Additive only: keys from earlier versions keep their names and shapes.
    assert plan["data"]["attachment_path_fields"] == ["attachment"]
    assert plan["data"]["row_count"] == 2
    assert plan["data"]["generation"]["api_format"] == "openai-chat"


def test_jsonl_one_shot_plan_reports_an_unset_provider_options_field(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from genmaster.cli.jsonl import JsonlWriter

    JsonlWriter("run.one-shot").plan(_one_shot_plan(tmp_path, provider_options_field=None))

    plan = json.loads(capsys.readouterr().out)

    assert plan["data"]["provider_options_field"] is None


def test_jsonl_production_plan_adds_the_provider_options_field_per_recipe(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from genmaster.app.runs import ProductionRecipePlan, ProductionRunPlan
    from genmaster.cli.jsonl import JsonlWriter
    from genmaster.project.models import RecipeGenerationConfig

    plan = ProductionRunPlan(
        project_root=tmp_path / "genmaster/projects/demo",
        project_name="demo",
        source_file="source.csv",
        recipe_name="summary",
        run_name="summary-production",
        label=None,
        row_count=2,
        structured_output=False,
        artifact_destination=tmp_path / "genmaster/projects/demo/runs",
        resolution_message="Using summary.",
        recipe_field=None,
        job_limit=None,
        invocation_job_count=2,
        recipe_breakdown=[],
        recipes=[
            ProductionRecipePlan(
                "summary",
                RecipeGenerationConfig(
                    api_key_env="GEMINI_API_KEY",
                    api_format="openai-chat", model="example-model"),
                False,
                ["attachment"],
                None,
                "request_options",
                schema_mode="schema-in-request",
            )
        ],
        schema_mode="schema-in-request",
    )
    JsonlWriter("run.start").plan(plan)

    record = json.loads(capsys.readouterr().out)

    assert record["data"]["recipes"][0]["provider_options_field"] == "request_options"
    assert record["data"]["recipes"][0]["attachment_path_fields"] == ["attachment"]
