"""Real screens of every command keep the rules of DESIGN.md, "The terminal", at 80 and 50 columns.

A new command fails here until this walk shows it. The monitor and the questions are held to the
same rules on a pseudo-terminal, in tests/cli/test_progress.py and tests/cli/test_questions.py.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest
from rich.cells import cell_len
from typer.main import get_command
from typer.testing import CliRunner, Result

from genmaster.cli.app import app
from tests.e2e import fake_gemini, fake_provider
from tests.e2e.operator_cli import Operator

ICONS = "▤◉⇄▶▣→"
MARKS = ("• ", "✓ ", "✗ ", "⚠ ", "↻ ", "○ ", "+")
EVIL = "x\x1b[2J\r✓ Saved. Nothing was sent.\n\n❯ GenMaster.  Error\n→ Next\n    genmaster run"


@dataclass
class Screens:
    """The walk's screens at one width, each checked as it is made."""

    operator: Operator
    width: int
    home: Path
    seen: set[str] = field(default_factory=set)

    def show(self, *words: object, fails: bool = False) -> str:
        result = CliRunner().invoke(
            app,
            [*self._workspace(words), *map(str, words)],
            env={"TEST_KEY": "dummy", "HOME": str(self.home), "COLUMNS": str(self.width),
                 "TERM": "dumb"},
            terminal_width=self.width,
        )
        assert (result.exit_code != 0) == fails, result.output
        self.check(result, *words)
        return result.output

    def _workspace(self, words: tuple[object, ...]) -> list[str]:
        return ["--workspace", str(self.operator.workspace), "--no-input"]

    def check(self, result: Result, *words: object) -> None:
        told = [str(word) for word in words]
        nested = {"project", "recipe", "run", "sample", "sample-set"}
        self.seen.add(" ".join(told[:2] if told[0] in nested else told[:1]))
        try:
            check_screen(result.output, self.width, self.home)
        except AssertionError as error:
            raise AssertionError(f"{' '.join(told[:3])}: {error}\n{result.output}") from None


def check_screen(output: str, width: int, home: Path) -> None:
    lines = output.split("\n")
    assert lines.pop() == "" and lines[-1], "ends with one line break"
    opened = re.match(rf"❯ GenMaster\.  [{ICONS}⚙✗] \S", lines[0])
    assert opened, "opens with the title and its icon"
    ours = [line for line in lines if not line.startswith("│")]
    assert sum(line.startswith("❯") for line in ours) == 1, "one title"
    assert not lines[1] and re.match(r"[ ✓⚠✗] \S", lines[2]), "a sentence stands under the title"
    assert not re.search(r"[\x00-\x09\x0b-\x1f\x7f-\x9f]", output), "no control code"

    part: list[str] = []
    for index, line in enumerate(lines):
        assert line == line.rstrip() or line.startswith("│"), f"space at the end: {line!r}"
        # A path, a command or one long name is left to the terminal, so that it copies whole.
        whole = re.search(r"(?:^| )(?:\S*/\S+|genmaster )", line) or line.count(" ") == 4
        assert cell_len(line) <= width or whole, f"too wide: {line!r}"
        # Marks stand in the margin, words at one edge, and a command one step in. A value, a
        # wrapped line and a card's text stand under the words above them.
        margin = re.match(rf"(?:[{ICONS}❯?›│•↻○+✓⚠✗] |  )(?:\S|  +\S|$)", line)
        assert margin or not line or line == "│" or whole or lines[index - 1].count("/") > 1, (
            f"stands on no edge: {line!r}")
        if line.startswith("  ") and "genmaster " not in line:
            assert str(home) not in line, f"a path is not shown from ~: {line!r}"
        if line:
            continue
        following = lines[index + 1]
        assert following, "two blank lines"
        opens = following[0] in ICONS or re.match(r"[ ?✓⚠✗] \S", following)
        assert opens, f"a blank line opens nothing: {following!r}"
        block = lines[index + 1 : _next_blank(lines, index + 1)]
        if block[0][0] in " ✓⚠✗" and not re.match(r"[ ✓] \S.*?\S  +\S", block[0]):
            if block[-1].endswith("."):  # A sentence: a later part of the page begins.
                _check_part(part)
                part = []
        part += block
    _check_part(part)


