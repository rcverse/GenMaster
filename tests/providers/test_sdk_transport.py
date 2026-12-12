"""Transport guarantees asserted against the real installed SDKs.

The per-provider tests monkeypatch each SDK constructor, so they prove GenMaster
passes the right kwargs but not that the SDK still accepts them. These do the
other half: they build the genuine client objects. Constructing a client opens
no connection, so this costs nothing and contacts nobody.

The serialized-body tests go one step further: kwarg capture alone cannot prove
what reached the wire — the SDK merges extra_body into the JSON body and may
rename or drop fields — so they run the real SDKs over a mocked HTTP transport
and inspect the serialized request body.
"""

from __future__ import annotations

import json
from typing import Any

import httpx2
import pytest

from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.models import (
    ProviderRequest,
)


def test_openai_client_disables_sdk_retries_and_takes_a_finite_timeout() -> None:
    import openai

    client = openai.OpenAI(
        api_key="key",
        base_url="http://127.0.0.1:8765/v1",
        timeout=30.0,
        max_retries=0,
    )

    assert client.max_retries == 0
    assert client.timeout == 30.0


def test_gemini_http_options_disable_sdk_retries_and_take_a_finite_timeout(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.project.models import RecipeGenerationConfig
    from genmaster.providers.gemini import GeminiConnector

    connector = GeminiConnector(
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            model="gemini-2.5-flash",
            base_url="http://127.0.0.1:8765",
        ),
        api_key="key",
    )
    monkeypatch.setenv("GOOGLE_GENAI_API_VERSION", "v1")
    client = connector.client
    http_options = client._api_client._http_options
    interactions_retry = client.interactions.sdk_configuration.retry_config

    assert http_options.retry_options.attempts == 0
    assert interactions_retry.max_retries == 0
    assert http_options.timeout == GeminiConnector.SDK_TIMEOUT_MILLISECONDS
    assert http_options.api_version == "v1beta"


def test_gemini_client_is_never_visible_before_sdk_retries_are_disabled() -> None:
    """Concurrent workers share one connector, and the SDK fixes the Interactions retry
    count on first access. A worker that sees the client at any moment must find no
    SDK retries, or a provider 500 is sent twice."""

    from genmaster.providers.gemini import GeminiConnector

    seen: list[int] = []

    class Observed(GeminiConnector):
        def __setattr__(self, name: str, value: Any) -> None:
            super().__setattr__(name, value)
            if name == "_client" and value is not None:
                # What a concurrent worker can do the moment the client is visible.
                seen.append(value.interactions.sdk_configuration.retry_config.max_retries)

    connector = Observed(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            model="gemini-2.5-flash",
            base_url="http://127.0.0.1:8765",
        ),
        api_key="key",
    )
    connector.client

    assert seen == [0]


# --- Serialized bodies: the SDK receives exactly the prepared values -------------


def _provider_request(**overrides: Any) -> ProviderRequest:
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


_SCHEMA = {"type": "object", "properties": {"answer": {"type": "string"}}}


def _capturing_openai_client(payload: dict, captured: list) -> Any:
    import openai

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append(request)
        return httpx2.Response(200, json=payload)

    return openai.OpenAI(
        api_key="key",
        http_client=httpx2.Client(transport=httpx2.MockTransport(handler)),
        max_retries=0,
    )


_RESPONSES_PAYLOAD = {
    "id": "resp-1",
    "object": "response",
    "created_at": 0,
    "model": "gpt-5.6",
    "status": "completed",
    "output": [
        {
            "type": "message",
            "id": "msg-1",
            "role": "assistant",
            "status": "completed",
            "content": [{"type": "output_text", "text": "hello", "annotations": []}],
        }
    ],
}

_CHAT_PAYLOAD = {
    "id": "chatcmpl-1",
    "object": "chat.completion",
    "created": 0,
    "model": "example-model",
    "choices": [
        {
            "index": 0,
            "message": {"role": "assistant", "content": "hello"},
            "finish_reason": "stop",
        }
    ],
}


