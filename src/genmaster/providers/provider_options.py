"""Per-row provider extras: configuration checks, cell parsing, and the merge rule.

A recipe may name one CSV column (`input.provider_options_field`) whose nonblank cells
hold a JSON object. Each job merges its own cell over the frozen recipe's
`generation.extra_body` at the top level and validates the result, so the request an
adapter sends and the request an attempt records cannot disagree.

The options column is never prompt content. If the operator also wants its cell text in
the prompt, they select it as an ordinary field like any other.
"""

from __future__ import annotations

import copy
import json
import math
from collections.abc import Mapping, Sequence
from typing import Any

from genmaster.errors import GenerationConfigError, RowOptionsError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.extra_body import validate_extra_body_for_format
from genmaster.types import ApiFormat, SchemaMode

# The formats whose normal-run adapters accept extras through their SDK body-merge
# route. Gemini batch uses a different wire shape and remains excluded by the explicit
# batch guard below.
ROW_OPTIONS_API_FORMATS: frozenset[ApiFormat] = frozenset(
    {"gemini", "openai-responses", "openai-chat"}
)


def ensure_row_options_supported(
    api_format: ApiFormat,
    provider_options_field: str | None,
) -> None:
    """Reject a configured options column on a format with no extras surface."""

    if provider_options_field is None:
        return
    if api_format not in ROW_OPTIONS_API_FORMATS:
        supported = ", ".join(sorted(ROW_OPTIONS_API_FORMATS))
        raise GenerationConfigError(
            f"The {api_format} API format has no place for extra settings, so "
            f"input.provider_options_field {provider_options_field!r} cannot be used with "
            f"it. Clear that setting, or switch the recipe's api_format to {supported} "
            "and create a new run."
        )


def ensure_batch_provider_options_supported(
    *,
    provider_options_field: str | None,
    remedy_command: str,
) -> None:
    """Reject per-row options for Gemini batch before client or upload work."""

    if provider_options_field is None:
        return
    raise GenerationConfigError(
        "Batch runs cannot carry extra settings per row: input.provider_options_field "
        f"{provider_options_field!r} is configured, and the gemini batch wire shape has "
        "no place for them. Clear that setting, or run synchronously instead: "
        f"`{remedy_command}`."
    )


def validate_recipe_provider_options(
    *,
    generation: RecipeGenerationConfig,
    structured_output: bool,
    schema_mode: SchemaMode,
    provider_options_field: str | None,
    headers: Sequence[str],
    remedy: str = "",
) -> None:
    """Check one recipe's options configuration against one set of source headers.

    Configuration errors, not row errors: they are knowable before any job runs, and a
    run that froze a bad one fails before the first dispatch. The recipe defaults are
    validated independently of any row override, because a row can hide a default key
    from one job but cannot make an invalid default valid.
    """

    ensure_row_options_supported(generation.api_format, provider_options_field)
    validate_extra_body_for_format(
        generation.api_format,
        generation.extra_body,
        thinking_set=generation.thinking_level is not None,
        budget_set=generation.max_output_tokens is not None,
        structured_output=structured_output,
        schema_mode=schema_mode,
    )
    if provider_options_field is None:
        return
    if provider_options_field not in headers:
        available = ", ".join(headers) if headers else "-"
        raise GenerationConfigError(
            _with_remedy(
                f"Extra settings column {provider_options_field!r} is missing from the "
                f"source CSV. Available headers: {available}. Add that column to the CSV, "
                "or clear input.provider_options_field in the recipe.",
                remedy,
            )
        )


