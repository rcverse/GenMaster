"""Project creation and recipe loading services."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path
from shutil import copy2, copytree
from typing import Any, TypeVar, cast

from pydantic import BaseModel, ValidationError

from genmaster.csv_input import (
    read_csv_headers,
    validate_selected_fields,
    write_source_rows,
)
from genmaster.errors import PromptValidationError, SchemaFileError
from genmaster.io import utc_now
from genmaster.project.models import (
    LoggingConfig,
    ProjectConfig,
    ProjectExportConfig,
    ProjectSection,
    RecipeConfig,
    RecipeGenerationConfig,
    RecipeInputConfig,
    RecipePromptConfig,
    RecipeSchemaConfig,
    RecipeSection,
    resolve_authoring_model,
)
from genmaster.project.paths import (
    ProjectPaths,
    atomic_write_yaml,
    normalize_workspace_name,
    read_yaml_file,
)
from genmaster.prompts import (
    PromptRoles,
    analyze_prompt_roles,
    validate_customized_prompt,
    validate_prompt_assets,
)
from genmaster.providers.contract import DEMOTED_GENERATION_KEYS, demoted_generation_keys_error
from genmaster.providers.provider_options import validate_recipe_provider_options
from genmaster.providers.registry import ensure_authoring_api_format, validate_configuration
from genmaster.schema import answer_columns, load_and_validate_schema
from genmaster.suggest import command
from genmaster.types import ApiFormat, PromptMode, SchemaMode


class _NotSet(Enum):
    VALUE = auto()


_UNSET = _NotSet.VALUE
_GENERATION_UNSET = _NotSet.VALUE


@dataclass(frozen=True)
class RecipeUpsertRequest:
    """Inputs required to create or replace a recipe inside a project."""

    recipe_name: str
    prompt_mode: PromptMode
    prompt_paths: list[Path]
    selected_fields: list[str]
    structured_output: bool = False
    schema_mode: SchemaMode = "schema-in-request"
    schema_path: Path | None = None
    api_format: ApiFormat | _NotSet = _GENERATION_UNSET
    model: str | None | _NotSet = _GENERATION_UNSET
    base_url: str | None | _NotSet = _GENERATION_UNSET
    api_key_env: str | None | _NotSet = _GENERATION_UNSET
    max_output_tokens: int | None | _NotSet = _GENERATION_UNSET
    thinking_level: str | None | _NotSet = _GENERATION_UNSET
    media_resolution: str | None | _NotSet = _GENERATION_UNSET
    concurrency: int | _NotSet = _GENERATION_UNSET
    retry_count: int | _NotSet = _GENERATION_UNSET
    timeout_seconds: int | _NotSet = _GENERATION_UNSET
    strict_schema: bool | _NotSet = _GENERATION_UNSET
    extra_body: dict[str, Any] | _NotSet = _GENERATION_UNSET
    attachment_path_fields: list[str] | _NotSet = _GENERATION_UNSET
    provider_options_field: str | None | _NotSet = _GENERATION_UNSET


@dataclass(frozen=True)
class ProjectScaffoldRequest:
    """Inputs required to create a project workspace with no recipe yet."""

    project_root: Path
    project_name: str
    fieldnames: list[str]
    rows: list[dict[str, str]]
    # The user's comma CSV, which is kept byte for byte in place of the rows.
    source_csv: bytes | None = None


def scaffold_project(request: ProjectScaffoldRequest) -> None:
    """Create a project workspace and an editable source CSV, without a recipe.

    Setup is two steps: this establishes the data, and the recipe hub establishes the
    prompt. A project with no recipe is a valid intermediate state.
    """

    project_paths = ProjectPaths.for_root(request.project_root)
    if project_paths.project_file.exists():
        raise ValueError(
            f"Project {request.project_name!r} already exists. "
            "Choose a different name or remove the existing project first."
        )
    _create_project_directories(project_paths)
    ensure_workspace_gitignore(project_paths.root)
    try:
        if request.source_csv is not None:
            project_paths.source_csv.write_bytes(request.source_csv)
        else:
            write_source_rows(
                project_paths.source_csv,
                request.rows,
                fieldnames=request.fieldnames,
            )
        # Last, because other commands can use the project once this file is there.
        atomic_write_yaml(
            project_paths.project_file,
            ProjectConfig(
                project=ProjectSection(name=request.project_name, created_at=utc_now()),
                export=ProjectExportConfig(),
                logging=LoggingConfig(),
            ).model_dump(mode="json"),
        )
    except Exception:
        shutil.rmtree(project_paths.root, ignore_errors=True)
        raise


def validate_attachment_columns(headers: list[str], *, attachment_fields: list[str]) -> None:
    """Fail at configuration time when a recipe names a column the source does not have."""

    for attachment_field in attachment_fields:
        if attachment_field not in headers:
            available = ", ".join(headers) if headers else "-"
            raise PromptValidationError(
                f"Attachment column {attachment_field!r} is missing from the source CSV. "
                f"Available headers: {available}."
            )


_Settings = TypeVar("_Settings", bound=BaseModel)


def _validated(
    model: type[_Settings], path: Path, payload: dict[str, Any] | None = None
) -> _Settings:
    """Read a settings file a person may have edited, naming the file and the setting at fault."""

    try:
        return model.model_validate(read_yaml_file(path) if payload is None else payload)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(map(str, item['loc']))}: {item['msg'].removeprefix('Value error, ')}"
            for item in error.errors()
        )
        raise ValueError(f"{path} has a setting GenMaster cannot use. {problems}") from error


def load_project_config(project_root: Path) -> ProjectConfig:
    """Load project.yaml from disk."""

    project_paths = ProjectPaths.for_root(project_root)
    return _validated(ProjectConfig, project_paths.project_file)


# The strict authoring surface of recipe.yaml: every section key GenMaster owns.
# Frozen run configs never pass through this authoring audit. Their parameter
# contract marker controls dispatch, while conversion preserves historical meaning.
_RECIPE_SECTION_KEYS: dict[str, frozenset[str]] = {
    "recipe": frozenset({"name", "created_at"}),
    "input": frozenset(
        {
            "selected_fields",
            "attachment_path_fields",
            "provider_options_field",
        }
    ),
    "prompt": frozenset({"mode", "system_prompt_file", "user_suffix_file", "prompt_file"}),
    # Written under the "schema" alias; "schema_config" parses via populate_by_name.
    "schema": frozenset({"structured_output", "schema_file", "schema_mode"}),
    "schema_config": frozenset({"structured_output", "schema_file", "schema_mode"}),
    "generation": frozenset(RecipeGenerationConfig.model_fields),
}


def _audit_recipe_authoring_keys(payload: Any, *, recipe_file: Path) -> None:
    """Refuse recipe.yaml keys GenMaster does not own, before Pydantic can drop them.

    Demoted keys (seed, cache_enabled, cache_ttl_seconds) get their specific
    moved-to-extra_body remedy; everything unknown fails plainly.
    """

    if not isinstance(payload, dict):
        return
    unknown_sections = sorted(
        key for key in payload if isinstance(key, str) and key not in _RECIPE_SECTION_KEYS
    )
    if unknown_sections:
        raise ValueError(
            f"Unknown section(s) in {recipe_file}: {', '.join(unknown_sections)}. Known "
            "recipe.yaml sections: generation, input, prompt, recipe, schema. Fix or "
            "remove them: unknown keys fail rather than being silently dropped."
        )
    for section, known_keys in _RECIPE_SECTION_KEYS.items():
        content = payload.get(section)
        if not isinstance(content, dict):
            continue
        if section == "generation":
            ensure_authoring_api_format(content.get("api_format"))
        unknown = sorted(
            key for key in content if isinstance(key, str) and key not in known_keys
        )
        if not unknown:
            continue
        if section == "generation":
            demoted = [key for key in unknown if key in DEMOTED_GENERATION_KEYS]
            if demoted:
                raise demoted_generation_keys_error(demoted, location=str(recipe_file))
            raise ValueError(
                f"Unknown generation key(s) in {recipe_file}: {', '.join(unknown)}. The "
                "generation section is curated: unknown keys fail rather than being "
                "silently dropped. Fix the name, or move provider-specific knobs under "
                "generation.extra_body (Gemini batch refuses extra settings). "
                "See docs/cli-reference.md."
            )
        raise ValueError(
            f"Unknown {section} key(s) in {recipe_file}: {', '.join(unknown)}. Fix or "
            "remove them: unknown keys fail rather than being silently dropped."
        )


def load_recipe_config(project_root: Path, recipe_name: str) -> RecipeConfig:
    """Load recipes/<name>/recipe.yaml from disk."""

    project_paths = ProjectPaths.for_root(project_root)
    recipe_file = project_paths.recipe_config_file(recipe_name)
    recipe_payload = read_yaml_file(recipe_file)
    _audit_recipe_authoring_keys(recipe_payload, recipe_file=recipe_file)
    return _validated(RecipeConfig, recipe_file, recipe_payload)


def recipe_prompt_fields(project_root: Path, config: RecipeConfig) -> list[str]:
    return recipe_prompt_roles(project_root, config).sent_fields


def recipe_prompt_roles(project_root: Path, config: RecipeConfig) -> PromptRoles:
    """Inspect admitted asset roles through the shared template grammar."""

    root = ProjectPaths.for_root(project_root).recipe_root(config.recipe.name)
    names = (
        [config.prompt.system_prompt_file, config.prompt.user_suffix_file]
        if config.prompt.mode == "default"
        else [config.prompt.prompt_file, config.prompt.system_prompt_file]
    )
    validate_prompt_assets(config.prompt.mode, [root / name for name in names if name is not None])
    template = root / config.prompt.prompt_file if config.prompt.prompt_file else None
    instructions = (
        root / config.prompt.system_prompt_file if config.prompt.system_prompt_file else None
    )
    suffix = root / config.prompt.user_suffix_file if config.prompt.user_suffix_file else None
    return analyze_prompt_roles(
        config.prompt.mode, config.input.selected_fields, template, instructions, suffix,
        schema_block=config.schema_config.schema_file
        if config.schema_config.schema_mode == "schema-in-prompt" else None,
    )


def load_recipe_schema(project_root: Path, config: RecipeConfig) -> dict[str, Any] | None:
    """Load and validate the recipe's saved schema; None for a text recipe."""
    if not (config.schema_config.structured_output and config.schema_config.schema_file):
        return None
    root = ProjectPaths.for_root(project_root).recipe_root(config.recipe.name)
    return load_and_validate_schema(root / config.schema_config.schema_file)


