"""Terminal-independent recipe use cases and views."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import Any, TypeVar, cast

from genmaster.app.errors import (
    INVALID_REQUEST,
    RECIPE_ALREADY_EXISTS,
    RECIPE_NOT_FOUND,
    AppError,
)
from genmaster.app.projects import _existing_workspace_project_root, show_project
from genmaster.csv_input import load_source_rows, read_csv_headers
from genmaster.project.models import DEFAULT_API_FORMAT, RecipeConfig
from genmaster.project.models import DEFAULT_MODEL as DEFAULT_MODEL
from genmaster.project.models import DEFAULT_TIMEOUT_SECONDS as DEFAULT_TIMEOUT_SECONDS
from genmaster.project.models import MAX_TIMEOUT_SECONDS as MAX_TIMEOUT_SECONDS
from genmaster.project.models import RecipeGenerationConfig as RecipeGenerationConfig
from genmaster.project.paths import ProjectPaths
from genmaster.project.service import (
    RecipeUpsertRequest,
    create_or_update_recipe,
    load_recipe_config,
)
from genmaster.project.service import duplicate_recipe as duplicate_saved_recipe
from genmaster.project.service import list_recipes as list_recipe_names
from genmaster.prompts import PromptRoles, analyze_prompt_roles, validate_prompt_assets
from genmaster.schema import load_and_validate_schema
from genmaster.types import ApiFormat, PromptMode, SchemaMode

T = TypeVar("T")


class _Unset(Enum):
    VALUE = auto()


UNSET = _Unset.VALUE


@dataclass(frozen=True)
class RecipeDefinition:
    """Recipe content and settings shared by ordinary and one-shot authoring."""
    prompt_mode: PromptMode
    prompt_paths: list[Path]
    selected_fields: list[str]
    attachment_path_fields: list[str]
    structured_output: bool = False
    schema_mode: SchemaMode = "schema-in-request"
    schema_path: Path | None = None
    api_format: ApiFormat = DEFAULT_API_FORMAT
    model: str | None = None
    base_url: str | None = None
    api_key_env: str | None = None
    max_output_tokens: int | None = None
    thinking_level: str | None = None
    media_resolution: str | None = None
    concurrency: int = 5
    retry_count: int = 3
    timeout_seconds: int = DEFAULT_TIMEOUT_SECONDS
    strict_schema: bool = False
    extra_body: dict[str, Any] = field(default_factory=dict)
    provider_options_field: str | None = None


@dataclass(frozen=True)
class CreateRecipeRequest:
    workspace_root: Path
    project_name: str
    recipe_name: str
    definition: RecipeDefinition


def recipe_upsert(definition: RecipeDefinition, recipe_name: str) -> RecipeUpsertRequest:
    return RecipeUpsertRequest(recipe_name=recipe_name, **asdict(definition))


def check_prompt_file(path: Path) -> None:
    """Refuse a prompt file that no recipe could take."""
    validate_prompt_assets("default", [path])


def check_schema_file(path: Path) -> None:
    """Refuse a schema file that no recipe could take."""
    load_and_validate_schema(path)


def admit_recipe(
    definition: RecipeDefinition, recipe_name: str, headers: list[str],
    *, provider_options_remedy: str = "",
) -> RecipeConfig:
    """Use the save owner's pure admission before a project exists."""
    from genmaster.project.models import resolve_authoring_model
    from genmaster.project.service import admit_recipe_configuration
    from genmaster.providers.registry import ensure_authoring_api_format

    ensure_authoring_api_format(definition.api_format)

    generation = RecipeGenerationConfig(**{
        name: getattr(definition, name)
        for name in RecipeGenerationConfig.model_fields
        if hasattr(definition, name) and name != "model"
    }, model=resolve_authoring_model(definition.api_format, definition.model))
    return admit_recipe_configuration(
        headers=headers, request=recipe_upsert(definition, recipe_name),
        generation=generation, attachment_path_fields=definition.attachment_path_fields,
        provider_options_field=definition.provider_options_field,
        provider_options_remedy=provider_options_remedy,
    )


