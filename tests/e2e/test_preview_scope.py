"""A preview describes the rows its approval sends, checked against what the stand-in received."""

from __future__ import annotations

import json
import os
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from genmaster.app import runs, samples
from genmaster.providers.gemini import GeminiConnector
from genmaster.runs import batch, execute, service
from tests.e2e import fake_gemini, fake_provider
from tests.e2e.operator_cli import Operator


def _recipe(operator: Operator, name: str, *extra: object, model: str | None = None) -> None:
    """A saved recipe whose model has its name, so a received request shows which one sent it."""
    options = operator.recipe_options("title")
    options[options.index("--model") + 1] = model or f"model-{name}"
    operator.ok("recipe", "create", "demo", name, *options, *extra)


def _routed(operator: Operator, rows: list[list[str]], *extra: object) -> None:
    """Project `demo`: column `use` names a recipe, and blank cells use `basic`."""
    operator.project("demo", [["title", "use", "file"], *rows])
    for name in ("basic", "alt"):
        _recipe(operator, name, *extra)
    operator.ok("project", "update", "demo", "--default-recipe", "basic", "--recipe-field", "use")


def _plan(operator: Operator, *command: object) -> dict[str, Any]:
    records = operator.records(*command, "--dry-run")
    assert records[0]["event"] == "plan", records
    return records[0]["data"]


def _received() -> dict[str, int]:
    """Requests the stand-in recorded, by recipe."""
    found: dict[str, int] = {}
    for call in fake_provider.CALLS:
        name = call["model"].removeprefix("model-")
        found[name] = found.get(name, 0) + 1
    return found


def _received_files() -> int:
    parts = [
        part
        for call in fake_provider.CALLS
        for message in call["messages"]
        if isinstance(message["content"], list)
        for part in message["content"]
    ]
    return sum(part["type"] != "text" for part in parts)


def _counts(plan: dict[str, Any]) -> dict[str, int]:
    return {item["recipe_name"]: item["total_rows"] for item in plan["recipe_breakdown"]}


def _files(plan: dict[str, Any]) -> dict[str, int]:
    return {
        item["recipe_name"]: (item["attachment_forecast"] or {"total_count": 0})["total_count"]
        for item in plan["recipes"]
    }


def _asks_for_file(fields: list[str]) -> bool:
    return any("pdf" in field or "file" in field for field in fields)


def _pdf(operator: Operator, name: str = "note.pdf") -> str:
    return str(operator.write(name, "%PDF-1.4 made up"))


def test_recipe_counts_are_the_rows_of_this_send(operator: Operator) -> None:
    _routed(operator, [["ROW-1", "", ""], ["ROW-2", "alt", ""], ["ROW-3", "", ""],
                       ["ROW-4", "", ""]])
    command = ["run", "start", "demo", "--limit", "2"]

    plan = _plan(operator, *command)
    shown = operator.ok(*command, "--dry-run").output
    operator.ok(*command, "--yes")

    assert _counts(plan) == _received() == {"basic": 1, "alt": 1}
    assert (plan["invocation_job_count"], plan["row_count"]) == (2, 4)
    assert "2 of 4 rows" in shown
    assert "basic: 1 row" in shown and "basic: 3 rows" not in shown


def test_a_recipe_only_later_rows_use_is_not_shown(operator: Operator) -> None:
    _routed(operator, [["ROW-1", "", ""], ["ROW-2", "alt", ""]])
    command = ["run", "start", "demo", "--limit", "1"]

    plan = _plan(operator, *command)
    shown = operator.ok(*command, "--dry-run").output
    operator.ok(*command, "--yes")

    assert _received() == {"basic": 1}
    assert _counts(plan) == {"basic": 1}
    assert [item["recipe_name"] for item in plan["recipes"]] == ["basic"]
    assert list(plan["generations"]) == list(plan["attachment_forecasts"]) == ["basic"]
    assert "Recipe · alt" not in shown


@pytest.mark.parametrize("limit", [1, 2])
def test_files_and_request_fields_are_those_of_this_send(operator: Operator, limit: int) -> None:
    operator.project("demo", [["title", "file"], ["ROW-1", ""], ["ROW-2", _pdf(operator)]])
    _recipe(operator, "basic", "--attachment-field", "file")
    command = ["run", "start", "demo", "--recipe", "basic", "--limit", str(limit)]

    plan = _plan(operator, *command)
    operator.ok(*command, "--yes")

    assert _files(plan) == {"basic": _received_files()} == {"basic": limit - 1}
    assert _asks_for_file(plan["recipes"][0]["request_fields"]) is (limit == 2)


