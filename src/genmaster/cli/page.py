"""One command is one page. Commands hand it parts in any order, and it owns the layout.

The page owns the title, the order of the headings, the blank lines, the label column, the wrapping
and how paths and commands are shown. The rules are in DESIGN.md, "The terminal"; a command follows
them by using this module.
"""

from __future__ import annotations

import os
import re
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

import typer
from rich.cells import cell_len, set_cell_size
from rich.console import Console
from rich.text import Text

from genmaster.cli import colours

Kind = Literal["Data", "Recipe", "Model", "Run", "Files", "Next"]
Tone = Literal["plain", "success", "warning", "error"]

MARK_OF_ERROR = "✗"
# The headings, in the order a page shows them. An icon means its heading everywhere.
ICONS: dict[Kind, str] = {
    "Data": "▤", "Recipe": "◉", "Model": "⇄", "Run": "▶", "Files": "▣", "Next": "→",
}
# The title has the icon of its subject, found by how the title begins.
_SUBJECTS: dict[str, tuple[str, ...]] = {
    ICONS["Data"]: ("Project", "Sample set", "Your data"),
    ICONS["Recipe"]: ("Recipe", "Changes"),
    ICONS["Model"]: ("API",),
    ICONS["Run"]: (
        "Run", "Production run", "One-shot", "Sample", "Existing run", "Saved preview", "Dry run",
        "Resume", "No resume", "Batch", "Responses", "Resolution", "Job", "Skipped job",
        "Accepted output",
    ),
    ICONS["Files"]: ("Workspace", "Export", "Skill"),
    "⚙": ("Setup", "Your setup"),
    MARK_OF_ERROR: ("Error",),
}
MARKS: dict[Tone, str] = {"plain": "", "success": "✓ ", "warning": "⚠ ", "error": "✗ "}
_STATUS_MARKS = {
    "completed": ("✓", "gm.success"),
    "accepted": ("✓", "gm.success"),
    "failed": ("✗", "gm.error"),
    "cancelled": ("✗", "gm.error"),
    "skipped": ("⊘", "gm.label"),
}
_FEW_FACTS = 4
# Labels take at least this much, so that values start in one place on most screens.
_LABELS = 10
# A value with less room than this stands under its label.
_NARROW_VALUE = 20
_NARROWEST = 40


@dataclass(frozen=True)
class NextStep:
    description: str
    command: str


@dataclass(frozen=True)
class Passage:
    """A label, a short note beside it, and optionally a piece of text shown in full."""

    label: str
    note: str = ""
    text: str | None = None


@dataclass(frozen=True)
class Card:
    """One record: its ID, a headline that may wrap, and lines that are cut to fit."""

    label: str
    headline: str
    lines: Sequence[str]
    headline_style: str = "gm.success"

    # A headline longer than this is cut; the record can be shown in full on its own.
    MAX_HEADLINE_LINES = 3


@dataclass(frozen=True)
class Changed:
    """A value before and after an edit."""

    old: object
    new: object


@dataclass(frozen=True)
class Marked:
    """A line of a list with a mark of its own."""

    mark: str
    style: str
    text: str


# A fact's value. A list holds pieces that a line break never splits.
Value = object
Fact = tuple[str, Value]
Lines = list[Text]


@dataclass
class _Section:
    kind: Kind
    title: str
    detail: str = ""
    facts: list[Fact] = field(default_factory=list)
    body: list[Callable[[int], Lines]] = field(default_factory=list)


_console: Console | None = None
_titled = False
# The first answer after facts opens a section; the next ones join it.
_after_facts = False
# The longest label of a guided command. Its answers cannot be measured before they are given, and
# they share one column with the facts on its page.
_guided_labels = 0
# Ends a view that is being redrawn, so that what is shown next stands under it.
_end_view: Callable[[], None] | None = None
_whole: tuple[str, ...] = ()
# How many lines a warning takes that stands last on the screen.
_warned = 0


