"""The questions stand on the page's grid and use its colours, on a real terminal."""

from __future__ import annotations

import re
import time
from typing import Any

import pytest
from rich.cells import cell_len
from typer.main import get_command
from typer.testing import CliRunner

from genmaster.cli import colours, interaction
from genmaster.cli.app import app
from tests._terminal import NIGHT, PAPER, Terminal, python

ASKS = """
from genmaster.cli import colours, interaction as ask, page
from genmaster.cli.interaction import ChoiceItem as Item
colours._WAIT_SECONDS = 8
page.Page("Setup", "Three questions.").show()
page.answers_beside(len("Comes back"))
page.heading("Recipe")
structured = Item("s", "Structured output", "the columns in a JSON Schema file")
kinds = [Item("t", "Free text", "as the model writes it"), structured]
ask.select_one("What should come back?", kinds, step="1 of 3", fact="Comes back")
ask.input_text("Which model?", fact="Model", validate=lambda text: None if text else "Name one.")
ask.input_secret("What is your key for this service?", step="3 of 3", fact="Key")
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
def test_a_question_stands_apart_and_its_answer_becomes_a_fact(width: int) -> None:
    with Terminal(python(ASKS), width=width) as terminal:
        menu = _wait_and_press(terminal, "Structured output", "\x1b[B\r")
        _wait_and_press(terminal, "Which model?", "\r")
        refused = _wait_and_press(terminal, "⚠ Name one.", "a-model")
        _wait_and_press(terminal, "› a-model", "\r")
        key = _wait_and_press(terminal, "What is your key", "sk-hidden\r")
        _wait_and_press(terminal, "(y/N)", "y")
        lines = terminal.finish()

    # The question, its step and its keys, then the choices in two columns.
    assert menu[4:9] == [
        "◉ Recipe", "", "? What should come back?   1 of 3",
        "  ↑↓ to move, Enter to choose.", "",
    ]
    assert menu[9].startswith("› Free text") and menu[10].startswith("  Structured output")
    assert menu[9].index("as the") == menu[10].index("the columns")
    # Why an answer is refused stands with its question.
    asked = refused.index("? Which model?")
    assert refused[asked - 1 : asked + 5] == [
        "", "? Which model?", "  Enter to accept.", "⚠ Name one.", "", "›",
    ]
    assert "sk-hidden" not in terminal.text and any(line == "›" for line in key)
    # Nothing is left of a question but its answer, and the answers share one column.
    assert lines[4:8] == [
        "◉ Recipe", "✓ Comes back  Structured output", "✓ Model       a-model",
        "✓ Key         typed, and not shown",
    ]
    end = " ".join(" ".join(lines[8:]).split())
    assert end == "✓ Save this setup, with every answer that you gave to the questions above? Yes"


@pytest.mark.parametrize("width", [80, 50])
@pytest.mark.parametrize("kind", ["select", "checkbox", "fuzzy"])
def test_the_bar_has_no_hole_and_ends_inside_the_window(
    monkeypatch: pytest.MonkeyPatch, kind: str, width: int
) -> None:
    monkeypatch.setattr("genmaster.cli.page.width", lambda: width)
    long = "a name that is so long that it cannot stand in one line of a window at all, really"
    names = ["title", "这篇论文的摘要", long]
    choices = [interaction.ChoiceItem(name, name, f"about {name}") for name in names]
    prompt: Any = interaction._list(
        kind, "Which?", choices, step="", keys="Enter.", ticks=kind == "checkbox"
    )
    control = prompt.content_control
    starts, ends = set(), set()
    for row in control.choices:
        # A search marks the letters that it found.
        row = {**row, **({"indices": [0, 1]} if kind == "fuzzy" else {})}
        bar = control._get_hover_text(row)
        assert all("class:here" in style for style, text in bar if text), bar
        shown = "".join(text for _, text in bar)
        ends.add(cell_len(shown))
        assert shown.startswith("› ")
        assert ("[x] " in shown) == (kind == "checkbox")
        plain = control._get_normal_text(row)
        assert "".join(text for _, text in plain).split() == [*shown.replace("› ", "").split()]
        assert not any("class:here" in style for style, _ in plain)
        if (at := shown.find("about")) >= 0:
            starts.add(cell_len(shown[:at]))
    assert len(starts) == 1, "descriptions share one column"
    # The bar ends in one place: just beyond the widest choice, and before the window's edge.
    drawn = [control._get_normal_text(row) for row in control.choices]
    widest = max(cell_len("".join(text for _, text in row)) for row in drawn)
    [end] = ends
    assert widest <= end <= min(widest + 1, width - 1, 78)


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
        _wait_and_press(terminal, "Which model?", "\r")
        _wait_and_press(terminal, "⚠ Name one.", "m\r")
        _wait_and_press(terminal, "What is your key", "k\r")
        _wait_and_press(terminal, "(y/N)", "y")
        terminal.finish()

    whole = {";".join(str(int(pair[0][at : at + 2], 16)) for at in (1, 3, 5))
             for pair in vars(palette).values()} | {"238;119;0", "238;120;0"}
    near = {str(pair[1]) for pair in vars(palette).values()} | {"208"}
    used = set(re.findall(r"[34]8;2;(\d+;\d+;\d+)", terminal.text))
    used_near = set(re.findall(r"[34]8;5;(\d+)", terminal.text))
    others = re.sub(r"[34]8;(?:5;\d+|2;\d+;\d+;\d+)", "0", terminal.text)
    assert used <= whole and used_near <= near
    assert used if deep else used_near
    assert not re.search(r"\x1b\[(?:\d+;)*(?:3[0-7]|9[0-7]|2)m", others)


def test_no_color_reaches_the_questions() -> None:
    with Terminal(python(ASKS), env={"NO_COLOR": "1"}) as terminal:
        _wait_and_press(terminal, "a JSON Schema", "\r")
        _wait_and_press(terminal, "Which model?", "\r")
        _wait_and_press(terminal, "⚠ Name one.", "m\r")
        _wait_and_press(terminal, "What is your key", "k\r")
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


def test_the_bar_is_no_wider_than_a_short_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("genmaster.cli.page.width", lambda: 80)
    choices = [interaction.ChoiceItem("a", "A folder", "one row"), interaction.ChoiceItem("b", "B")]
    prompt: Any = interaction._list("select", "Which?", choices, step="", keys="Enter.")
    control = prompt.content_control
    for row in control.choices:
        bar = "".join(text for _, text in control._get_hover_text(row))
        assert cell_len(bar) == len("› A folder   one row "), repr(bar)


def test_a_search_reads_the_part_of_a_name_that_the_list_cuts(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr("genmaster.cli.page.width", lambda: 50)
    names = [f"same-prefix-{'a' * 60}-{end}.csv" for end in ("BLUETAIL", "REDTAIL")]
    choices = interaction._told_apart([interaction.ChoiceItem(name, name) for name in names])
    # Cut, they would look alike, so each stands whole above the question with its number.
    told = "".join(capsys.readouterr().out.split())
    assert all(f"{number}.{name}" in told for number, name in enumerate(names, start=1))
    prompt: Any = interaction._list("fuzzy", "Which?", choices, step="", keys="Enter.")
    rows = prompt.content_control.choices
    assert [row["name"].rsplit("-", 1)[1] for row in rows] == ["BLUETAIL.csv", "REDTAIL.csv"]
    shown = ["".join(text for _, text in prompt.content_control._get_normal_text(row))
             for row in rows]
    assert [line.strip()[:3] for line in shown] == ["1. ", "2. "]
    assert all(line.endswith("…") and cell_len(line) <= 50 for line in shown)


def test_a_low_window_keeps_the_reason_a_question_is_asked_again() -> None:
    """Fifteen lines, a list longer than the window, and a warning of several lines."""
    code = """
from genmaster.cli import interaction as ask, page
page.Page("Setup", "One question.").show()
answers = iter([False, True])
def check(given):
    if not next(answers):
        raise ValueError("The first words, " + "then more of the reason, " * 6 + "and the remedy.")
    return given
items = [ask.ChoiceItem(f"f{n}", f"file-{n}.json") for n in range(COUNT)]
ask.until_accepted(lambda: ask.select_one("Which file?", items, fact=""), check)
page.answer("File", "good.json")
"""
    for count in (9, 25):
        with Terminal(python(code.replace("COUNT", str(count))), width=50, height=15) as terminal:
            _wait_and_press(terminal, "Which file?", "\r")
            terminal.until("remedy.")
            terminal.until(lambda: terminal.text.count("file-1.json") >= 2)
            while terminal._read(0.2):
                pass
            window = terminal.lines[-15:]
            terminal.press("\r")
            left = terminal.finish()
        assert any("The first words" in line for line in window), window
        assert any("Which file?" in line for line in window)
        assert sum("file-" in line for line in window) >= 3
        # The refused choice never got a mark.
        assert [line for line in left if "✓" in line] == ["✓ File        good.json"]
