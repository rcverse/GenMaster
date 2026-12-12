from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from genmaster.errors import (
    ProviderAmbiguousError,
    ProviderPermanentError,
    ProviderResponseError,
    ProviderRetryableResponseError,
)
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.models import (
    GenerationFilePart,
    OutcomeKind,
    ProviderRequest,
    ProviderResponse,
)
from genmaster.providers.openai_compatible import OpenAICompatibleConnector, prepare_request
from tests.runs.test_execute import _create_project_and_run


def _generate(
    connector: OpenAICompatibleConnector, request: ProviderRequest
) -> ProviderResponse:
    # Dispatch consumes a prepared object; preparing with the connector's frozen
    # generation config mirrors the production path (registry prepare + generate).
    return connector.generate(prepare_request(request, connector.generation))


def _completion(
    *,
    content: Any = "hello",
    finish_reason: Any = "stop",
    refusal: Any = None,
    tool_calls: Any = None,
    model: Any = None,
    usage: Any = None,
) -> SimpleNamespace:
    """A Chat Completions object with one choice; keyword overrides model outcomes."""

    message = SimpleNamespace(content=content, refusal=refusal, tool_calls=tool_calls)
    choice = SimpleNamespace(message=message, finish_reason=finish_reason)
    return SimpleNamespace(id="chatcmpl-test", choices=[choice], model=model, usage=usage)


class _Completions:
    def __init__(self, response: SimpleNamespace | None = None) -> None:
        self.kwargs = None
        self._response = response or _completion()

    def create(self, **kwargs):
        self.kwargs = kwargs
        return self._response


class _FailingCompletions:
    def __init__(self, message: str = "bad request", status_code: int = 400) -> None:
        self._message = message
        self._status_code = status_code

    def create(self, **kwargs):
        del kwargs
        raise _ProviderStatusError(self._message, status_code=self._status_code)


class _RetryingCompletions:
    def create(self, **kwargs):
        del kwargs
        error = _ProviderStatusError("rate limited", status_code=429)
        error.response = type("Response", (), {"headers": {"Retry-After": "7"}})()
        raise error


class _TransportCompletions:
    def create(self, **kwargs):
        del kwargs
        raise ConnectionError("connection dropped after dispatch")


class _ProviderStatusError(RuntimeError):
    def __init__(self, message: str, *, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response: object | None = None


class _Chat:
    def __init__(self, completions=None) -> None:
        self.completions = completions or _Completions()


class _Client:
    def __init__(self, completions=None) -> None:
        self.chat = _Chat(completions=completions)


def test_openai_compatible_classifies_real_sdk_status_errors() -> None:
    # Pin classification against the locked SDK's real error classes; the homemade
    # stand-ins above cannot detect an SDK error-shape change.
    import httpx2
    import openai

    request = httpx2.Request("POST", "https://api.example.com/v1/chat/completions")
    cases: list[tuple[Exception, type[Exception]]] = [
        (
            openai.BadRequestError(
                "bad request", response=httpx2.Response(400, request=request), body=None
            ),
            ProviderPermanentError,
        ),
        (
            openai.RateLimitError(
                "rate limited",
                response=httpx2.Response(429, request=request, headers={"Retry-After": "7"}),
                body=None,
            ),
            ProviderRetryableResponseError,
        ),
        (
            openai.InternalServerError(
                "unavailable", response=httpx2.Response(503, request=request), body=None
            ),
            ProviderAmbiguousError,
        ),
        (
            openai.InternalServerError(
                "retry later",
                response=httpx2.Response(503, request=request, headers={"Retry-After": "120"}),
                body=None,
            ),
            ProviderRetryableResponseError,
        ),
    ]

    for error, expected_error in cases:

        class _SdkFailingCompletions:
            def create(self, **kwargs):
                del kwargs
                raise error

        connector = OpenAICompatibleConnector(
            generation=RecipeGenerationConfig(
                api_key_env="GEMINI_API_KEY",
                api_format="openai-chat", model="gpt-5.1"),
            api_key="key",
            client=_Client(completions=_SdkFailingCompletions()),
        )

        with pytest.raises(expected_error):
            _generate(
                connector,
                ProviderRequest(
                    job_id="0001",
                    request_text="row text",
                    structured_output=False,
                    schema=None,
                    system_instruction=None,
                    file_parts=(),
                    schema_mode="schema-in-request",
                ),
            )


def test_legacy_generation_setting_cannot_reach_openai_compatible_requests() -> None:
    legacy_option = "temper" "ature"
    client = _Client()
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig.model_validate(
            {
                "api_format": "openai-chat",
                "model": "gpt-5.1",
                legacy_option: 0.4,
                "max_output_tokens": 512,
            }
        ),
        api_key="key",
        client=client,
    )
    _generate(
        connector,
        ProviderRequest(
            job_id="0001",
            request_text="row text",
            structured_output=False,
            schema=None,
            system_instruction=None,
            file_parts=(),
            schema_mode="schema-in-request",
        ),
    )

    assert client.chat.completions.kwargs is not None
    assert legacy_option not in client.chat.completions.kwargs


