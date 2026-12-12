"""Canonical Loguru setup for GenMaster project and run workflows."""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from loguru import logger

from genmaster.project.models import LoggingConfig, ProjectConfig
from genmaster.project.paths import read_yaml_file
from genmaster.runs.storage import RunPaths

_console_logging_enabled = True


def configure_logging(root: Path | None = None) -> None:
    """Configure concise console logging and optional run file logging."""

    logging_config = _load_logging_config(root)
    logger.remove()
    logger.configure(extra={"run": "-", "job": "-", "attempt": "-"})
    if _console_logging_enabled:
        logger.add(
            sys.stderr,
            level=logging_config.console_level,
            format=(
                "{time:YYYY-MM-DD HH:mm:ss} | {level} | "
                "run={extra[run]} job={extra[job]} attempt={extra[attempt]} | {message}"
            ),
        )

    if root is None or not (RunPaths.for_root(root).manifest_file).exists():
        return

    log_path = root / logging_config.file_path
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger.add(
        log_path,
        level=logging_config.file_level,
        format=(
            "{time:YYYY-MM-DD HH:mm:ss} | {level} | {name}:{function}:{line} | "
            "run={extra[run]} job={extra[job]} attempt={extra[attempt]} | {message}"
        ),
    )


def bind_logger(
    *,
    run: str | None = None,
    job: str | None = None,
    attempt: str | None = None,
):
    """Return a logger bound to GenMaster run context values."""

    return logger.bind(run=run or "-", job=job or "-", attempt=attempt or "-")


@contextmanager
def console_logging(enabled: bool) -> Iterator[None]:
    """Temporarily control whether configure_logging attaches a stderr sink."""

    global _console_logging_enabled
    previous = _console_logging_enabled
    _console_logging_enabled = enabled
    try:
        yield
    finally:
        _console_logging_enabled = previous


def _load_logging_config(root: Path | None) -> LoggingConfig:
    if root is None:
        return LoggingConfig()

    project_root = root
    if (RunPaths.for_root(root).manifest_file).exists():
        project_root = root.parents[1]

    project_file = project_root / "project.yaml"
    if not project_file.exists():
        return LoggingConfig()

    payload = read_yaml_file(project_file)
    config = ProjectConfig.model_validate(payload)
    return config.logging
