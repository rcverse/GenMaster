"""extra_body pass-through validation (contract v2).

Resolved extras split into recognized native parameters (consumed into real SDK
keyword arguments, with GenMaster's curated children composed in) and residual
unknowns (forwarded through the SDK's body-merge route). The per-format rule tables
and split functions live in the format modules (``providers/gemini.py``,
``providers/openai.py``, ``providers/openai_compatible.py``); this module is the
validation entry point every authoring and row-merge path routes through, plus the
shared checks all splits use. Running the split *is* the validation, so authoring,
row-cell merging, and preparation cannot disagree.

Gemini normal runs accept extras through this seam; Gemini batch refuses them.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from genmaster.errors import GenerationConfigError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.types import ApiFormat, SchemaMode


def validate_extra_body(
    generation: RecipeGenerationConfig, *, structured_output: bool,
    schema_mode: SchemaMode,
) -> None:
    """Validate a generation config's extras against the v2 ownership rules."""

    validate_extra_body_for_format(
        generation.api_format,
        generation.extra_body,
        thinking_set=generation.thinking_level is not None,
        budget_set=generation.max_output_tokens is not None,
        structured_output=structured_output,
        schema_mode=schema_mode,
    )


def validate_extra_body_for_format(
    api_format: ApiFormat,
    extras: Mapping[str, Any] | None,
    *,
    thinking_set: bool,
    budget_set: bool,
    structured_output: bool,
    schema_mode: SchemaMode,
) -> None:
    """Validate provider extras for one api_format against the v2 ownership rules.

    The curated state decides the conditional rules: an extras effort or budget
    collides only when the corresponding curated control is set, and format selection
    through extras is owned whenever structured output is on. Only top-level keys and
    recognized native containers are inspected; an unknown nested vendor object stays
    opaque (no recursive word-search) — the endpoint is the authority on its contents.
    """

    if not extras:
        return
    _split_for(api_format)(
        extras,
        thinking_set=thinking_set,
        budget_set=budget_set,
        structured_output=structured_output,
        schema_mode=schema_mode,
    )


def _split_for(api_format: ApiFormat):
    # Imported lazily: the format modules import the shared checks below, so a
    # module-level import here would be a cycle.
    if api_format == "gemini":
        from genmaster.providers.gemini import split_gemini_extras

        return split_gemini_extras
    if api_format == "openai-responses":
        from genmaster.providers.openai import split_responses_extras

        return split_responses_extras
    if api_format == "openai-chat":
        from genmaster.providers.openai_compatible import split_chat_extras

        return split_chat_extras
    raise GenerationConfigError(f"Unsupported api_format: {api_format}")


# --- shared checks all format splits build on ---------------------------------------

SDK_REQUEST_OPTION_KEYS = ("extra_headers", "extra_query", "extra_body", "timeout")


def reject_sdk_request_options(api_format: str, extras: Mapping[str, Any]) -> None:
    """Refuse SDK transport options, which are not provider body fields."""

    collisions = sorted(key for key in SDK_REQUEST_OPTION_KEYS if key in extras)
    if collisions:
        raise GenerationConfigError(
            f"extra_body keys are SDK request options on the {api_format} format: "
            f"{', '.join(collisions)}. GenMaster has no header, query or timeout "
            "route. Remove them from generation.extra_body."
        )


def reject_owned_collisions(
    api_format: str, extras: Mapping[str, Any], owned: Sequence[str]
) -> None:
    """Refuse extras keys GenMaster owns outright (identity, content, store policy)."""

    collisions = sorted(key for key in extras if key in owned)
    if collisions:
        raise GenerationConfigError(
            f"extra_body keys colliding with parameters the {api_format} "
            f"adapter sets: {', '.join(collisions)}. extra_body overrides those "
            "parameters, so the run would not record what was really sent. "
            "Remove the colliding keys."
        )


def check_response_mode_rules(
    api_format: str,
    extras: Mapping[str, Any],
    *,
    rejected: Sequence[str],
    false_only: Sequence[str],
    one_only: Sequence[str],
) -> None:
    """Refuse response modes this synchronous text path cannot consume."""

    unsupported: list[str] = []
    not_accepted = [key for key in rejected if key in extras]
    if not_accepted:
        unsupported.append(f"{', '.join(not_accepted)} (not accepted by this adapter)")
    unsupported += [
        f"{key}={extras[key]!r} (only false is supported)"
        for key in false_only
        if key in extras and extras[key] is not False
    ]
    unsupported += [
        f"{key}={extras[key]!r} (only the integer 1 is supported)"
        for key in one_only
        if key in extras and not (type(extras[key]) is int and extras[key] == 1)
    ]
    if unsupported:
        raise GenerationConfigError(
            f"extra_body requests response modes the {api_format} adapter cannot "
            f"consume: {'; '.join(unsupported)}. GenMaster issues one synchronous "
            "request per row and reads one text result, so streamed, asynchronous, "
            "multi-choice, tool-calling and non-text responses are outside its contract. "
            "Fix generation.extra_body and create a new run if a run already froze these "
            "extra settings."
        )


def require_object_container(key: str, value: Any) -> dict[str, Any]:
    """A recognized native container must be an object; a scalar or null is a shape
    error, never a silent replace. The message names the field, never the value."""

    if isinstance(value, dict):
        return value
    raise GenerationConfigError(
        f"extra_body key {key!r} must be a JSON object: it is a recognized native "
        "container GenMaster checks and composes request fields into, so a scalar or "
        "null cannot pass through silently. Set it to an object, or remove the key."
    )


def check_cache_options(options: Mapping[str, Any]) -> None:
    """Refuse the cache modes the frozen independent-row contract cannot honor."""

    if options.get("prewarm"):
        raise GenerationConfigError(
            "extra_body sets prompt_cache_options.prewarm: a prewarm prepares the "
            "cache without generating a response, and GenMaster sends one request per "
            "row and reads one response. Remove prewarm."
        )
    if "comparison_response_id" in options:
        raise GenerationConfigError(
            "extra_body sets prompt_cache_options.comparison_response_id, a reference "
            "to another response's cache. Every GenMaster row is an independent "
            "request with no external state. Remove comparison_response_id."
        )


def effort_collision_error(api_format: str, extras_spelling: str) -> GenerationConfigError:
    """One owner per thinking decision: extras effort and curated thinking never mix,
    even with equal values."""

    return GenerationConfigError(
        f"extra_body sets {extras_spelling} while the recipe sets "
        f"generation.thinking_level — GenMaster composes thinking_level into "
        f"{extras_spelling}, so the request would carry two effort decisions (refused "
        f"even when they are equal). Clear generation.thinking_level to drive effort "
        f"from extra settings, or remove {extras_spelling} from them."
    )


def format_owned_error(api_format: str, field: str) -> GenerationConfigError:
    return GenerationConfigError(
        f"extra_body sets {field}, but this recipe has structured output "
        f"on: the frozen schema owns {field} on the {api_format} format. "
        "Remove it from the extra settings — the recipe's schema is the only schema route."
    )


def schema_through_extras_error(container: str) -> GenerationConfigError:
    return GenerationConfigError(
        f"extra_body sets {container} with a json_schema format: a schema through "
        "extra settings would bypass GenMaster's frozen schema, local validation, and request "
        "evidence. Use the recipe's structured-output schema setting instead."
    )


def undocumented_format_mode_error(container: str) -> GenerationConfigError:
    return GenerationConfigError(
        f"extra_body sets {container} with an unsupported format mode: with "
        "structured output off, only the documented text and json_object modes may be "
        "selected through extra settings. Fix the format, or remove it."
    )
