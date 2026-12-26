"""The commands the skill names for each reading permission print nothing outside it."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import pytest

from tests.e2e import fake_gemini, fake_provider
from tests.e2e.operator_cli import Operator

SKILL = Path(__file__).resolve().parents[2] / "src/genmaster/skills/genmaster/SKILL.md"
MARKER = re.compile(r"(?:ID|TITLE|PRIVATE|RESPONSE|FILE|ROUTE|ERROR)-\d")


def _commands() -> dict[str, list[str]]:
    """The commands in the skill's table of permissions, by its first column."""
    found = {}
    for line in SKILL.read_text().splitlines():
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) == 4 and cells[1].startswith("**") and "`run " in cells[2]:
            found[cells[1].strip("*")] = re.findall(r"`(run [^`]+)`", cells[2])
    return found


def _fields(text: str, command: str) -> list[str]:
    """The fields the skill names for a command, when its `text` may not be read."""
    for line in SKILL.read_text().splitlines():
        cells = [cell.strip() for cell in line.split("|")]
        if len(cells) == 5 and cells[1] == f"**{text}**" and command in cells[2]:
            return re.findall(r"`(\w+)`", cells[3])
    raise AssertionError(f"the skill does not say what to print of {command} without {text}")


def _only(value: Any, names: list[str]) -> dict[str, Any]:
    """The named fields, wherever they sit."""
    found: dict[str, Any] = {}
    for item in value if isinstance(value, list) else [value]:
        if isinstance(item, dict):
            for name, inner in item.items():
                found |= {name: inner} if name in names else _only(inner, names)
    return found


def _without(value: Any, names: list[str]) -> Any:
    if isinstance(value, dict):
        return {name: _without(inner, names) for name, inner in value.items() if name not in names}
    return [_without(item, names) for item in value] if isinstance(value, list) else value


def _shown_preview(operator: Operator, *command: object) -> dict[str, Any]:
    """What a preview may show without file names and recipe values, as the skill's script does."""
    [plan] = [record["data"] for record in operator.records(*command, "--dry-run")
              if record["event"] == "plan"]
    assert MARKER.findall(json.dumps(plan)) != []
    kept = _without(plan, _fields("File names and recipe values", "preview"))
    return {**kept, "rows that would not be sent": len(plan["unsendable_rows"])}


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


@pytest.mark.parametrize("kind", ["start", "one-shot", "sample", "resume"])
def test_a_preview_can_be_shown_without_file_names_and_recipe_values(
    operator: Operator, kind: str
) -> None:
    there = str(operator.write("FILE-1.txt", "x"))
    gone = str(operator.root / "FILE-2.pdf")
    route = "" if kind == "sample" else "ROUTE-3"
    operator.project("demo", [["title", "file", "use"], ["one", there, ""], ["two", gone, ""],
                              ["three", "", route], ["four", there, ""]])
    files = ["--attachment-field", "file"]
    assert operator.recipe("demo", "title", extra=files).exit_code == 0
    if kind != "sample":
        operator.ok("project", "update", "demo", "--default-recipe", "summary",
                    "--recipe-field", "use")
    command: list[object] = ["run", "start", "demo"]
    if kind == "one-shot":
        command = ["run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name",
                   "quick", *operator.recipe_options("title"), *files]
    elif kind == "sample":
        operator.ok("sample-set", "create", "demo", "all", "--rows", "4")
        command = ["sample", "run", "demo", "--sample-set", "all", "--recipe", "summary"]
    elif kind == "resume":
        run = operator.data("run", "start", "demo", "--limit", "3", "--yes")["run_name"]
        command = ["run", "resume", "demo", run]

    shown = _shown_preview(operator, *command)

    assert MARKER.findall(json.dumps(shown)) == []
    assert shown["plan_id"]
    assert shown["rows that would not be sent"] == (2 if kind in {"start", "resume"} else 1)


def test_a_send_that_stops_on_errors_can_be_followed_without_reading_them(
    operator: Operator,
) -> None:
    operator.project("demo", [["title"], *([f"TITLE-{n:02}"] for n in range(1, 15))])
    assert operator.recipe("demo", "title").exit_code == 0
    fake_provider.SCRIPT["TITLE"] = {"kind": "http_error", "status": 400, "message": "ERROR-1"}
    plan_id = operator.preview("run", "start", "demo")

    sent = operator.records("run", "apply", "--id", plan_id, "--yes")[-1]
    status = operator.records("run", "status", "demo", sent["data"]["run_name"])[-1]
    answers = operator.records("run", "inspect", "demo", sent["data"]["run_name"], "--answers")[-1]

    assert "ERROR-1" in json.dumps(sent) and "ERROR-1" in json.dumps(answers)
    shown = _only(sent, _fields("Errors", "run apply"))
    assert (shown["event"], shown["consecutive_failures"]) == ("result", 10)
    assert shown["job_counts"]["failed_request"] >= 10
    assert MARKER.findall(json.dumps(shown)) == []
    assert _only(status, _fields("Errors", "run status"))["next_action"] == "resolve"
    kept = _without(answers, _fields("Errors", "run inspect"))
    assert "ERROR-1" not in json.dumps(kept) and len(kept["data"]["rows"]) >= 10


