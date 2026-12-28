"""Atomic recipe commands."""

from __future__ import annotations

from pathlib import Path
from typing import cast

import typer

from genmaster.app import recipes
from genmaster.app.recipes import RecipeDefinition
from genmaster.cli.commands import _recipe_options as recipe_options
from genmaster.cli.commands._shared import CommandOutput, app_call, invocation_context
from genmaster.cli.help import Commands
from genmaster.types import ApiFormat, PromptMode, SchemaMode

recipe_app = typer.Typer(
    cls=Commands, help="Create and manage recipes.", no_args_is_help=True
)

_CREATE_EXAMPLE = (
    "\b\nExamples:\n"
    "  genmaster recipe create demo summary --prompt-mode default "
    "--prompt-instructions system.txt --field title --no-structured-output "
    "--api-key-env GEMINI_API_KEY\n"
    "  genmaster --no-input --output jsonl recipe create demo summary "
    "--prompt-mode default --prompt-instructions system.txt --field title --no-structured-output "
    "--api-key-env GEMINI_API_KEY\n"
    "\nEach setting is sent as the request field shown in the preview. Check that field in your\n"
    "provider's documentation; put the provider's own spelling under generation.extra_body "
    "instead."
)


@recipe_app.command(epilog=_CREATE_EXAMPLE)
def create(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project that owns the recipe."),
    name: str = typer.Argument(..., help="New recipe name."),
    prompt_mode: str = recipe_options.PROMPT_MODE,
    prompt_instructions: Path | None = recipe_options.PROMPT_INSTRUCTIONS,
    prompt_user: Path | None = recipe_options.PROMPT_USER,
    field: list[str] | None = recipe_options.FIELD,
    attachment_field: list[str] | None = recipe_options.ATTACHMENT_FIELD,
    provider_options_field: str | None = recipe_options.PROVIDER_OPTIONS_FIELD,
    structured_output: bool = recipe_options.STRUCTURED_OUTPUT,
    schema: Path | None = recipe_options.SCHEMA,
    schema_mode: str = recipe_options.SCHEMA_MODE,
    api_format: str = recipe_options.API_FORMAT,
    model: str | None = recipe_options.MODEL,
    base_url: str | None = recipe_options.BASE_URL,
    api_key_env: str | None = recipe_options.API_KEY_ENV,
    max_output_tokens: int | None = recipe_options.MAX_OUTPUT_TOKENS,
    thinking_level: str | None = recipe_options.THINKING_LEVEL,
    media_resolution: str | None = recipe_options.MEDIA_RESOLUTION,
    concurrency: int = recipe_options.CONCURRENCY,
    retry_count: int = recipe_options.RETRY_COUNT,
    timeout_seconds: int = recipe_options.TIMEOUT_SECONDS,
    extra_body: list[str] | None = recipe_options.EXTRA_BODY,
    extra_body_file: list[Path] | None = recipe_options.EXTRA_BODY_FILE,
    strict_schema: bool = recipe_options.STRICT_SCHEMA,
) -> None:
    """Create a recipe from explicit prompt, column, schema, and generation settings."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "recipe.create")
    request = recipes.CreateRecipeRequest(
        workspace_root=context.workspace_root,
        project_name=project,
        recipe_name=name,
        definition=RecipeDefinition(
            prompt_mode=cast(PromptMode, prompt_mode),
            prompt_paths=app_call(
                output,
                lambda: recipes.prompt_paths_for_roles(
                    prompt_mode, prompt_instructions, prompt_user
                ),
            ),
            selected_fields=field or [],
            attachment_path_fields=attachment_field or [],
            provider_options_field=provider_options_field,
            structured_output=structured_output,
            schema_path=schema,
            schema_mode=cast(SchemaMode, schema_mode),
            api_format=cast(ApiFormat, api_format),
            model=model,
            base_url=base_url,
            api_key_env=api_key_env,
            max_output_tokens=max_output_tokens,
            thinking_level=thinking_level,
            media_resolution=media_resolution,
            concurrency=concurrency,
            retry_count=retry_count,
            timeout_seconds=timeout_seconds,
            strict_schema=strict_schema,
            extra_body=app_call(
                output, lambda: recipe_options.parse_extras(extra_body, extra_body_file)
            )
            or {},
        ),
    )
    result = app_call(output, lambda: recipes.create_recipe(request))
    saved = f"Recipe {result.recipe_name} is saved in project {result.project_name}."
    output.result(result, title="Recipe created", said=(saved, "success"))


@recipe_app.command(name="list", epilog="\b\nExamples:\n  genmaster recipe list demo")
def list_recipes(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project whose recipes to list."),
) -> None:
    """List recipes in a project."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "recipe.list")
    result = app_call(output, lambda: recipes.list_recipes(context.workspace_root, project))
    output.collection(list(result), title="Recipes")


