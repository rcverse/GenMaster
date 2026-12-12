"""Shared test fixtures."""

from __future__ import annotations

import pytest

# Provider keys a developer's shell may export. The default suite must not read them.
_REAL_KEY_VARIABLES = ("GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY")


@pytest.fixture(autouse=True)
def _no_real_provider_keys(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Remove real provider keys so every test names the dummy key it needs.

    The opt-in live Gemini smoke test is the one exception: it reads the real key itself.
    """
    if request.node.path.name == "test_live_gemini.py":
        return
    for name in _REAL_KEY_VARIABLES:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def skip_retry_backoff(monkeypatch: pytest.MonkeyPatch) -> None:
    """Skip real retry-backoff sleeps while keeping the stop drain check."""
    from genmaster.runs import execute

    monkeypatch.setattr(execute, "_wait_before_call", lambda stop, delay=0: not stop.draining)