def test_a_batch_that_was_refused_can_be_followed_without_reading_the_error(
    operator: Operator, batch_run: Path
) -> None:
    fake_gemini.BATCH_CREATE_ERROR = {
        "status": 400, "message": "ERROR-1", "code": "INVALID_ARGUMENT"}
    plan_id = operator.preview("run", "start", "demo", "--batch")

    sent = operator.records("run", "apply", "--id", plan_id, "--yes")[-1]
    run = sent["data"]["run_name"]
    for command, record in (
        ("run apply", sent),
        ("run status", operator.records("run", "status", "demo", run)[-1]),
        ("run batch-collect", operator.records("run", "batch-collect", "demo", run)[-1]),
    ):
        assert "ERROR-1" in json.dumps(record), command
        shown = _only(record, _fields("Errors", command))
        assert shown["batch_state"] == "submission_failed", command
        assert MARKER.findall(json.dumps(shown)) == [], command


def test_one_agreed_row_of_a_batch_does_not_bring_the_error_of_the_batch(
    operator: Operator, batch_run: Path
) -> None:
    fake_gemini.BATCH_CREATE_ERROR = {
        "status": 400, "message": "ERROR-2", "code": "INVALID_ARGUMENT"}
    plan_id = operator.preview("run", "start", "demo", "--batch")
    run = operator.data("run", "apply", "--id", plan_id, "--yes")["run_name"]

    record = operator.records("run", "inspect", "demo", run, "--job", "0001",
                              "--source-column", "title")[-1]

    assert "ERROR-2" in json.dumps(record)
    shown = _only(record, _fields("Errors", "run inspect PROJECT RUN --job JOB"))
    assert shown["inspection"]["job_id"] == "0001"
    assert "ERROR-2" not in json.dumps(shown)


def test_a_refused_preview_is_shown_by_its_code(operator: Operator) -> None:
    operator.project("demo", [["title", "use"], ["one", "ROUTE-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("project", "update", "demo", "--default-recipe", "summary", "--recipe-field", "use")

    refused = operator.records("run", "start", "demo", "--batch", "--dry-run")[-1]

    assert refused["event"] == "error" and "ROUTE-1" in refused["data"]["message"]
    text = " ".join(SKILL.read_text().split())
    assert "a command that ends in an `error` event, the script prints its `code`" in text
    assert _only(refused, ["code"]) == {"code": refused["data"]["code"]}


@pytest.mark.parametrize("later", ["new run", "batch"])
def test_a_row_left_out_of_a_prepared_copy_is_in_no_later_send(
    operator: Operator, batch_run: Path, later: str
) -> None:
    """A skip ends with its run, so the skill puts the copy before every later run."""
    rows = [["title"], ["TITLE-1"], ["TITLE-2"], ["TITLE-3"]]
    address = operator.data("recipe", "show", "demo", "summary")["config"]["generation"]["base_url"]
    gemini = ["--api-format", "gemini", "--base-url", address]
    batch = ["--batch"] if later == "batch" else []
    for name, table in (("study", rows), ("study-kept", rows[:2] + rows[3:])):
        operator.project(name, table)
        assert operator.recipe(name, "title", extra=gemini).exit_code == 0
    pilot = operator.data("run", "start", "study", "--limit", "1", "--yes")["run_name"]
    operator.ok("run", "skip", "study", pilot, "0002", "--reason", "Excluded")

    def rows_of(project: str) -> int:
        plan = operator.records("run", "start", project, *batch, "--dry-run")[0]["data"]
        return plan["invocation_job_count"]

    assert (rows_of("study"), rows_of("study-kept")) == (3, 2)
    intake = " ".join((SKILL.parent / "references/intake.md").read_text().split())
    assert "A skip belongs to that run alone" in intake
    stages = " ".join((SKILL.parent / "references/stages.md").read_text().split())
    assert stages.count("prepared copy") >= 2
