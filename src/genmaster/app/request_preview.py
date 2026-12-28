"""Credential-free request fields and schema warnings for recipe previews."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, TypedDict

from genmaster.file_input import guess_mime_type
from genmaster.project.models import RecipeConfig
from genmaster.project.paths import ProjectPaths
from genmaster.providers.models import GenerationFilePart, ProviderRequest
from genmaster.providers.registry import FORMATS, prepare_batch_request, prepare_request
from genmaster.providers.request_fields import project_request_fields
from genmaster.runs.requests import load_run_output_schema, unsendable_reason
from genmaster.runs.storage import RunPaths
from genmaster.schema import load_and_validate_schema, openai_strict_schema_warnings


@dataclass(frozen=True)
class UnsendableRow:
    """One row of a preview that will fail before anything is sent for it."""

    row: str
    recipe_name: str
    reason: str


@dataclass(frozen=True)
class RowsToSend:
    """The rows one approval covers, each with its job ID and the recipe it uses.

    Every fact of a preview that depends on rows is read from here, so that no two of them
    can describe different rows.
    """

    rows: Sequence[tuple[str, str, Mapping[str, str]]]
    # Those that will fail before anything is sent for them.
    unsendable: list[UnsendableRow]

    @property
    def recipe_names(self) -> set[str]:
        return {recipe_name for _, recipe_name, _ in self.rows}

    def going_to(self, recipe_name: str) -> list[Mapping[str, str]]:
        """The rows this recipe will send, without those that will fail first."""
        staying = {(item.row, item.recipe_name) for item in self.unsendable}
        return [
            row for job_id, name, row in self.rows
            if name == recipe_name and (job_id, name) not in staying
        ]


def rows_to_send(
    rows: Iterable[tuple[str, str, Mapping[str, str]]],
    configs: Mapping[str, RecipeConfig],
    staying: Mapping[tuple[str, str], str],
) -> RowsToSend:
    """Check each (job ID, recipe name, row) about to be sent; reads no file content.

    `staying` gives a reason for each row that an approval already said would not be sent.
    """

    covered = list(rows)
    unsendable = []
    for job_id, recipe_name, row in covered:
        config = configs.get(recipe_name)
        reason = (
            f"the project has no recipe named {recipe_name}"
            if config is None
            else unsendable_reason(config, row)
        )
        reason = reason or staying.get((job_id, recipe_name))
        if reason is not None:
            unsendable.append(UnsendableRow(job_id, recipe_name, reason))
    return RowsToSend(covered, unsendable)


class RecipeRequestPreview(TypedDict):
    request_fields: list[str]
    schema_warnings: list[str]


def recipe_request_preview(
    config: RecipeConfig,
    schema: dict[str, Any] | None,
    *,
    rows: Iterable[Mapping[str, str]],
    batch: bool,
    schema_filename: str | None = None,
) -> RecipeRequestPreview:
    """Project one recipe through the same pure preparation used by dispatch.

    Only path-cell names enter the representative request; no row content, file
    bytes, credential or client is needed. One loaded schema supplies both the
    request-field projection and strict-schema warnings. One-shot previews name
    the authored schema; saved and frozen recipes name their copied schema asset.
    """
    generation = config.generation
    request = ProviderRequest(
        job_id="preview",
        request_text="",
        structured_output=config.schema_config.structured_output,
        schema_mode=config.schema_config.schema_mode,
        schema=schema,
        system_instruction=None,
        file_parts=_representative_file_parts(rows, config.input.attachment_path_fields),
        extra_body=dict(generation.extra_body),
    )
    if schema_filename is None and config.schema_config.schema_file:
        schema_filename = Path(config.schema_config.schema_file).name
    prepare = prepare_batch_request if batch else prepare_request
    request_fields = project_request_fields(
        prepare(request, generation),
        api_format=generation.api_format,
        schema_filename=schema_filename,
        provider_options_field=config.input.provider_options_field,
        batch=batch,
    )
    account_settings = FORMATS[generation.api_format].account_settings
    if account_settings is not None:
        request_fields += account_settings(generation.base_url)
    return RecipeRequestPreview(
        request_fields=request_fields,
        schema_warnings=(
            openai_strict_schema_warnings(
                schema, api_format=generation.api_format,
                strict_schema=generation.strict_schema,
            )
            if schema is not None else []
        ),
    )


def live_recipe_request_preview(
    project_root: Path, config: RecipeConfig, *,
    rows: Iterable[Mapping[str, str]], batch: bool,
) -> RecipeRequestPreview:
    schema = None
    if config.schema_config.structured_output and config.schema_config.schema_file:
        root = ProjectPaths.for_root(project_root).recipe_root(config.recipe.name)
        schema = load_and_validate_schema(root / config.schema_config.schema_file)
    return recipe_request_preview(config, schema, rows=rows, batch=batch)


def frozen_recipe_request_preview(
    run_root: Path, config: RecipeConfig, *,
    rows: Iterable[Mapping[str, str]], batch: bool,
) -> RecipeRequestPreview:
    schema = load_run_output_schema(
        RunPaths.for_root(run_root), config, recipe_name=config.recipe.name,
    )
    return recipe_request_preview(config, schema, rows=rows, batch=batch)


def _representative_file_parts(
    rows: Iterable[Mapping[str, str]], attachment_path_fields: Sequence[str],
) -> tuple[GenerationFilePart, ...]:
    """Cover every selected MIME type with its first filename, reading no bytes."""
    examples: dict[str, Path] = {}
    for row in rows:
        for field_name in attachment_path_fields:
            cell = row.get(field_name, "").strip()
            if cell:
                path = Path(cell)
                examples.setdefault(guess_mime_type(path), path)
    return tuple(
        GenerationFilePart(path=path, mime_type=mime_type, display_name=path.name)
        for mime_type, path in examples.items()
    )
