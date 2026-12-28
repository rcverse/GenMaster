"""The terminal's colours are the brand's, can be read, and never cost the user a key."""

from __future__ import annotations

import re
import time
from io import StringIO

import pytest
from rich.color import Color
from rich.console import Console

from genmaster.cli import colours
from tests._terminal import ASKS_BACKGROUND, NIGHT, PAPER, Terminal, python

# The grey that a dark theme makes when the window is see-through, and two light papers.
DARK_GROUNDS, LIGHT_GROUNDS = ["#5e5f66", "#303446", "#000000"], ["#ffffff", "#fbf1c7"]


def _luminance(colour: str) -> float:
    """Relative luminance, from the WCAG 2.2 definition."""
    parts = [int(colour[at : at + 2], 16) / 255 for at in (1, 3, 5)]
    red, green, blue = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _contrast(one: str, other: str) -> float:
    dark, light = sorted((_luminance(one), _luminance(other)))
    return (light + 0.05) / (dark + 0.05)


def test_the_contrast_formula_agrees_with_known_values() -> None:
    assert _contrast("#000000", "#ffffff") == pytest.approx(21)
    assert _contrast("#767676", "#ffffff") == pytest.approx(4.54, abs=0.01)


@pytest.mark.parametrize("system", ["truecolor", "256"])
@pytest.mark.parametrize(
    ("palette", "grounds"),
    [(colours.DARK, DARK_GROUNDS), (colours.LIGHT, LIGHT_GROUNDS)],
    ids=["dark", "light"],
)
def test_every_coloured_word_can_be_read(
    palette: colours.Palette, grounds: list[str], system: str
) -> None:
    theme = colours.theme(palette, system)
    checked = 0
    for name, style in theme.styles.items():
        if not name.startswith("gm.") or style.color is None or name == "gm.logo":
            continue
        checked += 1
        seen = style.color.get_truecolor().hex
        # Words on a bar stand on its colour, whatever the window's is.
        own = [style.bgcolor.get_truecolor().hex] if style.bgcolor else grounds
        for ground in own:
            assert _contrast(seen, ground) >= 4.5, f"{name} {seen} on {ground}"
    assert checked >= 7


@pytest.mark.parametrize("system", ["truecolor", "256", None])
def test_no_text_is_dim_and_orange_is_the_logo_alone(system: str | None) -> None:
    for palette in (colours.DARK, colours.LIGHT):
        theme = colours.BASIC if system is None else colours.theme(palette, system)
        own = {name: style for name, style in theme.styles.items() if name.startswith("gm.")}
        assert not any(style.dim for style in own.values())
        orange = {name for name, style in own.items() if style.color in _oranges()}
        assert orange == (set() if system is None else {"gm.logo"})


def _oranges() -> list[Color]:
    return [Color.parse("#ee7800"), Color.parse("color(208)")]


@pytest.mark.parametrize(
    ("ground", "expected"),
    [("#303446", "dark"), ("#5e5f66", "dark"), ("#ffffff", "light"), ("#eff1f5", "light"),
     ("#999999", "basic"), (None, "basic")],
)
def test_the_background_chooses_the_palette(
    monkeypatch: pytest.MonkeyPatch, ground: str | None, expected: str
) -> None:
    rgb = ground and tuple(int(ground[at : at + 2], 16) for at in (1, 3, 5))
    monkeypatch.setattr(colours, "background", lambda: rgb)
    themes = {
        "dark": colours.theme(colours.DARK, "truecolor"),
        "light": colours.theme(colours.LIGHT, "truecolor"),
        "basic": colours.BASIC,
    }
    console = Console(file=StringIO(), force_terminal=True, color_system="truecolor")
    assert colours.theme_for(console).styles == themes[expected].styles


