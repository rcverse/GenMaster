"""Remedies and next steps never hand out an unpreviewed spending command.

Agents read printed next steps before any prose. A printed line with --yes would
skip the saved preview that `run apply --id ID` applies after the user's approval,
so every runtime remedy names the --dry-run preview instead. Help text and
epilog examples document the flags themselves and stay as they are.
"""

from __future__ import annotations

import ast
from pathlib import Path
from typing import Any

from typer.main import get_command

from genmaster.cli.app import app

SOURCE = Path(__file__).resolve().parents[2] / "src" / "genmaster"
DOCUMENTATION_KEYWORDS = {"help", "epilog"}
DOCUMENTATION_FUNCTIONS = {"build_root_help_text"}


def _message_text(node: ast.AST) -> str:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(
            str(part.value) if isinstance(part, ast.Constant) else "{}" for part in node.values
        )
    return ""


def _runtime_messages() -> list[tuple[str, int, str]]:
    found = []
    for path in sorted(SOURCE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        documentation: set[int] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.keyword) and node.arg in DOCUMENTATION_KEYWORDS:
                documentation.update(id(child) for child in ast.walk(node.value))
            if isinstance(node, ast.FunctionDef) and node.name in DOCUMENTATION_FUNCTIONS:
                documentation.update(id(child) for child in ast.walk(node))
        for node in ast.walk(tree):
            if id(node) in documentation or isinstance(node, ast.FormattedValue):
                continue
            text = _message_text(node)
            if text and isinstance(node, (ast.Constant, ast.JoinedStr)):
                found.append((str(path.relative_to(SOURCE)), node.lineno, text))
    return found


def test_no_runtime_message_offers_a_spending_command_with_yes() -> None:
    messages = _runtime_messages()
    assert messages, "the runtime-message scan found nothing; the guard below is vacuous"
    offenders = [
        f"{path}:{line}: {text}"
        for path, line, text in messages
        if "genmaster " in text and "--yes" in text
    ]
    assert offenders == []


def _resolve(line: str) -> None:
    tokens = line.split()[1:]
    command: Any = get_command(app)
    while hasattr(command, "commands") and tokens and tokens[0] in command.commands:
        command = command.commands[tokens.pop(0)]
    assert not hasattr(command, "commands"), line
    options = {opt for param in command.params for opt in getattr(param, "opts", [])}
    for token in tokens:
        if token.startswith("--"):
            assert token in options, f"{token} is not an option of {line!r}"


def test_batch_next_steps_preview_spending_and_parse() -> None:
    from genmaster.app.runs import batch_next_steps
    from genmaster.runs.models import BatchManifest

    for state, matches in [
        ("prepared", None),
        ("preparing", None),
        ("collection_failed", None),
        ("submission_unknown", 0),
        ("submitted", None),
    ]:
        manifest = BatchManifest.model_validate(
            {
                "run_name": "run-1",
                "state": state,
                "model": "gemini-test",
                "api_format": "gemini",
                "submission_id": "abc",
                "display_name": "genmaster:run-1:abc",
                "execution_fingerprint": "f" * 64,
                "recovery_match_count": matches,
                "created_at": "2026-10-09T00:00:00Z",
                "updated_at": "2026-10-09T00:00:00Z",
            }
        )
        for step in batch_next_steps("demo", manifest):
            assert "--yes" not in step, step
            _resolve(step)
        spending = [
            step for step in batch_next_steps("demo", manifest) if "run resume" in step
        ]
        if state != "submitted":
            assert spending, f"{state} lost its resume step"
        assert all("--dry-run" in step for step in spending), spending


def test_resume_help_omits_replaced_permissions() -> None:
    from typer.testing import CliRunner

    result = CliRunner().invoke(app, ["run", "resume", "--help"])
    assert result.exit_code == 0, result.stdout
    assert "--authorize-respend" not in result.stdout
    assert "--scope failed" not in result.stdout
    assert "--scope all" not in result.stdout
