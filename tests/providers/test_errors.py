from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from types import SimpleNamespace

import pytest

from genmaster.errors import MissingApiKeyError, ProviderTransientError
from genmaster.providers.errors import (
    ProviderErrorContext,
    contextualize_provider_error,
    is_resend_safe_provider_error,
    provider_resend_safety,
    provider_retry_after,
)


def test_missing_api_key_mentions_provider_env_name() -> None:
    error = MissingApiKeyError(
        operation="start a run",
        env_path="/tmp/project/.env",
        api_format="openai-chat",
        env_var="DEEPSEEK_API_KEY",
    )

    message = str(error)

    assert "Cannot start a run" in message
    assert "openai-chat" in message
    assert "DEEPSEEK_API_KEY" in message
    assert "/tmp/project/.env" in message
    assert "add it to that project .env file" in message
    assert "genmaster config" not in message


def test_contextualizes_attachments_by_name_and_mime_type_without_a_support_claim() -> None:
    message = contextualize_provider_error(
        ValueError("401 invalid api key"),
        context=ProviderErrorContext(
            api_format="openai-chat",
            model="gpt-5.1",
            operation="chat completion",
            run_name="run-a",
            job_id="0001",
            files=(("paper.pdf", "application/pdf"),),
        ),
    )

    assert "openai-chat" in message
    assert "paper.pdf" in message
    assert "application/pdf" in message
    assert "401 invalid api key" in message
    # Attachment context is neutral: a 401 is not a file-support problem, and an
    # error on an attachment row is not evidence the file was rejected.
    assert "may not support" not in message
    assert "not support this file input" not in message


def test_contextualizes_every_attachment_on_the_row() -> None:
    message = contextualize_provider_error(
        ValueError("400 bad request"),
        context=ProviderErrorContext(
            api_format="openai-responses",
            model="gpt-5.6",
            operation="response creation",
            files=(
                ("first.pdf", "application/pdf"),
                ("notes.txt", "text/plain"),
                ("clip.mp3", "audio/mpeg"),
            ),
        ),
    )

    for name, mime_type in (
        ("first.pdf", "application/pdf"),
        ("notes.txt", "text/plain"),
        ("clip.mp3", "audio/mpeg"),
    ):
        assert name in message
        assert mime_type in message
    assert "may not support" not in message


def test_contextualizes_a_row_without_attachments_without_file_context() -> None:
    message = contextualize_provider_error(
        ValueError("500 boom"),
        context=ProviderErrorContext(
            api_format="openai-responses",
            model="gpt-5.6",
            operation="response creation",
        ),
    )

    assert "500 boom" in message
    assert "Attachment" not in message
    assert "File:" not in message


def test_provider_retry_after_accepts_header_and_preserves_bounded_value() -> None:
    error = SimpleNamespace(response=SimpleNamespace(headers={"Retry-After": "7"}))

    assert provider_retry_after(error) == 7.0


@pytest.mark.parametrize(("header", "expected"), [("7", 7.0), ("120", 120.0)])
def test_provider_retry_after_accepts_numeric_seconds(header: str, expected: float) -> None:
    error = SimpleNamespace(response=SimpleNamespace(headers={"Retry-After": header}))

    assert provider_retry_after(error) == expected


def test_provider_retry_after_accepts_http_date() -> None:
    retry_at = datetime.now(timezone.utc) + timedelta(seconds=120)
    header = format_datetime(retry_at, usegmt=True)
    error = SimpleNamespace(response=SimpleNamespace(headers={"Retry-After": header}))

    delay = provider_retry_after(error)

    assert delay is not None
    assert 100 < delay <= 120


def test_provider_retry_after_rejects_unusable_header() -> None:
    error = SimpleNamespace(response=SimpleNamespace(headers={"Retry-After": "later"}))

    assert provider_retry_after(error) is None


def test_provider_transient_error_carries_retry_after() -> None:
    error = ProviderTransientError("rate limited", retry_after=3.5)

    assert error.retry_after == 3.5


def test_contextualized_provider_error_redacts_explicit_secret() -> None:
    message = contextualize_provider_error(
        ValueError("authorization=secret-key"),
        context=ProviderErrorContext(
            api_format="openai-chat",
            model="gpt-5.1",
            operation="chat completion",
        ),
        secrets=("secret-key",),
    )

    assert "secret-key" not in message
    assert "<redacted>" in message


def _httpx_error(cls_name: str) -> Exception:
    import httpx2

    cls = getattr(httpx2, cls_name)
    if cls_name.endswith("Timeout"):
        return cls("timed out")
    return cls("failed")


