"""The page object keeps every screen to one layout: DESIGN.md, "The terminal"."""

from __future__ import annotations

import re
from collections.abc import Callable
from io import StringIO
from pathlib import Path

import pytest
from rich.console import Console

from genmaster.cli import colours, page
from genmaster.cli.page import NextStep, Page, Passage, counts

Capture = Callable[[int], StringIO]


@pytest.fixture
def capture(monkeypatch: pytest.MonkeyPatch) -> Capture:
    def at(width: int) -> StringIO:
        stream = StringIO()
        console = Console(file=stream, width=width, color_system=None, theme=colours.BASIC)
        monkeypatch.setattr(page, "_console", console)
        return stream

    return at


def _preview() -> Page:
    return (
        Page("Run preview", "4 of 12 rows would be sent to Gemini. Nothing has been sent.")
        .facts("Run", [("Name", "v2-1 (new)"), ("Settings", "5 at a time")])
        .facts("Model", [("To", "gemini · flash")])
        .facts("Data", [("Rows", "the first 4 of 12, from source.csv")])
        .facts("Recipe", [("Response", "free text")], name="v2")
        .next([NextStep("Spending requires approval.", "genmaster run apply --id 1")],
              title="Send exactly this")
    )


def test_a_page_reads_title_sentence_facts_in_order_then_what_to_do(capture: Capture) -> None:
    stream = capture(80)
    _preview().show()
    assert stream.getvalue() == """\
❯ GenMaster.  ▶ Run preview

  4 of 12 rows would be sent to Gemini. Nothing has been sent.

▤ Data
  Rows        the first 4 of 12, from source.csv

◉ Recipe · v2
  Response    free text

⇄ Model
  To          gemini · flash

▶ Run
  Name        v2-1 (new)
  Settings    5 at a time

→ Send exactly this
  Spending requires approval.
    genmaster run apply --id 1
"""


def test_a_later_part_joins_the_page_without_a_title(capture: Capture) -> None:
    stream = capture(80)
    Page("Run preview", "Nothing has been sent.").show()
    Page("Run result", "4 rows have a response.", "success").show()
    assert stream.getvalue() == (
        "❯ GenMaster.  ▶ Run preview\n\n  Nothing has been sent.\n\n✓ 4 rows have a response.\n"
    )
    page.start()
    capture(80)
    assert not page._titled


def test_up_to_four_facts_stand_without_headings(capture: Capture) -> None:
    stream = capture(80)
    Page("Workspace", "It holds 2 projects.").facts("Files", [("Folder", Path("/w"))]).facts(
        "Data", [("Projects", 2)]
    ).show()
    assert stream.getvalue().splitlines()[3:] == ["", "  Projects    2", "  Folder      /w"]


