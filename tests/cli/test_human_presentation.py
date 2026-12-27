from __future__ import annotations

import re
from io import StringIO

import pytest
from rich.console import Console


def _capture(monkeypatch: pytest.MonkeyPatch, *, width: int, color: bool) -> StringIO:
    from genmaster.cli import present
    from genmaster.cli.present import CLI_THEME

    stream = StringIO()
    monkeypatch.setattr(
        present,
        "_CONSOLE",
        Console(
            file=stream,
            width=width,
            color_system="truecolor" if color else None,
            force_terminal=color,
            theme=CLI_THEME,
        ),
    )
    return stream


def test_palette_and_symbols_match_the_terminal_contract() -> None:
    from genmaster.cli.present import PALETTE, SYMBOLS

    assert PALETTE == {
        "ai": "#718096",
        "sabi-asagi": "#6F9993",
        "fuji-nezumi": "#9287A0",
        "seiji": "#7E9B76",
        "karashi": "#B39A62",
        "suo": "#A86166",
        "nezumi": "dim",
    }
    assert SYMBOLS == {
        "heading": "◆",
        "entity": "◇",
        "recipe": "◉",
        "config": "⚙",
        "execution": "▶",
        "jobs": "#",
        "output": "▣",
        "next": "→",
        "activity": "↻",
        "success": "✓",
        "pending": "○",
        "warning": "⚠",
        "error": "✗",
        "skipped": "⊘",
        "unset": "–",
    }


@pytest.mark.parametrize("width", [80, 120])
def test_key_value_groups_keep_facts_and_hanging_wraps(monkeypatch, width: int) -> None:
    from genmaster.cli.present import HumanScreen, KvGroup

    stream = _capture(monkeypatch, width=width, color=False)
    HumanScreen("GenMaster · Project").group(
        KvGroup(
            "Project",
            [
                ("Project", "demo"),
                ("Workspace", "/tmp/genmaster/projects/demo/with/a/long/readable/path"),
            ],
        )
    ).render()

    output = stream.getvalue()
    assert "◆ GenMaster · Project" in output
    assert "◇ Project" in output
    assert "  Project    demo" in output
    assert "Workspace" in output
    assert "/tmp/genmaster/projects/demo/with/a/long/readable/path" in output
    assert "Project:" not in output


def test_inline_screen_is_one_semantic_block_without_page_heading(monkeypatch) -> None:
    from genmaster.cli.present import HumanScreen

    stream = _capture(monkeypatch, width=80, color=False)
    HumanScreen.inline("Saved").render()

    assert stream.getvalue().strip() == "Saved"


def test_long_values_wrap_beneath_the_value_column(monkeypatch) -> None:
    from genmaster.cli.present import HumanScreen, KvGroup

    stream = _capture(monkeypatch, width=40, color=False)
    HumanScreen("GenMaster · Project").group(
        KvGroup(
            "Project",
            [("Workspace", "/tmp/genmaster/projects/demo/with/a/very/long/readable/path")],
        )
    ).render()

    lines = stream.getvalue().splitlines()
    assert "…" not in stream.getvalue()
    assert lines[3].startswith("  Workspace  ")
    assert lines[4].startswith("             ")


def test_no_color_preserves_text_order_and_alignment(monkeypatch) -> None:
    from genmaster.cli.present import HumanScreen, KvGroup, NextStep

    colored = _capture(monkeypatch, width=80, color=True)
    HumanScreen("GenMaster · Project").group(KvGroup("Project", [("Project", "demo")])).next_steps(
        [NextStep("Inspect it", "genmaster project show demo")]
    ).render()
    colored_text = colored.getvalue()

    plain = _capture(monkeypatch, width=80, color=False)
    HumanScreen("GenMaster · Project").group(KvGroup("Project", [("Project", "demo")])).next_steps(
        [NextStep("Inspect it", "genmaster project show demo")]
    ).render()
    plain_text = plain.getvalue()

    assert "\x1b[" in colored_text
    assert "\x1b[" not in plain_text
    assert re.sub(r"\x1b\[[0-9;]*m", "", colored_text) == plain_text


THINKING_LEVEL_400 = (
    "400 INVALID_ARGUMENT. {'error': {'code': 400, 'message': 'Thinking level MINIMAL "
    "is not supported for this model. Please retry with other thinking level.', "
    "'status': 'INVALID_ARGUMENT'}}"
)

GEMINI_2_5_404 = (
    "404 NOT_FOUND. {'error': {'code': 404, 'message': 'models/gemini-2.5-flash is not "
    "found for API version v1beta, or is not supported for generateContent. Call "
    "ListModels to see the list of available models and their supported methods.', "
    "'status': 'NOT_FOUND'}}"
)


def test_infer_error_context_matches_thinking_level_rejection() -> None:
    from genmaster.cli.present import _infer_error_context

    context = _infer_error_context(THINKING_LEVEL_400)

    assert context is not None
    assert context.category == "Unsupported thinking level"
    # Format-neutral: the same rejection wording can come from any provider, so
    # the explanation names no provider and points at the provider's own docs.
    assert "Gemini" not in context.why
    assert "docs/cli-reference.md" not in context.why
    assert any("thinking_level" in step for step in context.next_steps)


def test_infer_error_context_ignores_neighbouring_thinking_errors() -> None:
    from genmaster.cli.present import _infer_error_context

    assert (
        _infer_error_context("thinking_budget and thinking_level are not supported together")
        is None
    )
    assert _infer_error_context("400 INVALID_ARGUMENT: request payload is malformed") is None