def validate_recipe_for_run(
    project_root: Path, config: RecipeConfig, *, headers: list[str], remedy: str
) -> None:
    """Check a saved recipe against the project's data before a preview or a request.

    Credential-free, and shared by every planner that starts from a saved recipe: a recipe
    can stop fitting its project after it was saved, through a hand edit or an upgrade.
    It reads no row cell, so a malformed cell stays that row's own failure.
    """

    schema = load_recipe_schema(project_root, config)
    validate_configuration(
        config.generation,
        structured_output=config.schema_config.structured_output,
        schema_mode=config.schema_config.schema_mode,
    )
    validate_recipe_provider_options(
        generation=config.generation,
        structured_output=config.schema_config.structured_output,
        schema_mode=config.schema_config.schema_mode,
        provider_options_field=config.input.provider_options_field,
        headers=headers,
        remedy=remedy,
    )
    _check_recipe_columns(project_root, config, headers=headers, remedy=remedy)
    check_answer_columns(
        answer_columns(schema),
        load_project_config(project_root).export,
        headers=headers,
        project=project_root.name,
    )


def _check_recipe_columns(
    project_root: Path, config: RecipeConfig, *, headers: list[str], remedy: str
) -> None:
    """Every column a request reads must still be in the project's data."""

    used = [*recipe_prompt_fields(project_root, config), *config.input.attachment_path_fields]
    missing = [column for column in dict.fromkeys(used) if column not in headers]
    if missing:
        raise PromptValidationError(
            f"Recipe {config.recipe.name!r} reads {', '.join(map(repr, missing))}, which the "
            f"project's data does not have. Its columns are: {', '.join(headers) or '-'}. {remedy}"
        )