def test_each_recipe_counts_only_the_files_of_its_own_rows(operator: Operator) -> None:
    _routed(operator, [["ROW-1", "", ""], ["ROW-2", "alt", _pdf(operator)]],
            "--attachment-field", "file")

    plan = _plan(operator, "run", "start", "demo")
    operator.ok("run", "start", "demo", "--yes")

    assert _files(plan) == {"basic": 0, "alt": 1}
    assert _received_files() == 1
    fields = {item["recipe_name"]: item["request_fields"] for item in plan["recipes"]}
    assert (_asks_for_file(fields["basic"]), _asks_for_file(fields["alt"])) == (False, True)


@pytest.mark.parametrize("kind", ["start", "one-shot", "sample"])
def test_a_row_that_cannot_go_adds_no_file(operator: Operator, kind: str) -> None:
    gone = str(operator.root / "gone.pdf")
    operator.project("demo", [["title", "file"], ["ROW-1", ""], ["ROW-2", gone]])
    _recipe(operator, "basic", "--attachment-field", "file")
    operator.ok("sample-set", "create", "demo", "both", "--rows", "2")
    command: list[object] = {
        "start": ["run", "start", "demo", "--recipe", "basic"],
        "sample": ["sample", "run", "demo", "--sample-set", "both", "--recipe", "basic"],
        "one-shot": ["run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name",
                     "basic", *operator.recipe_options("title"), "--attachment-field", "file"],
    }[kind]

    plan = _plan(operator, *command)
    operator.cli(*command, "--yes")

    facts = plan if kind == "one-shot" else plan["recipes"][0]
    assert len(fake_provider.CALLS) == 1
    assert facts["attachment_forecast"]["total_count"] == _received_files() == 0
    assert not _asks_for_file(facts["request_fields"])
    assert [row["row"] for row in plan["unsendable_rows"]] == ["0002"]


def test_rows_naming_an_unknown_recipe_show_no_recipe_of_their_own(operator: Operator) -> None:
    _routed(operator, [["ROW-1", "missing", ""], ["ROW-2", "", ""]])
    command = ["run", "start", "demo", "--limit", "1"]

    plan = _plan(operator, *command)
    operator.ok(*command, "--dry-run")
    operator.cli(*command, "--yes")

    assert _received() == {}
    assert _counts(plan) == {"missing": 1}
    assert plan["recipes"] == []
    assert [row["row"] for row in plan["unsendable_rows"]] == ["0001"]


def test_a_recipe_only_later_rows_use_is_still_checked(operator: Operator) -> None:
    _routed(operator, [["ROW-1", "", ""], ["ROW-2", "alt", ""]])
    config = operator.workspace / "projects/demo/recipes/alt/recipe.yaml"
    config.write_text(config.read_text().replace("- title", "- no_such_column"))

    refused = operator.data("run", "start", "demo", "--limit", "1", "--dry-run")

    assert "no_such_column" in refused["message"]


def test_a_missing_key_outside_this_send_is_named_and_refused(operator: Operator) -> None:
    _routed(operator, [["ROW-1", "", ""], ["ROW-2", "alt", ""]])
    operator.ok("recipe", "update", "demo", "alt", "--api-key-env", "OTHER_KEY")
    command = ["run", "start", "demo", "--limit", "1"]

    plan = _plan(operator, *command)
    shown = operator.ok(*command, "--dry-run").output
    refused = operator.data(*command, "--yes")

    assert plan["missing_keys_outside_send"] == {"alt": "OTHER_KEY"}
    assert "OTHER_KEY missing" in shown
    assert "OTHER_KEY" in refused["message"]
    assert fake_provider.CALLS == []
    runs = operator.workspace / "projects/demo/runs"
    assert not runs.exists() or list(runs.iterdir()) == []


