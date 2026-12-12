"""extra_body rules (contract v2): compose-or-refuse, not blanket reservation.

The resolved extras split into recognized native parameters (consumed into real SDK
keyword arguments, with GenMaster's curated children composed in) and residual
unknowns (forwarded via the SDK's body-merge route). These tests pin the ownership
table: what is always owned, what is conditionally composed, and what is refused
outright. Gemini normal runs accept extras; Gemini batch refuses them.
"""

import pytest

from genmaster.errors import GenerationConfigError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.extra_body import (
    validate_extra_body,
    validate_extra_body_for_format,
)
from genmaster.types import ApiFormat


def _validate(
    api_format: ApiFormat,
    extras: dict,
    *,
    thinking_set: bool = False,
    budget_set: bool = False,
    structured_output: bool = False,
) -> None:
    validate_extra_body_for_format(
        api_format,
        extras,
        thinking_set=thinking_set,
        budget_set=budget_set,
        structured_output=structured_output,
        schema_mode="schema-in-request",
    )


def test_gemini_accepts_extra_body_on_normal_runs() -> None:
    validate_extra_body(
        RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="gemini",
            extra_body={"generation_config": {"temperature": 0.2}},
        ),
        structured_output=False,
        schema_mode="schema-in-request",
    )


def test_empty_extra_body_passes_on_every_format() -> None:
    validate_extra_body(
        RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="gemini"), structured_output=False,
        schema_mode="schema-in-request",
    )
    _validate("openai-responses", {})
    _validate("openai-chat", {})


@pytest.mark.parametrize("api_format", ["openai-responses", "openai-chat"])
def test_non_colliding_extras_pass(api_format: ApiFormat) -> None:
    _validate(api_format, {"service_tier": "flex", "temperature": 0.2})
    _validate(api_format, {"vendor_extension": {"a": 1}})


def test_validate_extra_body_reads_the_generation_curated_state() -> None:
    """The recipe-level entry point derives the collision state from the config."""

    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        api_format="openai-responses",
        model="gpt-5.6",
        thinking_level="high",
        extra_body={"reasoning": {"effort": "high"}},
    )
    with pytest.raises(GenerationConfigError, match="thinking_level"):
        validate_extra_body(generation, structured_output=False, schema_mode="schema-in-request")


# --- always-owned keys ---------------------------------------------------------


@pytest.mark.parametrize("key", ["model", "input", "instructions", "store"])
def test_openai_extras_cannot_replace_owned_parameters(key: str) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate("openai-responses", {key: True})

    assert key in str(exc_info.value)


@pytest.mark.parametrize("key", ["model", "messages"])
def test_openai_compatible_extras_cannot_replace_owned_parameters(key: str) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate("openai-chat", {key: True})

    assert key in str(exc_info.value)


def test_owned_collision_message_names_every_colliding_key() -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate(
            "openai-chat",
            {"messages": [], "model": "other", "temperature": 0.1},
        )

    message = str(exc_info.value)
    assert "model" in message
    assert "messages" in message
    assert "temperature" not in message


# --- thinking effort: composed or refused, never doubled ------------------------


def test_responses_reasoning_effort_via_extras_needs_unset_curated_thinking() -> None:
    _validate("openai-responses", {"reasoning": {"effort": "none"}}, thinking_set=False)
    # Even an equal value is refused: one owner per decision.
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate("openai-responses", {"reasoning": {"effort": "high"}}, thinking_set=True)

    message = str(exc_info.value)
    assert "reasoning" in message
    assert "thinking_level" in message


def test_responses_other_reasoning_members_forward_alongside_curated_thinking() -> None:
    _validate("openai-responses", {"reasoning": {"summary": "auto"}}, thinking_set=True)


def test_compatible_reasoning_effort_via_extras_needs_unset_curated_thinking() -> None:
    _validate("openai-chat", {"reasoning_effort": "low"}, thinking_set=False)
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate("openai-chat", {"reasoning_effort": "low"}, thinking_set=True)

    assert "reasoning_effort" in str(exc_info.value)


# --- output budget spellings -----------------------------------------------------


def test_responses_native_budget_via_extras_needs_unset_curated_budget() -> None:
    _validate("openai-responses", {"max_output_tokens": 1024}, budget_set=False)
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate("openai-responses", {"max_output_tokens": 1024}, budget_set=True)

    assert "max_output_tokens" in str(exc_info.value)


@pytest.mark.parametrize("spelling", ["max_tokens", "max_completion_tokens"])
def test_compatible_accepts_one_native_budget_spelling(spelling: str) -> None:
    _validate("openai-chat", {spelling: 1024}, budget_set=False)


def test_compatible_refuses_both_budget_spellings_at_once() -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate(
            "openai-chat",
            {"max_tokens": 512, "max_completion_tokens": 512},
            budget_set=False,
        )

    message = str(exc_info.value)
    assert "max_tokens" in message
    assert "max_completion_tokens" in message


