"""Reading a run shows only the rows and columns it was asked for. Marked text proves it."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.e2e import fake_gemini, fake_provider
from tests.e2e.operator_cli import Operator


def _rows(count: int) -> list[list[str]]:
    """Every cell names its column and row, so a printed one is easy to find."""
    return [["id", "title", "private"],
            *([f"ID-{n}", f"TITLE-{n}", f"PRIVATE-{n}"] for n in range(1, count + 1))]


def _pilot(operator: Operator, rows: int = 4, limit: int = 2) -> str:
    operator.project("demo", _rows(rows))
    assert operator.recipe("demo", "title").exit_code == 0
    return operator.data("run", "start", "demo", "--limit", str(limit), "--yes")["run_name"]


def _outputs(operator: Operator, *command: object) -> list[str]:
    """The screen and the JSON Lines of one command."""
    return [operator.cli(*command).output,
            operator.cli("--output", "jsonl", *command).output]


def test_answers_leave_out_and_count_rows_never_sent(operator: Operator) -> None:
    run = _pilot(operator)
    command = ["run", "inspect", "demo", run, "--answers"]

    result = operator.data(*command)

    assert [row["job_id"] for row in result["rows"]] == ["0001", "0002"]
    assert (result["row_count"], result["answered_rows"], result["unsent_rows"]) == (4, 2, 2)
    assert result["unsent_statuses"] == {"pending": 2}
    for output in _outputs(operator, *command):
        assert "TITLE-2" in output
        for cell in ("ID-3", "TITLE-3", "PRIVATE-3", "ID-4", "TITLE-4", "PRIVATE-4"):
            assert cell not in output, cell
    assert "2 rows have not been sent yet." in operator.ok(*command).output


def test_a_row_never_sent_is_refused_by_its_job_and_not_printed(operator: Operator) -> None:
    run = _pilot(operator)
    command = ["run", "inspect", "demo", run, "--answers", "--job", "0003"]

    refused = operator.data(*command)

    assert refused["code"] == "invalid_request"
    assert "'0003' was never sent" in refused["message"]
    assert all("-3" not in output for output in _outputs(operator, *command))


def test_rows_that_failed_or_were_skipped_unsent_are_counted_by_what_happened(
    operator: Operator,
) -> None:
    gone = str(operator.root / "gone.pdf")
    operator.project("demo", [["title", "file"], ["TITLE-1", ""], ["TITLE-2", gone],
                              ["TITLE-3", ""], ["TITLE-4", ""]])
    assert operator.recipe("demo", "title", extra=["--attachment-field", "file"]).exit_code == 0
    fake_provider.SCRIPT["TITLE-3"] = {"kind": "http_error", "status": 400, "message": "refused"}
    run = operator.data("run", "start", "demo", "--limit", "3", "--yes")["run_name"]
    operator.ok("run", "skip", "demo", run, "0004", "--reason", "Duplicate")

    result = operator.data("run", "inspect", "demo", run, "--answers")
    shown = " ".join(operator.ok("run", "inspect", "demo", run, "--answers").output.split())

    assert [row["job_id"] for row in result["rows"]] == ["0001", "0003"]
    assert result["unsent_statuses"] == {"failed_request": 1, "skipped": 1}
    assert "1 row failed before it was sent. Run inspect without --answers says why." in shown
    assert "1 row was skipped without being sent." in shown
    assert "TITLE-2" not in shown and "TITLE-4" not in shown


def test_a_row_sent_and_then_skipped_is_still_shown(operator: Operator) -> None:
    run = _pilot(operator)
    operator.ok("run", "skip", "demo", run, "0001", "--reason", "Off topic")

    result = operator.data("run", "inspect", "demo", run, "--answers")

    assert [row["job_id"] for row in result["rows"]] == ["0001", "0002"]
    assert result["unsent_rows"] == 2


@pytest.mark.parametrize("state", ["FAILED", "EXPIRED", "CANCELLED"])
def test_rows_of_an_ended_batch_were_sent_and_may_have_cost_money(
    operator: Operator, batch_run: Path, state: str
) -> None:
    show = ["run", "inspect", "demo", batch_run.name, "--answers"]
    waiting = operator.ok(*show).output
    assert "2 rows are in a Gemini batch whose responses are not saved yet." in waiting
    assert "not been sent" not in waiting
    one = operator.ok(*show, "--job", "0001").output
    assert "whose responses are not saved yet" in one and "charged" not in one

    fake_gemini.end_batches(f"JOB_STATE_{state}")
    operator.cli("run", "batch-collect", "demo", batch_run.name)

    result = operator.data(*show)
    assert (len(result["rows"]), result["unsent_rows"]) == (2, 0)
    shown = operator.ok(*show).output
    assert "2 rows were in a Gemini batch that gave no response for them." in shown
    assert "Google may have charged" in shown
    assert "not been sent" not in shown
    one = " ".join(operator.ok(*show, "--job", "0001").output.split())
    assert "1 row was in a Gemini batch that gave no response for it." in one
    assert "Google may have charged for it." in one

    resume = ["run", "resume", "demo", batch_run.name]
    [plan] = [record["data"] for record in operator.records(*resume, "--dry-run")
              if record["event"] == "plan"]
    assert plan["possibly_billed_count"] == 2
    assert "2 of 2 rows may already have cost money" in operator.ok(*resume, "--dry-run").output

    operator.ok("run", "apply", "--id", plan["plan_id"], "--yes")
    [again] = [record["data"] for record in operator.records(
        "run", "apply", "--id", plan["plan_id"], "--dry-run") if record["event"] == "plan"]
    assert again["applied"] is True
    for fact in ("possibly_billed_count", "failure_reason_counts", "replay_counts", "job_counts"):
        assert again[fact] == plan[fact], fact


def test_rows_of_a_refused_batch_were_never_sent(operator: Operator, batch_run: Path) -> None:
    fake_gemini.BATCH_CREATE_ERROR = {
        "status": 400, "message": "no batches here", "code": "INVALID_ARGUMENT"
    }
    plan_id = operator.preview("run", "start", "demo", "--batch")
    run = operator.data("run", "apply", "--id", plan_id, "--yes")["run_name"]
    assert operator.data("run", "status", "demo", run)["summary"]["run_state"] != "submitted"

    result = operator.data("run", "inspect", "demo", run, "--answers")
    [plan] = [record["data"] for record in operator.records(
        "run", "resume", "demo", run, "--dry-run") if record["event"] == "plan"]

    assert (result["rows"], result["unsent_rows"]) == ([], 2)
    assert plan["possibly_billed_count"] == 0



@pytest.fixture
def filed(operator: Operator) -> str:
    """One finished row that sends `title` and `paper`, beside `private` and `scan`."""
    paper, scan = (str(operator.write(f"{name}.txt", name)) for name in ("PAPER", "SCAN"))
    operator.project("demo", [["id", "title", "private", "paper", "scan"],
                              ["ID-1", "TITLE-1", "PRIVATE-1", paper, scan]])
    files = ["--attachment-field", "paper", "--attachment-field", "scan"]
    assert operator.recipe("demo", "title", extra=files).exit_code == 0
    fake_provider.SCRIPT["TITLE-1"] = {"kind": "ok", "text": "ANSWER"}
    return operator.run("demo").name


@pytest.mark.parametrize("reading", [["--answers"], ["--answers", "--job", "0001"],
                                     ["--job", "0001"]])
def test_only_the_chosen_columns_are_shown(
    operator: Operator, filed: str, reading: list[str]
) -> None:
    command = ["run", "inspect", "demo", filed, *reading,
               "--source-column", "id", "--source-column", "paper"]

    for output in _outputs(operator, *command):
        assert "TITLE-1" not in output and "PRIVATE-1" not in output and "SCAN" not in output
    screen, record = _outputs(operator, *command)
    assert "ID-1" in record and "PAPER.txt" in record
    if "--answers" in reading:
        assert "ID-1" in screen and "PAPER.txt" in screen and "ANSWER" in screen
    shown = operator.data(*command)
    row = shown["rows"][0] if "--answers" in reading else shown["inspection"]
    assert list(row["source_row_data"]) == ["id", "paper"]
    if "sent" in row:
        assert row["sent"] == {"paper": "PAPER.txt"}


def test_a_file_belongs_to_its_column_and_not_to_text_that_matches_it(operator: Operator) -> None:
    paper = operator.write("PAPER.txt", "PAPER")
    operator.project("demo", [["title", "note", "paper"],
                              ["TITLE-1", str(paper), f"{paper.parent}//PAPER.txt"]])
    extra = ["--attachment-field", "paper"]
    assert operator.recipe("demo", "title", extra=extra).exit_code == 0
    run = operator.run("demo").name

    def files(column: str) -> list[str]:
        job = operator.data("run", "inspect", "demo", run, "--job", "0001",
                            "--source-column", column)["inspection"]
        return [item["display_name"] for item in job["attempts"][0]["attachments"]]

    assert files("paper") == ["PAPER.txt"]
    assert files("note") == []


def test_columns_can_be_chosen_for_a_row_whose_recipe_does_not_exist(operator: Operator) -> None:
    operator.project("demo", [["title", "use"], ["TITLE-1", "missing"]])
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("project", "update", "demo", "--default-recipe", "summary", "--recipe-field", "use")
    run = operator.data("run", "start", "demo", "--yes")["run_name"]

    job = operator.data("run", "inspect", "demo", run, "--job", "0001",
                        "--source-column", "title")["inspection"]

    assert job["source_row_data"] == {"title": "TITLE-1"}


def test_a_batch_record_holds_no_text_of_its_requests(
    operator: Operator, batch_run: Path
) -> None:
    run = batch_run.name
    for command in (["run", "status", "demo", run], ["run", "batch-collect", "demo", run],
                    ["run", "inspect", "demo", run],
                    ["run", "inspect", "demo", run, "--answers", "--job", "0001"],
                    ["run", "inspect", "demo", run, "--job", "0001", "--source-column", "title"]):
        printed = operator.cli("--output", "jsonl", *command).output
        assert "ROW-2" not in printed, command
        assert "ROW-1" not in printed or "--job" in command
    manifest = operator.data("run", "status", "demo", run)["reconciliation"]["manifest"]
    assert [item["job_id"] for item in manifest["requests"]] == ["0001", "0002"]
    assert manifest["requests"][0]["request_text"] is None


def test_a_batch_record_holds_no_file_name_and_no_prompt(
    operator: Operator, batch_run: Path
) -> None:
    address = operator.data("recipe", "show", "demo", "summary")["config"]["generation"]["base_url"]
    operator.project("filed", [["title", "file"], ["ROW-1", str(operator.write("PAPER.txt", "x"))]])
    options = ["--api-format", "gemini", "--base-url", address, "--attachment-field", "file"]
    assert operator.recipe("filed", "title", extra=options).exit_code == 0
    run = operator.data("run", "start", "filed", "--batch", "--yes")["run_name"]

    [stored] = [path.read_text() for path in
                (operator.workspace / "projects/filed/runs" / run).glob("events.jsonl")]
    printed = operator.cli("--output", "jsonl", "run", "status", "filed", run).output

    assert "PAPER" in stored and "Summarise the row." in stored
    assert "PAPER" not in printed and "Summarise the row." not in printed


def test_one_row_says_nothing_of_what_other_rows_answered(operator: Operator) -> None:
    for number in (1, 2, 3):
        text = "MINE" if number == 1 else "OTHER"
        fake_provider.SCRIPT[f"TITLE-{number}"] = {"kind": "ok", "text": text}
    run = _pilot(operator, rows=3, limit=3)
    command = ["run", "inspect", "demo", run, "--answers"]

    assert operator.data(*command)["tallies"] == {"response_text": {"OTHER": 2, "MINE": 1}}
    result = operator.data(*command, "--job", "0001")

    assert (result["tallies"], result["row_count"], result["answered_rows"]) == ({}, 3, 3)
    assert all("OTHER" not in output for output in _outputs(operator, *command, "--job", "0001"))


def test_without_the_option_every_column_is_shown(operator: Operator, filed: str) -> None:
    row = operator.data("run", "inspect", "demo", filed, "--answers")["rows"][0]
    job = operator.data("run", "inspect", "demo", filed, "--job", "0001")["inspection"]

    assert list(row["source_row_data"]) == ["id", "title", "private", "paper", "scan"]
    assert list(job["source_row_data"]) == list(row["source_row_data"])
    assert len(job["attempts"][0]["attachments"]) == 2


@pytest.mark.parametrize("reading", [["--answers"], ["--job", "0001"]])
def test_an_unknown_column_is_refused_with_the_names_there_are(
    operator: Operator, filed: str, reading: list[str]
) -> None:
    refused = operator.data("run", "inspect", "demo", filed, *reading, "--source-column", "Title")

    assert refused["code"] == "invalid_request"
    assert "'Title'" in refused["message"]
    assert "id, title, private, paper, scan" in refused["message"]
    assert "-1" not in str(refused)


def test_choosing_columns_needs_something_that_shows_them(operator: Operator, filed: str) -> None:
    refused = operator.cli("run", "inspect", "demo", filed, "--source-column", "id")

    assert refused.exit_code != 0
    assert "--answers or --job" in " ".join(refused.output.split())


@pytest.mark.parametrize("kind", ["start", "one-shot", "sample", "resume"])
def test_a_shown_request_names_unsent_columns_without_their_text(
    operator: Operator, kind: str
) -> None:
    run = _pilot(operator, rows=2, limit=1)
    operator.ok("sample-set", "create", "demo", "all", "--rows", "2")
    command: list[object] = {
        "start": ["run", "start", "demo"],
        "sample": ["sample", "run", "demo", "--sample-set", "all", "--recipe", "summary"],
        "one-shot": ["run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name",
                     "x", *operator.recipe_options("title")],
        "resume": ["run", "resume", "demo", run],
    }[kind]
    command += ["--dry-run", "--show-row", "2"]

    for output in _outputs(operator, *command):
        assert "TITLE-2" in output and "private" in output
        assert "PRIVATE-" not in output and "ID-" not in output
    [shown] = next(record["data"]["shown_requests"] for record in operator.records(*command)
                   if "shown_requests" in record["data"])
    assert shown["source_row_data"] == {"title": "TITLE-2"}
    assert shown["columns_not_sent"] == ["id", "private"]
