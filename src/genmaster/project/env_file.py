"""Line-preserving edits to a project's .env file.

Targeted line edits (not python-dotenv rewrites) keep the operator's other lines
and comments byte-identical. The key value is never logged by these helpers.
"""

from __future__ import annotations

import os
import re
from pathlib import Path


def write_project_env_key(env_path: Path, *, var_name: str, value: str) -> None:
    """Store ``var_name=value`` in the project .env as its only line for that variable.

    The reader takes the last line for a variable, so an older one must not follow.

    Creates the file with mode 0o600 when missing; an existing file's mode is
    left alone. Blank values are refused.
    """

    if not value.strip():
        raise ValueError(f"Refusing to write a blank value for {var_name}.")
    new_line = f"{var_name}={value.strip()}\n"

    if not env_path.exists():
        descriptor = os.open(env_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            handle.write(new_line)
        return

    lines = env_path.read_text(encoding="utf-8").splitlines(keepends=True)
    replaced = False
    output: list[str] = []
    for line in lines:
        if _is_var_line(line, var_name):
            if not replaced:
                output.append(("export " if line.split()[0] == "export" else "") + new_line)
            replaced = True
        else:
            output.append(line)
    if not replaced:
        if output and not output[-1].endswith("\n"):
            output[-1] += "\n"
        output.append(new_line)
    env_path.write_text("".join(output), encoding="utf-8")


def remove_project_env_key(env_path: Path, *, var_name: str) -> bool:
    """Remove every line that sets ``var_name`` from the project .env; never removes the file.

    Returns whether a line was removed.
    """

    if not env_path.exists():
        return False
    lines = env_path.read_text(encoding="utf-8").splitlines(keepends=True)
    kept = [line for line in lines if not _is_var_line(line, var_name)]
    if len(kept) == len(lines):
        return False
    env_path.write_text("".join(kept), encoding="utf-8")
    return True


def _is_var_line(line: str, var_name: str) -> bool:
    """Whether this line sets the variable, in any form the .env reader accepts."""
    return re.match(rf"\s*(?:export\s+)?'?{re.escape(var_name)}'?\s*=", line) is not None
