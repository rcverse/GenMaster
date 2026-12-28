"""Build provider-neutral requests from frozen run artifacts."""

from __future__ import annotations

import json
from collections.abc import Collection
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Callable, Dict, Mapping, Optional

from genmaster.errors import RowOptionsError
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
    # Jobs whose approval said that they would not be sent. They stay behind even when what
    # stopped them is gone, such as a missing file that has since appeared.
    held_back: frozenset[str] = frozenset()

    def columns(self, config: RecipeConfig) -> list[str]:
        """The columns whose text reaches a request, in the order they first appear."""
        if config.prompt.mode != "customized":
            return list(config.input.selected_fields)
        used = [column for columns in self.part_columns(config).values() for column in columns]
        return list(dict.fromkeys(used))

    def part_columns(self, config: RecipeConfig) -> dict[str, list[str]]:
        """The columns each part of a customized prompt uses, under its asset's name."""
        assets = self.prepared_prompt_assets
        return {
            role: list(
                dict.fromkeys(
                    validate_customized_prompt(assets[role], config.input.selected_fields)
                )
            )
            for role in ("system_instruction", "template")
            if role in assets
        }


def load_run_request_context(
    paths: RunPaths,
    config: RecipeConfig,
    *,
    recipe_name: str | None = None,
    held_back: Collection[str] = (),
) -> RunRequestContext:
    """Load a frozen run's prompt assets once for all its requests."""

    context = load_request_context(
        config, lambda name: _resolve_prompt_asset(paths, name, recipe_name=recipe_name)
    )
    return replace(context, held_back=frozenset(held_back))


def load_request_context(
    config: RecipeConfig, asset: Callable[[str | None], Path]
) -> RunRequestContext:
    """Load prompt assets and validate customized placeholders; ``asset`` locates one file."""

    if config.prompt.mode == "customized":
        template = asset(config.prompt.prompt_file).read_text(encoding="utf-8")
        validate_customized_prompt(template, config.input.selected_fields)
        prepared = {"template": template}
        if config.prompt.system_prompt_file:
            instructions = asset(config.prompt.system_prompt_file).read_text(encoding="utf-8")
            validate_customized_prompt(instructions, config.input.selected_fields)
            prepared["system_instruction"] = instructions
        return RunRequestContext(prepared_prompt_assets=prepared)

    prepared: dict[str, str] = {}
    for role, name in (
        ("system_instruction", config.prompt.system_prompt_file),
        ("user_suffix", config.prompt.user_suffix_file),
    ):
        if name:
            prepared[role] = asset(name).read_text(encoding="utf-8").strip()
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
    config: RecipeConfig,
    manifest: JobManifest,
    context: RunRequestContext,
    schema: Optional[Dict[str, Any]],
) -> ProviderRequest:
    """Build one provider-neutral request from an already loaded frozen Job."""
    system_instruction, request_text = render_prompt(context, config, manifest, schema)
    file_parts = build_file_parts(config, manifest)
    if _sends_only_files(config) and not file_parts:
        raise ValueError(
            "This row has nothing to send: the recipe sends only files, and every file column "
            "is blank here."
        )
    # The one place effective extras are resolved: frozen recipe defaults plus this
    # job's own row cell, merged and validated. A fresh dictionary per job, so parallel
    # workers never share one mutable dictionary with the frozen recipe.
    extra_body = _row_options(config, manifest.source_row_data)
    # Last, so that a row that still cannot be sent says why.
    if manifest.job_id in context.held_back:
        raise ValueError(
            "The approved preview said that this row would not be sent, so it was left out. "
            "Preview a resume to send it."
        )
    return ProviderRequest(
        job_id=manifest.job_id,
        request_text=request_text,
        structured_output=config.schema_config.structured_output,
        schema_mode=config.schema_config.schema_mode,
        schema=schema,
        system_instruction=system_instruction,
        file_parts=file_parts,
        extra_body=extra_body,
    )


def render_prompt(
    context: RunRequestContext,
    config: RecipeConfig,
    manifest: JobManifest,
    schema: Optional[Dict[str, Any]],
) -> tuple[str | None, str]:
    """All the text one job sends: its instructions, with any schema block, and its message."""

    instructions, message = build_request_text(context.prepared_prompt_assets, config, manifest)
    if config.schema_config.schema_mode != "schema-in-prompt":
        return instructions, message
    if schema is None:
        raise ValueError("schema-in-prompt requires a frozen schema.")
    block = "Respond with only a JSON object that matches this JSON Schema:\n" + json.dumps(
        schema, separators=(",", ":"), ensure_ascii=False,
    )
    return (instructions + "\n\n" if instructions else "") + block, message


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


def build_file_parts(config: RecipeConfig, manifest: JobManifest) -> list[GenerationFilePart]:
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



def unsendable_reason(config: RecipeConfig, row: Mapping[str, str]) -> str | None:
    """Why this row would fail before anything is sent, as far as local files can tell.

    Reads no file content. It names a file, never its folder: this text goes into previews.
    """

    fields = config.input.attachment_path_fields
    cells = {field: row.get(field, "").strip() for field in fields}
    for field, cell in cells.items():
        if not cell:
            continue
        try:
            path = resolve_attachment_path(cell)
        except ValueError:
            return f"not a full path: {Path(cell).name} (column {field})"
        if not path.is_file():
            return f"file not found: {path.name} (column {field})"
        try:
            path.open("rb").close()
        except OSError:
            return f"file cannot be opened: {path.name} (column {field})"
    if _sends_only_files(config) and not any(cells.values()):
        return "nothing to send, because every file column is blank"
    try:
        _row_options(config, row)
    except RowOptionsError:
        return f"its extra settings cannot be used (column {config.input.provider_options_field})"
    return None


def _row_options(config: RecipeConfig, row: Mapping[str, str]) -> dict[str, Any]:
    return merge_row_provider_options(
        generation=config.generation,
        structured_output=config.schema_config.structured_output,
        schema_mode=config.schema_config.schema_mode,
        source_row_data=row,
        provider_options_field=config.input.provider_options_field,
    )


def _sends_only_files(config: RecipeConfig) -> bool:
    return (
        config.prompt.mode == "default"
        and bool(config.input.attachment_path_fields)
        and not config.input.selected_fields
    )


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
