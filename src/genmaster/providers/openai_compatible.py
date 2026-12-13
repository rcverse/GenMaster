"""OpenAI Chat Completions connector for OpenAI and compatible endpoints."""

from __future__ import annotations

import base64
import copy
from collections.abc import Mapping
from typing import Any

from genmaster.errors import (
    GenerationConfigError,
    ProviderAmbiguousError,
    ProviderPermanentError,
    ProviderResponseError,
    ProviderRetryableResponseError,
    ProviderTransientError,
)
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.contract import ControlDisposition, FormatContract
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
from genmaster.providers.openai import DEFAULT_BASE_URL, loopback_http_client
from genmaster.types import SchemaMode

# prepare_request() owns these chat.completions.create parameters outright; an
# extra_body key colliding with one would silently override it, so validate_extra_body
# rejects the collision.
OWNED_EXTRA_BODY_KEYS = ("model", "messages")

# chat.completions.create accepts these, but this synchronous text path cannot consume
# them. validate_extra_body rejects their presence rather than forwarding a request mode
# whose answer would be discarded. Each name is a real parameter of the installed SDK
# method, pinned by tests/providers/test_sdk_contract.py.
REJECTED_EXTRA_BODY_KEYS = (
    # Nothing on this path reads an incremental stream.
    "stream_options",
    # GenMaster does not execute tools or handle tool results.
    "tools",
    "tool_choice",
    "parallel_tool_calls",
    # Legacy Chat Completions spellings of the same tool request.
    "functions",
    "function_call",
    # Non-text output would change what generate() reads from the response.
    "modalities",
    "audio",
)

# chat.completions.create accepts stream only when false: generate() reads one complete
# synchronous response and owns no streaming response lifecycle.
FALSE_ONLY_EXTRA_BODY_KEYS = ("stream",)

# The adapter reads a single choice, so any other value would be requested but never
# consumed. Checked strictly: JSON true is not the integer 1.
INTEGER_ONE_ONLY_EXTRA_BODY_KEYS = ("n",)

# The two native spellings of the chat output budget. When the curated budget is
# unset, extras may carry exactly one; when it is set, neither may appear.
_COMPATIBLE_BUDGET_SPELLINGS = ("max_tokens", "max_completion_tokens")


