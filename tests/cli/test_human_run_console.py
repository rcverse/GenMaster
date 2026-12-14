"""A human run's console shows the progress display, not raw log lines."""

import json

from typer.testing import CliRunner

from genmaster.app import runs
from genmaster.cli.app import app
from genmaster.providers.models import ProviderResponse


def test_human_run_keeps_log_lines_in_the_run_log(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "local-dummy-key")
    (tmp_path / "rows.csv").write_text("id,text\n1,alpha\n")
    (tmp_path / "prompt.txt").write_text("Return JSON.")
    (tmp_path / "schema.json").write_text(json.dumps({
        "type": "object",
        "properties": {"label": {"type": "string"}},
        "required": ["label"],
    }))

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            return ProviderResponse(text="not json")

    monkeypatch.setattr(runs, "build_provider_connector", lambda *args, **kwargs: Connector())
    runner = CliRunner()
    jsonl = ["--workspace", "ws", "--output", "jsonl", "--no-input"]
    for args in (
        ["project", "create", "demo", "--data", "rows.csv"],
        ["recipe", "create", "demo", "r", "--prompt-mode", "default",
         "--prompt-instructions", "prompt.txt", "--field", "text", "--structured-output",
         "--schema", "schema.json", "--api-key-env", "GEMINI_API_KEY"],
    ):
        assert runner.invoke(app, [*jsonl, *args]).exit_code == 0
    preview = runner.invoke(app, [*jsonl, "run", "start", "demo", "--recipe", "r", "--dry-run"])
    plan_id = json.loads(preview.stdout.splitlines()[0])["data"]["plan_id"]

    applied = runner.invoke(app, ["--workspace", "ws", "run", "apply", "--id", plan_id, "--yes"])

    assert "attempt_failed" not in applied.stdout + applied.stderr
    assert "failed_validation" in applied.stdout
    (run_log,) = (tmp_path / "ws" / "projects" / "demo" / "runs").glob("*/run.log")
    assert "attempt_failed" in run_log.read_text()