def start() -> None:
    """A command begins: its first part gets the title."""
    global _console, _titled, _after_facts, _end_view, _whole, _guided_labels, _warned
    _warned = 0
    _console, _titled, _after_facts, _end_view, _whole = None, False, False, None, ()
    _guided_labels = 0


def view_is_open(end: Callable[[], None]) -> None:
    global _end_view
    _end_view = end


def _end_open_view() -> None:
    global _end_view
    end, _end_view = _end_view, None
    if end is not None:
        end()


def keep_whole(*names: Path | str) -> None:
    """Folders and files whose names may hold spaces, which wrapping would otherwise break."""
    global _whole
    shown = [flat(printable(str(name))) for name in names]
    found = {form for name in shown for form in (name, from_home(name)) if " " in form}
    _whole = tuple(sorted(found.union(_whole), key=len, reverse=True))


def console() -> Console:
    """The console, made when the first thing is shown: only then is the terminal asked."""
    global _console
    if _console is None:
        made = Console(color_system=None if "NO_COLOR" in os.environ else "auto")
        made.push_theme(colours.theme_for(made))
        _console = made
    return _console


def is_titled() -> bool:
    return _titled


def mark_titled() -> None:
    """The title stands already: a view of its own printed it."""
    global _titled, _after_facts
    _titled = _after_facts = True


def width() -> int:
    return max(_NARROWEST, console().width)


def put(lines: Iterable[Text], to: Console | None = None) -> None:
    """Print lines as they are; one that is too long is left to the terminal, so it copies whole."""
    global _warned
    _warned = 0
    for line in map(_clean, lines):
        (to or console()).print(line, no_wrap=True, crop=False, overflow="ignore", highlight=False)


def fitted(lines: Iterable[Text], room: int) -> Lines:
    """For a region that is redrawn: long lines are folded where the terminal would fold them."""
    pieces: Lines = []
    for line in lines:
        while line.cell_len > room:
            head = line.copy()
            head.truncate(room)
            pieces.append(head)
            line = line[len(head.plain) :]
        pieces.append(line)
    return pieces


# --- Text ---------------------------------------------------------------------------------------

_CONTROLS = {code: chr(0x2400 + code) for code in range(32) if code != 10} | {
    9: "    ", 127: "␡", **{code: "�" for code in range(128, 160)},
}


_ONE_FOR_ONE = _CONTROLS | {9: " ", 10: " "}


def printable(text: str) -> str:
    """Row data and answers are not ours: a control code must not reach the terminal."""
    return text.replace("\r\n", "\n").translate(_CONTROLS)


def _clean(line: Text) -> Text:
    """The last look at a line before it is shown, whoever wrote it. Its styles stay in place."""
    seen = line.plain.translate(_ONE_FOR_ONE)
    if seen != line.plain:
        line = line.copy()
        line.plain = seen
    return line


def from_home(text: str) -> str:
    """The user's home folder as ``~``, in a path or in a sentence that names one."""
    home = os.path.expanduser("~").rstrip("/")
    if not home.startswith("/"):
        return text
    return re.sub(rf"(?<![\w/.~-]){re.escape(home)}(?![\w.-])", "~", text)


def flat(text: str) -> str:
    """Text from outside, such as a provider's message, on one line, so it cannot look like ours."""
    return " ".join(text.split())


def outside(message: str) -> str:
    """A message that others wrote. Only GenMaster's own words can hold a command to copy."""
    return flat(message).replace("`", "'")


def _one_line(text: str) -> str:
    """The same for a fact or a label, which can hold a name whose spaces matter."""
    return re.sub(r"[^\S ]+", " ", text).strip()


def named(name: object) -> str:
    """A name from outside, so that two different names never look the same.

    Spaces that a reader could miss put the name in quotes, and what cannot be seen is written out.
    """
    text = str(name)
    plain = all(c == " " or c.isprintable() for c in text) and " ".join(text.split()) == text
    if plain and not (text.startswith("“") and text.endswith("”")):
        return text
    seen = "".join(c if c == " " or c.isprintable() and c != "\\" else repr(c)[1:-1] for c in text)
    return f"“{seen}”"


