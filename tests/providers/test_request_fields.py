"""The preview's request fields: a wire-path projection of the prepared request.

The preview lists the exact request fields a run sends, so the operator can check each
one in the provider's documentation. These tests pin the projection: parameter paths in
the format's own spelling with the SDK's residual ``extra_body`` wrapper flattened to
top-level wire fields, the schema body replaced by its filename (previews never print
schema contents), connector-fixed policy fields declared by the contract, and file-part
types with bounded example filenames. A failure here means the preview would describe a
request different from the one dispatch sends.
"""

from pathlib import Path
from typing import Any

from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers import registry
from genmaster.providers.models import (
    GenerationFilePart,
    ProviderRequest,
)
from genmaster.providers.request_fields import (
    project_attachment_lines,
    project_parameter_lines,
    project_request_fields,
)
from genmaster.types import ApiFormat

SCHEMA = {
    "type": "object",
    "properties": {"answer": {"type": "string"}},
    "required": ["answer"],
    "additionalProperties": False,
}


def _request(**overrides: Any) -> ProviderRequest:
    values: dict[str, Any] = {
        "job_id": "0001",
        "schema_mode": "schema-in-request",
        "request_text": "row text",
        "structured_output": False,
        "schema": None,
        "system_instruction": None,
        "file_parts": (),
    }
    values.update(overrides)
    return ProviderRequest(**values)


def _generation(api_format: ApiFormat, **overrides: Any) -> RecipeGenerationConfig:
    return RecipeGenerationConfig(
        api_format=api_format, model="test-model", **overrides)


def _part(name: str, mime_type: str) -> GenerationFilePart:
    return GenerationFilePart(
        path=Path("/attachments") / name,
        mime_type=mime_type,
        display_name=name,
    )


def test_chat_projection_flattens_residual_extras_and_collapses_the_schema() -> None:
    """A Chat preview lists max_tokens/reasoning_effort, the schema as its filename,
    and a residual extra at the top level — never the schema body."""
    prepared = registry.prepare_request(
        _request(
            structured_output=True,
            schema=SCHEMA,
            extra_body={"seed": 7, "temperature": 0.2},
        ),
        _generation(
            "openai-chat",
            max_output_tokens=800,
            thinking_level="high",
            strict_schema=True,
        ),
    )

    fields = project_request_fields(
        prepared,
        api_format="openai-chat",
        schema_filename="answers.json",
    )

    assert fields == [
        "seed=7",
        "max_tokens=800",
        "reasoning_effort=high",
        "response_format=json_schema (schema: answers.json, strict)",
        "temperature=0.2",
    ]
    assert "additionalProperties" not in str(fields)


def test_responses_projection_composes_containers_and_discloses_store() -> None:
    """Responses nests the schema under text.format, keeps operator container siblings
    visible, and discloses the fixed store=false policy the connector always sends."""
    prepared = registry.prepare_request(
        _request(
            structured_output=True,
            schema=SCHEMA,
            extra_body={
                "service_tier": "flex",
                "reasoning": {"summary": "auto"},
                "text": {"verbosity": "low"},
            },
        ),
        _generation(
            "openai-responses", max_output_tokens=512, thinking_level="high", strict_schema=True
        ),
    )

    fields = project_request_fields(
        prepared,
        api_format="openai-responses",
        schema_filename="answers.json",
    )

    assert fields == [
        "max_output_tokens=512",
        "reasoning.summary=auto",
        "reasoning.effort=high",
        "text.verbosity=low",
        "text.format=json_schema (schema: answers.json, strict)",
        "service_tier=flex",
        "store=false",
    ]


def test_responses_projection_omits_strict_when_the_operator_did_not_ask() -> None:
    prepared = registry.prepare_request(
        _request(structured_output=True, schema=SCHEMA),
        _generation("openai-responses"),
    )

    fields = project_request_fields(
        prepared, api_format="openai-responses", schema_filename="answers.json"
    )

    assert fields == [
        "text.format=json_schema (schema: answers.json)",
        "store=false",
    ]


def test_gemini_projection_uses_the_interactions_spelling() -> None:
    prepared = registry.prepare_request(
        _request(structured_output=True, schema=SCHEMA),
        _generation("gemini", max_output_tokens=800, thinking_level="low"),
    )

    fields = project_request_fields(
        prepared, api_format="gemini", schema_filename="answers.json"
    )

    assert fields == [
        "generation_config.max_output_tokens=800",
        "generation_config.thinking_level=low",
        "response_format=json (schema: answers.json)",
        "store=false",
    ]


def test_gemini_batch_projection_uses_the_generate_content_spelling() -> None:
    prepared = registry.prepare_batch_request(
        _request(structured_output=True, schema=SCHEMA),
        _generation("gemini", max_output_tokens=800, thinking_level="low"),
    )

    fields = project_request_fields(
        prepared, api_format="gemini", schema_filename="answers.json", batch=True
    )

    # The generateContent batch line carries no store field, so the preview lists none.
    assert fields == [
        "generation_config.max_output_tokens=800",
        "generation_config.thinking_config.thinking_level=LOW",
        "generation_config.response_format=json (schema: answers.json)",
    ]


