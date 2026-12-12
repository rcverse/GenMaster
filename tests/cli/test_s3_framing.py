"""Final provider-surface framing across product docs, operator guides and help."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from typer.testing import CliRunner

from genmaster.cli.app import app

ROOT = Path(__file__).resolve().parents[2]
AUTHORING_COMMANDS = [
    ("recipe", "create"),
    ("recipe", "update"),
    ("run", "one-shot"),
]


def _flat(relative: str) -> str:
    return re.sub(r"\s+", " ", (ROOT / relative).read_text())


def _help(command: tuple[str, ...]) -> str:
    result = CliRunner().invoke(
        app,
        [*command, "--help"],
        env={"COLUMNS": "240", "TERM": "dumb"},
    )
    assert result.exit_code == 0, result.stdout
    return re.sub(r"\s+", " ", result.stdout)


@pytest.mark.parametrize("command", AUTHORING_COMMANDS)
def test_authoring_help_maps_shortcuts_to_their_request_fields(
    command: tuple[str, ...],
) -> None:
    text = _help(command)
    for fragment in [
        "reasoning_effort (openai-chat)",
        "reasoning.effort (openai-responses)",
        "thinking_level (gemini)",
        "max_tokens (openai-chat)",
        "max_output_tokens (openai-responses, gemini)",
        "whether the field is used",
        "provider and model",
        "generation.extra_body",
    ]:
        assert fragment in text, (command, fragment)


@pytest.mark.parametrize("command", AUTHORING_COMMANDS)
def test_authoring_help_describes_the_final_format_retry_and_extras_surface(
    command: tuple[str, ...],
) -> None:
    text = _help(command)
    for fragment in [
        "OpenAI Responses format",
        "OpenAI Chat Completions format",
        "any endpoint that documents the selected format",
        "429",
        "503",
        "Retry-After",
        "normal runs of all three formats",
    ]:
        assert fragment in text, (command, fragment)


def test_recipe_create_help_closes_with_the_provider_documentation_rule() -> None:
    text = _help(("recipe", "create"))
    assert (
        "Each setting is sent as the request field shown in the preview. "
        "Check that field in your provider's documentation; put the provider's own "
        "spelling under generation.extra_body instead."
    ) in text


def test_readme_frames_field_meaning_governed_features_and_pilots() -> None:
    readme = _flat("README.md")
    for fragment in [
        "### Settings and your provider",
        "GenMaster's settings don't control the model directly",
        "describes that field",
        "offers the same control under another name or shape",
        "says the field is ignored, or never mentions it",
        "Structured output and attachments are different",
        "A provider can ignore a field or a file and still answer normally",
        "Run a few items and read the answers before a large run",
    ]:
        assert fragment in readme, fragment
    assert "dispatch-unknown answers" not in readme
    assert "automatic retries stay inside the attempt they belong to" in readme
    assert "automatic retries of provably undelivered" not in readme


def test_reference_defines_handling_named_field_ownership_and_chat_budget_route() -> None:
    reference = _flat("docs/cli-reference.md")
    for fragment in [
        '"handled" means "written to this field"',
        "field names, not intent",
        "If a Chat endpoint rejects `max_tokens`",
        "leave `generation.max_output_tokens` unset",
        "`max_completion_tokens` under `generation.extra_body`",
    ]:
        assert fragment in reference, fragment
    assert "Every other model accepts all four levels" not in reference

    maintenance = _flat("docs/dev/maintenance-concerns.md")
    assert "Response, outcome and report mappings" in maintenance
    assert "provider_report" in maintenance
    assert "The reference also makes a blanket claim about other models" not in maintenance


def test_agent_entry_points_describe_the_final_protocol_surface() -> None:
    for relative in ["docs/for-agents.md", "llms.txt"]:
        text = _flat(relative)
        assert "OpenAI Responses" in text, relative
        assert "Chat Completions" in text, relative
        assert "OpenAI-compatible endpoint" not in text, relative


def test_operator_guides_cover_field_review_attachment_pilots_and_repeated_failures() -> None:
    design = _flat("src/genmaster/skills/genmaster/references/request-design.md")
    for fragment in [
        "Before designing the request",
        "documented under another name or shape",
        "ignored or undocumented",
        "Use one thinking mechanism per provider",
        "Record each source and each unresolved point in GENMASTER.md",
    ]:
        assert fragment in design, fragment

    stages = _flat("src/genmaster/skills/genmaster/references/stages.md")
    for fragment in [
        "correct answers depend on the attached files",
        "quotes the file",
        "same validation error",
        "made-up file",
        "short code the prompt doesn't mention",
    ]:
        assert fragment in stages, fragment

    recovery = _flat("src/genmaster/skills/genmaster/references/recovery.md")
    for fragment in [
        "same rejection or validation error repeats across rows",
        "a new recipe and a new run",
        "possibly-billed count in plain words",
    ]:
        assert fragment in recovery, fragment


def test_mock_e2e_guide_uses_current_routes_and_event_evidence() -> None:
    guide = (ROOT / ".claude/skills/mock-e2e/SKILL.md").read_text()
    for obsolete in [
        "providers/preflight.py",
        "--api-format openai-compatible",
        "`recipe new`",
        "`recipe edit`",
        "`sample set new`",
        "$RUN/jobs",
        "`run`, `sample`, and `retry`",
    ]:
        assert obsolete not in guide, obsolete
    for current in [
        "providers/contract.py::validate_endpoint_rules",
        "fake_provider.py",
        "fake_responses.py",
        "--api-format openai-chat",
        "--api-format openai-responses",
        "events.jsonl",
        "run start",
        "run apply",
        "run resume",
        "sample-set create",
        "sample run",
        "run export",
        "--dry-run",
    ]:
        assert current in guide, current
