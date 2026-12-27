"""The questions stand on the page's grid and use its colours, on a real terminal."""

from __future__ import annotations

import re
import time
from typing import Any

import pytest
from typer.main import get_command
from typer.testing import CliRunner

from genmaster.cli import colours
from genmaster.cli.app import app
from tests._terminal import NIGHT, PAPER, Terminal, python

ASKS = """
from genmaster.cli import colours, interaction as ask, page
from genmaster.cli.interaction import ChoiceItem as Item
colours._WAIT_SECONDS = 8
page.Page("Setup", "Two questions.").show()
structured = Item("s", "Structured output", "the columns in a JSON Schema file")
kinds = [Item("t", "Free text"), structured]
ask.select_one("What should come back from the model?", kinds)
ask.input_secret("Your key for this service (hidden; Enter alone to add it later)")
ask.confirm("Save this setup, with every answer that you gave to the questions above?")
"""


def _wait_and_press(terminal: Terminal, words: str, keys: str) -> list[str]:
    terminal.until(lambda: words in " ".join(" ".join(terminal.lines).split()))
    time.sleep(0.1)
    terminal._read(0.1)
    shown = terminal.lines
    terminal.press(keys)
    return shown


@pytest.mark.parametrize("width", [80, 50])
def test_a_question_its_choices_and_its_answer_keep_the_grid(width: int) -> None:
    with Terminal(python(ASKS), width=width) as terminal:
        menu = _wait_and_press(terminal, "Structured output", "\x1b[B\r")
        _wait_and_press(terminal, "Your key", "sk-hidden\r")
        _wait_and_press(terminal, "(y/N)", "y")
        lines = terminal.finish()

    assert menu[2] == "", "one blank line opens the first question"
    assert [line for line in menu if line.startswith("  › ")] == ["  › Free text"]
    assert any(line.startswith("    Structured output   the columns") for line in menu)
    assert "sk-hidden" not in terminal.text
    assert any(line.endswith(" *********") for line in lines), "a key's stars stand together"
    # What follows a question stands under it, and no line is broken inside a word.
    questions = lines[3:]
    assert all(line.startswith(("? ", "  ")) for line in questions), questions
    words = " ".join(" ".join(questions).split())
    assert "from the model? Structured output ?" in words
    assert words.endswith("the questions above? Yes")
    assert "" not in questions


@pytest.mark.parametrize(
    ("background", "palette"),
    [(NIGHT, colours.DARK), (PAPER, colours.LIGHT)],
    ids=["dark", "light"],
)
@pytest.mark.parametrize("deep", ["truecolor", ""], ids=["24-bit", "256"])
def test_the_questions_use_no_colour_outside_the_palette(
    background: bytes, palette: colours.Palette, deep: str
) -> None:
    if not colours._keys_can_be_put_back():
        pytest.skip("this system lets no program put keys back, so its own colours are used")
    with Terminal(python(ASKS), background=background, env={"COLORTERM": deep}) as terminal:
        _wait_and_press(terminal, "a JSON Schema", "\r")
        _wait_and_press(terminal, "Your key", "k\r")
        _wait_and_press(terminal, "(y/N)", "y")
        terminal.finish()

    whole = {";".join(str(int(pair[0][at : at + 2], 16)) for at in (1, 3, 5))
             for pair in vars(palette).values()} | {"238;119;0", "238;120;0"}
    near = {str(pair[1]) for pair in vars(palette).values()} | {"208"}
    used = set(re.findall(r"38;2;(\d+;\d+;\d+)", terminal.text))
    used_near = set(re.findall(r"38;5;(\d+)", terminal.text))
    assert used <= whole and used_near <= near
    assert used if deep else used_near
    assert not re.search(r"\x1b\[(?:\d+;)*(?:3[0-7]|9[0-7]|2)m", terminal.text)


def test_no_color_reaches_the_questions() -> None:
    with Terminal(python(ASKS), env={"NO_COLOR": "1"}) as terminal:
        _wait_and_press(terminal, "a JSON Schema", "\r")
        _wait_and_press(terminal, "Your key", "k\r")
        _wait_and_press(terminal, "(y/N)", "y")
        terminal.finish()
    assert terminal.asked == 0
    assert not re.search(r"\x1b\[[\d;]*(?:38|3[0-7]|9[0-7])[;m]", terminal.text)


@pytest.mark.parametrize("width", [80, 50])
@pytest.mark.parametrize("name", ["", "project", "recipe", "run", "sample", "sample-set"])
def test_command_lists_say_whole_sentences(name: str, width: int) -> None:
    group = [name] if name else []
    shown = CliRunner().invoke(app, [*group, "--help"], terminal_width=width).output
    listed = shown.split("Commands:\n", 1)[1]
    assert "..." not in listed and "…" not in listed
    assert max(map(len, listed.splitlines())) <= width
    words = " ".join(listed.split())
    command: Any = get_command(app)
    commands = command.commands[name].commands if name else command.commands
    for child_name, child in commands.items():
        first = " ".join(child.help.split("\n\n")[0].split()).partition(". ")[0].rstrip(".")
        assert f"{child_name} {first}" in words
