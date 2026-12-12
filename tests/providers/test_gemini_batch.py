import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from genmaster.errors import (
    ProviderAmbiguousError,
    ProviderPermanentError,
    ProviderResponseError,
)
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.gemini import GeminiConnector, prepare_batch_request
from genmaster.providers.models import (
    BatchInputUpload,
    BatchPreparation,
    BatchState,
    GenerationFilePart,
    OutcomeKind,
    PreparedRequest,
    ProviderRequest,
)


class _Files:
    def __init__(self) -> None:
        self.uploads: list[dict[str, object]] = []
        self.downloads: list[str] = []
        self.deleted: list[str] = []
        self.download_result = b'{"key":"0001"}\n'
        self.delete_error_names: set[str] = set()

    def upload(self, **kwargs):
        self.uploads.append(kwargs)
        upload_number = len(self.uploads)
        return SimpleNamespace(
            name=f"files/upload-{upload_number}",
            uri=f"https://files.example/upload-{upload_number}",
        )

    def download(self, *, file):
        self.downloads.append(file)
        return self.download_result

    def delete(self, *, name):
        self.deleted.append(name)
        if name in self.delete_error_names:
            raise RuntimeError(f"could not delete {name}")


class _Pager:
    def __init__(self, pages: list[list[object]]) -> None:
        self.pages = pages
        self.pages_visited = 0

    def __iter__(self):
        for page in self.pages:
            self.pages_visited += 1
            yield from page


class _Batches:
    def __init__(self) -> None:
        self.creates: list[dict[str, object]] = []
        self.create_error: Exception | None = None
        self.create_result: object | None = None
        self.gets: list[str] = []
        self.get_result: object | None = None
        self.pager = _Pager([[]])

    def create(self, **kwargs):
        self.creates.append(kwargs)
        if self.create_error is not None:
            raise self.create_error
        return self.create_result or _job(
            name="batches/123",
            display_name=kwargs["config"]["display_name"],
            state="JOB_STATE_PENDING",
        )

    def get(self, *, name):
        self.gets.append(name)
        return self.get_result or _job(name=name, state="JOB_STATE_RUNNING")

    def list(self):
        return self.pager


class _Client:
    def __init__(
        self,
        *,
        files: _Files | None = None,
        batches: _Batches | None = None,
    ) -> None:
        self.files = files or _Files()
        self.batches = batches or _Batches()


class _StatusError(Exception):
    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


def _job(
    *,
    name: str = "batches/123",
    display_name: str | None = "batch-run",
    state: object = "JOB_STATE_PENDING",
    output_file_name: str | None = None,
    error: object = None,
) -> object:
    dest = (
        SimpleNamespace(file_name=output_file_name)
        if output_file_name is not None
        else None
    )
    return SimpleNamespace(
        name=name,
        display_name=display_name,
        state=state,
        dest=dest,
        error=error,
    )


def _request(
    *,
    job_id: str = "0001",
    request_text: str = "hello",
    structured_output: bool = False,
    schema: dict[str, Any] | None = None,
    system_instruction: str | None = None,
    file_parts: tuple[GenerationFilePart, ...] = (),
) -> ProviderRequest:
    return ProviderRequest(
        job_id=job_id,
        request_text=request_text,
        structured_output=structured_output,
        schema=schema,
        system_instruction=system_instruction,
        file_parts=file_parts,
        schema_mode="schema-in-request",
    )


def _connector(
    *,
    client: _Client | None = None,
    max_output_tokens: int | None = None,
) -> GeminiConnector:
    return GeminiConnector(
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            model="gemini-2.5-flash",
            max_output_tokens=max_output_tokens,
        ),
        api_key="key",
        client=client or _Client(),
    )


def _prepared(
    connector: GeminiConnector, requests: list[ProviderRequest]
) -> list[PreparedRequest]:
    # Batch preparation happens in the run layer with the frozen generation config;
    # the connector consumes the prepared objects.
    return [prepare_batch_request(request, connector.generation) for request in requests]


