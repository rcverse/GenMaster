"""`run inspect --answers` puts each answer beside the row it came from."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator

SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["include", "exclude"]},
        "reason": {"type": "string"},
    },
    "required": ["decision", "reason"],
    "additionalProperties": False,
}


def _answers(operator: Operator, run: str, *extra: object) -> dict:
    return operator.data("run", "inspect", "demo", run, "--answers", *extra)


@pytest.fixture
def screened(operator: Operator) -> Path:
    """Six rows: three answered, one rejected, one failed, one skipped."""
    replies = {
        "ROW-1": '{"decision": "include", "reason": "Adult trial."}',
        "ROW-2": '{"decision": "exclude", "reason": "Animal study."}',
        "ROW-3": '{"decision": "exclude", "reason": "A review."}',
        "ROW-4": '{"decision": "perhaps", "reason": "Not a choice."}',
        "ROW-6": '{"decision": "include", "reason": "Skipped later."}',
    }
    for marker, text in replies.items():
        fake_provider.SCRIPT[marker] = {"kind": "ok", "text": text}
    fake_provider.SCRIPT["ROW-5"] = {"kind": "http_error", "status": 400, "message": "refused"}
    rows = [[f"ID-{n}", f"ROW-{n}", "" if n == 2 else f"abstract {n}\nline two"]
            for n in range(1, 7)]
    operator.project("demo", [["id", "title", "abstract"], *rows])
    assert operator.recipe("demo", "title", "abstract", schema=SCHEMA).exit_code == 0
    run = operator.run("demo")
    operator.ok("run", "skip", "demo", run.name, "0006", "--reason", "Duplicate")
    return run


def test_answers_come_with_their_rows(operator: Operator, screened: Path) -> None:
    result = _answers(operator, screened.name)

    assert (result["row_count"], result["answered_rows"]) == (6, 3)
    assert result["tallies"] == {"decision": {"exclude": 2, "include": 1}}
    by_job = {row["job_id"]: row for row in result["rows"]}
    assert list(by_job) == [f"{n:04d}" for n in range(1, 7)]
    assert by_job["0001"]["answer"] == {"decision": "include", "reason": "Adult trial."}
    assert by_job["0001"]["source_row_data"]["id"] == "ID-1"
    assert by_job["0001"]["unusable_answer"] is None
    assert (by_job["0004"]["status"], by_job["0004"]["answer"]) == ("failed_validation", None)
    assert "perhaps" in by_job["0004"]["unusable_answer"]
    assert (by_job["0005"]["answer"], by_job["0005"]["unusable_answer"]) == (None, None)
    assert "refused" in by_job["0005"]["last_error"]
    assert (by_job["0006"]["status"], by_job["0006"]["answer"]) == ("skipped", None)


def test_the_screen_shows_cards(operator: Operator, screened: Path) -> None:
    shown = operator.ok("run", "inspect", "demo", screened.name, "--answers").output

    assert "3 of 6 rows have a usable response" in shown
    assert "exclude 2 · include 1" in shown
    lines = [line.rstrip() for line in shown.splitlines()]
    card = lines.index("  0002  exclude · Animal study.")
    assert lines[card + 1:card + 3] == ["        ROW-2", "        (blank)"]
    assert "  0004  [failed_validation]" in lines
    assert "  0005  [failed_request]" in lines
    assert "  0006  [skipped]" in lines
    assert "abstract 1 line two" in shown


def test_one_row_is_shown_in_full(operator: Operator, screened: Path) -> None:
    shown = operator.ok(
        "run", "inspect", "demo", screened.name, "--answers", "--job", "0001"
    ).output
    for text in ("Row 0001", "│ ID-1", "│ line two", "│ Adult trial."):
        assert text in shown, text
    rejected = operator.ok(
        "run", "inspect", "demo", screened.name, "--answers", "--job", "0004"
    ).output
    assert "Not usable" in rejected and "perhaps" in rejected
    only = _answers(operator, screened.name, "--job", "0001")
    assert [row["job_id"] for row in only["rows"]] == ["0001"]
    missing = _answers(operator, screened.name, "--job", "0099")
    assert missing["code"] == "invalid_request"


def test_long_runs_show_twenty_cards_and_say_so(operator: Operator) -> None:
    operator.project("demo", [["title"], *([f"ROW-{n}"] for n in range(1, 24))])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo")

    shown = operator.ok("run", "inspect", "demo", run.name, "--answers").output

    assert "0020  " in shown and "0021  " not in shown
    assert "3 more rows" in shown
    result = _answers(operator, run.name)
    assert len(result["rows"]) == 23
    assert result["rows"][0]["answer"]["response_text"].startswith("summary::")


def test_long_answers_are_not_counted(operator: Operator) -> None:
    fake_provider.SCRIPT["ROW-"] = {"kind": "ok", "text": "The same long paragraph. " * 60}
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo")

    assert _answers(operator, run.name)["tallies"] == {}
    lines = operator.ok("run", "inspect", "demo", run.name, "--answers").output.splitlines()
    # Three lines of each answer, then a mark that there is more.
    assert sum("The same long paragraph." in line for line in lines) == 6
    assert sum(line.rstrip().endswith("…") for line in lines) == 2


def test_an_escape_sequence_in_an_answer_stays_text(operator: Operator) -> None:
    fake_provider.SCRIPT["ROW-1"] = {"kind": "ok", "text": "red \x1b[31mtext"}
    operator.project("demo", [["title"], ["ROW-1 \x1b[2J"]])
    assert operator.recipe("demo", "title").exit_code == 0
    preview = operator.ok("run", "start", "demo", "--dry-run", "--show-row", "1").output
    run = operator.run("demo")

    for output in (
        preview,
        operator.ok("run", "inspect", "demo", run.name, "--answers").output,
        operator.ok("run", "inspect", "demo", run.name, "--answers", "--job", "0001").output,
    ):
        assert "\x1b[31m" not in output and "\x1b[2J" not in output


def test_a_pilot_shows_only_the_rows_it_sent(operator: Operator) -> None:
    operator.project("demo", [["title"], *([f"ROW-{n}"] for n in range(1, 10))])
    assert operator.recipe("demo", "title").exit_code == 0
    pilot = operator.data("run", "start", "demo", "--limit", "2", "--yes")["run_name"]

    shown = operator.ok("run", "inspect", "demo", pilot, "--answers").output

    assert "2 of 9 rows have a usable response" in shown
    assert "0002  " in shown and "0003" not in shown
    assert "7 rows have not been sent yet" in shown
    assert len(_answers(operator, pilot)["rows"]) == 2


def test_a_sample_run_and_an_earlier_answer(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("sample-set", "create", "demo", "pilot", "--rows", "1")
    sample = operator.data(
        "sample", "run", "demo", "--sample-set", "pilot", "--recipe", "summary", "--yes"
    )
    assert _answers(operator, sample["runs"][0]["run_name"])["answered_rows"] == 1

    run = operator.run("demo")
    fake_provider.SCRIPT["ROW-1"] = {"kind": "http_error", "status": 400}
    again = ["run", "resume", "demo", run.name, "--job", "0001", "--rerun-resolved"]
    operator.ok("run", "apply", "--id", operator.preview(*again), "--yes")

    row = _answers(operator, run.name)["rows"][0]
    assert row["earlier_answer"] is True and row["answer"] is not None
    shown = operator.ok("run", "inspect", "demo", run.name, "--answers").output
    assert "response from before a failed rerun" in shown


def test_a_response_accepted_after_a_failed_check_is_not_counted_as_usable(
    operator: Operator,
) -> None:
    fake_provider.SCRIPT["ROW-2"] = {"kind": "ok", "text": "cut sh", "finish_reason": "length"}
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"], ["ROW-3"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo")
    show = ("run", "inspect", "demo", run.name, "--answers")
    assert "2 of 3 rows have a usable response." in operator.ok(*show).output

    operator.ok("run", "accept", "demo", run.name, "0002", "attempt_001", "--reason", "Enough")

    shown = " ".join(operator.ok(*show).output.split())
    assert "2 of 3 rows have a usable response. 1 more was accepted after a failed check." in shown
    assert "cut sh (accepted after a failed check)" in shown
    one = operator.ok(*show, "--job", "0002").output
    assert "Accepted after a failed check" in one and "cut sh" in one
    assert _answers(operator, run.name)["answered_rows"] == 3


def test_an_accepted_response_stays_marked_whatever_came_after(operator: Operator) -> None:
    """The mark follows the attempt the user chose, not the row's latest status."""
    cut = {"kind": "ok", "text": "cut short", "finish_reason": "length"}
    refused = {"kind": "http_error", "status": 400, "message": "refused"}
    for marker in ("ROW-1", "ROW-2", "ROW-3"):
        fake_provider.SCRIPT[marker] = cut
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"], ["ROW-3"], ["ROW-4"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo")

    def accept(job: str) -> None:
        operator.ok("run", "accept", "demo", run.name, job, "attempt_001", "--reason", "Enough")

    def again(job: str, *options: str) -> None:
        plan = operator.preview("run", "resume", "demo", run.name, "--job", job, *options)
        operator.ok("run", "apply", "--id", plan, "--yes")

    accept("0001")
    fake_provider.SCRIPT["ROW-1"] = fake_provider.SCRIPT["ROW-2"] = refused
    again("0001", "--rerun-resolved")  # accepted, then a rerun failed
    again("0002")
    accept("0002")  # a rerun failed, then the first response accepted
    fake_provider.SCRIPT["ROW-3"] = {"kind": "ok", "text": "whole"}
    again("0003")
    accept("0003")  # a rerun passed, and the failed response is preferred

    show = ("run", "inspect", "demo", run.name, "--answers")
    shown = " ".join(operator.ok(*show).output.split())
    assert "1 of 4 rows have a usable response. 3 more were accepted after a failed check." in shown
    assert shown.count("accepted after a failed check)") == 3
    assert "Accepted after a failed check" in operator.ok(*show, "--job", "0003").output
    assert _answers(operator, run.name)["answered_rows"] == 4
    assert set(_answers(operator, run.name)["rows"][0]) == {
        "job_id", "recipe_name", "status", "source_row_data", "answer", "unusable_answer",
        "last_error", "earlier_answer", "sent",
    }