@pytest.mark.parametrize("system", [None, "standard"])
def test_a_terminal_without_the_brands_colours_is_never_asked(
    monkeypatch: pytest.MonkeyPatch, system: str | None
) -> None:
    monkeypatch.setattr(colours, "background", lambda: pytest.fail("asked"))
    console = Console(file=StringIO(), force_terminal=True, color_system=system)  # type: ignore[arg-type]
    assert colours.theme_for(console).styles == colours.BASIC.styles




def _keys_go_back() -> bool:
    """Some Linux systems forbid it, and so does the sandbox of some coding agents."""
    code = "import fcntl, termios; fcntl.ioctl(0, termios.TIOCSTI, b'x')"
    with Terminal(python(code)) as terminal:
        terminal.finish()
    return colours._keys_can_be_put_back() and terminal.status == 0


asks = pytest.mark.skipif(not _keys_go_back(), reason="no program may put keys back here")

# Long enough for a busy machine; the answer itself ends the wait.
PATIENT = """
from genmaster.cli import colours
from genmaster.cli.colours import background
colours._WAIT_SECONDS = 8
"""
ASK_THEN_READ = """
from genmaster.cli.colours import background
print("background", background(), flush=True)
print("read", repr(input()))
"""


@asks
@pytest.mark.parametrize(
    ("answer", "expected"), [(NIGHT, "(48, 52, 70)"), (PAPER, "(255, 255, 255)")]
)
def test_the_terminal_says_what_its_background_is(answer: bytes, expected: str) -> None:
    with Terminal(python(PATIENT + ASK_THEN_READ), background=answer) as terminal:
        terminal.until("background")
        terminal.press("hello\r")
        lines = terminal.finish()
    assert lines[0] == f"background {expected}"
    assert lines[-1] == "read 'hello'"
    # The answer's own bytes never stand on the screen.
    assert not re.search(r"rgb:|\?62", "\n".join(lines))


@asks
def test_a_silent_terminal_gets_its_own_colours_and_keeps_its_keys() -> None:
    with Terminal(python(ASK_THEN_READ), background=None, typed_meanwhile=b"yes\r") as terminal:
        lines = terminal.finish()
    assert terminal.asked == 1
    assert any(line.endswith("background None") for line in lines)
    assert lines[-1] == "read 'yes'"


@asks
def test_keys_typed_while_the_terminal_answers_go_to_the_next_question() -> None:
    keys = "caffè\r".encode()
    with Terminal(python(PATIENT + ASK_THEN_READ), typed_meanwhile=keys) as terminal:
        lines = terminal.finish()
    assert terminal.asked == 1
    assert any(line.endswith("background (48, 52, 70)") for line in lines)
    assert lines[-1] == "read 'caffè'"


@pytest.mark.parametrize("keys", [b"early\r", b"early"])
def test_keys_typed_ahead_stay_and_the_terminal_is_not_asked(keys: bytes) -> None:
    with Terminal(python(ASK_THEN_READ), typed_ahead=keys) as terminal:
        terminal.until("background")
        if not keys.endswith(b"\r"):
            terminal.press("\r")
        lines = terminal.finish()
    assert terminal.asked == 0
    assert lines[-1] == "read 'early'"


def test_a_job_in_the_background_is_not_stopped_by_the_question() -> None:
    # Only the foreground job may change a terminal's settings; the system stops any other.
    code = """
import os, sys
child = os.fork()
if child == 0:
    os.setpgid(0, 0)
    from genmaster.cli.colours import background
    print("background", background(), flush=True)
    os._exit(0)
_, status = os.waitpid(child, os.WUNTRACED)
print("stopped" if os.WIFSTOPPED(status) else "ended")
"""
    with Terminal(python(code)) as terminal:
        lines = terminal.finish()
    assert terminal.asked == 0
    assert lines[-1] == "ended"


# PENDIN is the system's own note to read waiting keys again; it clears at the next read.
SETTINGS = """
import termios
from genmaster.cli.colours import background
def settings():
    found = termios.tcgetattr(0)
    return [*found[:3], found[3] & ~termios.PENDIN, *found[4:]]
"""


