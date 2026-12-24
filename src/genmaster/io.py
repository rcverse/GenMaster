"""Canonical atomic JSON/YAML helpers for GenMaster."""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ruamel.yaml import YAML
from ruamel.yaml.error import YAMLError


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    """Write JSON content atomically."""

    _atomic_write_text(path, json.dumps(payload, indent=2, sort_keys=True))


def atomic_write_text(path: Path, payload: str) -> None:
    """Write text content atomically."""

    _atomic_write_text(path, payload)


def read_json_file(path: Path) -> dict[str, Any]:
    """Read JSON content from disk."""

    return json.loads(path.read_text())


def atomic_write_yaml(path: Path, payload: dict[str, Any]) -> None:
    """Write YAML content atomically."""

    yaml = YAML()
    yaml.default_flow_style = False
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        delete=False,
        suffix=".tmp",
    ) as handle:
        yaml.dump(payload, handle)
        temp_name = handle.name
    os.replace(temp_name, path)


def read_yaml_file(path: Path) -> dict[str, Any]:
    """Read YAML content from disk."""

    yaml = YAML(typ="safe")
    try:
        data = yaml.load(path.read_text(encoding="utf-8"))
    except UnicodeDecodeError as error:
        raise ValueError(f"{path} is not UTF-8 text. Save it as UTF-8.") from error
    except YAMLError as error:
        mark = getattr(error, "problem_mark", None)
        where = f" at line {mark.line + 1}" if mark is not None else ""
        problem = getattr(error, "problem", None) or str(error)
        raise ValueError(f"{path} is not valid YAML{where}: {problem}.") from error
    if data is None:
        return {}
    if not isinstance(data, dict):
        raise ValueError(f"{path} must hold named settings, one per line as name: value.")
    return dict(data)


def utc_now() -> str:
    """Return the current UTC time as an ISO string with microsecond precision."""

    return datetime.now(timezone.utc).isoformat(timespec="microseconds").replace("+00:00", "Z")


def utc_timestamp() -> str:
    """Return the current UTC time as a timestamp suitable for names."""

    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")


def _atomic_write_text(path: Path, payload: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        delete=False,
        suffix=".tmp",
        newline="",
    ) as handle:
        handle.write(payload)
        temp_name = handle.name
    os.replace(temp_name, path)