def test_inspection_without_the_option_prints_no_answers(
    operator: Operator, screened: Path
) -> None:
    for extra in ([], ["--job", "0001"]):
        record = operator.records("run", "inspect", "demo", screened.name, *extra)
        assert "Adult trial" not in str(record)


def test_a_row_that_keeps_its_response_is_not_told_as_lost(operator: Operator) -> None:
    fake_provider.SCRIPT["ROW-2"] = {"kind": "http_error", "status": 400, "message": "no"}
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo").name
    fake_provider.SCRIPT["ROW-1"] = {"kind": "http_error", "status": 400, "message": "no"}

    again = ["run", "resume", "demo", run, "--job", "0001", "--rerun-resolved", "--yes"]
    told = "1 row failed and has a chosen response, and 1 failed."
    assert f"⚠ {told}" in operator.ok(*again).output
    for command in (["status"], ["inspect"]):
        assert f"⚠ {told}" in operator.ok("run", *command, "demo", run).output
    job = operator.ok("run", "inspect", "demo", run, "--job", "0001").output
    assert "⚠ Row 0001 failed and has a chosen response." in job
    listed = operator.data("run", "list", "demo")
    assert "answered_failures" not in str(listed), "the JSON output has no new field"


def test_a_label_says_which_run_it_found(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo").name
    operator.ok("run", "label", "demo", run, "pilot check")
    shown = operator.ok("run", "inspect", "demo", "pilot check", "--job", "0001").output
    assert f"Using production run label 'pilot check', which is {run}." in shown


def test_a_recipe_named_after_its_model_keeps_its_model(operator: Operator) -> None:
    operator.project("demo", [["title"]])
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("recipe", "duplicate", "demo", "summary", "stub")
    shown = operator.ok("recipe", "list", "demo").output
    assert "◉ stub\n" in shown and shown.count("Model") == 2