def split_chat_extras(
    extras: Mapping[str, Any],
    *,
    thinking_set: bool,
    budget_set: bool,
    structured_output: bool,
    schema_mode: SchemaMode,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Split resolved extras into (recognized native parameters, residual extras).

    Recognized natives (seed, reasoning_effort when curated thinking is unset, one
    native budget spelling when the curated budget is unset, a documented
    response_format mode when structured output is off, cache key/options) are
    consumed into real chat.completions.create keyword arguments; residual unknowns
    are forwarded via the SDK's extra_body. Both the split and the refusals are the v2
    ownership rules, so validation (providers/extra_body.py) and preparation can never
    disagree. The returned mappings are deep copies: one row's preparation never
    aliases the frozen extras.
    """

    working = copy.deepcopy(dict(extras))
    reject_sdk_request_options("openai-chat", working)
    reject_owned_collisions("openai-chat", working, OWNED_EXTRA_BODY_KEYS)
    check_response_mode_rules(
        "openai-chat",
        working,
        rejected=REJECTED_EXTRA_BODY_KEYS,
        false_only=FALSE_ONLY_EXTRA_BODY_KEYS,
        one_only=INTEGER_ONE_ONLY_EXTRA_BODY_KEYS,
    )

    budget_spellings = [key for key in _COMPATIBLE_BUDGET_SPELLINGS if key in working]
    consumed: dict[str, Any] = {}
    residual: dict[str, Any] = {}
    for key, value in working.items():
        if key == "reasoning_effort":
            if thinking_set:
                raise effort_collision_error("openai-chat", "reasoning_effort")
            consumed[key] = value
        elif key in _COMPATIBLE_BUDGET_SPELLINGS:
            if budget_set:
                raise GenerationConfigError(
                    f"extra_body sets {key} while the recipe sets "
                    "generation.max_output_tokens — the curated budget maps to "
                    "max_tokens on this format, so the request would carry two "
                    f"budgets. Remove {key} from extras, or clear "
                    "generation.max_output_tokens to drive a native spelling from "
                    "extras."
                )
            if len(budget_spellings) > 1:
                raise GenerationConfigError(
                    "extra_body sets both max_tokens and max_completion_tokens — two "
                    "spellings of one output budget, and an endpoint may accept only "
                    "one. Keep exactly one."
                )
            consumed[key] = value
        elif key == "seed":
            # Pass-through: the endpoint is the authority on its seed semantics.
            consumed[key] = value
        elif key == "response_format":
            consumed[key] = _response_format_extras(
                value, structured_output=structured_output, schema_mode=schema_mode,
            )
        elif key == "prompt_cache_key":
            consumed[key] = value
        elif key == "prompt_cache_options":
            options = require_object_container("prompt_cache_options", value)
            check_cache_options(options)
            consumed[key] = options
        else:
            residual[key] = value
    return consumed, residual


def _response_format_extras(
    value: Any, *, structured_output: bool,
    schema_mode: SchemaMode,
) -> dict[str, Any]:
    """Format selection through extras: owned by the frozen schema when structured
    output uses schema-in-request; otherwise limited to the documented text/JSON-object modes, and a
    schema never travels through extras."""

    container = require_object_container("response_format", value)
    if structured_output and schema_mode == "schema-in-request":
        raise format_owned_error("openai-chat", "response_format")
    if container.get("type") == "json_schema":
        raise schema_through_extras_error("response_format")
    if container.get("type") not in ("text", "json_object"):
        raise undocumented_format_mode_error("response_format")
    return container


def prepare_request(
    request: ProviderRequest, generation: RecipeGenerationConfig
) -> PreparedRequest:
    """Fix one row's effective Chat Completions parameters, once, for evidence and
    dispatch.

    The v2 mapping: the curated budget maps to max_tokens, thinking_level maps to
    reasoning_effort verbatim (an open string — no closed set, no normalization),
    strict is sent only when the operator asked, and the resolved extras split into
    recognized native parameters and residual unknowns. media_resolution stays
    Gemini-only. Pure and credential-free.
    """

    consumed, residual = split_chat_extras(
        request.extra_body,
        thinking_set=generation.thinking_level is not None,
        budget_set=generation.max_output_tokens is not None,
        structured_output=request.structured_output,
        schema_mode=request.schema_mode,
    )

    parameters: dict[str, Any] = {}
    parameters.update(consumed)
    if generation.max_output_tokens is not None:
        parameters["max_tokens"] = generation.max_output_tokens
    if generation.thinking_level is not None:
        parameters["reasoning_effort"] = generation.thinking_level
    if (request.structured_output and request.schema_mode == "schema-in-request"
            and request.schema is not None):
        json_schema: dict[str, Any] = {
            "name": "genmaster_output",
            # The schema is shared by every job in the run; each row gets its own copy.
            "schema": copy.deepcopy(request.schema),
        }
        # Some endpoints accept `strict` and silently ignore it, so claiming enforcement
        # we did not ask for would be a lie. Send it only when the operator asked.
        if generation.strict_schema:
            json_schema["strict"] = True
        parameters["response_format"] = {"type": "json_schema", "json_schema": json_schema}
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
# open-string thinking_level control, not validation. Compatible vendors may spell
# their own efforts — any non-empty string is accepted and forwarded verbatim.
SUGGESTED_THINKING_LEVELS = ("none", "minimal", "low", "medium", "high", "xhigh", "max")


# The openai-chat contract: the adapter maps the output budget to max_tokens and
# thinking_level to reasoning_effort, and sends the strict flag (vendor grammar is the
# endpoint's business). Media resolution stays Gemini-only with no extras route.
CONTRACT = FormatContract(
    api_format="openai-chat",
    allows_base_url=True,
    prepare_request=prepare_request,
    suggested_thinking_levels=SUGGESTED_THINKING_LEVELS,
    default_base_url=DEFAULT_BASE_URL,
    dispositions={
        "max_output_tokens": ControlDisposition(handled=True),
        "thinking_level": ControlDisposition(handled=True),
        "media_resolution": ControlDisposition(
            handled=False,
            remedy=(
                "media_resolution applies to Gemini image, video and PDF parts only; the "
                "openai-chat API format has no such request field, and no "
                "extra_body route reaches one. Remove media_resolution from the recipe."
            ),
        ),
        "strict_schema": ControlDisposition(handled=True),
    },
)


def _choice_outcome(response: Any) -> tuple[str, ProviderOutcome]:
    """Extract text and completion evidence from one Chat Completions response.

    A response without completion metadata — no choice, no message, no
    finish_reason — is a provider-response error: with no finish reason there is
    no honest outcome to record, so success is never implied from content alone.
    """

    choices = getattr(response, "choices", None)
    if not isinstance(choices, (list, tuple)) or not choices:
        raise ProviderResponseError("Provider response did not contain completion choices.")
    message = getattr(choices[0], "message", None)
    if message is None:
        raise ProviderResponseError("Provider response choice did not contain a message.")
    finish_reason = getattr(choices[0], "finish_reason", None)
    if not isinstance(finish_reason, str) or not finish_reason:
        raise ProviderResponseError("Provider response choice did not contain a finish_reason.")

    content = getattr(message, "content", None)
    text = content if isinstance(content, str) else ""
    response_id = getattr(response, "id", None)
    if not isinstance(response_id, str) or not response_id:
        response_id = None

    if getattr(message, "tool_calls", None) or finish_reason in ("tool_calls", "function_call"):
        return text, ProviderOutcome(
            kind=OutcomeKind.UNSUPPORTED,
            status=finish_reason,
            detail="tool/function call",
            response_id=response_id,
        )
    refusal = getattr(message, "refusal", None)
    if isinstance(refusal, str) and refusal:
        return text, ProviderOutcome(
            kind=OutcomeKind.REFUSED,
            status=finish_reason,
            detail=refusal,
            response_id=response_id,
        )
    if finish_reason == "stop":
        return text, ProviderOutcome(
            kind=OutcomeKind.COMPLETED, status=finish_reason, response_id=response_id
        )
    if finish_reason == "length":
        return text, ProviderOutcome(
            kind=OutcomeKind.INCOMPLETE, status=finish_reason, response_id=response_id
        )
    if finish_reason == "content_filter":
        return text, ProviderOutcome(
            kind=OutcomeKind.REFUSED, status=finish_reason, response_id=response_id
        )
    return text, ProviderOutcome(
        kind=OutcomeKind.INCOMPLETE,
        status=finish_reason,
        detail=f"unrecognized finish_reason {finish_reason!r}",
        response_id=response_id,
    )


def _provider_report(response: Any) -> dict[str, Any]:
    """Extract Chat Completions' reported model and token counters."""

    report: dict[str, Any] = {}
    model = getattr(response, "model", None)
    if isinstance(model, str) and model:
        report["served_model"] = model
    usage = getattr(response, "usage", None)
    usage_report: dict[str, int] = {}
    if usage is not None:
        for attribute, key in (
            ("prompt_tokens", "input_tokens"),
            ("completion_tokens", "output_tokens"),
        ):
            value = getattr(usage, attribute, None)
            if isinstance(value, int) and not isinstance(value, bool):
                usage_report[key] = value
        details = getattr(usage, "completion_tokens_details", None)
        reasoning_tokens = getattr(details, "reasoning_tokens", None)
        if isinstance(reasoning_tokens, int) and not isinstance(reasoning_tokens, bool):
            usage_report["reasoning_tokens"] = reasoning_tokens
    if usage_report:
        report["usage"] = usage_report
    return report


class OpenAICompatibleConnector:
    """Connector for OpenAI Chat Completions-compatible APIs."""

    api_format = "openai-chat"
    SDK_TIMEOUT_SECONDS = 120.0

    def __init__(
        self,
        *,
        generation: RecipeGenerationConfig,
        api_key: str,
        client: Any | None = None,
    ) -> None:
        self.generation = generation
        self.api_key = api_key
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is not None:
            return self._client

        from openai import OpenAI

        kwargs: dict[str, Any] = {
            "api_key": self.api_key,
            "timeout": self.SDK_TIMEOUT_SECONDS,
            "max_retries": 0,
        }
        kwargs["base_url"] = self.generation.base_url or DEFAULT_BASE_URL
        kwargs["http_client"] = loopback_http_client(kwargs["base_url"])
        self._client = OpenAI(**kwargs)
        return self._client

    def generate(self, prepared: PreparedRequest) -> ProviderResponse:
        """Send the prepared request: encode content, then send the prepared values.

        No tuning is derived here — the effective native parameters come from the
        prepared object the attempt evidence recorded. Only identity (model) and
        content encoding are the connector's.
        """

        request = prepared.request
        kwargs: dict[str, Any] = {
            "model": self.generation.model,
            "messages": self._messages(prepared),
        }
        kwargs.update(prepared.parameters)

        try:
            response = self.client.chat.completions.create(**kwargs)
        except Exception as error:
            message = contextualize_provider_error(
                error,
                context=ProviderErrorContext(
                    api_format=self.api_format,
                    model=self.generation.model,
                    base_url=self.generation.base_url,
                    operation="chat completion",
                    job_id=request.job_id,
                    files=tuple(
                        (part.display_name or part.path.name, part.mime_type)
                        for part in request.file_parts
                    ),
                ),
                secrets=(self.api_key,),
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

        text, outcome = _choice_outcome(response)
        return ProviderResponse(
            text=text,
            raw=response,
            outcome=outcome,
            provider_report=_provider_report(response),
        )

    def _messages(self, prepared: PreparedRequest) -> list[dict[str, Any]]:
        request = prepared.request
        messages: list[dict[str, Any]] = []
        if request.system_instruction:
            messages.append({"role": "system", "content": request.system_instruction})
        messages.append({"role": "user", "content": _user_content(prepared)})
        return messages


def _user_content(prepared: PreparedRequest) -> str | list[dict[str, Any]]:
    """Plain string when there is nothing attached; content parts when there is.

    Shapes confirmed against live OpenAI documentation on 2026-08-21
    (developers.openai.com/api/docs/api-reference/chat/create). Both carry the bytes
    inline as a base64 data URL, so unlike Gemini there is no upload/delete lifecycle.
    An endpoint that cannot take one may reject the request — or ignore the part
    silently and answer anyway, so a clean answer is not proof the file was used.
    """

    request = prepared.request
    if not request.file_parts:
        return request.request_text

    parts: list[dict[str, Any]] = [{"type": "text", "text": request.request_text}]
    for attachment in prepared.attachments:
        file_part = attachment.part
        encoded = base64.b64encode(file_part.path.read_bytes()).decode("ascii")
        data_url = f"data:{file_part.mime_type};base64,{encoded}"
        if attachment.wire_type == "image":
            parts.append({"type": "image_url", "image_url": {"url": data_url}})
        else:
            parts.append(
                {
                    "type": "file",
                    "file": {
                        "filename": file_part.display_name or file_part.path.name,
                        "file_data": data_url,
                    },
                }
            )
    return parts
