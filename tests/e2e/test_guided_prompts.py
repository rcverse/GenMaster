"""Guided commands with real prompts, answered through a pipe instead of a keyboard."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from typer.testing import CliRunner, Result

from genmaster.cli import interaction
from genmaster.cli.app import app
from tests.e2e.operator_cli import Operator

ENTER, DOWN, SPACE, BACKSPACE = "\r", "\x1b[B", " ", "\x7f"


@pytest.fixture
def answer(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> Callable[..., Result]:
    monkeypatch.setattr("genmaster.cli.interaction.stdin_is_interactive", lambda: True)

    execute = interaction._execute_prompt

    def run(keys: list[str], *command: str) -> Result:
        """Type one entry of ``keys`` at each prompt; a prompt too many fails the test."""
        waiting = iter(keys)
        with create_pipe_input() as keyboard, create_app_session(keyboard, DummyOutput()):

            def typed(prompt: object) -> object:
                keyboard.send_text(next(waiting))
                return execute(prompt)

            monkeypatch.setattr(interaction, "_execute_prompt", typed)
            return CliRunner().invoke(
                app,
                ["--workspace", str(operator.workspace), *command],
                env={"COLUMNS": "200", "TERM": "dumb"},
            )

    return run


def test_configure_starts_with_nothing_ticked(
    operator: Operator, answer: Callable[..., Result]
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])

    result = answer([ENTER], "project", "configure", "demo", "--section", "logging")

    assert result.exit_code == 0, result.output
    assert "nothing changed" in result.output


def test_configure_defaults_works_before_any_recipe_exists(
    operator: Operator, answer: Callable[..., Result]
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])

    # Tick the default recipe, keep what it is, save.
    keys = [SPACE + ENTER, ENTER, ENTER]
    result = answer(keys, "project", "configure", "demo", "--section", "defaults")

    assert result.exit_code == 0, result.output
    assert "choices cannot be empty" not in result.output
    view = operator.data("project", "show", "demo")
    assert view["config"]["project"]["default_recipe"] is None


def test_setup_asks_again_for_a_blank_project_name(
    operator: Operator, answer: Callable[..., Result]
) -> None:
    # Enter alone, then a name, the last source type (an empty source), and no recipe.
    keys = [ENTER + "demo" + ENTER, DOWN * 3 + ENTER, "n"]
    result = answer(keys, "setup")

    assert result.exit_code == 0, result.output
    assert [item["project_name"] for item in operator.data("project", "list")] == ["demo"]


def test_configuring_generation_offers_the_waiting_time(
    operator: Operator, answer: Callable[..., Result]
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0

    # The generation section, its last setting, 900 in place of 120, save.
    keys = [DOWN * 2 + ENTER, DOWN * 8 + SPACE + ENTER, BACKSPACE * 3 + "900" + ENTER, "y"]
    result = answer(keys, "recipe", "configure", "demo", "summary")

    assert result.exit_code == 0, result.output
    assert "Seconds to wait for each response" in result.output
    saved = operator.data("recipe", "show", "demo", "summary")
    assert saved["config"]["generation"]["timeout_seconds"] == 900