def test_openai_responses_body_carries_exactly_the_prepared_parameters() -> None:
    from genmaster.providers.openai import OpenAIConnector, prepare_request

    captured: list = []
    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        api_format="openai-responses",
        model="gpt-5.6",
        max_output_tokens=512,
        thinking_level="high",
        strict_schema=True,
    )
    request = _provider_request(
        structured_output=True,
        schema=_SCHEMA,
        system_instruction="system",
        # Cache knobs are pass-through extras in v2: the native key/options are
        # consumed into real parameters.
        extra_body={
            "service_tier": "flex",
            "temperature": 0.2,
            "prompt_cache_key": "cache-a",
            "prompt_cache_options": {"ttl": "30m"},
        },
    )
    prepared = prepare_request(request, generation)
    connector = OpenAIConnector(
        generation=generation,
        api_key="key",
        client=_capturing_openai_client(_RESPONSES_PAYLOAD, captured),
    )

    connector.generate(prepared)

    body = json.loads(captured[0].content.decode())
    # Every prepared parameter is in the serialized body; extras merge at top level.
    for key, value in prepared.parameters.items():
        if key == "extra_body":
            for extra_key, extra_value in value.items():
                assert body[extra_key] == extra_value
        else:
            assert body[key] == value
    assert body["service_tier"] == "flex"
    assert body["temperature"] == 0.2
    assert body["text"]["format"]["strict"] is True
    assert body["prompt_cache_key"] == "cache-a"
    assert body["prompt_cache_options"] == {"ttl": "30m"}
    # Content and identity are GenMaster-owned, not extras-overridable.
    assert body["model"] == "gpt-5.6"
    assert body["input"] == "row text"
    assert body["instructions"] == "system"
    assert body["store"] is False


def test_openai_compatible_chat_body_carries_exactly_the_prepared_parameters() -> None:
    from genmaster.providers.openai_compatible import (
        OpenAICompatibleConnector,
        prepare_request,
    )

    captured: list = []
    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        api_format="openai-chat",
        model="example-model",
        max_output_tokens=256,
        strict_schema=True,
    )
    request = _provider_request(
        structured_output=True,
        schema=_SCHEMA,
        system_instruction="system",
        extra_body={"temperature": 0.2},
    )
    prepared = prepare_request(request, generation)
    connector = OpenAICompatibleConnector(
        generation=generation,
        api_key="key",
        client=_capturing_openai_client(_CHAT_PAYLOAD, captured),
    )

    connector.generate(prepared)

    body = json.loads(captured[0].content.decode())
    for key, value in prepared.parameters.items():
        if key == "extra_body":
            for extra_key, extra_value in value.items():
                assert body[extra_key] == extra_value
        else:
            assert body[key] == value
    assert body["max_tokens"] == 256
    assert body["response_format"]["json_schema"]["strict"] is True
    assert body["temperature"] == 0.2
    assert body["messages"] == [
        {"role": "system", "content": "system"},
        {"role": "user", "content": "row text"},
    ]


def test_openai_compatible_chat_body_carries_reasoning_effort() -> None:
    """The v2 thinking mapping reaches the wire: reasoning_effort is a real
    chat.completions.create parameter, so the serialized body carries it."""

    from genmaster.providers.openai_compatible import (
        OpenAICompatibleConnector,
        prepare_request,
    )

    captured: list = []
    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        api_format="openai-chat",
        model="example-model",
        thinking_level="xhigh",
    )
    prepared = prepare_request(_provider_request(), generation)
    connector = OpenAICompatibleConnector(
        generation=generation,
        api_key="key",
        client=_capturing_openai_client(_CHAT_PAYLOAD, captured),
    )

    connector.generate(prepared)

    body = json.loads(captured[0].content.decode())
    assert body["reasoning_effort"] == "xhigh"


