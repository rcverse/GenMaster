"""The commands the skill names for each reading permission print nothing outside it."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator

SKILL = Path(__file__).resolve().parents[2] / "src/genmaster/skills/genmaster/SKILL.md"
MARKER = re.compile(r"(?:ID|TITLE|PRIVATE|RESPONSE)-\d")


def _commands() -> dict[str, list[str]]:
    """The commands in the skill's table of permissions, by its first column."""
    found = {}
    for line in SKILL.read_text().splitlines():
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) == 4 and cells[1].startswith("**") and "`run " in cells[2]:
            found[cells[1].strip("*")] = re.findall(r"`(run [^`]+)`", cells[2])
    return found


@pytest.fixture
def pilot(operator: Operator) -> str:
    """Three of four rows sent: one good response, one the schema refuses, one failed unsent."""
    gone = str(operator.root / "gone.pdf")
    operator.project("demo", [["id", "title", "private", "file"],
                              *([f"ID-{n}", f"TITLE-{n}", f"PRIVATE-{n}", gone if n == 3 else ""]
                                for n in range(1, 5))])
    schema = {"type": "object", "properties": {"label": {"type": "string", "enum": ["RESPONSE-1"]}},
              "required": ["label"], "additionalProperties": False}
    for number in (1, 2):
        fake_provider.SCRIPT[f"TITLE-{number}"] = {
            "kind": "ok", "text": f'{{"label": "RESPONSE-{number}"}}'}
    files = ["--attachment-field", "file"]
    assert operator.recipe("demo", "title", schema=schema, extra=files).exit_code == 0
    started = operator.data("run", "start", "demo", "--limit", "3", "--yes")
    return Path(started["run_path"]).name


@pytest.mark.parametrize("permission, allowed", [
    ("Column names, or counts only", set()),
    ("Chosen rows", {"ID-1", "TITLE-1", "PRIVATE-1", "RESPONSE-1"}),
    ("Chosen columns of chosen rows", {"ID-1", "RESPONSE-1"}),
    ("Chosen columns of every row", {"ID-1", "ID-2", "RESPONSE-1", "RESPONSE-2"}),
])
def test_the_commands_for_a_permission_print_nothing_outside_it(
    operator: Operator, pilot: str, permission: str, allowed: set[str]
) -> None:
    commands = _commands()[permission]
    words = {"PROJECT": "demo", "RUN": pilot, "RECIPE": "summary", "JOB": "0001", "COLUMN": "id"}

    printed: set[str] = set()
    for command in commands:
        args = [words.get(word, word) for word in command.split()]
        for output in ([], ["--output", "jsonl"]):
            result = operator.cli(*output, *args)
            assert result.exit_code == 0, result.output
            printed |= set(MARKER.findall(result.output))

    assert printed == allowed


def test_the_last_line_of_a_send_holds_no_row_text(operator: Operator, pilot: str) -> None:
    plan_id = operator.preview("run", "resume", "demo", pilot)

    sent = operator.cli("--output", "jsonl", "run", "apply", "--id", plan_id, "--yes")

    assert len(fake_provider.CALLS) > 2
    assert "read only the last line" in SKILL.read_text().replace("\n  ", " ")
    assert MARKER.findall(sent.output) != []
    assert MARKER.findall(sent.output.splitlines()[-1]) == []
