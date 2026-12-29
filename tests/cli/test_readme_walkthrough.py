"""Execute the first run in the documentation with a dummy key and local connector."""

import json
import re
import shlex
import shutil
from pathlib import Path

from typer.testing import CliRunner

from genmaster.app import runs
from genmaster.cli.app import app
from genmaster.cli.guided import configure
from genmaster.providers.models import ProviderResponse

ROOT = Path(__file__).parents[2]


def _commands() -> list[str]:
    """The genmaster commands of docs/tutorial.md, in order, without their recorded output."""
    text = (ROOT / "docs/tutorial.md").read_text()
    found = []
    for language, block in re.findall(r"```(bash|console)\n(.*?)```", text, re.S):
        for line in block.replace("\\\n", " ").splitlines():
            if language == "console" and not line.startswith("$ "):
                continue
            found.append(line.removeprefix("$ "))
    # Setup asks its questions at a terminal: tests/e2e/test_setup_walk.py answers them.
    return [line for line in found if line.startswith("genmaster ") and line != "genmaster setup"]


def test_first_run_goes_from_credential_to_export(tmp_path, monkeypatch):
    for name in ["abstracts.csv", "screen-v2.txt", "schema.json"]:
        shutil.copy(ROOT / "docs/assets" / name, tmp_path)
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(configure.interaction, "stdin_is_interactive", lambda: True)
    monkeypatch.setattr(configure.interaction, "select_one", lambda *args, **kwargs: "store")
    monkeypatch.setattr(configure.interaction, "input_secret", lambda *a, **k: "local-dummy-key")
    monkeypatch.setattr(configure.interaction, "approve", lambda question: True)
    calls = []

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            calls.append(prepared.request.job_id)
            return ProviderResponse(text='{"decision": "maybe", "reason": "Local answer"}')

    monkeypatch.setattr(runs, "build_provider_connector", lambda *args, **kwargs: Connector())
    placeholders = {
        "<file.csv>": "abstracts.csv",
        "<project>": "review",
        "<recipe>": "v2",
        "<prompt.txt>": "screen-v2.txt",
        "<schema.json>": "schema.json",
        "<column>": "title",
        "<model>": "gemini-3.1-flash-lite",
        "<label>": "screening",
    }
    plan_id = run_name = ""
    seen = []
    for line in _commands():
        args = shlex.split(line)[1:]
        # The page shows placeholders, preview IDs and the run name of the recording.
        args = [placeholders.get(a, a) for a in args]
        if "--id" in args:
            assert plan_id
            args[args.index("--id") + 1] = plan_id
        args = [
            run_name if a == "<run>" else re.sub(r"^v2-production-[\d-]+$", run_name, a)
            for a in args
        ]
        credential_entry = "configure" in args
        output_args = [] if credential_entry else ["--output", "jsonl"]
        invoked = CliRunner().invoke(app, [*output_args, *args])
        assert invoked.exit_code == 0, invoked.stdout
        seen.append(" ".join(args[:2]))
        if credential_entry:
            continue
        records = [json.loads(row) for row in invoked.stdout.splitlines()]
        if "--dry-run" in args:
            sent = len(calls)
            plan_id = records[0]["data"]["plan_id"]
            assert sent in (0, 4)
        elif "apply" in args:
            result = records[-1]["data"]
            run_name = result["run_name"]
            assert len(calls) in (4, 12)
        elif "export" in args:
            assert Path(records[-1]["data"]["export_path"]).exists()
    assert sorted(calls) == [f"{n:04}" for n in range(1, 13)]
    assert seen == [
        "run one-shot", "project create", "recipe create", "project configure", "run start",
        "run apply", "run label", "run inspect", "run resume", "run resume", "run apply",
        "run export"]