def test_a_resume_shows_only_the_recipes_its_rows_use(operator: Operator) -> None:
    _routed(operator, [["ROW-1", "", ""], ["ROW-2", "alt", _pdf(operator)],
                       ["ROW-3", "", _pdf(operator, "third.pdf")]], "--attachment-field", "file")
    run = Path(operator.data("run", "start", "demo", "--limit", "1", "--yes")["run_path"]).name
    fake_provider.CALLS.clear()
    command = ["run", "resume", "demo", run, "--job", "0003"]

    plan = _plan(operator, *command)
    shown = operator.ok(*command, "--dry-run").output
    operator.ok(*command, "--yes")

    per_recipe = [value for key, value in plan.items() if key in {
        "generations", "structured_outputs", "attachment_path_fields", "credential_configured",
        "credential_source", "prompt_mode", "selected_fields", "prompt_roles",
        "provider_options_field", "request_fields", "schema_warnings", "attachment_forecasts"}]
    assert len(per_recipe) == 12
    assert all(list(value) == ["basic"] for value in per_recipe)
    assert _received() == {"basic": 1}
    assert plan["attachment_forecasts"]["basic"]["total_count"] == _received_files() == 1
    assert "Recipe · alt" not in shown and "(1 file; first: third.pdf)" in shown


def test_a_resumed_row_that_cannot_go_adds_no_file(operator: Operator) -> None:
    operator.project("demo", [["title", "file"], ["ROW-1", ""],
                              ["ROW-2", str(operator.root / "gone.pdf")]])
    _recipe(operator, "basic", "--attachment-field", "file")
    start = ["run", "start", "demo", "--recipe", "basic", "--limit", "1", "--yes"]
    run = Path(operator.data(*start)["run_path"]).name

    plan = _plan(operator, "run", "resume", "demo", run)

    assert plan["attachment_forecasts"]["basic"]["total_count"] == 0
    assert not _asks_for_file(plan["request_fields"]["basic"])


def test_a_resume_names_a_missing_key_of_a_recipe_it_does_not_use(operator: Operator) -> None:
    _routed(operator, [["ROW-1", "", ""], ["ROW-2", "alt", ""], ["ROW-3", "", ""]])
    operator.ok("recipe", "update", "demo", "alt", "--api-key-env", "OTHER_KEY")
    keys: dict[str, str | None] = {"OTHER_KEY": "dummy"}
    started = operator.records("run", "start", "demo", "--limit", "1", "--yes", env=keys)
    run = Path(started[-1]["data"]["run_path"]).name
    fake_provider.CALLS.clear()
    command = ["run", "resume", "demo", run, "--job", "0003"]

    plan = _plan(operator, *command)
    refused = operator.data(*command, "--yes")

    assert plan["missing_keys_outside_send"] == {"alt": "OTHER_KEY"}
    assert "OTHER_KEY missing" in operator.ok(*command, "--dry-run").output
    assert "OTHER_KEY" in refused["message"]
    assert fake_provider.CALLS == []


@pytest.mark.parametrize("kind", ["start", "one-shot", "resume"])
def test_an_applied_preview_describes_the_rows_it_covered(operator: Operator, kind: str) -> None:
    operator.project("demo", [["title", "file"], ["ROW-1", ""], ["ROW-2", ""],
                              ["ROW-3", _pdf(operator)]])
    _recipe(operator, "basic", "--attachment-field", "file")
    if kind == "one-shot":
        command: list[object] = [
            "run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name", "basic",
            *operator.recipe_options("title"), "--attachment-field", "file", "--limit", "1"]
    else:
        command = ["run", "start", "demo", "--recipe", "basic", "--limit", "1"]
    if kind == "resume":
        run = Path(operator.data(*command, "--yes")["run_path"]).name
        command = ["run", "resume", "demo", run, "--limit", "1"]
    plan_id = operator.preview(*command)
    done = operator.data("run", "apply", "--id", plan_id, "--yes")
    run = Path(done.get("run", done)["run_path"]).name
    if kind != "one-shot":
        operator.ok("run", "resume", "demo", run, "--yes")

    [plan] = [record["data"] for record in operator.records(
        "run", "apply", "--id", plan_id, "--dry-run") if record["event"] == "plan"]

    fields = {"start": lambda: plan["recipes"][0]["request_fields"],
              "one-shot": lambda: plan["request_fields"],
              "resume": lambda: plan["request_fields"]["basic"]}[kind]()
    assert plan["applied"] is True
    assert not _asks_for_file(fields)