# What stands in the margin. A long name that holds one of them is wrapped like other words, because
# the terminal would wrap it into the margin, where it would read as ours.
_IN_MARGIN = re.compile(rf"[{''.join(ICONS.values())}❯›│✓⚠✗•↻○⊘⚙]|[?+]\0")


def _is_whole(word: str) -> bool:
    """A path, an address, a file's name or a name with hyphens is there to be copied."""
    if _IN_MARGIN.search(word):
        return False
    return "/" in word or "\0" in word or bool(re.search(r"[!-~]-[!-~]", word) and word.isascii())


def _joined(plain: str) -> str:
    """The same text, with the spaces inside a kept name as something that is no space."""
    for name in _whole:
        plain = plain.replace(name, name.replace(" ", "\0"))
    return plain


def _wrap(text: Text, room: int, *, break_all: bool = False) -> Lines:
    """Break at spaces. Only a long word that nobody copies is broken inside, or all of them."""
    plain = _joined(text.plain)
    lines: Lines = []
    begin = at = used = 0
    for word in re.finditer(r"\n|[^ \n]+", plain):
        first, last = word.span()
        if word[0] == "\n":
            lines.append(text[begin:first])
            begin, at, used = last, last, 0
            continue
        size, gap = cell_len(word[0]), first - at
        whole = size <= room or not break_all and _is_whole(word[0])
        if used and whole and used + gap + size > room:
            lines.append(text[begin:at])
            begin, used, gap = first, 0, 0
        used += gap
        for index in range(first, last) if not whole else ():
            step = cell_len(plain[index])
            if used + step > room:
                lines.append(text[begin:index])
                begin, used = index, 0
            used += step
        used += size if whole else 0
        at = last
    lines.append(text[begin:])
    for line in lines:
        line.rstrip()
    return lines


def _hang(lead: Text, text: Text, room: int) -> Lines:
    """``lead``, then the text, wrapped under itself."""
    indent = " " * lead.cell_len
    pieces = _wrap(text, max(10, room - lead.cell_len))
    return [Text.assemble(lead if not index else indent, line) for index, line in enumerate(pieces)]


def _message(text: Text | str, room: int, *, lead: Text | str = "  ", style: str = "") -> Lines:
    """A sentence of ours. Each `genmaster ...` command in it gets a line of its own."""
    if isinstance(text, str):
        text = Text(re.sub(r"\n\s*\n", "\n", printable(text)), style=style)
    lead = Text(lead) if isinstance(lead, str) else lead
    lines: Lines = []

    def say(part: Text) -> None:
        part = part[len(part.plain) - len(part.plain.lstrip()) :]
        part.rstrip()
        if part.plain:
            shown = _replaced(part, from_home(part.plain))
            lines.extend(_hang(lead if not lines else Text(" " * lead.cell_len), shown, room))

    begin = 0
    # What follows these words was written by the provider.
    ours = text.plain.partition("Provider message: ")[0]
    for quoted in re.finditer(r"`(genmaster [^`]+)`[.,]?", ours):
        say(text[begin : quoted.start()])
        lines.append(_command(quoted[1], lead.cell_len + 2))
        begin = quoted.end()
    say(text[begin:])
    return lines


def _replaced(text: Text, plain: str) -> Text:
    """The same text with other words; a style over the whole of it stays."""
    return text if text.plain == plain else Text(plain, style=_only_style(text))


def _only_style(text: Text) -> str:
    whole = [str(span.style) for span in text.spans if span.end - span.start >= len(text.plain)]
    return " ".join(filter(None, [str(text.style), *whole]))


def _command(line: str, indent: int = 4) -> Text:
    return Text.assemble(" " * indent, (line, "gm.command"))


