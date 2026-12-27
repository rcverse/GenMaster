"""Shared e2e fixtures."""

from __future__ import annotations

import shutil
import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from threading import Timer

import pytest
from prompt_toolkit.application import create_app_session
from prompt_toolkit.input import create_pipe_input
from prompt_toolkit.output import DummyOutput
from typer.testing import CliRunner, Result

from genmaster.cli import interaction
from genmaster.cli.app import app
from tests.e2e import fake_gemini, fake_provider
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


@pytest.fixture
def batch_run(operator: Operator) -> Iterator[Path]:
    """A run of project `demo` whose Gemini batch is with the (stand-in) provider."""
    fake_gemini.reset()
    fake_gemini.BATCH_STATES[:] = ["JOB_STATE_RUNNING"] * 50
    server = fake_gemini.serve(0)
    try:
        operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
        address = f"http://127.0.0.1:{server.server_address[1]}"
        gemini = ["--api-format", "gemini", "--base-url", address]
        assert operator.recipe("demo", "title", extra=gemini).exit_code == 0
        plan_id = operator.preview("run", "start", "demo", "--batch")
        applied = operator.data("run", "apply", "--id", plan_id, "--yes")
        assert applied["batch"]["state"] == "submitted"
        yield Path(applied["run_path"])
    finally:
        server.shutdown()
        server.server_close()
        fake_gemini.reset()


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
                # A prompt that refuses its answer would wait for ever; Ctrl-C ends it.
                give_up = Timer(5, keyboard.send_text, ["\x03"])
                give_up.start()
                try:
                    return execute(prompt)
                finally:
                    give_up.cancel()

            monkeypatch.setattr(interaction, "_execute_prompt", typed)
            return CliRunner().invoke(
                app,
                ["--workspace", str(operator.workspace), *command],
                env={"COLUMNS": "200", "TERM": "dumb"},
            )

    return run