@pytest.mark.parametrize("spelling", ["max_tokens", "max_completion_tokens"])
def test_compatible_refuses_a_native_budget_when_the_curated_budget_is_set(
    spelling: str,
) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate("openai-chat", {spelling: 1024}, budget_set=True)

    assert "max_output_tokens" in str(exc_info.value)


# --- seed: pass-through on both OpenAI formats -----------------------------------


def test_openai_formats_pass_seed_through() -> None:
    _validate("openai-chat", {"seed": 42})
    _validate("openai-responses", {"seed": 42})


# --- external conversation/prompt state: refused on Responses ---------------------


@pytest.mark.parametrize("key", ["conversation", "previous_response_id", "prompt"])
def test_responses_refuses_external_state_keys(key: str) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate("openai-responses", {key: "some-reference"})

    message = str(exc_info.value)
    assert key in message
    assert "independent" in message


# --- cache extras: allowed, minus the no-answer and external-state modes ----------


@pytest.mark.parametrize("api_format", ["openai-responses", "openai-chat"])
def test_cache_key_and_options_are_allowed(api_format: ApiFormat) -> None:
    _validate(
        api_format,
        {"prompt_cache_key": "docs", "prompt_cache_options": {"ttl": "30m", "prewarm": False}},
    )


@pytest.mark.parametrize("api_format", ["openai-responses", "openai-chat"])
def test_cache_prewarm_is_refused(api_format: ApiFormat) -> None:
    """prewarm requests no answer; GenMaster sends one request per row and reads it."""

    with pytest.raises(GenerationConfigError) as exc_info:
        _validate(api_format, {"prompt_cache_options": {"prewarm": True}})

    assert "prewarm" in str(exc_info.value)


@pytest.mark.parametrize("api_format", ["openai-responses", "openai-chat"])
def test_cache_comparison_response_id_is_refused(api_format: ApiFormat) -> None:
    """A cache diagnostic pinned to another response is external state."""

    with pytest.raises(GenerationConfigError) as exc_info:
        _validate(api_format, {"prompt_cache_options": {"comparison_response_id": "resp-1"}})

    assert "comparison_response_id" in str(exc_info.value)


@pytest.mark.parametrize("api_format", ["openai-responses", "openai-chat"])
def test_cache_options_must_be_an_object(api_format: ApiFormat) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate(api_format, {"prompt_cache_options": "30m"})

    message = str(exc_info.value)
    assert "prompt_cache_options" in message
    assert "object" in message


# --- format selection and the schema route ----------------------------------------


@pytest.mark.parametrize(
    ("api_format", "container", "fmt"),
    [
        ("openai-responses", "text", {"type": "text"}),
        ("openai-responses", "text", {"type": "json_object"}),
        ("openai-chat", "response_format", {"type": "text"}),
        ("openai-chat", "response_format", {"type": "json_object"}),
    ],
)
def test_format_selection_without_structured_output_allows_documented_modes(
    api_format: ApiFormat, container: str, fmt: dict
) -> None:
    _validate(api_format, {container: {"format": fmt} if container == "text" else fmt})


@pytest.mark.parametrize(
    ("api_format", "extras"),
    [
        ("openai-responses", {"text": {"format": {"type": "json_schema", "schema": {}}}}),
        ("openai-chat", {"response_format": {"type": "json_schema", "json_schema": {}}}),
    ],
)
def test_a_schema_through_extras_is_refused(api_format: ApiFormat, extras: dict) -> None:
    """The recipe's structured-output setting is the only schema route, so local
    validation and the frozen run agree."""

    with pytest.raises(GenerationConfigError) as exc_info:
        _validate(api_format, extras, structured_output=False)

    assert "schema" in str(exc_info.value)


@pytest.mark.parametrize(
    ("api_format", "extras"),
    [
        ("openai-responses", {"text": {"format": "low"}}),
        ("openai-responses", {"text": {"format": {"type": "xml"}}}),
        ("openai-chat", {"response_format": {"type": "xml"}}),
    ],
)
def test_format_selection_undocumented_or_non_object_modes_are_refused(
    api_format: ApiFormat, extras: dict
) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate(api_format, extras, structured_output=False)

    assert "format" in str(exc_info.value)


@pytest.mark.parametrize(
    ("api_format", "extras"),
    [
        ("openai-responses", {"text": {"format": {"type": "text"}}}),
        ("openai-chat", {"response_format": {"type": "json_object"}}),
    ],
)
def test_format_selection_with_structured_output_is_owned_by_the_frozen_schema(
    api_format: ApiFormat, extras: dict
) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate(api_format, extras, structured_output=True)

    message = str(exc_info.value)
    assert "structured output" in message
    # The message names the owned field in the format's own spelling.
    if api_format == "openai-responses":
        assert "text.format" in message
    else:
        assert "response_format" in message
        assert "response_format.format" not in message


