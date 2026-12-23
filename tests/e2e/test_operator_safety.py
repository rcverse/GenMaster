"""Faults that could cost an operator money, answers or a secret, driven through the CLI.

Every test authors its project with real commands and sends only to the loopback stub.
"""

from __future__ import annotations

import csv
import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from click.testing import Result
from typer.testing import CliRunner

from genmaster.cli.app import app
from tests.e2e import fake_provider


@dataclass
class Operator:
    """One disposable workspace and the commands an operator types in it."""

    root: Path
    port: int

    @property
    def workspace(self) -> Path:
        return self.root / "genmaster"

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def cli(self, *args: object, env: dict[str, str | None] | None = None) -> Result:
        return CliRunner().invoke(
            app,
            ["--workspace", str(self.workspace), "--no-input", *map(str, args)],
            env={"TEST_KEY": "dummy", "COLUMNS": "200", "TERM": "dumb", **(env or {})},
        )

    def ok(self, *args: object, env: dict[str, str | None] | None = None) -> Result:
        result = self.cli(*args, env=env)
        assert result.exit_code == 0, result.output
        return result

    def records(
        self, *args: object, env: dict[str, str | None] | None = None
    ) -> list[dict[str, Any]]:
        result = self.cli("--output", "jsonl", *args, env=env)
        return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]

    def data(self, *args: object, env: dict[str, str | None] | None = None) -> Any:
        """The final record's data; an error record is returned as it is."""
        return self.records(*args, env=env)[-1]["data"]

    def write(self, name: str, content: object) -> Path:
        path = self.root / name
        path.write_text(content if isinstance(content, str) else json.dumps(content))
        return path

    def project(self, name: str, rows: Sequence[Sequence[str]]) -> Path:
        source = self.root / f"{name}.csv"
        with source.open("w", newline="") as handle:
            csv.writer(handle).writerows(rows)
        self.ok("project", "create", name, "--data", source)
        return self.workspace / "projects" / name

    def recipe_options(self, *fields: str, schema: dict[str, Any] | None = None) -> list[object]:
        options: list[object] = ["--prompt-mode", "default"]
        options += ["--prompt-instructions", self.write("instructions.txt", "Summarise the row.")]
        for field in fields:
            options += ["--field", field]
        options += (
            ["--structured-output", "--schema", self.write("schema.json", schema)]
            if schema is not None
            else ["--no-structured-output"]
        )
        options += ["--api-format", "openai-chat", "--model", "stub", "--base-url", self.base_url]
        return [*options, "--api-key-env", "TEST_KEY", "--retry-count", "0"]

    def recipe(
        self,
        project: str,
        *fields: str,
        schema: dict[str, Any] | None = None,
        extra: Sequence[object] = (),
    ) -> Result:
        return self.cli(
            "recipe", "create", project, "summary",
            *self.recipe_options(*fields, schema=schema), *extra,
        )

    def preview(self, *command: object) -> str:
        """Save a preview and return its ID."""
        data = self.records(*command, "--dry-run")
        assert data[-1]["event"] == "result", data[-1]
        return next(item["data"]["plan_id"] for item in data if item["event"] == "plan")

    def run(self, project: str) -> Path:
        """Preview, apply and return the new run's folder."""
        plan_id = self.preview("run", "start", project)
        return Path(self.data("run", "apply", "--id", plan_id, "--yes")["run_path"])


@pytest.fixture
def operator(tmp_path: Path) -> Iterator[Operator]:
    fake_provider.reset()
    server = fake_provider.serve(0)
    try:
        yield Operator(tmp_path, server.server_address[1])
    finally:
        server.shutdown()
        server.server_close()
        fake_provider.reset()


@pytest.fixture
def finished_run(operator: Operator) -> Path:
    """A completed two-row run of project `demo`."""
    operator.project("demo", [["id", "title"], ["ROW-1", "Alpha"], ["ROW-2", "Beta"]])
    assert operator.recipe("demo", "id", "title").exit_code == 0
    return operator.run("demo")


@pytest.mark.parametrize("reason", ["", "  "])
def test_a_blank_skip_reason_is_refused_and_leaves_the_run_unchanged(
    operator: Operator, finished_run: Path, reason: str
) -> None:
    events = (finished_run / "events.jsonl").read_bytes()

    refused = operator.data("run", "skip", "demo", finished_run.name, "0002", "--reason", reason)

    assert refused["code"] == "invalid_request"
    assert "reason" in refused["message"]
    assert (finished_run / "events.jsonl").read_bytes() == events
    operator.ok("run", "status", "demo", finished_run.name)


def test_a_run_that_records_an_empty_skip_reason_still_opens(
    operator: Operator, finished_run: Path
) -> None:
    """GenMaster 0.2.0 wrote the empty reason before refusing it."""
    from genmaster.runs.storage import RunStorage

    RunStorage(finished_run).append("skipped", job_id="0002", data={"reason": ""})

    status = operator.data("run", "status", "demo", finished_run.name)
    assert status["summary"]["job_counts"] == {"completed": 1, "skipped": 1}
    operator.ok("run", "list", "demo")
    operator.ok("project", "show", "demo")
    operator.ok("run", "inspect", "demo", finished_run.name, "--job", "0002")
    operator.ok("run", "export", "demo", finished_run.name)