def test_openai_compatible_passes_request_extra_body_through() -> None:
    client = _Client()
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            api_format="openai-chat",
            model="gpt-5.1",
        ),
        api_key="key",
        client=client,
    )
    _generate(
        connector,
        ProviderRequest(
            job_id="0001",
            request_text="row text",
            structured_output=False,
            schema=None,
            system_instruction=None,
            file_parts=(),
            extra_body={"temperature": 0.2},
            schema_mode="schema-in-request",
        ),
    )

    kwargs = client.chat.completions.kwargs
    assert kwargs is not None
    assert kwargs["extra_body"] == {"temperature": 0.2}


def test_openai_compatible_maps_thinking_level_to_reasoning_effort() -> None:
    """Contract v2: the shared thinking control reaches the chat request as
    reasoning_effort, verbatim (no closed enum, no normalization)."""

    for level in ("low", "none", "xhigh"):
        client = _Client()
        connector = OpenAICompatibleConnector(
            generation=RecipeGenerationConfig(
                           api_key_env="GEMINI_API_KEY",
                api_format="openai-chat",
                model="gpt-5.1",
                thinking_level=level,
            ),
            api_key="key",
            client=client,
        )
        _generate(
            connector,
            ProviderRequest(
                job_id="0001",
                request_text="row text",
                structured_output=False,
                schema=None,
                system_instruction=None,
                file_parts=(),
                schema_mode="schema-in-request",
            ),
        )

        kwargs = client.chat.completions.kwargs
        assert kwargs is not None
        assert kwargs["reasoning_effort"] == level


def test_openai_compatible_omits_reasoning_effort_when_thinking_is_unset() -> None:
    client = _Client()
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            api_format="openai-chat",
            model="gpt-5.1",
        ),
        api_key="key",
        client=client,
    )
    _generate(
        connector,
        ProviderRequest(
            job_id="0001",
            request_text="row text",
            structured_output=False,
            schema=None,
            system_instruction=None,
            file_parts=(),
            schema_mode="schema-in-request",
        ),
    )

    kwargs = client.chat.completions.kwargs
    assert kwargs is not None
    assert "reasoning_effort" not in kwargs


def test_openai_compatible_ignores_generation_config_extras() -> None:
    """The adapter sends the prepared request's extras, never the connector's own copy,
    so a reconstructed or overridden request cannot disagree with its evidence."""

    client = _Client()
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            api_format="openai-chat",
            model="gpt-5.1",
            extra_body={"temperature": 0.2},
        ),
        api_key="key",
        client=client,
    )
    _generate(
        connector,
        ProviderRequest(
            job_id="0001",
            request_text="row text",
            structured_output=False,
            schema=None,
            system_instruction=None,
            file_parts=(),
            schema_mode="schema-in-request",
        )
    )

    kwargs = client.chat.completions.kwargs
    assert kwargs is not None
    assert "extra_body" not in kwargs


def test_a_run_sends_the_extras_its_attempt_records(tmp_path: Path) -> None:
    """The end of the promise: one resolved extras dictionary reaches both the SDK call
    and the immutable attempt evidence for that job."""

    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    paths = RunPaths.for_root(run_root)
    config = read_yaml_file(paths.config_file)
    config["generation"]["api_format"] = "openai-chat"
    config["generation"]["model"] = "gpt-5.1"
    config["generation"]["extra_body"] = {"vendor_option": {"mode": "balanced"}}
    atomic_write_yaml(paths.config_file, config)

    client = _Client()
    connector = OpenAICompatibleConnector(
        # The connector's own copy is stale on purpose: the frozen recipe reached the
        # request, and the request is what the adapter must send.
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            api_format="openai-chat",
            model="gpt-5.1",
            extra_body={"vendor_option": {"mode": "default"}},
        ),
        api_key="key",
        client=client,
    )

    execute_run(run_root, connector, job_ids=["0001"])

    from genmaster.runs.storage import RunStorage

    payload = RunStorage(run_root).snapshot().attempts[("0001", "attempt_001")].request
    assert payload is not None
    kwargs = client.chat.completions.kwargs
    assert kwargs is not None
    assert kwargs["extra_body"] == {"vendor_option": {"mode": "balanced"}}
    assert payload["extra_body"] == kwargs["extra_body"]


