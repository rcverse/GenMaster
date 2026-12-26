"""Provider outcome evidence drives job status: incomplete or refused answers are
kept as evidence, never reported as ordinary completions."""

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from openpyxl import load_workbook

from genmaster.errors import PartialExportRequiredError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.project.paths import atomic_write_yaml, read_yaml_file
from genmaster.providers.gemini import GeminiConnector
from genmaster.providers.models import ProviderConnector, ProviderRequest
from genmaster.providers.openai import OpenAIConnector
from genmaster.providers.openai_compatible import OpenAICompatibleConnector
from genmaster.runs.execute import execute_run, select_run_attempt
from genmaster.runs.export import write_export
from genmaster.runs.storage import RunPaths, RunStorage
from tests.runs.test_execute import _create_project_and_run, _load_job_manifest


def _evidence(run_root: Path, job_id: str, attempt_id: str = "attempt_001"):
    return RunStorage(run_root).snapshot().attempts[(job_id, attempt_id)]


def _provider_outcome(run_root: Path, job_id: str) -> dict[str, Any]:
    outcome = _evidence(run_root, job_id).provider_outcome
    assert outcome is not None
    return outcome


class _RecordingCreate:
    """Fake SDK create() surface: records call kwargs and replays response objects."""

    def __init__(self, responses: list[SimpleNamespace]) -> None:
        self.kwargs_history: list[dict[str, Any]] = []
        self._responses = list(responses)

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.kwargs_history.append(kwargs)
        return self._responses.pop(0)


class _OpenAIClient:
    def __init__(self, responses: list[SimpleNamespace]) -> None:
        self.responses = _RecordingCreate(responses)


class _ChatClient:
    def __init__(self, completions: list[SimpleNamespace]) -> None:
        self.chat = SimpleNamespace(completions=_RecordingCreate(completions))


class _GeminiClient:
    def __init__(self, responses: list[SimpleNamespace]) -> None:
        self.interactions = _RecordingCreate(responses)
        self.files = SimpleNamespace()


def _responses_response(
    *,
    status: Any = "completed",
    text: Any = "hello",
    reason: str | None = None,
    output: list[Any] | None = None,
    response_id: str = "resp-1",
) -> SimpleNamespace:
    return SimpleNamespace(
        status=status,
        id=response_id,
        output=output if output is not None else [],
        incomplete_details=SimpleNamespace(reason=reason) if reason else None,
        error=None,
        output_text=text,
    )


def _chat_response(
    *,
    content: Any = "hello",
    finish_reason: Any = "stop",
    refusal: Any = None,
    tool_calls: Any = None,
    response_id: str = "chatcmpl-1",
) -> SimpleNamespace:
    message = SimpleNamespace(content=content, refusal=refusal, tool_calls=tool_calls)
    choice = SimpleNamespace(message=message, finish_reason=finish_reason)
    return SimpleNamespace(id=response_id, choices=[choice])


def _gemini_response(
    *,
    status: str = "completed",
    text: str = "generated text",
    errors: Any = None,
) -> SimpleNamespace:
    return SimpleNamespace(status=status, id="int-1", errors=errors, output_text=text)


def _execute(
    tmp_path: Path,
    connector: ProviderConnector,
    *,
    api_format: str,
    model: str,
    structured_output: bool = False,
    retry_count: int = 0,
    job_ids: list[str] | None = None,
) -> Path:
    run_root = _create_project_and_run(
        tmp_path,
        structured_output=structured_output,
        run_type="production",
    )
    paths = RunPaths.for_root(run_root)
    config = read_yaml_file(paths.config_file)
    config["generation"]["api_format"] = api_format
    config["generation"]["model"] = model
    config["generation"]["retry_count"] = retry_count
    # Sequential execution keeps the fake transport's response order aligned with job ids.
    config["generation"]["concurrency"] = 1
    atomic_write_yaml(paths.config_file, config)
    execute_run(run_root, connector, job_ids=job_ids or ["0001"])
    return run_root