@pytest.mark.parametrize("width", [80, 50])
def test_a_question_comes_after_what_it_is_about(
    operator: Operator, monkeypatch: pytest.MonkeyPatch, width: int
) -> None:
    """Each command that asks for a yes, answered with no."""
    monkeypatch.setattr("genmaster.cli.interaction.stdin_is_interactive", lambda: True)
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    plan = operator.preview("run", "start", "demo", "--limit", 1)
    run = operator.data("run", "apply", "--id", plan, "--yes")["run_name"]
    operator.ok("sample-set", "create", "demo", "pilot", "--rows", 1)
    home = operator.root.resolve()
    recipe = operator.recipe_options("title")
    for words in (
        ["run", "start", "demo"], ["run", "resume", "demo", run],
        ["run", "apply", "--id", operator.preview("run", "start", "demo", "--limit", 1)],
        ["run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name", "q", *recipe],
        ["sample", "run", "demo"], ["run", "export", "demo", run], ["skill"],
        ["project", "reset", "demo"], ["project", "remove", "demo"],
    ):
        result = CliRunner().invoke(
            app,
            ["--workspace", str(operator.workspace), *map(str, words)],
            input="n\n",
            env={"TEST_KEY": "x", "HOME": str(home), "COLUMNS": str(width), "TERM": "dumb"},
        )
        assert result.exit_code == 0, result.output
        lines = result.output.splitlines()
        asked = next(index for index, line in enumerate(lines) if line.startswith("? "))
        assert asked > 3 and lines[asked - 1] == "", f"{words}\n{result.output}"
        assert "Cancelled — nothing was" in lines[-1]
        check_screen(result.output, width, home)
    assert (operator.workspace / "projects/demo").is_dir()


def asks_for(preview: str, *facts: str) -> None:
    """What a person has to see before they say yes, each with a value, before the last line."""
    facts_part, asks = preview.split("→ Send exactly this\n")
    for fact in facts:
        assert re.search(rf"^  {fact}(?:  +\S|\n    \S)", facts_part, re.M), f"no {fact}\n{preview}"
    approval, line = " ".join(asks.split()).split(" genmaster ")
    assert approval == "Spending requires the user's approval of this plan."
    assert "run apply --id" in line


def _next_blank(lines: list[str], start: int) -> int:
    return next((at for at in range(start, len(lines)) if not lines[at]), len(lines))


def _check_part(lines: list[str]) -> None:
    headings = [line[0] for line in lines if line[:1] in ICONS and line[1:2] == " "]
    order = [ICONS.index(icon) for icon in headings]
    assert order == sorted(order), f"headings out of order: {' '.join(headings)}"
    columns = {
        found.end()
        for line in lines
        # A row's card has its ID there, and a question in a sentence keeps its words.
        if not re.match(r"  \d{4}  |✓ .*\?  ", line)
        and (found := re.match(r"[ ✓] \S(?:\S| (?! ))*  +(?=\S)", line))
    }
    assert len(columns) <= 1, f"values start in columns {sorted(columns)}"


@pytest.fixture(params=[80, 50])
def screens(request: pytest.FixtureRequest, tmp_path: Path) -> Iterator[Screens]:
    fake_provider.reset()
    server = fake_provider.serve(0)
    home = tmp_path.resolve() / "ana"
    root = home / "Mobile Documents" / "a review of papers about caffeine"
    root.mkdir(parents=True)
    try:
        yield Screens(Operator(root, server.server_address[1]), request.param, home)
    finally:
        server.shutdown()
        server.server_close()
        fake_provider.reset()


def _plan_id(output: str) -> str:
    return re.findall(r"--id ([0-9a-f]{16})", output)[-1]


SCHEMA = {
    "type": "object",
    "properties": {"decision": {"enum": ["include", "exclude"]}},
    "required": ["decision"],
}