def _structured_request_kwargs(*, strict_schema: bool) -> dict:
    client = _Client()
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            api_format="openai-chat",
            model="gpt-5.1",
            strict_schema=strict_schema,
        ),
        api_key="key",
        client=client,
    )
    _generate(
        connector,
        ProviderRequest(
            job_id="0001",
            request_text="row text",
            structured_output=True,
            schema={"type": "object", "properties": {"answer": {"type": "string"}}},
            system_instruction="system",
            file_parts=(),
            schema_mode="schema-in-request",
        ),
    )
    kwargs = client.chat.completions.kwargs
    assert kwargs is not None
    return kwargs


def test_openai_compatible_omits_strict_unless_the_operator_asked() -> None:
    json_schema = _structured_request_kwargs(strict_schema=False)["response_format"]["json_schema"]

    assert "strict" not in json_schema


def test_openai_compatible_sends_strict_when_the_operator_asked() -> None:
    json_schema = _structured_request_kwargs(strict_schema=True)["response_format"]["json_schema"]

    assert json_schema["strict"] is True


def test_openai_compatible_client_sets_finite_timeout_and_disables_sdk_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import openai

    captured: dict[str, object] = {}

    class _SdkClient:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    monkeypatch.setattr(openai, "OpenAI", _SdkClient)
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="secret-key",
    )

    connector.client

    assert isinstance(captured["timeout"], (int, float))
    assert captured["timeout"] > 0
    assert captured["max_retries"] == 0
    assert captured["api_key"] == "secret-key"


def test_openai_compatible_classifies_bad_request_as_permanent() -> None:
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="key",
        client=_Client(completions=_FailingCompletions()),
    )

    with pytest.raises(ProviderPermanentError, match="bad request"):
        _generate(
            connector,
            ProviderRequest(
                job_id="0001",
                request_text="row text",
                structured_output=False,
                schema=None,
                system_instruction=None,
                file_parts=(),
                schema_mode="schema-in-request",
            ),
        )


def _attachment_request(*parts: GenerationFilePart) -> ProviderRequest:
    return ProviderRequest(
        job_id="0001",
        request_text="row text",
        structured_output=False,
        schema=None,
        system_instruction=None,
        file_parts=parts,
        schema_mode="schema-in-request",
    )


def test_a_401_on_a_single_attachment_row_carries_no_file_support_claim(tmp_path: Path) -> None:
    path = tmp_path / "report.pdf"
    path.write_bytes(b"%PDF-1.4")
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="key",
        client=_Client(completions=_FailingCompletions("authentication failed", status_code=401)),
    )

    with pytest.raises(ProviderPermanentError) as exc_info:
        _generate(
            connector,
            _attachment_request(
                GenerationFilePart(
                    path=path, mime_type="application/pdf", display_name="report.pdf"
                ),
            ),
        )

    message = str(exc_info.value)
    assert "authentication failed" in message
    assert "report.pdf" in message
    assert "application/pdf" in message
    # Neutral context: a rejected key is not a file-support verdict.
    assert "may not support" not in message


def test_a_rejection_names_every_attachment_on_the_row(tmp_path: Path) -> None:
    first = tmp_path / "first.pdf"
    first.write_bytes(b"%PDF-1.4")
    second = tmp_path / "second.txt"
    second.write_bytes(b"notes")
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="key",
        client=_Client(completions=_FailingCompletions()),
    )

    with pytest.raises(ProviderPermanentError) as exc_info:
        _generate(
            connector,
            _attachment_request(
                GenerationFilePart(
                    path=first, mime_type="application/pdf", display_name="first.pdf"
                ),
                GenerationFilePart(
                    path=second, mime_type="text/plain", display_name="second.txt"
                ),
            ),
        )

    message = str(exc_info.value)
    assert "first.pdf" in message
    assert "application/pdf" in message
    assert "second.txt" in message
    assert "text/plain" in message
    assert "may not support" not in message


