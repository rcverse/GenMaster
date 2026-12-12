"""Per-invocation CLI policy resolved after Typer parsing."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path

from genmaster.app import projects


class OutputFormat(str, Enum):
    HUMAN = "human"
    JSONL = "jsonl"


@dataclass(frozen=True)
class InvocationContext:
    workspace_root: Path
    output: OutputFormat
    no_input: bool

    @classmethod
    def build(
        cls,
        *,
        cwd: Path,
        workspace: Path | None,
        output: OutputFormat,
        no_input: bool,
    ) -> InvocationContext:
        return cls(
            workspace_root=projects.resolve_workspace(cwd, workspace),
            output=output,
            no_input=no_input or output is OutputFormat.JSONL,
        )

    @property
    def is_human(self) -> bool:
        return self.output is OutputFormat.HUMAN