def _preparation(tmp_path: Path) -> BatchPreparation:
    input_upload = BatchInputUpload(
        resource_name="files/input-jsonl",
        source_path=tmp_path / "batch.jsonl",
        purpose="batch_input",
    )
    return BatchPreparation(
        jsonl_path=input_upload.source_path,
        request_keys=("0001",),
        attachment_uploads=(),
        input_upload=input_upload,
    )


def test_prepare_renders_keyed_jsonl_before_separate_create(tmp_path: Path) -> None:
    client = _Client()
    connector = _connector(client=client)
    recorded_uploads: list[BatchInputUpload] = []

    preparation = connector.prepare_batch(
        _prepared(connector, [_request()]),
        jsonl_path=tmp_path / "batch.jsonl",
        record_upload=recorded_uploads.append,
    )

    assert preparation.jsonl_path.read_text() == (
        '{"key":"0001","request":{"contents":[{"role":"user",'
        '"parts":[{"text":"hello"}]}]}}\n'
    )
    assert preparation.request_keys == ("0001",)
    assert preparation.uploads == tuple(recorded_uploads)
    assert [upload.purpose for upload in recorded_uploads] == ["batch_input"]
    assert client.batches.creates == []

    submission = connector.submit_batch(preparation, display_name="run-correlation")

    assert submission.provider_name == "batches/123"
    assert submission.status.state is BatchState.NONTERMINAL
    assert client.batches.creates == [
        {
            "model": "gemini-2.5-flash",
            "src": "files/upload-1",
            "config": {"display_name": "run-correlation"},
        }
    ]


def test_prepare_maps_system_schema_and_max_tokens_without_sampling(tmp_path: Path) -> None:
    schema = {
        "type": "object",
        "properties": {"summary": {"type": "string"}},
        "required": ["summary"],
    }

    connector = _connector(max_output_tokens=512)
    preparation = connector.prepare_batch(
        _prepared(
            connector,
            [
                _request(
                    request_text="summarize",
                    system_instruction="Be concise.",
                    structured_output=True,
                    schema=schema,
                )
            ],
        ),
        jsonl_path=tmp_path / "batch.jsonl",
        record_upload=lambda upload: None,
    )

    request = json.loads(preparation.jsonl_path.read_text())["request"]
    assert request == {
        "contents": [{"role": "user", "parts": [{"text": "summarize"}]}],
        "system_instruction": {"parts": [{"text": "Be concise."}]},
        "generation_config": {
            "max_output_tokens": 512,
            "response_format": {
                "text": {
                    "mime_type": "APPLICATION_JSON",
                    "schema": schema,
                }
            },
        },
    }


def test_prepare_maps_thinking_level_to_generate_content_spelling(
    tmp_path: Path,
) -> None:
    connector = GeminiConnector(
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            model="gemini-3.7-flash",
            thinking_level="medium",
        ),
        api_key="key",
        client=_Client(),
    )

    preparation = connector.prepare_batch(
        _prepared(connector, [_request()]),
        jsonl_path=tmp_path / "batch.jsonl",
        record_upload=lambda upload: None,
    )

    request = json.loads(preparation.jsonl_path.read_text())["request"]
    assert request["generation_config"] == {
        "thinking_config": {"thinking_level": "MEDIUM"},
    }


