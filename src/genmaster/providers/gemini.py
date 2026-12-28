"""Gemini provider connector."""

from __future__ import annotations

import copy
import json
import re
import time
from collections.abc import Mapping
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Sequence
from urllib.parse import urlsplit

from loguru import logger

from genmaster.errors import (
    GenerationConfigError,
    MissingApiKeyError,
    ProviderAmbiguousError,
    ProviderPermanentError,
    ProviderResponseError,
    ProviderRetryableResponseError,
    ProviderTransientError,
    ProviderUploadError,
)
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.contract import (
    NO_KEY,
    ControlDisposition,
    FormatContract,
    loopback_proxy_mounts,
    stay_at,
)
from genmaster.providers.errors import (
    other_address,
    provider_message,
    provider_resend_safety,
    provider_retry_after,
    provider_retryable_response,
    redact_sensitive_text,
)
from genmaster.providers.extra_body import (
    check_response_mode_rules,
    effort_collision_error,
    format_owned_error,
    reject_owned_collisions,
    reject_sdk_request_options,
    require_object_container,
    schema_through_extras_error,
)
from genmaster.providers.keys import needs_api_key
from genmaster.providers.models import (
    BatchInputUpload,
    BatchLineResult,
    BatchPreparation,
    BatchState,
    BatchStatus,
    BatchSubmission,
    GenerationFilePart,
    OutcomeKind,
    PreparedAttachment,
    PreparedRequest,
    ProviderOutcome,
    ProviderRequest,
    ProviderResponse,
)
from genmaster.types import SchemaMode

_MAX_BATCH_INPUT_BYTES = 2 * 1024**3

_FILE_ACTIVE_POLL_SECONDS = 1.0
_FILE_ACTIVE_TIMEOUT_SECONDS = 120.0

# Documented suggestions for the open-string curated controls (authoring hints, not
# validation — any non-empty string is accepted and sent verbatim).
# Passed explicitly, with vertexai=False, so the SDK never follows GOOGLE_GEMINI_BASE_URL
# or GOOGLE_GENAI_USE_VERTEXAI: a recipe reaches the endpoint its run records.
DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com/"
# Google's own API may hand a file to another of its hosts.
GOOGLE_HOSTS = ".googleapis.com"
# Pinned for the same reason: google-genai otherwise defaults to `v1` and follows
# GOOGLE_GENAI_API_VERSION, while the Interactions surface GenMaster sends is `v1beta`.
API_VERSION = "v1beta"

SUGGESTED_THINKING_LEVELS = ("minimal", "low", "medium", "high")
SUGGESTED_MEDIA_RESOLUTIONS = ("low", "medium", "high", "ultra_high")

# prepare_request() owns these interactions.create parameters outright — identity,
# content and the fixed store policy; extras cannot silently replace them.
OWNED_EXTRA_BODY_KEYS = ("model", "input", "system_instruction", "store")

# Agent and external interaction state would make one frozen row depend on a
# different lifecycle or provider-held state.
REFUSED_EXTRA_BODY_KEYS = (
    "agent",
    "agent_config",
    "previous_interaction_id",
    "environment",
    "cached_content",
    "webhook_config",
)

# This synchronous text path does not execute tools.
REJECTED_EXTRA_BODY_KEYS = ("tools",)

# The legacy alternate response-format route; its refusal names the admitted shape.
LEGACY_RESPONSE_FORMAT_EXTRA_BODY_KEYS = ("response_mime_type",)

# generate() reads one complete synchronous text response, never a stream or a
# background job. Explicit false remains a harmless provider default.
FALSE_ONLY_EXTRA_BODY_KEYS = ("stream", "background")

# One independent row reads one text result. Explicit ["text"] is harmless; every
# other modality would be requested but never consumed.
TEXT_ONLY_EXTRA_BODY_KEYS = ("response_modalities",)

# Declared generation_config children that select tool or non-text output modes.
GENERATION_CONFIG_REJECTED_KEYS = (
    "tool_choice",
    "image_config",
    "speech_config",
    "video_config",
)

# The remaining scalar native extra this adapter consumes directly. Vendor objects
# stay in the body-merge mapping so unknown siblings survive SDK serialization.
NATIVE_EXTRA_BODY_KEYS = ("service_tier",)


