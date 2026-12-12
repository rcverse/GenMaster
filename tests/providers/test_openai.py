from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from genmaster.errors import (
    ProviderAmbiguousError,
    ProviderPermanentError,
    ProviderRetryableResponseError,
    ProviderTransientError,
)
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.models import (
    GenerationFilePart,
    OutcomeKind,
    PreparedRequest,
    ProviderRequest,
)
from genmaster.providers.openai import OpenAIConnector, prepare_request
from tests.runs.test_execute import _create_project_and_run


def _response(**overrides: Any) -> SimpleNamespace:
    """A completed Responses API object; overrides model other provider outcomes."""

    values: dict[str, Any] = {
        "status": "completed",
        "id": "resp-test",
        "output": [],
        "incomplete_details": None,
        "output_text": "hello",
        "model": None,
        "usage": None,
        "reasoning": None,
        "text": None,
        "max_output_tokens": None,
        "temperature": None,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


class _Responses:
    def __init__(self, response: SimpleNamespace | None = None) -> None:
        self.kwargs = None
        self._response = response or _response()

    def create(self, **kwargs):
        self.kwargs = kwargs
        return self._response


class _FailingResponses:
    def __init__(self, message: str = "bad request", status_code: int = 400) -> None:
        self._message = message
        self._status_code = status_code

    def create(self, **kwargs):
        del kwargs
        raise _ProviderStatusError(self._message, status_code=self._status_code)


class _RetryingResponses:
    def create(self, **kwargs):
        del kwargs
        error = _ProviderStatusError("rate limited", status_code=429)
        error.response = type("Response", (), {"headers": {"Retry-After": "7"}})()
        raise error


class _TransportResponses:
    def create(self, **kwargs):
        del kwargs
        raise ConnectionError("connection dropped after dispatch")


class _ProviderStatusError(RuntimeError):
    def __init__(self, message: str, *, status_code: int) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response: object | None = None


class _Client:
    def __init__(self, responses=None) -> None:
        self.responses = responses or _Responses()


def _request(**overrides) -> ProviderRequest:
    values = {
        "job_id": "0001",
        "schema_mode": "schema-in-request",
        "request_text": "row text",
        "structured_output": False,
        "schema": None,
        "system_instruction": None,
        "file_parts": (),
    }
    values.update(overrides)
    return ProviderRequest(**values)  # type: ignore[arg-type]


def _prepared(
    request: ProviderRequest, generation: RecipeGenerationConfig | None = None
) -> PreparedRequest:
    return prepare_request(request, generation or _generation())


def _generate(client: _Client, generation: RecipeGenerationConfig, request=None) -> dict:
    # Dispatch consumes a prepared object; preparing with the connector's frozen
    # generation config mirrors the production path (registry prepare + generate).
    OpenAIConnector(generation=generation, api_key="key", client=client).generate(
        prepare_request(request or _request(), generation)
    )
    kwargs = client.responses.kwargs
    assert kwargs is not None
    return kwargs


def _generation(**overrides) -> RecipeGenerationConfig:
    return RecipeGenerationConfig(
        api_format="openai-responses", model="gpt-5.6", **overrides  # type: ignore[arg-type]
    )


def test_openai_sends_model_input_instructions_and_no_store() -> None:
    client = _Client()
    _generate(
        client,
        _generation(),
        _request(system_instruction="system"),
    )

    kwargs = client.responses.kwargs
    assert kwargs is not None
    assert kwargs["model"] == "gpt-5.6"
    assert kwargs["input"] == "row text"
    assert kwargs["instructions"] == "system"
    assert kwargs["store"] is False


def test_openai_maps_thinking_level_to_reasoning_effort() -> None:
    kwargs = _generate(_Client(), _generation(thinking_level="high"))

    assert kwargs["reasoning"] == {"effort": "high"}


def test_openai_sends_max_output_tokens() -> None:
    kwargs = _generate(_Client(), _generation(max_output_tokens=512))

    assert kwargs["max_output_tokens"] == 512


def test_openai_sends_json_schema_via_text_format() -> None:
    kwargs = _generate(
        _Client(),
        _generation(),
        _request(
            structured_output=True,
            schema={"type": "object", "properties": {"answer": {"type": "string"}}},
        ),
    )

    text = kwargs["text"]
    assert text["format"]["type"] == "json_schema"
    assert text["format"]["name"] == "genmaster_output"
    assert text["format"]["schema"] == {
        "type": "object",
        "properties": {"answer": {"type": "string"}},
    }
    assert "strict" not in text["format"]


def test_openai_sends_strict_only_when_the_operator_asked() -> None:
    kwargs = _generate(
        _Client(),
        _generation(strict_schema=True),
        _request(
            structured_output=True,
            schema={"type": "object", "properties": {"answer": {"type": "string"}}},
        ),
    )

    assert kwargs["text"]["format"]["strict"] is True


def test_openai_passes_request_extra_body_through() -> None:
    kwargs = _generate(
        _Client(),
        _generation(),
        _request(extra_body={"service_tier": "flex"}),
    )

    assert kwargs["extra_body"] == {"service_tier": "flex"}


def test_openai_omits_extra_body_when_the_request_has_none() -> None:
    kwargs = _generate(_Client(), _generation())

    assert "extra_body" not in kwargs


def test_openai_ignores_generation_config_extras() -> None:
    """The adapter sends the prepared request's extras, never the connector's own copy,
    so a reconstructed or overridden request cannot disagree with its evidence."""

    kwargs = _generate(
        _Client(),
        _generation(extra_body={"service_tier": "flex"}),
        _request(extra_body={"temperature": 0.2}),
    )

    assert kwargs["extra_body"] == {"temperature": 0.2}


def test_a_run_sends_the_extras_its_attempt_records(tmp_path: Path) -> None:
    """The end of the promise: one resolved extras dictionary reaches both the SDK call
    and the immutable attempt evidence for that job."""

    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_project_and_run(tmp_path, structured_output=False, run_type="production")
    paths = RunPaths.for_root(run_root)
    config = read_yaml_file(paths.config_file)
    config["generation"]["api_format"] = "openai-responses"
    config["generation"]["model"] = "gpt-5.6"
    config["generation"]["extra_body"] = {"service_tier": "flex"}
    atomic_write_yaml(paths.config_file, config)

    client = _Client()
    connector = OpenAIConnector(
        # The connector's own copy is stale on purpose: the frozen recipe reached the
        # request, and the request is what the adapter must send.
        generation=_generation(extra_body={"service_tier": "default"}),
        api_key="key",
        client=client,
    )

    execute_run(run_root, connector, job_ids=["0001"])

    from genmaster.runs.storage import RunStorage

    payload = RunStorage(run_root).snapshot().attempts[("0001", "attempt_001")].request
    assert payload is not None
    assert client.responses.kwargs is not None
    assert client.responses.kwargs["extra_body"] == {"service_tier": "flex"}
    assert payload["extra_body"] == client.responses.kwargs["extra_body"]


def test_an_image_attachment_becomes_an_input_image_part(tmp_path: Path) -> None:
    import base64

    path = tmp_path / "chart.png"
    path.write_bytes(b"\x89PNG\r\n")
    kwargs = _generate(
        _Client(),
        _generation(),
        _request(
            file_parts=(
                GenerationFilePart(path=path, mime_type="image/png", display_name="chart.png"),
            )
        ),
    )

    content = kwargs["input"][0]["content"]
    encoded = base64.b64encode(b"\x89PNG\r\n").decode("ascii")
    assert content[0] == {"type": "input_text", "text": "row text"}
    assert content[1] == {
        "type": "input_image",
        "image_url": f"data:image/png;base64,{encoded}",
    }


def test_non_image_attachments_become_input_file_parts(tmp_path: Path) -> None:
    import base64

    pdf = tmp_path / "report.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    text_file = tmp_path / "notes.txt"
    text_file.write_bytes(b"notes")
    kwargs = _generate(
        _Client(),
        _generation(),
        _request(
            file_parts=(
                GenerationFilePart(
                    path=pdf, mime_type="application/pdf", display_name="report.pdf"
                ),
                GenerationFilePart(path=text_file, mime_type="text/plain"),
            )
        ),
    )

    content = kwargs["input"][0]["content"]
    encoded_pdf = base64.b64encode(b"%PDF-1.4").decode("ascii")
    encoded_text = base64.b64encode(b"notes").decode("ascii")
    assert content[1] == {
        "type": "input_file",
        "filename": "report.pdf",
        "file_data": f"data:application/pdf;base64,{encoded_pdf}",
    }
    assert content[2] == {
        "type": "input_file",
        "filename": "notes.txt",
        "file_data": f"data:text/plain;base64,{encoded_text}",
    }


def test_openai_classifies_bad_request_as_permanent() -> None:
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(responses=_FailingResponses()),
    )

    with pytest.raises(ProviderPermanentError, match="bad request"):
        connector.generate(_prepared(_request()))