def _openai_connector(client: _OpenAIClient) -> OpenAIConnector:
    return OpenAIConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-responses", model="gpt-5.6"),
        api_key="key",
        client=client,
    )


def _compatible_connector(client: _ChatClient) -> OpenAICompatibleConnector:
    return OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="gpt-5.1"),
        api_key="key",
        client=client,
    )


def _gemini_connector(client: _GeminiClient) -> GeminiConnector:
    return GeminiConnector(
        generation=RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", model="gemini-2.5-flash"),
        api_key="key",
        client=client,
    )


def test_incomplete_responses_text_is_failed_validation_and_never_retried(
    tmp_path: Path,
) -> None:
    client = _OpenAIClient(
        [
            _responses_response(
                status="incomplete",
                text="partial answer",
                reason="max_output_tokens",
            )
        ]
    )

    run_root = _execute(
        tmp_path,
        _openai_connector(client),
        api_format="openai-responses",
        model="gpt-5.6",
        retry_count=2,
    )

    evidence = _evidence(run_root, "0001")
    manifest = _load_job_manifest(run_root, "0001")
    report = evidence.projected_report()
    outcome = _provider_outcome(run_root, "0001")

    assert manifest["status"] == "failed_validation"
    # The partial text is evidence, not a result: nothing is selected.
    assert manifest["selected_attempt"] is None
    assert report["ok"] is False
    assert report["stage"] == "validation"
    assert "max_output_tokens" in report["error"]
    assert evidence.raw_response == "partial answer"
    assert outcome == {
        "kind": "incomplete",
        "status": "incomplete",
        "detail": "max_output_tokens",
        "response_id": "resp-1",
    }
    # An incomplete answer is not a transient provider error: no automatic retry spend.
    assert len(client.responses.kwargs_history) == 1


def test_a_valid_json_fragment_cannot_override_an_incomplete_status(tmp_path: Path) -> None:
    text = '```json\n{"summary": "cut off"}\n```'
    client = _OpenAIClient(
        [
            _responses_response(
                status="incomplete",
                text=text,
                reason="max_output_tokens",
            )
        ]
    )

    run_root = _execute(
        tmp_path,
        _openai_connector(client),
        api_format="openai-responses",
        model="gpt-5.6",
        structured_output=True,
    )

    evidence = _evidence(run_root, "0001")
    manifest = _load_job_manifest(run_root, "0001")

    assert manifest["status"] == "failed_validation"
    assert evidence.raw_response == text
    # The parseable fragment is never extracted or validated into a completed output.
    assert evidence.parsed_output is None
    assert evidence.extraction is None


def test_a_completed_refusal_is_failed_validation_with_the_evidence_kept(tmp_path: Path) -> None:
    refusal_item = SimpleNamespace(
        type="message",
        content=[SimpleNamespace(type="refusal", refusal="I cannot help with that.")],
    )
    client = _OpenAIClient(
        [_responses_response(output=[refusal_item], text="I cannot help with that.")]
    )

    run_root = _execute(
        tmp_path, _openai_connector(client), api_format="openai-responses", model="gpt-5.6"
    )

    evidence = _evidence(run_root, "0001")
    manifest = _load_job_manifest(run_root, "0001")
    report = evidence.projected_report()
    outcome = _provider_outcome(run_root, "0001")

    assert manifest["status"] == "failed_validation"
    assert report["stage"] == "validation"
    assert "refus" in report["error"].lower()
    assert outcome["kind"] == "refused"
    assert outcome["status"] == "completed"
    assert evidence.raw_response == "I cannot help with that."
    assert evidence.extraction is None


