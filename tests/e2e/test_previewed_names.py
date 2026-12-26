"""A run gets the name its preview showed, and that name never costs a second send."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

import pytest

from genmaster.app import runs
from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator


@pytest.fixture
def demo(operator: Operator) -> Operator:
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    return operator


def _preview(operator: Operator, *command: object) -> dict[str, Any]:
    records = operator.records(*command, "--dry-run")
    return next(item["data"] for item in records if item["event"] == "plan")


def _apply(operator: Operator, plan: dict[str, Any]) -> dict[str, Any]:
    return operator.data("run", "apply", "--id", plan["plan_id"], "--yes")


def _applied_runs(operator: Operator, plan: dict[str, Any]) -> list[str]:
    lines = (operator.workspace / "plans" / f"{plan['plan_id']}.jsonl").read_text().splitlines()
    [applied] = [item for item in map(json.loads, lines) if item["event"] == "applied"]
    return [Path(root).name for root in applied["runs"]]


def test_a_run_gets_the_name_its_preview_showed(demo: Operator) -> None:
    plan = _preview(demo, "run", "start", "demo")
    time.sleep(1.1)  # The clock that names runs has moved on.
    applied = _apply(demo, plan)
    assert applied["run_name"] == plan["run_name"]
    assert Path(applied["run_path"]).name == plan["run_name"]
    assert plan["run_name"] in applied["log_path"]


def test_a_one_shot_gets_the_project_and_run_its_preview_showed(operator: Operator) -> None:
    data = operator.write("data.csv", "title\nROW-1\n")
    options = operator.recipe_options("title")
    plan = _preview(operator, "run", "one-shot", "--data", data, "--recipe-name", "x", *options)
    applied = _apply(operator, plan)
    assert applied["project_name"] == plan["project_name"]
    assert applied["run"]["run_name"] == plan["run_name"]


def test_sample_runs_get_the_names_their_preview_showed(demo: Operator) -> None:
    demo.ok("recipe", "duplicate", "demo", "summary", "second")
    demo.ok("sample-set", "create", "demo", "pilot", "--rows", "1")
    recipes = ["--recipe", "summary", "--recipe", "second"]
    plan = _preview(demo, "sample", "run", "demo", "--sample-set", "pilot", *recipes)
    applied = _apply(demo, plan)
    shown = plan["planned_run_names"]
    assert [item["run_name"] for item in applied["runs"]] == [shown["summary"], shown["second"]]


def test_two_previews_of_the_same_second_are_two_runs_each_sent_once(
    demo: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runs, "utc_timestamp", lambda: "20261227-010000")
    first, second = (_preview(demo, "run", "start", "demo") for _ in range(2))
    assert first["run_name"] == second["run_name"]

    # The later preview first: the names go by who applies, the records by who owns the run.
    names = {plan["plan_id"]: _apply(demo, plan)["run_name"] for plan in (second, first)}
    assert names[second["plan_id"]] == "summary-production-20261227-010000"
    assert names[first["plan_id"]] == "summary-production-20261227-010000-2"
    assert len(fake_provider.CALLS) == 4
    for plan in (first, second):
        assert _applied_runs(demo, plan) == [names[plan["plan_id"]]]
        again = _apply(demo, plan)
        assert (again["run_name"], again["request_reused"]) == (names[plan["plan_id"]], True)
    assert len(fake_provider.CALLS) == 4


def test_the_applied_preview_shows_the_number_it_added(demo: Operator) -> None:
    plan = _preview(demo, "run", "start", "demo")
    (demo.workspace / "projects/demo/runs" / plan["run_name"]).mkdir(parents=True)
    records = demo.records("run", "apply", "--id", plan["plan_id"], "--yes")
    shown = next(item["data"] for item in records if item["event"] == "plan")
    numbered = f"{plan['run_name']}-2"
    assert shown["run_name"] == records[-1]["data"]["run_name"] == numbered
    assert numbered in shown["log_path"]


def test_a_taken_sample_name_is_settled_before_the_send_is_recorded(demo: Operator) -> None:
    demo.ok("sample-set", "create", "demo", "pilot", "--rows", "1")
    plan = _preview(demo, "sample", "run", "demo", "--sample-set", "pilot", "--recipe", "summary")
    name = plan["planned_run_names"]["summary"]
    (demo.workspace / "projects/demo/runs" / name).mkdir(parents=True)
    applied = _apply(demo, plan)
    assert [item["run_name"] for item in applied["runs"]] == [f"{name}-2"]
    assert _applied_runs(demo, plan) == [f"{name}-2"]


def test_a_taken_one_shot_project_gets_a_number(operator: Operator) -> None:
    data = operator.write("data.csv", "title\nROW-1\n")
    options = operator.recipe_options("title")
    plan = _preview(operator, "run", "one-shot", "--data", data, "--recipe-name", "x", *options)
    taken = operator.workspace / "projects" / plan["project_name"]
    taken.mkdir(parents=True)
    applied = _apply(operator, plan)
    assert applied["project_name"] == f"{plan['project_name']}-2"
    assert list(taken.iterdir()) == []


def test_a_name_that_leaves_the_runs_folder_is_refused(demo: Operator) -> None:
    plan = _preview(demo, "run", "start", "demo")
    path = demo.workspace / "plans" / f"{plan['plan_id']}.jsonl"
    record = json.loads(path.read_text())
    record["forecast"]["data"]["run_name"] = "../../../escaped"
    path.write_text(json.dumps(record) + "\n")
    assert "code" in _apply(demo, plan)
    assert fake_provider.CALLS == []
    assert not list(demo.root.rglob("escaped*"))