@asks
def test_the_terminals_settings_are_as_they_were() -> None:
    code = PATIENT + SETTINGS + """
before = settings(); background(); print("same", before == settings())
"""
    with Terminal(python(code)) as terminal:
        assert terminal.finish()[-1] == "same True"
    assert terminal.asked == 1


def test_a_pipe_and_a_dumb_terminal_are_never_asked() -> None:
    code = "from genmaster.cli.colours import background; print('background', background())"
    for command, env in (
        (["/bin/sh", "-c", f'{python("")[0]} -c "{code}" | cat'], {}),
        (python(code), {"TERM": "dumb"}),
    ):
        with Terminal(command, env=env) as terminal:
            assert terminal.finish()[-1] == "background None"
        assert ASKS_BACKGROUND not in terminal.output


@asks
def test_ctrl_c_during_the_question_leaves_the_terminal_as_it_was() -> None:
    code = PATIENT + SETTINGS + """
before = settings()
try:
    background()
except KeyboardInterrupt:
    print("stopped", before == settings())
"""
    with Terminal(python(code), background=None, typed_meanwhile=b"\x03") as terminal:
        assert terminal.finish()[-1].endswith("stopped True")


def test_a_system_that_keeps_no_keys_is_not_asked() -> None:
    code = """
from genmaster.cli import colours
colours._keys_can_be_put_back = lambda: False
print("background", colours.background())
"""
    with Terminal(python(code)) as terminal:
        assert terminal.finish()[-1] == "background None"
    assert terminal.asked == 0


def test_where_keys_cannot_go_back_nothing_breaks_and_the_question_still_waits() -> None:
    refuse = """
import fcntl, termios
real = fcntl.ioctl
def ioctl(fd, request, *rest):
    if request == termios.TIOCSTI:
        raise PermissionError(1, "Operation not permitted")
    return real(fd, request, *rest)
colours.fcntl.ioctl = ioctl
# A sandbox refuses only when it is tried; a system that says so before is not asked at all.
colours._keys_can_be_put_back = lambda: True
"""
    code = PATIENT + refuse + SETTINGS + """
before = settings()
print("background", background()); print("same", before == settings(), flush=True)
print("read", repr(input()))
"""
    with Terminal(python(code), typed_meanwhile=b"n\r") as terminal:
        terminal.until("same")
        terminal.press("y\r")
        lines = terminal.finish()
    assert terminal.status == 0
    assert "background (48, 52, 70)" in terminal.text and "same True" in terminal.text
    assert lines[-1] == "read 'y'"


@asks
def test_an_answer_that_comes_late_does_not_land_in_a_question() -> None:
    code = """
from genmaster.cli import page
page.Page("Run", "One row.").show()
print("read", page.confirm("Send it?"))
"""
    with Terminal(python(code), answers_after=0.6) as terminal:
        terminal.until("(y/N)")
        terminal.until(lambda: terminal.asked == 1 and terminal._answer_at is None)
        time.sleep(0.1)  # The question stands, and a moment later it takes keys.
        terminal.press("y\r")
        lines = terminal.finish()
    assert lines[-1] == "read True"
    assert "invalid" not in terminal.text and not re.search(r"rgb:|\?62", "\n".join(lines))


@asks
def test_an_answer_later_than_the_wait_costs_the_user_nothing() -> None:
    code = """
from genmaster.cli import colours, page
colours._WAIT_SECONDS = colours._LATE_SECONDS = 0.1
page.Page("Run", "One row.").show()
print("read", page.confirm("Send it?"))
"""
    with Terminal(python(code), answers_after=1.0) as terminal:
        terminal.until("(y/N)")
        terminal.until(lambda: terminal.asked == 1 and terminal._answer_at is None)
        time.sleep(0.1)  # The question stands, and a moment later it takes keys.
        terminal.press("n\r")
        lines = terminal.finish()
    assert lines[-1] == "read False"
    assert terminal.text.count("(y/N)") == 1 and "invalid" not in terminal.text
