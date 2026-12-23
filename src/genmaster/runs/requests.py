"""Build provider-neutral requests from frozen run artifacts."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from genmaster.file_input import guess_mime_type, resolve_attachment_path, sha256_bytes
from genmaster.project.models import RecipeConfig
from genmaster.project.paths import resolve_safe_workspace_relative_path
from genmaster.prompts import (
    render_customized_prompt,
    render_default_payload,
    render_file_payload,
    validate_customized_prompt,
)
from genmaster.providers.models import GenerationFilePart, ProviderRequest
from genmaster.providers.provider_options import merge_row_provider_options
from genmaster.runs.models import JobManifest
from genmaster.runs.storage import RunPaths, RunStorage
from genmaster.schema import load_and_validate_schema


@dataclass(frozen=True)
class RunRequestContext:
    """Prepared prompt assets reused while building job requests."""

    prepared_prompt_assets: dict[str, str]


def load_run_request_context(
    paths: RunPaths,
    config: RecipeConfig,
    *,
    recipe_name: str | None = None,
) -> RunRequestContext:
    """Load prompt assets and validate customized placeholders once per run."""

    if config.prompt.mode == "customized":
        template_path = _resolve_prompt_asset(
            paths, config.prompt.prompt_file, recipe_name=recipe_name
        )
        template = template_path.read_text(encoding="utf-8")
        validate_customized_prompt(template, config.input.selected_fields)
        prepared = {"template": template}
        if config.prompt.system_prompt_file:
            instructions = _resolve_prompt_asset(
                paths, config.prompt.system_prompt_file, recipe_name=recipe_name,
            ).read_text(encoding="utf-8")
            validate_customized_prompt(instructions, config.input.selected_fields)
            prepared["system_instruction"] = instructions
        return RunRequestContext(prepared_prompt_assets=prepared)

    prepared: dict[str, str] = {}
    if config.prompt.system_prompt_file:
        prepared["system_instruction"] = (
            (
                _resolve_prompt_asset(
                    paths, config.prompt.system_prompt_file, recipe_name=recipe_name
                )
            )
            .read_text(encoding="utf-8")
            .strip()
        )
    if config.prompt.user_suffix_file:
        prepared["user_suffix"] = (
            (_resolve_prompt_asset(paths, config.prompt.user_suffix_file, recipe_name=recipe_name))
            .read_text(encoding="utf-8")
            .strip()
        )
    return RunRequestContext(prepared_prompt_assets=prepared)


def _resolve_prompt_asset(
    paths: RunPaths,
    filename: str | None,
    *,
    recipe_name: str | None = None,
) -> Path:
    if not filename:
        raise ValueError("Run prompt asset filename is required.")
    name = recipe_name or RunStorage(paths.root).snapshot().run.recipe_name
    base_dir = RunStorage(paths.root).recipe_asset_dir(name, "prompts")
    return resolve_safe_workspace_relative_path(
        base_dir,
        filename,
        boundary_label="run prompts",
    )


def build_provider_request(
    *,
    paths: RunPaths,
    config: RecipeConfig,
    manifest: JobManifest,
    context: RunRequestContext,
    schema: Optional[Dict[str, Any]],
) -> ProviderRequest:
    """Build one provider-neutral request from an already loaded frozen Job."""
    system_instruction, request_text = build_request_text(
        context.prepared_prompt_assets,
        config,
        manifest,
    )
    if config.schema_config.schema_mode == "schema-in-prompt":
        if schema is None:
            raise ValueError("schema-in-prompt requires a frozen schema.")
        block = "Respond with only a JSON object that matches this JSON Schema:\n" + json.dumps(
            schema, separators=(",", ":"), ensure_ascii=False,
        )
        system_instruction = (system_instruction + "\n\n" if system_instruction else "") + block
    file_parts = build_file_parts(paths, config, manifest)
    if (
        config.prompt.mode == "default"
        and config.input.attachment_path_fields
        and not config.input.selected_fields
        and not file_parts
    ):
        raise ValueError(
            "This row has nothing to send: the recipe sends only files, and every file column "
            "is blank here."
        )
    return ProviderRequest(
        job_id=manifest.job_id,
        request_text=request_text,
        structured_output=config.schema_config.structured_output,
        schema_mode=config.schema_config.schema_mode,
        schema=schema,
        system_instruction=system_instruction,
        file_parts=file_parts,
        # The one place effective extras are resolved: frozen recipe defaults plus this
        # job's own row cell, merged and validated. A fresh dictionary per job, so parallel
        # workers never share one mutable dictionary with the frozen recipe.
        extra_body=merge_row_provider_options(
            generation=config.generation,
            structured_output=config.schema_config.structured_output,
            schema_mode=config.schema_config.schema_mode,
            source_row_data=manifest.source_row_data,
            provider_options_field=config.input.provider_options_field,
        ),
    )


def build_request_text(
    prepared: dict[str, str],
    config: RecipeConfig,
    manifest: JobManifest,
) -> tuple[str | None, str]:
    """Render the provider-visible prompt text for one job."""

    if config.prompt.mode == "customized":
        instructions = (
            render_customized_prompt(prepared["system_instruction"], config.input.selected_fields,
                                     manifest.source_row_data)
            if "system_instruction" in prepared else None
        )
        return instructions, render_customized_prompt(
            prepared["template"], config.input.selected_fields, manifest.source_row_data,
        )

    if not config.input.attachment_path_fields:
        payload = render_default_payload(config.input.selected_fields, manifest.source_row_data)
    else:
        payload = render_file_payload(
            manifest.source_row_data,
            selected_fields=config.input.selected_fields,
        )
    user_suffix = prepared.get("user_suffix", "")
    parts = [part for part in [payload, user_suffix] if part]
    return prepared.get("system_instruction"), "\n\n".join(parts)


def build_file_parts(
    paths: RunPaths,
    config: RecipeConfig,
    manifest: JobManifest,
) -> list[GenerationFilePart]:
    """Build the file attachments for one job, reading each file where it lives."""

    # Column order in attachment_path_fields is the attachment order in the request.
    # Repeated paths within a row are not deduplicated: the batch path dedupes
    # globally by (path, sha256), and in the sync path duplication is the operator's
    # choice.
    parts: list[GenerationFilePart] = []
    for field in config.input.attachment_path_fields:
        if field not in manifest.source_row_data:
            raise ValueError(
                f"Attachment column {field!r} is not in this run's data. Correct the data or "
                "the recipe, then start a new run."
            )
        cell = manifest.source_row_data[field].strip()
        if not cell:
            # A blank cell means "no attachment in this column", not an error.
            continue
        file_path = resolve_attachment_path(cell)
        if not file_path.is_file():
            raise ValueError(f"Attached source file is missing: {cell}.")
        # The attachment is not part of the run, so there is nothing to compare against. The
        # hash of the bytes read here — taken when the request is prepared — goes into the
        # attempt, which is what makes two attempts over a file that changed in between
        # distinguishable after the fact.
        payload = file_path.read_bytes()
        parts.append(
            GenerationFilePart(
                path=file_path,
                mime_type=guess_mime_type(file_path),
                display_name=file_path.name,
                sha256=sha256_bytes(payload),
            )
        )
    return parts



def load_run_output_schema(
    paths: RunPaths, config: RecipeConfig, *, recipe_name: str
) -> dict[str, Any] | None:
    """Validate a frozen schema before new dispatch, without changing historical reads."""
    if not config.schema_config.structured_output or not config.schema_config.schema_file:
        return None
    return load_and_validate_schema(
        RunStorage(paths.root).recipe_asset_dir(recipe_name, "schema")
        / config.schema_config.schema_file
    )
