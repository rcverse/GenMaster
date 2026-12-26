"""What an approval sends is what its preview read, however the files move in between."""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from openpyxl import Workbook

from genmaster.app import plans, runs, samples
from genmaster.runs import service
from genmaster.runs.storage import RunStorage, read_run_record
from genmaster.table_input import read_comma_table
from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator


def _one_shot(operator: Operator, data: Path, *fields: str) -> list[object]:
    options = operator.recipe_options(*(fields or ("title",)))
    return ["run", "one-shot", "--data", data, "--recipe-name", "x", *options]


def _plan(operator: Operator, *command: object) -> dict[str, Any]:
    records = operator.records(*command, "--dry-run")
    assert records[-1]["event"] == "result", records[-1]
    return next(item["data"] for item in records if item["event"] == "plan")


def _apply(operator: Operator, plan: dict[str, Any]) -> dict[str, Any]:
    return operator.data("run", "apply", "--id", plan["plan_id"], "--yes")


def _edit_forecast(operator: Operator, plan: dict[str, Any], table: object) -> None:
    path = operator.workspace / "plans" / f"{plan['plan_id']}.jsonl"
    record = json.loads(path.read_text())
    if table is None:
        del record["forecast"]["data"]["table"]
    else:
        record["forecast"]["data"]["table"] = table
    path.write_text(json.dumps(record) + "\n")


@pytest.mark.parametrize("applied", [True, False])
@pytest.mark.parametrize(
    ("file", "content"),
    [
        ("inputs/source.csv", "title\nROW-other\nROW-extra\n"),
        ("recipes/x/system_prompt.txt", "Say something else."),
        ("recipes/x/recipe.yaml", None),
        ("recipes/x/recipe.yaml", "true is not 1"),
    ],
)
def test_a_one_shot_refuses_when_its_new_project_was_edited_before_the_run_was_made(
    operator: Operator, monkeypatch: pytest.MonkeyPatch, file: str, content: str | None,
    applied: bool,
) -> None:
    data = operator.write("data.csv", "title\nROW-approved\n")
    command = [*_one_shot(operator, data), "--extra-body", '{"flag": 1}']
    plan = _plan(operator, *command)
    make_run = runs.run_service.create_run
    edits = {None: ("model: stub", "model: dearer"), "true is not 1": ("flag: 1", "flag: true")}

    def edited_first(request: service.RunCreateRequest) -> Path:
        path = request.project_root / file
        text = path.read_text()
        path.write_text(text.replace(*edits[content]) if content in edits else str(content))
        assert path.read_text() != text
        return make_run(request)

    monkeypatch.setattr(runs.run_service, "create_run", edited_first)
    refused = _apply(operator, plan) if applied else operator.data(*command, "--yes")
    assert "changed while the run was being made" in refused["message"]
    assert fake_provider.CALLS == []
    assert list((operator.workspace / "projects").iterdir()) == []