@recipe_app.command(epilog="\b\nExamples:\n  genmaster recipe show demo summary")
def show(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project that owns the recipe."),
    name: str = typer.Argument(..., help="Recipe name to inspect."),
) -> None:
    """Show full saved recipe configuration and asset names."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "recipe.show")
    result = app_call(output, lambda: recipes.show_recipe(context.workspace_root, project, name))
    output.result(result, title="Recipe")


@recipe_app.command(
    epilog="\b\nExamples:\n  genmaster recipe update demo summary --model gemini-3.7-pro"
)
def update(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project that owns the recipe."),
    name: str = typer.Argument(..., help="Recipe name to update."),
    prompt_mode: str | None = typer.Option(
        None,
        "--prompt-mode",
        metavar="{default|customized}",
        help="Change prompt assembly mode; omitted values stay unchanged.",
    ),
    prompt_instructions: Path | None = typer.Option(
        None, "--prompt-instructions", metavar="FILE",
        help="Replace the prompt, or the customized system prompt; omission preserves it.",
    ),
    prompt_user: Path | None = typer.Option(
        None, "--prompt-user", metavar="FILE",
        help="Replace the default suffix or customized user prompt; omission preserves it.",
    ),
    clear_prompt_instructions: bool = typer.Option(
        False, "--clear-prompt-instructions",
        help="Remove the optional customized system prompt; default mode requires its prompt.",
    ),
    clear_prompt_user: bool = typer.Option(
        False, "--clear-prompt-user", help="Remove the optional default user suffix.",
    ),
    field: list[str] | None = typer.Option(
        None,
        "--field",
        metavar="COLUMN",
        help="Replace the columns to send, repeatable; use --clear-fields to clear them.",
    ),
    clear_fields: bool = typer.Option(
        False, "--clear-fields", help="Clear the columns to send; not with --field."
    ),
    attachment_field: list[str] | None = typer.Option(
        None,
        "--attachment-field",
        metavar="COLUMN",
        help=(
            "Replace attachment-path columns, repeatable; use "
            "--clear-attachment-fields to clear them."
        ),
    ),
    clear_attachment_fields: bool = typer.Option(
        False,
        "--clear-attachment-fields",
        help="Clear attachment columns; cannot be combined with --attachment-field.",
    ),
    provider_options_field: str | None = typer.Option(
        None,
        "--provider-options-field",
        metavar="COLUMN",
        help=(
            "Set the CSV column holding extra settings for each row; supported on normal runs "
            "of all three formats, refused by Gemini batch. Use "
            "--clear-provider-options-field to remove it."
        ),
    ),
    clear_provider_options_field: bool = typer.Option(
        False,
        "--clear-provider-options-field",
        help=(
            "Clear the extra settings column; cannot be combined with "
            "--provider-options-field."
        ),
    ),
    structured_output: bool | None = typer.Option(
        None,
        "--structured-output/--no-structured-output",
        help="Enable or disable structured output; --schema supplies its schema.",
    ),
    schema: Path | None = typer.Option(
        None, "--schema", metavar="PATH", help="Replace the structured-output JSON schema."
    ),
    schema_mode: str | None = typer.Option(
        None,
        "--schema-mode",
        metavar="{schema-in-request|schema-in-prompt}",
        help="Change schema delivery mode; omission preserves the saved value.",
    ),
    clear_schema: bool = typer.Option(
        False, "--clear-schema", help="Clear the saved schema; cannot be combined with --schema."
    ),
    api_format: str | None = typer.Option(
        None,
        "--api-format",
        metavar="{gemini|openai-responses|openai-chat}",
        help=(
            "Change request format: gemini (Google Gemini API), openai-responses (OpenAI "
            "Responses format), or openai-chat (OpenAI Chat Completions format). Both OpenAI "
            "formats work at OpenAI or any endpoint that documents the selected format. "
            "Choose a model and any saved routing overrides explicitly."
        ),
    ),
    model: str | None = typer.Option(
        None, "--model", metavar="MODEL",
        help="Change the model; required when changing API format."
    ),
    base_url: str | None = typer.Option(
        None, "--base-url", metavar="URL",
        help="Set or reaffirm a custom provider base URL; choose or clear it on format changes."
    ),
    clear_base_url: bool = typer.Option(
        False, "--clear-base-url", help="Clear the saved provider base URL."
    ),
    api_key_env: str | None = typer.Option(
        None, "--api-key-env", metavar="ENV_VAR",
        help="Set or reaffirm the API-key variable. Format changes require an explicit value. "
        "An empty one clears it, for a base URL on this computer.",
    ),
    max_output_tokens: int | None = typer.Option(
        None,
        "--max-output-tokens",
        metavar="N",
        help=(
            "Sets max_tokens (openai-chat) or max_output_tokens (openai-responses, gemini). "
            "For another spelling, leave the curated setting unset and use "
            "generation.extra_body. Must be >= 1."
        ),
    ),
    clear_max_output_tokens: bool = typer.Option(
        False, "--clear-max-output-tokens", help="Clear the maximum-output-token limit."
    ),
    thinking_level: str | None = typer.Option(
        None,
        "--thinking-level",
        metavar="LEVEL",
        help=(
            "Sets reasoning_effort (openai-chat), reasoning.effort (openai-responses) or "
            "thinking_level (gemini). Accepted values, and whether the field is used, depend "
            "on your provider and model; the literal 'none' is sent as a value."
        ),
    ),
    clear_thinking_level: bool = typer.Option(
        False, "--clear-thinking-level", help="Clear the reasoning level."
    ),
    media_resolution: str | None = typer.Option(
        None,
        "--media-resolution",
        metavar="LEVEL",
        help=(
            "Set the Gemini image, video and PDF attachment resolution (e.g. low, medium, high, "
            "ultra_high)."
        ),
    ),
    clear_media_resolution: bool = typer.Option(
        False, "--clear-media-resolution", help="Clear the media resolution."
    ),
    concurrency: int | None = typer.Option(
        None, "--concurrency", metavar="N", help="Set simultaneous-request limit; must be >= 1."
    ),
    retry_count: int | None = typer.Option(
        None,
        "--retry-count",
        metavar="N",
        help=(
            "Additional automatic calls when transport proves nothing was sent, after 429, "
            "or after 503 with usable Retry-After; one shared budget across eligible causes. "
            "Must be >= 0."
        ),
    ),
    timeout_seconds: int | None = typer.Option(
        None, "--timeout-seconds", metavar="N", help=recipe_options.TIMEOUT_HELP
    ),
    extra_body: list[str] | None = typer.Option(
        None,
        "--extra-body",
        metavar="JSON",
        help=(
            f"{recipe_options.EXTRA_BODY_HELP} Replaces the saved extra settings; {{}} clears "
            "them; omission preserves them."
        ),
    ),
    extra_body_file: list[Path] | None = typer.Option(
        None,
        "--extra-body-file",
        metavar="PATH",
        help=(
            f"{recipe_options.EXTRA_BODY_FILE_HELP} Replaces the saved extra settings; {{}} "
            "clears them."
        ),
    ),
    strict_schema: bool | None = typer.Option(
        None,
        "--strict-schema/--no-strict-schema",
        help="Enable or disable strict structured-schema requests.",
    ),
) -> None:
    """Patch recipe settings; omitted values stay unchanged and clear flags remove values."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "recipe.update")
    unset = recipes.UNSET
    imported_extras = app_call(
        output, lambda: recipe_options.parse_extras(extra_body, extra_body_file)
    )
    request = recipes.UpdateRecipeRequest(
        workspace_root=context.workspace_root,
        project_name=project,
        recipe_name=name,
        prompt_mode=cast(PromptMode, prompt_mode) if prompt_mode is not None else unset,
        prompt_instructions=_patch_optional(
            output, prompt_instructions, clear_prompt_instructions, "prompt"),
        prompt_user=_patch_optional(output, prompt_user, clear_prompt_user, "user prompt"),
        selected_fields=_patch_list(output, field, clear_fields, "columns"),
        attachment_path_fields=_patch_list(
            output, attachment_field, clear_attachment_fields, "attachment columns"
        ),
        provider_options_field=_patch_optional(
            output, provider_options_field, clear_provider_options_field, "extra settings column"
        ),
        structured_output=structured_output if structured_output is not None else unset,
        schema_path=_patch_optional(output, schema, clear_schema, "schema"),
        schema_mode=cast(SchemaMode, schema_mode) if schema_mode is not None else unset,
        api_format=cast(ApiFormat, api_format) if api_format is not None else unset,
        model=model if model is not None else unset,
        base_url=_patch_optional(output, base_url, clear_base_url, "base URL"),
        api_key_env=api_key_env if api_key_env is not None else unset,
        max_output_tokens=_patch_optional(
            output, max_output_tokens, clear_max_output_tokens, "max output tokens"
        ),
        thinking_level=_patch_optional(
            output,
            thinking_level,
            clear_thinking_level,
            "thinking level",
        ),
        media_resolution=_patch_optional(
            output,
            media_resolution,
            clear_media_resolution,
            "media resolution",
        ),
        concurrency=concurrency if concurrency is not None else unset,
        retry_count=retry_count if retry_count is not None else unset,
        timeout_seconds=timeout_seconds if timeout_seconds is not None else unset,
        extra_body=imported_extras if imported_extras is not None else unset,
        strict_schema=strict_schema if strict_schema is not None else unset,
    )
    result = app_call(output, lambda: recipes.update_recipe(request))
    saved = f"Recipe {result.recipe_name} is saved in project {result.project_name}."
    output.result(result, title="Recipe updated", said=(saved, "success"))


@recipe_app.command(epilog="\b\nExamples:\n  genmaster recipe duplicate demo summary summary-v2")
def duplicate(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project that owns the recipes."),
    source: str = typer.Argument(..., help="Existing recipe name to copy."),
    target: str = typer.Argument(..., help="New recipe name."),
) -> None:
    """Duplicate a recipe under a new name without changing the source."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "recipe.duplicate")
    result = app_call(
        output,
        lambda: recipes.duplicate_recipe(
            recipes.DuplicateRecipeRequest(context.workspace_root, project, source, target)
        ),
    )
    saved = f"Recipe {result.recipe_name} is saved in project {result.project_name}."
    output.result(result, title="Recipe duplicated", said=(saved, "success"))


def _patch_list(output: CommandOutput, value, clear: bool, label: str):
    if value is not None and clear:
        output.fail(recipes.AppError("invalid_request", f"Cannot set and clear {label}."))
    if clear:
        return []
    return value if value is not None else recipes.UNSET


def _patch_optional(output: CommandOutput, value, clear: bool, label: str):
    if value is not None and clear:
        output.fail(recipes.AppError("invalid_request", f"Cannot set and clear {label}."))
    if clear:
        return None
    return value if value is not None else recipes.UNSET