def test_prepare_uploads_and_reuses_attachment_uri_without_mime_allowlist(
    tmp_path: Path,
) -> None:
    attachment = tmp_path / "evidence.odd"
    attachment.write_bytes(b"evidence")
    part = GenerationFilePart(
        path=attachment,
        mime_type="application/x-operator-format",
        display_name="source.odd",
        sha256="same-bytes",
    )
    files = _Files()
    client = _Client(files=files)
    recorded_uploads: list[BatchInputUpload] = []

    connector = _connector(client=client)
    preparation = connector.prepare_batch(
        _prepared(
            connector,
            [
                _request(job_id="0001", request_text="first", file_parts=(part,)),
                _request(job_id="0002", request_text="second", file_parts=(part,)),
            ],
        ),
        jsonl_path=tmp_path / "batch.jsonl",
        record_upload=recorded_uploads.append,
    )

    assert files.uploads == [
        {
            "file": str(attachment),
            "config": {
                "mime_type": "application/x-operator-format",
                "display_name": "source.odd",
            },
        },
        {
            "file": str(tmp_path / "batch.jsonl"),
            "config": {"display_name": "batch.jsonl", "mime_type": "jsonl"},
        },
    ]
    lines = [json.loads(line) for line in preparation.jsonl_path.read_text().splitlines()]
    for index, line in enumerate(lines, start=1):
        assert line == {
            "key": f"{index:04d}",
            "request": {
                "contents": [
                    {
                        "role": "user",
                        "parts": [
                            {"text": "first" if index == 1 else "second"},
                            {
                                "file_data": {
                                    "file_uri": "https://files.example/upload-1",
                                    "mime_type": "application/x-operator-format",
                                }
                            },
                        ],
                    }
                ]
            },
        }
    assert preparation.uploads == tuple(recorded_uploads)
    assert [upload.resource_name for upload in recorded_uploads] == [
        "files/upload-1",
        "files/upload-2",
    ]