def _heading(icon: str, title: str, detail: str, room: int) -> Lines:
    title, detail = _one_line(title), _one_line(detail)
    name = Text.assemble((title, "gm.heading"), (f" · {detail}" if detail else "", "gm.choice"))
    return _hang(Text(f"{icon} ", "gm.choice"), name, room)


def counts(rows: Mapping[str, int]) -> list[Text]:
    """Counts of rows by status: done first, then failed, then waiting."""

    def rank(status: str) -> tuple[int, str]:
        return ("✓✗⊘○".index(_mark(status)[0]), status)

    return [
        Text(f"{_mark(status)[0]} {status} {rows[status]}", _mark(status)[1])
        for status in sorted(rows, key=rank)
    ]


def _mark(status: str) -> tuple[str, str]:
    return _STATUS_MARKS.get(status.split("_")[0], ("○", "gm.label"))


# --- The page -----------------------------------------------------------------------------------


class Page:
    """One part of a command's page: what happened, the facts, then what to do next."""

    def __init__(self, title: str, sentence: str = "", tone: Tone = "plain") -> None:
        self._title = title
        self._sentence = sentence
        self._tone: Tone = tone
        self._notes: list[tuple[str, Tone]] = []
        self._sections: list[_Section] = []
        self._next: list[tuple[str, Sequence[str | NextStep]]] = []
        self._labels = False

    def note(self, message: str, tone: Tone = "plain") -> Page:
        """One more sentence, under the first."""
        if message:
            self._notes.append((message, tone))
        return self

    def facts(self, kind: Kind, rows: Iterable[Fact], *, name: str = "") -> Page:
        """Facts under one heading. A label left blank adds a line to the fact above it."""
        self._section(kind, kind, name).facts.extend(rows)
        return self

    def record(self, kind: Kind, title: str, rows: Iterable[Fact]) -> Page:
        """Facts under a heading of their own, such as one entry of a list."""
        found = [*rows]
        unset = [_lowered(label) for label, value in found if _is_unset(value)]
        known = [fact for fact in found if not _is_unset(fact[1])]
        if unset and known:
            known.append(("Not set", ", ".join(unset)))
        self._section(kind, title).facts.extend(known)
        return self

    def labelled(self) -> Page:
        """Paths here keep their labels, because the labels say what happens to them."""
        self._labels = True
        return self

    def lines(self, kind: Kind, title: str, rows: Sequence[str | Marked]) -> Page:
        """A list with a heading of its own."""
        section = self._section(kind, title)
        for row in rows:
            line = Marked("•", "gm.label", row) if isinstance(row, str) else row
            lead = Text.assemble((line.mark, line.style), " " if line.mark else "  ")
            text = Text(from_home(printable(line.text)))
            section.body.append(lambda room, lead=lead, text=text: _hang(lead, text, room))
        return self

    def cards(self, cards: Sequence[Card]) -> Page:
        for card in cards:
            self._sections.append(_Section("Data", "", body=[lambda room, c=card: _card(c, room)]))
        return self

    def quote(
        self, kind: Kind, title: str, passages: Sequence[Passage], *, warning: str | None = None
    ) -> Page:
        """The user's data and answers, exactly as they are, behind a bar."""
        section = self._section(kind, title)
        if warning:
            section.body.append(
                lambda room: _message(
                    warning, room, lead=Text("⚠ ", "gm.warning"), style="gm.warning"
                )
            )
        section.body.append(lambda room: _passages(passages, room))
        return self

    def next(self, steps: Sequence[str | NextStep], *, title: str = "") -> Page:
        if steps:
            self._next.append((title, steps))
        return self

    def show(self) -> None:
        """Print this part, under the title when it is the command's first."""
        _end_open_view()
        put(self.render(width(), titled=_titled))
        mark_titled()

    def _next_blocks(self) -> list[tuple[str, list[str | NextStep]]]:
        """Steps without a title of their own stand together, each once."""
        blocks: dict[str, list[str | NextStep]] = {}
        for title, steps in self._next:
            block = blocks.setdefault(title, [])
            block += [step for step in steps if step not in block]
        return list(blocks.items())

    def _section(self, kind: Kind, title: str, detail: str = "") -> _Section:
        for section in self._sections:
            if (section.kind, section.title, section.detail) == (kind, title, detail):
                return section
        self._sections.append(_Section(kind, title, detail))
        return self._sections[-1]

    def render(self, room: int, *, titled: bool) -> Lines:
        lines: Lines = [] if titled else [title_line(self._title)]
        if self._sentence or self._notes:
            lines.append(Text())
        if self._sentence:
            lines += _sentence(self._sentence, self._tone, room)
        for note, tone in self._notes:
            lines += _sentence(note, tone, room, strong=False)
        order = list(ICONS)
        sections = sorted(self._sections, key=lambda section: order.index(section.kind))
        facts = [(section, *fact) for section in sections for fact in section.facts]
        unset = [label for _, label, value in facts if _is_unset(value)]
        labels = [label for _, label, value in facts if not _is_unset(value)]
        column = _label_column(labels + (["Not set"] if unset else []), room)
        few = len(labels) <= _FEW_FACTS
        in_facts = False
        for section in sections:
            shown = [fact for fact in section.facts if not _is_unset(fact[1])]
            if not shown and not section.body:
                continue
            own = section.title != section.kind
            headed = bool(section.title) and (own or bool(section.body) or not few)
            if headed or section.body or not in_facts:
                lines.append(Text())
            in_facts = not headed and not section.body
            if headed:
                lines += _heading(ICONS[section.kind], section.title, section.detail, room)
            for label, value in shown:
                bare_path = section.kind == "Files" and not self._labels
                if headed and bare_path and isinstance(value, Path):
                    lines += _path(Text("  "), from_home(printable(str(value))), room)
                else:
                    lines += _fact(label, value, column, room)
            for body in section.body:
                lines += body(room)
        if unset:
            names = ", ".join(_lowered(label) for label in unset)
            lines += [Text(), *_fact("Not set", Text(names, "gm.label"), column, room)]
        for title, steps in self._next_blocks():
            lines += [Text(), *_steps(title, steps, room)]
        return [_clean(line) for line in lines]


