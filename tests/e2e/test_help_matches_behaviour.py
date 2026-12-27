"""Commands that promised one thing in their help and did another."""

from __future__ import annotations

from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

from genmaster.cli.app import app
from tests.e2e import fake_provider
from tests.e2e.operator_cli import Operator


@pytest.fixture
def partial_run(operator: Operator) -> Path:
    """A run with one answered row, one failed and one not sent."""
    fake_provider.SCRIPT["ROW-2"] = {"kind": "http_error", "status": 400}
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"], ["ROW-3"]])
    assert operator.recipe("demo", "title").exit_code == 0
    plan_id = operator.preview("run", "start", "demo", "--limit", "2")
    return Path(operator.data("run", "apply", "--id", plan_id, "--yes")["run_path"])


def _export_at_a_terminal(
    operator: Operator, run: Path, monkeypatch: pytest.MonkeyPatch, answer: str
) -> Result:
    monkeypatch.setattr("genmaster.cli.interaction.stdin_is_interactive", lambda: True)
    return CliRunner().invoke(
        app,
        ["--workspace", str(operator.workspace), "run", "export", "demo", run.name],
        input=answer,
        env={"COLUMNS": "200", "TERM": "dumb"},
    )


def test_a_partial_export_asks_at_a_terminal(
    operator: Operator, partial_run: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    declined = _export_at_a_terminal(operator, partial_run, monkeypatch, "n\n")
    title, _, told, _, question = declined.output.splitlines()[:5]
    assert title == "❯ GenMaster.  ▣ Export"
    assert told == "  ⚠ 1 of 3 rows have a response; 1 are pending and 1 failed."
    assert question == "  ? Export every row? (y/N) n"
    assert declined.exit_code == 0
    assert not list((partial_run / "exports").glob("*"))

    accepted = _export_at_a_terminal(operator, partial_run, monkeypatch, "y\n")
    assert accepted.exit_code == 0, accepted.output
    assert len(list((partial_run / "exports").glob("*.xlsx"))) == 1


def test_a_script_still_needs_the_option_to_export_part_of_a_run(
    operator: Operator, partial_run: Path
) -> None:
    refused = operator.data("run", "export", "demo", partial_run.name)

    assert refused["code"] == "partial_export_required"
    assert "--allow-partial" in refused["message"]
    assert "confirm" not in refused["message"]


def test_watching_without_a_terminal_is_refused(operator: Operator, partial_run: Path) -> None:
    result = CliRunner().invoke(
        app,
        ["--workspace", str(operator.workspace), "run", "status", "demo", partial_run.name,
         "--watch"],
    )

    assert result.exit_code == 1
    assert "Status watching is for a human" in result.output


@pytest.mark.parametrize(
    ("command", "says", "never_says"),
    [
        (["run", "accept"], "Structured output that failed its check cannot", ""),
        (["run", "resume"], "--scope still applies", "instead of the scope"),
        (["run", "resume"], "whatever the scope", ""),
        (["project", "show"], "--output jsonl adds", "saved settings, recipes"),
        (["sample-set", "show"], "--output jsonl adds", "and its selected rows"),
        (["recipe", "create"], "optionally a system prompt", "one template"),
    ],
)
def test_help_says_what_the_command_does(
    command: list[str], says: str, never_says: str
) -> None:
    shown = CliRunner().invoke(app, [*command, "--help"], env={"COLUMNS": "300", "TERM": "dumb"})
    text = " ".join(shown.output.replace("│", " ").split())

    assert says in text
    assert not never_says or never_says not in text


def test_only_updating_a_recipe_speaks_of_changing_saved_extra_settings(
    operator: Operator,
) -> None:
    def text(*command: str) -> str:
        """The help of --extra-body and of --extra-body-file, which follows it."""
        words = " ".join(operator.ok(*command, "--help").stdout.split())
        shown = words.split("--extra-body JSON", 1)[1].split("--strict-schema", 1)[0].lower()
        assert "--extra-body-file" in shown
        return shown

    for command in (("recipe", "create"), ("run", "one-shot")):
        shown = text(*command)
        assert not any(word in shown for word in ("update", "replace", "clear", "preserve")), shown
    assert text("recipe", "update").count("replaces the saved extra settings; {} clears them") == 2
