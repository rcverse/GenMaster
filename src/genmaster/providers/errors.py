"""Context-rich provider error rendering."""

from __future__ import annotations

import re
import socket
from dataclasses import dataclass
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Iterable, Literal

from genmaster.errors import OtherAddressError


@dataclass(frozen=True)
class ProviderErrorContext:
    """Runtime context that helps operators understand provider failures."""

    api_format: str
    model: str
    operation: str
    base_url: str | None = None
    project_name: str | None = None
    run_name: str | None = None
    job_id: str | None = None
    # Every attachment on the row as (display name, MIME type) pairs. Neutral
    # facts only: an error on an attachment row is not evidence the provider
    # rejected a file.
    files: tuple[tuple[str, str], ...] = ()


def contextualize_provider_error(
    error: Exception,
    *,
    context: ProviderErrorContext,
    secrets: Iterable[str] = (),
) -> str:
    """Render an operator-facing provider error with actionable context."""

    pieces = [
        f"Provider request failed during {context.operation}.",
        f"API format: {context.api_format}.",
        f"Model: {context.model}.",
    ]
    if context.base_url:
        pieces.append(f"Base URL: {context.base_url}.")
    if context.run_name:
        pieces.append(f"Run: {context.run_name}.")
    if context.job_id:
        pieces.append(f"Job: {context.job_id}.")
    if context.files:
        listing = ", ".join(f"{name} ({mime_type})" for name, mime_type in context.files)
        pieces.append(f"Attachments: {listing}.")
    pieces.append(f"Provider message: {provider_message(error)}")
    return redact_sensitive_text(" ".join(pieces), secrets=secrets)


def provider_message(error: object) -> str:
    """What to tell the user; the SDKs hide GenMaster's own refusal behind a connection error."""

    return str(other_address(error) or error)


def other_address(error: object) -> OtherAddressError | None:
    """GenMaster's own refusal to leave the recipe's address, when that is behind this error."""

    links = _walk_exception_chain(error) if isinstance(error, BaseException) else ()
    return next((link for link in links if isinstance(link, OtherAddressError)), None)


_AMBIGUOUS_PROVIDER_STATUS_CODES = {408, 409, 425, 429}

# Connect-stage transport classes: affirmative evidence that no provider request
# bytes were sent (DNS failure, TCP connect refusal, connect or pool timeout).
# Matched by module/class name across the exception's MRO so SDK subclasses and
# httpcore equivalents qualify without importing optional packages. The locked
# OpenAI SDK rides on the httpx2/httpcore2 fork, so both spellings are listed
# explicitly.
_CONNECT_STAGE_TRANSPORT_CLASSES = {
    "httpx": {"ConnectError", "ConnectTimeout", "PoolTimeout"},
    "httpx2": {"ConnectError", "ConnectTimeout", "PoolTimeout"},
    "httpcore": {"ConnectError", "ConnectTimeout", "PoolTimeout"},
    "httpcore2": {"ConnectError", "ConnectTimeout", "PoolTimeout"},
    "aiohttp": {"ClientConnectorError", "ConnectionTimeoutError"},
}

# Post-connect transport classes: the request may already be written to a
# provider-owned connection. Never evidence for resend-safety.
_POST_CONNECT_TRANSPORT_CLASSES = {
    "httpx": {
        "ReadTimeout",
        "WriteTimeout",
        "ReadError",
        "WriteError",
        "CloseError",
        "RemoteProtocolError",
    },
    "httpx2": {
        "ReadTimeout",
        "WriteTimeout",
        "ReadError",
        "WriteError",
        "CloseError",
        "RemoteProtocolError",
    },
    "httpcore": {
        "ReadTimeout",
        "WriteTimeout",
        "ReadError",
        "WriteError",
        "CloseError",
        "RemoteProtocolError",
    },
    "httpcore2": {
        "ReadTimeout",
        "WriteTimeout",
        "ReadError",
        "WriteError",
        "CloseError",
        "RemoteProtocolError",
    },
    "aiohttp": {"ServerTimeoutError", "ServerConnectionError", "ServerDisconnectedError"},
}


def _transport_class_kind(error: BaseException) -> str | None:
    """Classify one exception by transport stage: "connect", "post_connect", or None."""

    if isinstance(error, (ConnectionRefusedError, socket.gaierror)):
        return "connect"
    if isinstance(error, (ConnectionResetError, BrokenPipeError, ConnectionAbortedError)):
        return "post_connect"
    for cls in type(error).mro():
        module_name = getattr(cls, "__module__", "")
        class_name = getattr(cls, "__name__", "")
        for prefix, names in _CONNECT_STAGE_TRANSPORT_CLASSES.items():
            if module_name.startswith(prefix) and class_name in names:
                return "connect"
        for prefix, names in _POST_CONNECT_TRANSPORT_CLASSES.items():
            if module_name.startswith(prefix) and class_name in names:
                return "post_connect"
    return None