def merge_row_provider_options(
    *,
    generation: RecipeGenerationConfig,
    structured_output: bool,
    schema_mode: SchemaMode,
    source_row_data: Mapping[str, str | None],
    provider_options_field: str | None,
) -> dict[str, Any]:
    """Resolve one job's effective extras from frozen recipe defaults and its own row.

    Parsing stays per job: one malformed cell fails its own row and leaves the rest of the
    run alone. The returned dictionary is a deep copy, so parallel workers share no
    mutable extras state with the frozen recipe or with each other, even in nested values.
    """

    effective: dict[str, Any] = copy.deepcopy(dict(generation.extra_body))
    if provider_options_field is None:
        return effective

    if provider_options_field not in source_row_data:
        raise RowOptionsError(
            f"Job row data has no {provider_options_field!r} cell, but the frozen recipe "
            "names it as input.provider_options_field. The frozen row and the frozen "
            "recipe disagree, so this job cannot be prepared. Create a new run from a "
            "source CSV that has that column."
        )

    cell = source_row_data[provider_options_field]
    if cell is None or not cell.strip():
        # A blank cell means "no override on this row", not an error.
        return effective

    effective.update(_parse_options_cell(cell, column=provider_options_field))
    try:
        validate_extra_body_for_format(
            generation.api_format,
            effective,
            thinking_set=generation.thinking_level is not None,
            budget_set=generation.max_output_tokens is not None,
            structured_output=structured_output,
            schema_mode=schema_mode,
        )
    except GenerationConfigError as error:
        raise RowOptionsError(
            f"Extra settings column {provider_options_field!r} merged over the recipe's "
            f"generation.extra_body produced extra settings the {generation.api_format} adapter "
            f"cannot send: {error} The row cell and the recipe defaults are merged before "
            "validation, so the offending key can come from either one. Correct the CSV "
            "cell or the recipe defaults and create a new run."
        ) from error
    return effective


def _parse_options_cell(cell: str, *, column: str) -> dict[str, Any]:
    try:
        parsed = json.loads(cell, parse_constant=_reject_non_finite_token)
    except json.JSONDecodeError as error:
        raise RowOptionsError(
            f"Extra settings column {column!r} must hold a JSON object. This row's cell "
            f"is not valid JSON ({error.msg} at line {error.lineno} column {error.colno}). "
            "Correct the source cell and create a new run: this run reads its frozen row, "
            "so it would fail the same way again."
        ) from error
    except ValueError as error:
        raise RowOptionsError(
            f"Extra settings column {column!r} must hold a JSON object with finite "
            f"numbers. {error} Correct the source cell and create a new run."
        ) from error

    # Runs before the object check, so a bare overflowing number is reported as a
    # non-finite number rather than as "holds a JSON number".
    _reject_non_finite_numbers(parsed, column=column)
    if not isinstance(parsed, dict):
        raise RowOptionsError(
            f"Extra settings column {column!r} must hold a JSON object, but this row's "
            f"cell holds a JSON {_json_value_kind(parsed)}. Wrap the value in an object, or "
            "leave the cell blank to use the recipe's generation.extra_body unchanged, and "
            "create a new run."
        )
    return parsed


def _reject_non_finite_numbers(value: Any, *, column: str) -> None:
    """Walk the parsed cell, because not every non-finite float is a literal token.

    ``parse_constant`` only sees ``NaN``/``Infinity``/``-Infinity``; a literal that
    overflows float64 (``1e999``) becomes ``inf`` without it, at any depth. The finite
    numbers of the documented JSON contract are the promise, so every parsed value is
    checked and the walk runs before the object check — a bare overflowing number gets the
    finite-number message rather than the not-an-object one.
    """

    if isinstance(value, float):
        if not math.isfinite(value):
            raise RowOptionsError(_non_finite_message(column))
        return
    if isinstance(value, dict):
        for item in value.values():
            _reject_non_finite_numbers(item, column=column)
        return
    if isinstance(value, list):
        for item in value:
            _reject_non_finite_numbers(item, column=column)


def _non_finite_message(column: str) -> str:
    return (
        f"Extra settings column {column!r} must hold a JSON object with finite numbers, "
        "but this row's cell contains a non-finite JSON number. Correct the source cell and "
        "create a new run."
    )


def _reject_non_finite_token(token: str) -> Any:
    """Refuse NaN/Infinity, which Python's permissive default parser would accept."""

    raise ValueError(f"{token} is a non-finite JSON number.")


def _json_value_kind(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, list):
        return "array"
    if isinstance(value, str):
        return "string"
    return "number"


def _with_remedy(message: str, remedy: str) -> str:
    return f"{message} {remedy}" if remedy else message