def test_openai_rate_limit_reply_is_retryable() -> None:
    # A rate-limit reply is conventionally declined and is eligible for retry.
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(responses=_RetryingResponses()),
    )

    with pytest.raises(ProviderRetryableResponseError, match="rate limited") as exc_info:
        connector.generate(_prepared(_request()))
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
def test_openai_classifies_only_eligible_provider_replies(
    status_code: int,
    retry_after: str | None,
    expected_error: type[Exception],
) -> None:
    error = _ProviderStatusError("provider reply", status_code=status_code)
    headers = {"Retry-After": retry_after} if retry_after is not None else {}
    error.response = type("Response", (), {"headers": headers})()

    class _FailingStatusResponses:
        def create(self, **kwargs):
            del kwargs
            raise error

    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(responses=_FailingStatusResponses()),
    )

    with pytest.raises(expected_error) as exc_info:
        connector.generate(_prepared(_request()))
    assert exc_info.value.__cause__ is error
    if isinstance(exc_info.value, ProviderRetryableResponseError):
        assert exc_info.value.status_code == status_code
        assert exc_info.value.retry_after == (120 if status_code == 503 else None)


def test_openai_post_connect_timeout_remains_ambiguous() -> None:
    import httpx2

    class _ReadTimeoutResponses:
        def create(self, **kwargs):
            del kwargs
            raise httpx2.ReadTimeout("response timed out")

    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(responses=_ReadTimeoutResponses()),
    )

    with pytest.raises(ProviderAmbiguousError, match="response timed out"):
        connector.generate(_prepared(_request()))