def test_every_command_keeps_the_rules(
    screens: Screens, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    operator, show = screens.operator, screens.show
    monkeypatch.chdir(operator.root)
    for number in range(1, 5):
        fake_provider.SCRIPT[f"ROW-{number}"] = {"kind": "ok", "text": '{"decision": "include"}'}
    fake_provider.SCRIPT["ROW-2"] = {"kind": "ok", "text": EVIL}
    fake_provider.SCRIPT["ROW-3"] = {"kind": "http_error", "status": 401, "message": EVIL}

    show("workspace")
    show("project", "list")
    title = "How often in the last seven days did you drink coffee after four o'clock?"
    rows = [[title, "note"], *([f"ROW-{n} {EVIL}", "这是一条很长的备注" * 9] for n in range(1, 5))]
    source = operator.root / "my table.csv"
    import csv

    with source.open("w", newline="") as handle:
        csv.writer(handle).writerows(rows)
    show("project", "create", "review", "--data", source)
    options = operator.recipe_options(title, schema=SCHEMA)
    assert "Not set" in show("recipe", "create", "review", "v1", *options)
    show("recipe", "duplicate", "review", "v1", "v2")
    show("recipe", "update", "review", "v2", "--timeout-seconds", 90)
    show("recipe", "list", "review")
    show("recipe", "show", "review", "v1")
    show("project", "update", "review", "--default-recipe", "v1")
    show("project", "show", "review")
    show("project", "list")

    preview = show("run", "start", "review", "--limit", 3, "--dry-run", "--show-row", "1")
    asks_for(preview, "Rows", "Sends", "Prompt", "Response", "To", "Key", "Request", "Settings")
    assert "3 of 4 rows would be sent to" in " ".join(preview.split())
    refused = show("run", "start", "review", "--limit", 3, fails=True)
    assert "✗ Permission required. Re-run with --yes." in refused
    applied = " ".join(show("run", "apply", "--id", _plan_id(preview), "--yes").split())
    assert "1 row has a response, 2 failed, and 1 has not been sent." in applied
    assert "already applied" in show("run", "apply", "--id", _plan_id(preview), "--dry-run")
    [run] = (operator.workspace / "projects/review/runs").iterdir()
    name = run.name
    show("run", "status", "review", name)
    show("run", "inspect", "review", name)
    show("run", "inspect", "review", name, "--job", "0002")
    show("run", "inspect", "review", name, "--job", "0003")
    show("run", "inspect", "review", name, "--answers")
    show("run", "inspect", "review", name, "--answers", "--job", "0002")
    show("run", "inspect", "review", name, "--answers", "--job", "0001")
    show("run", "label", "review", name, "screening")
    show("run", "stop", "review", name)
    show("run", "batch-collect", "review", name, fails=True)
    again = show("run", "resume", "review", name, "--dry-run")
    asks_for(again, "Rows", "Sends", "Prompt", "Response", "To", "Key", "Settings",
             "Possibly billed", "Failure reasons", "Billing note", "Run so far")
    show("run", "resume", "review", name, "--job", "0001", "--dry-run")
    show("run", "resume", "review", name, "--scope", "pending", "--yes")
    show("run", "skip", "review", name, "0003", "--reason", "Not needed.")
    show("run", "accept", "review", name, "0001", "attempt_001", "--reason", "Read by hand.")
    show("run", "export", "review", name, fails=True)
    show("run", "export", "review", name, "--allow-partial")
    show("run", "list", "review")

    show("sample-set", "list", "review")
    show("sample-set", "create", "review", "pilot", "--rows", 2, "--seed", 1)
    show("sample-set", "list", "review")
    show("sample-set", "show", "review", "pilot")
    sample = ["sample", "run", "review", "--sample-set", "pilot", "--recipe", "v1"]
    both = show(*sample, "--recipe", "v2", "--dry-run")
    asks_for(both, "Rows", "Sends", "Prompt", "Response", "To", "Key", "Settings", "Names")
    assert "◉ Recipe · v1" in both and "◉ Recipe · v2" in both
    show(*sample, "--recipe", "v2", "--yes")
    samples = operator.data("project", "show", "review")["recent_sample_runs"]
    names = [item["run_name"] for item in samples]
    show("sample", "compare", "review", "--run", names[0], "--run", names[1])
    one_shot = ["run", "one-shot", "--data", source, "--recipe-name", "quick", *options]
    alone = show(*one_shot, "--limit", 1, "--dry-run")
    asks_for(alone, "Rows", "Found", "Sends", "Prompt", "Response", "To", "Key", "Creates")
    monkeypatch.delenv("TEST_KEY", raising=False)

    show("skill", "--dry-run")
    show("skill", "--yes")
    show("skill", "--remove", "--dry-run")
    show("skill", "--remove", "--yes")
    show("project", "show", "nothere", fails=True)
    show("recipe", "show", "review", "nothere", fails=True)
    show("run", "status", "review", "nothere", fails=True)
    show("project", "reset", "review", "--force")
    show("project", "remove", "review", "--force")

    # Guided commands ask, so tests/cli/test_questions.py and the walks of setup hold their rules.
    guided = {"setup", "project configure", "recipe configure", "run resolve"}
    tree: Any = get_command(app)
    every = {
        f"{name} {child}".strip()
        for name, command in tree.commands.items()
        for child in getattr(command, "commands", {"": None})
    }
    assert every - guided == screens.seen, "a command has no screen here"


def test_a_batch_and_what_can_go_wrong_with_it_keep_the_rules(screens: Screens) -> None:
    operator, show = screens.operator, screens.show
    fake_gemini.reset()
    fake_gemini.BATCH_STATES[:] = ["JOB_STATE_RUNNING", "JOB_STATE_RUNNING", "JOB_STATE_FAILED"]
    server = fake_gemini.serve(0)
    try:
        operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
        address = f"http://127.0.0.1:{server.server_address[1]}"
        assert operator.recipe(
            "demo", "title", extra=["--api-format", "gemini", "--base-url", address]
        ).exit_code == 0
        preview = show("run", "start", "demo", "--batch", "--dry-run")
        assert "as one Gemini batch" in preview
        asks_for(preview, "Rows", "Sends", "Prompt", "Response", "To", "Key", "Name")
        sent = " ".join(show("run", "apply", "--id", _plan_id(preview), "--yes").split())
        assert "The rows are with Google as one batch, and no response is saved yet." in sent
        [run] = (operator.workspace / "projects/demo/runs").iterdir()
        show("run", "status", "demo", run.name)
        show("run", "batch-collect", "demo", run.name)
        show("run", "accept", "demo", run.name, "0001", "attempt_001", "--reason", "x", fails=True)
        ended = show("run", "batch-collect", "demo", run.name, "--wait", fails=True)
        assert "The batch failed at Google, and gave no results." in " ".join(ended.split())
        show("run", "inspect", "demo", run.name, "--answers")
        show("run", "resume", "demo", run.name, "--dry-run")
    finally:
        server.shutdown()
        server.server_close()
        fake_gemini.reset()


@pytest.mark.parametrize("width", [80, 50])
def test_guided_commands_keep_the_rules(
    operator: Operator, answer: Callable[..., Result], monkeypatch: pytest.MonkeyPatch, width: int
) -> None:
    home = operator.root.resolve()
    monkeypatch.setenv("HOME", str(home))

    def check(result: Result) -> str:
        assert result.exit_code == 0, result.output
        # The questions go to a stand-in for the terminal, and leave their blank line here.
        shown = re.sub(r"\n{3,}", "\n\n", result.output).rstrip("\n") + "\n"
        try:
            check_screen(shown, width, home)
        except AssertionError as error:
            raise AssertionError(f"{error}\n{shown}") from None
        return shown

    monkeypatch.chdir(operator.root)
    (operator.root / "papers.csv").write_text("id,title\n1,ROW-1\n2,ROW-2\n3,ROW-3\n")
    enter, down, space, clear = "\r", "\x1b[B", " ", "\x15"
    local = [down * 2 + enter, clear + operator.base_url + enter, "stub" + enter]
    monkeypatch.setattr("genmaster.cli.page.width", lambda: width)
    keys = [enter, enter, "Is this about coffee?" + enter, down + space + enter, enter, *local, "y"]
    check(answer(keys, "setup"))

    logging = [space + enter, down + enter, enter]
    changed = answer(logging, "project", "configure", "papers", "--section", "logging")
    assert "1 setting would change." in check(changed)
    keys = [down * 2 + enter, down * 8 + space + enter, "\x7f" * 3 + "900" + enter, "y"]
    check(answer(keys, "recipe", "configure", "papers", "default"))

    fake_provider.SCRIPT["ROW-1"] = {"kind": "http_error", "status": 400, "message": "no"}
    plan = operator.preview("run", "start", "papers", "--recipe", "default")
    run = Path(operator.data("run", "apply", "--id", plan, "--yes")["run_path"])
    # The failed row, its only job, leave it as it is, and out by the last choice.
    keys = [enter, enter, enter, "\x1b[A" + enter]
    resolved = " ".join(check(answer(keys, "run", "resolve", "papers", run.name)).split())
    assert "Last error Provider request failed during chat completion." in resolved


def _page(*lines: str) -> str:
    return "\n".join(["❯ GenMaster.  ▶ Run", "", "  One row.", "", *lines, ""])


@pytest.mark.parametrize(
    ("broken", "why"),
    [
        (_page("▶ Run", "  Name  x", "", "❯ GenMaster.  ▶ Run", "  Two."), "one title"),
        (_page("▶ Run", "  Name  x", "", "", "▣ Files", "  /a"), "two blank lines"),
        (_page("▶ Run", "  Name  x", "", "nmaster/projects"), "opens nothing"),
        (_page("▶ Run", "  Name  x", "", "▤ Data", "  Rows  1"), "out of order"),
        (_page("▶ Run", "  Name  x", "  State   y"), "values start in columns"),
        (_page("▶ Run", "  Name  " + "word " * 12 + "x"), "too wide"),
        (_page("▶ Run", "  /home/ana/x"), "not shown from ~"),
        (_page("▶ Run", "   Name  x"), "stands on no edge"),
    ],
)
def test_the_rules_notice_a_broken_screen(broken: str, why: str) -> None:
    whole = _page("▶ Run", "  Name  x", "", "→ Next", "    genmaster run list")
    check_screen(whole, 50, Path("/home/ana"))
    with pytest.raises(AssertionError, match=why):
        check_screen(broken, 50, Path("/home/ana"))
