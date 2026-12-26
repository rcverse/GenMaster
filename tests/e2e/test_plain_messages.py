"""What the run list and the run inspection say, in words an operator can use."""

from __future__ import annotations

from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator


def test_an_empty_run_list_counts_the_sample_runs(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    assert "No runs yet." in operator.ok("run", "list", "demo").output

    operator.ok("sample-set", "create", "demo", "pilot", "--rows", "1")
    sample = ["sample", "run", "demo", "--sample-set", "pilot", "--recipe", "summary", "--yes"]
    operator.ok(*sample)
    assert "No full runs yet. 1 sample run." in operator.ok("run", "list", "demo").output
    operator.ok(*sample)
    assert "No full runs yet. 2 sample runs." in operator.ok("run", "list", "demo").output
    assert operator.data("run", "list", "demo") == []

    name = operator.run("demo").name
    listed = operator.ok("run", "list", "demo").output
    assert name in listed and "No full runs" not in listed


def test_inspection_says_whether_a_run_can_be_sent(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo").name
    shown = " ".join(operator.ok("run", "inspect", "demo", run).output.split())
    assert "Can be sent yes" in shown
    assert "dispatch" not in shown


def test_a_run_answered_by_a_dated_model_reports_no_mismatch(operator: Operator) -> None:
    fake_provider.SCRIPT["ROW-1"] = {"kind": "ok", "model": "stub-2026-10-01"}
    fake_provider.SCRIPT["ROW-2"] = {"kind": "ok", "model": "stub-mini"}
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo").name
    first = operator.ok("run", "inspect", "demo", run, "--job", "0001").output
    assert "model stub-2026-10-01" in first and "mismatch" not in first.lower()
    second = operator.ok("run", "inspect", "demo", run, "--job", "0002").output
    assert "sent stub; provider reported stub-mini" in " ".join(second.split())
