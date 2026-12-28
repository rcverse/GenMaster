"""A key pressed before a question about paying or deleting is on the screen does not answer it."""

from __future__ import annotations

import sys
import time
from pathlib import Path

import pytest

from tests._terminal import Terminal, python
from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator

COMMANDS = {
    "send": ["run", "start", "demo"],
    "send a saved preview": ["run", "apply", "--id"],
    "delete": ["project", "remove", "demo"],
}


@pytest.fixture
def project(operator: Operator) -> Path:
    folder = operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    return folder


def _terminal(operator: Operator, *command: str, **options) -> Terminal:
    program = [sys.executable, "-c", "from genmaster.cli.app import app; app()"]
    return Terminal([*program, "--workspace", str(operator.workspace), *command],
                    env={"TEST_KEY": "dummy"}, height=100, **options)


def _nothing_happened(terminal: Terminal, project: Path) -> None:
    """The question still waits: a moment later it has no answer, and nothing was done."""
    end = time.monotonic() + 0.7
    while time.monotonic() < end:
        terminal._read(0.05)
    assert terminal.process.poll() is None, terminal.text[-2000:]
    assert not fake_provider.HEADERS and project.exists()


@pytest.mark.parametrize("typed", ["typed_ahead", "typed_meanwhile"])
@pytest.mark.parametrize("command", COMMANDS)
def test_an_early_yes_sends_and_deletes_nothing(
    operator: Operator, project: Path, command: str, typed: str
) -> None:
    arguments = list(COMMANDS[command])
    if arguments[-1] == "--id":
        arguments.append(operator.preview("run", "start", "demo"))

    with _terminal(operator, *arguments, **{typed: b"y\r"}) as terminal:
        terminal.until("(y/N)")
        _nothing_happened(terminal, project)
        terminal.press("y\r")
        terminal.finish(20)

    assert terminal.status == 0
    assert len(fake_provider.HEADERS) == (0 if command == "delete" else 2)
    assert project.exists() == (command != "delete")


def test_an_early_yes_in_run_resolve_sends_nothing(operator: Operator, project: Path) -> None:
    fake_provider.SCRIPT["ROW-1"] = {"kind": "http_error", "status": 400}
    run = operator.run("demo")
    fake_provider.reset()

    with _terminal(operator, "run", "resolve", "demo", run.name) as terminal:
        terminal.until("What do you want to do?")
        terminal.press("\r")
        terminal.until("which job?")
        terminal.press("\r")
        terminal.until("What should happen to job")
        # Up from "Leave unresolved" to "Resume job", Enter, and the yes in the same burst.
        terminal.press("\x1b[A" * 2 + "\ry\r")
        terminal.until("may already have cost money")
        _nothing_happened(terminal, project)
        terminal.press("y\r")
        terminal.until("2 of 2 rows can be exported")
        # Nor do the early keys come back later, as the answer to the next menu.
        end = time.monotonic() + 0.7
        while time.monotonic() < end:
            terminal._read(0.05)
        assert "Export every row?" not in terminal.text

    assert len(fake_provider.HEADERS) == 1


def test_an_early_yes_removes_no_key(operator: Operator, project: Path) -> None:
    keys = project / ".env"
    keys.write_text("TEST_KEY=saved\n")

    with _terminal(operator, "project", "configure", "demo") as terminal:
        terminal.until("Which settings do you want to change?")
        terminal.press("\x1b[B" * 3 + "\r")
        terminal.until("What do you want to do with the key?")
        terminal.press("\x1b[B\ry")
        terminal.until("Apply API key change?")
        _nothing_happened(terminal, project)
        assert "TEST_KEY" in keys.read_text()
        terminal.press("y\r")
        terminal.finish()

    assert "TEST_KEY" not in keys.read_text()


def test_enter_alone_still_means_no(operator: Operator, project: Path) -> None:
    with _terminal(operator, "run", "start", "demo", typed_ahead=b"y\r") as terminal:
        terminal.until("(y/N)")
        _nothing_happened(terminal, project)
        terminal.press("\r")
        terminal.finish()

    assert not fake_provider.HEADERS


ASKS = """
from genmaster.cli import colours, page
page.Page("Run", "2 rows would be sent.").show()
"""


def test_the_question_is_on_the_screen_before_the_early_keys_go() -> None:
    code = """
drop = colours.drop_early_keys
def watched():
    print("<drops>", end="", flush=True)
    drop()
    print("<ready>", end="", flush=True)
colours.drop_early_keys = watched
print("agreed", page.confirm("Send them?"))
"""
    with Terminal(python(ASKS + code)) as terminal:
        terminal.until("<ready>")
        terminal.press("maybe\r")
        # An answer that is neither asks again, by the same rule.
        terminal.until(lambda: terminal.text.count("<ready>") == 2)
        terminal.press("y\r")
        terminal.finish()

    assert terminal.text.count("(y/N)<drops>") == 2
    assert "agreed True" in terminal.text


def test_a_question_asked_in_the_background_waits_for_the_foreground() -> None:
    code = """
import os, signal
child = os.fork()
if child == 0:
    os.setpgid(0, 0)
    print("agreed", page.confirm("Send them?"), flush=True)
    os._exit(0)
_, status = os.waitpid(child, os.WUNTRACED)
print("stopped", os.WIFSTOPPED(status), flush=True)
signal.signal(signal.SIGTTOU, signal.SIG_IGN)
os.tcsetpgrp(0, child)
os.kill(-child, signal.SIGCONT)
_, status = os.waitpid(child, 0)
print("exit", os.waitstatus_to_exitcode(status))
"""
    with Terminal(python(ASKS + code)) as terminal:
        terminal.until("stopped True")
        time.sleep(0.3)
        terminal.press("y\r")
        lines = terminal.finish()

    assert "agreed True" in terminal.text and lines[-1] == "exit 0"
