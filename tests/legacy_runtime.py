"""Build genuine historical fixtures with archived code, then convert them once."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import tarfile
import tempfile
from dataclasses import asdict
from inspect import unwrap
from pathlib import Path
from types import SimpleNamespace

import pytest

from genmaster.runs.service import RunCreateRequest
from tests.cli import test_phase8_confirmation

BASELINE = "d811865"
REPO = Path(__file__).resolve().parents[1]

_CLI = """import json, os, sys
from typer.testing import CliRunner
from genmaster.app import runs, samples
from genmaster.cli.app import app
from genmaster.providers.models import ProviderResponse
values = json.load(sys.stdin)
calls = []
class Connector:
    api_format = 'gemini'
    def generate(self, request):
        calls.append('local stub dispatch')
        return ProviderResponse(text='done')
os.environ['GEMINI_API_KEY'] = 'local-stub-only'
runs._prepare_run_execution = lambda *a, **k: lambda name: Connector()
samples._prepare_run_execution = runs._prepare_run_execution
result = CliRunner().invoke(app, ['--workspace', values['workspace'],
                                '--output', 'jsonl', *values['args']])
json.dump({'exit_code': result.exit_code, 'stdout': result.stdout, 'calls': calls,
           'exception': repr(result.exception)}, sys.stdout)
"""


def _customized_fixture(project_root: Path) -> None:
    """Use the shared customized spelling to test storage, independently of mode renaming."""
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file

    for path in (project_root / "recipes").glob("*/recipe.yaml"):
        config = read_yaml_file(path)
        # Historical fixtures use only the archived default request-schema behavior.
        # Do not hand the archived YAML auditor a field introduced by S4a.
        assert config["schema"].pop("schema_mode", "schema-in-request") == "schema-in-request"
        atomic_write_yaml(path, config)
        if config["prompt"]["mode"] != "default":
            continue
        fields = config["input"].get("selected_fields", [])
        template = "\n".join("{" + field + "}" for field in fields) or "Analyze the attached file."
        (path.parent / "prompt.txt").write_text(template)
        config["prompt"] = {"mode": "customized", "prompt_file": "prompt.txt"}
        atomic_write_yaml(path, config)


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    value = unwrap(test_phase8_confirmation.prepared)(tmp_path, monkeypatch)
    _customized_fixture(value[1])
    return value


def invoke_legacy(prepared, *args):
    """Invoke the archived CLI with a local stub and count its actual dispatches."""
    workspace, _, _, _, calls = prepared
    _customized_fixture(prepared[1])
    result = archived_call(_CLI, {"workspace": str(workspace), "args": args})
    calls.extend(result["calls"])
    records = [json.loads(line) for line in result["stdout"].splitlines()
               if line.startswith("{")]
    return SimpleNamespace(**result), records


def preview_legacy(prepared, args):
    result, records = invoke_legacy(prepared, *args, "--dry-run")
    assert result.exit_code == 0, result.stdout + result.exception
    return records[0]["data"]


def archived_source(baseline: str) -> bytes:
    """The ``src`` tree at a historical commit, or a skip where that commit is absent.

    These fixtures are built by running GenMaster as it was at commits that predate this
    repository's first commit; only the owner's private archive repository holds them.
    """
    probe = subprocess.run(
        ["git", "cat-file", "-e", f"{baseline}^{{commit}}"], cwd=REPO, capture_output=True
    )
    if probe.returncode:
        pytest.skip(f"needs historical commit {baseline}, held only in the private archive")
    return subprocess.check_output(["git", "archive", baseline, "src"], cwd=REPO)


def archived_call(code: str, values: dict, *, baseline: str = BASELINE) -> dict:
    """Run only supplied fixture code, without inheriting credentials or env files."""
    archive = archived_source(baseline)
    with tempfile.TemporaryDirectory(prefix="genmaster-historical-fixture-") as temporary:
        checkout = Path(temporary)
        with tarfile.open(fileobj=io.BytesIO(archive)) as source:
            source.extractall(checkout, filter="data")
        result = subprocess.run(
            [sys.executable, "-c", code],
            input=json.dumps(values, default=str),
            text=True,
            capture_output=True,
            env={
                "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
                "PYTHONPATH": str(checkout / "src"),
                "TERM": "dumb",
            },
            check=False,
        )
        if result.returncode:
            raise AssertionError(result.stderr[-4000:])
        return json.loads(result.stdout)


def create_legacy_run(request: RunCreateRequest) -> Path:
    _customized_fixture(request.project_root)
    result = archived_call(
        """import json, sys
from pathlib import Path
from genmaster.runs.service import RunCreateRequest, create_run
values = json.load(sys.stdin)
values['project_root'] = Path(values['project_root'])
json.dump({'root': str(create_run(RunCreateRequest(**values)))}, sys.stdout)
""",
        asdict(request),
    )
    return Path(result["root"])


def convert_legacy_run(root: Path) -> None:
    """Use the real converter for a library-created, noncanonical test project."""
    from scripts.storage_conversion import (
        _stage_run,
        apply_storage_conversion,
        historical_snapshot,
    )

    historical = historical_snapshot(root.parents[2], [], run_roots=[root])["runs"][str(root)]
    with tempfile.TemporaryDirectory(prefix="genmaster-fixture-conversion-") as temporary:
        store = _stage_run(Path(temporary) / "run", root, historical, historical["manifest"])
        originals = [path for path in root.rglob("*") if path.is_file()]
        apply_storage_conversion(
            root.parents[2],
            {
                "configs": {},
                "bindings": {},
                "runs": {
                    root: {
                        "before": {str(path.relative_to(root)): path.read_bytes()
                                   for path in originals},
                        "stats": {str(path.relative_to(root)): path.stat()
                                  for path in originals},
                        "files": {str(path.relative_to(store.root)): path.read_bytes()
                                  for path in store.root.rglob("*") if path.is_file()},
                        "default_log": False,
                    }
                },
            },
        )


def historical_creation_intent(project_root: Path, *, recipe_name: str, invocation: dict) -> str:
    """Compute archived identity with its own recipe model and contract marker."""
    return archived_call(
        """import json, sys
from pathlib import Path
from genmaster.runs.service import canonical_creation_intent
values = json.load(sys.stdin)
values['project_root'] = Path(values['project_root'])
json.dump({'intent': canonical_creation_intent(**values)}, sys.stdout)
""",
        {"project_root": project_root, "recipe_name": recipe_name, "invocation": invocation},
    )["intent"]
