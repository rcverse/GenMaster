"""Every command GenMaster suggests names the real things and works when pasted."""

from __future__ import annotations

import os
import re
import shlex
import subprocess
from pathlib import Path
from typing import Any

import pytest

from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator

# What only the reader can supply, with something to supply for it.
FILL_IN = {"TEXT": "reason", "N": "5", "NAME": "fresh", "ID": "0" * 16}
UNKNOWN = {"FORMAT", "MODEL", "VARIABLE", "FILE", "COLUMN", *FILL_IN}


def _suggested(shown: str) -> list[str]:
    """The command lines on a screen, as someone selecting whole lines would copy them."""
    return [line.strip() for line in shown.splitlines() if line.strip().startswith("genmaster ")]


ENVIRONMENT = {"PATH": os.environ["PATH"], "TEST_KEY": "dummy", "COLUMNS": "80"}


def _screen(operator: Operator, *args: object) -> str:
    """One command in a real 80-column terminal's width, from a folder with no workspace."""
    done = subprocess.run(
        ["genmaster", "--workspace", str(operator.workspace), "--no-input", *map(str, args)],
        cwd=operator.root, capture_output=True, text=True, timeout=60,
        env={**ENVIRONMENT, "HOME": str(operator.root)},
    )
    return done.stdout + done.stderr


def _check(operator: Operator, shown: str) -> list[str]:
    """Each suggestion is whole, names what is known, and is a command that works."""
    lines = _suggested(shown)
    assert lines, shown
    for line in lines:
        words = shlex.split(line)
        assert words[1:3] == ["--workspace", str(operator.workspace.resolve())], line
        capitals = {word for word in words if re.fullmatch(r"[A-Z]+", word)}
        assert capitals <= UNKNOWN, line
        # These two ask questions, so they need a person at a terminal.
        guided = "resolve" in words or "configure" in words
        if capitals <= set(FILL_IN) and not guided:
            pasted = re.sub(r"\b[A-Z]+$|\b(?:N|NAME)\b", lambda word: FILL_IN[word[0]], line)
            done = subprocess.run(
                pasted, shell=True, cwd=operator.root.parent, capture_output=True, text=True,
                timeout=60, env={**ENVIRONMENT, "HOME": str(operator.root)},
            )
            assert done.returncode == 0, (pasted, done.stdout, done.stderr)
            assert "No targets" not in done.stdout, pasted
    return [" ".join(shlex.split(line)[3:]) for line in lines]


@pytest.fixture
def mixed(operator: Operator) -> str:
    """A run with an answered, a refused, a cut-off and a waiting row."""
    fake_provider.SCRIPT.update({
        "ROW-2": {"kind": "http_error", "status": 401, "message": "Incorrect API key provided."},
        "ROW-3": {"kind": "ok", "finish_reason": "length"},
    })
    operator.project("demo", [["title"], *([f"ROW-{number}"] for number in range(1, 5))])
    assert operator.recipe("demo", "title").exit_code == 0
    plan_id = operator.preview("run", "start", "demo", "--limit", "3")
    return Path(operator.data("run", "apply", "--id", plan_id, "--yes")["run_path"]).name


def test_a_failed_row_names_its_own_run_and_job(operator: Operator, mixed: str) -> None:
    refused = _check(
        operator, _screen(operator, "run", "inspect", "demo", mixed, "--job", "0002")
    )
    assert f"run resume demo {mixed} --job 0002 --dry-run" in refused
    assert f"run skip demo {mixed} 0002 --reason TEXT" in refused
    assert "project configure demo --section api-key" in refused


def test_a_row_that_failed_its_check_can_be_accepted_from_the_suggestion(
    operator: Operator, mixed: str
) -> None:
    shown = _screen(operator, "run", "inspect", "demo", mixed, "--job", "0003")
    commands = _check(operator, shown)
    assert f"run accept demo {mixed} 0003 attempt_001 --reason TEXT" in commands
    # The check pasted them in order: accepted, then skipped, which offers the way back.
    undo = _screen(operator, "run", "skip", "demo", mixed, "0003", "--reason", "again")
    assert _check(operator, undo) == [
        f"run accept demo {mixed} 0003 attempt_001 --reason TEXT"
    ]