def test_valid_fenced_json_cannot_override_a_refusal(tmp_path: Path) -> None:
    text = '```json\n{"summary":"refused"}\n```'
    refusal_item = SimpleNamespace(
        type="message",
        content=[SimpleNamespace(type="refusal", refusal=text)],
    )
    client = _OpenAIClient([_responses_response(output=[refusal_item], text=text)])

    run_root = _execute(
        tmp_path,
        _openai_connector(client),
        api_format="openai-responses",
        model="gpt-5.6",
        structured_output=True,
    )

    evidence = _evidence(run_root, "0001")
    assert _load_job_manifest(run_root, "0001")["status"] == "failed_validation"
    assert _provider_outcome(run_root, "0001")["kind"] == "refused"
    assert evidence.raw_response == text
    assert evidence.parsed_output is None
    assert evidence.extraction is None


def test_a_completed_response_still_completes_and_records_its_outcome(tmp_path: Path) -> None:
    client = _OpenAIClient([_responses_response(text="full answer")])

    run_root = _execute(
        tmp_path, _openai_connector(client), api_format="openai-responses", model="gpt-5.6"
    )

    evidence = _evidence(run_root, "0001")
    manifest = _load_job_manifest(run_root, "0001")

    assert manifest["status"] == "completed"
    assert manifest["selected_attempt"] == "attempt_001"
    assert evidence.provider_outcome == {
        "kind": "completed",
        "status": "completed",
        "detail": None,
        "response_id": "resp-1",
    }
    assert evidence.extraction is None


def test_incomplete_text_is_not_exported_until_explicitly_accepted(tmp_path: Path) -> None:
    client = _OpenAIClient(
        [
            _responses_response(
                status="incomplete",
                text="partial alpha",
                reason="max_output_tokens",
            ),
            _responses_response(text="full beta"),
            _responses_response(text="full gamma"),
        ]
    )

    run_root = _execute(
        tmp_path,
        _openai_connector(client),
        api_format="openai-responses",
        model="gpt-5.6",
        job_ids=["0001", "0002", "0003"],
    )

    # Ordinary export refuses to silently drop the incomplete row...
    with pytest.raises(PartialExportRequiredError):
        write_export(run_root).path
    # ...and the failed-validation attempt cannot be selected without a reason.
    with pytest.raises(ValueError, match="override"):
        select_run_attempt(run_root, "0001", "attempt_001")

    select_run_attempt(run_root, "0001", "attempt_001", reason="Truncation reviewed")

    export_path = write_export(run_root).path
    sheet = load_workbook(export_path).active
    assert sheet is not None
    rows = {
        title: (response, status)
        for title, *_, response, status in sheet.iter_rows(min_row=2, values_only=True)
    }
    assert rows == {
        "Alpha": ("partial alpha", "accepted"),
        "Beta": ("full beta", "completed"),
        "Gamma": ("full gamma", "completed"),
    }


def test_chat_length_keeps_partial_text_as_failed_validation(tmp_path: Path) -> None:
    client = _ChatClient([_chat_response(content="partial answer", finish_reason="length")])

    run_root = _execute(
        tmp_path,
        _compatible_connector(client),
        api_format="openai-chat",
        model="gpt-5.1",
        retry_count=2,
    )

    evidence = _evidence(run_root, "0001")
    manifest = _load_job_manifest(run_root, "0001")
    outcome = _provider_outcome(run_root, "0001")

    assert manifest["status"] == "failed_validation"
    assert evidence.raw_response == "partial answer"
    assert outcome == {
        "kind": "incomplete",
        "status": "length",
        "detail": None,
        "response_id": "chatcmpl-1",
    }
    assert len(client.chat.completions.kwargs_history) == 1


def test_chat_content_filter_is_failed_validation_not_a_success(tmp_path: Path) -> None:
    client = _ChatClient([_chat_response(content="partial", finish_reason="content_filter")])

    run_root = _execute(
        tmp_path,
        _compatible_connector(client),
        api_format="openai-chat",
        model="gpt-5.1",
    )

    manifest = _load_job_manifest(run_root, "0001")
    outcome = _provider_outcome(run_root, "0001")

    assert manifest["status"] == "failed_validation"
    assert outcome["kind"] == "refused"
    assert outcome["status"] == "content_filter"


