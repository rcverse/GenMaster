"""What an approval sends is what its preview read, however the files move in between."""

from __future__ import annotations

import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest

from genmaster.app import plans, runs, samples
from genmaster.runs import service
from genmaster.runs.storage import read_run_record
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
    ],
)
def test_a_one_shot_refuses_when_its_new_project_was_edited_before_the_run_was_made(
    operator: Operator, monkeypatch: pytest.MonkeyPatch, file: str, content: str | None,
    applied: bool,
) -> None:
    data = operator.write("data.csv", "title\nROW-approved\n")
    command = _one_shot(operator, data)
    plan = _plan(operator, *command)
    make_run = runs.run_service.create_run

    def edited_first(request: service.RunCreateRequest) -> Path:
        path = request.project_root / file
        text = path.read_text().replace("model: stub", "model: dearer")
        path.write_text(text if content is None else content)
        return make_run(request)

    monkeypatch.setattr(runs.run_service, "create_run", edited_first)
    refused = _apply(operator, plan) if applied else operator.data(*command, "--yes")
    assert "changed while the run was being made" in refused["message"]
    assert fake_provider.CALLS == []
    assert list((operator.workspace / "projects").iterdir()) == []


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