# --- known containers must be objects ----------------------------------------------


@pytest.mark.parametrize("container", ["reasoning", "text"])
@pytest.mark.parametrize("value", [None, "low", 5, ["verbosity"]])
def test_responses_known_containers_reject_scalars_and_null(
    container: str, value: object
) -> None:
    """GenMaster composes children into these; a scalar can never be silently replaced."""

    with pytest.raises(GenerationConfigError) as exc_info:
        _validate("openai-responses", {container: value})

    message = str(exc_info.value)
    assert container in message
    assert "object" in message


@pytest.mark.parametrize("value", [None, "json_object", 5])
def test_compatible_response_format_rejects_scalars_and_null(value: object) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate("openai-chat", {"response_format": value})

    assert "response_format" in str(exc_info.value)


# --- response modes the synchronous text path cannot consume (unchanged) ------------


@pytest.mark.parametrize(
    ("api_format", "extras"),
    [
        ("openai-responses", {"stream": False, "background": False}),
        ("openai-chat", {"stream": False, "n": 1}),
    ],
)
def test_harmless_explicit_defaults_pass(api_format: ApiFormat, extras: dict) -> None:
    _validate(api_format, extras)


@pytest.mark.parametrize("api_format", ["openai-responses", "openai-chat"])
@pytest.mark.parametrize("value", [None, True, 0, 1, "false"])
def test_stream_only_accepts_absent_or_literal_false(
    api_format: ApiFormat, value: object
) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate(api_format, {"stream": value})

    message = str(exc_info.value)
    assert f"stream={value!r}" in message
    assert "generation.extra_body" in message


@pytest.mark.parametrize("value", [None, True, 0, "false"])
def test_openai_background_only_accepts_absent_or_literal_false(value: object) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate("openai-responses", {"background": value})

    assert "background" in str(exc_info.value)


@pytest.mark.parametrize("value", [None, True, 0, 2, "1"])
def test_compatible_n_only_accepts_absent_or_integer_one(value: object) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate("openai-chat", {"n": value})

    message = str(exc_info.value)
    assert f"n={value!r}" in message
    assert "generation.extra_body" in message


@pytest.mark.parametrize("api_format", ["openai-responses", "openai-chat"])
@pytest.mark.parametrize("key", ["stream_options", "tools", "tool_choice", "parallel_tool_calls"])
def test_rejects_request_mode_and_tool_keys_on_both_formats(
    api_format: ApiFormat, key: str
) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate(api_format, {key: True})

    assert key in str(exc_info.value)


@pytest.mark.parametrize(
    "key",
    ["functions", "function_call", "modalities", "audio"],
)
def test_compatible_rejects_legacy_tool_and_non_text_modes(key: str) -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate("openai-chat", {key: ["text"]})

    assert key in str(exc_info.value)


@pytest.mark.parametrize(
    "key",
    ["max_completion_tokens", "n", "functions", "function_call", "modalities", "audio"],
)
def test_compatible_only_rules_do_not_fire_on_the_responses_format(key: str) -> None:
    _validate("openai-responses", {key: True})


def test_background_is_forwarded_on_the_compatible_format() -> None:
    _validate("openai-chat", {"background": True})


@pytest.mark.parametrize("api_format", ["openai-responses", "openai-chat"])
def test_nested_provider_objects_are_not_scanned(api_format: ApiFormat) -> None:
    """Unknown nested vendor objects stay opaque: no recursive word-search."""

    _validate(
        api_format,
        {
            "stream": False,
            "vendor_option": {
                "stream": True,
                "n": 3,
                "model": "other",
                "tools": [{"type": "function"}],
                "previous_response_id": "nested-is-not-state",
            },
        },
    )


def test_top_level_collision_is_caught_with_a_nested_lookalike_present() -> None:
    with pytest.raises(GenerationConfigError, match="model"):
        _validate(
            "openai-responses",
            {"model": "other", "vendor_option": {"model": "nested"}},
        )


def test_gemini_accepts_a_nested_only_vendor_object() -> None:
    _validate("gemini", {"vendor_option": {"stream": False}})


def test_unsupported_mode_message_names_every_offending_key() -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate(
            "openai-chat",
            {"stream": True, "n": 2, "stream_options": {}, "temperature": 0.1},
        )

    message = str(exc_info.value)
    assert "stream=True" in message
    assert "n=2" in message
    assert "stream_options" in message
    assert "temperature" not in message
    assert "generation.extra_body" in message


def test_harmless_defaults_do_not_hide_a_neighbouring_violation() -> None:
    with pytest.raises(GenerationConfigError) as exc_info:
        _validate("openai-chat", {"stream": False, "n": 2, "temperature": 0.1})

    assert "n=2" in str(exc_info.value)