def check_answer_columns(
    answers: list[str], export: ProjectExportConfig, *, headers: list[str], project: str | None
) -> None:
    """Refuse a run whose export could not hold both a source column and an answer."""

    shared = sorted(
        set(export.source_columns or headers) & set(export.generated_columns or answers)
    )
    if shared:
        raise ValueError(
            f"The response and your data both have {', '.join(map(repr, shared))}, so the export "
            "could not hold both. Rename that property in the schema, or that column in your data."
            + (
                " To leave one side out of every export instead, save the columns to keep with "
                f"`{command('project', 'update', project, '--source-column', 'COLUMN')}`, with the "
                "option repeated for each one."
                if project is not None
                else ""  # A one-shot has no project yet to save them in.
            )
        )


def list_recipes(project_root: Path) -> list[str]:
    """List persisted recipe names in alphabetical order."""

    project_paths = ProjectPaths.for_root(project_root)
    if not project_paths.recipes_dir.exists():
        return []
    return sorted(path.name for path in project_paths.recipes_dir.iterdir() if path.is_dir())


def _resolve_attachment_path_fields(
    project_root: Path,
    recipe_name: str,
    request: RecipeUpsertRequest,
) -> list[str]:
    """Keep an existing recipe's attachment columns unless the caller names or clears them."""

    if request.attachment_path_fields is not _GENERATION_UNSET:
        return list(cast(list[str], request.attachment_path_fields))
    if ProjectPaths.for_root(project_root).recipe_config_file(recipe_name).exists():
        return list(load_recipe_config(project_root, recipe_name).input.attachment_path_fields)
    return []