def icon_of(title: str) -> str:
    """The icon of what a page is about. A test holds every title to having one."""
    known = {start: icon for icon, starts in _SUBJECTS.items() for start in starts}
    return known.get(max(filter(title.startswith, known), key=len, default=""), "")


def title_line(title: str) -> Text:
    named = f"{icon_of(title)} {title}".strip()
    # Without colour there is no bar, and the spaces inside it would stand for nothing.
    here = (f" {named} ", "gm.here") if console().color_system else named
    logo = Text.assemble(("❯", "gm.logo"), (" GenMaster", "gm.strong"), (".", "gm.logo"))
    return Text.assemble(logo, "  ", here)


def _sentence(message: str, tone: Tone, room: int, *, strong: bool = True) -> Lines:
    colour = "" if tone == "plain" else f"gm.{tone}"
    lines = _message(message, room, lead=Text(MARKS[tone] or "  ", colour), style=colour)
    if strong:
        for line in lines:
            line.stylize("bold")
    return lines


def _is_unset(value: Value) -> bool:
    return value is None or value == "" or value == []


def _lowered(label: str) -> str:
    return label if label[:2].isupper() else label[:1].lower() + label[1:]


def _label_column(labels: Sequence[str], room: int) -> int:
    """One width for the page's labels. A longer label stands on a line of its own."""
    longest = max(22, room // 3)
    sizes = [size for label in labels if (size := cell_len(label)) <= longest]
    return max([_LABELS, min(_guided_labels, longest), *sizes])


def _fact(label: str, value: Value, column: int, room: int, mark: Text | str = "  ") -> Lines:
    label = printable(named(label))
    fits = cell_len(label) <= column
    lead = Text.assemble(mark)
    indent = lead.cell_len + column + 2
    lead = Text.assemble(lead, (set_cell_size(label, column) if fits else "", "gm.label"))
    lead = Text.assemble(lead, " " * (indent - lead.cell_len))
    above = [] if fits else _hang(Text.assemble(mark), Text(label, "gm.label"), room)
    alone = Text.assemble(mark, (label, "gm.label"))
    if isinstance(value, Path):
        path = from_home(printable(str(value)))
        if indent + cell_len(path) <= room:
            return [*above, Text.assemble(lead, path)]
        return [*(above or [alone]), *_path(Text("    "), path, room)]
    if isinstance(value, list):
        if indent + max((piece.cell_len for piece in value), default=0) > room:
            above, lead, indent = above or [alone], Text("    "), 4
        lines, line = [*above], Text()
        for piece in value:
            if line.plain and indent + line.cell_len + 3 + piece.cell_len > room:
                lines.append(Text.assemble(lead, line))
                lead, line = Text(" " * indent), Text()
            line = Text.assemble(line, "   " if line.plain else "", piece)
        return [*lines, Text.assemble(lead, line)]
    if isinstance(value, Changed):
        value = Text.assemble(
            (_words(value.old), "gm.label"), " → ", (_words(value.new), "gm.success")
        )
    if isinstance(value, Text):
        text = _clean(value)
    else:
        text = Text(from_home(printable(_one_line(_words(value)))))
    words = _joined(text.plain).split(" ")
    longest = max((cell_len(word) for word in words if _is_whole(word)), default=0)
    if indent + longest > room or room - indent < min(_NARROW_VALUE, text.cell_len):
        # Under its label it has more room, and copies whole.
        return [*(above or [alone]), *_hang(Text("    "), text, room)]
    return [*above, *_hang(lead, text, room)]


def _path(lead: Text, path: str, room: int) -> Lines:
    """A path in one piece, for the terminal to wrap, so that it copies whole."""
    if _IN_MARGIN.search(path.replace(" ", "\0")):
        return _hang(lead, Text(path), room)
    return [Text.assemble(lead, path)]


def _words(value: Value) -> str:
    if value is None or value == "" or value == [] or value == {}:
        return "not set"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, list | tuple | set):
        return ", ".join(map(named, value))
    if isinstance(value, Mapping):
        return ", ".join(f"{key}: {item}" for key, item in value.items())
    return str(value)