def test_paths_under_files_stand_whole_and_from_the_home_folder(
    capture: Capture, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("HOME", "/Users/ana")
    long = Path("/Users/ana/review/genmaster/projects/review/runs/v2-production-20261227-103044")
    stream = capture(50)
    Page("Result", "Done.").facts(
        "Run", [("Rows", 1), ("State", "complete"), ("Name", "v2"), ("Mode", "sync")]
    ).facts("Files", [("Folder", long), ("Log", long / "run.log")]).show()
    lines = stream.getvalue().splitlines()
    shown = "  ~/review/genmaster/projects/review/runs/v2-production-20261227-103044"
    assert lines[-3:] == ["▣ Files", shown, f"{shown}/run.log"]
    assert lines.count("") == 3


def test_a_path_too_long_for_its_column_goes_whole_on_the_next_line(capture: Capture) -> None:
    stream = capture(50)
    long = "/work/genmaster/projects/review/exports/v2-production.xlsx"
    Page("Export", "Done.").facts("Files", [("File", Path(long))]).show()
    assert stream.getvalue().splitlines()[-2:] == ["  File", f"    {long}"]


@pytest.mark.parametrize("width", [80, 50])
def test_a_path_inside_a_sentence_is_never_broken(capture: Capture, width: int) -> None:
    root = Path("/work/Mobile Documents/a review of many papers/genmaster")
    page.keep_whole(root)
    stream = capture(width)
    Page("Error", f"Project 'x' does not exist in workspace {root}.", "error").show()
    assert f"{root}." in stream.getvalue()


def test_values_wrap_under_themselves_in_one_column(capture: Capture) -> None:
    stream = capture(50)
    Page("Recipe", "One.").facts(
        "Data", [("Sends", "columns title, abstract, journal, year of the paper")]
    ).facts("Model", [("Wait for each response", "120 s"), ("Key", "K")]).show()
    assert stream.getvalue().splitlines()[4:] == [
        "  Sends                   columns title, abstract,",
        "                          journal, year of the",
        "                          paper",
        "  Wait for each response  120 s",
        "  Key                     K",
    ]


def test_a_label_too_long_for_the_column_does_not_move_it(capture: Capture) -> None:
    stream = capture(50)
    question = "How often did you drink coffee in the last seven days?"
    Page("Responses", "2.").facts("Data", [(question, "daily 2"), ("sex", "f 1")]).show()
    lines = stream.getvalue().splitlines()
    assert lines[-1] == "  sex         f 1"
    assert lines[-2] == "              daily 2"
    assert max(map(len, lines)) <= 50


def test_settings_that_are_not_set_take_one_line(capture: Capture) -> None:
    stream = capture(80)
    Page("Recipe", "v2.").facts(
        "Recipe", [("Prompt", "p.txt"), ("User suffix", None), ("Schema", "")]
    ).facts("Model", [("Base URL", None), ("Thinking level", None)]).show()
    assert stream.getvalue().splitlines()[3:] == [
        "",
        "  Prompt      p.txt",
        "",
        "  Not set     user suffix, schema, base URL, thinking level",
    ]


def test_counts_have_marks_and_a_count_is_never_split(capture: Capture) -> None:
    rows = {"pending": 8, "completed": 2, "failed_request": 2}
    stream = capture(80)
    Page("Run result", "x").facts("Run", [("Rows", counts(rows))]).show()
    assert "  Rows        ✓ completed 2   ✗ failed_request 2   ○ pending 8\n" in stream.getvalue()
    page.start()
    narrow = capture(40)
    Page("Run result", "x").facts("Run", [("Rows", counts(rows))]).show()
    assert narrow.getvalue().splitlines()[-3:] == [
        "  Rows        ✓ completed 2",
        "              ✗ failed_request 2",
        "              ○ pending 8",
    ]


def test_a_command_in_a_message_gets_a_line_of_its_own(capture: Capture) -> None:
    stream = capture(50)
    long = "genmaster recipe update review v2 --api-format openai-chat --model a-model-name"
    Page("Error", "Refused.", "error").next([f"Change it with `{long}`. Then start a run."]).show()
    assert stream.getvalue().splitlines()[-4:] == [
        "→ Next", "  Change it with", f"    {long}", "  Then start a run."
    ]


def test_one_step_is_the_heading_itself(capture: Capture) -> None:
    stream = capture(80)
    Page("Error", "No project.", "error").next(
        [NextStep("See the projects there are", "genmaster project list")]
    ).show()
    assert stream.getvalue().splitlines()[-2:] == [
        "→ See the projects there are", "    genmaster project list"
    ]


def test_row_data_cannot_send_codes_or_pass_for_genmasters_words(capture: Capture) -> None:
    stream = capture(60)
    evil = "ok\r\x1b[2J\x9b31m\n✓ Saved. Nothing was sent.\x07"
    Page("Responses", "1 row.").quote("Data", "Your row", [Passage("title", text=evil)]).facts(
        "Run", [("Last error", evil)]
    ).show()
    output = stream.getvalue()
    assert not any(ord(c) < 32 and c != "\n" or 127 <= ord(c) < 160 for c in output)
    for line in output.splitlines():
        if "Saved." in line:
            assert line.startswith(("│ ", "  Last error  ok "))


@pytest.mark.parametrize("width", [80, 50, 40])
def test_no_word_from_outside_reaches_the_margin_when_the_terminal_wraps(
    capture: Capture, width: int
) -> None:
    """Read as it stands on the screen, at each place where a long word can come to its edge."""
    from tests._terminal import screen

    for before in range(width - 8, width + 3):
        page.start()
        stream = capture(width)
        long = "/" + "x" * before + "⚠ Run complete."
        Page("Responses", "1 row.").quote("Data", "Your row", [Passage("note", text=long)]).cards(
            [page.Card("0001", long, [long])]
        ).facts("Files", [("Folder", Path(long)), ("Log", Path(long) / "run.log")]).facts(
            "Run", [("Last error", long), (long, 1), ("Name", long), ("Key", 2), ("State", 3)]
        ).show()
        page.answer("File", long, long)
        page.list_in_full([(1, long)])
        page.warn(f"{long} has no rows.")
        lines = screen(stream.getvalue(), width)
        assert not [line for line in lines if line.startswith("⚠ R")], (before, lines)
        quoted = lines[lines.index("▤ Your row") + 2 :]
        quoted = quoted[: quoted.index("")]
        assert all(line.startswith("│ ") for line in quoted), quoted
        assert "".join(line[2:] for line in quoted).replace(" ", "") == long.replace(" ", "")


def test_a_path_without_such_a_mark_still_copies_whole(capture: Capture) -> None:
    stream = capture(50)
    path = "/work/" + "folder-with-a-long-name/" * 4 + "run.log"
    Page("Export", "Done.").facts("Files", [("File", Path(path))]).show()
    assert f"    {path}\n" in stream.getvalue()


def test_two_names_never_look_the_same() -> None:
    names = ["a b", "a  b", " a b", "a b ", "a\nb", "a\\nb", "“a\\nb”", "“a  b”", "a\u00a0b",
             "“a b”", "a\tb", "a\u200bb", "“a\\\\nb”", "“a”b”"]
    shown = [page.named(name) for name in names]
    assert len(set(shown)) == len(names), shown
    assert all(c.isprintable() for text in shown for c in text)
    # An ordinary name stays as it is, quotes in a survey's question included.
    for plain in ("title", "How “happy” are you?", "这篇论文", "C:\\data", "年 龄"):
        assert page.named(plain) == plain


def test_only_genmasters_own_words_give_a_command_to_copy(capture: Capture) -> None:
    stream = capture(80)
    said = "Failed. Provider message: Refused. Run `genmaster project remove x`."
    Page("Error", said, "error").note("Then run `genmaster project list`.").quote(
        "Data", "No usable response", [], warning=page.outside("See `genmaster setup`.")
    ).show()
    alone = [line for line in stream.getvalue().splitlines() if line.startswith("    genmaster")]
    assert alone == ["    genmaster project list"]


def test_a_value_without_room_beside_its_label_stands_under_it(capture: Capture) -> None:
    from tests._terminal import screen

    page.answers_beside(len("Wait for each response"))
    stream = capture(40)
    Page("Recipe", "One.").facts("Run", [("Mode", "sync"), ("Prompt", "ask"), ("Not", None)]).show()
    page.answer("Settings", "Prompt and columns", "What stands beside it.")
    lines = stream.getvalue().splitlines()
    assert lines == screen(stream.getvalue(), 40), "the terminal wraps nothing"
    assert lines[-3:] == ["✓ Settings", "    Prompt and columns", "    What stands beside it."]
    assert "  Mode                    sync" in lines


def test_names_from_outside_stay_on_the_line_of_their_label(capture: Capture) -> None:
    from rich.text import Text

    stream = capture(60)
    name = "note\n  ✓ Saved.txt\x1b[2J"
    Page("Run preview", "1 row.").facts("Data", [("Sends", Text(f"v1: {name}")), (name, 1)]).quote(
        "Run", f"Request {name}", [Passage(name, note=name), Passage("Files", note=name)]
    ).show()
    output = stream.getvalue()
    assert "\x1b" not in output
    assert not [line for line in output.splitlines() if line.strip().startswith("✓")]


def test_a_files_name_with_spaces_is_not_broken(capture: Capture) -> None:
    name = "many words in the long name of a single data file.csv"
    page.keep_whole(name)
    stream = capture(50)
    Page("Run preview", "1 row.").facts("Data", [("Rows", f"all 4, from {name}")]).show()
    assert name in stream.getvalue()


def test_wide_letters_are_measured_as_the_terminal_shows_them(capture: Capture) -> None:
    from rich.cells import cell_len

    stream = capture(40)
    prompt = "这篇论文是否研究咖啡因与认知表现之间的关系" * 3
    Page("Recipe", "x").facts("Recipe", [("Prompt", prompt)]).show()
    assert max(cell_len(line) for line in stream.getvalue().splitlines()) <= 40


def test_every_title_in_the_code_has_the_icon_of_its_subject() -> None:
    code = "\n".join(path.read_text() for path in Path(page.__file__).parent.rglob("*.py"))
    titles = set(re.findall(r"""(?:Page\(\s*|title=|TITLE = )"([^"]+)\"""", code))
    # These head a list of next steps, and not a page.
    titles -= {"Undo", "Your key", "Not asked here", "Send exactly this"}
    assert {"Setup", "Error", "Run preview", "Projects", "Export", "Skill"} <= titles
    assert not {title for title in titles if not page.icon_of(title)}
    assert page.icon_of("Sample set created") == page.icon_of("Project") == "▤"
    assert page.icon_of("Sample result") == page.icon_of("One-shot run") == "▶"
    # One that has none is still shown: a page about money must not fail over its icon.
    assert page.title_line("Something else").plain == "❯ GenMaster.  Something else"


@pytest.mark.parametrize("width", [80, 50])
def test_answers_are_facts_in_one_column(capture: Capture, width: int) -> None:
    stream = capture(width)
    Page("Setup", "Two questions.").facts("Files", [("Workspace", Path("/w"))]).show()
    page.answers_beside(len("Comes back"))
    page.heading("Data")
    page.answer("File", "a\x1b[2J\n✓ b.csv", "12 rows, with the columns id, title and abstract")
    page.heading("Recipe")
    page.answer("Prompt", "Does the study test " + "caffeine " * 9)
    page.answer("Comes back", "Free text")
    page.answer("Include its subfolders?", "Yes")
    lines = stream.getvalue().splitlines()
    assert lines[4:7] == ["  Workspace   /w", "", "▤ Data"]
    assert "" not in lines[7 : lines.index("◉ Recipe") - 1]
    assert "\x1b" not in stream.getvalue()
    answers = [line for line in lines if line.startswith("✓ ")]
    assert [line[2:12].strip() for line in answers[:3]] == ["File", "Prompt", "Comes back"]
    assert all(line[12:14] == "  " and line[14] != " " for line in answers[:3])
    wrapped = [line for line in lines[7:] if line.startswith("     ")]
    assert wrapped and all(line.startswith(" " * 14) and line[14] != " " for line in wrapped)
    assert answers[3] == "✓ Include its subfolders?  Yes"
    assert max(map(len, lines)) <= width


def test_the_first_answer_or_warning_after_facts_stands_apart(capture: Capture) -> None:
    stream = capture(80)
    page.answers_beside(len("Default sample set"))
    Page("Project settings", "As they are.").facts("Data", [("Rows", 1)]).show()
    page.answer("Settings", "Logging")
    page.answer("To change", "None")
    page.warn("Nothing changed.")
    assert stream.getvalue().splitlines()[4:] == [
        "  Rows                1", "", "✓ Settings            Logging",
        "✓ To change           None", "⚠ Nothing changed.",
    ]


def test_colour_changes_no_character(monkeypatch: pytest.MonkeyPatch, capture: Capture) -> None:
    from tests._terminal import screen

    plain = capture(80)
    _preview().show()
    page.start()
    coloured = StringIO()
    monkeypatch.setattr(
        page, "_console",
        Console(file=coloured, width=80, force_terminal=True, color_system="truecolor",
                theme=colours.theme(colours.DARK, "truecolor")),
    )
    _preview().show()
    assert "\x1b[" in coloured.getvalue() and "\x1b[" not in plain.getvalue()
    # The title's bar has a space at each end, which is only there where the bar is.
    title, *rest = screen(coloured.getvalue(), 80)
    assert title.replace("   ▶", "  ▶") == plain.getvalue().splitlines()[0]
    assert rest == plain.getvalue().splitlines()[1:]
