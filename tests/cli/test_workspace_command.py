"""The workspace introspection command: resolved root, existence, project count."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from genmaster.cli.app import app


@pytest.fixture(autouse=True)
def _empty_home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The command looks for an installed skill, so keep it away from the real home."""
    monkeypatch.setenv("HOME", str(tmp_path / "home"))


def _workspace_record(workspace: Path, output: str) -> Result:
    invoked = CliRunner().invoke(
        app, ["--workspace", str(workspace), "--output", output, "workspace"]
    )
    assert invoked.exit_code == 0, invoked.stdout + invoked.stderr
    return invoked


@pytest.mark.parametrize("output", ["human", "jsonl"])
def test_workspace_reports_a_missing_root(tmp_path: Path, output: str) -> None:
    workspace = tmp_path / "genmaster"
    invoked = _workspace_record(workspace, output)

    if output == "jsonl":
        record = json.loads(invoked.stdout)
        assert record["command"] == "workspace"
        assert record["event"] == "result"
        assert record["data"] == {
            "workspace_root": str(workspace),
            "exists": False,
            "project_count": None,
            "skill_differences": [],
        }
    else:
        assert "Workspace" in invoked.stdout
        assert "Root" in invoked.stdout
        assert "Exists" in invoked.stdout
        assert "no" in invoked.stdout.split("Exists", 1)[1].split("\n", 1)[0]


@pytest.mark.parametrize("output", ["human", "jsonl"])
def test_workspace_reports_an_empty_workspace(tmp_path: Path, output: str) -> None:
    workspace = tmp_path / "genmaster"
    (workspace / "projects").mkdir(parents=True)
    invoked = _workspace_record(workspace, output)

    if output == "jsonl":
        record = json.loads(invoked.stdout)
        assert record["data"] == {
            "workspace_root": str(workspace),
            "exists": True,
            "project_count": 0,
            "skill_differences": [],
        }
    else:
        projects_line = next(
            line for line in invoked.stdout.splitlines() if "Projects" in line
        )
        assert "0" in projects_line, projects_line


@pytest.mark.parametrize("output", ["human", "jsonl"])
def test_workspace_counts_projects(tmp_path: Path, output: str) -> None:
    workspace = tmp_path / "genmaster"
    runner = CliRunner()
    for name in ("alpha", "beta"):
        created = runner.invoke(
            app,
            ["--workspace", str(workspace), "project", "create", name, "--empty-source"],
        )
        assert created.exit_code == 0, created.stdout + created.stderr

    invoked = _workspace_record(workspace, output)

    if output == "jsonl":
        record = json.loads(invoked.stdout)
        assert record["data"]["exists"] is True
        assert record["data"]["project_count"] == 2
    else:
        projects_line = next(
            line for line in invoked.stdout.splitlines() if "Projects" in line
        )
        assert "2" in projects_line, projects_line
