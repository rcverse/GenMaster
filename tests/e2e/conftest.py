"""Shared e2e fixtures."""

from __future__ import annotations

import shutil
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator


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
