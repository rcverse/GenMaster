"""A disposable workspace driven through the real CLI, for tests that read like a session."""

from __future__ import annotations

import csv
import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from typer.testing import CliRunner, Result

from genmaster.cli.app import app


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
