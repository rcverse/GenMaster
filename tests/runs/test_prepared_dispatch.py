"""The recorded parameters are the values the SDK and batch dispatcher get.

One prepared object per row feeds both the attempt evidence
and the connector dispatch. These tests run real connectors against fake SDK
surfaces — no provider calls — and compare the captured SDK kwargs with the
recorded parameters key for key.
"""

from __future__ import annotations

import csv as csv_module
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from genmaster.errors import ProviderTransientError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.project.paths import atomic_write_yaml, read_json_file, read_yaml_file
from genmaster.providers.models import ProviderResponse
from genmaster.runs.service import CURRENT_PARAMETER_CONTRACT_VERSION
from genmaster.runs.storage import RunPaths


@pytest.fixture(autouse=True)
def _skip_retry_backoff(skip_retry_backoff: None) -> None:
    pass

# Parameters are everything the SDK call carries except identity (model), content
# (input/messages/instructions), and the fixed store policy — those are recorded
# elsewhere in the payload or are GenMaster constants.
_OPENAI_CONTENT_KEYS = {"model", "input", "store", "instructions"}
_CHAT_CONTENT_KEYS = {"model", "messages"}
_GEMINI_CONTENT_KEYS = {"model", "input", "store", "system_instruction"}

SCHEMA = {
    "type": "object",
    "properties": {"summary": {"type": "string"}},
    "required": ["summary"],
    "additionalProperties": False,
}


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _create_rich_run(tmp_path: Path) -> Path:
    """A run with structured output, one attached row, and an options column."""

    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    attachment = tmp_path / "external/chart.png"
    attachment.parent.mkdir(parents=True, exist_ok=True)
    attachment.write_bytes(b"\x89PNG\r\n")
    source_csv = tmp_path / "external/source.csv"
    with source_csv.open("w", newline="", encoding="utf-8") as handle:
        writer = csv_module.writer(handle)
        writer.writerow(["title", "attachment", "request_options"])
        writer.writerow(["Alpha", str(attachment), '{"temperature": 0.7}'])
        writer.writerow(["Beta", "", ""])
    schema_path = _write_text(tmp_path / "external/schema.json", json.dumps(SCHEMA))
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "demo-project"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=True,
            schema_path=schema_path,
            attachment_path_fields=["attachment"],
        ),
    )
    return create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )


def _edit_frozen_generation(run_root: Path, **updates: Any) -> None:
    paths = RunPaths.for_root(run_root)
    config = read_yaml_file(paths.config_file)
    config["generation"].update(updates)
    atomic_write_yaml(paths.config_file, config)


def _payload(run_root: Path, job_id: str = "0001") -> dict:
    from genmaster.runs.storage import RunStorage

    evidence = RunStorage(run_root).snapshot().attempts[(job_id, "attempt_001")]
    assert evidence.request is not None
    return evidence.request


class _RecordingResponses:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] | None = None

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.kwargs = kwargs
        return SimpleNamespace(
            status="completed",
            id="resp-1",
            output=[],
            incomplete_details=None,
            output_text='{"summary": "ok"}',
        )


class _RecordingCompletions:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] | None = None

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.kwargs = kwargs
        return SimpleNamespace(
            id="chatcmpl-1",
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(
                        content='{"summary": "ok"}', refusal=None, tool_calls=None
                    ),
                    finish_reason="stop",
                )
            ],
        )


class _RecordingInteractions:
    def __init__(self) -> None:
        self.kwargs: dict[str, Any] | None = None

    def create(self, **kwargs: Any) -> SimpleNamespace:
        self.kwargs = kwargs
        return SimpleNamespace(
            status="completed", id="int-1", errors=None, output_text='{"summary": "ok"}'
        )


class _RecordingFiles:
    def __init__(self) -> None:
        self.uploads: list[dict[str, Any]] = []
        self.deleted: list[str] = []

    def upload(self, **kwargs: Any) -> SimpleNamespace:
        self.uploads.append(kwargs)
        return SimpleNamespace(
            name=f"files/upload-{len(self.uploads)}",
            uri=f"https://files.example/upload-{len(self.uploads)}",
            state="ACTIVE",
        )

    def delete(self, *, name: str) -> None:
        self.deleted.append(name)