def _steps(title: str, steps: Sequence[str | NextStep], room: int) -> Lines:
    only = steps[0] if len(steps) == 1 and not title else None
    if isinstance(only, NextStep):
        heading = _heading(ICONS["Next"], only.description.rstrip(":"), "", room)
        return [*heading, _command(only.command)]
    lines = _heading(ICONS["Next"], title or "Next", "", room)
    for step in steps:
        if isinstance(step, NextStep):
            lines += [*_message(step.description, room), _command(step.command)]
        elif step.startswith("genmaster "):
            lines.append(_command(step))
        else:
            lines += _message(step, room)
    return lines


def _card(card: Card, room: int) -> Lines:
    indent = len(card.label) + 4
    space = max(20, room - indent)
    headline = _wrap(Text(printable(card.headline)), space, break_all=True)
    shown = headline[: card.MAX_HEADLINE_LINES]
    if len(headline) > len(shown):
        shown[-1].truncate(space - 2)
        shown[-1].append(" …")
    lines = []
    for index, piece in enumerate(shown):
        piece.stylize(card.headline_style)
        label = (f"  {card.label}  ", "gm.label") if not index else " " * indent
        lines.append(Text.assemble(label, piece))
    for line in card.lines:
        text = Text(printable(line))
        text.truncate(space, overflow="ellipsis")
        lines.append(Text.assemble(" " * indent, text))
    return lines


