"""Shared CLI test fixtures."""

from __future__ import annotations

import pytest


@pytest.fixture
def interactive_terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    """Simulate a real terminal for tests that drive guided (InquirerPy) flows.

    Guided surfaces refuse to prompt when stdin is not a TTY; CliRunner's
    stdin never is, so tests that intentionally exercise a wizard opt in here.
    """

    from genmaster.cli import interaction

    monkeypatch.setattr(interaction, "stdin_is_interactive", lambda: True)


@pytest.fixture
def any_file_will_do(monkeypatch: pytest.MonkeyPatch) -> None:
    """For a guided flow whose file questions are stubbed with names of files that are not there."""
    monkeypatch.setattr("genmaster.app.recipes.check_prompt_file", lambda path: None)
    monkeypatch.setattr("genmaster.app.recipes.check_schema_file", lambda path: None)