def test_a_rejection_without_attachments_carries_no_file_context() -> None:
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="key",
        client=_Client(completions=_FailingCompletions()),
    )

    with pytest.raises(ProviderPermanentError) as exc_info:
        _generate(connector, _attachment_request())

    assert "Attachments" not in str(exc_info.value)


def test_openai_compatible_rate_limit_reply_is_retryable() -> None:
    # A rate-limit reply is conventionally declined and is eligible for retry.
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="key",
        client=_Client(completions=_RetryingCompletions()),
    )

    with pytest.raises(ProviderRetryableResponseError, match="rate limited") as exc_info:
        _generate(
            connector,
            ProviderRequest(
                job_id="0001",
                request_text="row text",
                structured_output=False,
                schema=None,
                system_instruction=None,
                file_parts=(),
                schema_mode="schema-in-request",
            ),
        )
    assert exc_info.value.status_code == 429
    assert exc_info.value.retry_after == 7


@pytest.mark.parametrize(
    ("status_code", "retry_after", "expected_error"),
    [
        (429, None, ProviderRetryableResponseError),
        (429, "later", ProviderRetryableResponseError),
        (503, "120", ProviderRetryableResponseError),
        (503, None, ProviderAmbiguousError),
        (503, "later", ProviderAmbiguousError),
        (500, "1", ProviderAmbiguousError),
        (502, "1", ProviderAmbiguousError),
        (504, "1", ProviderAmbiguousError),
    ],
)
def test_openai_compatible_classifies_only_eligible_provider_replies(
    status_code: int,
    retry_after: str | None,
    expected_error: type[Exception],
) -> None:
    error = _ProviderStatusError("provider reply", status_code=status_code)
    headers = {"Retry-After": retry_after} if retry_after is not None else {}
    error.response = type("Response", (), {"headers": headers})()

    class _FailingStatusCompletions:
        def create(self, **kwargs):
            del kwargs
            raise error

    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="key",
        client=_Client(completions=_FailingStatusCompletions()),
    )
    request = ProviderRequest(
        job_id="0001",
        request_text="row text",
        structured_output=False,
        schema=None,
        system_instruction=None,
        file_parts=(),
        schema_mode="schema-in-request",
    )

    with pytest.raises(expected_error) as exc_info:
        _generate(connector, request)
    assert exc_info.value.__cause__ is error
    if isinstance(exc_info.value, ProviderRetryableResponseError):
        assert exc_info.value.status_code == status_code
        assert exc_info.value.retry_after == (120 if status_code == 503 else None)


def test_openai_compatible_post_connect_timeout_remains_ambiguous() -> None:
    import httpx2

    class _ReadTimeoutCompletions:
        def create(self, **kwargs):
            del kwargs
            raise httpx2.ReadTimeout("response timed out")

    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="key",
        client=_Client(completions=_ReadTimeoutCompletions()),
    )
    request = ProviderRequest(
        job_id="0001",
        request_text="row text",
        structured_output=False,
        schema=None,
        system_instruction=None,
        file_parts=(),
        schema_mode="schema-in-request",
    )

    with pytest.raises(ProviderAmbiguousError, match="response timed out"):
        _generate(connector, request)


def test_openai_compatible_does_not_classify_ambiguous_transport_as_retryable() -> None:
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="key",
        client=_Client(completions=_TransportCompletions()),
    )

    with pytest.raises(ProviderAmbiguousError, match="connection dropped"):
        _generate(
            connector,
            ProviderRequest(
                job_id="0001",
                request_text="row text",
                structured_output=False,
                schema=None,
                system_instruction=None,
                file_parts=(),
                schema_mode="schema-in-request",
            ),
        )


def _compatible_connector(response: SimpleNamespace) -> OpenAICompatibleConnector:
    return OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="key",
        client=_Client(completions=_Completions(response)),
    )


def _plain_request() -> ProviderRequest:
    return ProviderRequest(
        job_id="0001",
        request_text="row text",
        structured_output=False,
        schema=None,
        system_instruction=None,
        file_parts=(),
        schema_mode="schema-in-request",
    )


def test_stop_with_usable_content_is_an_ordinary_success() -> None:
    response = _generate(_compatible_connector(_completion()), _plain_request())

    assert response.text == "hello"
    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.COMPLETED
    assert response.outcome.status == "stop"
    assert response.outcome.response_id == "chatcmpl-test"