def test_openai_classifies_real_sdk_status_errors() -> None:
    # Pin classification against the locked SDK's real error classes; the homemade
    # stand-ins above cannot detect an SDK error-shape change.
    import httpx2
    import openai

    request = httpx2.Request("POST", "https://api.openai.com/v1/responses")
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

        class _SdkFailingResponses:
            def create(self, **kwargs):
                del kwargs
                raise error

        connector = OpenAIConnector(
            generation=_generation(),
            api_key="key",
            client=_Client(responses=_SdkFailingResponses()),
        )

        with pytest.raises(expected_error):
            connector.generate(_prepared(_request()))


def test_openai_connect_stage_failure_is_resend_safe() -> None:
    # The locked openai SDK rides on the httpx2 fork: model the real cause type.
    import httpx2

    class _SdkConnectionWrapper(Exception):
        """Stand-in for openai.APIConnectionError wrapping an httpx2 cause."""

    class _ConnectFailingResponses:
        def create(self, **kwargs):
            del kwargs
            raise _SdkConnectionWrapper("connection failed") from httpx2.ConnectError(
                "connection refused"
            )

    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(responses=_ConnectFailingResponses()),
    )

    with pytest.raises(ProviderTransientError, match="connection failed"):
        connector.generate(_prepared(_request()))


def test_openai_does_not_classify_ambiguous_transport_as_retryable() -> None:
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(responses=_TransportResponses()),
    )

    with pytest.raises(ProviderAmbiguousError, match="connection dropped"):
        connector.generate(_prepared(_request()))


def test_a_completed_response_carries_outcome_evidence() -> None:
    response = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(),
    ).generate(_prepared(_request()))

    assert response.text == "hello"
    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.COMPLETED
    assert response.outcome.status == "completed"
    assert response.outcome.detail is None
    assert response.outcome.response_id == "resp-test"