def test_an_applied_pilot_shows_only_the_recipes_it_used(operator: Operator) -> None:
    _routed(operator, [["ROW-1", "", ""], ["ROW-2", "alt", ""]])
    plan_id = operator.preview("run", "start", "demo", "--limit", "1")
    operator.ok("run", "apply", "--id", plan_id, "--yes")

    shown = operator.ok("run", "apply", "--id", plan_id, "--dry-run").output

    assert "Recipe · basic" in shown and "Recipe · alt" not in shown


def _file_commands(operator: Operator, rows: list[list[str]]) -> dict[str, list[object]]:
    """Each kind of send over the same rows, whose `file` column names attachments."""
    operator.project("demo", [["title", "file"], *rows])
    _recipe(operator, "basic", "--attachment-field", "file")
    operator.ok("sample-set", "create", "demo", "all", "--rows", str(len(rows)))
    return {
        "start": ["run", "start", "demo", "--recipe", "basic"],
        "sample": ["sample", "run", "demo", "--sample-set", "all", "--recipe", "basic"],
        "one-shot": ["run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name",
                     "basic", *operator.recipe_options("title"), "--attachment-field", "file"],
    }


def _replay(operator: Operator, plan_id: str) -> dict[str, Any]:
    [plan] = [record["data"] for record in operator.records(
        "run", "apply", "--id", plan_id, "--dry-run") if record["event"] == "plan"]
    assert plan["applied"] is True
    return plan


