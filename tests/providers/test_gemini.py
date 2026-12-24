import builtins
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import httpx2
import pytest

from genmaster.errors import (
    ProviderAmbiguousError,
    ProviderPermanentError,
    ProviderResponseError,
    ProviderRetryableResponseError,
    ProviderTransientError,
)
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.gemini import GeminiConnector, prepare_request
from genmaster.providers.models import (
    GenerationFilePart,
    OutcomeKind,
    ProviderRequest,
    ProviderResponse,
)


def _generate(connector: GeminiConnector, request: ProviderRequest) -> ProviderResponse:
    # Dispatch consumes a prepared object; preparing with the connector's frozen
    # generation config mirrors the production path (registry prepare + generate).
    return connector.generate(prepare_request(request, connector.generation))


def _request(
    *,
    request_text: str = "hello",
    structured_output: bool = False,
    schema: dict[str, Any] | None = None,
    system_instruction: str | None = None,
    file_parts: tuple[GenerationFilePart, ...] = (),
) -> ProviderRequest:
    return ProviderRequest(
        job_id="0001",
        request_text=request_text,
        structured_output=structured_output,
        schema=schema,
        system_instruction=system_instruction,
        file_parts=file_parts,
        schema_mode="schema-in-request",
    )


def _write_bytes(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


class _Files:
    def __init__(
        self,
        *,
        upload_error: Exception | None = None,
        upload_state: str | None = None,
        activate_after_gets: int = 0,
    ) -> None:
        self.upload_error = upload_error
        self.upload_state = upload_state
        self.activate_after_gets = activate_after_gets
        self.uploads: list[dict[str, object]] = []
        self.deleted: list[str] = []
        self.get_calls = 0

    def upload(self, **kwargs):
        self.uploads.append(kwargs)
        if self.upload_error is not None:
            raise self.upload_error
        upload_number = len(self.uploads)
        return SimpleNamespace(
            name=f"files/uploaded-{upload_number}",
            uri=f"https://files.example/uploaded-{upload_number}",
            state=self.upload_state,
        )

    def get(self, *, name):
        self.get_calls += 1
        state = "ACTIVE" if self.get_calls >= self.activate_after_gets else "PROCESSING"
        return SimpleNamespace(
            name=name,
            uri=f"https://files.example/{name.removeprefix('files/')}",
            state=state,
        )

    def delete(self, *, name):
        self.deleted.append(name)


_MISSING = object()


class _Interactions:
    def __init__(
        self,
        *,
        status: str = "completed",
        output_text: object = "generated text",
        error: Exception | None = None,
        interaction_id: str = "int-test",
        errors: object = None,
        model: str | None = None,
        usage: object = None,
    ) -> None:
        self.status = status
        self.output_text = output_text
        self.error = error
        self.interaction_id = interaction_id
        self.errors = errors
        self.model = model
        self.usage = usage
        self.kwargs: dict[str, object] | None = None

    def create(self, **kwargs):
        self.kwargs = kwargs
        if self.error is not None:
            raise self.error
        response = SimpleNamespace(
            status=self.status,
            id=self.interaction_id,
            errors=self.errors,
            model=self.model,
            usage=self.usage,
        )
        if self.output_text is not _MISSING:
            response.output_text = self.output_text
        return response


class _Client:
    def __init__(
        self,
        *,
        interactions: _Interactions | None = None,
        files: _Files | None = None,
    ) -> None:
        self.interactions = interactions or _Interactions()
        self.files = files or _Files()


class _StatusError(Exception):
    def __init__(
        self,
        status_code: int,
        message: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.response = SimpleNamespace(headers=headers or {})


def _connector(
    *,
    interactions: _Interactions | None = None,
    files: _Files | None = None,
    model: str = "gemini-2.5-flash",
    max_output_tokens: int | None = None,
    media_resolution: str | None = None,
    api_key: str = "key",
) -> GeminiConnector:
    return GeminiConnector(
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            model=model,
            max_output_tokens=max_output_tokens,
            media_resolution=media_resolution,
        ),
        api_key=api_key,
        client=_Client(interactions=interactions, files=files),
    )


def test_legacy_generation_setting_cannot_reach_gemini_requests() -> None:
    legacy_option = "temper" "ature"
    interactions = _Interactions()
    _generate(GeminiConnector(
        generation=RecipeGenerationConfig.model_validate(
            {
                "model": "gemini-2.5-flash",
                legacy_option: 0.4,
                "max_output_tokens": 512,
            }
        ),
        api_key="key",
        client=_Client(interactions=interactions),
    ), _request())

    assert interactions.kwargs is not None
    assert legacy_option not in interactions.kwargs
    generation_config = interactions.kwargs["generation_config"]
    assert isinstance(generation_config, dict)
    assert legacy_option not in generation_config


def test_gemini_connector_passes_runtime_generation_options_system_and_schema() -> None:
    schema = {"type": "object", "properties": {"summary": {"type": "string"}}}
    interactions = _Interactions(output_text="generated text")
    response = _generate(_connector(interactions=interactions, max_output_tokens=512), 
        _request(
            request_text="row payload",
            structured_output=True,
            schema=schema,
            system_instruction="stable system prompt",
        )
    )

    assert response.text == "generated text"
    assert interactions.kwargs == {
        "model": "gemini-2.5-flash",
        "input": "row payload",
        "system_instruction": "stable system prompt",
        "generation_config": {"max_output_tokens": 512},
        "response_format": [
            {"type": "text", "mime_type": "application/json", "schema": schema}
        ],
        "store": False,
        "timeout": 120,
    }


def test_gemini_connector_uses_string_input_and_omits_unused_options() -> None:
    interactions = _Interactions()

    _generate(_connector(interactions=interactions), _request(request_text="row payload"))

    assert interactions.kwargs == {
        "model": "gemini-2.5-flash",
        "input": "row payload",
        "store": False,
        "timeout": 120,
    }


def test_a_completed_interaction_carries_outcome_evidence() -> None:
    response = _generate(_connector(
        interactions=_Interactions(status="completed", interaction_id="int-1")
    ), _request())

    assert response.text == "generated text"
    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.COMPLETED
    assert response.outcome.status == "completed"
    assert response.outcome.response_id == "int-1"


def test_gemini_client_sets_finite_timeout_and_disables_sdk_retries(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import google.genai as genai

    captured: dict[str, object] = {}

    class _SdkClient:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    monkeypatch.setattr(genai, "Client", _SdkClient)
    connector = GeminiConnector(
        generation=RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", model="gemini-2.5-flash"),
        api_key="secret-key",
    )

    connector.client

    http_options = cast(Any, captured["http_options"])
    assert http_options.timeout > 0
    assert http_options.retry_options is not None
    assert http_options.retry_options.attempts == 0


def test_gemini_client_honours_recipe_base_url(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import google.genai as genai

    captured: dict[str, object] = {}

    class _SdkClient:
        def __init__(self, **kwargs: object) -> None:
            captured.update(kwargs)

    monkeypatch.setattr(genai, "Client", _SdkClient)
    connector = GeminiConnector(
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            model="gemini-2.5-flash",
            base_url="http://127.0.0.1:8767",
        ),
        api_key="secret-key",
    )

    connector.client

    http_options = cast(Any, captured["http_options"])
    assert http_options.base_url == "http://127.0.0.1:8767"


@pytest.mark.parametrize(
    "model",
    ["gemini-3.1-pro-preview", "gemini-3.7-flash", "gemini-3.5-flash"],
)
def test_gemini_3_models_send_max_output_tokens(model: str) -> None:
    interactions = _Interactions()

    _generate(_connector(
        interactions=interactions,
        model=model,
        max_output_tokens=512,
    ), _request(request_text="row payload"))

    assert interactions.kwargs is not None
    assert interactions.kwargs["generation_config"] == {"max_output_tokens": 512}


def test_gemini_connector_sends_thinking_level() -> None:
    interactions = _Interactions()

    _generate(GeminiConnector(
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            model="gemini-3.7-flash",
            thinking_level="low",
        ),
        api_key="key",
        client=_Client(interactions=interactions),
    ), _request(request_text="row payload"))

    assert interactions.kwargs is not None
    assert interactions.kwargs["generation_config"] == {"thinking_level": "low"}


@pytest.mark.parametrize(
    ("name", "mime_type", "media_type", "media_resolution"),
    [
        ("chart.png", "image/png", "image", None),
        ("recording.mp3", "audio/mpeg", "audio", None),
        ("report.pdf", "application/pdf", "document", None),
        ("notes.csv", "text/csv", "document", None),
        ("clip.mp4", "video/mp4", "video", None),
        ("payload.bin", "application/x-custom", "document", None),
        ("scan.jpeg", "image/jpeg", "image", "ultra_high"),
        ("clip-hd.mp4", "video/mp4", "video", "ultra_high"),
        ("report-hd.pdf", "application/pdf", "document", "medium"),
        ("notes-hd.csv", "text/csv", "document", "medium"),
        ("recording-hd.mp3", "audio/mpeg", "audio", "ultra_high"),
    ],
)
def test_gemini_attachment_becomes_typed_interaction_media(
    tmp_path: Path,
    name: str,
    mime_type: str,
    media_type: str,
    media_resolution: str | None,
) -> None:
    path = _write_bytes(tmp_path / name, b"attachment")
    files = _Files()
    interactions = _Interactions()

    response = _generate(_connector(
        interactions=interactions,
        files=files,
        media_resolution=media_resolution,
    ), 
        _request(
            request_text="Analyze the attached file.",
            file_parts=(
                GenerationFilePart(path=path, mime_type=mime_type, display_name=name),
            ),
        )
    )

    # media_resolution=None must produce a request dict without the key; only image,
    # video and PDF parts carry it.
    media_item: dict[str, object] = {
        "type": media_type,
        "uri": "https://files.example/uploaded-1",
        "mime_type": mime_type,
    }
    if media_resolution is not None and (
        media_type in ("image", "video") or mime_type == "application/pdf"
    ):
        media_item["resolution"] = media_resolution
    assert response.text == "generated text"
    assert files.uploads == [{"file": str(path), "config": {"display_name": name}}]
    assert interactions.kwargs == {
        "model": "gemini-2.5-flash",
        "input": [
            {"type": "text", "text": "Analyze the attached file."},
            media_item,
        ],
        "store": False,
        "timeout": 120,
    }
    assert files.deleted == ["files/uploaded-1"]


def test_generate_waits_for_uploaded_file_to_become_active(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("genmaster.providers.gemini._FILE_ACTIVE_POLL_SECONDS", 0)
    path = _write_bytes(tmp_path / "scan.png", b"image")
    files = _Files(upload_state="PROCESSING", activate_after_gets=2)
    interactions = _Interactions()

    response = _generate(_connector(interactions=interactions, files=files), 
        _request(
            request_text="Describe the image.",
            file_parts=(
                GenerationFilePart(path=path, mime_type="image/png", display_name="scan.png"),
            ),
        )
    )

    assert response.text == "generated text"
    assert files.get_calls == 2


def test_generate_fails_permanently_when_upload_processing_fails(tmp_path: Path) -> None:
    path = _write_bytes(tmp_path / "scan.png", b"image")
    files = _Files(upload_state="FAILED")
    interactions = _Interactions()

    with pytest.raises(ProviderPermanentError, match="failed to process scan.png"):
        _generate(_connector(interactions=interactions, files=files), 
            _request(
                request_text="Describe the image.",
                file_parts=(
                    GenerationFilePart(
                        path=path,
                        mime_type="image/png",
                        display_name="scan.png",
                    ),
                ),
            )
        )
    assert interactions.kwargs is None


def test_gemini_pdf_interaction_combines_media_and_structured_output(tmp_path: Path) -> None:
    schema = {"type": "object", "properties": {"summary": {"type": "string"}}}
    pdf_path = _write_bytes(tmp_path / "a.pdf", b"%PDF-1.4 alpha")
    interactions = _Interactions(output_text='{"summary": "generated"}')
    files = _Files()

    _generate(_connector(
        interactions=interactions,
        files=files,
        model="gemini-3.7-flash",
    ), 
        _request(
            request_text="Analyze the attached file.",
            structured_output=True,
            schema=schema,
            file_parts=(
                GenerationFilePart(
                    path=pdf_path,
                    mime_type="application/pdf",
                    display_name="a.pdf",
                ),
            ),
        )
    )

    assert interactions.kwargs is not None
    assert interactions.kwargs["input"] == [
        {"type": "text", "text": "Analyze the attached file."},
        {
            "type": "document",
            "uri": "https://files.example/uploaded-1",
            "mime_type": "application/pdf",
        },
    ]
    assert interactions.kwargs["response_format"] == [
        {"type": "text", "mime_type": "application/json", "schema": schema}
    ]
    assert files.deleted == ["files/uploaded-1"]


def test_gemini_connector_rejects_upload_without_uri_and_cleans_it_up(tmp_path: Path) -> None:
    path = _write_bytes(tmp_path / "a.pdf", b"%PDF-1.4")
    files = _Files()

    def upload_without_uri(**kwargs):
        files.uploads.append(kwargs)
        return SimpleNamespace(name="files/uploaded-1")

    files.upload = upload_without_uri  # type: ignore[method-assign]

    with pytest.raises(ProviderResponseError, match="did not return a URI"):
        _generate(_connector(files=files), 
            _request(
                file_parts=(GenerationFilePart(path=path, mime_type="application/pdf"),)
            )
        )

    assert files.deleted == ["files/uploaded-1"]


def test_gemini_connector_upload_error_names_failing_file_and_cleans_previous_upload(
    tmp_path: Path,
) -> None:
    paper_a = _write_bytes(tmp_path / "paper-a.pdf", b"%PDF-1.4 a")
    paper_b = _write_bytes(tmp_path / "paper-b.pdf", b"%PDF-1.4 b")
    files = _Files()

    def upload_with_second_failure(**kwargs):
        files.uploads.append(kwargs)
        if len(files.uploads) == 1:
            return SimpleNamespace(
                name="files/uploaded-a",
                uri="https://files.example/uploaded-a",
            )
        raise _StatusError(503, "quota")

    files.upload = upload_with_second_failure  # type: ignore[method-assign]

    from genmaster.errors import ProviderUploadError

    with pytest.raises(ProviderUploadError) as exc_info:
        _generate(_connector(files=files),
            _request(
                file_parts=(
                    GenerationFilePart(
                        path=paper_a,
                        mime_type="application/pdf",
                        display_name="paper-a.pdf",
                    ),
                    GenerationFilePart(
                        path=paper_b,
                        mime_type="application/pdf",
                        display_name="paper-b.pdf",
                    ),
                )
            )
        )

    assert "paper-b.pdf" in str(exc_info.value)
    assert files.deleted == ["files/uploaded-a"]
    assert isinstance(exc_info.value.__cause__, _StatusError)


def test_gemini_connector_upload_permanent_error_names_failing_file(tmp_path: Path) -> None:
    paper = _write_bytes(tmp_path / "paper-a.pdf", b"%PDF-1.4 a")
    files = _Files(upload_error=_StatusError(400, "bad pdf"))

    with pytest.raises(ProviderPermanentError) as exc_info:
        _generate(_connector(files=files), 
            _request(
                file_parts=(
                    GenerationFilePart(
                        path=paper,
                        mime_type="application/pdf",
                        display_name="paper-a.pdf",
                    ),
                )
            )
        )

    assert "paper-a.pdf" in str(exc_info.value)
    assert files.deleted == []
    assert isinstance(exc_info.value.__cause__, _StatusError)


def test_gemini_connector_unknown_upload_error_is_an_upload_error(tmp_path: Path) -> None:
    from genmaster.errors import ProviderUploadError

    paper = _write_bytes(tmp_path / "paper-a.pdf", b"%PDF-1.4 a")
    files = _Files(upload_error=ValueError("busted pdf"))

    with pytest.raises(ProviderUploadError) as exc_info:
        _generate(_connector(files=files), 
            _request(
                file_parts=(
                    GenerationFilePart(
                        path=paper,
                        mime_type="application/pdf",
                        display_name="paper-a.pdf",
                    ),
                )
            )
        )

    message = str(exc_info.value)
    assert "paper-a.pdf" in message
    assert "ValueError" in message
    assert "busted pdf" in message
    assert isinstance(exc_info.value.__cause__, ValueError)


@pytest.mark.parametrize(
    ("error", "expected_error"),
    [
        # Status-coded replies prove the provider received the request bytes.
        (_StatusError(503, "service unavailable"), ProviderAmbiguousError),
        (_StatusError(429, "rate limited"), ProviderRetryableResponseError),
        (_StatusError(400, "bad request"), ProviderPermanentError),
    ],
)
def test_gemini_connector_classifies_status_shaped_provider_errors(
    error: Exception,
    expected_error: type[Exception],
) -> None:
    interactions = _Interactions(error=error)

    with pytest.raises(expected_error) as exc_info:
        _generate(_connector(interactions=interactions), _request())

    assert exc_info.value.__cause__ is error


@pytest.mark.parametrize(
    ("status_code", "headers", "expected_error"),
    [
        (429, {}, ProviderRetryableResponseError),
        (429, {"Retry-After": "later"}, ProviderRetryableResponseError),
        (503, {"Retry-After": "120"}, ProviderRetryableResponseError),
        (503, {}, ProviderAmbiguousError),
        (503, {"Retry-After": "later"}, ProviderAmbiguousError),
        (500, {"Retry-After": "1"}, ProviderAmbiguousError),
        (502, {"Retry-After": "1"}, ProviderAmbiguousError),
        (504, {"Retry-After": "1"}, ProviderAmbiguousError),
    ],
)
def test_gemini_classifies_only_eligible_provider_replies(
    status_code: int,
    headers: dict[str, str],
    expected_error: type[Exception],
) -> None:
    error = _StatusError(status_code, "provider reply", headers=headers)

    with pytest.raises(expected_error) as exc_info:
        _generate(_connector(interactions=_Interactions(error=error)), _request())

    assert exc_info.value.__cause__ is error
    if isinstance(exc_info.value, ProviderRetryableResponseError):
        assert exc_info.value.status_code == status_code
        assert exc_info.value.retry_after == (120 if status_code == 503 else None)


def test_gemini_connector_classifies_public_google_errors() -> None:
    from google.genai import errors

    cases = [
        (errors.ClientError(400, {"error": {"message": "bad request"}}), ProviderPermanentError),
        (errors.ServerError(503, {"error": {"message": "unavailable"}}), ProviderAmbiguousError),
    ]

    for error, expected_error in cases:
        with pytest.raises(expected_error) as exc_info:
            _generate(_connector(interactions=_Interactions(error=error)), _request())
        assert exc_info.value.__cause__ is error


def test_connector_does_not_import_unused_private_error_namespace(monkeypatch) -> None:
    original_import = builtins.__import__

    def without_compat_errors(name, globals=None, locals=None, fromlist=(), level=0):
        if name == "google.genai._gaos.lib" and "compat_errors" in fromlist:
            raise ImportError("unused private error namespace is unavailable")
        return original_import(name, globals, locals, fromlist, level)

    monkeypatch.setattr(builtins, "__import__", without_compat_errors)
    assert _generate(_connector(), _request()).text == "generated text"


def test_gemini_connector_classifies_nextgen_compat_errors() -> None:
    from google.genai._gaos.lib import compat_errors

    request = httpx2.Request("POST", "https://generativelanguage.googleapis.com")
    cases = [
        (
            compat_errors.BadRequestError(
                "bad request",
                response=httpx2.Response(400, request=request),
                body={"error": "bad request"},
            ),
            ProviderPermanentError,
        ),
        (
            compat_errors.InternalServerError(
                "unavailable",
                response=httpx2.Response(503, request=request),
                body={"error": "unavailable"},
            ),
            ProviderAmbiguousError,
        ),
        (
            compat_errors.APIConnectionError(message="connection dropped", request=request),
            ProviderAmbiguousError,
        ),
    ]

    for error, expected_error in cases:
        with pytest.raises(expected_error) as exc_info:
            _generate(_connector(interactions=_Interactions(error=error)), _request())
        assert exc_info.value.__cause__ is error


def test_gemini_connector_classifies_connect_stage_failure_as_resend_safe() -> None:
    interactions = _Interactions(error=httpx2.ConnectError("connection refused"))

    with pytest.raises(ProviderTransientError, match="connection refused") as exc_info:
        _generate(_connector(interactions=interactions), _request())

    assert isinstance(exc_info.value.__cause__, httpx2.ConnectError)


def test_gemini_connector_does_not_classify_wrapped_connect_failure_by_wrapper_name() -> None:
    # An SDK wrapper whose httpx-level cause is a connect failure is resend-safe;
    # the same wrapper shape around a read timeout would be ambiguous.
    from google.genai._gaos.lib import compat_errors

    request = httpx2.Request("POST", "https://generativelanguage.googleapis.com")
    wrapper = compat_errors.APIConnectionError(message="connection failed", request=request)
    wrapper.__cause__ = httpx2.ConnectError("connection refused")

    with pytest.raises(ProviderTransientError, match="connection failed"):
        _generate(_connector(interactions=_Interactions(error=wrapper)), _request())


def test_gemini_connector_does_not_classify_ambiguous_transport_as_retryable() -> None:
    interactions = _Interactions(error=ConnectionError("secret-key dropped"))

    with pytest.raises(ProviderAmbiguousError, match="<redacted> dropped"):
        _generate(_connector(interactions=interactions, api_key="secret-key"), _request())


def test_gemini_post_connect_timeout_remains_ambiguous() -> None:
    interactions = _Interactions(error=httpx2.ReadTimeout("response timed out"))

    with pytest.raises(ProviderAmbiguousError, match="response timed out"):
        _generate(_connector(interactions=interactions), _request())


def test_gemini_connector_wraps_unknown_error_without_exposing_api_key() -> None:
    error = ValueError("provider failed while using secret-key")

    with pytest.raises(ProviderAmbiguousError) as exc_info:
        _generate(_connector(
            interactions=_Interactions(error=error),
            api_key="secret-key",
        ), _request())

    assert "secret-key" not in str(exc_info.value)
    assert "<redacted>" in str(exc_info.value)
    assert exc_info.value.__cause__ is error


@pytest.mark.parametrize(
    "status",
    [
        # Active statuses (queued/in_progress), terminal non-completed statuses,
        # and an unrecognized status all stay out of completed results. Only the
        # documented cut-off status "incomplete" returns an outcome instead.
        "queued",
        "in_progress",
        "requires_action",
        "failed",
        "cancelled",
        "budget_exceeded",
        "some_future_status",
    ],
)
def test_gemini_connector_rejects_every_non_completed_interaction_status(status: str) -> None:
    interactions = _Interactions(
        status=status,
        output_text="partial text",
        interaction_id="int-status",
        errors=[{"code": "provider_code", "message": "provider detail"}],
    )

    with pytest.raises(ProviderResponseError) as exc_info:
        _generate(_connector(interactions=interactions), _request())

    message = str(exc_info.value)
    assert status in message
    assert "int-status" in message
    assert "provider detail" in message


def test_gemini_connector_returns_an_incomplete_outcome_with_its_partial_text() -> None:
    # "incomplete" is the documented terminal cut-off status: the answer was
    # truncated (for example by the token budget). The partial text is evidence
    # the executor keeps as failed_validation, so the connector returns it
    # instead of raising it away.
    interactions = _Interactions(
        status="incomplete",
        output_text="partial text",
        interaction_id="int-cutoff",
        errors=[{"code": "MAX_OUTPUT_TOKENS", "message": "token budget exhausted"}],
    )

    response = _generate(_connector(interactions=interactions), _request())

    assert response.text == "partial text"
    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.INCOMPLETE
    assert response.outcome.status == "incomplete"
    assert response.outcome.response_id == "int-cutoff"
    assert response.outcome.detail is not None
    assert "token budget exhausted" in response.outcome.detail


def test_a_completed_interaction_reports_served_model_and_canonical_usage() -> None:
    interactions = _Interactions(
        model="gemini-2.5-flash-served",
        usage=SimpleNamespace(
            total_input_tokens=11,
            total_output_tokens=13,
            total_thought_tokens=2,
        ),
    )

    response = _generate(_connector(interactions=interactions), _request())

    assert response.provider_report == {
        "served_model": "gemini-2.5-flash-served",
        "usage": {"input_tokens": 11, "output_tokens": 13, "reasoning_tokens": 2},
    }


def test_reported_zero_gemini_usage_is_preserved() -> None:
    interactions = _Interactions(
        usage=SimpleNamespace(total_input_tokens=0, total_output_tokens=0, total_thought_tokens=0),
    )

    response = _generate(_connector(interactions=interactions), _request())

    assert response.provider_report == {
        "usage": {"input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0},
    }


def test_an_incomplete_interaction_keeps_its_provider_report() -> None:
    # A failed answer still carries its provider evidence: billing-relevant
    # usage and the served model stay with the incomplete outcome.
    interactions = _Interactions(
        status="incomplete",
        output_text="partial text",
        model="gemini-2.5-flash-served",
        usage=SimpleNamespace(
            total_input_tokens=11,
            total_output_tokens=13,
            total_thought_tokens=0,
        ),
    )

    response = _generate(_connector(interactions=interactions), _request())

    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.INCOMPLETE
    assert response.provider_report == {
        "served_model": "gemini-2.5-flash-served",
        "usage": {"input_tokens": 11, "output_tokens": 13, "reasoning_tokens": 0},
    }


@pytest.mark.parametrize(
    ("output_text", "expected_text"),
    [(_MISSING, ""), (None, ""), ("", ""), ("   ", "   ")],
)
def test_gemini_connector_returns_an_incomplete_outcome_even_without_usable_text(
    output_text: object, expected_text: str
) -> None:
    # A string is carried verbatim as evidence; anything else becomes empty
    # text, which the executor records as failed_request.
    interactions = _Interactions(status="incomplete", output_text=output_text)

    response = _generate(_connector(interactions=interactions), _request())

    assert response.text == expected_text
    assert response.outcome is not None
    assert response.outcome.kind is OutcomeKind.INCOMPLETE
    assert response.outcome.status == "incomplete"


def test_incomplete_status_name_is_pinned_to_the_installed_sdk() -> None:
    # The cut-off status spelling is pinned against the installed google-genai
    # Interactions status literal; the P0 review checked the same name against
    # the official Interactions reference on 2026-10-15. Every status other than
    # completed and incomplete fails the row with its name in the error; a new
    # status in the SDK fails this pin so that rule is reviewed for it.
    import typing

    from google.genai._gaos.types.interactions.interaction import InteractionStatus

    documented: set[str] = set()
    for branch in typing.get_args(InteractionStatus):
        documented.update(str(value) for value in typing.get_args(branch))

    assert documented == {
        "queued",
        "in_progress",
        "requires_action",
        "completed",
        "failed",
        "cancelled",
        "incomplete",
        "budget_exceeded",
        "requires_continuation",
        "idle",
    }


@pytest.mark.parametrize("output_text", [_MISSING, None, "", "   "])
def test_gemini_connector_rejects_missing_or_empty_completed_output(output_text: object) -> None:
    interactions = _Interactions(
        status="completed",
        output_text=output_text,
        interaction_id="int-empty",
    )

    with pytest.raises(ProviderResponseError, match="non-empty output_text") as exc_info:
        _generate(_connector(interactions=interactions), _request())

    assert "int-empty" in str(exc_info.value)


def test_gemini_connector_cleans_attachment_after_interaction_failure(tmp_path: Path) -> None:
    path = _write_bytes(tmp_path / "paper.pdf", b"%PDF-1.4")
    files = _Files()
    interactions = _Interactions(error=_StatusError(503, "unavailable"))

    with pytest.raises(ProviderAmbiguousError):
        _generate(_connector(interactions=interactions, files=files),
            _request(
                file_parts=(GenerationFilePart(path=path, mime_type="application/pdf"),)
            )
        )

    assert files.deleted == ["files/uploaded-1"]


def test_gemini_cleanup_log_redacts_api_key(tmp_path: Path) -> None:
    from loguru import logger

    class _FailingDeleteFiles(_Files):
        def delete(self, *, name):
            del name
            raise RuntimeError("cleanup failed with secret-key")

    messages: list[str] = []
    handler_id = logger.add(lambda message: messages.append(str(message)), format="{message}")
    try:
        _generate(_connector(files=_FailingDeleteFiles(), api_key="secret-key"), 
            _request(
                file_parts=(
                    GenerationFilePart(
                        path=_write_bytes(tmp_path / "paper.pdf", b"%PDF-1.4"),
                        mime_type="application/pdf",
                    ),
                )
            )
        )
    finally:
        logger.remove(handler_id)

    output = "".join(messages)
    assert "secret-key" not in output
    assert "<redacted>" in output


@pytest.mark.parametrize(
    "variable",
    ["GOOGLE_GEMINI_BASE_URL", "GOOGLE_GENAI_USE_VERTEXAI", "GOOGLE_GENAI_USE_ENTERPRISE"],
)
def test_gemini_client_ignores_environment_endpoint_switches(
    monkeypatch: pytest.MonkeyPatch, variable: str
) -> None:
    """A Gemini recipe without a base URL goes to the Gemini API, whatever the shell sets."""

    value = "https://elsewhere.example/" if variable.endswith("BASE_URL") else "true"
    monkeypatch.setenv(variable, value)
    monkeypatch.setenv("GOOGLE_CLOUD_PROJECT", "some-project")
    monkeypatch.setenv("GOOGLE_CLOUD_LOCATION", "us-central1")
    connector = GeminiConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            model="gemini-2.5-flash"), api_key="secret-key"
    )

    api_client = connector.client._api_client
    assert api_client.vertexai is False
    assert api_client._http_options.base_url == "https://generativelanguage.googleapis.com/"