@dataclass(frozen=True)
class UpdateRecipeRequest:
    """Recipe patch whose sentinel distinguishes unchanged from every clear value."""

    workspace_root: Path
    project_name: str
    recipe_name: str
    prompt_mode: PromptMode | _Unset = UNSET
    prompt_paths: list[Path] | _Unset = UNSET
    selected_fields: list[str] | _Unset = UNSET
    attachment_path_fields: list[str] | _Unset = UNSET
    schema_mode: SchemaMode | _Unset = UNSET
    structured_output: bool | _Unset = UNSET
    schema_path: Path | None | _Unset = UNSET
    api_format: ApiFormat | _Unset = UNSET
    model: str | _Unset = UNSET
    base_url: str | None | _Unset = UNSET
    api_key_env: str | None | _Unset = UNSET
    max_output_tokens: int | None | _Unset = UNSET
    thinking_level: str | None | _Unset = UNSET
    media_resolution: str | None | _Unset = UNSET
    concurrency: int | _Unset = UNSET
    retry_count: int | _Unset = UNSET
    timeout_seconds: int | _Unset = UNSET
    strict_schema: bool | _Unset = UNSET
    extra_body: dict[str, Any] | _Unset = UNSET
    provider_options_field: str | None | _Unset = UNSET

    prompt_instructions: Path | None | _Unset = UNSET
    prompt_user: Path | None | _Unset = UNSET


@dataclass(frozen=True)
class DuplicateRecipeRequest:
    workspace_root: Path
    project_name: str
    source_recipe_name: str
    target_recipe_name: str


@dataclass(frozen=True)
class RecipeSummary:
    recipe_name: str
    prompt_mode: PromptMode
    model: str
    structured_output: bool


@dataclass(frozen=True)
class RecipeView:
    project_name: str
    recipe_name: str
    recipe_root: Path
    config: RecipeConfig
    asset_files: list[str]


@dataclass(frozen=True)
class RecipeFormContext:
    project_name: str
    source_headers: list[str]
    preview_rows: list[dict[str, str]]
    recipe: RecipeView | None


def load_recipe_form_context(
    workspace_root: Path, project: str, recipe: str | None
) -> RecipeFormContext:
    """Load source facts and optional saved defaults for one guided form."""

    project_view = show_project(workspace_root, project)
    source_path = (
        project_view.project_root / "inputs" / project_view.config.project.source_file
    )
    return RecipeFormContext(
        project_name=project_view.project_name,
        source_headers=read_csv_headers(source_path),
        preview_rows=load_source_rows(source_path)[:4],
        recipe=(show_recipe(workspace_root, project, recipe) if recipe is not None else None),
    )


def handled_curated_controls(api_format: ApiFormat) -> frozenset[str]:
    """The curated generation controls a format handles; guided authoring offers
    only these, so a refused control can never be answered into existence."""

    from genmaster.providers.contract import CURATED_CONTROL_FIELDS
    from genmaster.providers.registry import FORMATS

    contract = FORMATS[api_format]
    return frozenset(
        field for field in CURATED_CONTROL_FIELDS if contract.dispositions[field].handled
    )


def suggested_control_values(api_format: ApiFormat, control: str) -> tuple[str, ...]:
    """The format's documented suggestions for one open-string curated control.

    Suggestions are authoring hints, not validation: thinking_level and
    media_resolution accept any non-empty string, and guided UI offers a custom
    entry beside these.
    """

    from genmaster.providers.registry import FORMATS

    contract = FORMATS[api_format]
    if control == "thinking_level":
        return contract.suggested_thinking_levels
    if control == "media_resolution":
        return contract.suggested_media_resolutions
    return ()


def format_allows_base_url(api_format: ApiFormat) -> bool:
    """Whether the format's endpoint rule permits a custom base URL."""

    from genmaster.providers.registry import FORMATS

    return FORMATS[api_format].allows_base_url


def on_this_computer(base_url: str | None) -> bool:
    """Whether the address is on this computer, so that a recipe needs no key for it."""

    from genmaster.providers.contract import on_this_computer as local

    return local(base_url)


def suggested_key_variable(api_format: ApiFormat) -> str:
    """The format's conventional key variable, offered as a guided prompt's suggestion."""

    from genmaster.providers.keys import suggested_api_key_env

    return suggested_api_key_env(api_format)


def create_recipe(request: CreateRecipeRequest) -> RecipeView:
    """Create a recipe, refusing to replace an existing name."""

    return _save_recipe(request, must_exist=False)


def list_recipes(workspace_root: Path, project: str) -> list[RecipeSummary]:
    """List compact views of every recipe in a project."""

    project_root = _existing_workspace_project_root(workspace_root, project)
    return [
        _summary(load_recipe_config(project_root, name))
        for name in list_recipe_names(project_root)
    ]


def show_recipe(workspace_root: Path, project: str, recipe: str) -> RecipeView:
    """Return the full saved config and asset names, never asset contents."""

    project_root = _existing_workspace_project_root(workspace_root, project)
    recipe_root = _recipe_root(project_root, recipe)
    recipe_file = recipe_root / "recipe.yaml"
    if not recipe_file.exists():
        _raise_recipe_not_found(project_root, project, recipe)
    config = load_recipe_config(project_root, recipe)
    return RecipeView(
        project_name=project,
        recipe_name=config.recipe.name,
        recipe_root=recipe_root,
        config=config,
        asset_files=sorted(
            path.name
            for path in recipe_root.iterdir()
            if path.is_file() and path.name != "recipe.yaml"
        ),
    )