MAX_TOKENS_400 = (
    "400 Bad Request: {'error': {'message': \"Unsupported parameter: 'max_tokens' is not "
    "supported with this model. Use 'max_completion_tokens' instead.\", 'code': "
    "'unsupported_parameter'}}"
)


def test_infer_error_context_matches_the_max_tokens_rejection() -> None:
    from genmaster.cli.present import _infer_error_context

    context = _infer_error_context(MAX_TOKENS_400)

    assert context is not None
    assert any("generation.max_output_tokens" in step for step in context.next_steps)
    assert any("max_completion_tokens" in step for step in context.next_steps)
    assert any("generation.extra_body" in step for step in context.next_steps)


def test_infer_error_context_ignores_neighbouring_budget_and_auth_errors() -> None:
    from genmaster.cli.present import _infer_error_context

    # The local extras collision names both spellings but is an authoring error,
    # not the provider rejection: its own message already carries the remedy.
    assert (
        _infer_error_context(
            "extra_body sets both max_tokens and max_completion_tokens — two "
            "spellings of one output budget, and an endpoint may accept only "
            "one. Keep exactly one."
        )
        is None
    )
    # A budget complaint naming one spelling, and an authentication error.
    assert _infer_error_context("400 max_tokens must be at least 16") is None
    assert _infer_error_context("401 Incorrect API key provided") is None


def test_render_app_error_shows_the_max_tokens_remedy(monkeypatch) -> None:
    from genmaster.app.errors import PROVIDER_FAILURE, AppError
    from genmaster.cli.present import render_app_error

    stream = _capture(monkeypatch, width=100, color=False)
    render_app_error(AppError(PROVIDER_FAILURE, MAX_TOKENS_400))

    output = stream.getvalue()
    assert "max_output_tokens" in output
    assert "max_completion_tokens" in output
    assert "extra_body" in output


def test_infer_error_context_format_refusal_remedy_names_the_model_flag() -> None:
    from genmaster.cli.present import _infer_error_context

    context = _infer_error_context(
        "generation.strict_schema is refused for api_format 'openai-chat'"
    )

    assert context is not None
    assert any(
        "genmaster recipe update PROJECT RECIPE --api-format FORMAT --model MODEL" in step
        for step in context.next_steps
    )


def test_every_command_named_in_a_remedy_runs_with_help() -> None:
    """AGENTS.md: any command named in a remedy must be real."""
    from typer.testing import CliRunner

    from genmaster.cli.app import app
    from genmaster.cli.present import _ERROR_MESSAGE_TRIGGERS

    named: set[tuple[str, str]] = set()
    for _, context in _ERROR_MESSAGE_TRIGGERS:
        for step in context.next_steps:
            tokens = [token.strip("`., ") for token in step.split()]
            if "genmaster" not in tokens:
                continue
            start = tokens.index("genmaster") + 1
            command = tuple(token for token in tokens[start :] if token.islower())
            assert len(command) >= 2, f"remedy names no command: {step}"
            named.add((command[0], command[1]))

    assert named, "the remedy scan found no commands; the check would be vacuous"
    runner = CliRunner()
    for group, command in sorted(named):
        result = runner.invoke(app, [group, command, "--help"])
        assert result.exit_code == 0, f"genmaster {group} {command} --help failed"


def test_infer_error_context_matches_gemini_2_5_legacy_404() -> None:
    from genmaster.cli.present import _infer_error_context

    context = _infer_error_context(GEMINI_2_5_404)

    assert context is not None
    assert context.category == "Gemini 2.5 model not found"
    assert "grandfathered" in context.why
    assert any("Gemini 3" in step for step in context.next_steps)


def test_infer_error_context_matches_gemini_2_5_no_longer_available() -> None:
    from genmaster.cli.present import _infer_error_context

    message = (
        "404 NOT_FOUND: This model models/gemini-2.5-flash is no longer available. "
        "Please update your code to use a newer model."
    )

    context = _infer_error_context(message)

    assert context is not None
    assert context.category == "Gemini 2.5 model not found"
    assert any("Gemini 3" in step for step in context.next_steps)


def test_infer_error_context_ignores_other_model_errors() -> None:
    from genmaster.cli.present import _infer_error_context

    assert (
        _infer_error_context("404 NOT_FOUND: models/gemini-3.7-flahs is not found for "
                             "API version v1beta")
        is None
    )
    assert (
        _infer_error_context("429 RESOURCE_EXHAUSTED: quota for gemini-2.5-flash exceeded")
        is None
    )


def test_render_app_error_adds_context_for_known_provider_messages(monkeypatch) -> None:
    from genmaster.app.errors import PROVIDER_FAILURE, AppError
    from genmaster.cli.present import render_app_error

    stream = _capture(monkeypatch, width=100, color=False)
    render_app_error(AppError(PROVIDER_FAILURE, THINKING_LEVEL_400))

    output = stream.getvalue()
    assert "Unsupported thinking level" in output
    assert "Why it matters" in output
    assert "provider" in output
    assert "Next steps" in output


def test_render_app_error_without_trigger_keeps_code_keyed_remedies(monkeypatch) -> None:
    from genmaster.app.errors import PROJECT_NOT_FOUND, AppError
    from genmaster.cli.present import render_app_error

    stream = _capture(monkeypatch, width=100, color=False)
    render_app_error(AppError(PROJECT_NOT_FOUND, "Project 'demo' does not exist."))

    output = stream.getvalue()
    assert "Why it matters" not in output
    assert "genmaster project list" in output