def _resolve_provider_options_field(
    project_root: Path,
    recipe_name: str,
    request: RecipeUpsertRequest,
) -> str | None:
    """Keep an existing recipe's options column unless the caller names or clears it."""

    if request.provider_options_field is not _GENERATION_UNSET:
        return cast(str | None, request.provider_options_field)
    if ProjectPaths.for_root(project_root).recipe_config_file(recipe_name).exists():
        return load_recipe_config(project_root, recipe_name).input.provider_options_field
    return None


def create_or_update_recipe(project_root: Path, request: RecipeUpsertRequest) -> None:
    """Create a new recipe or replace an existing recipe in-place."""

    recipe_name = normalize_workspace_name(request.recipe_name, label="Recipe")
    ensure_authoring_api_format(request.api_format)
    project_config = load_project_config(project_root)
    attachment_path_fields = _resolve_attachment_path_fields(project_root, recipe_name, request)
    source_csv_path = (
        ProjectPaths.for_root(project_root).inputs_dir / project_config.project.source_file
    )
    project_paths = ProjectPaths.for_root(project_root)
    existing_created_at: str | None = None
    if project_paths.recipe_config_file(recipe_name).exists():
        existing_created_at = load_recipe_config(
            project_root,
            recipe_name,
        ).recipe.created_at
    generation_config = _resolve_generation_config(project_root, recipe_name, request)
    provider_options_field = _resolve_provider_options_field(project_root, recipe_name, request)
    recipe_config = admit_recipe_configuration(
        headers=read_csv_headers(source_csv_path), request=request, generation=generation_config,
        attachment_path_fields=attachment_path_fields,
        provider_options_field=provider_options_field, created_at=existing_created_at,
    )

    recipe_root = project_paths.recipe_root(recipe_name)
    validated_prompt_paths = list(
        validate_prompt_assets(request.prompt_mode, request.prompt_paths)
    )
    _copy_prompt_assets(recipe_root, request.prompt_mode, validated_prompt_paths)
    if request.structured_output and request.schema_path is not None:
        schema_target = recipe_root / "schema.json"
        if request.schema_path.resolve() != schema_target.resolve():
            copy2(request.schema_path, schema_target)
    _prune_recipe_assets(
        recipe_root,
        prompt_mode=request.prompt_mode,
        prompt_path_count=len(validated_prompt_paths),
        structured_output=request.structured_output,
    )
    atomic_write_yaml(
        project_paths.recipe_config_file(recipe_name),
        recipe_config.model_dump(mode="json", by_alias=True),
    )


def admit_recipe_configuration(
    *, headers: list[str], request: RecipeUpsertRequest, generation: RecipeGenerationConfig,
    attachment_path_fields: list[str], provider_options_field: str | None,
    created_at: str | None = None, provider_options_remedy: str = "",
) -> RecipeConfig:
    """Credential-free authoring admission shared by save and one-shot preview."""
    ensure_authoring_api_format(generation.api_format)
    if attachment_path_fields:
        validate_attachment_columns(headers, attachment_fields=attachment_path_fields)
    # The one authoring validator: every curated control is handled or refused for the
    # selected format, demoted keys carry their moved-to-extra_body remedy, and
    # meaningless combinations (strict_schema without structured output) fail here —
    # at save, not at the confirmation prompt of a run.
    validate_configuration(
        generation, structured_output=request.structured_output, schema_mode=request.schema_mode,
    )
    # Checked against the merged generation config, after both the new api_format and the
    # preserved/set/cleared options field are applied: a provider switch and a field change
    # in one update must never validate against the format the recipe is leaving.
    validate_recipe_provider_options(
        generation=generation,
        structured_output=request.structured_output,
        schema_mode=request.schema_mode,
        provider_options_field=provider_options_field,
        headers=headers,
        remedy=provider_options_remedy,
    )
    return _build_recipe_config(
        headers=headers,
        recipe_name=normalize_workspace_name(request.recipe_name, label="Recipe"),
        prompt_mode=request.prompt_mode,
        prompt_paths=request.prompt_paths,
        selected_fields=request.selected_fields,
        structured_output=request.structured_output,
        schema_path=request.schema_path,
        schema_mode=request.schema_mode,
        created_at=created_at or utc_now(),
        generation=generation,
        attachment_path_fields=attachment_path_fields,
        provider_options_field=provider_options_field,
    )


