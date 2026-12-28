"""The commands GenMaster suggests, written so that they work when pasted."""

from __future__ import annotations

import re
import shlex
from contextvars import ContextVar
from dataclasses import dataclass
from pathlib import Path

# The --workspace this command was given, which a suggested command has to repeat.
_GIVEN_WORKSPACE: ContextVar[Path | None] = ContextVar("genmaster_given_workspace", default=None)


@dataclass(frozen=True)
class GivenNames:
    """What the running command was told, for advice that knows no better."""

    project: str | None = None
    run: str | None = None
    recipe: str | None = None
    # The command was making this recipe, so no saved one can be named.
    unsaved_recipe: bool = False


_GIVEN_NAMES: ContextVar[GivenNames] = ContextVar("genmaster_given_names", default=GivenNames())


def set_given_names(names: GivenNames) -> None:
    _GIVEN_NAMES.set(names)


def given_names() -> GivenNames:
    return _GIVEN_NAMES.get()


def set_given_workspace(workspace: Path | None) -> None:
    _GIVEN_WORKSPACE.set(workspace)


def command(*words: object) -> str:
    """A GenMaster command line. A word in capitals, such as TEXT, is for the reader to fill in."""

    workspace = _GIVEN_WORKSPACE.get()
    given = [] if workspace is None else ["--workspace", str(workspace)]
    return shlex.join(["genmaster", *given, *map(str, words)])


def fill_commands(text: str, names: dict[str, str | None]) -> str:
    """Complete the `genmaster ...` commands quoted in a fixed text with the names known here."""

    def complete(quoted: re.Match[str]) -> str:
        words = [names.get(word) or word for word in quoted[1].split()]
        return f"`{command(*words)}`"

    return re.sub(r"`genmaster ([^`]+)`", complete, text)
