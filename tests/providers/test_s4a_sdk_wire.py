"""Schema-mode serialization through installed SDKs without network access."""

import json

import httpx2
import pytest

from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.models import ProviderRequest
from genmaster.providers.registry import prepare_request
from tests.providers.test_sdk_transport import (
    _CHAT_PAYLOAD,
    _RESPONSES_PAYLOAD,
    _capturing_openai_client,
)

SCHEMA = {"type": "object", "properties": {"answer": {"type": "string"}}}


@pytest.mark.parametrize("mode", ["schema-in-request", "schema-in-prompt"])
@pytest.mark.parametrize("api_format", ["openai-chat", "openai-responses", "gemini"])
def test_sdk_schema_mode_body(api_format, mode):
    # Rendering itself has exact-byte tests in runs/test_s4a_schema_modes.py.
    instructions = "Instructions."
    if mode == "schema-in-prompt":
        instructions += (
            "\n\nRespond with only a JSON object that matches this JSON Schema:\n"
            + json.dumps(SCHEMA, separators=(",", ":"))
        )
    request = ProviderRequest(
        job_id="1",
        request_text="row",
        structured_output=True,
        schema=SCHEMA,
        system_instruction=instructions,
        file_parts=(),
        schema_mode=mode,
    )
    generation = RecipeGenerationConfig(
        api_key_env="GEMINI_API_KEY",
        api_format=api_format, model="dummy")
    captured = []
    if api_format == "gemini":
        from google.genai import Client, types

        from genmaster.providers.gemini import GeminiConnector

        def handler(request):
            captured.append(request)
            return httpx2.Response(
                200,
                json={
                    "id": "i",
                    "status": "completed",
                    "steps": [
                        {"type": "model_output", "content": [{"type": "text", "text": "{}"}]}
                    ],
                },
            )

        client = Client(
            api_key="dummy",
            http_options=types.HttpOptions(
                base_url="https://example.test",
                client_args={"transport": httpx2.MockTransport(handler)},
            ),
        )
        connector = GeminiConnector(generation=generation, api_key="dummy", client=client)
    elif api_format == "openai-chat":
        from genmaster.providers.openai_compatible import OpenAICompatibleConnector

        connector = OpenAICompatibleConnector(
            generation=generation,
            api_key="dummy",
            client=_capturing_openai_client(_CHAT_PAYLOAD, captured),
        )
    else:
        from genmaster.providers.openai import OpenAIConnector

        connector = OpenAIConnector(
            generation=generation,
            api_key="dummy",
            client=_capturing_openai_client(_RESPONSES_PAYLOAD, captured),
        )
    prepared = prepare_request(request, generation)
    connector.generate(prepared)
    body = json.loads(captured[0].content)
    if api_format == "openai-chat":
        assert body["messages"][0]["content"] == instructions
        schema_field = body.get("response_format")
    elif api_format == "openai-responses":
        assert body["instructions"] == instructions
        schema_field = body.get("text", {}).get("format")
    else:
        assert body["system_instruction"] == instructions
        schema_field = body.get("response_format")
    assert (schema_field is not None) == (mode == "schema-in-request")
    for key, value in prepared.parameters.items():
        assert body[key] == value
    assert len(captured) == 1
