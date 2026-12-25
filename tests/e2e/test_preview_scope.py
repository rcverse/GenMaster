"""A preview describes the rows its approval sends, checked against what the stand-in received."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from tests.e2e import fake_provider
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