def update_recipe(request: UpdateRecipeRequest) -> RecipeView:
    """Apply a recipe patch through the same canonical validation as creation."""

    return _save_recipe(preview_recipe_update(request), must_exist=True, routing_patch=request)


def preview_recipe_update(request: UpdateRecipeRequest) -> CreateRecipeRequest:
    """Merge an edit for guided review through the same owner used by saving."""
    current = show_recipe(
        request.workspace_root, request.project_name, request.recipe_name
    )
    config = current.config
    structured_output = _value(
        request.structured_output, config.schema_config.structured_output
    )
    prompt_mode = _value(request.prompt_mode, config.prompt.mode)
    role_patch = request.prompt_instructions is not UNSET or request.prompt_user is not UNSET
    changed_mode = prompt_mode != config.prompt.mode
    if role_patch and request.prompt_paths is not UNSET:
        raise AppError(INVALID_REQUEST, "Supply role files or prompt_paths, not both.")
    if role_patch or changed_mode and request.prompt_paths is UNSET:
        instructions = None
        user = None
        if not changed_mode:
            saved = _saved_prompt_paths(current)
            if prompt_mode == "default":
                instructions = saved[0]
                user = saved[1] if len(saved) > 1 else None
            else:
                user = saved[0]
                instructions = saved[1] if len(saved) > 1 else None
        instructions = _value(request.prompt_instructions, instructions)
        user = _value(request.prompt_user, user)
        prompt_paths = prompt_paths_for_roles(cast(PromptMode, prompt_mode), instructions, user)
    else:
        prompt_paths = _value(request.prompt_paths, _saved_prompt_paths(current))
    schema_path = _value(
        request.schema_path,
        current.recipe_root / config.schema_config.schema_file
        if config.schema_config.schema_file is not None
        else None,
    )
    generation = config.generation
    effective = CreateRecipeRequest(
        workspace_root=request.workspace_root,
        project_name=request.project_name,
        recipe_name=request.recipe_name,
        definition=RecipeDefinition(
            prompt_mode=cast(PromptMode, prompt_mode),
            prompt_paths=prompt_paths,
            selected_fields=_value(request.selected_fields, list(config.input.selected_fields)),
            attachment_path_fields=_value(
                request.attachment_path_fields,
                list(config.input.attachment_path_fields),
            ),
            structured_output=structured_output,
            schema_mode=_value(request.schema_mode, config.schema_config.schema_mode),
            schema_path=schema_path,
            api_format=_value(request.api_format, generation.api_format),
            model=_value(request.model, None),
            base_url=_value(request.base_url, generation.base_url),
            api_key_env=_value(request.api_key_env, generation.api_key_env),
            max_output_tokens=_value(request.max_output_tokens, generation.max_output_tokens),
            thinking_level=_value(request.thinking_level, generation.thinking_level),
            media_resolution=_value(request.media_resolution, generation.media_resolution),
            concurrency=_value(request.concurrency, generation.concurrency),
            retry_count=_value(request.retry_count, generation.retry_count),
            timeout_seconds=_value(request.timeout_seconds, generation.timeout_seconds),
            strict_schema=_value(request.strict_schema, generation.strict_schema),
            extra_body=_value(request.extra_body, dict(generation.extra_body)),
            provider_options_field=_value(
                request.provider_options_field, config.input.provider_options_field
            ),
        ),
    )
    return effective


def duplicate_recipe(request: DuplicateRecipeRequest) -> RecipeView:
    """Duplicate one saved recipe under a new name."""

    project_root = _existing_workspace_project_root(
        request.workspace_root, request.project_name
    )
    source_file = _recipe_file(
        project_root,
        request.source_recipe_name
    )
    target_file = _recipe_file(
        project_root,
        request.target_recipe_name
    )
    if not source_file.exists():
        _raise_recipe_not_found(
            project_root, request.project_name, request.source_recipe_name
        )
    if target_file.exists():
        raise AppError(
            RECIPE_ALREADY_EXISTS,
            f"Recipe {request.target_recipe_name!r} already exists in project "
            f"{request.project_name!r}.",
            details={
                "project": request.project_name,
                "recipe": request.target_recipe_name,
            },
        )
    try:
        duplicate_saved_recipe(
            project_root,
            source_recipe_name=request.source_recipe_name,
            target_recipe_name=request.target_recipe_name,
        )
    except ValueError as exc:
        raise AppError(INVALID_REQUEST, str(exc)) from exc
    return show_recipe(
        request.workspace_root, request.project_name, request.target_recipe_name
    )