def test_openai_responses_body_composes_operator_containers_with_curated_children() -> None:
    """The §4 merge, proven on the wire: the operator's text.verbosity survives beside
    GenMaster's text.format, extras reasoning.effort lands when curated thinking is
    unset, and only residual unknowns travel via extra_body."""

    from genmaster.providers.openai import OpenAIConnector, prepare_request

    captured: list = []
    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        api_format="openai-responses",
        model="gpt-5.6",
        max_output_tokens=4096,
    )
    request = _provider_request(
        structured_output=True,
        schema=_SCHEMA,
        extra_body={
            "reasoning": {"effort": "none"},
            "text": {"verbosity": "low"},
            "service_tier": "flex",
        },
    )
    prepared = prepare_request(request, generation)
    connector = OpenAIConnector(
        generation=generation,
        api_key="key",
        client=_capturing_openai_client(_RESPONSES_PAYLOAD, captured),
    )

    connector.generate(prepared)

    body = json.loads(captured[0].content.decode())
    assert body["reasoning"] == {"effort": "none"}
    assert body["text"]["verbosity"] == "low"
    assert body["text"]["format"]["type"] == "json_schema"
    assert body["text"]["format"]["schema"] == _SCHEMA
    assert body["max_output_tokens"] == 4096
    assert body["service_tier"] == "flex"


def test_openai_compatible_chat_body_consumes_native_extras() -> None:
    """Seed, one native budget spelling and extras effort serialize as first-class
    body fields (real SDK parameters), while unknowns still merge via extra_body."""

    from genmaster.providers.openai_compatible import (
        OpenAICompatibleConnector,
        prepare_request,
    )

    captured: list = []
    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        api_format="openai-chat",
        model="example-model",
    )
    request = _provider_request(
        extra_body={
            "seed": 42,
            "max_completion_tokens": 640,
            "reasoning_effort": "none",
            "temperature": 0.2,
        },
    )
    prepared = prepare_request(request, generation)
    connector = OpenAICompatibleConnector(
        generation=generation,
        api_key="key",
        client=_capturing_openai_client(_CHAT_PAYLOAD, captured),
    )

    connector.generate(prepared)

    body = json.loads(captured[0].content.decode())
    assert body["seed"] == 42
    assert body["max_completion_tokens"] == 640
    assert body["reasoning_effort"] == "none"
    assert body["temperature"] == 0.2


def test_gemini_interactions_body_carries_exactly_the_prepared_parameters() -> None:
    from google.genai import Client, types

    from genmaster.providers.gemini import GeminiConnector, prepare_request

    captured: list = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append(request)
        return httpx2.Response(
            200,
            json={
                "id": "int-1",
                "status": "completed",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "text", "text": "hello"}],
                    }
                ],
            },
        )

    client = Client(
        api_key="key",
        http_options=types.HttpOptions(
            base_url="https://example.test",
            client_args={"transport": httpx2.MockTransport(handler)},
        ),
    )
    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        model="gemini-2.5-flash", max_output_tokens=64, thinking_level="low"
    )
    request = _provider_request(
        structured_output=True, schema=_SCHEMA, system_instruction="system"
    )
    prepared = prepare_request(request, generation)
    connector = GeminiConnector(generation=generation, api_key="key", client=client)

    connector.generate(prepared)

    body = json.loads(captured[0].content.decode())
    for key, value in prepared.parameters.items():
        assert body[key] == value
    assert body["generation_config"] == {"max_output_tokens": 64, "thinking_level": "low"}
    assert body["response_format"] == [
        {"type": "text", "mime_type": "application/json", "schema": _SCHEMA}
    ]
    assert body["model"] == "gemini-2.5-flash"
    assert body["input"] == "row text"
    assert body["system_instruction"] == "system"
    assert body["store"] is False


