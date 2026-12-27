"""Provider connector registry and the per-format parameter contract lookup.

FORMATS maps each api_format to its declared contract (providers/contract.py holds the
declaration types). validate_configuration is the single pure, credential-free
validator that every authoring and planning entry point routes through; execution-only
credential resolution stays in providers/preflight.py. Dispatch-time validation for a
frozen run is the persisted contract gate (runs/service.py) plus the frozen extras
check (runs/execute.py) — there is no per-version validation cordon.
"""

from __future__ import annotations

from pathlib import Path

from genmaster.errors import GenerationConfigError, MissingApiKeyError
from genmaster.project.models import RecipeGenerationConfig, validate_schema_mode
from genmaster.providers import gemini, openai, openai_compatible
from genmaster.providers.contract import (
    CURATED_CONTROL_FIELDS,
    FormatContract,
    validate_endpoint_rules,
)
from genmaster.providers.extra_body import validate_extra_body
from genmaster.providers.keys import (
    configured_api_key_env,
    needs_api_key,
    resolve_provider_api_key,
)
from genmaster.providers.models import PreparedRequest, ProviderConnector, ProviderRequest
from genmaster.types import SchemaMode

FORMATS: dict[str, FormatContract] = {
    "gemini": gemini.CONTRACT,
    "openai-responses": openai.CONTRACT,
    "openai-chat": openai_compatible.CONTRACT,
}

RETIRED_API_FORMATS = {
    "openai": "openai-responses",
    "openai-compatible": "openai-chat",
}


def retired_api_format_message(value: object) -> str | None:
    replacement = RETIRED_API_FORMATS.get(value) if isinstance(value, str) else None
    if replacement is None:
        return None
    return (
        f"api_format {value!r} was renamed to {replacement!r}. Set "
        f"generation.api_format: {replacement} in recipe.yaml, or pass "
        f"--api-format {replacement}; then preview again with --dry-run."
    )


def ensure_authoring_api_format(value: object) -> None:
    message = retired_api_format_message(value)
    if message is not None:
        raise GenerationConfigError(message)


def resolve_generation_endpoint(
    generation: RecipeGenerationConfig,
) -> RecipeGenerationConfig:
    """Resolve an omitted endpoint in a planned/frozen copy, not the authored recipe."""

    contract = FORMATS.get(generation.api_format)
    if generation.base_url or contract is None or contract.default_base_url is None:
        return generation
    return generation.model_copy(
        deep=True, update={"base_url": contract.default_base_url}
    )


def check_endpoint(generation: RecipeGenerationConfig) -> None:
    """Refuse an address a frozen run may not send to any more."""

    contract = FORMATS.get(generation.api_format)
    if contract is not None:
        validate_endpoint_rules(generation, contract)


def validate_configuration(
    generation: RecipeGenerationConfig,
    *,
    structured_output: bool,
    schema_mode: SchemaMode,
) -> None:
    """Refuse a generation configuration the selected format cannot honor.

    Pure and credential-free: no environment reads, no provider client. Every
    recipe-authoring and planning entry point routes through this one function, so
    save, dry run, and execution planning agree on what is a valid configuration.
    """

    validate_schema_mode(structured_output, schema_mode, generation.strict_schema)
    contract = FORMATS.get(generation.api_format)
    if contract is None:
        raise GenerationConfigError(f"Unsupported api_format: {generation.api_format}")

    for field in CURATED_CONTROL_FIELDS:
        disposition = contract.dispositions[field]
        if disposition.handled:
            continue
        is_set = generation.strict_schema if field == "strict_schema" else (
            getattr(generation, field) is not None
        )
        if is_set:
            raise GenerationConfigError(
                f"generation.{field} is refused for api_format {generation.api_format!r}: "
                f"{disposition.remedy}"
            )

    if generation.strict_schema and not structured_output:
        raise GenerationConfigError(
            "generation.strict_schema requires structured output: it only means anything "
            "on a structured-output request. Enable structured output with a schema file, "
            "or clear strict_schema."
        )

    validate_endpoint_rules(generation, contract)
    validate_extra_body(generation, structured_output=structured_output, schema_mode=schema_mode)

    if needs_api_key(generation) and not (generation.api_key_env or "").strip():
        raise GenerationConfigError(
            "generation.api_key_env is required: the recipe must name the environment "
            "variable that holds the provider key, so a key meant for one service is "
            "never sent to another through an ambient default. Name it with "
            "--api-key-env (for example --api-key-env OPENAI_API_KEY for "
            "api.openai.com). A recipe frozen without it keeps that frozen state; "
            "update the recipe and create a new run."
        )


def prepare_request(
    request: ProviderRequest,
    generation: RecipeGenerationConfig,
) -> PreparedRequest:
    """Prepare one row's effective native parameters for its format, once.

    Pure and credential-free. The returned object is the single source for the
    attempt evidence and for dispatch: both read it rather than re-deriving values.
    """

    contract = FORMATS.get(generation.api_format)
    if contract is None:
        raise GenerationConfigError(f"Unsupported api_format: {generation.api_format}")
    return contract.prepare_request(request, generation)


def prepare_batch_request(
    request: ProviderRequest,
    generation: RecipeGenerationConfig,
) -> PreparedRequest:
    """Prepare one row's parameters in the format's batch wire shape.

    Only formats with a batch builder supply one; batch runs are Gemini-only.
    """

    contract = FORMATS.get(generation.api_format)
    if contract is None or contract.prepare_batch_request is None:
        raise GenerationConfigError(
            f"The {generation.api_format} API format has no batch request preparation; "
            "batch runs are gemini-only."
        )
    return contract.prepare_batch_request(request, generation)


def build_provider_connector(
    generation: RecipeGenerationConfig,
    *,
    env_path: Path | None,
    explicit_api_key: str | None = None,
) -> ProviderConnector:
    """Build a provider connector for frozen generation settings."""

    api_format = generation.api_format
    if api_format not in FORMATS:
        raise ValueError(f"Unsupported api_format: {api_format}")

    api_key = resolve_provider_api_key(
        generation,
        env_path=env_path,
        explicit_api_key=explicit_api_key,
    )
    if api_key is None and needs_api_key(generation):
        raise MissingApiKeyError(
            operation="start a run",
            env_path=env_path,
            api_format=generation.api_format,
            env_var=configured_api_key_env(generation) or "",
        )

    if generation.api_format == "gemini":
        return gemini.GeminiConnector(generation=generation, api_key=api_key, env_path=env_path)

    if generation.api_format == "openai-responses":
        return openai.OpenAIConnector(generation=generation, api_key=api_key)

    if generation.api_format == "openai-chat":
        return openai_compatible.OpenAICompatibleConnector(generation=generation, api_key=api_key)

    raise ValueError(f"Unsupported api_format: {generation.api_format}")