def test_prepare_refuses_jsonl_over_two_gib_before_upload(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    jsonl_path = tmp_path / "batch.jsonl"
    real_stat = Path.stat

    def oversized_stat(path: Path, *args, **kwargs):
        if path == jsonl_path:
            return SimpleNamespace(st_size=2 * 1024**3 + 1)
        return real_stat(path, *args, **kwargs)

    monkeypatch.setattr(Path, "stat", oversized_stat)
    files = _Files()

    with pytest.raises(ProviderPermanentError, match="2 GB"):
        connector = _connector(client=_Client(files=files))
        connector.prepare_batch(
            _prepared(connector, [_request()]),
            jsonl_path=jsonl_path,
            record_upload=lambda upload: None,
        )

    assert files.uploads == []


@pytest.mark.parametrize(
    ("error", "expected_error"),
    [
        (_StatusError(400, "bad batch"), ProviderPermanentError),
        # A status-coded reply proves the provider received the create request;
        # the submission may exist. Ambiguous, never auto-resubmitted.
        (_StatusError(503, "unavailable"), ProviderAmbiguousError),
        (ConnectionError("connection dropped"), ProviderAmbiguousError),
    ],
)
def test_submit_classifies_create_errors(
    tmp_path: Path,
    error: Exception,
    expected_error: type[Exception],
) -> None:
    batches = _Batches()
    batches.create_error = error

    with pytest.raises(expected_error) as exc_info:
        _connector(client=_Client(batches=batches)).submit_batch(
            _preparation(tmp_path), display_name="run-correlation"
        )

    assert exc_info.value.__cause__ is error
    assert len(batches.creates) == 1


def test_get_batch_uses_provider_name_and_preserves_raw_status() -> None:
    raw_job = _job(
        name="batches/provider-id",
        display_name="run-correlation",
        state="JOB_STATE_FAILED",
        error={"message": "provider detail"},
    )
    batches = _Batches()
    batches.get_result = raw_job

    status = _connector(client=_Client(batches=batches)).get_batch("batches/provider-id")

    assert batches.gets == ["batches/provider-id"]
    assert status.provider_name == "batches/provider-id"
    assert status.state is BatchState.FAILED
    assert status.terminal is True
    assert status.error == {"message": "provider detail"}
    assert status.raw is raw_job


def test_list_batches_pages_and_returns_every_exact_display_name_match() -> None:
    batches = _Batches()
    batches.pager = _Pager(
        [
            [
                _job(name="batches/1", display_name="run-1"),
                _job(name="batches/2", display_name="run-10"),
            ],
            [_job(name="batches/3", display_name="run-1")],
        ]
    )

    statuses = _connector(client=_Client(batches=batches)).list_batches_by_display_name(
        "run-1"
    )

    assert [status.provider_name for status in statuses] == ["batches/1", "batches/3"]
    assert batches.pager.pages_visited == 2


@pytest.mark.parametrize(
    ("state_name", "expected_state", "terminal"),
    [
        ("JOB_STATE_UNSPECIFIED", BatchState.NONTERMINAL, False),
        ("JOB_STATE_QUEUED", BatchState.NONTERMINAL, False),
        ("JOB_STATE_PENDING", BatchState.NONTERMINAL, False),
        ("JOB_STATE_RUNNING", BatchState.NONTERMINAL, False),
        ("JOB_STATE_CANCELLING", BatchState.NONTERMINAL, False),
        ("JOB_STATE_PAUSED", BatchState.NONTERMINAL, False),
        ("JOB_STATE_UPDATING", BatchState.NONTERMINAL, False),
        ("JOB_STATE_SUCCEEDED", BatchState.SUCCEEDED, True),
        ("JOB_STATE_PARTIALLY_SUCCEEDED", BatchState.PARTIALLY_SUCCEEDED, True),
        ("JOB_STATE_FAILED", BatchState.FAILED, True),
        ("JOB_STATE_CANCELLED", BatchState.CANCELLED, True),
        ("JOB_STATE_EXPIRED", BatchState.EXPIRED, True),
    ],
)
def test_normalizes_every_installed_sdk_job_state(
    state_name: str,
    expected_state: BatchState,
    terminal: bool,
) -> None:
    from google.genai import types

    raw_state = types.JobState(state_name)
    batches = _Batches()
    batches.get_result = _job(state=raw_state)

    status = _connector(client=_Client(batches=batches)).get_batch("batches/123")

    assert status.raw_state is raw_state
    assert status.state is expected_state
    assert status.terminal is terminal


def test_unknown_batch_state_remains_nonterminal() -> None:
    batches = _Batches()
    batches.get_result = _job(state="A_FUTURE_STATE")

    status = _connector(client=_Client(batches=batches)).get_batch("batches/123")

    assert status.raw_state == "A_FUTURE_STATE"
    assert status.state is BatchState.UNKNOWN
    assert status.terminal is False


def test_download_uses_destination_file_name() -> None:
    files = _Files()
    batches = _Batches()
    batches.get_result = _job(
        state="JOB_STATE_SUCCEEDED",
        output_file_name="files/result-jsonl",
    )
    connector = _connector(client=_Client(files=files, batches=batches))
    status = connector.get_batch("batches/123")

    result = connector.download_batch_results(status)

    assert result == files.download_result
    assert files.downloads == ["files/result-jsonl"]


def test_parse_response_line_returns_keyed_provider_response() -> None:
    line = json.dumps(
        {
            "key": "0001",
            "response": {
                "candidates": [
                    {"finishReason": "STOP",
                     "content": {"parts": [{"text": "generated"}, {"text": " text"}]}}
                ]
            },
        }
    )

    result = _connector().parse_batch_result_line(line)

    assert result.key == "0001"
    assert result.response is not None
    assert result.response.text == "generated text"
    assert result.error is None
    assert result.response.outcome is not None
    assert result.response.outcome.kind is OutcomeKind.COMPLETED


@pytest.mark.parametrize("reason,kind", [
    ("MAX_TOKENS", OutcomeKind.INCOMPLETE),
    ("SAFETY", OutcomeKind.REFUSED),
    (None, OutcomeKind.UNSUPPORTED),
    ("FUTURE_REASON", OutcomeKind.UNSUPPORTED),
])
def test_batch_finish_reason_overrides_valid_text(reason, kind) -> None:
    result = _connector().parse_batch_result_line(json.dumps({
        "key": "0001", "response": {"responseId": "response-1", "candidates": [{
            "finishReason": reason,
            "content": {"parts": [{"text": '{"summary":"valid"}'}]},
        }]},
    }))
    assert result.response is not None and result.response.outcome is not None
    assert result.response.outcome.kind is kind
    assert result.response.outcome.status == reason
    assert result.response.outcome.response_id == "response-1"


def test_batch_blocked_without_candidates_preserves_refusal() -> None:
    result = _connector().parse_batch_result_line(json.dumps({
        "key": "0001", "response": {"promptFeedback": {"blockReason": "SAFETY"}},
    }))
    assert result.response is not None and result.response.text == ""
    assert result.response.outcome is not None
    assert result.response.outcome.kind is OutcomeKind.REFUSED


def test_batch_text_with_tool_call_is_unsupported() -> None:
    result = _connector().parse_batch_result_line(json.dumps({
        "key": "0001", "response": {"candidates": [{
            "finishReason": "STOP", "content": {"parts": [
                {"text": "answer"}, {"functionCall": {"name": "tool"}},
            ]},
        }]},
    }))
    assert result.response is not None and result.response.outcome is not None
    assert result.response.outcome.kind is OutcomeKind.UNSUPPORTED


def test_parse_per_request_error_line_preserves_provider_detail() -> None:
    error = {"code": 429, "message": "quota exhausted"}

    result = _connector().parse_batch_result_line(
        json.dumps({"key": "0002", "error": error})
    )

    assert result.key == "0002"
    assert result.response is None
    assert result.error == error


@pytest.mark.parametrize(
    "line",
    [
        "not json",
        "[]",
        '{}',
        '{"key":"0001"}',
        '{"key":"0001","response":{},"error":{}}',
        '{"key":"0001","response":{}}',
    ],
)
def test_parse_rejects_malformed_result_lines(line: str) -> None:
    with pytest.raises(ProviderResponseError, match="Malformed Gemini batch"):
        _connector().parse_batch_result_line(line)


def test_a_batch_result_line_reports_served_model_and_mapped_usage() -> None:
    result = _connector().parse_batch_result_line(json.dumps({
        "key": "0001",
        "response": {
            "modelVersion": "gemini-2.5-flash-served",
            "usageMetadata": {
                "promptTokenCount": 11,
                "candidatesTokenCount": 13,
                "thoughtsTokenCount": 2,
            },
            "candidates": [{
                "finishReason": "STOP",
                "content": {"parts": [{"text": "generated text"}]},
            }],
        },
    }))

    assert result.response is not None
    assert result.response.provider_report == {
        "served_model": "gemini-2.5-flash-served",
        "usage": {"input_tokens": 11, "output_tokens": 13, "reasoning_tokens": 2},
    }


def test_a_batch_result_line_without_usage_keeps_usage_unavailable() -> None:
    # A line that omits usageMetadata must not zero-fill: only the reported
    # served model appears in the report.
    result = _connector().parse_batch_result_line(json.dumps({
        "key": "0001",
        "response": {
            "modelVersion": "gemini-2.5-flash-served",
            "candidates": [{
                "finishReason": "STOP",
                "content": {"parts": [{"text": "generated text"}]},
            }],
        },
    }))

    assert result.response is not None
    assert result.response.provider_report == {"served_model": "gemini-2.5-flash-served"}


def test_cleanup_is_best_effort_for_only_explicitly_tracked_uploads(tmp_path: Path) -> None:
    files = _Files()
    files.delete_error_names = {"files/attachment"}
    connector = _connector(client=_Client(files=files))
    tracked = [
        BatchInputUpload(
            resource_name="files/attachment",
            source_path=tmp_path / "attachment",
            purpose="attachment",
        ),
        BatchInputUpload(
            resource_name="files/input",
            source_path=tmp_path / "batch.jsonl",
            purpose="batch_input",
        ),
    ]

    connector.cleanup_batch_inputs(tracked)

    assert files.deleted == ["files/attachment", "files/input"]


def test_customized_frozen_roles_reach_batch_jsonl(tmp_path):
    from tests.runs.test_requests import _two_template_request

    _, request = _two_template_request(tmp_path)
    connector = _connector()
    preparation = connector.prepare_batch(_prepared(connector, [request]),
        jsonl_path=tmp_path / 'two-role-batch.jsonl', record_upload=lambda upload: None)
    wire = json.loads(preparation.jsonl_path.read_text())['request']
    assert wire['system_instruction'] == {
        'parts': [{'text': '  Rule First row. Literal {title}.\n'}]}
    assert wire['contents'] == [{'role': 'user', 'parts': [{'text': '  Read Alpha.\n'}]}]
