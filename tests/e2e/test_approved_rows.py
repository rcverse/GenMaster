"""What an approval sends is what its preview read, however the files move in between."""

from __future__ import annotations

import io
import json
import os
import subprocess
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from openpyxl import Workbook

from genmaster.app import plans, runs, samples
from genmaster.runs import service
from genmaster.runs.batch import submit_batch_run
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


_COMMANDS = {
    "start": ["run", "start", "demo"],
    "sample": ["sample", "run", "demo", "--sample-set", "s", "--recipe", "summary"],
}


def _recipe_and_plan(
    operator: Operator, command: str, *, prompt: str = "system_prompt.txt"
) -> tuple[Path, dict[str, Any]]:
    """A project with one row, its recipe's folder, and a saved preview of this command."""
    root = operator.project("demo", [["title"], ["ROW-approved"]])
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("sample-set", "create", "demo", "s", "--rows", "1")
    recipe = root / "recipes/summary"
    if prompt != "system_prompt.txt":
        folder = recipe / prompt.split("/")[0]
        if folder.name == "current":
            (recipe / "v1").mkdir()
            folder.symlink_to(recipe / "v1")
        else:
            folder.mkdir()
        (recipe / "system_prompt.txt").rename(recipe / prompt)
        config = recipe / "recipe.yaml"
        config.write_text(config.read_text().replace("system_prompt.txt", prompt))
    return recipe, _plan(operator, *_COMMANDS[command])


def _edit_forecast(operator: Operator, plan: dict[str, Any], table: object) -> None:
    path = operator.workspace / "plans" / f"{plan['plan_id']}.jsonl"
    record = json.loads(path.read_text())
    if table is None:
        del record["forecast"]["data"]["table"]
    else:
        record["forecast"]["data"]["table"] = table
    path.write_text(json.dumps(record) + "\n")