def test_length_with_partial_text_is_incomplete_not_a_success() -> None:
    response = _generate(_compatible_connector(
        _completion(content="partial ans", finish_reason="length")
    ), _plain_request())

    assert response.text == "partial ans"
    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.INCOMPLETE
    assert response.outcome.status == "length"


def test_content_filter_is_refused_not_a_success() -> None:
    response = _generate(_compatible_connector(
        _completion(content="partial", finish_reason="content_filter")
    ), _plain_request())

    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.REFUSED
    assert response.outcome.status == "content_filter"


def test_a_tool_call_result_is_unsupported_even_when_accompanied_by_text() -> None:
    tool_calls = [SimpleNamespace(id="call-1", type="function")]
    response = _generate(_compatible_connector(
        _completion(
            content="let me call a tool",
            finish_reason="tool_calls",
            tool_calls=tool_calls,
        )
    ), _plain_request())

    assert response.text == "let me call a tool"
    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.UNSUPPORTED
    assert response.outcome.status == "tool_calls"


def test_a_message_refusal_is_refused_even_when_the_finish_reason_is_stop() -> None:
    response = _generate(_compatible_connector(
        _completion(content="", refusal="I cannot help with that.")
    ), _plain_request())

    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.REFUSED
    assert response.outcome.detail == "I cannot help with that."


def test_an_unrecognized_finish_reason_is_incomplete_not_implied_success() -> None:
    response = _generate(_compatible_connector(
        _completion(content="hello", finish_reason="eos")
    ), _plain_request())

    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.INCOMPLETE
    assert response.outcome.status == "eos"
    assert response.outcome.detail is not None
    assert "eos" in response.outcome.detail


def test_a_chat_completion_reports_served_model_and_canonical_usage() -> None:
    response = _generate(_compatible_connector(_completion(
        model="other-model",
        usage=SimpleNamespace(
            prompt_tokens=11,
            completion_tokens=13,
            completion_tokens_details=SimpleNamespace(reasoning_tokens=2),
        ),
    )), _plain_request())

    assert response.provider_report == {
        "served_model": "other-model",
        "usage": {"input_tokens": 11, "output_tokens": 13, "reasoning_tokens": 2},
    }


def test_a_chat_completion_without_usage_reports_no_usage_key() -> None:
    # Absent usage stays unavailable; the report must not zero-fill it.
    response = _generate(_compatible_connector(_completion(model="other-model")),
                         _plain_request())

    assert response.provider_report == {"served_model": "other-model"}


def test_a_missing_finish_reason_is_a_provider_response_error() -> None:
    with pytest.raises(ProviderResponseError, match="finish_reason"):
        _generate(_compatible_connector(_completion(finish_reason=None)), _plain_request())


def test_empty_choices_are_a_provider_response_error_not_an_index_error() -> None:
    with pytest.raises(ProviderResponseError, match="choices"):
        _generate(
            _compatible_connector(SimpleNamespace(id="chatcmpl-test", choices=[])),
            _plain_request(),
        )


def test_a_missing_message_is_a_provider_response_error() -> None:
    response = SimpleNamespace(
        id="chatcmpl-test",
        choices=[SimpleNamespace(message=None, finish_reason="stop")],
    )

    with pytest.raises(ProviderResponseError, match="message"):
        _generate(_compatible_connector(response), _plain_request())


def _file_request_kwargs(tmp_path: Path, name: str, data: bytes, mime_type: str) -> dict:
    """Shapes confirmed against live OpenAI docs 2026-08-21 (api-reference/chat/create):
    file parts are {"type":"file","file":{filename,file_data}} and images are
    {"type":"image_url","image_url":{"url"}} with a base64 data URL. The flat
    {"type":"input_file",...} form belongs to the Responses API, not this one.
    """

    path = tmp_path / name
    path.write_bytes(data)
    client = _Client()
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="key",
        client=client,
    )
    _generate(
        connector,
        ProviderRequest(
            job_id="0001",
            request_text="row text",
            structured_output=False,
            schema=None,
            system_instruction="system",
            file_parts=(GenerationFilePart(path=path, mime_type=mime_type, display_name=name),),
            schema_mode="schema-in-request",
        ),
    )
    kwargs = client.chat.completions.kwargs
    assert kwargs is not None
    return kwargs