def duplicate_recipe(
    project_root: Path,
    *,
    source_recipe_name: str,
    target_recipe_name: str,
) -> None:
    """Duplicate one recipe under a new name."""

    project_paths = ProjectPaths.for_root(project_root)
    source_name = normalize_workspace_name(source_recipe_name, label="Recipe")
    target_name = normalize_workspace_name(target_recipe_name, label="Recipe")
    source_root = project_paths.recipe_root(source_name)
    target_root = project_paths.recipe_root(target_name)
    if not source_root.exists():
        raise ValueError(f"Source recipe {source_name!r} does not exist.")
    if target_root.exists():
        raise ValueError(
            f"A recipe named {target_name!r} already exists. Choose a different new name."
        )
    # Duplicate is authoring: the source must pass the current validator before any
    # file is copied, so a refused recipe never leaves a partial copy behind.
    source_config = load_recipe_config(project_root, source_name)
    validate_configuration(
        source_config.generation,
        structured_output=source_config.schema_config.structured_output,
        schema_mode=source_config.schema_config.schema_mode,
    )
    recipe_prompt_fields(project_root, source_config)
    copytree(source_root, target_root)
    duplicated = load_recipe_config(project_root, target_name)
    duplicated.recipe.name = target_name
    duplicated.recipe.created_at = utc_now()
    atomic_write_yaml(
        project_paths.recipe_config_file(target_name),
        duplicated.model_dump(mode="json", by_alias=True),
    )


def update_project_settings(
    project_root: Path,
    *,
    default_recipe: str | None | _NotSet = _UNSET,
    default_sample_set: str | None | _NotSet = _UNSET,
    recipe_field: str | None | _NotSet = _UNSET,
    source_columns: list[str] | _NotSet = _UNSET,
    generated_columns: list[str] | _NotSet = _UNSET,
    column_order: list[str] | _NotSet = _UNSET,
    display_names: dict[str, str] | _NotSet = _UNSET,
    console_level: str | _NotSet = _UNSET,
    file_level: str | _NotSet = _UNSET,
    file_path: str | _NotSet = _UNSET,
) -> ProjectConfig:
    """Update project defaults, export defaults, and logging defaults."""

    config = load_project_config(project_root)
    project_paths = ProjectPaths.for_root(project_root)
    if default_recipe is not _UNSET:
        if default_recipe is None:
            config.project.default_recipe = None
        else:
            default_recipe_name = normalize_workspace_name(str(default_recipe), label="Recipe")
            if not project_paths.recipe_config_file(default_recipe_name).exists():
                raise ValueError(f"Default recipe {default_recipe_name!r} does not exist.")
            config.project.default_recipe = default_recipe_name
    if default_sample_set is not _UNSET:
        if default_sample_set is None:
            config.project.default_sample_set = None
        else:
            default_sample_set_name = normalize_workspace_name(
                str(default_sample_set), label="Sample set"
            )
            if not project_paths.sample_set_file(default_sample_set_name).exists():
                raise ValueError(
                    f"Default sample set {default_sample_set_name!r} does not exist."
                )
            config.project.default_sample_set = default_sample_set_name
    if recipe_field is not _UNSET:
        if recipe_field is None:
            config.project.recipe_field = None
        else:
            recipe_column = str(recipe_field).strip()
            if not recipe_column:
                raise ValueError("Recipe column cannot be empty.")
            headers = read_csv_headers(
                project_paths.inputs_dir / config.project.source_file
            )
            if recipe_column not in headers:
                available = ", ".join(headers) if headers else "-"
                raise ValueError(
                    f"Recipe column {recipe_column!r} is missing from the source CSV. "
                    f"Available headers: {available}."
                )
            if config.project.default_recipe is None:
                raise ValueError(
                    "A recipe column needs a default recipe for blank cells to fall "
                    "back to."
                )
            config.project.recipe_field = recipe_column
    # Clearing the default while a recipe column is set would re-route every blank
    # cell through the latest-recipe fallback — reject it.
    if config.project.recipe_field is not None and config.project.default_recipe is None:
        raise ValueError(
            "Cannot clear the default recipe while a recipe column is set; blank "
            "cells in that column use the default. Clear the recipe column first."
        )
    if source_columns is not _UNSET:
        config.export.source_columns = _normalize_non_empty_values(
            source_columns, label="Source column"
        )
    if generated_columns is not _UNSET:
        config.export.generated_columns = _normalize_non_empty_values(
            generated_columns, label="Generated column"
        )
    if column_order is not _UNSET:
        config.export.column_order = _normalize_non_empty_values(
            column_order, label="Column order value"
        )
    if display_names is not _UNSET:
        for key, value in display_names.items():  # type: ignore[union-attr]
            if not key.strip() or not value.strip():
                raise ValueError("Display names need non-empty source keys and labels.")
        config.export.display_names = display_names  # type: ignore[assignment]
    if console_level is not _UNSET:
        config.logging.console_level = _validate_log_level(console_level, label="Console level")
    if file_level is not _UNSET:
        config.logging.file_level = _validate_log_level(file_level, label="File level")
    if file_path is not _UNSET:
        config.logging.file_path = _validate_run_log_path(str(file_path))

    atomic_write_yaml(project_paths.project_file, config.model_dump(mode="json"))
    return config