def split_gemini_extras(
    extras: Mapping[str, Any],
    *,
    thinking_set: bool,
    budget_set: bool,
    structured_output: bool,
    schema_mode: SchemaMode,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Split resolved extras into (recognized native parameters, residual extras).

    ``generation_config`` is a recognized container whose curated children collide at
    their actual paths; safe scalar natives are consumed directly; everything else is
    residual. The returned mappings are deep copies: preparation never aliases the
    frozen extras, and the SDK's whole-container body merge cannot drop or replace a
    shared object.
    """

    working = copy.deepcopy(dict(extras))
    reject_sdk_request_options("gemini", working)
    reject_owned_collisions("gemini", working, OWNED_EXTRA_BODY_KEYS)
    _reject_refused_extras(working)
    check_response_mode_rules(
        "gemini",
        working,
        rejected=REJECTED_EXTRA_BODY_KEYS,
        false_only=FALSE_ONLY_EXTRA_BODY_KEYS,
        one_only=(),
    )
    _check_response_mime_type(working)
    _check_response_modalities(working)

    consumed: dict[str, Any] = {}
    residual: dict[str, Any] = {}
    for key, value in working.items():
        if key == "generation_config":
            container = require_object_container("generation_config", value)
            if "thinking_level" in container and thinking_set:
                raise effort_collision_error("gemini", "generation_config.thinking_level")
            if "max_output_tokens" in container and budget_set:
                raise GenerationConfigError(
                    "extra_body sets generation_config.max_output_tokens while the "
                    "recipe sets generation.max_output_tokens — the curated value owns "
                    "the budget at that child path, even when the values are equal. "
                    "Remove it from the extra settings, or clear "
                    "generation.max_output_tokens to drive it from them."
                )
            _check_generation_config_modes(container)
            consumed[key] = container
        elif key == "response_format":
            consumed[key] = _response_format_extras(
                value,
                structured_output=structured_output,
                schema_mode=schema_mode,
            )
        elif key in NATIVE_EXTRA_BODY_KEYS:
            consumed[key] = value
        else:
            residual[key] = value
    return consumed, residual


def _reject_refused_extras(extras: Mapping[str, Any]) -> None:
    external = sorted(key for key in REFUSED_EXTRA_BODY_KEYS if key in extras)
    if external:
        raise GenerationConfigError(
            "extra_body keys reference an agent or external interaction state: "
            f"{', '.join(external)}. Every GenMaster row is an independent text "
            "request, so it cannot follow an agent lifecycle, resume another "
            "interaction, use provider-held environment or cache state, or deliver "
            "its result through a webhook. Remove them."
        )


def _check_response_mime_type(extras: Mapping[str, Any]) -> None:
    found = sorted(key for key in LEGACY_RESPONSE_FORMAT_EXTRA_BODY_KEYS if key in extras)
    if not found:
        return
    raise GenerationConfigError(
        f"extra_body sets {', '.join(found)}, the legacy alternate response-format "
        "route. Use response_format with one schema-free text JSON entry instead."
    )


def _check_response_modalities(extras: Mapping[str, Any]) -> None:
    if "response_modalities" not in extras:
        return
    value = extras["response_modalities"]
    if value == ["text"]:
        return
    raise GenerationConfigError(
        "extra_body requests response modes the gemini adapter cannot consume: "
        f"response_modalities={value!r} (only ['text'] is supported). GenMaster "
        "issues one synchronous request per row and reads one text result, so "
        "non-text responses are outside its contract."
    )


def _check_generation_config_modes(container: Mapping[str, Any]) -> None:
    rejected = [
        f"generation_config.{key}"
        for key in GENERATION_CONFIG_REJECTED_KEYS
        if key in container
    ]
    if rejected:
        raise GenerationConfigError(
            "extra_body requests response modes the gemini adapter cannot consume: "
            f"{', '.join(rejected)}. GenMaster issues one synchronous request per "
            "row and reads one text result, so tool-calling and non-text responses "
            "are outside its contract."
        )


def _response_format_extras(
    value: Any,
    *,
    structured_output: bool,
    schema_mode: SchemaMode,
) -> Any:
    """Admit one schema-free text JSON response format, never a schema."""

    if structured_output and schema_mode == "schema-in-request":
        raise format_owned_error("gemini", "response_format")
    entries = value if isinstance(value, list) else [value]
    if len(entries) != 1:
        raise _unsupported_response_format_error()
    entry = entries[0]
    if not isinstance(entry, dict):
        raise _unsupported_response_format_error()
    if "schema" in entry or "schema_" in entry:
        raise schema_through_extras_error("response_format")
    if entry.get("type") != "text" or entry.get("mime_type") != "application/json":
        raise _unsupported_response_format_error()
    return value


def _unsupported_response_format_error() -> GenerationConfigError:
    return GenerationConfigError(
        "extra_body sets response_format with an unsupported format mode: only one "
        "schema-free text JSON entry ({'type': 'text', 'mime_type': "
        "'application/json'}, or the same entry in a one-item list) may be selected "
        "through extra settings. Remove it or use that shape."
    )


def ensure_batch_extras_supported(
    extras: Mapping[str, Any], *, remedy_command: str = ""
) -> None:
    """Refuse extras before any Gemini batch client, upload or submission."""

    if not extras:
        return
    message = (
        "Batch runs cannot carry generation.extra_body: the gemini batch wire shape "
        "has no place for extra settings. Clear generation.extra_body, or run synchronously "
        "instead"
    )
    if remedy_command:
        message += f": {remedy_command}."
    else:
        message += "."
    raise GenerationConfigError(message)


def prepare_request(
    request: ProviderRequest, generation: RecipeGenerationConfig
) -> PreparedRequest:
    """Fix one row's effective Interactions parameters, once, for evidence and dispatch.

    Budget and thinking level (open strings, sent bare and verbatim) compose into an
    extras generation_config without replacing or mutating it; with no extras
    container they keep the existing native shape. media_resolution is planned per
    part — only image and video parts carry it. Pure and credential-free.
    """

    consumed, residual = split_gemini_extras(
        request.extra_body,
        thinking_set=generation.thinking_level is not None,
        budget_set=generation.max_output_tokens is not None,
        structured_output=request.structured_output,
        schema_mode=request.schema_mode,
    )
    generation_config = consumed.pop("generation_config", None)
    response_format = consumed.pop("response_format", None)

    parameters: dict[str, Any] = {}
    parameters.update(consumed)
    if generation_config is not None:
        if generation.max_output_tokens is not None:
            generation_config["max_output_tokens"] = generation.max_output_tokens
        if generation.thinking_level is not None:
            generation_config["thinking_level"] = generation.thinking_level
        # google-genai replaces a whole extra_body container, so curated and extras
        # children are composed into one fresh container that travels through the
        # body-merge route.
        residual["generation_config"] = generation_config
    else:
        native_generation_config: dict[str, Any] = {}
        if generation.max_output_tokens is not None:
            native_generation_config["max_output_tokens"] = generation.max_output_tokens
        if generation.thinking_level is not None:
            native_generation_config["thinking_level"] = generation.thinking_level
        if native_generation_config:
            parameters["generation_config"] = native_generation_config
    if response_format is not None:
        residual["response_format"] = response_format
    if (request.structured_output and request.schema_mode == "schema-in-request"
            and request.schema is not None):
        parameters["response_format"] = [
            {
                "type": "text",
                "mime_type": "application/json",
                # The schema is shared by every job in the run; each row gets its own copy.
                "schema": copy.deepcopy(request.schema),
            }
        ]
    if residual:
        parameters["extra_body"] = residual
    return PreparedRequest(
        request=request,
        parameters=parameters,
        attachments=tuple(
            _plan_attachment(part, generation.media_resolution)
            for part in request.file_parts
        ),
    )


def prepare_batch_request(
    request: ProviderRequest, generation: RecipeGenerationConfig
) -> PreparedRequest:
    """The same preparation in the batch builder's generateContent spelling.

    A different wire shape from sync, preserved verbatim: thinking nests under
    thinking_config and is uppercased, and the response format lives inside
    generation_config. generateContent has no per-part resolution field, so the
    attachment plan never carries one here. Pure and credential-free.
    """

    ensure_batch_extras_supported(
        request.extra_body if request.extra_body else generation.extra_body
    )
    generation_config: dict[str, Any] = {}
    if generation.max_output_tokens is not None:
        generation_config["max_output_tokens"] = generation.max_output_tokens
    if generation.thinking_level is not None:
        # The generateContent wire shape nests thinking under thinking_config and
        # spells levels uppercase; the Interactions path takes a bare lowercase field.
        generation_config["thinking_config"] = {
            "thinking_level": generation.thinking_level.upper()
        }
    if (request.structured_output and request.schema_mode == "schema-in-request"
            and request.schema is not None):
        # generateContent deprecated response_mime_type/response_json_schema in favor
        # of the per-modality response_format object. Its mime_type is the MimeType
        # enum name, not the literal MIME string the Interactions path sends.
        generation_config["response_format"] = {
            "text": {
                "mime_type": "APPLICATION_JSON",
                "schema": copy.deepcopy(request.schema),
            }
        }
    parameters: dict[str, Any] = {}
    if generation_config:
        parameters["generation_config"] = generation_config
    return PreparedRequest(
        request=request,
        parameters=parameters,
        attachments=tuple(
            PreparedAttachment(part=part, wire_type=_interaction_media_type(part.mime_type))
            for part in request.file_parts
        ),
    )


def _plan_attachment(
    part: GenerationFilePart, media_resolution: str | None
) -> PreparedAttachment:
    wire_type = _interaction_media_type(part.mime_type)
    # Resolution is planned for image, video and PDF parts, the media Gemini documents
    # it for. Other document parts (text, CSV, unknown types) and audio parts never
    # carry it; AudioContent is extra="allow", so a stray key would be forwarded
    # rather than dropped.
    resolution = (
        media_resolution
        if media_resolution is not None
        and (wire_type in ("image", "video") or part.mime_type == "application/pdf")
        else None
    )
    return PreparedAttachment(part=part, wire_type=wire_type, resolution=resolution)


# The gemini contract: Interactions handles the output budget, thinking level, and
# per-part media resolution natively; strict is an OpenAI-family flag with no Gemini
# wire field and no extras route to one.
CONTRACT = FormatContract(
    api_format="gemini",
    allows_base_url=True,
    prepare_request=prepare_request,
    prepare_batch_request=prepare_batch_request,
    suggested_thinking_levels=SUGGESTED_THINKING_LEVELS,
    suggested_media_resolutions=SUGGESTED_MEDIA_RESOLUTIONS,
    # generate() always sends store: false — a request, not a retention guarantee.
    # The generateContent batch line carries no store field.
    fixed_request_fields=(("store", False),),
    dispositions={
        "max_output_tokens": ControlDisposition(handled=True),
        "thinking_level": ControlDisposition(handled=True),
        "media_resolution": ControlDisposition(handled=True),
        "strict_schema": ControlDisposition(
            handled=False,
            remedy=(
                "strict_schema is an OpenAI-family request flag: Gemini applies the "
                "recipe's frozen schema without a strict toggle, and extra settings cannot add "
                "one. Clear strict_schema; structured output still applies."
            ),
        ),
    },
)


def _interaction_provider_report(response: Any) -> dict[str, Any]:
    """Extract an Interactions response's reported model and token counters."""

    report: dict[str, Any] = {}
    model = getattr(response, "model", None)
    if isinstance(model, str) and model:
        report["served_model"] = model
    usage = getattr(response, "usage", None)
    usage_report: dict[str, int] = {}
    if usage is not None:
        for attribute, key in (
            ("total_input_tokens", "input_tokens"),
            ("total_output_tokens", "output_tokens"),
            ("total_thought_tokens", "reasoning_tokens"),
        ):
            value = getattr(usage, attribute, None)
            if isinstance(value, int) and not isinstance(value, bool):
                usage_report[key] = value
    if usage_report:
        report["usage"] = usage_report
    return report


def _await_active_file(client: Any, uploaded_file: Any, *, label: str) -> Any:
    """Poll one uploaded file until the provider marks it usable.

    files.upload() returns before processing finishes. Referencing a file that is still
    PROCESSING is a 400, which classifies as permanent and would strand the job as
    non-retryable over a timing race. A poll timeout is ambiguous rather than
    resend-safe: the upload already reached the provider, so an automatic retry
    would re-upload and re-dispatch without knowing what the provider holds.

    ponytail: fixed 1s poll, no backoff. Add backoff if large-PDF runs show poll pressure.
    """

    deadline = time.monotonic() + _FILE_ACTIVE_TIMEOUT_SECONDS
    current = uploaded_file
    while True:
        state = getattr(current, "state", None)
        state_name = getattr(state, "name", state)
        if state_name == "ACTIVE" or state_name is None:
            return current
        if state_name == "FAILED":
            raise ProviderPermanentError(f"Provider failed to process {label}.")
        if time.monotonic() >= deadline:
            raise ProviderAmbiguousError(
                f"Provider did not finish processing {label} within "
                f"{int(_FILE_ACTIVE_TIMEOUT_SECONDS)}s."
            )
        time.sleep(_FILE_ACTIVE_POLL_SECONDS)
        current = client.files.get(name=current.name)


class GeminiConnector:
    """Official Gemini connector backed by the Google GenAI SDK."""

    api_format = "gemini"
    # For uploads and batch calls; an answer waits for the recipe's timeout_seconds.
    SDK_TIMEOUT_MILLISECONDS = 120_000

    def __init__(
        self,
        *,
        generation: RecipeGenerationConfig,
        api_key: str | None = None,
        env_path: Path | None = None,
        client: Any | None = None,
    ) -> None:
        self.generation = generation
        self.api_key = api_key
        self.env_path = env_path
        self._client = client

    @property
    def client(self) -> Any:
        if self._client is not None:
            return self._client
        from google import genai

        if not self.api_key and needs_api_key(self.generation):
            raise MissingApiKeyError(
                operation="generate content",
                env_path=self.env_path,
                api_format="gemini",
                env_var="GEMINI_API_KEY",
            )
        from google.genai import types

        retry_options = types.HttpRetryOptions(attempts=0)
        base_url = self.generation.base_url or DEFAULT_BASE_URL
        google = (urlsplit(base_url).hostname or "").endswith(GOOGLE_HOSTS)

        def drop_stand_in_key(request: Any) -> None:
            if not self.api_key:
                request.headers.pop("x-goog-api-key", None)

        http_options = types.HttpOptions(
            timeout=self.SDK_TIMEOUT_MILLISECONDS,
            retry_options=retry_options,
            base_url=base_url,
            api_version=API_VERSION,
            client_args={
                "mounts": loopback_proxy_mounts(base_url),
                "event_hooks": {
                    "request": [
                        stay_at(base_url, family=GOOGLE_HOSTS if google else None),
                        drop_stand_in_key,
                    ]
                },
            },
        )
        client = genai.Client(
            vertexai=False, api_key=self.api_key or NO_KEY, http_options=http_options
        )
        # google-genai's Interactions bridge translates this setting separately
        # from the legacy HTTP transport. The client normalizes attempts=0 to 1
        # while building its legacy retryer; restore the documented no-retry
        # value before the bridge is first accessed. Concurrent workers share this
        # connector, and the bridge fixes its retry count on first access, so the
        # client is published only once it is fully configured.
        api_client = getattr(client, "_api_client", None)
        if api_client is not None:
            api_client._http_options.retry_options.attempts = 0
        self._client = client
        return client

    def generate(self, prepared: PreparedRequest) -> ProviderResponse:
        """Send the prepared request: upload attachments, then send prepared values.

        No tuning is derived here — the effective native parameters come from the
        prepared object the attempt evidence recorded. The file upload/delete
        lifecycle and the uploaded-URI injection are transport details and stay here;
        the evidence keeps the preparation-time hashes honestly.
        """

        client = self.client
        request = prepared.request
        create_kwargs: dict[str, Any] = {
            "model": self.generation.model,
            "input": request.request_text,
            "store": False,
        }
        if request.system_instruction is not None:
            create_kwargs["system_instruction"] = request.system_instruction
        create_kwargs.update(prepared.parameters)

        uploaded_files: list[Any] = []
        try:
            for part in request.file_parts:
                upload_kwargs: dict[str, Any] = {"file": str(part.path)}
                if part.display_name:
                    upload_kwargs["config"] = {"display_name": part.display_name}
                label = part.display_name or part.path.name
                try:
                    uploaded = client.files.upload(**upload_kwargs)
                except Exception as upload_error:
                    raise _map_gemini_upload_error(
                        upload_error,
                        label=label,
                        secret=self.api_key,
                    ) from upload_error
                # The poll raises ProviderPermanentError for a deterministic state
                # failure; it must not pass through _map_gemini_upload_error, which
                # re-classifies anything unrecognized as ambiguous.
                uploaded_files.append(_await_active_file(client, uploaded, label=label))

            if uploaded_files:
                create_kwargs["input"] = _interaction_input(prepared, uploaded_files)

            response = client.interactions.create(
                **create_kwargs, timeout=self.generation.timeout_seconds
            )
        except (
            ProviderAmbiguousError,
            ProviderTransientError,
            ProviderPermanentError,
            ProviderRetryableResponseError,
            ProviderResponseError,
            ProviderUploadError,
        ):
            raise
        except Exception as error:
            raise _classify_gemini_error(
                error,
                secret=self.api_key,
                allow_retryable_response=True,
            ) from error
        finally:
            for uploaded_file in uploaded_files:
                uploaded_name = getattr(uploaded_file, "name", None)
                if not uploaded_name:
                    continue
                try:
                    client.files.delete(name=uploaded_name)
                except Exception as cleanup_error:
                    logger.warning(
                        "provider_file_cleanup_failed name={} error={}",
                        uploaded_name,
                        _safe_gemini_error_message(cleanup_error, secret=self.api_key),
                    )

        status = getattr(response, "status", None)
        if status == "incomplete":
            # The documented terminal cut-off status: the provider finished the
            # answer early (for example at the token budget). Return the partial
            # text with an INCOMPLETE outcome; the executor keeps it as
            # failed_validation evidence, or records failed_request when empty.
            text = getattr(response, "output_text", None)
            return ProviderResponse(
                text=text if isinstance(text, str) else "",
                raw=response,
                outcome=ProviderOutcome(
                    kind=OutcomeKind.INCOMPLETE,
                    status=status,
                    detail=_interaction_errors_detail(response, secret=self.api_key),
                    response_id=_interaction_response_id(response),
                ),
                provider_report=_interaction_provider_report(response),
            )
        if status != "completed":
            raise ProviderResponseError(_interaction_status_error(response, secret=self.api_key))
        text = getattr(response, "output_text", None)
        if not isinstance(text, str) or not text.strip():
            detail = _interaction_identity(response)
            suffix = f" {detail}" if detail else ""
            raise ProviderResponseError(
                f"Provider interaction completed without non-empty output_text.{suffix}"
            )
        return ProviderResponse(
            text=text,
            raw=response,
            outcome=ProviderOutcome(
                kind=OutcomeKind.COMPLETED,
                status=status,
                response_id=_interaction_response_id(response),
            ),
            provider_report=_interaction_provider_report(response),
        )

    def prepare_batch(
        self,
        requests: Sequence[PreparedRequest],
        *,
        jsonl_path: Path,
        record_upload: Callable[[BatchInputUpload], None],
    ) -> BatchPreparation:
        """Upload unique attachments and a rendered GenerateContent JSONL file."""

        client = self.client
        attachment_uploads: list[BatchInputUpload] = []
        uploads_by_identity: dict[tuple[Path, str], BatchInputUpload] = {}

        for prepared in requests:
            for part in prepared.request.file_parts:
                identity = (part.path, part.sha256)
                if identity in uploads_by_identity:
                    continue
                upload_kwargs: dict[str, Any] = {
                    "file": str(part.path),
                    "config": {"mime_type": part.mime_type},
                }
                if part.display_name:
                    upload_kwargs["config"]["display_name"] = part.display_name
                try:
                    uploaded_file = client.files.upload(**upload_kwargs)
                except Exception as error:
                    raise _classify_gemini_error(
                        error,
                        secret=self.api_key,
                    ) from error
                uploaded_file = _await_active_file(
                    client,
                    uploaded_file,
                    label=part.display_name or part.path.name,
                )
                upload = _tracked_upload(
                    uploaded_file,
                    source_path=part.path,
                    purpose="attachment",
                    require_uri=True,
                )
                record_upload(upload)
                attachment_uploads.append(upload)
                uploads_by_identity[identity] = upload

        jsonl_path.parent.mkdir(parents=True, exist_ok=True)
        with jsonl_path.open("w", encoding="utf-8", newline="\n") as jsonl_file:
            for prepared in requests:
                line = {
                    "key": prepared.request.job_id,
                    "request": _batch_generate_content_request(
                        prepared,
                        uploads_by_identity=uploads_by_identity,
                    ),
                }
                jsonl_file.write(
                    json.dumps(line, ensure_ascii=False, separators=(",", ":")) + "\n"
                )

        input_size = jsonl_path.stat().st_size
        if input_size > _MAX_BATCH_INPUT_BYTES:
            raise ProviderPermanentError(
                "Gemini batch input JSONL exceeds the 2 GB Files API limit "
                f"({input_size} bytes): {jsonl_path}."
            )

        try:
            uploaded_input = client.files.upload(
                file=str(jsonl_path),
                config={"display_name": jsonl_path.name, "mime_type": "jsonl"},
            )
        except Exception as error:
            raise _classify_gemini_error(
                error,
                secret=self.api_key,
            ) from error
        # batches.create() references the input file by resource name with no other
        # guard, so the same not-yet-ACTIVE race applies here.
        uploaded_input = _await_active_file(client, uploaded_input, label="batch input")
        input_upload = _tracked_upload(
            uploaded_input,
            source_path=jsonl_path,
            purpose="batch_input",
            require_uri=False,
        )
        record_upload(input_upload)
        return BatchPreparation(
            jsonl_path=jsonl_path,
            request_keys=tuple(prepared.request.job_id for prepared in requests),
            attachment_uploads=tuple(attachment_uploads),
            input_upload=input_upload,
        )

    def submit_batch(
        self,
        preparation: BatchPreparation,
        *,
        display_name: str,
    ) -> BatchSubmission:
        """Create a Gemini batch from an already uploaded JSONL input."""

        try:
            job = self.client.batches.create(
                model=self.generation.model,
                src=preparation.input_upload.resource_name,
                config={"display_name": display_name},
            )
        except Exception as error:
            raise _classify_gemini_error(
                error,
                secret=self.api_key,
            ) from error
        status = _batch_status(job)
        return BatchSubmission(
            provider_name=status.provider_name,
            display_name=display_name,
            status=status,
            raw=job,
        )

    def get_batch(self, provider_name: str) -> BatchStatus:
        """Fetch one Gemini batch by provider-assigned name."""

        try:
            job = self.client.batches.get(name=provider_name)
        except Exception as error:
            raise _classify_gemini_error(
                error,
                secret=self.api_key,
                only_reads=True,
            ) from error
        return _batch_status(job)

    def list_batches_by_display_name(self, display_name: str) -> tuple[BatchStatus, ...]:
        """Return all exact display-name matches from the SDK's paginated iterator."""

        try:
            jobs = self.client.batches.list()
            return tuple(
                _batch_status(job)
                for job in jobs
                if getattr(job, "display_name", None) == display_name
            )
        except ProviderResponseError:
            raise
        except Exception as error:
            raise _classify_gemini_error(
                error,
                secret=self.api_key,
                only_reads=True,
            ) from error

    def download_batch_results(self, status: BatchStatus) -> bytes:
        """Download a Gemini batch result through ``dest.file_name``."""

        if not status.output_file_name:
            raise ProviderResponseError(
                f"Gemini batch {status.provider_name} has no dest.file_name result."
            )
        try:
            return self.client.files.download(file=status.output_file_name)
        except Exception as error:
            raise _classify_gemini_error(
                error,
                secret=self.api_key,
                only_reads=True,
            ) from error

    def parse_batch_result_line(self, line: str) -> BatchLineResult:
        """Parse one documented keyed Gemini response-or-error JSONL object."""

        try:
            payload = json.loads(line)
        except (TypeError, json.JSONDecodeError) as error:
            raise ProviderResponseError(f"Malformed Gemini batch result line: {error}.") from error
        if not isinstance(payload, dict):
            raise ProviderResponseError("Malformed Gemini batch result line: expected an object.")
        key = payload.get("key")
        if not isinstance(key, str) or not key:
            raise ProviderResponseError(
                "Malformed Gemini batch result line: missing non-empty key."
            )
        has_response = payload.get("response") is not None
        has_error = payload.get("error") is not None
        if has_response == has_error:
            raise ProviderResponseError(
                "Malformed Gemini batch result line: expected exactly one response or error."
            )
        if has_error:
            return BatchLineResult(
                key=key,
                response=None,
                error=payload["error"],
                raw=payload,
            )
        response = payload["response"]
        return BatchLineResult(
            key=key,
            response=_batch_response(response),
            raw=payload,
        )

    def cleanup_batch_inputs(self, uploads: Sequence[BatchInputUpload]) -> None:
        """Best-effort delete only the input resources explicitly passed by the caller."""

        client = self.client
        deleted: set[str] = set()
        for upload in uploads:
            if upload.resource_name in deleted:
                continue
            deleted.add(upload.resource_name)
            try:
                client.files.delete(name=upload.resource_name)
            except Exception as error:
                if getattr(error, "code", None) == 404:
                    continue  # An interrupted deletion had already removed it.
                logger.warning(
                    "provider_file_cleanup_failed name={} error={}",
                    upload.resource_name,
                    _safe_gemini_error_message(error, secret=self.api_key),
                )


def _tracked_upload(
    uploaded_file: Any,
    *,
    source_path: Path,
    purpose: str,
    require_uri: bool,
) -> BatchInputUpload:
    resource_name = getattr(uploaded_file, "name", None)
    if not isinstance(resource_name, str) or not resource_name:
        raise ProviderResponseError(
            f"Gemini {purpose} upload for {source_path.name} did not return a resource name."
        )
    uri = getattr(uploaded_file, "uri", None)
    if require_uri and (not isinstance(uri, str) or not uri):
        raise ProviderResponseError(
            f"Gemini {purpose} upload for {source_path.name} did not return a URI."
        )
    return BatchInputUpload(
        resource_name=resource_name,
        source_path=source_path,
        purpose=purpose,
        uri=uri if isinstance(uri, str) and uri else None,
    )


def _batch_generate_content_request(
    prepared: PreparedRequest,
    *,
    uploads_by_identity: dict[tuple[Path, str], BatchInputUpload],
) -> dict[str, Any]:
    request = prepared.request
    parts: list[dict[str, Any]] = [{"text": request.request_text}]
    for file_part in request.file_parts:
        upload = uploads_by_identity[(file_part.path, file_part.sha256)]
        parts.append(
            {
                "file_data": {
                    "file_uri": upload.uri,
                    "mime_type": file_part.mime_type,
                }
            }
        )

    payload: dict[str, Any] = {
        "contents": [{"role": "user", "parts": parts}],
    }
    if request.system_instruction is not None:
        payload["system_instruction"] = {
            "parts": [{"text": request.system_instruction}]
        }

    # The prepared generation_config is already in the generateContent spelling.
    payload.update(prepared.parameters)
    return payload


_GEMINI_NONTERMINAL_BATCH_STATES = {
    "JOB_STATE_UNSPECIFIED",
    "JOB_STATE_QUEUED",
    "JOB_STATE_PENDING",
    "JOB_STATE_RUNNING",
    "JOB_STATE_CANCELLING",
    "JOB_STATE_PAUSED",
    "JOB_STATE_UPDATING",
}
_GEMINI_TERMINAL_BATCH_STATES = {
    "JOB_STATE_SUCCEEDED": BatchState.SUCCEEDED,
    "JOB_STATE_PARTIALLY_SUCCEEDED": BatchState.PARTIALLY_SUCCEEDED,
    "JOB_STATE_FAILED": BatchState.FAILED,
    "JOB_STATE_CANCELLED": BatchState.CANCELLED,
    "JOB_STATE_EXPIRED": BatchState.EXPIRED,
}


def _batch_status(job: Any) -> BatchStatus:
    provider_name = getattr(job, "name", None)
    if not isinstance(provider_name, str) or not provider_name:
        raise ProviderResponseError("Gemini batch response did not return a provider name.")
    raw_state = getattr(job, "state", None)
    state_value = raw_state.value if isinstance(raw_state, Enum) else raw_state
    if not isinstance(state_value, str):
        normalized_state = BatchState.UNKNOWN
    elif state_value in _GEMINI_NONTERMINAL_BATCH_STATES:
        normalized_state = BatchState.NONTERMINAL
    else:
        normalized_state = _GEMINI_TERMINAL_BATCH_STATES.get(
            state_value, BatchState.UNKNOWN
        )
    dest = getattr(job, "dest", None)
    output_file_name = getattr(dest, "file_name", None)
    if not isinstance(output_file_name, str) or not output_file_name:
        output_file_name = None
    display_name = getattr(job, "display_name", None)
    if not isinstance(display_name, str):
        display_name = None
    return BatchStatus(
        provider_name=provider_name,
        display_name=display_name,
        raw_state=raw_state,
        state=normalized_state,
        output_file_name=output_file_name,
        error=getattr(job, "error", None),
        raw=job,
    )


def _batch_response(response: Any) -> ProviderResponse:
    if not isinstance(response, dict):
        raise ProviderResponseError(
            "Malformed Gemini batch response: expected a response object."
        )
    provider_report = _batch_provider_report(response)
    candidates = response.get("candidates")
    feedback = response.get("promptFeedback") or {}
    blocked = feedback.get("blockReason") if isinstance(feedback, dict) else None
    if blocked and blocked != "BLOCK_REASON_UNSPECIFIED":
        return ProviderResponse(
            text="",
            raw=response,
            outcome=ProviderOutcome(
                kind=OutcomeKind.REFUSED,
                status=blocked,
                detail=feedback.get("blockReasonMessage"),
                response_id=response.get("responseId"),
            ),
            provider_report=provider_report,
        )
    if not isinstance(candidates, list) or not candidates:
        raise ProviderResponseError(
            "Malformed Gemini batch response: missing response candidates."
        )
    candidate = candidates[0]
    if not isinstance(candidate, dict):
        raise ProviderResponseError(
            "Malformed Gemini batch response: invalid first candidate."
        )
    content = candidate.get("content")
    parts = content.get("parts") if isinstance(content, dict) else None
    reason = candidate.get("finishReason")
    refusal_reasons = {
        "SAFETY", "RECITATION", "BLOCKLIST", "PROHIBITED_CONTENT", "SPII",
        "IMAGE_SAFETY", "IMAGE_PROHIBITED_CONTENT", "IMAGE_RECITATION",
    }
    if not isinstance(parts, list) and reason not in refusal_reasons:
        raise ProviderResponseError(
            "Malformed Gemini batch response: missing candidate content parts."
        )
    parts = parts if isinstance(parts, list) else []
    text = "".join(
        part["text"]
        for part in parts
        if isinstance(part, dict) and isinstance(part.get("text"), str)
    )
    non_text = any(
        isinstance(part, dict) and any(key in part for key in (
            "functionCall", "inlineData", "fileData", "executableCode", "codeExecutionResult",
        ))
        for part in parts
    )
    kind = (
        OutcomeKind.UNSUPPORTED if non_text else
        OutcomeKind.COMPLETED if reason == "STOP" else
        OutcomeKind.INCOMPLETE if reason == "MAX_TOKENS" else
        OutcomeKind.REFUSED if reason in refusal_reasons else
        OutcomeKind.UNSUPPORTED
    )
    return ProviderResponse(
        text=text,
        raw=response,
        outcome=ProviderOutcome(
            kind=kind,
            status=reason,
            detail=candidate.get("finishMessage"),
            response_id=response.get("responseId"),
        ),
        provider_report=provider_report,
    )


def _batch_provider_report(response: Mapping[str, Any]) -> dict[str, Any]:
    """Extract a GenerateContent batch result's reported model and token counters."""

    report: dict[str, Any] = {}
    model = response.get("modelVersion")
    if isinstance(model, str) and model:
        report["served_model"] = model
    usage = response.get("usageMetadata")
    usage_report: dict[str, int] = {}
    if isinstance(usage, Mapping):
        for source, key in (
            ("promptTokenCount", "input_tokens"),
            ("candidatesTokenCount", "output_tokens"),
            ("thoughtsTokenCount", "reasoning_tokens"),
        ):
            value = usage.get(source)
            if isinstance(value, int) and not isinstance(value, bool):
                usage_report[key] = value
    if usage_report:
        report["usage"] = usage_report
    return report


def _interaction_input(
    prepared: PreparedRequest,
    uploaded_files: list[Any],
) -> list[dict[str, Any]]:
    request = prepared.request
    content: list[dict[str, Any]] = [{"type": "text", "text": request.request_text}]
    for attachment, uploaded_file in zip(prepared.attachments, uploaded_files, strict=True):
        part = attachment.part
        uri = getattr(uploaded_file, "uri", None)
        if not isinstance(uri, str) or not uri:
            raise ProviderResponseError(
                f"Provider upload for {part.display_name or part.path.name} did not return a URI."
            )
        content_item: dict[str, Any] = {
            "type": attachment.wire_type,
            "uri": uri,
            "mime_type": part.mime_type,
        }
        if attachment.resolution is not None:
            content_item["resolution"] = attachment.resolution
        content.append(content_item)
    return content


def _interaction_media_type(mime_type: str) -> str:
    for family in ("image", "audio", "video"):
        if mime_type.startswith(f"{family}/"):
            return family
    return "document"


def _interaction_response_id(response: Any) -> str | None:
    interaction_id = getattr(response, "id", None)
    if isinstance(interaction_id, str) and interaction_id:
        return interaction_id
    return None


def _interaction_identity(response: Any) -> str:
    interaction_id = _interaction_response_id(response)
    if interaction_id:
        return f"Interaction id: {interaction_id}."
    return ""


def _interaction_status_error(response: Any, *, secret: str | None) -> str:
    status = getattr(response, "status", None)
    pieces = [f"Provider interaction returned status {status!r}."]
    identity = _interaction_identity(response)
    if identity:
        pieces.append(identity)
    errors = getattr(response, "errors", None)
    if errors:
        pieces.append(f"Provider errors: {errors!s}.")
    return _safe_gemini_error_message(" ".join(pieces), secret=secret)


def _interaction_errors_detail(response: Any, *, secret: str | None) -> str | None:
    errors = getattr(response, "errors", None)
    if not errors:
        return None
    return _safe_gemini_error_message(f"provider errors: {errors!s}", secret=secret)


def _map_gemini_upload_error(
    error: Exception,
    *,
    label: str,
    secret: str | None = None,
) -> ProviderTransientError | ProviderUploadError | ProviderPermanentError:
    # Only a synchronous generate uploads through here, and it uploads before it sends
    # the generation request: an uncertain upload is not an uncertain generation.
    provider_error = _classify_gemini_error(
        error,
        secret=secret,
    )
    safe_message = _safe_gemini_error_message(error, secret=secret)
    if isinstance(provider_error, ProviderAmbiguousError):
        return ProviderUploadError(
            f"Upload failed for {label}: {type(error).__name__}: {safe_message}"
        )
    if isinstance(provider_error, ProviderTransientError):
        return ProviderTransientError(
            f"Upload failed for {label}: {safe_message}",
            retry_after=provider_error.retry_after,
        )
    if isinstance(provider_error, ProviderPermanentError):
        return ProviderPermanentError(f"Upload failed for {label}: {safe_message}")
    return ProviderUploadError(
        f"Upload failed for {label}: {type(error).__name__}: {safe_message}"
    )


def _classify_gemini_error(
    error: Exception,
    *,
    secret: str | None = None,
    allow_retryable_response: bool = False,
    only_reads: bool = False,
) -> (
    ProviderTransientError
    | ProviderRetryableResponseError
    | ProviderAmbiguousError
    | ProviderPermanentError
):
    """Map an SDK failure to the dispatch-ownership taxonomy.

    Resend-safe only on affirmative connect-stage evidence (no provider request
    bytes were sent). Generation may opt into the narrow retryable-reply rule;
    other status replies prove receipt and stay ambiguous unless they are ordinary
    client rejections. A wrapper class name is not stage evidence.
    """

    message = _safe_gemini_error_message(error, secret=secret)
    if only_reads and other_address(error):
        # Asking again gets the same answer, and this call started nothing that could be billed.
        return ProviderPermanentError(message)
    if allow_retryable_response:
        retryable_reply = provider_retryable_response(error)
        if retryable_reply is not None:
            status_code, retry_after = retryable_reply
            return ProviderRetryableResponseError(
                message,
                status_code=status_code,
                retry_after=retry_after,
            )
    safety = provider_resend_safety(error)
    if safety == "resend_safe":
        return ProviderTransientError(message, retry_after=provider_retry_after(error))
    if safety == "permanent":
        return ProviderPermanentError(message)
    return ProviderAmbiguousError(message)


def _safe_gemini_error_message(error: object, *, secret: str | None) -> str:
    secrets = (secret,) if secret else ()
    # The SDK's timeout message goes on to advise a setting of its own client.
    message = provider_message(error)
    text = re.sub(r"(Request timed out\.) This is a client-side timeout\..*", r"\1", message)
    return redact_sensitive_text(text, secrets=secrets)
