"""Shared test fixtures."""

from __future__ import annotations

import os

import pytest

# Rich fixes a console's width to COLUMNS when the console is made, which is when a test module
# imports GenMaster. A width the runner exports would then beat the width a test asks for.
os.environ.pop("COLUMNS", None)

# Provider keys a developer's shell may export. The default suite must not read them.
_REAL_KEY_VARIABLES = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY")


@pytest.fixture(autouse=True)
def _no_real_provider_keys(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove real provider keys so every test names the dummy key it needs.

    The opt-in live Gemini smoke test is the one exception: it reads the real key itself.
    Loopback traffic bypasses any proxy the shell exports, so tests that reach a stub
    directly work behind one; test_loopback_proxy.py pins GenMaster's own bypass.
    """
    if request.node.path.name == "test_live_gemini.py":
        return
    for name in _REAL_KEY_VARIABLES:
        monkeypatch.delenv(name, raising=False)
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.setenv(name, "127.0.0.1,localhost,::1")


@pytest.fixture
def skip_retry_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip real retry-backoff sleeps while keeping the stop drain check."""
    from genmaster.runs import execute

    monkeypatch.setattr(execute, "_wait_before_call", lambda stop, delay=0: not stop.draining)


@pytest.fixture(autouse=True)
def nothing_given_on_the_command_line() -> None:
    """One process runs one command; here many share it, and each sets what it was given."""
    from genmaster.cli import page
    from genmaster.suggest import GivenNames, set_given_names, set_given_workspace

    set_given_workspace(None)
    set_given_names(GivenNames())
    page.start()
