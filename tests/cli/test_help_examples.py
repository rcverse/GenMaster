"""Authoring and one-shot help examples run as printed."""

from __future__ import annotations

import shlex
from pathlib import Path

import pytest
import typer
from typer.testing import CliRunner

from genmaster.cli.app import app


def _examples(*path: str) -> list[str]:
    command = typer.main.get_command(app)
    for name in path:
        command = command.commands[name]  # type: ignore[attr-defined]
    lines = [line.strip() for line in (command.epilog or "").splitlines()]
    return [line for line in lines if line.startswith("genmaster ") and " run apply " not in line]


CASES = [
    (path, line)
    for path in [("recipe", "create"), ("run", "one-shot")]
    for line in _examples(*path)
]


IDS = [" ".join(path) + f"-{index}" for index, (path, _) in enumerate(CASES)]


@pytest.mark.parametrize(("path", "line"), CASES, ids=IDS)
def test_help_example_runs_as_printed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, path: tuple[str, ...], line: str
) -> None:
    (tmp_path / "source.csv").write_text("title\nAlpha\n")
    (tmp_path / "system.txt").write_text("Summarise the title.\n")
    monkeypatch.chdir(tmp_path)
    runner = CliRunner()
    if path == ("recipe", "create"):
        created = runner.invoke(app, ["project", "create", "demo", "--data", "source.csv"])
        assert created.exit_code == 0, created.stdout

    result = runner.invoke(app, shlex.split(line)[1:])

    assert result.exit_code == 0, f"{line}\n{result.stdout}"


def test_every_listed_command_has_examples() -> None:
    assert all(_examples(*path) for path in [("recipe", "create"), ("run", "one-shot")])