def test_an_incomplete_response_keeps_its_text_and_outcome_instead_of_raising() -> None:
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(
            responses=_Responses(
                _response(
                    status="incomplete",
                    output_text="partial ans",
                    incomplete_details=SimpleNamespace(reason="max_output_tokens"),
                )
            )
        ),
    )

    response = connector.generate(_prepared(_request()))

    assert response.text == "partial ans"
    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.INCOMPLETE
    assert response.outcome.status == "incomplete"
    assert response.outcome.detail == "max_output_tokens"
    assert response.outcome.response_id == "resp-test"


def test_a_valid_json_fragment_does_not_override_an_incomplete_status() -> None:
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(
            responses=_Responses(
                _response(
                    status="incomplete",
                    output_text='{"answer": "cut off',
                    incomplete_details=SimpleNamespace(reason="max_output_tokens"),
                )
            )
        ),
    )

    response = connector.generate(_prepared(_request()))

    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.INCOMPLETE


def test_a_completed_response_with_a_refusal_item_is_refused() -> None:
    refusal_item = SimpleNamespace(
        type="message",
        content=[SimpleNamespace(type="refusal", refusal="I cannot help with that.")],
    )
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(responses=_Responses(_response(output=[refusal_item]))),
    )

    response = connector.generate(_prepared(_request()))

    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.REFUSED
    assert response.outcome.status == "completed"
    assert response.outcome.detail == "I cannot help with that."


def test_an_unsupported_output_item_is_unsupported_even_with_text() -> None:
    tool_item = SimpleNamespace(type="function_call", name="lookup", arguments="{}")
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(
            responses=_Responses(_response(output=[tool_item], output_text="calling lookup"))
        ),
    )

    response = connector.generate(_prepared(_request()))

    assert response.text == "calling lookup"
    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.UNSUPPORTED
    assert response.outcome.detail is not None
    assert "function_call" in response.outcome.detail


def test_a_reasoning_item_is_a_supported_output_item() -> None:
    reasoning_item = SimpleNamespace(type="reasoning", summary=[])
    message_item = SimpleNamespace(
        type="message",
        content=[SimpleNamespace(type="output_text", text="hello")],
    )
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(
            responses=_Responses(_response(output=[reasoning_item, message_item]))
        ),
    )

    response = connector.generate(_prepared(_request()))

    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.COMPLETED


def test_incomplete_details_survive_a_completed_outer_status() -> None:
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(
            responses=_Responses(
                _response(
                    incomplete_details=SimpleNamespace(reason="content_filter"),
                )
            )
        ),
    )

    response = connector.generate(_prepared(_request()))

    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.COMPLETED
    assert response.outcome.detail == "content_filter"


def test_a_response_without_a_status_is_not_an_ordinary_success() -> None:
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(responses=_Responses(_response(status=None))),
    )

    response = connector.generate(_prepared(_request()))

    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.INCOMPLETE
    assert response.outcome.status is None


def test_a_provider_rejection_of_one_attachment_names_the_file(tmp_path: Path) -> None:
    path = tmp_path / "report.pdf"
    path.write_bytes(b"%PDF-1.4")
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(responses=_FailingResponses()),
    )

    with pytest.raises(ProviderPermanentError) as exc_info:
        connector.generate(
            _prepared(
                _request(
                    file_parts=(
                        GenerationFilePart(
                            path=path, mime_type="application/pdf", display_name="report.pdf"
                        ),
                    )
                )
            )
        )

    assert "report.pdf" in str(exc_info.value)
    assert "application/pdf" in str(exc_info.value)
    # Neutral context: the error is the provider's, not a file-support verdict.
    assert "may not support" not in str(exc_info.value)


def test_a_401_on_a_single_attachment_row_carries_no_file_support_claim(tmp_path: Path) -> None:
    path = tmp_path / "report.pdf"
    path.write_bytes(b"%PDF-1.4")
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(responses=_FailingResponses("authentication failed", status_code=401)),
    )

    with pytest.raises(ProviderPermanentError) as exc_info:
        connector.generate(
            _prepared(
                _request(
                    file_parts=(
                        GenerationFilePart(
                            path=path, mime_type="application/pdf", display_name="report.pdf"
                        ),
                    )
                )
            )
        )

    message = str(exc_info.value)
    assert "authentication failed" in message
    assert "report.pdf" in message
    assert "application/pdf" in message
    assert "may not support" not in message