def test_file_part_lines_name_the_wire_type_example_and_mime() -> None:
    """OpenAI classifies parts as image or file; the line names the type, one bounded
    example filename and the MIME type the operator checks in provider documentation."""
    prepared = registry.prepare_request(
        _request(
            file_parts=(
                _part("doc.pdf", "application/pdf"),
                _part("photo.png", "image/png"),
            )
        ),
        _generation("openai-chat"),
    )

    assert project_request_fields(
        prepared, api_format="openai-chat", schema_filename=None
    ) == [
        "file (doc.pdf, application/pdf)",
        "image (photo.png, image/png)",
    ]


def test_gemini_part_lines_classify_media_and_mark_resolution_where_applied() -> None:
    prepared = registry.prepare_request(
        _request(
            file_parts=(
                _part("doc.pdf", "application/pdf"),
                _part("photo.png", "image/png"),
                _part("clip.mp3", "audio/mpeg"),
                _part("movie.mp4", "video/mp4"),
            )
        ),
        _generation("gemini", media_resolution="low"),
    )

    assert project_request_fields(
        prepared, api_format="gemini", schema_filename=None
    ) == [
        "store=false",
        "document (doc.pdf, application/pdf, media_resolution=low)",
        "image (photo.png, image/png, media_resolution=low)",
        "audio (clip.mp3, audio/mpeg)",
        "video (movie.mp4, video/mp4, media_resolution=low)",
    ]


def test_options_column_note_follows_the_field_lines() -> None:
    prepared = registry.prepare_request(
        _request(extra_body={"temperature": 0.2}),
        _generation("openai-chat"),
    )

    fields = project_request_fields(
        prepared,
        api_format="openai-chat",
        schema_filename=None,
        provider_options_field="options",
    )

    assert fields == [
        "temperature=0.2",
        "rows may add or replace fields from options",
    ]


def test_parameter_lines_render_scalars_lists_and_empty_objects() -> None:
    """Residual extras show their wire paths: JSON spelling for booleans and null,
    compact JSON for scalar lists, {} for an empty object, dot paths for nesting."""
    lines = project_parameter_lines(
        {
            "extra_body": {
                "stream_flag": True,
                "stop": ["a", "b"],
                "metadata": {"trace": None},
                "empty": {},
            }
        },
        schema=None,
        schema_filename=None,
    )

    assert lines == [
        "stream_flag=true",
        'stop=["a","b"]',
        "metadata.trace=null",
        "empty={}",
    ]


def test_unstructured_json_mode_extras_show_their_literal_shape() -> None:
    """An unstructured recipe's JSON-mode extra is a visible field, not a collapsed
    schema reference."""
    prepared = registry.prepare_request(
        _request(extra_body={"response_format": {"type": "json_object"}}),
        _generation("openai-chat"),
    )

    assert project_request_fields(
        prepared, api_format="openai-chat", schema_filename=None
    ) == ["response_format.type=json_object"]


def test_projection_is_pure_lines_for_a_recorded_payload() -> None:
    """The same projection reads a prepared request or its recorded evidence: the
    preview list and the execution evidence can be compared line by line."""
    prepared = registry.prepare_request(
        _request(structured_output=True, schema=SCHEMA),
        _generation("openai-chat", max_output_tokens=64),
    )
    via_prepared = project_request_fields(
        prepared, api_format="openai-chat", schema_filename="answers.json"
    )
    via_evidence = project_parameter_lines(
        dict(prepared.parameters),
        schema=prepared.request.schema,
        schema_filename="answers.json",
    )

    assert via_prepared == via_evidence


def test_attachment_lines_stand_alone_for_evidence_reconstruction() -> None:
    prepared = registry.prepare_request(
        _request(file_parts=(_part("doc.pdf", "application/pdf"),)),
        _generation("openai-responses"),
    )

    assert project_attachment_lines(prepared) == ["file (doc.pdf, application/pdf)"]


def test_every_declared_fixed_field_is_actually_sent() -> None:
    """The contract's fixed request fields are a disclosure, not a wish: capture the
    serialized SDK body and check each declared field reaches the wire."""
    import json

    from genmaster.providers.openai import OpenAIConnector
    from tests.providers.test_sdk_transport import (
        _RESPONSES_PAYLOAD,
        _capturing_openai_client,
    )

    contract = registry.FORMATS["openai-responses"]
    assert contract.fixed_request_fields, "Responses must declare its fixed store policy"
    generation = _generation("openai-responses")
    prepared = registry.prepare_request(_request(), generation)
    captured: list = []
    connector = OpenAIConnector(
        generation=generation,
        api_key="key",
        client=_capturing_openai_client(_RESPONSES_PAYLOAD, captured),
    )

    connector.generate(prepared)

    body = json.loads(captured[0].content.decode())
    for key, value in contract.fixed_request_fields:
        assert body[key] == value


def test_fixed_request_fields_are_declared_per_format_and_mode() -> None:
    declared = {
        api_format: (
            contract.fixed_request_fields,
            contract.fixed_batch_request_fields,
        )
        for api_format, contract in registry.FORMATS.items()
    }
    assert declared == {
        # Gemini sync sends store: false; the generateContent batch line carries none.
        "gemini": ((("store", False),), ()),
        "openai-responses": ((("store", False),), ()),
        "openai-chat": ((), ()),
    }