def _walk_exception_chain(error: BaseException) -> Iterable[BaseException]:
    """Yield the exception and its causes, innermost transport evidence last."""

    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        yield current
        current = current.__cause__ or current.__context__


def is_resend_safe_provider_error(error: BaseException) -> bool:
    """Return whether transport evidence proves no provider request bytes were sent.

    Only connect-stage failures qualify: DNS resolution failure, TCP connect
    refusal, connect or pool timeouts — the request was never written to a
    provider-owned connection, so an automatic retry cannot double-dispatch.
    The evidence must come from the transport layer itself. A generic SDK
    wrapper name (``APIConnectionError``, ``APITimeoutError``) proves nothing:
    those classes also wrap read timeouts and other mid-flight failures, so the
    exception chain is walked to the transport cause. Post-connect evidence
    anywhere in the chain vetoes a connect-stage classification. Anything
    unclassified is not resend-safe.
    """

    saw_connect_stage = False
    for link in _walk_exception_chain(error):
        kind = _transport_class_kind(link)
        if kind == "post_connect":
            return False
        if kind == "connect":
            saw_connect_stage = True
    return saw_connect_stage


def provider_resend_safety(error: Exception) -> Literal["resend_safe", "ambiguous", "permanent"]:
    """Classify a provider failure by what another send could spend.

    ``resend_safe`` only where transport semantics affirmatively establish that
    no provider request bytes were sent (connect-stage failures). Any status
    reply in the transient families (408/409/425/429/5xx) proves the provider
    received the request, so it is ``ambiguous`` — the provider may already own
    the work. Other 4xx rejections are ``permanent``: the provider affirmatively
    refused the request. Status-less failures without connect-stage evidence are
    ``ambiguous``: when unknown, fail closed.
    """

    status_code = provider_status_code(error)
    if status_code is not None:
        if 400 <= status_code < 500 and status_code not in _AMBIGUOUS_PROVIDER_STATUS_CODES:
            return "permanent"
        return "ambiguous"
    if is_resend_safe_provider_error(error):
        return "resend_safe"
    return "ambiguous"


def provider_retry_after(error: Any) -> float | None:
    """Extract a non-negative Retry-After value from common SDK error shapes."""

    raw_value = getattr(error, "retry_after", None)
    if raw_value is None:
        headers = getattr(error, "headers", None)
        if headers is None:
            response = getattr(error, "response", None)
            headers = getattr(response, "headers", None)
        if headers is not None:
            for name in ("retry-after", "Retry-After", "retry_after"):
                try:
                    raw_value = headers.get(name)
                except AttributeError:
                    raw_value = None
                if raw_value is not None:
                    break
    if raw_value is None:
        return None
    if isinstance(raw_value, (int, float)):
        return max(0.0, float(raw_value))
    if not isinstance(raw_value, str):
        return None
    try:
        return max(0.0, float(raw_value.strip()))
    except ValueError:
        pass
    try:
        retry_at = parsedate_to_datetime(raw_value)
    except (TypeError, ValueError, OverflowError):
        return None
    if retry_at.tzinfo is None:
        retry_at = retry_at.replace(tzinfo=timezone.utc)
    return max(0.0, (retry_at - datetime.now(timezone.utc)).total_seconds())


def provider_retryable_response(error: Exception) -> tuple[int, float | None] | None:
    """Return status and parsed delay for a reply eligible under the retry contract.

    Rate limits are retryable with normal backoff when their header is absent or
    unusable. A service-unavailable reply qualifies only when Retry-After parses.
    Other statuses remain governed by the ordinary provider ownership classifier.
    """

    status_code = provider_status_code(error)
    if status_code == 429:
        return status_code, provider_retry_after(error)
    if status_code == 503:
        retry_after = provider_retry_after(error)
        if retry_after is not None:
            return status_code, retry_after
    return None


_BEARER_RE = re.compile(r"(?i)(\b(?:authorization\s*[:=]\s*)?bearer\s+)[^\s,;]+")


def redact_sensitive_text(text: str, *, secrets: Iterable[str] = ()) -> str:
    """Remove known credentials and bearer tokens from provider messages."""

    redacted = text
    for secret in secrets:
        if secret:
            redacted = redacted.replace(secret, "<redacted>")
    return _BEARER_RE.sub(r"\1<redacted>", redacted)


def provider_status_code(error: Exception) -> int | None:
    """Extract a provider status code from common SDK exception shapes."""

    for attr in ("status_code", "code"):
        value = getattr(error, attr, None)
        if isinstance(value, int):
            return value
    response = getattr(error, "response", None)
    value = getattr(response, "status_code", None)
    if isinstance(value, int):
        return value
    return None