def test_a_provider_rejection_without_attachments_carries_no_file_context() -> None:
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(responses=_FailingResponses()),
    )

    with pytest.raises(ProviderPermanentError) as exc_info:
        connector.generate(_prepared(_request()))

    assert "Attachments" not in str(exc_info.value)


def test_a_provider_rejection_with_multiple_attachments_names_each_file(tmp_path: Path) -> None:
    first = tmp_path / "first.pdf"
    first.write_bytes(b"%PDF-1.4")
    second = tmp_path / "second.txt"
    second.write_bytes(b"notes")
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(responses=_FailingResponses()),
    )

    with pytest.raises(ProviderPermanentError) as exc_info:
        connector.generate(
            _prepared(
                _request(
                    file_parts=(
                        GenerationFilePart(
                            path=first, mime_type="application/pdf", display_name="first.pdf"
                        ),
                        GenerationFilePart(
                            path=second, mime_type="text/plain", display_name="second.txt"
                        ),
                    )
                )
            )
        )

    message = str(exc_info.value)
    assert "first.pdf" in message
    assert "application/pdf" in message
    assert "second.txt" in message
    assert "text/plain" in message
    assert "may not support" not in message


def test_openai_client_sets_finite_timeout_and_disables_sdk_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import openai

    captured: dict[str, object] = {}

    class _SdkClient:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    monkeypatch.setattr(openai, "OpenAI", _SdkClient)
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="secret-key",
    )

    connector.client

    assert isinstance(captured["timeout"], (int, float))
    assert captured["timeout"] > 0
    assert captured["max_retries"] == 0
    assert captured["api_key"] == "secret-key"
    assert captured["base_url"] == "https://api.openai.com/v1"


def test_openai_client_ignores_an_environment_base_url(monkeypatch: pytest.MonkeyPatch) -> None:
    """An omitted recipe endpoint resolves to OpenAI, never OPENAI_BASE_URL."""

    monkeypatch.setenv("OPENAI_BASE_URL", "https://elsewhere.example/v1")
    connector = OpenAIConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-responses", model="gpt-5"),
        api_key="secret-key",
    )

    assert str(connector.client.base_url) == "https://api.openai.com/v1/"


def test_customized_frozen_roles_reach_responses_sdk(tmp_path):
    from tests.runs.test_requests import _two_template_request

    _, request = _two_template_request(tmp_path)
    kwargs = _generate(_Client(), _generation(), request)
    assert kwargs['instructions'] == '  Rule First row. Literal {title}.\n'
    assert kwargs['input'] == '  Read Alpha.\n'


def test_a_completed_response_reports_served_model_usage_and_applied_settings() -> None:
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(
            responses=_Responses(
                _response(
                    model="gpt-5.6-served",
                    usage=SimpleNamespace(
                        input_tokens=11,
                        output_tokens=13,
                        output_tokens_details=SimpleNamespace(reasoning_tokens=2),
                    ),
                    reasoning=SimpleNamespace(effort="low"),
                    text=SimpleNamespace(
                        format=SimpleNamespace(type="json_schema", strict=True)
                    ),
                    max_output_tokens=512,
                    temperature=0.2,
                )
            )
        ),
    )

    response = connector.generate(_prepared(_request()))

    assert response.provider_report == {
        "served_model": "gpt-5.6-served",
        "usage": {"input_tokens": 11, "output_tokens": 13, "reasoning_tokens": 2},
        "applied_settings": {
            "reasoning.effort": "low",
            "text.format.type": "json_schema",
            "text.format.strict": True,
            "max_output_tokens": 512,
            "temperature": 0.2,
        },
    }


def test_reported_zero_usage_survives_and_absent_report_fields_stay_omitted() -> None:
    # A reported zero is evidence, not a missing value; fields the provider did
    # not report at all stay out of the report entirely.
    connector = OpenAIConnector(
        generation=_generation(),
        api_key="key",
        client=_Client(responses=_Responses(_response(usage=SimpleNamespace(
            input_tokens=0,
            output_tokens=0,
        )))),
    )

    response = connector.generate(_prepared(_request()))

    assert response.provider_report == {"usage": {"input_tokens": 0, "output_tokens": 0}}
