"""A new workspace keeps the key, data copies and results out of version control."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from typer.testing import CliRunner

from genmaster.cli.app import app


def _create(workspace: Path, source: Path) -> None:
    result = CliRunner().invoke(
        app, ["--workspace", str(workspace), "project", "create", "demo", "--data", str(source)]
    )
    assert result.exit_code == 0, result.stdout


@pytest.mark.skipif(shutil.which("git") is None, reason="needs git")
def test_new_workspace_ignores_key_data_and_results(tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    source = tmp_path / "source.csv"
    source.write_text("title\nAlpha\n")
    workspace = tmp_path / "genmaster"

    _create(workspace, source)

    project = workspace / "projects/demo"
    (project / ".env").write_text("GEMINI_API_KEY=dummy-local-only\n")
    private = [
        project / ".env",
        project / "inputs/source.csv",
        project / "runs/r1/events.jsonl",
        project / "compare/c1.xlsx",
        workspace / "plans/p1.jsonl",
    ]
    shared = [project / "project.yaml", project / "recipes/summary/recipe.yaml"]
    checked = subprocess.run(
        ["git", "-C", str(tmp_path), "check-ignore", "--no-index", *map(str, private + shared)],
        capture_output=True,
        text=True,
    )
    ignored = {Path(line) for line in checked.stdout.splitlines()}
    assert ignored == set(private)


def test_existing_workspace_gitignore_is_left_alone(tmp_path: Path) -> None:
    workspace = tmp_path / "genmaster"
    workspace.mkdir()
    (workspace / ".gitignore").write_text("mine\n")
    source = tmp_path / "source.csv"
    source.write_text("title\nAlpha\n")

    _create(workspace, source)

    assert (workspace / ".gitignore").read_text() == "mine\n"