def test_openai_dispatch_sends_exactly_the_recorded_parameters(tmp_path: Path) -> None:
    from genmaster.providers.openai import OpenAIConnector
    from genmaster.runs.execute import execute_run

    run_root = _create_rich_run(tmp_path)
    _edit_frozen_generation(
        run_root,
        api_format="openai-responses",
        model="gpt-5.6",
        max_output_tokens=512,
        thinking_level="high",
        strict_schema=True,
        extra_body={"service_tier": "flex", "prompt_cache_key": "cache-a"},
    )
    paths = RunPaths.for_root(run_root)
    config = read_yaml_file(paths.config_file)
    config["input"]["provider_options_field"] = "request_options"
    atomic_write_yaml(paths.config_file, config)

    responses = _RecordingResponses()
    connector = OpenAIConnector(
        generation=RecipeGenerationConfig(
            api_key_env="GEMINI_API_KEY",
            api_format="openai-responses", model="gpt-5.6"),
        api_key="key",
        client=SimpleNamespace(responses=responses),
    )

    execute_run(run_root, connector, job_ids=["0001"])

    kwargs = responses.kwargs
    assert kwargs is not None
    payload = _payload(run_root)
    expected_parameters = {
        "max_output_tokens": 512,
        "reasoning": {"effort": "high"},
        "text": {"format": {"type": "json_schema", "name": "genmaster_output",
                            "schema": SCHEMA, "strict": True}},
        # Cache knobs are pass-through extras in v2, consumed into real parameters.
        "prompt_cache_key": "cache-a",
        "extra_body": {"service_tier": "flex", "temperature": 0.7},
    }
    # Dispatch and evidence agree, key for key.
    assert {key: value for key, value in kwargs.items() if key not in _OPENAI_CONTENT_KEYS} == (
        expected_parameters
    )
    assert payload["parameters"] == expected_parameters
    from genmaster.runs.service import CURRENT_PARAMETER_CONTRACT_VERSION

    assert payload["parameter_contract_version"] == CURRENT_PARAMETER_CONTRACT_VERSION
    # Every pre-existing evidence field survives; extra_body is the resolved operator
    # extras (recipe merged with the row cell), parameters the final composed intent.
    assert payload["extra_body"] == {
        "service_tier": "flex",
        "prompt_cache_key": "cache-a",
        "temperature": 0.7,
    }
    assert payload["provider_options_field"] == "request_options"
    assert payload["execution_mode"] == "sync"
    assert payload["evidence"] == "prepared_request_intent"


def test_openai_compatible_dispatch_sends_exactly_the_recorded_parameters(
    tmp_path: Path,
) -> None:
    from genmaster.providers.openai_compatible import OpenAICompatibleConnector
    from genmaster.runs.execute import execute_run

    run_root = _create_rich_run(tmp_path)
    _edit_frozen_generation(
        run_root,
        api_format="openai-chat",
        model="example-model",
        max_output_tokens=256,
        strict_schema=True,
        extra_body={"service_tier": "flex"},
    )
    paths = RunPaths.for_root(run_root)
    config = read_yaml_file(paths.config_file)
    config["input"]["provider_options_field"] = "request_options"
    atomic_write_yaml(paths.config_file, config)

    completions = _RecordingCompletions()
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="example-model"
        ),
        api_key="key",
        client=SimpleNamespace(chat=SimpleNamespace(completions=completions)),
    )

    execute_run(run_root, connector, job_ids=["0001"])

    kwargs = completions.kwargs
    assert kwargs is not None
    payload = _payload(run_root)
    expected_parameters = {
        "max_tokens": 256,
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "genmaster_output", "schema": SCHEMA, "strict": True},
        },
        "extra_body": {"service_tier": "flex", "temperature": 0.7},
    }
    assert {key: value for key, value in kwargs.items() if key not in _CHAT_CONTENT_KEYS} == (
        expected_parameters
    )
    assert payload["parameters"] == expected_parameters
    assert payload["parameter_contract_version"] == CURRENT_PARAMETER_CONTRACT_VERSION