class _SdkWrapperError(RuntimeError):
    """Stand-in for SDK wrappers (APIConnectionError, APITimeoutError)."""


class _StatusError(RuntimeError):
    def __init__(self, status_code: int) -> None:
        super().__init__(f"status {status_code}")
        self.status_code = status_code


def _wrap(wrapper: Exception, cause: Exception) -> Exception:
    wrapper.__cause__ = cause
    return wrapper


@pytest.mark.parametrize(
    "error",
    [
        # Connect-stage failures: affirmative evidence that no provider request
        # bytes were sent, so an automatic retry cannot double-dispatch.
        _httpx_error("ConnectError"),  # DNS failure or TCP connect refusal
        _httpx_error("ConnectTimeout"),
        _httpx_error("PoolTimeout"),  # request never written to any connection
        ConnectionRefusedError("refused"),
    ],
)
def test_connect_stage_failures_are_resend_safe(error: Exception) -> None:
    assert is_resend_safe_provider_error(error) is True
    assert provider_resend_safety(error) == "resend_safe"


def test_dns_gaierror_is_resend_safe() -> None:
    import socket

    assert provider_resend_safety(socket.gaierror("nodename nor servname")) == "resend_safe"


@pytest.mark.parametrize(
    "error",
    [
        # Everything at or after the request write is ambiguous: the provider
        # may already own the request.
        _httpx_error("ReadTimeout"),
        _httpx_error("WriteTimeout"),
        _httpx_error("ReadError"),
        _httpx_error("WriteError"),
        _httpx_error("RemoteProtocolError"),
        ConnectionResetError("reset by peer"),
        BrokenPipeError("broken pipe"),
        ConnectionError("connection dropped"),  # generic wrapper: stage unknown
        TimeoutError("timed out"),  # generic timeout: stage unknown
    ],
)
def test_post_connect_failures_are_ambiguous(error: Exception) -> None:
    assert is_resend_safe_provider_error(error) is False
    assert provider_resend_safety(error) == "ambiguous"


def test_generic_sdk_wrapper_is_classified_by_its_transport_cause() -> None:
    # openai's APITimeoutError subclasses APIConnectionError and wraps BOTH
    # connect and read timeouts, so the wrapper name alone proves nothing;
    # the httpx-level cause carries the stage evidence.
    assert (
        provider_resend_safety(
            _wrap(_SdkWrapperError("timed out"), _httpx_error("ConnectTimeout"))
        )
        == "resend_safe"
    )
    assert (
        provider_resend_safety(_wrap(_SdkWrapperError("timed out"), _httpx_error("ReadTimeout")))
        == "ambiguous"
    )


def test_post_connect_evidence_anywhere_in_the_chain_vetoes_connect_stage_evidence() -> None:
    # A chain that contains both a connect-stage and a post-connect class is
    # not provably byte-free: post-connect evidence dominates, always.
    connect = _httpx_error("ConnectError")
    connect.__cause__ = _httpx_error("ReadTimeout")
    assert provider_resend_safety(_wrap(_SdkWrapperError("mixed"), connect)) == "ambiguous"


def test_httpx2_and_httpcore2_transport_classes_are_recognized() -> None:
    # The locked OpenAI SDK (openai 3.x) rides on the httpx2/httpcore2 fork,
    # not httpx — the stage evidence must come from the stack actually
    # installed, or every genuinely resend-safe failure would fail closed into
    # dispatch_unknown.
    import httpx2

    class _Httpcore2ConnectError(Exception):
        __module__ = "httpcore2"

    _Httpcore2ConnectError.__name__ = "ConnectError"

    assert provider_resend_safety(httpx2.ConnectError("refused")) == "resend_safe"
    assert provider_resend_safety(httpx2.ReadTimeout("too slow")) == "ambiguous"
    assert provider_resend_safety(_Httpcore2ConnectError("refused")) == "resend_safe"


def test_generic_sdk_wrapper_without_transport_evidence_is_ambiguous() -> None:
    assert provider_resend_safety(_SdkWrapperError("connection failed")) == "ambiguous"


@pytest.mark.parametrize("status", [408, 409, 425, 429, 500, 502, 503, 504])
def test_status_coded_server_side_replies_are_ambiguous(status: int) -> None:
    # A status reply proves the provider received the request bytes; whether
    # the billed work ran is the provider's secret (RFC 9110 15.6.5's 504 is
    # the textbook case).
    assert provider_resend_safety(_StatusError(status)) == "ambiguous"


@pytest.mark.parametrize("status", [400, 401, 403, 404, 422])
def test_status_coded_client_rejections_are_permanent(status: int) -> None:
    assert provider_resend_safety(_StatusError(status)) == "permanent"
