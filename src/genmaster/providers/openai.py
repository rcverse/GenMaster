"""OpenAI Responses connector for OpenAI and compatible custom endpoints."""

from __future__ import annotations

import base64
import copy
import os
from collections.abc import Mapping
from typing import Any
from urllib.parse import urlsplit

from genmaster.errors import (
    GenerationConfigError,
    ProviderAmbiguousError,
    ProviderPermanentError,
    ProviderRetryableResponseError,
    ProviderTransientError,
)
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.contract import (
    NO_KEY,
    ControlDisposition,
    FormatContract,
    loopback_proxy_mounts,
)
from genmaster.providers.errors import (
    ProviderErrorContext,
    contextualize_provider_error,
    provider_resend_safety,
    provider_retry_after,
    provider_retryable_response,
)
from genmaster.providers.extra_body import (
    check_cache_options,
    check_response_mode_rules,
    effort_collision_error,
    format_owned_error,
    reject_owned_collisions,
    reject_sdk_request_options,
    require_object_container,
    schema_through_extras_error,
    undocumented_format_mode_error,
)
from genmaster.providers.models import (
    OutcomeKind,
    PreparedAttachment,
    PreparedRequest,
    ProviderOutcome,
    ProviderRequest,
    ProviderResponse,
)
from genmaster.types import SchemaMode

# prepare_request() owns these responses.create parameters outright — identity,
# content, and the fixed store policy; an extra_body key colliding with one would
# silently override it, so validate_extra_body rejects the collision.
OWNED_EXTRA_BODY_KEYS = ("model", "input", "instructions", "store")

# These keys reference external conversation/prompt state, which the frozen
# independent-row contract forbids. Seed remains a residual extra: the endpoint decides.
REFUSED_EXTRA_BODY_KEYS = ("conversation", "previous_response_id", "prompt")
_EXTERNAL_STATE_EXTRA_BODY_KEYS = REFUSED_EXTRA_BODY_KEYS

# responses.create accepts these, but this synchronous text path cannot consume them.
# validate_extra_body rejects their presence rather than forwarding a request mode whose
# answer would be discarded. Each name is a real parameter of the installed SDK method,
# pinned by tests/providers/test_sdk_contract.py.
REJECTED_EXTRA_BODY_KEYS = (
    # Nothing on this path reads an incremental stream.
    "stream_options",
    # GenMaster does not execute tools or handle tool results.
    "tools",
    "tool_choice",
    "parallel_tool_calls",
)

# responses.create accepts these only when false: generate() reads one complete
# synchronous response and owns no streaming or asynchronous response lifecycle.
FALSE_ONLY_EXTRA_BODY_KEYS = (
    "stream",
    "background",
)


