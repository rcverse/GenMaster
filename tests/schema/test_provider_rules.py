"""General schema validity stays hard; OpenAI strict-subset findings become warnings.

OpenAI's Structured Outputs guide, refreshed 2026-10-16, is the source for the
warning rules. A warning never claims that another endpoint or model implements
OpenAI's grammar, and absence from the unsupported list is not a support claim.
https://developers.openai.com/api/docs/guides/structured-outputs
"""

from __future__ import annotations

import pytest

from genmaster.errors import SchemaCompatibilityError
from genmaster.schema import openai_strict_schema_warnings, validate_schema_compatibility

SOURCE = "https://developers.openai.com/api/docs/guides/structured-outputs"
FORMATS = ["openai-responses", "openai-chat"]


def _strict_object(**properties: dict) -> dict:
    return {
        "type": "object",
        "properties": properties,
        "required": sorted(properties),
        "additionalProperties": False,
    }


def _warnings(schema: dict, api_format: str = "openai-responses") -> list[str]:
    return openai_strict_schema_warnings(
        schema,
        api_format=api_format,
        strict_schema=True,
    )


def test_general_validation_admits_strict_only_structures() -> None:
    schema = _strict_object(summary={"allOf": [{"type": "string"}]}, score={"type": "integer"})
    schema["required"] = ["summary"]
    del schema["additionalProperties"]

    validate_schema_compatibility(schema)


def test_non_object_root_is_a_separate_export_rule() -> None:
    validate_schema_compatibility({"type": "array", "items": {"type": "string"}})


def test_an_invalid_json_schema_is_still_rejected() -> None:
    with pytest.raises(SchemaCompatibilityError, match="valid JSON Schema"):
        validate_schema_compatibility({"type": "object", "required": "summary"})


@pytest.mark.parametrize("api_format", FORMATS)
def test_fully_strict_schema_has_no_warning(api_format: str) -> None:
    assert _warnings(
        _strict_object(summary={"type": "string"}, score={"type": "integer"}),
        api_format,
    ) == []


def test_warnings_require_an_openai_strict_request() -> None:
    schema = _strict_object(summary={"allOf": [{"type": "string"}]})

    assert openai_strict_schema_warnings(
        schema,
        api_format="openai-responses",
        strict_schema=False,
    ) == []
    assert _warnings(schema, "gemini") == []


@pytest.mark.parametrize(
    ("construct", "value"),
    [
        ("allOf", [{"type": "string"}]),
        ("not", {"type": "null"}),
        ("dependentRequired", ["other"]),
        ("dependentSchemas", {"other": {"type": "string"}}),
        ("if", {"type": "string"}),
        ("then", {"type": "string"}),
        ("else", {"type": "string"}),
    ],
)
def test_documented_unsupported_keywords_warn_at_the_keyword_position(
    construct: str, value: object
) -> None:
    schema = _strict_object(summary={"type": "string"})
    schema["properties"]["summary"][construct] = value

    warnings = _warnings(schema)

    assert len(warnings) == 1
    warning = warnings[0]
    assert "OpenAI" in warning
    assert SOURCE in warning
    assert construct in warning
    assert f"schema path $.properties.summary.{construct}:" in warning
    assert "chosen endpoint and model" in warning


@pytest.mark.parametrize(
    ("construct", "value"),
    [
        ("oneOf", [_strict_object()]),
        ("minProperties", 1),
        ("maxProperties", 2),
        ("uniqueItems", True),
        ("contains", {"type": "string"}),
        ("unevaluatedProperties", False),
    ],
)
def test_undocumented_keywords_are_not_called_unsupported(construct: str, value: object) -> None:
    schema = _strict_object()
    schema[construct] = value

    assert _warnings(schema) == []


def test_root_anyof_warns_at_the_root() -> None:
    schema = _strict_object()
    schema["anyOf"] = [_strict_object()]

    warnings = _warnings(schema)

    assert len(warnings) == 1
    assert "root" in warnings[0]
    assert "anyOf" in warnings[0]
    assert "schema path $:" in warnings[0]


def test_nested_required_and_additional_properties_rules_warn_at_the_object() -> None:
    schema = _strict_object(
        detail={
            "type": "object",
            "properties": {"note": {"type": "string"}, "rank": {"type": "integer"}},
            "required": ["note"],
        }
    )

    warnings = _warnings(schema)

    assert len(warnings) == 2
    assert all("schema path $.properties.detail:" in warning for warning in warnings)
    assert any("required" in warning and "rank" in warning for warning in warnings)
    assert any("additionalProperties: false" in warning for warning in warnings)


def test_warning_traversal_ignores_property_names_and_literal_data() -> None:
    schema = _strict_object(
        **{
            "if": {
                "type": "object",
                "properties": {},
                "required": [],
                "additionalProperties": False,
                "const": {"allOf": "literal data"},
                "enum": [{"not": "literal data"}],
            }
        }
    )

    assert _warnings(schema) == []


def test_pattern_properties_warning_is_scoped_to_fine_tuned_models() -> None:
    schema = _strict_object()
    schema["patternProperties"] = {"^x": {"type": "string"}}

    warnings = _warnings(schema)

    assert len(warnings) == 1
    assert "patternProperties" in warnings[0]
    assert "fine-tuned models" in warnings[0]
    assert "schema path $.patternProperties:" in warnings[0]
    assert SOURCE in warnings[0]
