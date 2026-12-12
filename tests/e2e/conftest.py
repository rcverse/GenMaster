"""Shared e2e fixtures."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest


@pytest.fixture(autouse=True, scope="session")
def genmaster_binary_matches_the_test_interpreter() -> None:
    """E2E walks drive the installed `genmaster` executable; refuse a stale one."""
    binary = shutil.which("genmaster")
    assert binary is not None, (
        "e2e tests drive the installed genmaster binary; run via `uv run pytest`"
    )
    binary_dir = Path(binary).parent
    python_dir = Path(sys.executable).parent
    same_environment = binary_dir == python_dir or binary_dir.resolve() == python_dir.resolve()
    assert same_environment, (
        f"genmaster resolves to {binary}, outside the test interpreter's environment "
        f"({sys.executable}); the walk would test a stale install"
    )