def _normalize_non_empty_values(values: list[str], *, label: str) -> list[str]:
    normalized = [value.strip() for value in values]
    if any(not value for value in normalized):
        raise ValueError(f"{label} cannot be empty.")
    return normalized


def _validate_log_level(value: str, *, label: str) -> str:
    normalized = value.strip().upper()
    allowed = {"DEBUG", "INFO", "WARNING", "ERROR"}
    if normalized not in allowed:
        raise ValueError(f"{label} must be one of DEBUG, INFO, WARNING, or ERROR.")
    return normalized


def _validate_run_log_path(value: str) -> str:
    normalized = value.strip()
    if not normalized:
        raise ValueError("Run log path is required.")
    path = Path(normalized)
    if path.is_absolute() or "\\" in normalized or any(part == ".." for part in path.parts):
        raise ValueError("Run log path must be a relative path inside the run workspace.")
    return path.as_posix()


def resolve_recipe_selection(
    project_root: Path,
    *,
    requested_recipe_name: str | None,
) -> tuple[str, str]:
    """Resolve the recipe a command should use when flags omit it."""

    if requested_recipe_name is not None:
        normalized_requested_recipe = normalize_workspace_name(
            requested_recipe_name,
            label="Recipe",
        )
        if not ProjectPaths.for_root(project_root).recipe_config_file(
            normalized_requested_recipe
        ).exists():
            raise ValueError(f"Recipe {normalized_requested_recipe!r} does not exist.")
        return (
            normalized_requested_recipe,
            f"Using requested recipe '{normalized_requested_recipe}'.",
        )

    config = load_project_config(project_root)
    if config.project.default_recipe is not None:
        default_recipe = normalize_workspace_name(
            config.project.default_recipe,
            label="Recipe",
        )
        if not ProjectPaths.for_root(project_root).recipe_config_file(default_recipe).exists():
            raise ValueError(f"Default recipe {default_recipe!r} does not exist.")
        return (
            default_recipe,
            f"Using project default recipe '{default_recipe}'.",
        )

    recipe_names = list_recipes(project_root)
    if not recipe_names:
        raise ValueError("No recipes exist yet.")
    recipes = [load_recipe_config(project_root, name) for name in recipe_names]
    latest_name = max(
        recipes,
        key=lambda recipe: recipe.recipe.created_at or "",
    ).recipe.name
    return (
        latest_name,
        f"No default recipe set; using latest recipe '{latest_name}'.",
    )