def _passages(passages: Sequence[Passage], room: int) -> Lines:
    lines: Lines = []
    for index, passage in enumerate(passages):
        if index and (passage.text is not None or passages[index - 1].text is not None):
            lines.append(Text())
        # The user's names stand here without a bar, so they stay on one line of ours.
        note = f" · {printable(_one_line(passage.note))}" if passage.note else ""
        label = Text.assemble((printable(named(passage.label)), "gm.label"), note)
        lines += _hang(Text("  "), label, room)
        for line in printable(passage.text).split("\n") if passage.text is not None else ():
            # Each piece stands behind the bar, so none can be taken for a line of ours.
            pieces = _wrap(Text(line), max(20, room - 2), break_all=True)
            lines += [Text.assemble(("│ ", "gm.label"), piece) for piece in pieces]
    return lines


# --- Questions and answers ----------------------------------------------------------------------


def answers_beside(longest: int) -> None:
    """Say this first in a command that asks: how long the labels on its page can be."""
    global _guided_labels
    _guided_labels = longest


def heading(kind: Kind) -> None:
    """The questions that follow are about this, and their answers become its facts."""
    global _after_facts
    put([Text(), *_heading(ICONS[kind], kind, "", width())])
    _after_facts = False


def answer(label: str, value: str, note: str = "") -> None:
    """What stays of a question: its answer, as a fact with a mark."""
    global _after_facts
    lines: Lines = [Text()] if _after_facts else []
    _after_facts = False
    mark, room = Text("✓ ", "gm.success"), width()
    value = from_home(printable(_one_line(value)))
    column = _label_column([], room)
    if cell_len(label) <= column:
        lines += _fact(label, Text(value, "gm.strong"), column, room, mark)
        indent = mark.cell_len + column + 2
        if room - indent < _NARROW_VALUE:
            indent = mark.cell_len + 2
    else:
        # A question in a sentence keeps its words.
        asked = Text.assemble((printable(_one_line(label)), "gm.label"), "  ", (value, "gm.strong"))
        lines += _hang(mark, asked, room)
        indent = mark.cell_len
    if note:
        lines += _hang(Text(" " * indent), Text(printable(_one_line(note)), "gm.label"), room)
    put(lines)


# --- What stands outside a part -----------------------------------------------------------------


def say(message: str) -> None:
    """One more sentence under what stands there, such as what came of an answer."""
    put(_message(message, width()))


def list_in_full(names: Iterable[tuple[int, str]]) -> None:
    """Names under their numbers. One without spaces is left to the terminal, so it copies whole."""
    for number, name in names:
        put(_hang(Text(f"  {number}. "), Text(name), width()))


def warn(message: str) -> None:
    """One warning. It stands under an answer, or apart from the facts before it."""
    global _after_facts, _warned
    lines = _message(message, width(), lead=Text("⚠ ", "gm.warning"), style="gm.warning")
    put([Text(), *lines] if _after_facts else lines)
    _after_facts, _warned = False, sum(1 + (line.cell_len - 1) // width() for line in lines)


def lines_to_keep() -> int:
    """A question must not push out of a low window the warning that says why it is asked again."""
    return _warned


def folded(message: str, room: int) -> str:
    """A question's text, broken under itself for a prompt that would break it anywhere."""
    return "\n  ".join(line.plain for line in _wrap(Text(printable(message)), max(20, room)))


def confirm(question: str) -> bool:
    """Ask for a yes in a section of its own. Enter alone means no.

    It ends a page that says what the yes is for, so show that part first. A key pressed before
    the question is not an answer to it.
    """
    global _after_facts
    assert _titled, "a question before its page"
    lines = [Text(), *_hang(Text("? ", "gm.choice"), Text(question, "gm.strong"), width())]
    colours.settle()
    _after_facts = False
    with console().capture() as asked:
        put(lines)
    while True:
        typer.echo(f"{asked.get().rstrip(chr(10))} (y/N)", nl=False)
        colours.drop_early_keys()
        given = typer.prompt("", default="", show_default=False, prompt_suffix=" ")
        # A terminal that answers very late can put its reply before the user's.
        answer = colours.without_answer(given).strip().lower()
        if answer in {"y", "yes"}:
            return True
        if answer in {"n", "no", ""}:
            return False
        typer.echo("Error: invalid input")
