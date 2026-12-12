"""Provider-neutral request and response models."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Protocol, Sequence

from genmaster.types import SchemaMode


@dataclass(frozen=True)
class GenerationFilePart:
    """A local file attached to one provider request."""

    path: Path
    mime_type: str
    display_name: str | None = None
    # Hash of the bytes read when the part was built, recorded in the attempt so two
    # attempts over a file that changed in between stay distinguishable. Adapters ignore it.
    sha256: str = ""


@dataclass(frozen=True)
class ProviderRequest:
    """One rendered generation request for a run job."""

    job_id: str
    request_text: str
    structured_output: bool
    schema: Optional[Dict[str, Any]]
    system_instruction: Optional[str]
    file_parts: Sequence[GenerationFilePart]
    # The effective provider extras for this job, resolved once by
    # build_provider_request so the adapter and the recorded request evidence cannot
    # disagree.
    extra_body: Dict[str, Any] = field(default_factory=dict)
    schema_mode: SchemaMode = field(kw_only=True)


@dataclass(frozen=True)
class PreparedAttachment:
    """One file part's dispatch plan, fixed at preparation time.

    ``wire_type`` is the format's content classification of the part: ``"image"`` or
    ``"file"`` for the OpenAI formats, ``"image"``/``"audio"``/``"video"``/
    ``"document"`` for Gemini. ``resolution`` is the media_resolution applied to this
    part (Gemini image, video and PDF parts only), else None. The part keeps its
    preparation-time sha256; uploaded URIs are transport details and stay with the
    connector.
    """

    part: GenerationFilePart
    wire_type: str
    resolution: str | None = None


@dataclass(frozen=True)
class PreparedRequest:
    """One row's request, prepared once and then recorded and dispatched as-is.

    The parameter contract hand-off: ``runs/requests.py::build_provider_request``
    resolves the row's content, the format's prepare function (registered on its
    FormatContract) fixes the effective native parameters and the attachment plan,
    and both the attempt evidence and the connector read this same object. Automatic
    retries of one attempt reuse it unchanged.

    - ``request``: the row-level content — rendered text, schema, resolved extras,
      file parts.
    - ``parameters``: the effective native parameters in the format's own wire/SDK
      spelling (Responses: ``max_output_tokens``/``reasoning``/``text``/
      ``prompt_cache_*``; Chat: ``max_tokens``/``reasoning_effort``/
      ``response_format``/recognized extras natives like ``seed``; Gemini sync:
      ``generation_config``/``response_format``; Gemini batch: ``generation_config``
      in the generateContent shape), plus residual unknown extras and Gemini's
      composed extras containers under ``extra_body``. Identity (model), content
      (input/messages/instructions) and fixed execution policy (store) are not here:
      the connector owns those.
    - ``attachments``: the per-part dispatch plan, parallel to
      ``request.file_parts``; empty when no dispatch plan exists (a batch evidence
      reconstruction, which is never dispatched).
    """

    request: ProviderRequest
    parameters: Dict[str, Any]
    attachments: tuple[PreparedAttachment, ...]


class OutcomeKind(str, Enum):
    """How the provider ended one response, independent of any text it carried."""

    COMPLETED = "completed"
    INCOMPLETE = "incomplete"
    REFUSED = "refused"
    UNSUPPORTED = "unsupported"


@dataclass(frozen=True)
class ProviderOutcome:
    """Completion evidence extracted from one provider response.

    Adapters derive it from provider metadata — status or finish reason,
    incomplete/refusal details, response id — never from the answer text.
    Execution uses it to keep incomplete or refused answers out of ordinary
    completions, and it is persisted beside the attempt text.
    """

    kind: OutcomeKind
    status: str | None = None
    detail: str | None = None
    response_id: str | None = None


@dataclass(frozen=True)
class ProviderResponse:
    """Provider response reduced to text, completion outcome, and response facts."""

    text: str
    raw: Any = None
    # None for older connectors and test fakes; current first-party response
    # adapters, including Gemini batch parsing, extract outcome evidence.
    outcome: ProviderOutcome | None = None
    # Sanitised provider-reported model, usage and applicable echoed settings.
    # Missing values stay absent rather than becoming zero or None.
    provider_report: Dict[str, Any] | None = None


class BatchState(str, Enum):
    """Provider-neutral batch lifecycle states."""

    UNKNOWN = "unknown"
    NONTERMINAL = "nonterminal"
    SUCCEEDED = "succeeded"
    PARTIALLY_SUCCEEDED = "partially_succeeded"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


@dataclass(frozen=True)
class BatchInputUpload:
    """One provider file resource uploaded while preparing a batch."""

    resource_name: str
    source_path: Path
    purpose: str
    uri: str | None = None


@dataclass(frozen=True)
class BatchPreparation:
    """Prepared JSONL and its explicitly tracked provider input resources."""

    jsonl_path: Path
    request_keys: tuple[str, ...]
    attachment_uploads: tuple[BatchInputUpload, ...]
    input_upload: BatchInputUpload

    @property
    def uploads(self) -> tuple[BatchInputUpload, ...]:
        """Return every input resource eligible for later cleanup."""

        return (*self.attachment_uploads, self.input_upload)


@dataclass(frozen=True)
class BatchStatus:
    """Provider batch status with raw and normalized state."""

    provider_name: str
    display_name: str | None
    raw_state: Any
    state: BatchState
    output_file_name: str | None
    error: Any = None
    raw: Any = None

    @property
    def terminal(self) -> bool:
        """Return whether the normalized provider state is terminal."""

        return self.state not in {BatchState.UNKNOWN, BatchState.NONTERMINAL}


@dataclass(frozen=True)
class BatchSubmission:
    """Result of one non-idempotent provider batch creation call."""

    provider_name: str
    display_name: str
    status: BatchStatus
    raw: Any = None


@dataclass(frozen=True)
class BatchLineResult:
    """One keyed response or per-request error from a batch result file."""

    key: str
    response: ProviderResponse | None
    error: Any = None
    raw: Any = None


class ProviderConnector(Protocol):
    """Protocol implemented by sync provider connectors."""

    api_format: str

    def generate(self, prepared: PreparedRequest) -> ProviderResponse:
        """Send one synchronous request, exactly as prepared."""
        raise NotImplementedError


class BatchProviderConnector(Protocol):
    """Structural protocol implemented only by batch-capable connectors."""

    api_format: str

    def prepare_batch(
        self,
        requests: Sequence[PreparedRequest],
        *,
        jsonl_path: Path,
        record_upload: Callable[[BatchInputUpload], None],
    ) -> BatchPreparation:
        """Upload inputs and render a JSONL file without creating a batch."""
        raise NotImplementedError

    def submit_batch(
        self, preparation: BatchPreparation, *, display_name: str
    ) -> BatchSubmission:
        """Perform the separate, non-idempotent batch creation call."""
        raise NotImplementedError

    def get_batch(self, provider_name: str) -> BatchStatus:
        """Fetch one provider batch by its provider-assigned name."""
        raise NotImplementedError

    def list_batches_by_display_name(self, display_name: str) -> Sequence[BatchStatus]:
        """Return every exact display-name match across all provider pages."""
        raise NotImplementedError

    def download_batch_results(self, status: BatchStatus) -> bytes:
        """Download the result file identified by a succeeded batch status."""
        raise NotImplementedError

    def parse_batch_result_line(self, line: str) -> BatchLineResult:
        """Parse one documented keyed response-or-error JSONL line."""
        raise NotImplementedError

    def cleanup_batch_inputs(self, uploads: Sequence[BatchInputUpload]) -> None:
        """Best-effort delete explicitly tracked provider input resources."""
        raise NotImplementedError