def resolve_sample_set_selection(
    project_root: Path,
    *,
    requested_sample_set_name: str | None,
) -> tuple[str, str]:
    """Resolve the sample set a command should use when flags omit it."""

    if requested_sample_set_name is not None:
        normalized_requested_sample_set = normalize_workspace_name(
            requested_sample_set_name,
            label="Sample set",
        )
        return (
            normalized_requested_sample_set,
            f"Using requested sample set '{normalized_requested_sample_set}'.",
        )

    config = load_project_config(project_root)
    if config.project.default_sample_set is not None:
        default_sample_set = normalize_workspace_name(
            config.project.default_sample_set,
            label="Sample set",
        )
        if not ProjectPaths.for_root(project_root).sample_set_file(default_sample_set).exists():
            raise ValueError(f"Default sample set {default_sample_set!r} does not exist.")
        return (
            default_sample_set,
            f"Using project default sample set '{default_sample_set}'.",
        )

    from genmaster.project.sample_sets import list_sample_sets

    sample_sets = list_sample_sets(project_root)
    if len(sample_sets) == 1:
        only_sample_set = sample_sets[0]
        return only_sample_set, f"Using the only sample set '{only_sample_set}'."
    if not sample_sets:
        raise ValueError("No sample sets exist yet.")
    raise ValueError("Multiple sample sets exist; choose one explicitly.")


_WORKSPACE_GITIGNORE = """\
# Written by GenMaster when this workspace was created. These paths hold the
# provider key, copies of your data and the responses you paid for; keep them out
# of version control. Recipes and project settings stay shareable.
projects/*/.env
projects/*/inputs/
projects/*/runs/
projects/*/compare/
plans/
"""


def ensure_workspace_gitignore(project_root: Path) -> None:
    """Write the workspace's .gitignore once; never replace one that exists."""

    if project_root.parent.name != "projects":
        return
    path = project_root.parent.parent / ".gitignore"
    if not path.exists():
        path.write_text(_WORKSPACE_GITIGNORE, encoding="utf-8")


def _create_project_directories(project_paths: ProjectPaths) -> None:
    for path in (
        project_paths.root,
        project_paths.inputs_dir,
        project_paths.sample_sets_dir,
        project_paths.recipes_dir,
        project_paths.runs_dir,
        project_paths.compare_dir,
    ):
        path.mkdir(parents=True, exist_ok=True)


def _build_prompt_config(prompt_mode: PromptMode, prompt_paths: list[Path]) -> RecipePromptConfig:
    if prompt_mode == "default":
        return RecipePromptConfig(
            mode="default",
            system_prompt_file="system_prompt.txt",
            user_suffix_file="user_suffix.txt" if len(prompt_paths) > 1 else None,
            prompt_file=None,
        )
    return RecipePromptConfig(
        mode="customized",
        system_prompt_file="system_prompt.txt" if len(prompt_paths) > 1 else None,
        user_suffix_file=None,
        prompt_file="prompt.txt",
    )


def _copy_prompt_assets(
    recipe_root: Path,
    prompt_mode: PromptMode,
    prompt_paths: list[Path],
) -> None:
    recipe_root.mkdir(parents=True, exist_ok=True)
    if prompt_mode == "default":
        system_prompt_target = recipe_root / "system_prompt.txt"
        if prompt_paths[0].resolve() != system_prompt_target.resolve():
            copy2(prompt_paths[0], system_prompt_target)
        if len(prompt_paths) > 1:
            user_suffix_target = recipe_root / "user_suffix.txt"
            if prompt_paths[1].resolve() != user_suffix_target.resolve():
                copy2(prompt_paths[1], user_suffix_target)
        return

    prompt_target = recipe_root / "prompt.txt"
    if prompt_paths[0].resolve() != prompt_target.resolve():
        copy2(prompt_paths[0], prompt_target)
    if len(prompt_paths) > 1:
        instructions_target = recipe_root / "system_prompt.txt"
        if prompt_paths[1].resolve() != instructions_target.resolve():
            copy2(prompt_paths[1], instructions_target)


def _prune_recipe_assets(
    recipe_root: Path,
    *,
    prompt_mode: PromptMode,
    prompt_path_count: int,
    structured_output: bool,
) -> None:
    managed_files = {
        "system_prompt.txt",
        "user_suffix.txt",
        "prompt.txt",
        "schema.json",
    }
    expected_files: set[str] = set()
    if prompt_mode == "default":
        expected_files.add("system_prompt.txt")
        if prompt_path_count > 1:
            expected_files.add("user_suffix.txt")
    else:
        expected_files.add("prompt.txt")
        if prompt_path_count > 1:
            expected_files.add("system_prompt.txt")
    if structured_output:
        expected_files.add("schema.json")

    for file_name in managed_files - expected_files:
        (recipe_root / file_name).unlink(missing_ok=True)