def test_an_edit_that_is_undone_before_the_check_still_refuses(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = operator.write("data.csv", "title\nROW-approved\n")
    plan = _plan(operator, *_one_shot(operator, data))
    prepare = RunStorage.initialize

    def restored_after_freezing(self: RunStorage, run: Any, jobs: Any) -> None:
        source = self.root.parent / "inputs/source.csv"
        prepare(self, run, jobs)
        source.write_text("title\nROW-approved\n")

    make_run = runs.run_service.create_run

    def edited_first(request: service.RunCreateRequest) -> Path:
        source = request.project_root / "inputs/source.csv"
        source.write_text("title\nROW-other\nROW-extra\n")
        return make_run(request)

    monkeypatch.setattr(RunStorage, "initialize", restored_after_freezing)
    monkeypatch.setattr(runs.run_service, "create_run", edited_first)
    assert "changed while the run was being made" in _apply(operator, plan)["message"]
    assert fake_provider.CALLS == []


def test_a_recipe_column_switched_on_meanwhile_is_refused(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = operator.write("data.csv", "title,recipe\nROW-1,dearer\n")
    plan = _plan(operator, *_one_shot(operator, data))
    make_run = runs.run_service.create_run

    def switched_first(request: service.RunCreateRequest) -> Path:
        name = request.project_root.name
        operator.ok("recipe", "duplicate", name, "x", "dearer")
        operator.ok("recipe", "update", name, "dearer", "--model", "dearer")
        operator.ok("project", "update", name, "--recipe-field", "recipe")
        return make_run(request)

    monkeypatch.setattr(runs.run_service, "create_run", switched_first)
    assert "changed while the run was being made" in _apply(operator, plan)["message"]
    assert fake_provider.CALLS == []


@pytest.mark.parametrize("when", ["before it was filled", "after it was filled"])
def test_a_failed_one_shot_leaves_what_another_command_paid_for(
    operator: Operator, monkeypatch: pytest.MonkeyPatch, when: str
) -> None:
    data = operator.write("data.csv", "title\nROW-1\n")
    plan = _plan(operator, *_one_shot(operator, data))
    name = plan["project_name"]

    def somebody_else() -> None:
        monkeypatch.undo()
        if when.startswith("before"):
            operator.ok("project", "create", name, "--data", data)
            assert operator.recipe(name, "title").exit_code == 0
        operator.run(name)

    if when.startswith("before"):
        create = runs.create_source_project

        def beaten(request: Any) -> Any:
            somebody_else()
            return create(request)

        monkeypatch.setattr(runs, "create_source_project", beaten)
    else:
        def interrupted(request: service.RunCreateRequest) -> Path:
            somebody_else()
            raise ValueError("interrupted")

        monkeypatch.setattr(runs.run_service, "create_run", interrupted)
    assert "code" in _apply(operator, plan)
    assert len(operator.data("run", "list", name)) == 1
    assert len(fake_provider.CALLS) == 1


@pytest.mark.parametrize(
    ("text", "field", "count"),
    [
        # Three rows of one comma column; by its semicolons and quotes the file has two.
        ('id;title\n1;"a\nb"\n2;end\n', None, 3),
        ("question;answer\nROW-1;yes\n", "question;answer", 1),
    ],
)
def test_a_preview_saved_by_050_sends_the_rows_it_showed(
    operator: Operator, monkeypatch: pytest.MonkeyPatch, text: str, field: str | None, count: int
) -> None:
    data = operator.write("data.csv", text)
    options = operator.recipe_options(*([field] if field else []))
    command = ["run", "one-shot", "--data", data, "--recipe-name", "x", *options]
    with monkeypatch.context() as as_before:
        as_before.setattr(runs, "open_table", lambda path, sheet: read_comma_table(path))
        plan = _plan(operator, *command)
    _edit_forecast(operator, plan, None)
    assert plan["row_count"] == count

    applied = _apply(operator, plan)
    assert applied["run"]["job_counts"] == {"completed": count}
    assert len(fake_provider.CALLS) == count


def test_a_preview_without_its_table_is_held_to_its_row_count(operator: Operator) -> None:
    data = operator.write("data.csv", 'title;answer\n1;"yes\nno"\n')
    plan = _plan(operator, *_one_shot(operator, data))
    _edit_forecast(operator, plan, None)
    assert "not read as it was" in _apply(operator, plan)["message"]
    assert fake_provider.CALLS == []


def test_a_table_that_is_read_differently_now_is_refused(operator: Operator) -> None:
    data = operator.write("data.csv", "title\nROW-1\n")
    plan = _plan(operator, *_one_shot(operator, data))
    _edit_forecast(operator, plan, {**plan["table"], "digest": "another"})
    assert "not read as it was" in _apply(operator, plan)["message"]
    assert fake_provider.CALLS == []
    assert _apply(operator, _plan(operator, *_one_shot(operator, data)))["run"]["job_counts"]


def test_two_one_shots_with_one_name_applied_at_once_are_two_projects(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runs, "_name_timestamp", lambda: "20261227-010000-000000")
    monkeypatch.setenv("TEST_KEY", "dummy")
    data = operator.write("data.csv", "title\nROW-1\n")
    previews = [_plan(operator, *_one_shot(operator, data)) for _ in range(2)]
    assert previews[0]["project_name"] == previews[1]["project_name"]
    loaded = [plans.load_application(operator.workspace, item["plan_id"])[0] for item in previews]
    together = threading.Barrier(2)

    def send(plan: Any) -> Any:
        together.wait()
        return plans.execute_application(plan)

    with ThreadPoolExecutor(2) as pool:
        results: list[Any] = list(pool.map(send, loaded))
    first = previews[0]["project_name"]
    assert {result.project_name for result in results} == {first, f"{first}-2"}
    assert len(fake_provider.CALLS) == 2
    for preview, result in zip(previews, results):
        assert _apply(operator, preview)["project_name"] == result.project_name
    assert len(fake_provider.CALLS) == 2


def test_a_project_folder_that_appears_late_is_left_alone(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_KEY", "dummy")
    data = operator.write("data.csv", "title\nROW-1\n")
    preview = _plan(operator, *_one_shot(operator, data))
    loaded: Any = plans.load_application(operator.workspace, preview["plan_id"])[0]
    loaded.project_root.mkdir(parents=True)
    result: Any = plans.execute_application(loaded)
    assert result.project_name == f"{preview['project_name']}-2"
    assert list(loaded.project_root.iterdir()) == []
    assert _apply(operator, preview)["project_name"] == result.project_name


@pytest.mark.parametrize(
    "cells",
    [
        [["\ufefftitle", "note"], ["ROW-1", "a mark nobody sees"]],
        [["title", "note"], ["ROW-1", "line\r\nend\rand \"quotes\", a comma; and\ttab "]],
        [["title", "note"], [" ", None], ["ROW-1", "\u2028\u00a0é漢"]],
        [["title"], ["ROW-1"], [None], ["ROW-2"]],
    ],
)
def test_what_a_workbook_can_hold_survives_the_projects_copy(
    operator: Operator, cells: list[list[Any]]
) -> None:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    for row in cells:
        sheet.append(row)
    workbook.save(operator.root / "data.xlsx")
    plan = _plan(operator, *_one_shot(operator, operator.root / "data.xlsx"))
    applied = _apply(operator, plan)
    assert applied["run"]["job_counts"]["completed"] >= 1, applied


def test_a_recipe_name_typed_with_spaces_keeps_its_record(operator: Operator) -> None:
    data = operator.write("data.csv", "title\nROW-1\n")
    command = [" x" if item == "x" else item for item in _one_shot(operator, data)]
    preview = _plan(operator, *command)
    applied = _apply(operator, preview)
    again = _apply(operator, preview)
    assert again["run"]["run_name"] == applied["run"]["run_name"] == preview["run_name"]
    assert len(fake_provider.CALLS) == 1


def test_two_spellings_of_one_recipe_do_not_use_up_a_sample_preview(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("sample-set", "create", "demo", "s", "--rows", "1")
    command = ["sample", "run", "demo", "--sample-set", "s", "--recipe", "summary"]
    applied = _apply(operator, _plan(operator, *command, "--recipe", " summary"))
    names = [item["run_name"] for item in applied["runs"]]
    assert len(set(names)) == 2 and names[1] == f"{names[0]}-2"
    assert len(fake_provider.CALLS) == 2


def test_a_resume_is_not_replayed_on_another_run_of_the_same_name(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runs, "utc_timestamp", lambda: "20261227-010000")
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = _apply(operator, _plan(operator, "run", "start", "demo", "--limit", "1"))["run_name"]
    resume = _plan(operator, "run", "resume", "demo", run)
    _apply(operator, resume)
    assert _apply(operator, resume)["request_reused"] is True

    operator.ok("project", "reset", "demo", "--force")
    assert operator.run("demo").name == run
    calls = len(fake_provider.CALLS)
    assert "another has its name" in _apply(operator, resume)["message"]
    assert len(fake_provider.CALLS) == calls


def test_a_link_to_nothing_takes_the_name_like_a_folder(operator: Operator) -> None:
    data = operator.write("data.csv", "title\nROW-1\n")
    preview = _plan(operator, *_one_shot(operator, data))
    link = operator.workspace / "projects" / preview["project_name"]
    link.parent.mkdir(parents=True, exist_ok=True)
    link.symlink_to("missing", target_is_directory=True)
    assert _apply(operator, preview)["project_name"] == f"{preview['project_name']}-2"
    assert link.is_symlink()


def test_an_interrupted_sample_does_not_show_another_samples_runs(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("recipe", "duplicate", "demo", "summary", "other")
    operator.ok("sample-set", "create", "demo", "s", "--rows", "1")
    monkeypatch.setattr(samples, "_name_timestamp", lambda: "20261227-030000-010101")
    command = ["sample", "run", "demo", "--sample-set", "s", "--recipe", "summary",
               "--recipe", "other"]
    lost, next_one = (_plan(operator, *command) for _ in range(2))

    with monkeypatch.context() as patch:
        def interrupted(request: object) -> Path:
            raise ValueError("interrupted")

        patch.setattr(service, "_create_run", interrupted)
        assert _apply(operator, lost)["message"] == "interrupted"
    applied = _apply(operator, next_one)
    owners = {
        read_run_record(Path(item["run_path"]))["approval"]["plan_id"] for item in applied["runs"]
    }
    assert owners == {next_one["plan_id"]}

    replayed = _apply(operator, lost)
    assert "belongs to another preview" in replayed["message"]
    assert _apply(operator, next_one)["runs"][0]["run_name"] == applied["runs"][0]["run_name"]
    assert len(fake_provider.CALLS) == 2
