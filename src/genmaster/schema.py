"""Schema parsing and runtime validation."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional, Union

import jsonschema

from genmaster.errors import (
    RuntimeOutputValidationError,
    SchemaCompatibilityError,
    SchemaFileError,
)

OPENAI_STRUCTURED_OUTPUTS_URL = "https://developers.openai.com/api/docs/guides/structured-outputs"

# Refreshed against OpenAI's Structured Outputs guide on 2026-10-16. These are
# preview warnings, not a claim that another endpoint or model uses the same grammar.
OPENAI_UNSUPPORTED_SCHEMA_KEYS = {
    "allOf",
    "not",
    "dependentRequired",
    "dependentSchemas",
    "if",
    "then",
    "else",
}
_OPENAI_FORMATS = {"openai-responses", "openai-chat"}
_SCHEMA_MAP_KEYS = ("properties", "patternProperties", "$defs", "definitions", "dependentSchemas")
_SCHEMA_LIST_KEYS = ("allOf", "anyOf", "oneOf", "prefixItems")
_SCHEMA_SINGLE_KEYS = (
    "additionalProperties",
    "unevaluatedProperties",
    "propertyNames",
    "items",
    "contains",
    "not",
    "if",
    "then",
    "else",
)


def load_json_schema(path: Path) -> Dict[str, Any]:
    """Load a JSON schema file from disk."""

    try:
        if path.is_dir() or path.suffix.lower() != ".json":
            raise SchemaFileError(f"Schema file must be a JSON file: {path}")
        return json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise SchemaFileError(f"Failed to parse schema file {path}") from exc
    except OSError as exc:
        raise SchemaFileError(f"Failed to read schema file {path}") from exc


def load_and_validate_schema(path: Path) -> Dict[str, Any]:
    """Validate a schema for authoring or new dispatch, including the export root."""

    schema = load_json_schema(path)
    validate_output_schema(schema)
    validate_schema_compatibility(schema)
    return schema


def validate_output_schema(schema: Dict[str, Any]) -> None:
    """Structured exports require a JSON object with named property columns."""
    if not isinstance(schema, dict) or schema.get("type") != "object":
        raise SchemaCompatibilityError(
            "Structured output requires an explicit object schema root for export columns. "
            "Put arrays or scalar values inside named object properties, then create a new run."
        )


def validate_schema_compatibility(schema: Dict[str, Any]) -> None:
    """Reject an invalid JSON Schema; provider strict-subset findings are warnings.

    This compatibility check also serves historical paid-result collection. New
    authoring and dispatch additionally require the object root in validate_output_schema.
    """

    try:
        jsonschema.Draft202012Validator.check_schema(schema)
    except jsonschema.SchemaError as error:
        raise SchemaCompatibilityError(
            f"Schema is not a valid JSON Schema: {error.message}"
        ) from error


def openai_strict_schema_warnings(
    schema: Dict[str, Any],
    *,
    api_format: str,
    strict_schema: bool,
) -> list[str]:
    """Return sourced OpenAI strict-mode findings without blocking the request."""

    if api_format not in _OPENAI_FORMATS or not strict_schema:
        return []
    warnings: list[str] = []
    for path, node in _walk_schema(schema):
        if path == "$" and "anyOf" in node:
            warnings.append(
                _strict_warning(path, "strict mode requires the root not to use anyOf")
            )
        for key in sorted(OPENAI_UNSUPPORTED_SCHEMA_KEYS.intersection(node)):
            warnings.append(
                _strict_warning(f"{path}.{key}", f"strict mode does not support {key}")
            )
        if "patternProperties" in node:
            warnings.append(
                _strict_warning(
                    f"{path}.patternProperties",
                    "patternProperties is not supported for fine-tuned models",
                )
            )
        if node.get("type") == "object":
            if node.get("additionalProperties") is not False:
                warnings.append(
                    _strict_warning(
                        path,
                        "strict mode requires additionalProperties: false on every object",
                    )
                )
            properties = node.get("properties")
            required = node.get("required")
            missing = sorted(
                set(properties if isinstance(properties, dict) else {})
                - set(required if isinstance(required, list) else [])
            )
            if missing:
                warnings.append(
                    _strict_warning(
                        path,
                        "strict mode requires every property in required; "
                        f"missing: {', '.join(missing)}",
                    )
                )
    return warnings


def _strict_warning(path: str, message: str) -> str:
    return (
        f"OpenAI Structured Outputs, schema path {path}: {message}. "
        f"Source: {OPENAI_STRUCTURED_OUTPUTS_URL}. This is a preview warning; check the "
        "chosen endpoint and model because support and enforcement are provider decisions."
    )


def _walk_schema(schema: Dict[str, Any]) -> Iterator[tuple[str, Dict[str, Any]]]:
    yield "$", schema
    yield from _walk_schema_children(schema, "$")


def _walk_schema_children(
    node: Dict[str, Any], path: str
) -> Iterator[tuple[str, Dict[str, Any]]]:
    for key in _SCHEMA_SINGLE_KEYS:
        value = node.get(key)
        values = value if isinstance(value, list) else [value]
        for index, child in enumerate(values):
            if not isinstance(child, dict):
                continue
            child_path = f"{path}.{key}" + (f"[{index}]" if isinstance(value, list) else "")
            yield child_path, child
            yield from _walk_schema_children(child, child_path)
    for key in _SCHEMA_MAP_KEYS:
        value = node.get(key)
        if not isinstance(value, dict):
            continue
        for name, child in value.items():
            if not isinstance(child, dict):
                continue
            child_path = f"{path}.{key}.{name}"
            yield child_path, child
            yield from _walk_schema_children(child, child_path)
    for key in _SCHEMA_LIST_KEYS:
        value = node.get(key)
        if not isinstance(value, list):
            continue
        for index, child in enumerate(value):
            if not isinstance(child, dict):
                continue
            child_path = f"{path}.{key}[{index}]"
            yield child_path, child
            yield from _walk_schema_children(child, child_path)


@dataclass(frozen=True)
class RuntimeOutputValidationResult:
    """Validated output plus the deterministic structured extraction evidence."""

    output: Union[str, Dict[str, Any]]
    extraction: Optional[Dict[str, Any]]


_FENCED_CODE_BLOCK = re.compile(
    r"^[ ]{0,3}(?P<fence>`{3,}|~{3,})[^\r\n]*\r?\n"
    r"(?P<body>.*?)"
    r"^[ ]{0,3}(?P=fence)[ \t]*\r?$",
    re.MULTILINE | re.DOTALL,
)


def validate_runtime_output(
    raw_response: str,
    structured_output: bool,
    schema: Optional[Dict[str, Any]],
) -> RuntimeOutputValidationResult:
    """Validate runtime output in structured or unstructured mode."""

    if not structured_output:
        if raw_response == "":
            raise RuntimeOutputValidationError("Unstructured output is empty.")
        return RuntimeOutputValidationResult(raw_response, None)

    if schema is None:
        raise RuntimeOutputValidationError("Structured output requires a schema.")

    parsed, extraction = _parse_structured_json(raw_response)
    if not isinstance(parsed, dict):
        raise RuntimeOutputValidationError(
            "Structured output must be a JSON object for export columns. "
            "Put arrays or scalar values inside named object properties and create a new run.",
            extraction=extraction,
        )

    try:
        jsonschema.validate(parsed, schema)
    except jsonschema.ValidationError as exc:
        path = ".".join(str(part) for part in exc.path)
        message = f"Structured output failed schema validation: {exc.message}"
        if path:
            message = f"{message} (path: {path})"
        raise RuntimeOutputValidationError(message, extraction=extraction) from exc

    return RuntimeOutputValidationResult(parsed, extraction)


def _parse_structured_json(raw_response: str) -> tuple[Any, Dict[str, Any]]:
    attempts: list[Dict[str, Any]] = []
    last_syntax_error: Optional[json.JSONDecodeError] = None
    for step in ("direct", "fenced", "outer-object"):
        if step == "direct":
            candidate, candidate_error = raw_response, None
        elif step == "fenced":
            candidate, candidate_error = _fenced_json_candidate(raw_response)
        else:
            candidate, candidate_error = _outer_object_candidate(raw_response)
        if candidate_error is not None:
            attempts.append({"step": step, "error": candidate_error})
            continue
        assert candidate is not None
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError as exc:
            last_syntax_error = exc
            attempts.append({"step": step, "error": str(exc)})
            continue
        attempts.append({"step": step, "error": None})
        return parsed, {"step": step, "attempts": attempts}

    raise RuntimeOutputValidationError(
        "Structured output is not valid JSON.",
        extraction={"step": None, "attempts": attempts},
    ) from last_syntax_error


def _fenced_json_candidate(raw_response: str) -> tuple[Optional[str], Optional[str]]:
    blocks = list(_FENCED_CODE_BLOCK.finditer(raw_response))
    if len(blocks) != 1:
        return None, f"Expected exactly one fenced code block; found {len(blocks)}."
    return blocks[0].group("body"), None


def _outer_object_candidate(raw_response: str) -> tuple[Optional[str], Optional[str]]:
    start = raw_response.find("{")
    end = raw_response.rfind("}")
    if start < 0 or end < start:
        return None, "No first-{ to last-} candidate exists."
    return raw_response[start : end + 1], None
