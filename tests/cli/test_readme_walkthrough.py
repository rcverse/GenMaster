"""Execute the install page's bounded path with a dummy key and local connector."""

import json
import re
import shlex
import subprocess
from pathlib import Path

from typer.testing import CliRunner

from genmaster.app import runs
from genmaster.cli.app import app
from genmaster.cli.guided import configure
from genmaster.providers.models import ProviderResponse


def test_install_page_credential_to_export_path(tmp_path, monkeypatch):
    text = (Path(__file__).parents[2] / "docs/install.md").read_text()
    first_run = text.split("## Set up with commands\n", 1)[1].split("## Upgrade or remove", 1)[0]
    blocks = re.findall(r"```bash\n(.*?)```", first_run, re.S)
    setup = next(block for block in blocks if block.startswith("mkdir genmaster-demo"))
    subprocess.run(["bash"], input=setup, text=True, cwd=tmp_path, check=True)
    monkeypatch.chdir(tmp_path / "genmaster-demo")
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    monkeypatch.setattr(configure.interaction, "stdin_is_interactive", lambda: True)
    monkeypatch.setattr(configure.interaction, "select_one", lambda *args, **kwargs: "store")
    monkeypatch.setattr(configure.interaction, "input_secret", lambda *args: "local-dummy-key")
    monkeypatch.setattr(configure.interaction, "confirm", lambda *args, **kwargs: True)
    calls = []

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            calls.append(prepared.request.job_id)
            return ProviderResponse(text=f"Summary {prepared.request.job_id}")

    monkeypatch.setattr(runs, "build_provider_connector", lambda *args, **kwargs: Connector())
    preview = result = None
    for block in blocks[blocks.index(setup):]:
        for line in block.replace("\\\n", " ").splitlines():
            if not line.startswith("genmaster "):
                continue
            args = shlex.split(line)[1:]
            if "ID" in args:
                assert preview is not None
                args[args.index("ID")] = preview["plan_id"]
            if "RUN" in args:
                assert result is not None
                args[args.index("RUN")] = result["run_name"]
            credential_entry = "configure" in args
            output_args = [] if credential_entry else ["--output", "jsonl"]
            invoked = CliRunner().invoke(app, [*output_args, *args])
            assert invoked.exit_code == 0, invoked.stdout
            if credential_entry:
                continue
            records = [json.loads(row) for row in invoked.stdout.splitlines()]
            if "--dry-run" in args:
                preview = records[0]["data"]
                assert preview["invocation_job_count"] == 2
                assert all(recipe["credential_configured"] for recipe in preview["recipes"])
                assert not calls
            elif "apply" in args:
                result = records[-1]["data"]
                assert result["job_counts"] == {"completed": 2}
            elif "export" in args:
                assert Path(records[-1]["data"]["export_path"]).exists()
    assert len(calls) == 2