def test_a_one_shot_is_out_of_reach_once_its_approval_was_checked(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = operator.write("data.csv", "title\nROW-approved\n")
    plan = _plan(operator, *_one_shot(operator, data))
    freeze = service._freeze_run

    def files_change(*args: Any) -> Path:
        data.write_text("title\nROW-other\nROW-extra\n")
        operator.write("instructions.txt", "UNAPPROVED")
        projects = operator.workspace / "projects"
        assert [list(item.iterdir()) for item in projects.iterdir()] == [[]]
        assert operator.data("project", "list") == []
        return freeze(*args)

    monkeypatch.setattr(service, "_freeze_run", files_change)
    assert _apply(operator, plan)["run"]["job_counts"] == {"completed": 1}
    [call] = fake_provider.CALLS
    assert "Summarise the row." in json.dumps(call) and "ROW-approved" in json.dumps(call)
    assert list(operator.workspace.rglob("*one-shot*")) == []


@pytest.mark.parametrize("command", ["start", "sample"])
@pytest.mark.parametrize(
    ("file", "content"),
    [
        ("inputs/source.csv", "title\nROW-other\n"),
        ("recipes/summary/system_prompt.txt", "UNAPPROVED"),
    ],
)
def test_an_edit_that_is_undone_during_the_copy_is_refused(
    operator: Operator, monkeypatch: pytest.MonkeyPatch, command: str, file: str, content: str
) -> None:
    root = operator.project("demo", [["title"], ["ROW-approved"]])
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("sample-set", "create", "demo", "s", "--rows", "1")
    start = ["run", "start", "demo"]
    sample = ["sample", "run", "demo", "--sample-set", "s", "--recipe", "summary"]
    plan = _plan(operator, *(start if command == "start" else sample))
    copied = service._private_inputs

    def edited_while_copying(*args: Any) -> Any:
        path = root / file
        before = path.read_bytes()
        path.write_text(content)
        inputs = copied(*args)
        path.write_bytes(before)
        return inputs

    monkeypatch.setattr(service, "_private_inputs", edited_while_copying)
    refused = _apply(operator, plan)
    assert "changed while this was being applied" in refused["message"]
    assert fake_provider.CALLS == []


@pytest.mark.parametrize("command", ["start", "sample"])
def test_an_edit_after_the_copy_does_not_reach_the_run(
    operator: Operator, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    root = operator.project("demo", [["title"], ["ROW-approved"]])
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("sample-set", "create", "demo", "s", "--rows", "1")
    start = ["run", "start", "demo"]
    sample = ["sample", "run", "demo", "--sample-set", "s", "--recipe", "summary"]
    plan = _plan(operator, *(start if command == "start" else sample))
    freeze = service._freeze_run

    def edited_first(*args: Any) -> Path:
        (root / "inputs/source.csv").write_text("title\nROW-other\n")
        (root / "recipes/summary/system_prompt.txt").write_text("UNAPPROVED")
        return freeze(*args)

    monkeypatch.setattr(service, "_freeze_run", edited_first)
    assert "code" not in _apply(operator, plan)
    [call] = fake_provider.CALLS
    assert "Summarise the row." in json.dumps(call) and "ROW-approved" in json.dumps(call)


@pytest.mark.parametrize("file", ["data.csv", "instructions.txt", "schema.json"])
def test_a_one_shot_sends_the_reading_its_approval_was_compared_with(
    operator: Operator, monkeypatch: pytest.MonkeyPatch, file: str
) -> None:
    """Whichever single reading of a file differs, what differs is not sent."""
    data = operator.write("data.csv", "title\nROW-approved\n")
    schema = {
        "type": "object",
        "properties": {"approved": {"type": "string"}},
        "required": ["approved"],
        "additionalProperties": False,
    }
    options = operator.recipe_options("title", schema=schema)
    command = ["run", "one-shot", "--data", data, "--recipe-name", "x", *options]
    target, swapped = operator.root / file, operator.root / "swapped"
    text = target.read_text()
    swapped.write_text(text.replace("approved", "OTHER").replace("Summarise", "UNAPPROVED"))
    open_file, reads = io.open, 0

    def opened(name: Any, *args: Any, **kwargs: Any) -> Any:
        nonlocal reads
        reads += str(name) == str(target)
        differs = str(name) == str(target) and reads == number
        return open_file(swapped if differs else name, *args, **kwargs)

    for number in range(1, 30):
        plan = _plan(operator, *command)
        reads = 0
        with monkeypatch.context() as patch:
            patch.setattr(io, "open", opened)
            _apply(operator, plan)
        sent = json.dumps(fake_provider.CALLS)
        assert "OTHER" not in sent and "UNAPPROVED" not in sent, f"reading {number} of {file}"
        if reads < number:
            break
    assert 1 < number < 29 and fake_provider.CALLS


@pytest.mark.parametrize("command", ["start", "sample"])
def test_a_prompt_named_like_the_configuration_is_part_of_the_approval(
    operator: Operator, command: str
) -> None:
    recipe, plan = _recipe_and_plan(operator, command, prompt="instructions/recipe.yaml")
    (recipe / "instructions/recipe.yaml").write_text("UNAPPROVED")
    assert "changed" in _apply(operator, plan)["message"]
    assert fake_provider.CALLS == []


@pytest.mark.parametrize("command", ["start", "sample"])
def test_a_linked_folder_of_prompts_that_leads_elsewhere_is_refused(
    operator: Operator, command: str
) -> None:
    recipe, plan = _recipe_and_plan(operator, command, prompt="current/prompt.txt")
    (recipe / "v2").mkdir()
    (recipe / "v2/prompt.txt").write_text("Summarise the row.")
    plan = _plan(operator, *_COMMANDS[command])
    (recipe / "current").unlink()
    (recipe / "current").symlink_to(recipe / "v2")
    assert "changed" in _apply(operator, plan)["message"]
    assert fake_provider.CALLS == []


@pytest.mark.parametrize("command", ["start", "sample"])
@pytest.mark.parametrize("linked", ["recipe.yaml", "system_prompt.txt", "current/prompt.txt"])
def test_a_recipe_kept_with_links_is_sent_as_approved(
    operator: Operator, monkeypatch: pytest.MonkeyPatch, command: str, linked: str
) -> None:
    if linked == "current/prompt.txt":
        recipe, plan = _recipe_and_plan(operator, command, prompt=linked)
        target = recipe / "v1/prompt.txt"
    else:
        recipe, _ = _recipe_and_plan(operator, command)
        target = recipe / "kept.txt"
        (recipe / linked).rename(target)
        (recipe / linked).symlink_to(target)
        plan = _plan(operator, *_COMMANDS[command])
    freeze = service._freeze_run

    def edited_first(*args: Any) -> Path:
        text = target.read_text()
        target.write_text(text.replace("model: stub", "model: OTHER").replace("Summarise", "BAD"))
        return freeze(*args)

    monkeypatch.setattr(service, "_freeze_run", edited_first)
    assert "code" not in _apply(operator, plan)
    [call] = fake_provider.CALLS
    assert call["model"] == "stub" and "Summarise the row." in json.dumps(call)


def test_what_a_link_out_of_the_project_leads_to_is_never_changed(operator: Operator) -> None:
    recipe, _ = _recipe_and_plan(operator, "start")
    theirs = operator.root / "theirs"
    theirs.mkdir()
    (theirs / "kept.txt").write_text("theirs")
    (theirs / "link.txt").symlink_to(theirs / "kept.txt")
    (recipe.parent / "borrowed").symlink_to(theirs)
    (recipe / "notes").symlink_to(theirs)
    (recipe / "note.txt").symlink_to(theirs / "link.txt")
    run = service.create_run(service.RunCreateRequest(
        project_root=recipe.parents[1], recipe_name="summary", run_type="production",
        run_name="r", sample_set_name=None,
    ))
    assert run.stat().st_mode & 0o777 == 0o700
    assert (theirs / "link.txt").is_symlink() and (theirs / "kept.txt").read_text() == "theirs"
    assert (recipe.parent / "borrowed").is_symlink() and (recipe / "notes").is_symlink()


@pytest.mark.parametrize("command", ["start", "sample"])
def test_a_project_whose_inputs_cannot_be_written_is_sent(operator: Operator, command: str) -> None:
    recipe, plan = _recipe_and_plan(operator, command)
    inputs = recipe.parents[1] / "inputs"
    mode = inputs.stat().st_mode
    inputs.chmod(0o555)
    try:
        assert "code" not in _apply(operator, plan)
    finally:
        inputs.chmod(mode)
    assert len(fake_provider.CALLS) == 1


@pytest.mark.parametrize("command", ["one-shot", "start"])
@pytest.mark.parametrize("moment", ["_freeze_run", "_copy_recipe_assets", "rename"])
def test_a_hard_exit_leaves_no_rows_where_git_sees_them(
    operator: Operator, command: str, moment: str
) -> None:
    subprocess.run(["git", "init", "-q", operator.workspace], check=True)
    if command == "start":
        _, plan = _recipe_and_plan(operator, command)
    else:
        data = operator.write("data.csv", "title\nROW-approved\n")
        plan = _plan(operator, *_one_shot(operator, data))
    where = "service.os" if moment == "rename" else "service"
    program = (
        "import os, sys\n"
        "from genmaster.cli.app import main\n"
        "from genmaster.runs import service\n"
        f"{where}.{moment} = lambda *args, **kwargs: os._exit(73)\n"
        "main()\n"
    )
    ended = subprocess.run(
        [sys.executable, "-c", program, "--workspace", operator.workspace, "run", "apply",
         "--id", plan["plan_id"], "--yes"],
        capture_output=True, env={**os.environ, "TEST_KEY": "dummy"},
    )
    assert ended.returncode == 73, ended.stderr
    left = [item for item in operator.workspace.rglob("*") if item.is_file()]
    assert any(b"ROW-approved" in item.read_bytes() for item in left)
    seen = subprocess.run(
        ["git", "-C", operator.workspace, "ls-files", "--others", "--exclude-standard"],
        capture_output=True, text=True, check=True,
    ).stdout.splitlines()
    assert ".gitignore" in seen
    assert not any(b"ROW-approved" in (operator.workspace / name).read_bytes() for name in seen)
    projects = [item["project_name"] for item in operator.data("project", "list")]
    assert all(operator.data("run", "list", name) == [] for name in projects)


@pytest.mark.parametrize("moment", ["create_source_project", "create_recipe"])
def test_a_reserved_folder_that_somebody_uses_is_left_to_them(
    operator: Operator, monkeypatch: pytest.MonkeyPatch, moment: str
) -> None:
    data = operator.write("data.csv", "title\nROW-1\n")
    plan = _plan(operator, *_one_shot(operator, data))
    name = plan["project_name"]
    step = getattr(runs, moment)

    def beaten(request: Any) -> Any:
        monkeypatch.undo()
        operator.ok("project", "create", name, "--data", data)
        assert operator.recipe(name, "title").exit_code == 0
        operator.run(name)
        return step(request)

    monkeypatch.setattr(runs, moment, beaten)
    assert "Another command put something in" in _apply(operator, plan)["message"]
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


def test_a_record_050_wrote_with_a_leading_space_is_found(operator: Operator) -> None:
    data = operator.write("data.csv", "title\nROW-1\n")
    preview = _plan(operator, *_one_shot(operator, data))
    applied = _apply(operator, preview)
    path = operator.workspace / "plans" / f"{preview['plan_id']}.jsonl"
    path.write_text(path.read_text().replace(
        f"/runs/{preview['run_name']}\"]", f"/runs/ {preview['run_name']}\"]"
    ))
    assert f"/runs/ {preview['run_name']}" in path.read_text()
    again = _apply(operator, preview)
    assert again["run"]["run_name"] == applied["run"]["run_name"]
    assert len(fake_provider.CALLS) == 1


@pytest.mark.parametrize("other", [" summary", "SUMMARY"])
def test_two_spellings_of_one_recipe_do_not_use_up_a_sample_preview(
    operator: Operator, other: str
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    if not (operator.workspace / "projects/demo/recipes" / other.strip()).exists():
        pytest.skip("this disk tells letter cases apart, so this is no recipe")
    operator.ok("sample-set", "create", "demo", "s", "--rows", "1")
    command = ["sample", "run", "demo", "--sample-set", "s", "--recipe", "summary"]
    applied = _apply(operator, _plan(operator, *command, "--recipe", other))
    names = [item["run_name"].casefold() for item in applied["runs"]]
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
    assert "that run has no record of it" in _apply(operator, resume)["message"]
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


@pytest.mark.parametrize("command", ["start", "sample"])
def test_a_run_that_was_replaced_gets_no_rows_from_the_first_command(
    operator: Operator, monkeypatch: pytest.MonkeyPatch, command: str
) -> None:
    monkeypatch.setattr(runs, "utc_timestamp", lambda: "20261227-010000")
    monkeypatch.setattr(samples, "_name_timestamp", lambda: "20261227-010000")
    recipe, first = _recipe_and_plan(operator, command)
    module: Any = runs if command == "start" else samples
    prepare = module._prepare_run_execution

    def replaced(run_root: Path, **kwargs: Any) -> Any:
        monkeypatch.setattr(module, "_prepare_run_execution", prepare)
        operator.ok("project", "reset", "demo", "--force")
        (recipe.parents[1] / "inputs/source.csv").write_text("title\nROW-pilot\nROW-PRIVATE\n")
        second = _plan(operator, "run", "start", "demo", "--limit", "1")
        applied = Path(_apply(operator, second)["run_path"])
        if applied != run_root:
            applied.rename(run_root)
        return prepare(run_root, **kwargs)

    monkeypatch.setattr(module, "_prepare_run_execution", replaced)
    assert "replaced by another" in _apply(operator, first)["message"]
    [call] = fake_provider.CALLS
    assert "ROW-pilot" in json.dumps(call)


def test_a_batch_is_not_submitted_for_a_run_that_was_replaced(operator: Operator) -> None:
    _, plan = _recipe_and_plan(operator, "start")
    run_root = Path(_apply(operator, plan)["run_path"])
    connector: Any = None
    with pytest.raises(ValueError, match="replaced by another"):
        submit_batch_run(run_root, connector, approval={"plan_id": "first"})


def test_a_project_that_cannot_be_kept_never_appears(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    data = operator.write("data.csv", "title\nROW-1\n")
    project = operator.workspace / "projects/demo"
    write_bytes, seen = Path.write_bytes, []

    def disk_full(path: Path, content: bytes) -> int:
        if "source.csv" in path.name:
            seen.append((project / "project.yaml").exists())
            raise OSError("disk full")
        return write_bytes(path, content)

    monkeypatch.setattr(Path, "write_bytes", disk_full)
    assert operator.cli("project", "create", "demo", "--data", data).exit_code != 0
    assert seen == [False] and not project.exists()


def test_a_resume_that_is_being_applied_is_not_called_unsent(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = _apply(operator, _plan(operator, "run", "start", "demo", "--limit", "1"))["run_name"]
    resume = _plan(operator, "run", "resume", "demo", run)
    answers = []

    def between(step: Any) -> Any:
        def stepped(*args: Any) -> Any:
            result = step(*args)
            with monkeypatch.context() as patch:
                patch.undo()
                answers.append(operator.data("run", "apply", "--id", resume["plan_id"]))
            return result
        return stepped

    for name in ("consume", "append_run_approval"):
        monkeypatch.setattr(plans, name, between(getattr(plans, name)))
    assert "code" not in _apply(operator, resume)
    assert [answer.get("run_name") for answer in answers] == [run, run]
    assert len(fake_provider.CALLS) == 2


def test_a_sample_record_that_names_one_folder_twice_is_not_two_runs(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("recipe", "duplicate", "demo", "summary", "other")
    operator.ok("sample-set", "create", "demo", "s", "--rows", "1")
    plan = _plan(operator, *_COMMANDS["sample"], "--recipe", "other")
    first, second = (Path(item["run_path"]) for item in _apply(operator, plan)["runs"])
    second.rename(second.with_name("moved"))
    second.symlink_to(first)
    assert "two runs in one folder" in _apply(operator, plan)["message"]
    assert len(fake_provider.CALLS) == 2
