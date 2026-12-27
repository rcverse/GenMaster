"""A preview says what applying it will do, driven through the CLI against the loopback stub."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator

ROWS = [["id", "title"], *([str(n), f"ROW-{n}"] for n in range(1, 13))]


def _plan(operator: Operator, *command: object) -> dict:
    records = operator.records(*command, "--dry-run")
    assert records[0]["event"] == "plan", records
    return records[0]["data"]


def _attachments(operator: Operator) -> list[list[str]]:
    present = operator.write("here.txt", "content")
    return [
        ["id", "file"],
        ["1", str(present)],
        ["2", str(operator.root / "gone.pdf")],
        ["3", "papers/relative.pdf"],
        ["4", ""],
    ]


def test_every_preview_names_the_rows_that_will_fail_unsent(operator: Operator) -> None:
    operator.project("demo", _attachments(operator))
    files = ["--attachment-field", "file"]
    assert operator.recipe("demo", extra=files).exit_code == 0
    operator.ok("sample-set", "create", "demo", "all", "--rows", "4")
    one_shot = ["run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name", "x"]
    commands = {
        "start": ["run", "start", "demo"],
        "sample": ["sample", "run", "demo", "--sample-set", "all", "--recipe", "summary"],
        "one-shot": [*one_shot, *operator.recipe_options(), *files],
    }
    expected = {
        "0002": "file not found: gone.pdf (column file)",
        "0003": "not a full path: relative.pdf (column file)",
        "0004": "nothing to send, because every file column is blank",
    }

    for name, command in commands.items():
        rows = _plan(operator, *command)["unsendable_rows"]
        assert {row["row"]: row["reason"] for row in rows} == expected, name
        shown = operator.ok(*command, "--dry-run").output
        assert "3 rows, without being sent" in shown, name
        assert "0002: file not found: gone.pdf (column file)" in shown, name
        assert str(operator.root / "gone.pdf") not in shown, name
    assert [r["row"] for r in _plan(operator, *commands["start"], "--limit", 2)[
        "unsendable_rows"]] == ["0002"]

    run = operator.run("demo")
    assert len(fake_provider.CALLS) == 1
    counts = operator.data("run", "status", "demo", run.name)["summary"]["job_counts"]
    assert counts == {"completed": 1, "failed_request": 3}
    (operator.root / "gone.pdf").write_text("found")
    resumed = _plan(operator, "run", "resume", "demo", run.name)
    assert [row["row"] for row in resumed["unsendable_rows"]] == ["0003", "0004"]


def test_a_preview_names_the_rows_whose_recipe_does_not_exist(operator: Operator) -> None:
    operator.project("demo", [["title", "use"], ["ROW-1", ""], ["ROW-2", "missing"]])
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("project", "update", "demo", "--default-recipe", "summary",
                "--recipe-field", "use")

    [row] = _plan(operator, "run", "start", "demo")["unsendable_rows"]

    assert (row["row"], row["recipe_name"]) == ("0002", "missing")
    assert row["reason"] == "the project has no recipe named missing"


def test_a_preview_with_nothing_wrong_says_nothing(operator: Operator) -> None:
    operator.project("demo", ROWS)
    assert operator.recipe("demo", "title").exit_code == 0

    assert _plan(operator, "run", "start", "demo")["unsendable_rows"] == []
    assert "Will fail" not in operator.ok("run", "start", "demo", "--dry-run").output


def test_a_stale_sample_set_is_refused_before_a_preview_is_saved(operator: Operator) -> None:
    root = operator.project("demo", ROWS)
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("sample-set", "create", "demo", "pilot", "--rows", "3")
    command = ["sample", "run", "demo", "--sample-set", "pilot", "--recipe", "summary"]
    saved = operator.preview(*command)
    before = (operator.workspace / "plans" / f"{saved}.jsonl").read_bytes()
    source = root / "inputs/source.csv"
    source.write_text(source.read_text() + "13,ROW-13\n")

    for attempt in ([*command, "--dry-run"], ["run", "apply", "--id", saved, "--yes"]):
        refused = operator.data(*attempt)
        assert "sample set 'pilot'" in refused["message"].lower(), attempt
        assert "sample-set create" in refused["message"], attempt
    assert (operator.workspace / "plans" / f"{saved}.jsonl").read_bytes() == before
    assert fake_provider.CALLS == []


def test_a_limited_one_shot_counts_the_whole_file(operator: Operator) -> None:
    operator.project("demo", ROWS)
    command = ["run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name", "x"]
    command += [*operator.recipe_options("title"), "--limit", "2"]

    plan = _plan(operator, *command)

    assert (plan["row_count"], plan["source_row_count"]) == (2, 12)
    assert "the first 2 of 12, from demo.csv" in operator.ok(*command, "--dry-run").output


@pytest.mark.parametrize("kind", ["start", "one-shot", "sample", "resume"])
def test_previewing_an_applied_id_describes_what_was_done(operator: Operator, kind: str) -> None:
    operator.project("demo", ROWS)
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("sample-set", "create", "demo", "pilot", "--rows", "2")
    one_shot = ["run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name", "x"]
    command = {
        "start": ["run", "start", "demo"],
        "one-shot": [*one_shot, *operator.recipe_options("title")],
        "sample": ["sample", "run", "demo", "--sample-set", "pilot", "--recipe", "summary"],
    }.get(kind)
    if command is None:
        run = Path(operator.data("run", "start", "demo", "--limit", "2", "--yes")["run_path"])
        command = ["run", "resume", "demo", run.name]
    plan_id = operator.preview(*command)
    operator.ok("run", "apply", "--id", plan_id, "--yes")
    sent = len(fake_provider.CALLS)

    shown = operator.ok("run", "apply", "--id", plan_id, "--dry-run").output

    assert "already applied" in shown
    assert "sends nothing" in shown
    assert "(new)" not in shown and "Sending" not in shown and "Creates" not in shown
    assert "No key found" not in shown
    assert "To run exactly this" not in shown
    assert len(fake_provider.CALLS) == sent


def test_the_printed_apply_line_works_where_it_was_printed(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    import shlex

    operator.project("demo", ROWS[:2])
    assert operator.recipe("demo", "title").exit_code == 0

    line = operator.ok("run", "start", "demo", "--dry-run").output.strip().splitlines()[-1]
    assert line.endswith(" --yes")
    words = shlex.split(line)
    assert words[1:3] == ["--workspace", str(operator.workspace.resolve())]
    operator.ok(*words[3:])
    assert len(fake_provider.CALLS) == 1

    # A person at a terminal is asked instead, so their line does not approve in advance.
    monkeypatch.setattr("genmaster.cli.interaction.stdin_is_interactive", lambda: True)
    from typer.testing import CliRunner

    from genmaster.cli.app import app

    shown = CliRunner().invoke(
        app, ["--workspace", str(operator.workspace), "run", "start", "demo", "--dry-run"],
        env={"TEST_KEY": "dummy", "COLUMNS": "200", "TERM": "dumb"},
    ).output
    assert "--yes" not in shown.strip().splitlines()[-1]


def test_the_saved_preview_and_the_shown_one_carry_the_same_line(operator: Operator) -> None:
    operator.project("demo", ROWS[:2])
    assert operator.recipe("demo", "title").exit_code == 0

    plan = _plan(operator, "run", "start", "demo")

    saved = json.loads(Path(plan["plan_path"]).read_text())
    assert saved["forecast"]["data"]["execution_line"] == plan["execution_line"]
    assert plan["execution_line"].endswith(" --yes")


SCHEMA = {
    "type": "object",
    "properties": {
        "decision": {"type": "string", "enum": ["include", "exclude"]},
        "reason": {"type": "string"},
    },
    "required": ["decision"],
    "additionalProperties": False,
}


def _shown(operator: Operator, *command: object) -> dict:
    [shown] = _plan(operator, *command)["shown_requests"]
    return shown


def _sent(run: Path, job: str) -> dict:
    events = [json.loads(line) for line in (run / "events.jsonl").read_text().splitlines()]
    return next(e["data"] for e in events if e["event"] == "prepared" and e["job_id"] == job)


def test_show_row_prints_exactly_what_the_run_then_sends(operator: Operator) -> None:
    attached = operator.write("notes.txt", "file content")
    operator.project(
        "demo", [["id", "title", "note", "file"], ["7", "ROW-1", "", str(attached)]]
    )
    extra = ["--attachment-field", "file", "--schema-mode", "schema-in-prompt"]
    assert operator.recipe(
        "demo", "title", "note", schema=SCHEMA, extra=extra
    ).exit_code == 0

    shown = _shown(operator, "run", "start", "demo", "--show-row", "1")
    human = operator.ok("run", "start", "demo", "--dry-run", "--show-row", "0001").output
    sent = _sent(operator.run("demo"), "0001")

    assert shown["instructions"] == sent["system_instruction"]
    assert "matches this JSON Schema" in shown["instructions"]
    assert shown["message"] == sent["request_text"]
    assert shown["files"] == [
        {"column": "file", "name": "notes.txt", "mime_type": "text/plain"}
    ]
    assert (shown["row"], shown["recipe_name"], shown["problem"]) == ("0001", "summary", None)
    assert shown["blank_columns"] == ["note"]
    assert shown["columns_not_sent"] == ["id"]
    assert shown["schema"] == SCHEMA
    for text in ("Request · row 0001 of 1", "Summarise the row.", "│ ROW-1", "notes.txt",
                 "Blank in this row: note", "decision: include | exclude", "Not sent · id"):
        assert text in human, text


def test_show_row_text_is_never_saved(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1 private words"]])
    assert operator.recipe("demo", "title").exit_code == 0

    plan = _plan(operator, "run", "start", "demo", "--show-row", "1")

    assert "private words" in json.dumps(plan)
    saved = Path(plan["plan_path"]).read_text()
    assert "private words" not in saved
    assert "show_row" not in json.loads(saved)["arguments"]
    assert "shown_requests" not in _plan(operator, "run", "start", "demo")
    operator.ok("run", "apply", "--id", plan["plan_id"], "--yes")
    assert len(fake_provider.CALLS) == 1


def test_show_row_works_on_every_preview(operator: Operator) -> None:
    operator.project("demo", ROWS)
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("recipe", "duplicate", "demo", "summary", "second")
    operator.ok("sample-set", "create", "demo", "pilot", "--rows", "3", "--seed", "4")

    sample = _plan(operator, "sample", "run", "demo", "--sample-set", "pilot",
                   "--recipe", "summary", "--recipe", "second", "--show-row", "2")
    assert [item["recipe_name"] for item in sample["shown_requests"]] == ["summary", "second"]
    chosen = operator.data("sample-set", "show", "demo", "pilot")
    index = chosen["manifest"]["selected_row_indices"][1]
    assert sample["shown_requests"][0]["message"] == f"<TITLE>\nROW-{index + 1}\n</TITLE>"
    assert sample["shown_requests"][0]["source_row"] == index + 1

    one_shot = ["run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name", "x"]
    shown = _shown(operator, *one_shot, *operator.recipe_options("title"), "--show-row", "12")
    assert "ROW-12" in shown["message"]
    assert shown["instructions"] == "Summarise the row."

    run = Path(operator.data("run", "start", "demo", "--limit", "2", "--yes")["run_path"])
    (run.parents[1] / "recipes/summary/system_prompt.txt").write_text("Edited since.")
    resumed = _shown(operator, "run", "resume", "demo", run.name, "--show-row", "3")
    assert resumed["instructions"] == "Summarise the row."
    assert "ROW-3" in resumed["message"]


def test_show_row_follows_a_customised_template_and_a_per_row_recipe(operator: Operator) -> None:
    operator.project("demo", [["title", "use"], ["ROW-1", ""], ["ROW-2", "custom"]])
    assert operator.recipe("demo", "title").exit_code == 0
    template = operator.write("template.txt", "Read {title} {{closely}}.")
    created = operator.cli(
        "recipe", "create", "demo", "custom", "--prompt-mode", "customized",
        "--prompt-user", template, *operator.recipe_options("title")[4:],
    )
    assert created.exit_code == 0, created.output
    operator.ok("project", "update", "demo", "--default-recipe", "summary",
                "--recipe-field", "use")

    shown = _shown(operator, "run", "start", "demo", "--show-row", "2")

    assert (shown["recipe_name"], shown["message"]) == ("custom", "Read ROW-2 {closely}.")
    assert shown["instructions"] is None


@pytest.mark.parametrize(
    ("row", "reason"),
    [("13", "sends rows 0001 to 0012"), ("0", "sends rows"), ("x", "row number")],
)
def test_show_row_refuses_a_row_the_preview_does_not_send(
    operator: Operator, row: str, reason: str
) -> None:
    operator.project("demo", ROWS)
    assert operator.recipe("demo", "title").exit_code == 0

    refused = operator.data("run", "start", "demo", "--dry-run", "--show-row", row)

    assert refused["code"] == "invalid_request"
    assert reason in refused["message"]
    assert not (operator.workspace / "plans").exists()


def test_show_row_says_when_the_row_will_not_be_sent(operator: Operator) -> None:
    operator.project("demo", _attachments(operator))
    assert operator.recipe("demo", "id", extra=["--attachment-field", "file"]).exit_code == 0

    shown = _shown(operator, "run", "start", "demo", "--show-row", "2")

    assert "missing" in shown["problem"]
    assert "<ID>\n2\n</ID>" in shown["message"]
    human = operator.ok("run", "start", "demo", "--dry-run", "--show-row", "2").output
    assert "will fail without being sent" in human


def test_a_key_that_only_later_rows_need_is_said_first(operator: Operator) -> None:
    operator.project("demo", [["title", "with"], ["ROW-1", ""], ["ROW-2", "second"]])
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("recipe", "duplicate", "demo", "summary", "second")
    operator.ok("recipe", "update", "demo", "second", "--api-key-env", "ABSENT_KEY")
    chosen = ["--default-recipe", "summary", "--recipe-field", "with"]
    operator.ok("project", "update", "demo", *chosen)

    shown = operator.ok("run", "start", "demo", "--limit", 1, "--dry-run").output

    sentence = " ".join(shown.splitlines()[2].split())
    assert sentence.startswith("⚠ This cannot start: ABSENT_KEY is missing. With it, 1 of 2 rows")
    assert "Will not start" in shown


def test_the_first_line_names_only_a_service_that_gets_a_row(operator: Operator) -> None:
    rows = [["title", "file", "with"], ["ROW-1", "", "summary"], ["ROW-2", "/none.txt", "second"]]
    operator.project("demo", rows)
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("recipe", "duplicate", "demo", "summary", "second")
    other = ["--base-url", "http://127.0.0.1:9/v1", "--attachment-field", "file"]
    operator.ok("recipe", "update", "demo", "second", *other)
    chosen = ["--default-recipe", "summary", "--recipe-field", "with"]
    operator.ok("project", "update", "demo", *chosen)

    shown = operator.ok("run", "start", "demo", "--dry-run").output
    here = operator.base_url.split("/")[2]
    assert f"⚠ 1 request would be sent to {here}, and 1 row would fail" in shown
    assert "http://127.0.0.1:9/v1" in shown, "the facts still have both"

    plan = operator.preview("run", "start", "demo")
    run = Path(operator.data("run", "apply", "--id", plan, "--yes")["run_path"])
    # A resume of the failed row alone cannot tell, and names no service it is not sure of.
    again = operator.ok("run", "resume", "demo", run.name, "--rerun-resolved", "--dry-run").output
    assert "⚠ 1 request would be sent, and 1 row would fail" in again
