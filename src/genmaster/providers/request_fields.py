"""The preview's request fields: a wire-path projection of the prepared request.

The preview lists the exact request fields a run sends so the operator can look each
one up in the provider's documentation. The projection reads the same ``PreparedRequest``
that evidence records and dispatch consumes:

- tuning parameters render as ``path=value`` lines in the format's own spelling, with
  the SDK's residual ``extra_body`` wrapper flattened to the top-level wire fields it
  becomes on the request body;
- the schema body never appears: a schema-bearing container collapses to its type and
  the schema's filename, for example ``response_format=json_schema (schema:
  schema.json, strict)``;
- fixed connector policy the contract declares (``store=false`` on Responses and on
  Gemini sync requests; the Gemini batch line carries no ``store``) is disclosed beside
  the tuning fields;
- attachments render as one line per planned part type with a bounded example filename
  and its MIME type, for example ``file (doc.pdf, application/pdf)``;
- a recipe naming a provider-options column ends with the note that rows may add or
  replace fields from that column, because row cells replace top-level defaults.

The projection is pure: it instantiates no SDK client, resolves no secret and reads no
file bytes, so plan previews, frozen-resume previews and applied-plan replays can all
run it. Model, endpoint and content roles are disclosed elsewhere in the preview; this
list never prints prompt text, schema contents or attachment bytes.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from typing import Any

from genmaster.providers.models import PreparedRequest
from genmaster.providers.registry import FORMATS


def project_request_fields(
    prepared: PreparedRequest,
    *,
    api_format: str,
    schema_filename: str | None,
    provider_options_field: str | None = None,
    batch: bool = False,
) -> list[str]:
    """List the exact request fields one prepared request sends, in order.

    ``api_format`` selects the contract whose declared fixed fields (such as
    ``store=false`` on Responses and Gemini sync) follow the tuning lines; ``batch``
    picks the batch wire shape's declarations, where they differ. ``schema_filename``
    replaces the schema body wherever the prepared parameters embed it. With a
    provider-options column, the closing note names it, because row cells replace
    top-level defaults.
    """

    lines = project_parameter_lines(
        prepared.parameters,
        schema=prepared.request.schema,
        schema_filename=schema_filename,
    )
    contract = FORMATS.get(api_format)
    if contract is not None:
        fixed = contract.fixed_batch_request_fields if batch else contract.fixed_request_fields
        lines.extend(f"{key}={_format_scalar(value)}" for key, value in fixed)
    lines.extend(project_attachment_lines(prepared))
    if provider_options_field is not None:
        lines.append(f"rows may add or replace fields from {provider_options_field}")
    return lines


def project_parameter_lines(
    parameters: Mapping[str, Any],
    *,
    schema: Mapping[str, Any] | None,
    schema_filename: str | None,
) -> list[str]:
    """Project the prepared parameters to ``path=value`` wire-field lines.

    Reversible for the evidence comparison: apart from the declared schema collapse,
    every line names the dot path where its value sits in the parameters (or in the
    wire body, once the residual ``extra_body`` wrapper is flattened).
    """

    lines: list[str] = []
    _walk(parameters, "", schema=schema, schema_filename=schema_filename, out=lines)
    return lines


def project_attachment_lines(prepared: PreparedRequest) -> list[str]:
    """One line per planned file part: wire type, example filename and MIME type."""

    lines = []
    for attachment in prepared.attachments:
        part = attachment.part
        line = f"{attachment.wire_type} ({part.display_name or part.path.name}, {part.mime_type}"
        if attachment.resolution is not None:
            line += f", media_resolution={attachment.resolution}"
        lines.append(line + ")")
    return lines


def _walk(
    value: Any,
    path: str,
    *,
    schema: Mapping[str, Any] | None,
    schema_filename: str | None,
    out: list[str],
) -> None:
    if isinstance(value, dict):
        summary = _schema_summary(path, value, schema=schema, schema_filename=schema_filename)
        if summary is not None:
            out.append(summary)
            return
        if not value:
            if path:
                out.append(f"{path}={{}}")
            return
        for key, item in value.items():
            # The SDK merges a residual extra_body mapping into the request body's top
            # level, so its children display as top-level wire fields.
            if not path and key == "extra_body":
                _walk(item, "", schema=schema, schema_filename=schema_filename, out=out)
            else:
                child = f"{path}.{key}" if path else key
                _walk(item, child, schema=schema, schema_filename=schema_filename, out=out)
        return
    if isinstance(value, list):
        if all(not isinstance(item, (dict, list)) for item in value):
            out.append(f"{path}={json.dumps(value, ensure_ascii=False, separators=(',', ':'))}")
            return
        for item in value:
            _walk(item, path, schema=schema, schema_filename=schema_filename, out=out)
        return
    out.append(f"{path}={_format_scalar(value)}")


def _schema_summary(
    path: str,
    value: Mapping[str, Any],
    *,
    schema: Mapping[str, Any] | None,
    schema_filename: str | None,
) -> str | None:
    """Collapse a schema-bearing container to its type and the schema's filename.

    The schema body is identified by value equality with the prepared request's
    schema, in each shape the formats build: Chat's ``response_format.json_schema``,
    the Responses ``text.format``, the Gemini sync response-format entry, and the
    Gemini batch ``generation_config.response_format.text``.
    """

    if schema is None:
        return None
    label = None
    strict = False
    if value.get("schema") == schema:
        label = "json_schema" if value.get("type") == "json_schema" else "json"
        strict = value.get("strict") is True
    else:
        json_schema = value.get("json_schema")
        if isinstance(json_schema, dict) and json_schema.get("schema") == schema:
            label = "json_schema"
            strict = json_schema.get("strict") is True
        else:
            text = value.get("text")
            if isinstance(text, dict) and text.get("schema") == schema:
                label = "json"
    if label is None:
        return None
    detail = f" (schema: {schema_filename or 'schema'}"
    if strict:
        detail += ", strict"
    return f"{path}={label}{detail})"


def _format_scalar(value: Any) -> str:
    if value is True:
        return "true"
    if value is False:
        return "false"
    if value is None:
        return "null"
    return str(value)
