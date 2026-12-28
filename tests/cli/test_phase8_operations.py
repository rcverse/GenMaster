"""Operating additions through the real command tree."""

import csv
import json

import pytest
from typer.testing import CliRunner

from genmaster.cli.app import app
from tests.cli import test_phase8_confirmation
from tests.cli.test_phase8_confirmation import invoke

prepared = test_phase8_confirmation.prepared


@pytest.mark.parametrize("output", ["jsonl", "human"])
def test_watch_refuses_headless_with_status_alternative(prepared, output):
    workspace, _, _, _, _ = prepared
    result = CliRunner().invoke(
        app,
        [
            "--workspace",
            str(workspace),
            "--output",
            output,
            "--no-input",
            "run",
            "status",
            "demo",
            "missing",
            "--watch",
        ],
    )
    assert result.exit_code == 1
    assert "own interval" in result.stdout


@pytest.mark.parametrize("format_name", ["xlsx", "csv", "jsonl"])
def test_export_formats_share_selected_rows_and_readiness(prepared, format_name):
    workspace, _, _, _, _ = prepared
    first, records = invoke(workspace, "run", "start", "demo", "--limit", "1", "--yes")
    assert first.exit_code == 0, first.stdout
    name = records[-1]["data"]["run_name"]
    args = [
        "run",
        "export",
        "demo",
        name,
        "--format",
        format_name,
        "--source-column",
        "title",
        "--generated-column",
        "response_text",
        "--display-name",
        "title=Title",
    ]
    refused, _ = invoke(workspace, *args)
    assert refused.exit_code == 1
    assert "partial" in refused.stdout.lower()
    result, records = invoke(workspace, *args, "--allow-partial")
    assert result.exit_code == 0, result.stdout
    from pathlib import Path

    path = Path(records[-1]["data"]["export_path"])
    assert path.suffix == "." + format_name
    if format_name == "csv":
        with path.open(newline="") as stream:
            assert list(csv.DictReader(stream)) == [
                {"Title": "Alpha", "response_text": "done", "genmaster_status": "completed"},
                {"Title": "Beta", "response_text": "", "genmaster_status": "pending"},
            ]
    elif format_name == "jsonl":
        assert [json.loads(line) for line in path.read_text().splitlines()] == [
            {"Title": "Alpha", "response_text": "done", "genmaster_status": "completed"},
            {"Title": "Beta", "response_text": None, "genmaster_status": "pending"},
        ]
    else:
        from openpyxl import load_workbook

        sheet = load_workbook(path).active
        assert sheet is not None
        assert list(sheet.values) == [
            ("Title", "response_text", "genmaster_status"),
            ("Alpha", "done", "completed"),
            ("Beta", None, "pending"),
        ]


def test_api_key_section_skips_section_picker_and_preserves_cancellation(
    prepared, monkeypatch, interactive_terminal
):
    from genmaster.cli import interaction

    workspace, _, _, _, _ = prepared
    choices = []

    def select(label, options, **kwargs):
        choices.append(label)
        assert label != "Which settings do you want to change?"
        return "cancel"

    monkeypatch.setattr(interaction, "select_one", select)
    result = CliRunner().invoke(
        app, ["--workspace", str(workspace), "project", "configure", "demo", "--section", "api-key"]
    )
    assert result.exit_code == 0, result.stdout
    assert "What do you want to do with the key?" in choices


@pytest.mark.parametrize("command", [["setup"], ["project", "configure", "demo"]])
def test_guided_commands_under_no_input_refuse_with_needs_terminal(prepared, command):
    workspace, _, _, _, _ = prepared
    result = CliRunner().invoke(
        app, ["--workspace", str(workspace), "--output", "jsonl", "--no-input", *command]
    )
    assert result.exit_code == 1, result.output
    error = json.loads(result.output.splitlines()[-1])
    assert error["data"]["code"] == "needs_terminal"


@pytest.mark.parametrize("output", ["human", "jsonl"])
def test_api_key_section_without_a_terminal_sends_the_user_to_their_own(prepared, output):
    workspace, _, _, _, _ = prepared
    result = CliRunner().invoke(
        app,
        ["--workspace", str(workspace), "--output", output,
         "project", "configure", "demo", "--section", "api-key"],
    )
    text = " ".join(result.output.split())
    assert result.exit_code == 1, text
    assert "nexpected" not in text
    assert "has a flag" not in text
    assert "GEMINI_API_KEY" in text
    assert "own terminal" in text
    if output == "jsonl":
        error = json.loads(result.output.splitlines()[-1])
        assert error["event"] == "error"
        assert error["data"]["code"] == "needs_terminal"
