"""A source with a header and no rows refuses at the dry run, before a preview is saved."""

import pytest

from tests.cli.test_phase8_confirmation import invoke
from tests.cli.test_phase9_saved_plans import one_shot_args


@pytest.fixture
def header_only(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    source = tmp_path / "source.csv"
    source.write_text("title\n")
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Summarize.")
    return tmp_path / "workspace", source, prompt


def _assert_refused_without_plan(workspace, result, records):
    assert result.exit_code == 1, result.stdout
    error = next(record["data"] for record in records if record["event"] == "error")
    assert "has no rows yet" in error["message"]
    assert not list((workspace / "plans").glob("*.jsonl"))


def test_start_dry_run_refuses_a_source_without_rows(header_only):
    workspace, source, prompt = header_only
    result, _ = invoke(workspace, "project", "create", "demo", "--data", str(source))
    assert result.exit_code == 0, result.stdout
    result, _ = invoke(
        workspace, "recipe", "create", "demo", "summary", "--prompt-mode", "default",
        "--prompt-instructions", str(prompt), "--field", "title", "--no-structured-output",
        "--api-key-env", "GEMINI_API_KEY",
    )
    assert result.exit_code == 0, result.stdout
    result, records = invoke(
        workspace, "run", "start", "demo", "--recipe", "summary", "--dry-run"
    )
    _assert_refused_without_plan(workspace, result, records)


def test_one_shot_dry_run_refuses_a_source_without_rows(header_only):
    workspace, source, prompt = header_only
    result, records = invoke(workspace, *one_shot_args(source, prompt), "--dry-run")
    _assert_refused_without_plan(workspace, result, records)