def test_missing_finish_metadata_fails_closed_as_dispatch_unknown(tmp_path: Path) -> None:
    client = _ChatClient([_chat_response(finish_reason=None)])

    run_root = _execute(
        tmp_path,
        _compatible_connector(client),
        api_format="openai-chat",
        model="gpt-5.1",
        retry_count=2,
    )

    evidence = _evidence(run_root, "0001")
    manifest = _load_job_manifest(run_root, "0001")
    report = evidence.projected_report()

    # A response arrived but was unusable: the provider provably owns the
    # request, so the job is dispatch_unknown — replay needs the re-spend
    # authorization, not a scope.
    assert manifest["status"] == "failed_request"
    assert report["stage"] == "dispatch"
    assert report["retryable"] is False
    assert "finish_reason" in report["error"]
    # No answer was ever formed: there is no response evidence to keep.
    assert evidence.raw_response is None
    assert evidence.provider_outcome is None
    assert len(client.chat.completions.kwargs_history) == 1


def test_a_tool_result_with_text_is_a_failed_request_with_the_evidence_kept(
    tmp_path: Path,
) -> None:
    text = '```json\n{"summary":"tool call"}\n```'
    client = _ChatClient(
        [
            _chat_response(
                content=text,
                finish_reason="tool_calls",
                tool_calls=[SimpleNamespace(id="call-1", type="function")],
            )
        ]
    )

    run_root = _execute(
        tmp_path,
        _compatible_connector(client),
        api_format="openai-chat",
        model="gpt-5.1",
        retry_count=2,
        structured_output=True,
    )

    evidence = _evidence(run_root, "0001")
    manifest = _load_job_manifest(run_root, "0001")
    report = evidence.projected_report()
    outcome = _provider_outcome(run_root, "0001")

    assert manifest["status"] == "failed_request"
    assert report["stage"] == "request"
    assert report["retryable"] is False
    assert outcome["kind"] == "unsupported"
    assert outcome["status"] == "tool_calls"
    # The accompanying text is retained as evidence but is not a selectable answer.
    assert evidence.raw_response == text
    assert evidence.parsed_output is None
    assert evidence.extraction is None
    assert len(client.chat.completions.kwargs_history) == 1


@pytest.mark.parametrize("content", ["", "   ", None])
def test_an_outcome_without_usable_text_is_a_failed_request(
    tmp_path: Path,
    content: Any,
) -> None:
    client = _ChatClient([_chat_response(content=content, finish_reason="length")])

    run_root = _execute(
        tmp_path,
        _compatible_connector(client),
        api_format="openai-chat",
        model="gpt-5.1",
    )

    evidence = _evidence(run_root, "0001")
    manifest = _load_job_manifest(run_root, "0001")
    report = evidence.projected_report()
    outcome = _provider_outcome(run_root, "0001")

    assert manifest["status"] == "failed_request"
    assert report["stage"] == "request"
    assert report["retryable"] is False
    assert outcome["kind"] == "incomplete"


def test_gemini_completed_records_outcome_and_a_failed_status_fails_the_request(
    tmp_path: Path,
) -> None:
    run_root = _execute(
        tmp_path,
        _gemini_connector(_GeminiClient([_gemini_response(text="full answer")])),
        api_format="gemini",
        model="gemini-2.5-flash",
    )

    completed = _evidence(run_root, "0001")
    assert _load_job_manifest(run_root, "0001")["status"] == "completed"
    assert completed.provider_outcome == {
        "kind": "completed",
        "status": "completed",
        "detail": None,
        "response_id": "int-1",
    }

    failed_client = _GeminiClient(
        [
            _gemini_response(
                status="failed",
                text="must not be accepted",
                errors=[{"message": "provider blew up"}],
            )
        ]
    )
    execute_run(run_root, _gemini_connector(failed_client), job_ids=["0002"])

    failed = _evidence(run_root, "0002")
    report = failed.projected_report()
    # The provider returned a non-completed status: it provably owns the
    # request, so the job fails closed into dispatch_unknown.
    assert _load_job_manifest(run_root, "0002")["status"] == "failed_request"
    assert report["stage"] == "dispatch"
    assert report["retryable"] is False
    assert "failed" in report["error"]
    # The completed-status check still rejects before any text is accepted.
    assert failed.raw_response is None
    assert failed.provider_report is None