def _save_recipe(
    request: CreateRecipeRequest, *, must_exist: bool,
    routing_patch: UpdateRecipeRequest | None = None,
) -> RecipeView:
    project_root = _existing_workspace_project_root(
        request.workspace_root, request.project_name
    )
    recipe_file = _recipe_file(project_root, request.recipe_name)
    exists = recipe_file.exists()
    if must_exist and not exists:
        _raise_recipe_not_found(project_root, request.project_name, request.recipe_name)
    if not must_exist and exists:
        raise AppError(
            RECIPE_ALREADY_EXISTS,
            f"Recipe {request.recipe_name!r} already exists in project "
            f"{request.project_name!r}.",
            details={"project": request.project_name, "recipe": request.recipe_name},
        )
    payload = recipe_upsert(request.definition, request.recipe_name)
    # Update omission remains distinct from explicit keep/replace/clear.
    if routing_patch is not None:
        from dataclasses import replace

        from genmaster.project.service import _GENERATION_UNSET

        payload = replace(payload, **{
            name: _GENERATION_UNSET for name in ("base_url", "api_key_env")
            if getattr(routing_patch, name) is UNSET
        })
    try:
        create_or_update_recipe(project_root, payload)
    except ValueError as exc:
        raise AppError(INVALID_REQUEST, str(exc)) from exc
    return show_recipe(request.workspace_root, request.project_name, request.recipe_name)


def _summary(config: RecipeConfig) -> RecipeSummary:
    return RecipeSummary(
        recipe_name=config.recipe.name,
        prompt_mode=config.prompt.mode,
        model=config.generation.model,
        structured_output=config.schema_config.structured_output,
    )


def _saved_prompt_paths(view: RecipeView) -> list[Path]:
    prompt = view.config.prompt
    names = (
        [prompt.system_prompt_file, prompt.user_suffix_file]
        if prompt.mode == "default"
        else [prompt.prompt_file, prompt.system_prompt_file]
    )
    return [view.recipe_root / name for name in names if name is not None]


def _recipe_root(project_root: Path, recipe: str) -> Path:
    try:
        return ProjectPaths.for_root(project_root).recipe_root(recipe)
    except ValueError as exc:
        raise AppError(INVALID_REQUEST, str(exc)) from exc


def _recipe_file(project_root: Path, recipe: str) -> Path:
    return _recipe_root(project_root, recipe) / "recipe.yaml"


def _raise_recipe_not_found(project_root: Path, project: str, recipe: str) -> None:
    candidates = list_recipe_names(project_root)
    raise AppError(
        RECIPE_NOT_FOUND,
        f"Recipe {recipe!r} does not exist in project {project!r}.",
        details={
            "project": project,
            "recipe": recipe,
            "candidates": candidates,
            "candidate_count": len(candidates),
        },
    )


def _value(value: T | _Unset, current: T) -> T:
    return current if value is UNSET else cast(T, value)


def prompt_paths_for_roles(
    mode: str, instructions: Path | None, user: Path | None,
) -> list[Path]:
    """Resolve explicit authored roles into the canonical asset path arrangement."""
    if mode == "default":
        if instructions is None:
            raise AppError(INVALID_REQUEST, "Default mode requires --prompt-instructions FILE.")
        return [instructions, user] if user is not None else [instructions]
    if mode == "customized":
        if user is None:
            raise AppError(INVALID_REQUEST, "Customized mode requires --prompt-user FILE.")
        return [user, instructions] if instructions is not None else [user]
    raise AppError(INVALID_REQUEST, f"Unsupported prompt mode: {mode}. Use default or customized.")


def recipe_request_prompt_roles(request: CreateRecipeRequest) -> PromptRoles:
    """Review the same explicit path roles the authoring use case admits."""
    return definition_prompt_roles(request.definition)


def definition_prompt_roles(request: RecipeDefinition) -> PromptRoles:
    paths = request.prompt_paths
    block = (request.schema_path.name
             if request.schema_mode == "schema-in-prompt" and request.schema_path else None)
    try:
        if request.prompt_mode == "customized":
            return analyze_prompt_roles(request.prompt_mode, request.selected_fields, paths[0],
                                        paths[1] if len(paths) > 1 else None, schema_block=block)
        return analyze_prompt_roles(request.prompt_mode, request.selected_fields,
                                    instruction_path=paths[0],
                                    user_suffix_path=paths[1] if len(paths) > 1 else None,
                                    schema_block=block)
    except (OSError, ValueError) as error:
        raise AppError(INVALID_REQUEST, str(error)) from error
