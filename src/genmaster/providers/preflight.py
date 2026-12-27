"""Provider execution preflight: credential resolution only.

Configuration validity is the authoring/planning validator's job
(providers/registry.py::validate_configuration), checked before any run exists;
frozen runs are gated on their persisted parameter contract version at dispatch
(runs/service.py). What remains knowable only at execution time is whether the
credential exists.
"""

from __future__ import annotations

from pathlib import Path

from genmaster.errors import MissingApiKeyError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.keys import configured_api_key_env, resolve_provider_api_key


def ensure_generation_preflight(
    *,
    generation: RecipeGenerationConfig,
    env_path: Path | None,
    operation: str,
    project_name: str | None = None,
) -> None:
    """Fail early when the recipe names a credential that is missing."""

    env_var = configured_api_key_env(generation)
    if env_var is None:
        return
    if resolve_provider_api_key(generation, env_path=env_path) is None:
        raise MissingApiKeyError(
            operation=operation,
            env_path=env_path,
            api_format=generation.api_format,
            env_var=env_var,
            project_name=project_name,
        )