def test_gemini_incomplete_text_is_failed_validation_and_never_exported(tmp_path: Path) -> None:
    # The provider finished the answer early (the documented `incomplete`
    # status): the partial text is kept as failed_validation evidence and the
    # row is never silently exported.
    client = _GeminiClient(
        [
            _gemini_response(status="incomplete", text="partial alpha"),
            _gemini_response(text="full beta"),
            _gemini_response(text="full gamma"),
        ]
    )

    run_root = _execute(
        tmp_path,
        _gemini_connector(client),
        api_format="gemini",
        model="gemini-2.5-flash",
        job_ids=["0001", "0002", "0003"],
    )

    evidence = _evidence(run_root, "0001")
    manifest = _load_job_manifest(run_root, "0001")
    report = evidence.projected_report()

    assert manifest["status"] == "failed_validation"
    assert manifest["selected_attempt"] is None
    assert report["ok"] is False
    assert report["stage"] == "validation"
    assert "incomplete" in report["error"]
    assert evidence.raw_response == "partial alpha"
    assert _provider_outcome(run_root, "0001") == {
        "kind": "incomplete",
        "status": "incomplete",
        "detail": None,
        "response_id": "int-1",
    }
    # Ordinary export refuses to silently drop the cut-off row.
    with pytest.raises(PartialExportRequiredError):
        write_export(run_root).path
    # An incomplete reply is not a transient provider error: exactly one call per row.
    assert len(client.interactions.kwargs_history) == 3


@pytest.mark.parametrize("text", ["", "   "])
def test_gemini_incomplete_without_usable_text_is_a_failed_request(
    tmp_path: Path, text: str
) -> None:
    client = _GeminiClient([_gemini_response(status="incomplete", text=text)])

    run_root = _execute(
        tmp_path,
        _gemini_connector(client),
        api_format="gemini",
        model="gemini-2.5-flash",
    )

    evidence = _evidence(run_root, "0001")
    manifest = _load_job_manifest(run_root, "0001")
    report = evidence.projected_report()

    assert manifest["status"] == "failed_request"
    assert report["stage"] == "request"
    assert "no usable text" in report["error"]
    assert _provider_outcome(run_root, "0001")["kind"] == "incomplete"


def test_a_valid_json_fragment_cannot_override_a_gemini_incomplete_status(
    tmp_path: Path,
) -> None:
    text = 'Before {"summary": "cut off"} after'
    client = _GeminiClient([_gemini_response(status="incomplete", text=text)])

    run_root = _execute(
        tmp_path,
        _gemini_connector(client),
        api_format="gemini",
        model="gemini-2.5-flash",
        structured_output=True,
    )

    evidence = _evidence(run_root, "0001")
    manifest = _load_job_manifest(run_root, "0001")

    assert manifest["status"] == "failed_validation"
    assert evidence.raw_response == text
    # The parseable fragment is never extracted or validated into a completed output.
    assert evidence.parsed_output is None
    assert evidence.extraction is None


