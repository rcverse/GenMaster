"""A terminal for tests: it answers what a real one answers, types keys, and shows its screen."""

from __future__ import annotations

import fcntl
import os
import re
import select
import signal
import struct
import subprocess
import sys
import termios
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path

ASKS_BACKGROUND = b"\x1b]11;?"
NIGHT, PAPER = b"\x1b]11;rgb:3030/3434/4646\x07", b"\x1b]11;rgb:ffff/ffff/ffff\x1b\\"
ATTRIBUTES = b"\x1b[?62;22c"

_CONTROL = re.compile(r"\x1b\[([0-9;?]*)([A-Za-z])|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)|\x1b.")


def screen(text: str, width: int) -> list[str]:
    """What stands on an endless screen after ``text``: moves, erasing and wrapping are played."""
    rows: list[list[str]] = [[]]
    row = column = at = 0

    def put(character: str) -> None:
        nonlocal row, column
        if column == width:
            row, column = row + 1, 0
        while len(rows) <= row:
            rows.append([])
        rows[row].extend(" " * (column + 1 - len(rows[row])))
        rows[row][column] = character
        column += 1

    while at < len(text):
        if text[at] == "\x1b" and (found := _CONTROL.match(text, at)):
            at = found.end()
            count = int(found[1]) if found[1] and found[1].isdigit() else 1
            if found[2] == "A":
                row = max(0, row - count)
            elif found[2] == "B":
                row += count
            elif found[2] == "C":
                column = min(width - 1, column + count)
            elif found[2] == "D":
                column = max(0, column - count)
            elif found[2] == "K" and row < len(rows):
                rows[row] = [] if found[1] == "2" else rows[row][:column]
            elif found[2] == "J":
                del rows[row + 1 :]
                if row < len(rows):
                    rows[row] = rows[row][:column]
            continue
        if text[at] == "\r":
            column = 0
        elif text[at] == "\n":
            row, column = row + 1, 0
        elif text[at] == "\b":
            column = max(0, column - 1)
        elif text[at] >= " ":
            put(text[at])
        at += 1
    lines = ["".join(line).rstrip() for line in rows]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def _as_a_shell_starts_it() -> None:
    fcntl.ioctl(0, termios.TIOCSCTTY, 0)
    # A suite started with a shell's `&` ignores Ctrl-C, and would hand that on.
    signal.signal(signal.SIGINT, signal.SIG_DFL)


@dataclass
class Terminal:
    """One program in a real pseudo-terminal of its own."""

    command: Sequence[str]
    width: int = 80
    height: int = 60
    background: bytes | None = NIGHT
    # Seconds between the question and its answer.
    answers_after: float = 0
    cwd: Path | None = None
    env: dict[str, str] = field(default_factory=dict)
    typed_ahead: bytes = b""
    # Typed at the moment the question about the background arrives, before its answer.
    typed_meanwhile: bytes = b""
    output: bytes = b""
    asked: int = 0
    status: int | None = None
    _answer_at: float | None = None
    _positions: int = 0

    def __enter__(self) -> Terminal:
        self._master, child = os.openpty()
        size = struct.pack("HHHH", self.height, self.width, 0, 0)
        fcntl.ioctl(child, termios.TIOCSWINSZ, size)
        if self.typed_ahead:
            os.write(self._master, self.typed_ahead)
        inherited = {
            name: value
            for name, value in os.environ.items()
            if name not in {"COLUMNS", "LINES", "NO_COLOR", "FORCE_COLOR"}
        }
        self.process = subprocess.Popen(
            self.command, stdin=child, stdout=child, stderr=child, cwd=self.cwd,
            start_new_session=True,
            preexec_fn=_as_a_shell_starts_it,
            env={**inherited, "TERM": "xterm-256color", "COLORTERM": "truecolor", **self.env},
        )
        os.close(child)
        return self

    def __exit__(self, *failure: object) -> None:
        if self.process.poll() is None:
            self.process.send_signal(signal.SIGKILL)
        self.process.wait()
        os.close(self._master)

    def press(self, keys: str | bytes) -> None:
        os.write(self._master, keys.encode() if isinstance(keys, str) else keys)

    def _read(self, wait: float) -> bool:
        if self._answer_at is not None and time.monotonic() >= self._answer_at:
            self._answer_at = None
            self.press((self.background or b"") + ATTRIBUTES)
        if not select.select([self._master], [], [], wait)[0]:
            return False
        try:
            piece = os.read(self._master, 65536)
        except OSError:  # Linux says so when the program has gone.
            return False
        self.output += piece
        # Prompts ask where the cursor is; the first column of the first line will do.
        for _ in range(self.output.count(b"\x1b[6n") - self._positions):
            self._positions += 1
            self.press(b"\x1b[1;1R")
        while self.output.count(ASKS_BACKGROUND) > self.asked:
            self.asked += 1
            self.press(self.typed_meanwhile)
            if self.background is not None:
                self._answer_at = time.monotonic() + self.answers_after
                if not self.answers_after:
                    self._read(0)
        return bool(piece)

    def until(self, ready: str | Callable[[], bool], timeout: float = 10) -> None:
        end = time.monotonic() + timeout
        met = ready if callable(ready) else lambda: ready in self.text
        while not met():
            assert time.monotonic() < end, f"never came: {ready!r}\n{self.text[-3000:]}"
            self._read(0.05)

    def finish(self, timeout: float = 10) -> list[str]:
        """Wait for the program to end, and return its screen."""
        end = time.monotonic() + timeout
        while self.process.poll() is None:
            assert time.monotonic() < end, f"did not end\n{self.text[-3000:]}"
            self._read(0.05)
        while self._read(0.05):
            pass
        self.status = self.process.returncode
        return self.lines

    @property
    def text(self) -> str:
        return self.output.decode("utf-8", errors="replace")

    @property
    def lines(self) -> list[str]:
        return screen(self.text, self.width)


def python(code: str) -> list[str]:
    return [sys.executable, "-c", code]
