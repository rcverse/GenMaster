import json
from pathlib import Path

import pytest


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_load_json_schema_rejects_invalid_files(tmp_path: Path) -> None:
    from genmaster.errors import SchemaFileError
    from genmaster.schema import load_json_schema

    invalid_path = _write_text(tmp_path / "schema.json", "{not-json")

    with pytest.raises(SchemaFileError):
        load_json_schema(invalid_path)


def test_load_json_schema_rejects_directories_without_leaking_os_error(
    tmp_path: Path,
) -> None:
    from genmaster.errors import SchemaFileError
    from genmaster.schema import load_json_schema

    with pytest.raises(SchemaFileError) as exc_info:
        load_json_schema(tmp_path)

    assert "Schema file must be a JSON file" in str(exc_info.value)


def test_validate_runtime_output_checks_structured_and_unstructured_modes(tmp_path: Path) -> None:
    from genmaster.errors import RuntimeOutputValidationError
    from genmaster.schema import (
        load_json_schema,
        validate_runtime_output,
    )

    schema_path = _write_text(
        tmp_path / "schema.json",
        json.dumps({"type": "object", "properties": {"summary": {"type": "string"}}}),
    )
    schema = load_json_schema(schema_path)

    result = validate_runtime_output(
        raw_response='{"summary": "Short text"}',
        structured_output=True,
        schema=schema,
    )
    assert result.output == {"summary": "Short text"}
    assert result.extraction == {
        "step": "direct",
        "attempts": [{"step": "direct", "error": None}],
    }

    with pytest.raises(RuntimeOutputValidationError) as exc_info:
        validate_runtime_output(
            raw_response='{"summary": 42}',
            structured_output=True,
            schema=schema,
        )
    assert "is not of type" in str(exc_info.value)
    assert "summary" in str(exc_info.value)
    assert exc_info.value.extraction == {
        "step": "direct",
        "attempts": [{"step": "direct", "error": None}],
    }

    unstructured = validate_runtime_output(
        raw_response="plain text response",
        structured_output=False,
        schema=None,
    )
    assert unstructured.output == "plain text response"
    assert unstructured.extraction is None


@pytest.mark.parametrize("schema", [
    True,
    False,
    {"type": "array", "items": {"type": "string"}},
    {"type": "string"},
    {"type": ["object", "null"]},
    {"properties": {"value": {"type": "string"}}},
])
def test_authoring_requires_explicit_object_root(tmp_path: Path, schema) -> None:
    from genmaster.errors import SchemaCompatibilityError
    from genmaster.schema import load_and_validate_schema

    path = _write_text(tmp_path / "schema.json", json.dumps(schema))
    with pytest.raises(SchemaCompatibilityError, match="object"):
        load_and_validate_schema(path)


@pytest.mark.parametrize("response", ['["value"]', '"value"', "null", "1", "true"])
def test_non_object_output_cannot_be_a_structured_completion(response) -> None:
    from genmaster.errors import RuntimeOutputValidationError
    from genmaster.schema import validate_runtime_output

    with pytest.raises(RuntimeOutputValidationError, match="object") as exc_info:
        validate_runtime_output(response, True, {})
    assert exc_info.value.extraction == {
        "step": "direct",
        "attempts": [{"step": "direct", "error": None}],
    }


@pytest.mark.parametrize(
    ("raw_response", "expected_attempts"),
    [
        (
            'Before\n```json\n{"answer":"ok"}\n```\nAfter',
            ["direct", "fenced"],
        ),
        (
            '~~~text\n{"answer":"ok"}\n~~~',
            ["direct", "fenced"],
        ),
        (
            'Before {"answer":"ok"} after',
            ["direct", "fenced", "outer-object"],
        ),
        (
            '```text\nnot json\n```\n{"answer":"ok"}',
            ["direct", "fenced", "outer-object"],
        ),
    ],
)
def test_structured_extraction_selects_only_the_deterministic_candidate(
    raw_response: str, expected_attempts: list[str]
) -> None:
    from genmaster.schema import validate_runtime_output

    schema = {
        "type": "object",
        "properties": {"answer": {"type": "string"}},
        "required": ["answer"],
    }
    result = validate_runtime_output(raw_response, True, schema)

    assert result.output == {"answer": "ok"}
    assert result.extraction is not None
    assert result.extraction["step"] == expected_attempts[-1]
    attempts = result.extraction["attempts"]
    assert [attempt["step"] for attempt in attempts] == expected_attempts
    assert attempts[-1]["error"] is None
    assert all(attempt["error"] for attempt in attempts[:-1])


@pytest.mark.parametrize(
    "raw_response",
    [
        "prose only",
        '{"answer":"one"}\n{"answer":"two"}',
        '```json\n{"answer":"one"}\n```\n```json\n{"answer":"two"}\n```',
    ],
)
def test_malformed_or_ambiguous_output_records_every_attempted_step(
    raw_response: str,
) -> None:
    from genmaster.errors import RuntimeOutputValidationError
    from genmaster.schema import validate_runtime_output

    schema = {"type": "object", "properties": {"answer": {"type": "string"}}}
    with pytest.raises(RuntimeOutputValidationError, match="not valid JSON") as exc_info:
        validate_runtime_output(raw_response, True, schema)

    extraction = exc_info.value.extraction
    assert extraction is not None
    assert extraction["step"] is None
    attempts = extraction["attempts"]
    assert [attempt["step"] for attempt in attempts] == [
        "direct",
        "fenced",
        "outer-object",
    ]
    assert all(attempt["error"] for attempt in attempts)


def test_valid_fenced_non_object_does_not_search_for_an_outer_object() -> None:
    from genmaster.errors import RuntimeOutputValidationError
    from genmaster.schema import validate_runtime_output

    raw_response = '```json\n["not an object"]\n```\n{"answer":"outer"}'
    with pytest.raises(RuntimeOutputValidationError, match="object") as exc_info:
        validate_runtime_output(raw_response, True, {})

    extraction = exc_info.value.extraction
    assert extraction is not None
    assert extraction["step"] == "fenced"
    assert [attempt["step"] for attempt in extraction["attempts"]] == [
        "direct",
        "fenced",
    ]


def test_schema_invalid_fenced_object_does_not_search_for_an_outer_object() -> None:
    from genmaster.errors import RuntimeOutputValidationError
    from genmaster.schema import validate_runtime_output

    schema = {
        "type": "object",
        "properties": {"answer": {"type": "string"}},
        "required": ["answer"],
    }
    raw_response = '```json\n{"answer":42}\n```\n{"answer":"outer"}'
    with pytest.raises(RuntimeOutputValidationError, match="schema validation") as exc_info:
        validate_runtime_output(raw_response, True, schema)

    extraction = exc_info.value.extraction
    assert extraction is not None
    assert extraction["step"] == "fenced"
    assert [attempt["step"] for attempt in extraction["attempts"]] == [
        "direct",
        "fenced",
    ]