def test_an_image_attachment_becomes_an_image_url_part(tmp_path: Path) -> None:
    import base64

    kwargs = _file_request_kwargs(tmp_path, "chart.png", b"\x89PNG\r\n", "image/png")
    content = kwargs["messages"][-1]["content"]
    encoded = base64.b64encode(b"\x89PNG\r\n").decode("ascii")

    assert content[0] == {"type": "text", "text": "row text"}
    assert content[1] == {
        "type": "image_url",
        "image_url": {"url": f"data:image/png;base64,{encoded}"},
    }


def test_a_non_image_attachment_becomes_a_file_part(tmp_path: Path) -> None:
    import base64

    kwargs = _file_request_kwargs(tmp_path, "report.pdf", b"%PDF-1.4", "application/pdf")
    content = kwargs["messages"][-1]["content"]
    encoded = base64.b64encode(b"%PDF-1.4").decode("ascii")

    assert content[1] == {
        "type": "file",
        "file": {
            "filename": "report.pdf",
            "file_data": f"data:application/pdf;base64,{encoded}",
        },
    }


def test_a_request_without_file_parts_still_sends_plain_string_content() -> None:
    client = _Client()
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="key",
        client=client,
    )
    _generate(
        connector,
        ProviderRequest(
            job_id="0001",
            request_text="row text",
            structured_output=False,
            schema=None,
            system_instruction="system",
            file_parts=(),
            schema_mode="schema-in-request",
        )
    )

    kwargs = client.chat.completions.kwargs
    assert kwargs is not None
    assert kwargs["messages"] == [
        {"role": "system", "content": "system"},
        {"role": "user", "content": "row text"},
    ]


def test_a_provider_rejection_of_an_attachment_names_the_file(tmp_path: Path) -> None:
    path = tmp_path / "report.pdf"
    path.write_bytes(b"%PDF-1.4")
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="key",
        client=_Client(completions=_FailingCompletions()),
    )

    with pytest.raises(ProviderPermanentError) as exc_info:
        _generate(
            connector,
            ProviderRequest(
                job_id="0001",
                request_text="row text",
                structured_output=False,
                schema=None,
                system_instruction="system",
                file_parts=(
                    GenerationFilePart(
                        path=path,
                        mime_type="application/pdf",
                        display_name="report.pdf",
                    ),
                ),
                schema_mode="schema-in-request",
            ),
        )

    assert "report.pdf" in str(exc_info.value)
    assert "application/pdf" in str(exc_info.value)
    # Neutral context: the error is the provider's, not a file-support verdict.
    assert "may not support" not in str(exc_info.value)


def test_a_provider_rejection_with_multiple_attachments_names_each_file(tmp_path: Path) -> None:
    first = tmp_path / "first.pdf"
    first.write_bytes(b"%PDF-1.4")
    second = tmp_path / "second.txt"
    second.write_bytes(b"notes")
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="key",
        client=_Client(completions=_FailingCompletions()),
    )

    with pytest.raises(ProviderPermanentError) as exc_info:
        _generate(
            connector,
            ProviderRequest(
                job_id="0001",
                request_text="row text",
                structured_output=False,
                schema=None,
                system_instruction="system",
                file_parts=(
                    GenerationFilePart(
                        path=first, mime_type="application/pdf", display_name="first.pdf"
                    ),
                    GenerationFilePart(
                        path=second, mime_type="text/plain", display_name="second.txt"
                    ),
                ),
                schema_mode="schema-in-request",
            ),
        )

    message = str(exc_info.value)
    assert "first.pdf" in message
    assert "application/pdf" in message
    assert "second.txt" in message
    assert "text/plain" in message
    assert "may not support" not in message


@pytest.mark.parametrize(
    ("base_url", "expected"),
    [(None, "https://api.openai.com/v1/"), ("http://127.0.0.1:8765/v1", "http://127.0.0.1:8765/v1/")],
)
def test_openai_compatible_client_ignores_an_environment_base_url(
    monkeypatch: pytest.MonkeyPatch, base_url: str | None, expected: str
) -> None:
    """Without a recipe base URL the format's default is OpenAI, not OPENAI_BASE_URL."""

    monkeypatch.setenv("OPENAI_BASE_URL", "https://elsewhere.example/v1")
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="local-model", base_url=base_url
        ),
        api_key="secret-key",
    )

    assert str(connector.client.base_url) == expected