def split_responses_extras(
    extras: Mapping[str, Any],
    *,
    thinking_set: bool,
    budget_set: bool,
    structured_output: bool,
    schema_mode: SchemaMode,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Split resolved extras into (recognized native parameters, residual extras).

    Recognized natives are consumed into real responses.create keyword arguments —
    prepare_request composes GenMaster's curated children into the reasoning/text
    containers afterwards; residual unknowns are forwarded via the SDK's extra_body.
    Both the split and the refusals are the v2 ownership rules, so validation
    (providers/extra_body.py) and preparation can never disagree. The returned
    mappings are deep copies: one row's preparation never aliases the frozen extras.
    """

    working = copy.deepcopy(dict(extras))
    reject_sdk_request_options("openai-responses", working)
    reject_owned_collisions("openai-responses", working, OWNED_EXTRA_BODY_KEYS)
    _reject_refused_extras(working)
    check_response_mode_rules(
        "openai-responses",
        working,
        rejected=REJECTED_EXTRA_BODY_KEYS,
        false_only=FALSE_ONLY_EXTRA_BODY_KEYS,
        one_only=(),
    )

    consumed: dict[str, Any] = {}
    residual: dict[str, Any] = {}
    for key, value in working.items():
        if key == "reasoning":
            container = require_object_container("reasoning", value)
            if "effort" in container and thinking_set:
                raise effort_collision_error("openai-responses", "reasoning.effort")
            consumed[key] = container
        elif key == "text":
            container = require_object_container("text", value)
            _check_text_format(
                container, structured_output=structured_output, schema_mode=schema_mode,
            )
            consumed[key] = container
        elif key == "max_output_tokens":
            if budget_set:
                raise GenerationConfigError(
                    "extra_body sets max_output_tokens while the recipe sets "
                    "generation.max_output_tokens — the curated value owns the "
                    "budget. Remove it from the extra settings."
                )
            consumed[key] = value
        elif key == "prompt_cache_key":
            consumed[key] = value
        elif key == "prompt_cache_options":
            options = require_object_container("prompt_cache_options", value)
            check_cache_options(options)
            consumed[key] = options
        else:
            residual[key] = value
    return consumed, residual


def _reject_refused_extras(extras: Mapping[str, Any]) -> None:
    external = sorted(key for key in _EXTERNAL_STATE_EXTRA_BODY_KEYS if key in extras)
    if external:
        raise GenerationConfigError(
            f"extra_body keys reference external conversation or prompt state: "
            f"{', '.join(external)}. Every GenMaster row is an independent request — "
            "a frozen run cannot depend on state outside itself. Remove them."
        )


def _check_text_format(
    container: Mapping[str, Any], *, structured_output: bool,
    schema_mode: SchemaMode,
) -> None:
    """Format selection through extras: owned by the frozen schema when structured
    output uses schema-in-request; otherwise limited to the documented text/JSON-object modes, and a
    schema never travels through extras."""

    if "format" not in container:
        return
    if structured_output and schema_mode == "schema-in-request":
        raise format_owned_error("openai-responses", "text.format")
    fmt = container["format"]
    if isinstance(fmt, dict) and fmt.get("type") == "json_schema":
        raise schema_through_extras_error("text.format")
    if not isinstance(fmt, dict) or fmt.get("type") not in ("text", "json_object"):
        raise undocumented_format_mode_error("text.format")


def prepare_request(
    request: ProviderRequest, generation: RecipeGenerationConfig
) -> PreparedRequest:
    """Fix one row's effective Responses parameters, once, for evidence and dispatch.

    The v2 mapping: the curated budget/thinking/strict controls compose into the
    recognized native containers the resolved extras carried (curated children win),
    and only residual unknown extras travel via extra_body. media_resolution has no
    Responses field and is not mapped. Pure and credential-free.
    """

    consumed, residual = split_responses_extras(
        request.extra_body,
        thinking_set=generation.thinking_level is not None,
        budget_set=generation.max_output_tokens is not None,
        structured_output=request.structured_output,
        schema_mode=request.schema_mode,
    )

    parameters: dict[str, Any] = {}
    reasoning = consumed.pop("reasoning", None)
    text = consumed.pop("text", None)
    parameters.update(consumed)
    if generation.max_output_tokens is not None:
        parameters["max_output_tokens"] = generation.max_output_tokens
    if generation.thinking_level is not None:
        # The split already refused an extras effort when curated thinking is set, so
        # the curated child never fights an operator's effort here.
        reasoning = {**(reasoning or {}), "effort": generation.thinking_level}
    if reasoning is not None:
        parameters["reasoning"] = reasoning
    if (request.structured_output and request.schema_mode == "schema-in-request"
            and request.schema is not None):
        text_format: dict[str, Any] = {
            "type": "json_schema",
            "name": "genmaster_output",
            # The schema is shared by every job in the run; each row gets its own copy.
            "schema": copy.deepcopy(request.schema),
        }
        # Some endpoints accept `strict` and silently ignore it, so claiming
        # enforcement we did not ask for would be a lie. Send it only when the
        # operator asked.
        if generation.strict_schema:
            text_format["strict"] = True
        # Composed into the operator's partial text object, never erasing siblings
        # such as verbosity; the split refused an extras format when structured
        # output is on.
        text = {**(text or {}), "format": text_format}
    if text is not None:
        parameters["text"] = text
    if residual:
        parameters["extra_body"] = residual
    return PreparedRequest(
        request=request,
        parameters=parameters,
        attachments=tuple(
            PreparedAttachment(
                part=part,
                wire_type="image" if part.mime_type.startswith("image/") else "file",
            )
            for part in request.file_parts
        ),
    )


# The reasoning effort strings the OpenAI SDK documents; authoring suggestions for the
# open-string thinking_level control, not validation. A literal "none" is a real value
# here: it is sent as "none", distinct from omitting thinking_level.
# Passed explicitly so the SDK never falls back to OPENAI_BASE_URL: every recipe must
# reach the endpoint its run records, whatever the shell sets.
DEFAULT_BASE_URL = "https://api.openai.com/v1"


def loopback_http_client(base_url: str) -> Any | None:
    """An SDK HTTP client that reaches a loopback base URL directly; None for other hosts."""
    mounts = loopback_proxy_mounts(base_url)
    if mounts is None:
        return None
    from openai import DefaultHttpxClient

    return DefaultHttpxClient(mounts=mounts)


# OpenAI's account headers and the shell variables its SDK fills them from.
_ACCOUNT_SETTINGS = (
    ("OpenAI-Organization", "OPENAI_ORG_ID"),
    ("OpenAI-Project", "OPENAI_PROJECT_ID"),
)


def account_settings(base_url: str | None) -> list[str]:
    """The account headers a request to ``base_url`` takes from the shell, by name.

    They choose which OpenAI account pays, and mean nothing to any other company.
    """
    host = urlsplit(base_url or DEFAULT_BASE_URL).hostname or ""
    if host != "api.openai.com" and not host.endswith(".api.openai.com"):
        return []
    return [f"{header} from {name}" for header, name in _ACCOUNT_SETTINGS if os.environ.get(name)]


def sdk_client(*, api_key: str | None, base_url: str, timeout: float) -> Any:
    """The SDK client both OpenAI formats use, carrying only what the preview shows.

    The SDK also adds headers from the shell: account settings, and anything in
    OPENAI_CUSTOM_HEADERS, which can even replace the key. It reports the timeout in a
    header too, which is GenMaster's own setting and stays here. Without a key, the request
    carries no Authorization header at all.
    """
    from openai import OpenAI

    class Client(OpenAI):
        def _prepare_request(self, request: Any) -> None:
            request.headers.pop("x-stainless-read-timeout", None)
            if api_key is None:
                request.headers.pop("Authorization", None)

    # The SDK offers no way to decline this variable, and no GenMaster request uses it.
    os.environ.pop("OPENAI_CUSTOM_HEADERS", None)
    client = Client(
        api_key=api_key or NO_KEY,
        base_url=base_url,
        timeout=timeout,
        max_retries=0,
        http_client=loopback_http_client(base_url),
    )
    if not account_settings(base_url):
        client.organization = None
        client.project = None
    return client


SUGGESTED_THINKING_LEVELS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")


# The openai-responses contract: the Responses API carries the output budget and
# reasoning effort natively, and strict is a real request flag; media resolution has no
# Responses field and no extras route to one.
CONTRACT = FormatContract(
    api_format="openai-responses",
    allows_base_url=True,
    prepare_request=prepare_request,
    suggested_thinking_levels=SUGGESTED_THINKING_LEVELS,
    default_base_url=DEFAULT_BASE_URL,
    account_settings=account_settings,
    # generate() always sends store: false — a request, not a retention guarantee.
    fixed_request_fields=(("store", False),),
    dispositions={
        "max_output_tokens": ControlDisposition(handled=True),
        "thinking_level": ControlDisposition(handled=True),
        "media_resolution": ControlDisposition(
            handled=False,
            remedy=(
                "media_resolution applies to Gemini image, video and PDF parts only; the "
                "openai-responses API format has no such request field, and no "
                "extra_body route reaches one. Remove media_resolution from the recipe."
            ),
        ),
        "strict_schema": ControlDisposition(handled=True),
    },
)


class OpenAIConnector:
    """Connector for the OpenAI Responses wire protocol at its frozen endpoint."""

    api_format = "openai-responses"

    def __init__(
        self,
        *,
        generation: RecipeGenerationConfig,
        api_key: str | None,
        client: Any | None = None,
    ) -> None:
        self.generation = generation
        self.api_key = api_key
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is not None:
            return self._client

        self._client = sdk_client(
            api_key=self.api_key,
            base_url=self.generation.base_url or DEFAULT_BASE_URL,
            timeout=self.generation.timeout_seconds,
        )
        return self._client

    def generate(self, prepared: PreparedRequest) -> ProviderResponse:
        """Send the prepared request: encode content, then send the prepared values.

        No tuning is derived here — the effective native parameters come from the
        prepared object the attempt evidence recorded. Only identity (model),
        content encoding, and the fixed store policy are the connector's.
        """

        request = prepared.request
        kwargs: dict[str, Any] = {
            "model": self.generation.model,
            "input": _input(prepared),
            "store": False,
        }
        if request.system_instruction is not None:
            kwargs["instructions"] = request.system_instruction
        kwargs.update(prepared.parameters)

        try:
            response = self.client.responses.create(**kwargs)
        except Exception as error:
            message = contextualize_provider_error(
                error,
                context=ProviderErrorContext(
                    api_format=self.api_format,
                    model=self.generation.model,
                    base_url=self.generation.base_url or DEFAULT_BASE_URL,
                    operation="response creation",
                    job_id=request.job_id,
                    files=tuple(
                        (part.display_name or part.path.name, part.mime_type)
                        for part in request.file_parts
                    ),
                ),
                secrets=(self.api_key or "",),
            )
            retryable_reply = provider_retryable_response(error)
            if retryable_reply is not None:
                status_code, retry_after = retryable_reply
                raise ProviderRetryableResponseError(
                    message,
                    status_code=status_code,
                    retry_after=retry_after,
                ) from error
            safety = provider_resend_safety(error)
            if safety == "resend_safe":
                raise ProviderTransientError(
                    message,
                    retry_after=provider_retry_after(error),
                ) from error
            if safety == "permanent":
                raise ProviderPermanentError(message) from error
            raise ProviderAmbiguousError(message) from error

        text = getattr(response, "output_text", None)
        return ProviderResponse(
            text=text if isinstance(text, str) else "",
            raw=response,
            outcome=_response_outcome(response),
            provider_report=_provider_report(response),
        )


def _provider_report(response: Any) -> dict[str, Any]:
    """Extract the Responses API facts GenMaster can disclose without content."""

    report: dict[str, Any] = {}
    model = getattr(response, "model", None)
    if isinstance(model, str) and model:
        report["served_model"] = model

    usage = getattr(response, "usage", None)
    usage_report: dict[str, int] = {}
    if usage is not None:
        for attribute, key in (
            ("input_tokens", "input_tokens"),
            ("output_tokens", "output_tokens"),
        ):
            value = getattr(usage, attribute, None)
            if isinstance(value, int) and not isinstance(value, bool):
                usage_report[key] = value
        details = getattr(usage, "output_tokens_details", None)
        reasoning_tokens = getattr(details, "reasoning_tokens", None)
        if isinstance(reasoning_tokens, int) and not isinstance(reasoning_tokens, bool):
            usage_report["reasoning_tokens"] = reasoning_tokens
    if usage_report:
        report["usage"] = usage_report

    applied: dict[str, Any] = {}
    reasoning = getattr(response, "reasoning", None)
    effort = getattr(reasoning, "effort", None)
    if isinstance(effort, str) and effort:
        applied["reasoning.effort"] = effort
    text = getattr(response, "text", None)
    text_format = getattr(text, "format", None)
    format_type = getattr(text_format, "type", None)
    if isinstance(format_type, str) and format_type:
        applied["text.format.type"] = format_type
    strict = getattr(text_format, "strict", None)
    if isinstance(strict, bool):
        applied["text.format.strict"] = strict
    max_output_tokens = getattr(response, "max_output_tokens", None)
    if isinstance(max_output_tokens, int) and not isinstance(max_output_tokens, bool):
        applied["max_output_tokens"] = max_output_tokens
    temperature = getattr(response, "temperature", None)
    if isinstance(temperature, (int, float)) and not isinstance(temperature, bool):
        applied["temperature"] = temperature
    if applied:
        report["applied_settings"] = applied
    return report


# Output item and message content types this synchronous text path can consume.
# Anything else — a tool call, audio, a reference to external conversation state —
# is an unsupported result mode, not a partial answer.
_SUPPORTED_OUTPUT_ITEM_TYPES = ("message", "reasoning")
_SUPPORTED_MESSAGE_CONTENT_TYPES = ("output_text", "refusal")


def _response_outcome(response: Any) -> ProviderOutcome:
    """Reduce one Responses API object to its completion outcome evidence.

    Extraction reads provider metadata only; whether the text is a usable answer
    is execution's call, not the adapter's.
    """

    response_id = getattr(response, "id", None)
    status = getattr(response, "status", None)
    unsupported = _unsupported_output_item(response)
    if unsupported is not None:
        return ProviderOutcome(
            kind=OutcomeKind.UNSUPPORTED,
            status=status if isinstance(status, str) else None,
            detail=unsupported,
            response_id=response_id if isinstance(response_id, str) and response_id else None,
        )
    refusal = _response_refusal(response)
    if refusal is not None:
        return ProviderOutcome(
            kind=OutcomeKind.REFUSED,
            status=status if isinstance(status, str) else None,
            detail=refusal,
            response_id=response_id if isinstance(response_id, str) and response_id else None,
        )
    if status == "completed":
        return ProviderOutcome(
            kind=OutcomeKind.COMPLETED,
            status=status,
            detail=_incomplete_detail(response),
            response_id=response_id if isinstance(response_id, str) and response_id else None,
        )
    return ProviderOutcome(
        kind=OutcomeKind.INCOMPLETE,
        status=status if isinstance(status, str) else None,
        detail=_incomplete_detail(response),
        response_id=response_id if isinstance(response_id, str) and response_id else None,
    )


def _incomplete_detail(response: Any) -> str | None:
    details = getattr(response, "incomplete_details", None)
    reason = getattr(details, "reason", None)
    error = getattr(response, "error", None)
    error_message = getattr(error, "message", None)
    parts = []
    if isinstance(reason, str) and reason:
        parts.append(reason)
    if isinstance(error_message, str) and error_message:
        parts.append(f"error: {error_message}")
    return "; ".join(parts) or None


def _response_refusal(response: Any) -> str | None:
    output = getattr(response, "output", None)
    if not isinstance(output, (list, tuple)):
        return None
    for item in output:
        if getattr(item, "type", None) != "message":
            continue
        content = getattr(item, "content", None)
        if not isinstance(content, (list, tuple)):
            continue
        for part in content:
            if getattr(part, "type", None) == "refusal":
                refusal = getattr(part, "refusal", None)
                return refusal if isinstance(refusal, str) and refusal else "refusal"
    return None


def _unsupported_output_item(response: Any) -> str | None:
    output = getattr(response, "output", None)
    if not isinstance(output, (list, tuple)):
        return None
    for item in output:
        item_type = getattr(item, "type", None)
        if not isinstance(item_type, str):
            return "an output item without a type"
        if item_type not in _SUPPORTED_OUTPUT_ITEM_TYPES:
            return f"output item type {item_type!r}"
        if item_type != "message":
            continue
        content = getattr(item, "content", None)
        if not isinstance(content, (list, tuple)):
            continue
        for part in content:
            part_type = getattr(part, "type", None)
            if part_type not in _SUPPORTED_MESSAGE_CONTENT_TYPES:
                return f"message content type {part_type!r}"
    return None


def _input(prepared: PreparedRequest) -> str | list[dict[str, Any]]:
    """Plain string when there is nothing attached; one user item with parts otherwise.

    The base64 inlining is SDK transport encoding and stays here; which wire shape
    each part takes was decided by the prepared attachment plan.
    """

    request = prepared.request
    if not request.file_parts:
        return request.request_text

    content: list[dict[str, Any]] = [{"type": "input_text", "text": request.request_text}]
    for attachment in prepared.attachments:
        file_part = attachment.part
        encoded = base64.b64encode(file_part.path.read_bytes()).decode("ascii")
        data_url = f"data:{file_part.mime_type};base64,{encoded}"
        if attachment.wire_type == "image":
            content.append({"type": "input_image", "image_url": data_url})
        else:
            content.append(
                {
                    "type": "input_file",
                    "filename": file_part.display_name or file_part.path.name,
                    "file_data": data_url,
                }
            )
    return [{"role": "user", "content": content}]