def test_compatible_thinking_reaches_dispatch_and_evidence(tmp_path: Path) -> None:
    """Contract v2: the formerly omitted compatible thinking_level now wires to
    reasoning_effort; the Gemini-only media_resolution still appears nowhere."""

    from genmaster.providers.openai_compatible import OpenAICompatibleConnector
    from genmaster.runs.execute import execute_run

    run_root = _create_rich_run(tmp_path)
    _edit_frozen_generation(
        run_root,
        api_format="openai-chat",
        model="example-model",
        thinking_level="low",
        media_resolution="high",
    )

    completions = _RecordingCompletions()
    connector = OpenAICompatibleConnector(
        generation=RecipeGenerationConfig(
                       api_key_env="GEMINI_API_KEY",
            api_format="openai-chat", model="example-model"
        ),
        api_key="key",
        client=SimpleNamespace(chat=SimpleNamespace(completions=completions)),
    )

    execute_run(run_root, connector, job_ids=["0001"])

    kwargs = completions.kwargs
    assert kwargs is not None
    assert kwargs["reasoning_effort"] == "low"
    assert "media_resolution" not in kwargs
    payload = _payload(run_root)
    # Structured output still maps; the wired thinking joins the recorded parameters.
    assert payload["parameters"] == {
        "reasoning_effort": "low",
        "response_format": {
            "type": "json_schema",
            "json_schema": {"name": "genmaster_output", "schema": SCHEMA},
        },
    }
    assert payload["parameter_contract_version"] == CURRENT_PARAMETER_CONTRACT_VERSION


def test_gemini_dispatch_sends_exactly_the_recorded_parameters(tmp_path: Path) -> None:
    from genmaster.providers.gemini import GeminiConnector
    from genmaster.runs.execute import execute_run

    run_root = _create_rich_run(tmp_path)
    _edit_frozen_generation(
        run_root,
        api_format="gemini",
        model="gemini-3.8-flash",
        max_output_tokens=512,
        thinking_level="low",
        media_resolution="high",
    )

    interactions = _RecordingInteractions()
    files = _RecordingFiles()
    connector = GeminiConnector(
        generation=RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", model="gemini-3.8-flash"),
        api_key="key",
        client=SimpleNamespace(interactions=interactions, files=files),
    )

    execute_run(run_root, connector, job_ids=["0001"])

    kwargs = interactions.kwargs
    assert kwargs is not None
    payload = _payload(run_root)
    expected_parameters = {
        "generation_config": {"max_output_tokens": 512, "thinking_level": "low"},
        "response_format": [
            {"type": "text", "mime_type": "application/json", "schema": SCHEMA}
        ],
    }
    # How long the client waits is GenMaster's own setting, not part of the request.
    assert kwargs.pop("timeout") == 120
    assert {key: value for key, value in kwargs.items() if key not in _GEMINI_CONTENT_KEYS} == (
        expected_parameters
    )
    assert payload["parameters"] == expected_parameters
    assert payload["parameter_contract_version"] == CURRENT_PARAMETER_CONTRACT_VERSION
    # The media resolution applied to the image part is recorded where it was applied.
    assert payload["file_parts"][0]["resolution"] == "high"
    # ...and it reached the wire through the same prepared plan.
    assert kwargs["input"][1]["resolution"] == "high"
    # The upload/delete lifecycle is unchanged.
    assert files.deleted == ["files/upload-1"]