def test_gemini_interactions_body_composes_extras_without_container_replacement() -> None:
    """Extras children and curated children reach the wire in one fresh container."""

    from google.genai import Client, types

    from genmaster.providers.gemini import GeminiConnector, prepare_request

    captured: list = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append(request)
        return httpx2.Response(
            200,
            json={
                "id": "int-1",
                "status": "completed",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "text", "text": "hello"}],
                    }
                ],
            },
        )

    client = Client(
        api_key="key",
        http_options=types.HttpOptions(
            base_url="https://example.test",
            client_args={"transport": httpx2.MockTransport(handler)},
        ),
    )
    operator_extras = {
        "generation_config": {"temperature": 0.2, "stop_sequences": ["END"]},
        "service_tier": "flex",
        "vendor_option": {"mode": "fast"},
    }
    original_extras = json.loads(json.dumps(operator_extras))
    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        model="gemini-2.5-flash",
        max_output_tokens=64,
        thinking_level="low",
        extra_body=json.loads(json.dumps(operator_extras)),
    )
    request = _provider_request(extra_body=operator_extras)
    prepared = prepare_request(request, generation)
    connector = GeminiConnector(generation=generation, api_key="key", client=client)

    connector.generate(prepared)

    body = json.loads(captured[0].content.decode())
    for key, value in prepared.parameters.items():
        if key == "extra_body":
            for extra_key, extra_value in value.items():
                assert body[extra_key] == extra_value
        else:
            assert body[key] == value
    assert body["generation_config"] == {
        "temperature": 0.2,
        "stop_sequences": ["END"],
        "max_output_tokens": 64,
        "thinking_level": "low",
    }
    assert body["service_tier"] == "flex"
    assert body["vendor_option"] == {"mode": "fast"}
    assert operator_extras == original_extras
    assert generation.extra_body == original_extras


def test_gemini_prompt_mode_json_response_format_body_is_exact() -> None:
    """The one admitted schema-free JSON mechanism carries no schema through extras."""

    from google.genai import Client, types

    from genmaster.providers.gemini import GeminiConnector, prepare_request

    captured: list = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append(request)
        return httpx2.Response(
            200,
            json={
                "id": "int-1",
                "status": "completed",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "text", "text": "{}"}],
                    }
                ],
            },
        )

    client = Client(
        api_key="key",
        http_options=types.HttpOptions(
            base_url="https://example.test",
            client_args={"transport": httpx2.MockTransport(handler)},
        ),
    )
    response_format = [{"type": "text", "mime_type": "application/json"}]
    generation = RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", model="gemini-2.5-flash")
    request = _provider_request(
        structured_output=True,
        schema_mode="schema-in-prompt",
        schema=_SCHEMA,
        extra_body={"response_format": response_format},
    )
    prepared = prepare_request(request, generation)
    connector = GeminiConnector(generation=generation, api_key="key", client=client)

    connector.generate(prepared)

    body = json.loads(captured[0].content.decode())
    assert body["response_format"] == response_format
    assert "schema" not in body["response_format"][0]
    assert "response_mime_type" not in body
    for key, value in prepared.parameters.items():
        if key == "extra_body":
            for extra_key, extra_value in value.items():
                assert body[extra_key] == extra_value
        else:
            assert body[key] == value


def test_gemini_body_merge_carries_a_composed_generation_config() -> None:
    """GenMaster composes curated and extras children into one generation_config and
    sends it through extra_body; the wire carries every child, known or not."""

    from google.genai import Client, types

    captured: list = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        captured.append(json.loads(request.content.decode()))
        return httpx2.Response(
            200,
            json={
                "id": "int-1",
                "status": "completed",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "text", "text": "hello"}],
                    }
                ],
            },
        )

    client = Client(
        api_key="key",
        http_options=types.HttpOptions(
            base_url="https://example.test",
            client_args={"transport": httpx2.MockTransport(handler)},
        ),
    )
    common = {"model": "gemini-2.5-flash", "input": "row text", "store": False}
    client.interactions.create(
        **common,
        extra_body={
            "generation_config": {
                "thinking_level": "low",
                "temperature": 0.2,
                "future_knob": 1,
            }
        },
    )

    assert captured[0]["generation_config"] == {
        "thinking_level": "low",
        "temperature": 0.2,
        "future_knob": 1,
    }