@pytest.mark.parametrize("when", ["before the apply", "while it sends"])
@pytest.mark.parametrize("kind", ["start", "one-shot", "sample", "resume"])
def test_a_file_that_arrives_after_the_preview_is_not_sent_under_it(
    operator: Operator, kind: str, when: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    late = operator.root / "late.pdf"
    rows = [["ROW-1", ""], ["ROW-2", ""], ["ROW-3", str(late)]]
    commands = _file_commands(operator, rows)
    if kind == "resume":
        started = operator.data(*commands["start"], "--limit", "1", "--yes")
        commands["resume"] = ["run", "resume", "demo", Path(started["run_path"]).name]
    plan_id = operator.preview(*commands[kind])
    fake_provider.CALLS.clear()
    if when == "before the apply":
        _pdf(operator, "late.pdf")
    else:
        send = execute._run_single_job
        monkeypatch.setattr(execute, "_run_single_job", lambda *args, **kwargs: (
            _pdf(operator, "late.pdf"), send(*args, **kwargs))[1])

    done = operator.data("run", "apply", "--id", plan_id, "--yes")

    assert (len(fake_provider.CALLS), _received_files()) == (1 if kind == "resume" else 2, 0)
    result = done["runs"][0] if kind == "sample" else done.get("run", done)
    assert result["job_counts"]["failed_request"] == 1
    held = operator.data("run", "inspect", Path(result["run_path"]).parents[1].name,
                         Path(result["run_path"]).name, "--job", "0003")["inspection"]
    assert "said that this row would not be sent" in held["last_error"]
    if kind != "sample":
        project, run = Path(result["run_path"]).parents[1].name, Path(result["run_path"]).name
        operator.ok("run", "resume", project, run, "--job", "0003", "--yes")
        assert _received_files() == 1


def test_a_file_that_goes_after_the_preview_holds_back_only_its_row(operator: Operator) -> None:
    command = _file_commands(operator, [["ROW-1", ""], ["ROW-2", _pdf(operator)]])["start"]
    plan_id = operator.preview(*command)
    (operator.root / "note.pdf").unlink()

    operator.cli("run", "apply", "--id", plan_id, "--yes")

    assert (len(fake_provider.CALLS), _received_files()) == (1, 0)


def test_an_answer_typed_at_the_prompt_covers_only_what_was_shown(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("TEST_KEY", "dummy")
    _file_commands(operator, [["ROW-1", ""], ["ROW-2", str(operator.root / "late.pdf")]])
    request = runs.StartRunRequest(operator.workspace, "demo", "basic", None, False)
    plan = runs.approve_interactively(runs.plan_run_start(request))
    _pdf(operator, "late.pdf")

    runs.execute_run_start(plan)

    assert (len(fake_provider.CALLS), _received_files()) == (1, 0)
    plan = runs.approve_interactively(runs.plan_run_start(request))
    source = operator.workspace / "projects/demo/inputs/source.csv"
    source.write_text(source.read_text().replace("ROW-1", "ROW-9"))
    with pytest.raises(runs.AppError, match="preview again"):
        runs.execute_run_start(plan)
    assert len(fake_provider.CALLS) == 1


def test_a_sample_set_made_during_a_preview_does_not_refuse_it(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    command = _file_commands(operator, [["ROW-1", ""]])["start"]
    read = runs.rows_to_send

    def another_command(*args: Any, **kwargs: Any) -> Any:
        operator.ok("sample-set", "create", "demo", "other", "--rows", "1")
        return read(*args, **kwargs)

    monkeypatch.setattr(runs, "rows_to_send", another_command)

    assert _plan(operator, *command)["invocation_job_count"] == 1


@pytest.mark.parametrize("damage", ["missing", {}, "0001"])
def test_a_preview_that_does_not_say_which_rows_stay_is_not_applied(
    operator: Operator, damage: object
) -> None:
    command = _file_commands(operator, [["ROW-1", ""]])["start"]
    plan_id = operator.preview(*command)
    [saved] = (operator.workspace / "plans").glob("*.jsonl")
    record = json.loads(saved.read_text())
    record["forecast"]["data"]["unsendable_rows"] = damage
    if damage == "missing":
        del record["forecast"]["data"]["unsendable_rows"]
    saved.write_text(json.dumps(record) + "\n")

    refused = operator.data("run", "apply", "--id", plan_id, "--yes")

    assert "preview again" in refused["message"]
    assert fake_provider.CALLS == []


@pytest.mark.skipif(os.geteuid() == 0, reason="root can open every file")
def test_a_file_that_cannot_be_opened_is_not_counted(operator: Operator) -> None:
    locked = Path(_pdf(operator, "locked.pdf"))
    command = _file_commands(operator, [["ROW-1", ""], ["ROW-2", str(locked)]])["start"]
    locked.chmod(0)

    plan = _plan(operator, *command)
    operator.cli(*command, "--yes")

    assert _files(plan) == {"basic": _received_files()} == {"basic": 0}
    assert plan["unsendable_rows"][0]["reason"] == "file cannot be opened: locked.pdf (column file)"


@pytest.mark.parametrize("kind", ["start", "one-shot", "sample"])
def test_a_change_while_the_preview_is_made_saves_no_preview(
    operator: Operator, monkeypatch: pytest.MonkeyPatch, kind: str
) -> None:
    command = _file_commands(operator, [["ROW-1", ""], ["ROW-2", ""]])[kind]
    edited = {
        "one-shot": operator.root / "demo.csv",
        "start": operator.workspace / "projects/demo/recipes/basic/recipe.yaml",
        "sample": operator.workspace / "projects/demo/recipes/basic/recipe.yaml",
    }[kind]
    module = samples if kind == "sample" else runs
    read = module.rows_to_send

    def edit_after_reading(*args: Any, **kwargs: Any) -> Any:
        found = read(*args, **kwargs)
        edited.write_text(edited.read_text().replace("- title", "- file").replace("ROW-1", "X"))
        return found

    monkeypatch.setattr(module, "rows_to_send", edit_after_reading)

    refused = operator.data(*command, "--dry-run")

    assert "changed while this preview was being made" in refused["message"]
    assert list((operator.workspace / "plans").glob("*")) == []


@pytest.mark.parametrize("kind", ["start", "one-shot", "sample"])
def test_an_applied_preview_repeats_what_was_approved(operator: Operator, kind: str) -> None:
    gone = str(operator.root / "gone.pdf")
    rows = [["ROW-1", _pdf(operator)], ["ROW-2", gone], ["ROW-3", ""]]
    command = _file_commands(operator, rows)[kind]
    if kind != "sample":
        command += ["--limit", "2"]
    plan_id = operator.preview(*command)
    told = _saved_forecast(operator, plan_id)
    operator.cli("run", "apply", "--id", plan_id, "--yes")
    fake_provider.CALLS.clear()

    again = _replay(operator, plan_id)

    counts = {"start": "invocation_job_count", "one-shot": "row_count", "sample": "total_jobs"}
    assert again[counts[kind]] == told[counts[kind]] == (3 if kind == "sample" else 2)
    assert again["unsendable_rows"] == told["unsendable_rows"] != []
    facts, before = (plan if kind == "one-shot" else plan["recipes"][0] for plan in (again, told))
    assert facts["attachment_forecast"] == before["attachment_forecast"]
    assert facts["attachment_forecast"]["total_count"] == 1
    assert facts["request_fields"] == before["request_fields"]
    total = 3 if kind == "sample" else 2
    shown = operator.ok("run", "apply", "--id", plan_id, "--dry-run").output
    assert f"{total} rows, 1 of which could not be sent" in shown
    operator.ok("run", "apply", "--id", plan_id, "--yes")
    assert fake_provider.CALLS == []


def _saved_forecast(operator: Operator, plan_id: str) -> dict[str, Any]:
    from genmaster.app.plans import read_records

    return read_records(operator.workspace, plan_id)[0]["forecast"]["data"]


def test_an_applied_run_repeats_its_recipe_counts(operator: Operator) -> None:
    _routed(operator, [["ROW-1", "", ""], ["ROW-2", "alt", ""], ["ROW-3", "alt", ""]])
    plan_id = operator.preview("run", "start", "demo", "--limit", "2")
    operator.ok("run", "apply", "--id", plan_id, "--yes")

    assert _counts(_replay(operator, plan_id)) == {"basic": 1, "alt": 1}


def test_an_applied_resume_repeats_rows_an_interruption_left_unsent(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    _routed(operator, [["ROW-1", "", ""], ["ROW-2", "", ""], ["ROW-3", "alt", _pdf(operator)]],
            "--attachment-field", "file")
    started = operator.data("run", "start", "demo", "--limit", "1", "--yes")
    run = Path(started["run_path"]).name
    plan_id = operator.preview("run", "resume", "demo", run)

    def stop_before_sending(*args: object, **kwargs: object) -> None:
        raise ValueError("stopped")

    with monkeypatch.context() as patched:
        patched.setattr(runs, "_execute_resume", stop_before_sending)
        operator.cli("run", "apply", "--id", plan_id, "--yes")

    again = _replay(operator, plan_id)

    assert again["target_job_ids"] == ["0002", "0003"]
    assert sorted(again["generations"]) == ["alt", "basic"]
    assert again["attachment_forecasts"]["alt"]["total_count"] == 1
    assert again["attachment_forecasts"]["basic"]["total_count"] == 0


def test_an_applied_resume_keeps_the_order_that_was_approved(operator: Operator) -> None:
    command = _file_commands(operator, [["ROW-1", ""], ["ROW-2", _pdf(operator, "two.pdf")],
                                        ["ROW-3", _pdf(operator, "three.pdf")]])["start"]
    run = Path(operator.data(*command, "--limit", "1", "--yes")["run_path"]).name
    plan_id = operator.preview("run", "resume", "demo", run, "--job", "0003", "--job", "0002")
    told = _saved_forecast(operator, plan_id)
    operator.ok("run", "apply", "--id", plan_id, "--yes")

    again = _replay(operator, plan_id)

    assert again["target_job_ids"] == told["target_job_ids"] == ["0003", "0002"]
    assert again["attachment_forecasts"] == told["attachment_forecasts"]


@pytest.mark.parametrize("cell", ["{bad", '{"model": "other"}', "[1]"])
def test_a_row_whose_extra_settings_cannot_be_used_adds_no_file(
    operator: Operator, cell: str
) -> None:
    operator.project("demo", [["title", "file", "opts"], ["ROW-1", "", '{"top_k": 1}'],
                              ["ROW-2", _pdf(operator), cell]])
    _recipe(operator, "basic", "--attachment-field", "file", "--provider-options-field", "opts")
    command = ["run", "start", "demo", "--recipe", "basic"]

    plan = _plan(operator, *command)
    operator.cli(*command, "--yes")

    assert len(fake_provider.CALLS) == 1
    assert _files(plan) == {"basic": _received_files()} == {"basic": 0}
    [staying] = plan["unsendable_rows"]
    assert staying["row"] == "0002" and "column opts" in staying["reason"]
    assert cell not in staying["reason"]


@pytest.fixture
def gemini(operator: Operator) -> Iterator[Callable[..., None]]:
    """Save a recipe that sends to the Gemini stand-in."""
    fake_gemini.reset()
    fake_gemini.BATCH_STATES[:] = ["JOB_STATE_RUNNING"] * 50
    server = fake_gemini.serve(0)
    address = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        yield lambda name, *extra: _recipe(
            operator, name, "--api-format", "gemini", "--base-url", address, *extra
        )
    finally:
        server.shutdown()
        server.server_close()
        fake_gemini.reset()


def test_a_batch_already_uploaded_is_described_by_what_was_uploaded(
    operator: Operator, gemini: Callable[..., None], monkeypatch: pytest.MonkeyPatch
) -> None:
    note = operator.write("note.txt", "NOTE")
    operator.project("demo", [["title", "file"], ["ROW-1", str(note)]])
    gemini("basic", "--attachment-field", "file")
    plan_id = operator.preview("run", "start", "demo", "--recipe", "basic", "--batch")

    def stop(*args: object, **kwargs: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patched:
        patched.setattr(batch, "_submit_prepared_batch", stop)
        operator.cli("run", "apply", "--id", plan_id, "--yes")
    [run] = (operator.workspace / "projects/demo/runs").iterdir()
    note.unlink()

    plan = _plan(operator, "run", "resume", "demo", run.name, "--show-row", "1")
    done = operator.data("run", "resume", "demo", run.name, "--yes")

    assert plan["batch_action"] == "submit"
    assert plan["shown_requests"][0]["problem"] is None
    assert plan["unsendable_rows"] == []
    assert plan["attachment_forecasts"]["basic"]["total_count"] == 1
    assert plan["attachment_forecasts"]["basic"]["first_filenames"] == ["note.txt"]
    assert done["executed"] is True


def _batch_of(operator: Operator, cells: list[str]) -> list[object]:
    """Project `demo`, whose column `use` gives each row's recipe, and its batch command."""
    operator.project("demo", [["title", "use"],
                              *([f"ROW-{n}", cell] for n, cell in enumerate(cells, 1))])
    return ["run", "start", "demo", "--batch"]


def _choose_by_column(operator: Operator) -> None:
    operator.ok("project", "update", "demo", "--default-recipe", "basic",
                "--recipe-field", "use")


def test_a_default_recipe_no_row_uses_does_not_stop_a_batch(
    operator: Operator, gemini: Callable[..., None]
) -> None:
    command = _batch_of(operator, ["alt", "alt"])
    _recipe(operator, "basic")
    gemini("alt")
    _choose_by_column(operator)

    plan = _plan(operator, *command)
    done = operator.data(*command, "--yes")

    assert _counts(plan) == {"alt": 2}
    assert plan["batch_eligible"] is True
    assert done["batch"]["state"] == "submitted"
    assert done["batch"]["model"] == "model-alt"
    assert fake_provider.CALLS == []


@pytest.mark.parametrize("limit", ["", "media_resolution", "extra_body", "options"])
def test_a_refused_batch_names_the_recipe_its_rows_use(
    operator: Operator, gemini: Callable[..., None], limit: str
) -> None:
    command = _batch_of(operator, ["alt", "alt"])
    gemini("basic")
    if limit:
        gemini("alt", *{
            "media_resolution": ["--media-resolution", "low"],
            "extra_body": ["--extra-body", '{"cachedContent": "x"}'],
            "options": ["--provider-options-field", "title"],
        }[limit])
    else:
        _recipe(operator, "alt")
    _choose_by_column(operator)

    previewed = operator.data(*command, "--dry-run")
    refused = operator.data(*command, "--yes")

    assert previewed["message"] == refused["message"]
    assert "--recipe alt --dry-run" in refused["message"] and "basic" not in refused["message"]
    if limit in ("", "media_resolution"):
        assert "recipe alt " in refused["message"]
        assert _plan(operator, *command[:-1])["batch_eligible"] is False


def test_a_batch_whose_blank_rows_use_the_default_still_needs_one_recipe(
    operator: Operator, gemini: Callable[..., None]
) -> None:
    command = _batch_of(operator, ["alt", ""])
    gemini("basic")
    gemini("alt")
    _choose_by_column(operator)

    refused = operator.data(*command, "--dry-run")

    assert "these rows use 2 (alt, basic)" in refused["message"]


@pytest.mark.parametrize("kind, batch", [
    ("start", False), ("start", True), ("one-shot", False), ("one-shot", True), ("sample", False),
])
def test_a_save_after_the_approval_was_checked_sends_nothing(
    operator: Operator, gemini: Callable[..., None], monkeypatch: pytest.MonkeyPatch,
    kind: str, batch: bool,
) -> None:
    """The last moment a change can slip in is while the run copies what was approved."""
    operator.project("demo", [["title", "private"], ["ROW-1", "PRIVATE-1"]])
    gemini("basic")
    operator.ok("sample-set", "create", "demo", "all", "--rows", "1")
    source = operator.root / "demo.csv"
    recipe = operator.workspace / "projects/demo/recipes/basic/recipe.yaml"
    address = operator.data("recipe", "show", "demo", "basic")["config"]["generation"]["base_url"]
    one_shot = ["run", "one-shot", "--data", source, "--recipe-name", "quick",
                *operator.recipe_options("title"), "--api-format", "gemini", "--base-url", address]
    command: list[object] = {
        "start": ["run", "start", "demo", "--recipe", "basic"],
        "one-shot": one_shot,
        "sample": ["sample", "run", "demo", "--sample-set", "all", "--recipe", "basic"],
    }[kind]
    create = service._create_run

    def another_program_saves(request: Any) -> Path:
        if kind == "one-shot":
            source.write_text("title,private\nOTHER,PRIVATE-1\n")
        else:
            recipe.write_text(recipe.read_text().replace("- title", "- private"))
        return create(request)

    monkeypatch.setattr(service, "_create_run", another_program_saves)
    fake_gemini.CALLS.clear()

    refused = operator.data(*command, *(["--batch"] if batch else []), "--yes")

    assert "changed" in refused["message"] and "preview again" in refused["message"]
    assert fake_gemini.CALLS == []
    assert not list((operator.workspace / "projects").glob("*/runs/*/run.yaml"))
    assert [path.name for path in (operator.workspace / "projects").iterdir()] == ["demo"]


@pytest.mark.parametrize("kind", ["start", "one-shot", "sample", "resume"])
def test_applying_a_preview_shows_the_rows_it_holds_back(operator: Operator, kind: str) -> None:
    late = operator.root / "late.pdf"
    commands = _file_commands(operator, [["ROW-1", ""], ["ROW-2", ""], ["ROW-3", str(late)]])
    if kind == "resume":
        started = operator.data(*commands["start"], "--limit", "1", "--yes")
        commands["resume"] = ["run", "resume", "demo", Path(started["run_path"]).name]
    plan_id = operator.preview(*commands[kind])
    _pdf(operator, "late.pdf")
    apply = ["run", "apply", "--id", plan_id]

    [plan] = [record["data"] for record in operator.records(*apply, "--dry-run")
              if record["event"] == "plan"]
    shown = operator.ok(*apply, "--dry-run").output

    [held] = plan["unsendable_rows"]
    assert held["row"] == "0003" and "when this was previewed" in held["reason"]
    facts = plan["recipes"][0] if "recipes" in plan else plan
    forecast = facts.get("attachment_forecast") or plan["attachment_forecasts"]["basic"]
    assert forecast["total_count"] == 0
    assert "Will fail" in shown


@pytest.mark.parametrize("stage", ["start", "preparing"])
def test_a_batch_holds_back_a_row_its_preview_said_would_stay(
    operator: Operator, gemini: Callable[..., None], monkeypatch: pytest.MonkeyPatch, stage: str
) -> None:
    late = operator.root / "late.txt"
    operator.project("demo", [["title", "file"], ["ROW-1", ""], ["ROW-2", str(late)]])
    gemini("basic", "--attachment-field", "file")
    command: list[object] = ["run", "start", "demo", "--recipe", "basic", "--batch"]
    if stage == "preparing":
        # Stopped while the batch was being prepared, with both rows written into it.
        late.write_text("x")
        with monkeypatch.context() as patched:
            patched.setattr(GeminiConnector, "prepare_batch", _interrupt)
            operator.cli(*command, "--yes")
        [run] = (operator.workspace / "projects/demo/runs").iterdir()
        summary = operator.data("run", "status", "demo", run.name)["summary"]
        assert summary["batch_state"] == "preparing"
        late.unlink()
        command = ["run", "resume", "demo", run.name]
    plan_id = operator.preview(*command)
    late.write_text("x")

    done = operator.data("run", "apply", "--id", plan_id, "--yes")

    result = operator.data("run", "status", "demo", Path(done["run_path"]).name)
    manifest = result["reconciliation"]["manifest"]
    assert manifest["state"] == "submitted"
    assert [item["job_id"] for item in manifest["requests"]] == ["0001"]
    assert result["summary"]["job_counts"] == {"pending": 1, "failed_request": 1}


def _interrupt(*args: object, **kwargs: object) -> None:
    raise KeyboardInterrupt
