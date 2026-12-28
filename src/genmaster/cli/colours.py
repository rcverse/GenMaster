"""The terminal's colours: the brand's hues, light or dark enough for what they stand on.

The rules are in DESIGN.md, "The terminal". Each colour has one job. A terminal that does not say
what its background is, or that lacks 256 colours, keeps its own basic colours.
"""

from __future__ import annotations

import errno
import fcntl
import os
import re
import select
import termios
import time
import tty
from dataclasses import dataclass
from pathlib import Path

from rich.console import Console
from rich.theme import Theme

RGB = tuple[int, int, int]

DAIDAI = ("#ee7800", 208)


@dataclass(frozen=True)
class Palette:
    """One colour for each job, as 24-bit and as the number among 256 that is still readable."""

    choice: tuple[str, int]
    command: tuple[str, int]
    success: tuple[str, int]
    warning: tuple[str, int]
    failure: tuple[str, int]
    label: tuple[str, int]
    # The words on a bar, which is filled with the colour of choices.
    ink: tuple[str, int]


# Made for the grey of a dark theme behind a see-through window (#5e5f66): a terminal reports its
# theme's colour, and not what the eye sees.
DARK = Palette(
    choice=("#bedefe", 189),
    command=("#ace5db", 158),
    success=("#bbe5b3", 193),
    warning=("#f4d797", 222),
    failure=("#ffcecf", 224),
    label=("#d9dad3", 253),
    ink=("#264263", 23),
)
LIGHT = Palette(
    choice=("#264263", 24),
    command=("#40776e", 23),
    success=("#51764a", 22),
    warning=("#846a2b", 94),
    failure=("#853e44", 88),
    label=("#536b87", 60),
    ink=("#ffffff", 231),
)


def _theme(
    logo: str, choice: str, command: str, ok: str, warn: str, fail: str, label: str, here: str
) -> Theme:
    return Theme(
        {
            "gm.logo": f"bold {logo}".strip(),
            "gm.strong": "bold",
            "gm.heading": f"bold {choice}".strip(),
            "gm.choice": choice or "default",
            "gm.command": command,
            "gm.success": ok,
            "gm.warning": warn,
            "gm.error": f"bold {fail}",
            "gm.label": label or "default",
            # The bar: the title of the screen, and the choice that Enter takes.
            "gm.here": f"bold {here}",
        }
    )


def theme(palette: Palette, system: str) -> Theme:
    """The styles of ``palette`` for a terminal with 24-bit or with 256 colours."""

    def of(colour: tuple[str, int]) -> str:
        return colour[0] if system == "truecolor" else f"color({colour[1]})"

    return _theme(
        of(DAIDAI), of(palette.choice), of(palette.command), of(palette.success),
        of(palette.warning), of(palette.failure), of(palette.label),
        f"{of(palette.ink)} on {of(palette.choice)}",
    )


BASIC = _theme("", "bright_blue", "cyan", "green", "yellow", "red", "", "reverse")

# Relative luminance: the dark palette can be read up to the first, the light one from the second.
_DARK_UP_TO, _LIGHT_FROM = 0.18, 0.6


def theme_for(console: Console) -> Theme:
    """The colours for this terminal. It may ask the terminal, so call it once."""
    system = console.color_system
    if system not in {"truecolor", "256"} or (ground := background()) is None:
        return BASIC
    red, green, blue = (_linear(part / 255) for part in ground)
    luminance = 0.2126 * red + 0.7152 * green + 0.0722 * blue
    if luminance <= _DARK_UP_TO:
        return theme(DARK, system)
    return theme(LIGHT, system) if luminance >= _LIGHT_FROM else BASIC


def _linear(part: float) -> float:
    return part / 12.92 if part <= 0.04045 else ((part + 0.055) / 1.055) ** 2.4


