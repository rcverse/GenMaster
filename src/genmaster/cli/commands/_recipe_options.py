"""Shared recipe option defaults/help and explicit extra-settings authoring inputs."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import typer

from genmaster.app.errors import INVALID_REQUEST, AppError
from genmaster.app.recipes import DEFAULT_API_FORMAT, DEFAULT_MODEL, DEFAULT_TIMEOUT_SECONDS

PROMPT_MODE = typer.Option(
        ...,
        "--prompt-mode",
        metavar="{default|customized}",
        help=(
            "How each request is built: default sends the prompt, then the row's columns and an "
            "optional suffix; customized sends a user prompt with {column} placeholders, and "
            "optionally a system prompt."
        ),
    )

PROMPT_INSTRUCTIONS = typer.Option(
        None, "--prompt-instructions", metavar="FILE",
        help=("Prompt file. Required in default, where it is sent as written. In customized, "
              "the optional system prompt, with {column} placeholders."),
    )

PROMPT_USER = typer.Option(
        None, "--prompt-user", metavar="FILE",
        help="Optional literal suffix in default; required complete user prompt in customized.",
    )

FIELD = typer.Option(
        None,
        "--field",
        metavar="COLUMN",
        help="Repeatable CSV column to send with each row; omit to send none.",
    )

ATTACHMENT_FIELD = typer.Option(
        None,
        "--attachment-field",
        metavar="COLUMN",
        help="Repeatable CSV column containing an attachment path; blank cells mean no attachment.",
    )

PROVIDER_OPTIONS_FIELD = typer.Option(
        None,
        "--provider-options-field",
        metavar="COLUMN",
        help=(
            "CSV column whose cells hold a JSON object of extra settings for that row; "
            "supported on normal runs of all three formats. Gemini batch refuses it."
        ),
    )

STRUCTURED_OUTPUT = typer.Option(
        False,
        "--structured-output/--no-structured-output",
        help="Validate responses against --schema; schema is required when enabled.",
    )

SCHEMA = typer.Option(
        None, "--schema", metavar="PATH", help="JSON schema file for structured output."
    )

SCHEMA_MODE = typer.Option(
    "schema-in-request",
    "--schema-mode",
    metavar="{schema-in-request|schema-in-prompt}",
    help=(
        "Send the schema in the provider request or append it to the prompt; "
        "schema-in-prompt requires structured output."
    ),
)

API_FORMAT = typer.Option(
        DEFAULT_API_FORMAT,
        "--api-format",
        metavar="{gemini|openai-responses|openai-chat}",
        help=(
            "Request format GenMaster sends: gemini (Google Gemini API), openai-responses "
            "(OpenAI Responses format), or openai-chat (OpenAI Chat Completions format). "
            "Both OpenAI formats work at OpenAI or any endpoint that documents the selected "
            "format. A provider whose documentation says to use the OpenAI SDK with its own "
            "base URL accepts one of the OpenAI formats; check which, and which fields it "
            "supports."
        ),
    )

MODEL = typer.Option(
        None, "--model", metavar="MODEL",
        help=(f"Model name sent to the provider. Defaults to {DEFAULT_MODEL} for gemini; "
              "required otherwise.")
    )

BASE_URL = typer.Option(
        None, "--base-url", metavar="URL",
        help="Custom provider base URL where supported, including Gemini proxies."
    )

API_KEY_ENV = typer.Option(
        None,
        "--api-key-env",
        metavar="ENV_VAR",
        help=(
            "Required. Name of the environment variable that holds your API key, such as "
            "GEMINI_API_KEY. Give the name, never the key itself."
        ),
    )

MAX_OUTPUT_TOKENS = typer.Option(
        None,
        "--max-output-tokens",
        metavar="N",
        help=(
            "Sets max_tokens (openai-chat) or max_output_tokens (openai-responses, gemini). "
            "For another spelling, leave the curated setting unset and use "
            "generation.extra_body. Must be >= 1."
        ),
    )

THINKING_LEVEL = typer.Option(
        None,
        "--thinking-level",
        metavar="LEVEL",
        help=(
            "Sets reasoning_effort (openai-chat), reasoning.effort (openai-responses) or "
            "thinking_level (gemini). Accepted values, and whether the field is used, depend "
            "on your provider and model. Omit to use the model default; the literal 'none' "
            "is sent as a value, not treated as omission."
        ),
    )

MEDIA_RESOLUTION = typer.Option(
        None,
        "--media-resolution",
        metavar="LEVEL",
        help=(
            "Resolution for Gemini image, video and PDF attachments (e.g. low, medium, high, "
            "ultra_high). Omit to use the model default."
        ),
    )

CONCURRENCY = typer.Option(
        5, "--concurrency", metavar="N", help="Maximum simultaneous requests; must be >= 1."
    )

RETRY_COUNT = typer.Option(
        3,
        "--retry-count",
        metavar="N",
        help=(
            "Additional automatic calls when transport proves nothing was sent, after 429, "
            "or after 503 with usable Retry-After; one shared budget across eligible causes. "
            "Must be >= 0."
        ),
    )

TIMEOUT_HELP = (
    "How long GenMaster waits for each response, in seconds, from 1 to 86400. A slow service "
    "tier can need 900 or more. Never sent to the provider, and not used by Gemini batch."
)

TIMEOUT_SECONDS = typer.Option(
    DEFAULT_TIMEOUT_SECONDS, "--timeout-seconds", metavar="N", help=TIMEOUT_HELP
)

STRICT_SCHEMA = typer.Option(
        False,
        "--strict-schema/--no-strict-schema",
        help="Request strict schema enforcement; only relevant to structured output.",
    )

EXTRA_BODY = typer.Option(
    None, "--extra-body", metavar="JSON",
    help="Repeatable JSON object of extra settings for your provider, passed on as written; "
         "duplicate top-level keys refuse. "
         "On update, replaces saved extra settings; {} clears them; "
         "omission preserves them.",
)
EXTRA_BODY_FILE = typer.Option(
    None, "--extra-body-file", metavar="PATH",
    help="Repeatable JSON-object file imported at authoring; combines with --extra-body "
         "without duplicate top-level keys. Update replaces saved extra settings; {} clears them.",
)


def parse_extras(inline: list[str] | None, files: list[Path] | None) -> dict[str, Any] | None:
    """Import objects once; no file path enters recipe or approval evidence."""
    if not inline and not files:
        return None
    combined: dict[str, Any] = {}
    try:
        inputs = [("--extra-body", value) for value in inline or []]
        inputs.extend((str(path), path.read_text(encoding="utf-8")) for path in files or [])
        for source, text in inputs:
            value = json.loads(text)
            if not isinstance(value, dict):
                raise ValueError(f"{source} must contain a JSON object.")
            for key in value:
                if key in combined:
                    raise ValueError(f"Duplicate top-level extra_body key {key!r}; "
                                     "put related nested settings in one object.")
            combined.update(value)
    except (OSError, ValueError) as error:
        raise AppError(INVALID_REQUEST, f"Invalid extra settings: {error}") from error
    return combined
