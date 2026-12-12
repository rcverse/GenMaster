"""Shared SDK request-options refusal: extra_headers, extra_query, extra_body, timeout.

GenMaster has no route that forwards SDK-level request options (headers, query
parameters, raw request bodies) or per-request timeouts: every request through
an adapter is one row's frozen prompt plus the curated generation parameters.
All three API formats must refuse these four top-level extras keys through the
shared split/validation path, whether they arrive as saved recipe defaults, as a
merged per-row options cell, or through the format-level validator directly.

The refusal is top-level only: an unknown nested vendor object stays opaque, so
a nested key that merely looks like one of the four must not trigger it.

These tests pin the shared rule across direct validation, saved recipe defaults
and merged row options.
"""

import json

import pytest

from genmaster.errors import GenerationConfigError, RowOptionsError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.extra_body import (
    validate_extra_body,
    validate_extra_body_for_format,
)
from genmaster.providers.provider_options import merge_row_provider_options
from genmaster.types import ApiFormat

_REFUSAL_SENTENCE = "GenMaster has no header, query or timeout route."

ALL_FORMATS = ["gemini", "openai-responses", "openai-chat"]

# Values that would each be forwarded as-is if the key were not refused.
_FORWARDABLE_VALUES = {
    "extra_headers": {"X-Test": "1"},
    "extra_query": {"trace": "abc"},
    "extra_body": {"custom_flag": True},
    "timeout": 30,
}


def _safe_defaults(api_format: ApiFormat) -> dict:
    if api_format == "gemini":
        return {"generation_config": {"temperature": 0.2}}
    return {"temperature": 0.2}


def _validate_extras(api_format: ApiFormat, extras: dict) -> None:
    validate_extra_body_for_format(
        api_format,
        extras,
        thinking_set=False,
        budget_set=False,
        structured_output=False,
        schema_mode="schema-in-request",
    )


def _assert_refusal(exc_info: pytest.ExceptionInfo, *, key: str) -> None:
    message = str(exc_info.value)
    assert key in message
    assert _REFUSAL_SENTENCE in message


# --- 1. format-level validator: every key, every format ------------------------


@pytest.mark.parametrize("api_format", ALL_FORMATS)
@pytest.mark.parametrize("key", list(_FORWARDABLE_VALUES))
def test_validate_extra_body_for_format_refuses_request_option_keys(
    api_format: ApiFormat, key: str
) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate_extras(api_format, {key: _FORWARDABLE_VALUES[key]})
    _assert_refusal(exc_info, key=key)


@pytest.mark.parametrize("api_format", ALL_FORMATS)
@pytest.mark.parametrize("key", list(_FORWARDABLE_VALUES))
def test_validate_extra_body_for_format_refuses_presence_even_when_null(
    api_format: ApiFormat, key: str
) -> None:
    """A null value must still be refused: presence, not value, is the trigger."""

    with pytest.raises(GenerationConfigError) as exc_info:
        _validate_extras(api_format, {key: None})
    _assert_refusal(exc_info, key=key)


# --- 2. saved recipe defaults: the validate_extra_body entry point -------------


@pytest.mark.parametrize("api_format", ALL_FORMATS)
def test_saved_defaults_refuse_extra_headers(api_format: ApiFormat) -> None:
    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        api_format=api_format,
        extra_body={"extra_headers": {"X-Test": "1"}},
    )
    with pytest.raises(GenerationConfigError) as exc_info:
        validate_extra_body(
            generation, structured_output=False, schema_mode="schema-in-request"
        )
    _assert_refusal(exc_info, key="extra_headers")


# --- 3. merged per-row options: the merge_row_provider_options entry point -----


@pytest.mark.parametrize("api_format", ALL_FORMATS)
@pytest.mark.parametrize("key", list(_FORWARDABLE_VALUES))
def test_merge_row_provider_options_refuses_request_option_keys(
    api_format: ApiFormat, key: str
) -> None:
    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        api_format=api_format,
        extra_body=_safe_defaults(api_format),
    )
    with pytest.raises(RowOptionsError) as exc_info:
        merge_row_provider_options(
            generation=generation,
            structured_output=False,
            schema_mode="schema-in-request",
            source_row_data={"options": json.dumps({key: _FORWARDABLE_VALUES[key]})},
            provider_options_field="options",
        )
    message = str(exc_info.value)
    assert "'options'" in message
    assert key in message
    assert _REFUSAL_SENTENCE in message


# --- 4. nested lookalikes stay opaque ------------------------------------------


@pytest.mark.parametrize("api_format", ALL_FORMATS)
def test_nested_lookalike_key_inside_vendor_object_passes(api_format: ApiFormat) -> None:
    _validate_extras(
        api_format, {"vendor_option": {"extra_headers": {"X-Test": "opaque"}}}
    )