def test_retries_reuse_the_same_prepared_object(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run

    class _FlakyConnector:
        api_format = "gemini"

        def __init__(self) -> None:
            self.prepared: list[Any] = []

        def generate(self, prepared: Any) -> ProviderResponse:
            self.prepared.append(prepared)
            if len(self.prepared) < 3:
                raise ProviderTransientError("try later")
            return ProviderResponse(text='{"summary": "ok"}')

    run_root = _create_rich_run(tmp_path)
    _edit_frozen_generation(
        run_root, max_output_tokens=512, retry_count=2, concurrency=1
    )
    connector = _FlakyConnector()

    execute_run(run_root, connector, job_ids=["0001"])

    # Three dispatches, one prepared object: no re-preparation drift between retries.
    assert len(connector.prepared) == 3
    assert connector.prepared[0] is connector.prepared[1] is connector.prepared[2]
    payload = _payload(run_root)
    assert payload["parameters"] == connector.prepared[0].parameters


# --- batch: submission records carry the prepared parameters --------------------


def _tune_frozen_gemini_for_batch(run_root: Path) -> dict[str, Any]:
    _edit_frozen_generation(
        run_root,
        api_format="gemini",
        model="gemini-3.8-flash",
        max_output_tokens=512,
        thinking_level="medium",
    )
    return {
        "generation_config": {
            "max_output_tokens": 512,
            "thinking_config": {"thinking_level": "MEDIUM"},
        }
    }


class _CollectingConnector:
    """Minimal fake batch connector: records prepared requests, then succeeds."""

    api_format = "gemini"

    def __init__(self) -> None:
        self.prepared: list[Any] = []
        self.cleanup_calls = 0

    def prepare_batch(self, requests: Any, *, jsonl_path: Path, record_upload: Any) -> Any:
        from genmaster.providers.models import BatchInputUpload, BatchPreparation

        self.prepared = list(requests)
        upload = BatchInputUpload(
            resource_name="files/input-jsonl",
            source_path=jsonl_path,
            purpose="batch_input",
        )
        record_upload(upload)
        return BatchPreparation(
            jsonl_path=jsonl_path,
            request_keys=tuple(request.request.job_id for request in requests),
            attachment_uploads=(),
            input_upload=upload,
        )

    def submit_batch(self, preparation: Any, *, display_name: str) -> Any:
        self.display_name = display_name
        from genmaster.providers.models import BatchState, BatchStatus, BatchSubmission

        status = BatchStatus(
            provider_name="batches/123",
            display_name=display_name,
            raw_state="JOB_STATE_PENDING",
            state=BatchState.NONTERMINAL,
            output_file_name=None,
        )
        return BatchSubmission(
            provider_name="batches/123", display_name=display_name, status=status
        )

    def get_batch(self, provider_name: str) -> Any:
        from genmaster.providers.models import BatchState, BatchStatus

        return BatchStatus(
            provider_name=provider_name,
            display_name=self.display_name,
            raw_state="JOB_STATE_SUCCEEDED",
            state=BatchState.SUCCEEDED,
            output_file_name="files/results",
        )

    def list_batches_by_display_name(self, display_name: str) -> tuple:
        raise NotImplementedError

    def download_batch_results(self, status: Any) -> bytes:
        return (
            b'{"key":"0001","response":{"text":"Alpha"}}\n'
            b'{"key":"0002","response":{"text":"Beta"}}\n'
            b'{"key":"0003","response":{"text":"Gamma"}}\n'
        )

    def parse_batch_result_line(self, line: str) -> Any:
        from genmaster.providers.models import BatchLineResult

        key = line.split('"key":"', 1)[1].split('"', 1)[0]
        return BatchLineResult(key=key, response=ProviderResponse(text=key))

    def cleanup_batch_inputs(self, uploads: Any) -> None:
        self.cleanup_calls += 1


def test_batch_submission_records_carry_the_prepared_parameters(tmp_path: Path) -> None:
    from genmaster.runs.batch import submit_batch_run
    from tests.runs.test_batch import _create_batch_run

    run_root = _create_batch_run(tmp_path)
    expected = _tune_frozen_gemini_for_batch(run_root)
    connector = _CollectingConnector()

    submit_batch_run(run_root, connector)

    # The connector received prepared objects, and the persisted records carry the
    # same submission-time parameters plus the contract version as provenance.
    assert [prepared.parameters for prepared in connector.prepared] == [expected] * 3
    from genmaster.runs.storage import RunStorage

    batch = RunStorage(run_root).snapshot().batch
    assert batch is not None
    assert [record.parameters for record in batch.requests] == [expected] * 3
    assert [record.parameter_contract_version for record in batch.requests] == [
        CURRENT_PARAMETER_CONTRACT_VERSION
    ] * 3


def test_batch_collection_evidence_matches_the_submission_record(tmp_path: Path) -> None:
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from tests.runs.test_batch import _create_batch_run

    run_root = _create_batch_run(tmp_path)
    expected = _tune_frozen_gemini_for_batch(run_root)
    connector = _CollectingConnector()
    submit_batch_run(run_root, connector)

    result = reconcile_batch_run(run_root, connector)

    assert result is not None and result.state == "collected"
    payload = _payload(run_root)
    assert payload["parameters"] == expected
    assert payload["parameter_contract_version"] == CURRENT_PARAMETER_CONTRACT_VERSION
    assert payload["execution_mode"] == "batch"


def test_batch_collection_reads_the_record_instead_of_repreparing(tmp_path: Path) -> None:
    """Edit the persisted record between submission and collection: the evidence
    mirrors the record, proving collection never reconstructs parameters through
    the current mapping."""

    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from tests.runs.storage_support import event_records, replace_event_records
    from tests.runs.test_batch import _create_batch_run

    run_root = _create_batch_run(tmp_path)
    _tune_frozen_gemini_for_batch(run_root)
    connector = _CollectingConnector()
    submit_batch_run(run_root, connector)

    records = event_records(run_root)
    for record in records:
        if record["event"] == "batch_request_prepared":
            record["data"]["parameters"] = {"generation_config": {"max_output_tokens": 256}}
    replace_event_records(run_root, records)

    result = reconcile_batch_run(run_root, connector)

    assert result is not None and result.state == "collected"
    assert _payload(run_root)["parameters"] == {"generation_config": {"max_output_tokens": 256}}


def test_collection_of_a_pre_contract_batch_record_omits_the_new_fields(
    tmp_path: Path,
) -> None:
    """A batch submitted before parameter recording has no persisted parameters:
    collection writes the historical evidence shape rather than inventing values."""

    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from tests.runs.storage_support import event_records, replace_event_records
    from tests.runs.test_batch import _create_batch_run

    run_root = _create_batch_run(tmp_path)
    _tune_frozen_gemini_for_batch(run_root)
    connector = _CollectingConnector()
    submit_batch_run(run_root, connector)

    records = event_records(run_root)
    for record in records:
        if record["event"] == "batch_request_prepared":
            record["data"].pop("parameters", None)
            record["data"].pop("parameter_contract_version", None)
    replace_event_records(run_root, records)

    result = reconcile_batch_run(run_root, connector)

    assert result is not None and result.state == "collected"
    payload = _payload(run_root)
    assert "parameters" not in payload
    assert "parameter_contract_version" not in payload
    assert payload["execution_mode"] == "batch"
    assert payload["evidence"] == "prepared_request_intent"


def test_batch_collection_stays_ungated_for_a_pre_v2_run(tmp_path: Path) -> None:
    """An already-submitted batch reconciles even after its run predates the current
    contract: collection reads the persisted submission records, never the dispatch
    gate, and the record's submission-time version stays the provenance."""

    from genmaster.project.paths import atomic_write_json
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from tests.runs.test_batch import _create_batch_run

    run_root = _create_batch_run(tmp_path)
    expected = _tune_frozen_gemini_for_batch(run_root)
    connector = _CollectingConnector()
    submit_batch_run(run_root, connector)

    # The world moves on under the submitted batch: the run marker now predates v2.
    manifest_file = RunPaths.for_root(run_root).manifest_file
    run_manifest = read_json_file(manifest_file)
    run_manifest["parameter_contract_version"] = 1
    atomic_write_json(manifest_file, run_manifest)

    result = reconcile_batch_run(run_root, connector)

    assert result is not None and result.state == "collected"
    payload = _payload(run_root)
    assert payload["parameters"] == expected
    # The records retain the contract version used at submission time.
    from genmaster.runs.service import CURRENT_PARAMETER_CONTRACT_VERSION

    assert payload["parameter_contract_version"] == CURRENT_PARAMETER_CONTRACT_VERSION