# "What is your background?", then "what are you?". Every terminal answers the second, so its
# answer ends the wait on a terminal that does not know the first.
_QUESTION = b"\x1b]11;?\x07\x1b[c"
_ANSWER = re.compile(rb"\x1b\]11;[^\x07\x1b]*(?:\x07|\x1b\\)|\x1b\[\?[\d;]*c")
_ENDS_ANSWER = re.compile(rb"\x1b\[\?[\d;]*c")
_COLOUR = re.compile(rb"rgba?:([0-9a-f]{2})[0-9a-f]*/([0-9a-f]{2})[0-9a-f]*/([0-9a-f]{2})", re.I)
_WAIT_SECONDS = 0.3
# Before a question, a slow answer gets this much longer, so that it does not land in the reply.
_LATE_SECONDS = 3.0
_STDIN, _STDOUT = 0, 1
_answer_is_due = False


def background() -> RGB | None:
    """What the terminal says its background is, or None when it cannot or should not be asked.

    The answer arrives where the user's keys do. So nothing is asked while a key is waiting, and
    keys that arrive meanwhile are put back for whatever reads next.
    """
    if not (os.isatty(_STDIN) and os.isatty(_STDOUT)) or os.environ.get("TERM") in {None, "dumb"}:
        return None
    if not _keys_can_be_put_back():
        return None
    answer = _ANSWER.search(_exchange(_QUESTION, _WAIT_SECONDS))
    colour = _COLOUR.search(answer[0]) if answer else None
    if colour is None:
        return None
    return int(colour[1], 16), int(colour[2], 16), int(colour[3], 16)


def settle() -> None:
    """Take in an answer that is still on its way, before the user is asked something."""
    if _answer_is_due:
        _exchange(b"", _LATE_SECONDS)


def drop_early_keys() -> None:
    """Drop the keys that wait in the terminal, before a question they were not meant for."""
    while os.isatty(_STDIN):
        try:
            return termios.tcflush(_STDIN, termios.TCIFLUSH)
        except termios.error as error:
            # The system stops a background job here. Back in front, it tries again.
            if error.args[0] != errno.EINTR:
                raise


def without_answer(typed: str) -> str:
    """A line the user typed, without a reply of the terminal's that came even later."""
    return _ANSWER.sub(b"", typed.encode(errors="surrogateescape")).decode(errors="replace")


def _exchange(question: bytes, seconds: float) -> bytes:
    """Ask, wait for the end of the answer, and leave the settings and the user's keys as found."""
    global _answer_is_due
    received = b""
    try:
        # The system stops a background job that changes the terminal's settings.
        if os.tcgetpgrp(_STDIN) != os.getpgrp():
            return b""
        before = termios.tcgetattr(_STDIN)
    except (OSError, termios.error):
        return b""
    try:
        tty.setcbreak(_STDIN, termios.TCSANOW)
        if question:
            if _waiting(0):
                return b""
            _answer_is_due = True
            os.write(_STDOUT, question)
        end = time.monotonic() + seconds
        while _answer_is_due and _waiting(end - time.monotonic()):
            received += os.read(_STDIN, 1024)
            _answer_is_due = not _ENDS_ANSWER.search(received)
        if not question:
            _answer_is_due = False
    finally:
        try:
            _put_back(_ANSWER.sub(b"", received))
        finally:
            termios.tcsetattr(_STDIN, termios.TCSANOW, before)
    return received


def _put_back(keys: bytes) -> None:
    try:
        for key in keys:
            fcntl.ioctl(_STDIN, termios.TIOCSTI, bytes([key]))
    except OSError:
        # A sandbox can refuse it, and cannot be asked before. Keys pressed in that moment are
        # dropped, and the question they were meant for still waits for its answer.
        return


def _waiting(seconds: float) -> bool:
    return bool(select.select([_STDIN], [], [], max(0, seconds))[0])


def _keys_can_be_put_back() -> bool:
    """Newer Linux systems can forbid it, and then a key typed meanwhile would be lost."""
    allowed = Path("/proc/sys/dev/tty/legacy_tiocsti")
    return not allowed.exists() or allowed.read_text().strip() != "0"