def test_crash_between_outcome_and_report_writes_keeps_the_providers_outcome(
    tmp_path: Path,
) -> None:
    # The response evidence survived but the terminal report did not: recovery reads
    # the provider's own outcome, so a cut-off response is never taken for a whole one.
    from genmaster.runs.state import recover_incomplete_attempts
    from genmaster.runs.storage import RunStorage

    run_root = _create_project_and_run(
        tmp_path,
        structured_output=False,
        run_type="production",
    )
    store = RunStorage(run_root)
    store.append("attempt_allocated", job_id="0001", attempt_id="attempt_001", data={})
    store.append(
        "prepared",
        job_id="0001",
        attempt_id="attempt_001",
        data={"request_text": "prepared request"},
    )
    store.append(
        "dispatched",
        job_id="0001",
        attempt_id="attempt_001",
        data={"ordinal": 1},
    )
    store.append(
        "response_received",
        job_id="0001",
        attempt_id="attempt_001",
        data={
            "raw_response": "partial answer",
            "provider_outcome": {
                "kind": "incomplete",
                "status": "incomplete",
                "detail": "max_output_tokens",
                "response_id": "resp-1",
            },
        },
    )

    recover_incomplete_attempts(RunPaths.for_root(run_root))

    evidence = _evidence(run_root, "0001")
    report = evidence.projected_report()
    assert report["ok"] is False
    assert report["stage"] == "validation"
    assert "incomplete response" in report["error"]
    assert evidence.raw_response == "partial answer"
    assert _load_job_manifest(run_root, "0001")["status"] == "failed_validation"


def test_responses_request_arguments_are_unchanged_by_outcome_extraction() -> None:
    """The outcome record is response-side only: the SDK call keeps its exact shape."""
    from genmaster.providers.openai import prepare_request

    client = _OpenAIClient([_responses_response()])
    schema = {"type": "object", "properties": {"answer": {"type": "string"}}}
    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        api_format="openai-responses",
        model="gpt-5.6",
        thinking_level="high",
        max_output_tokens=512,
        strict_schema=True,
    )
    request = ProviderRequest(
        job_id="0001",
        request_text="row text",
        structured_output=True,
        schema=schema,
        system_instruction="system",
        file_parts=(),
        extra_body={
            "service_tier": "flex",
            "prompt_cache_key": "cache-a",
            "prompt_cache_options": {"ttl": "30m"},
        },
        schema_mode="schema-in-request",
    )

    OpenAIConnector(
        generation=generation,
        api_key="key",
        client=client,
    ).generate(prepare_request(request, generation))

    assert client.responses.kwargs_history == [
        {
            "model": "gpt-5.6",
            "input": "row text",
            "store": False,
            "instructions": "system",
            "max_output_tokens": 512,
            "reasoning": {"effort": "high"},
            "text": {
                "format": {
                    "type": "json_schema",
                    "name": "genmaster_output",
                    "schema": schema,
                    "strict": True,
                }
            },
            "prompt_cache_key": "cache-a",
            "prompt_cache_options": {"ttl": "30m"},
            "extra_body": {"service_tier": "flex"},
        }
    ]


def test_chat_request_arguments_are_unchanged_by_outcome_extraction() -> None:
    """The outcome record is response-side only: the SDK call keeps its exact shape."""
    from genmaster.providers.openai_compatible import prepare_request

    client = _ChatClient([_chat_response()])
    schema = {"type": "object", "properties": {"answer": {"type": "string"}}}
    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        api_format="openai-chat",
        model="gpt-5.1",
        max_output_tokens=512,
        strict_schema=True,
    )
    request = ProviderRequest(
        job_id="0001",
        request_text="row text",
        structured_output=True,
        schema=schema,
        system_instruction="system",
        file_parts=(),
        extra_body={"temperature": 0.2},
        schema_mode="schema-in-request",
    )

    OpenAICompatibleConnector(
        generation=generation,
        api_key="key",
        client=client,
    ).generate(prepare_request(request, generation))

    assert client.chat.completions.kwargs_history == [
        {
            "model": "gpt-5.1",
            "messages": [
                {"role": "system", "content": "system"},
                {"role": "user", "content": "row text"},
            ],
            "max_tokens": 512,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "genmaster_output",
                    "schema": schema,
                    "strict": True,
                },
            },
            "extra_body": {"temperature": 0.2},
        }
    ]
