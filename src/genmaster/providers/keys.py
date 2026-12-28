"""API key lookup for configured provider formats."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import dotenv_values

from genmaster.errors import GenerationConfigError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.contract import on_this_computer
from genmaster.types import ApiFormat


def suggested_api_key_env(api_format: ApiFormat | str) -> str:
    """Return the format's conventional key variable, for guided prompts to suggest.

    Authoring always requires the operator to confirm the name; nothing resolves a
    key from a variable the recipe does not carry.
    """

    if api_format == "gemini":
        return "GEMINI_API_KEY"
    if api_format in {"openai-responses", "openai-chat"}:
        return "OPENAI_API_KEY"
    raise ValueError(f"Unsupported api_format: {api_format}")


def needs_api_key(generation: RecipeGenerationConfig) -> bool:
    """Whether requests need a key: only an address on this computer does without one, and
    only when the recipe names none."""

    named = bool(generation.api_key_env and generation.api_key_env.strip())
    return named or not on_this_computer(generation.base_url)


def configured_api_key_env(generation: RecipeGenerationConfig) -> str | None:
    """The variable the recipe names for its key; None only where no key is needed."""

    if generation.api_key_env and generation.api_key_env.strip():
        return generation.api_key_env.strip()
    if not needs_api_key(generation):
        return None
    raise GenerationConfigError(
        "The recipe does not name an API-key environment variable (api_key_env). "
        "Name it with --api-key-env on recipe update; a run frozen without it "
        "cannot dispatch, so create a new run."
    )


def resolve_provider_api_key(
    generation: RecipeGenerationConfig,
    *,
    env_path: Path | None,
    explicit_api_key: str | None = None,
) -> str | None:
    """Resolve a provider API key from argument, project .env, or process env.

    A recipe that names no variable gets no key, whatever the shell holds.
    """

    if explicit_api_key is not None and explicit_api_key.strip():
        return explicit_api_key.strip()

    env_var = configured_api_key_env(generation)
    if env_var is None:
        return None
    if env_path is not None and env_path.exists():
        env_values = dotenv_values(env_path)
        env_key = env_values.get(env_var)
        if isinstance(env_key, str) and env_key.strip():
            return env_key.strip()

    process_key = os.getenv(env_var)
    if process_key is not None and process_key.strip():
        return process_key.strip()

    return None


def describe_api_key_source(
    generation: RecipeGenerationConfig,
    *,
    env_path: Path | None,
) -> tuple[str | None, str | None]:
    """Describe where the active API key comes from, without exposing it.

    Returns ``(source, fingerprint)`` where source is ``"project .env"``,
    ``"process environment"``, or ``None`` when no key is set, and fingerprint
    is the key's last 4 characters (never the full value).
    """

    env_var = configured_api_key_env(generation)
    if env_var is None:
        return None, None
    if env_path is not None and env_path.exists():
        env_key = dotenv_values(env_path).get(env_var)
        if isinstance(env_key, str) and env_key.strip():
            return "project .env", env_key.strip()[-4:]

    process_key = os.getenv(env_var)
    if process_key is not None and process_key.strip():
        return "process environment", process_key.strip()[-4:]

    return None, None