def test_a_row_that_kept_its_earlier_response_is_offered_a_send_that_selects_it(
    operator: Operator,
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo").name
    fake_provider.SCRIPT["ROW-1"] = {"kind": "http_error", "status": 400, "message": "No."}
    again = operator.preview("run", "resume", "demo", run, "--job", "0001", "--rerun-resolved")
    operator.cli("run", "apply", "--id", again, "--yes")
    shown = _screen(operator, "run", "inspect", "demo", run, "--job", "0001")
    assert _check(operator, shown) == [
        f"run resume demo {run} --job 0001 --rerun-resolved --dry-run"
    ]


@pytest.mark.parametrize(
    "setting",
    [
        [],
        ["--extra-body", '{"service_tier": "priority"}'],
        ["--provider-options-field", "options"],
    ],
)
def test_a_refused_batch_gives_the_command_without_it(
    operator: Operator, setting: list[str]
) -> None:
    operator.project("demo", [["title", "options"], ["ROW-1", ""]])
    gemini = ["--api-format", "gemini", *setting] if setting else []
    assert operator.recipe("demo", "title", extra=gemini).exit_code == 0
    shown = _screen(operator, "run", "start", "demo", "--batch", "--dry-run")
    assert _check(operator, shown) == ["run start demo --recipe summary --dry-run"]


def test_run_level_advice_names_the_run(operator: Operator, mixed: str) -> None:
    shown = _screen(operator, "run", "inspect", "demo", mixed)
    assert "PROJECT" not in shown and " RUN " not in shown


def test_a_missing_name_leads_to_the_list(operator: Operator, mixed: str) -> None:
    assert _check(operator, _screen(operator, "project", "show", "nope")) == ["project list"]
    assert _check(operator, _screen(operator, "run", "status", "demo", "nope")) == [
        "run list demo"
    ]
    assert _check(operator, _screen(operator, "recipe", "show", "demo", "nope")) == [
        "recipe list demo"
    ]


def test_a_refused_setting_names_the_recipe_only_when_it_is_saved(
    operator: Operator, mixed: str
) -> None:
    refused = ["--media-resolution", "high"]
    saved = _screen(operator, "recipe", "update", "demo", "summary", *refused)
    assert _check(operator, saved) == [
        "recipe update demo summary --api-format FORMAT --model MODEL --api-key-env VARIABLE"
    ]
    options = operator.recipe_options("title")
    unsaved = _screen(operator, "recipe", "create", "demo", "other", *options, *refused)
    assert "choose another API format" in " ".join(unsaved.split())
    assert _suggested(unsaved) == []


def test_changed_data_names_the_sample_set_command(operator: Operator, mixed: str) -> None:
    operator.ok("sample-set", "create", "demo", "pilot", "--rows", "2")
    source = operator.workspace / "projects/demo/inputs/source.csv"
    source.write_text(source.read_text() + "ROW-5\n")
    shown = _screen(
        operator, "sample", "run", "demo", "--sample-set", "pilot", "--recipe", "summary",
        "--dry-run",
    )
    assert _check(operator, shown) == ["sample-set create demo NAME --rows 2"]


def test_a_clash_of_names_offers_the_saved_columns_only_where_there_is_a_project(
    operator: Operator,
) -> None:
    operator.project("demo", [["title", "response_text"], ["ROW-1", "x"]])
    assert operator.recipe("demo", "title").exit_code == 0
    shown = _screen(operator, "run", "start", "demo", "--dry-run")
    assert _check(operator, shown) == ["project update demo --source-column COLUMN"]
    one_shot = _screen(
        operator, "run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name", "x",
        *operator.recipe_options("title"), "--dry-run",
    )
    assert "could not hold both" in " ".join(one_shot.split())
    assert _suggested(one_shot) == []


def test_a_name_with_a_space_is_quoted(operator: Operator) -> None:
    from genmaster.suggest import command, set_given_workspace

    set_given_workspace(None)
    assert command("run", "list", "my project") == "genmaster run list 'my project'"


def test_the_json_carries_the_same_commands(operator: Operator, mixed: str) -> None:
    record: dict[str, Any] = operator.data("run", "inspect", "demo", mixed, "--job", "0002")
    steps = record["inspection"]["next_steps"]
    assert all(
        shlex.split(step)[1:3] == ["--workspace", str(operator.workspace.resolve())]
        for step in steps
    )