def _build_recipe_config(
    *,
    headers: list[str],
    recipe_name: str,
    prompt_mode: PromptMode,
    prompt_paths: list[Path],
    selected_fields: list[str],
    structured_output: bool,
    schema_path: Path | None,
    schema_mode: SchemaMode,
    created_at: str,
    generation: RecipeGenerationConfig,
    attachment_path_fields: list[str] | None = None,
    provider_options_field: str | None = None,
) -> RecipeConfig:
    validated_fields = validate_selected_fields(headers, selected_fields)
    validated_prompt_paths = list(validate_prompt_assets(prompt_mode, prompt_paths))

    schema_file_name: str | None = None
    if prompt_mode == "customized":
        for path in validated_prompt_paths:
            validate_customized_prompt(path.read_text(encoding="utf-8"), validated_fields)

    if structured_output:
        if schema_path is None:
            raise SchemaFileError("Structured output requires a schema file.")
        load_and_validate_schema(schema_path)
        schema_file_name = "schema.json"

    return RecipeConfig(
        recipe=RecipeSection(name=recipe_name, created_at=created_at),
        input=RecipeInputConfig(
            selected_fields=validated_fields,
            attachment_path_fields=attachment_path_fields or [],
            provider_options_field=provider_options_field,
        ),
        prompt=_build_prompt_config(prompt_mode, validated_prompt_paths),
        schema=RecipeSchemaConfig(
            structured_output=structured_output,
            schema_file=schema_file_name,
            schema_mode=schema_mode,
        ),
        generation=generation,
    )


def _resolve_generation_config(
    project_root: Path,
    recipe_name: str,
    request: RecipeUpsertRequest,
) -> RecipeGenerationConfig:
    project_paths = ProjectPaths.for_root(project_root)
    previous = None
    if project_paths.recipe_config_file(recipe_name).exists():
        previous = load_recipe_config(project_root, recipe_name).generation
        current = previous.model_copy(deep=True)
    else:
        current = RecipeGenerationConfig()

    if request.api_format is not _GENERATION_UNSET:
        current.api_format = cast(ApiFormat, request.api_format)
    current.model = resolve_authoring_model(
        current.api_format,
        request.model if request.model is not _GENERATION_UNSET else None,
        previous=previous,
    )
    if previous is not None and current.api_format != previous.api_format:
        remedies = []
        if previous.base_url is not None and request.base_url is _GENERATION_UNSET:
            remedies.append("--base-url VALUE or --clear-base-url")
        if previous.api_key_env is not None and request.api_key_env is _GENERATION_UNSET:
            remedies.append("--api-key-env VALUE")
        if remedies:
            raise ValueError(
                "Changing API format requires an explicit choice for saved routing overrides: "
                + "; ".join(remedies)
                + ". Repeat a saved value to keep it or supply a replacement; a recipe "
                "always names a key variable, so only the endpoint override can be cleared."
            )
    if request.base_url is not _GENERATION_UNSET:
        current.base_url = cast(str | None, request.base_url)
    if request.api_key_env is not _GENERATION_UNSET:
        current.api_key_env = cast(str | None, request.api_key_env)
    if request.max_output_tokens is not _GENERATION_UNSET:
        current.max_output_tokens = cast(int | None, request.max_output_tokens)
    if request.thinking_level is not _GENERATION_UNSET:
        current.thinking_level = cast(str | None, request.thinking_level)
    if request.media_resolution is not _GENERATION_UNSET:
        current.media_resolution = cast(str | None, request.media_resolution)
    if request.concurrency is not _GENERATION_UNSET:
        current.concurrency = int(cast(int, request.concurrency))
    if request.retry_count is not _GENERATION_UNSET:
        current.retry_count = int(cast(int, request.retry_count))
    if request.timeout_seconds is not _GENERATION_UNSET:
        current.timeout_seconds = int(cast(int, request.timeout_seconds))
    if request.strict_schema is not _GENERATION_UNSET:
        current.strict_schema = cast(bool, request.strict_schema)
    if request.extra_body is not _GENERATION_UNSET:
        current.extra_body = cast(dict[str, Any], request.extra_body)
    return RecipeGenerationConfig.model_validate(
        current.model_dump(mode="python", warnings=False)
    )
