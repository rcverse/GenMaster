import hashlib
from pathlib import Path

import pytest


def _display_name(run_root: Path) -> str:
    return _batch_data(run_root)["display_name"]


def _root(value: object) -> Path:
    return value if isinstance(value, Path) else getattr(value, "root")


def _snapshot(value: object):
    from genmaster.runs.storage import RunStorage

    return RunStorage(_root(value)).snapshot()


def _batch(value: object):
    return _snapshot(value).batch


def _batch_data(value: object) -> dict:
    manifest = _batch(value)
    return manifest.model_dump(mode="json") if manifest is not None else {}


def _job(value: object, job_id: str):
    return next(job for job in _snapshot(value).jobs if job.job_id == job_id)


def _attempt(value: object, job_id: str, attempt_id: str):
    evidence = _snapshot(value).attempts.get((job_id, attempt_id))
    assert evidence is not None
    return evidence


def _report(value: object, job_id: str, attempt_id: str) -> dict:
    evidence = _attempt(value, job_id, attempt_id)
    return evidence.report if evidence.report is not None else evidence.projected_report()


def _append_batch_state(value: object, **changes: object) -> None:
    from genmaster.runs.storage import RunStorage

    RunStorage(_root(value)).append("batch_state_changed", data=changes)


def _rewrite_event(value: object, predicate, transform) -> None:
    import json

    from genmaster.runs.storage import RunStorage

    path = RunStorage(_root(value)).events_file
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    changed = False
    for record in records:
        if predicate(record):
            transform(record)
            changed = True
            break
    assert changed
    path.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records),
        encoding="utf-8",
    )


def _has_attempt(value: object, job_id: str, attempt_id: str | None = None) -> bool:
    attempts = _snapshot(value).attempts
    return any(
        attempt_job == job_id and (attempt_id is None or attempt_key == attempt_id)
        for attempt_job, attempt_key in attempts
    )


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _create_batch_run(tmp_path: Path, *, structured_output: bool = False) -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\nGamma,Third row\n",
    )
    prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    schema = None
    if structured_output:
        schema = _write_text(
            tmp_path / "external/schema.json",
            '{"type":"object","properties":{"summary":{"type":"string"}},'
            '"required":["summary"]}',
        )
    project_root = tmp_path / "demo-project"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["title", "body"],
            structured_output=structured_output,
            schema_path=schema,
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


def _create_attachment_batch_run(
    tmp_path: Path,
    attachment_cells: list[str],
) -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,attachment\n"
        + "\n".join(
            f"Row {index},{cell}" for index, cell in enumerate(attachment_cells, start=1)
        )
        + "\n",
    )
    prompt = _write_text(tmp_path / "external/system.txt", "Analyze each file.")
    project_root = tmp_path / "demo-project"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["title"],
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


class _PreparingConnector:
    api_format = "gemini"

    def generate(self, prepared):
        raise AssertionError("Batch connector must never generate synchronously.")

    def __init__(self, *, error: Exception | None = None) -> None:
        self.error = error
        self.prepare_calls = 0
        self.create_calls = 0
        self.get_calls = 0
        self.download_calls = 0
        self.cleanup_calls = 0
        self.cleaned_uploads = []
        self.requests = []

    def prepare_batch(self, requests, *, jsonl_path, record_upload):
        from genmaster.providers.models import BatchInputUpload, BatchPreparation

        self.prepare_calls += 1
        self.requests = list(requests)
        if self.error is not None:
            raise self.error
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

    def submit_batch(self, preparation, *, display_name):
        from genmaster.providers.models import BatchState, BatchStatus, BatchSubmission

        self.create_calls += 1
        status = BatchStatus(
            provider_name="batches/123",
            display_name=display_name,
            raw_state="JOB_STATE_PENDING",
            state=BatchState.NONTERMINAL,
            output_file_name=None,
        )
        return BatchSubmission(
            provider_name="batches/123",
            display_name=display_name,
            status=status,
        )

    def get_batch(self, provider_name):
        raise NotImplementedError

    def list_batches_by_display_name(self, display_name):
        raise NotImplementedError

    def download_batch_results(self, status):
        raise NotImplementedError

    def parse_batch_result_line(self, line):
        raise NotImplementedError

    def cleanup_batch_inputs(self, uploads):
        self.cleanup_calls += 1
        self.cleaned_uploads.append(tuple(uploads))


def test_submit_batch_writes_intent_before_first_provider_call(tmp_path: Path) -> None:
    from genmaster.providers.models import BatchInputUpload, BatchPreparation
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    paths = RunPaths.for_root(run_root)

    class Connector(_PreparingConnector):

        def prepare_batch(self, requests, *, jsonl_path, record_upload):
            self.prepare_calls += 1
            manifest = _batch_data(paths)
            assert manifest["state"] == "preparing"
            assert manifest["run_name"] == "summary-production-20260319-143000"
            assert manifest["display_name"] == "summary-production-20260319-143000"
            assert manifest["execution_fingerprint"]
            assert manifest["job_keys"] == {"0001": "0001", "0002": "0002", "0003": "0003"}
            assert [request["job_id"] for request in manifest["requests"]] == [
                "0001",
                "0002",
                "0003",
            ]
            assert all(request["request_text"] for request in manifest["requests"])
            assert all(
                not _has_attempt(run_root, request["job_id"])
                for request in manifest["requests"]
            )
            input_upload = BatchInputUpload(
                resource_name="files/input-jsonl",
                source_path=jsonl_path,
                purpose="batch_input",
            )
            record_upload(input_upload)
            return BatchPreparation(
                jsonl_path=jsonl_path,
                request_keys=tuple(request.request.job_id for request in requests),
                attachment_uploads=(),
                input_upload=input_upload,
            )

    connector = Connector()
    result = submit_batch_run(run_root, connector)

    assert result.manifest.state == "submitted"
    assert connector.prepare_calls == 1
    assert connector.create_calls == 1
    assert _batch_data(paths)["state"] == "submitted"


def test_submit_batch_marks_submitting_before_the_only_create(tmp_path: Path) -> None:
    from genmaster.providers.models import BatchState, BatchStatus, BatchSubmission
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    paths = RunPaths.for_root(run_root)

    class Connector(_PreparingConnector):
        def submit_batch(self, preparation, *, display_name):
            self.create_calls += 1
            persisted = _batch_data(paths)
            assert persisted["state"] == "submitting"
            assert persisted["last_error"] is None
            status = BatchStatus(
                provider_name="batches/123",
                display_name=display_name,
                raw_state="JOB_STATE_PENDING",
                state=BatchState.NONTERMINAL,
                output_file_name=None,
            )
            return BatchSubmission(
                provider_name="batches/123",
                display_name=display_name,
                status=status,
            )

    connector = Connector()
    result = submit_batch_run(run_root, connector)

    persisted = _batch_data(paths)
    assert connector.create_calls == 1
    assert result.manifest.state == "submitted"
    assert persisted["state"] == "submitted"
    assert persisted["provider_name"] == "batches/123"
    assert persisted["provider_state"] == "JOB_STATE_PENDING"


def test_ambiguous_create_never_creates_again(tmp_path: Path) -> None:
    from genmaster.errors import ProviderAmbiguousError
    from genmaster.providers.models import BatchState, BatchStatus
    from genmaster.runs.batch import submit_batch_run

    for match_count in (0, 1, 2):
        case_root = tmp_path / f"case-{match_count}"
        run_root = _create_batch_run(case_root)

        class Connector(_PreparingConnector):
            def __init__(self) -> None:
                super().__init__()
                self.matches: tuple[BatchStatus, ...] = ()
                self.list_calls = 0

            def submit_batch(self, preparation, *, display_name):
                self.create_calls += 1
                raise ProviderAmbiguousError("transport outcome is uncertain")

            def list_batches_by_display_name(self, display_name):
                self.list_calls += 1
                return self.matches

        connector = Connector()
        first = submit_batch_run(run_root, connector)
        assert first.manifest.state == "submission_unknown"
        assert connector.create_calls == 1

        if match_count:
            connector.matches = tuple(
                BatchStatus(
                    provider_name=f"batches/{index + 1}",
                    display_name=first.manifest.display_name,
                    raw_state="JOB_STATE_RUNNING",
                    state=BatchState.NONTERMINAL,
                    output_file_name=None,
                )
                for index in range(match_count)
            )
        second = submit_batch_run(run_root, connector)

        assert connector.create_calls == 1
        assert connector.list_calls == 1
        persisted = _batch_data(run_root)
        if match_count == 1:
            assert second.manifest.state == "submitted"
            assert persisted["provider_name"] == "batches/1"
            assert persisted["last_error"] is None
        else:
            assert second.manifest.state == "submission_unknown"
            if match_count == 0:
                assert "No exact display-name match" in persisted["last_error"]
            else:
                assert "2 exact display-name matches" in persisted["last_error"]


def test_submit_batch_definite_rejection_is_terminal_and_idempotent(tmp_path: Path) -> None:
    from genmaster.errors import ProviderPermanentError
    from genmaster.runs.batch import submit_batch_run

    run_root = _create_batch_run(tmp_path)

    class Connector(_PreparingConnector):
        def submit_batch(self, preparation, *, display_name):
            self.create_calls += 1
            raise ProviderPermanentError("request rejected")

        def list_batches_by_display_name(self, display_name):
            raise AssertionError("definite rejection must not reconcile")

    connector = Connector()
    first = submit_batch_run(run_root, connector)
    second = submit_batch_run(run_root, connector)

    persisted = _batch_data(run_root)
    assert first.manifest.state == "submission_failed"
    assert second.manifest.state == "submission_failed"
    assert connector.create_calls == 1
    assert persisted["last_error"] == "request rejected"
    assert persisted["cleanup_attempted"] is True
    assert connector.cleanup_calls == 1


def test_submit_batch_already_submitted_is_a_provider_noop(tmp_path: Path) -> None:
    from genmaster.runs.batch import submit_batch_run

    run_root = _create_batch_run(tmp_path)
    connector = _PreparingConnector()
    first = submit_batch_run(run_root, connector)
    before = _batch_data(run_root)
    second = submit_batch_run(run_root, connector)
    after = _batch_data(run_root)

    assert first.manifest.state == "submitted"
    assert second.manifest.state == "submitted"
    assert connector.prepare_calls == 1
    assert connector.create_calls == 1
    assert after == before


def test_submit_batch_prepared_resume_reconstructs_without_preparation(
    tmp_path: Path,
) -> None:
    from genmaster.providers.models import BatchState, BatchStatus, BatchSubmission
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    first_connector = _PreparingConnector()
    first = submit_batch_run(run_root, first_connector)
    paths = RunPaths.for_root(run_root)
    _append_batch_state(
        paths,
        state="prepared",
        provider_name=None,
        provider_state=None,
        output_file_name=None,
        last_error=None,
    )

    class Connector(_PreparingConnector):
        def submit_batch(self, preparation, *, display_name):
            self.create_calls += 1
            assert preparation.request_keys == ("0001", "0002", "0003")
            assert preparation.jsonl_path == paths.batch_input_file
            assert preparation.input_upload.resource_name == "files/input-jsonl"
            status = BatchStatus(
                provider_name="batches/456",
                display_name=display_name,
                raw_state="JOB_STATE_PENDING",
                state=BatchState.NONTERMINAL,
                output_file_name=None,
            )
            return BatchSubmission(
                provider_name="batches/456",
                display_name=display_name,
                status=status,
            )

    connector = Connector()
    result = submit_batch_run(run_root, connector)

    assert first.manifest.state == "submitted"
    assert result.manifest.state == "submitted"
    assert connector.prepare_calls == 0
    assert connector.create_calls == 1


def test_submit_batch_prepared_resume_rejects_frozen_asset_drift(
    tmp_path: Path,
) -> None:
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    first_connector = _PreparingConnector()
    submit_batch_run(run_root, first_connector)
    paths = RunPaths.for_root(run_root)
    _append_batch_state(
        paths,
        state="prepared",
        provider_name=None,
        provider_state=None,
        output_file_name=None,
        last_error=None,
    )
    next(paths.prompts_dir.iterdir()).write_text("drifted prompt")
    before = _batch_data(paths)
    connector = _PreparingConnector()

    with pytest.raises(ValueError, match="Run assets changed after freeze"):
        submit_batch_run(run_root, connector)

    assert _batch_data(paths) == before


def test_submit_batch_prepared_resume_rejects_corrupted_job_key_mapping(
    tmp_path: Path,
) -> None:
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    first_connector = _PreparingConnector()
    submit_batch_run(run_root, first_connector)
    paths = RunPaths.for_root(run_root)
    _append_batch_state(
        paths,
        state="prepared",
        provider_name=None,
        provider_state=None,
        output_file_name=None,
        last_error=None,
    )
    _rewrite_event(
        paths,
        lambda event: event["event"] == "batch_request_prepared" and event["job_id"] == "0001",
        lambda event: event.update(key="corrupted-key"),
    )
    before = _batch_data(paths)
    connector = _PreparingConnector()

    with pytest.raises(ValueError, match="request key not bound"):
        submit_batch_run(run_root, connector)

    assert connector.create_calls == 0
    assert _batch_data(paths) == before


def test_submit_batch_interruption_before_create_is_reconciled_without_retry(
    tmp_path: Path,
) -> None:
    from genmaster.providers.models import BatchState, BatchStatus
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    paths = RunPaths.for_root(run_root)

    class Connector(_PreparingConnector):
        def __init__(self) -> None:
            super().__init__()
            self.matches: tuple[BatchStatus, ...] = ()

        def submit_batch(self, preparation, *, display_name):
            self.create_calls += 1
            raise KeyboardInterrupt

        def list_batches_by_display_name(self, display_name):
            return self.matches

    connector = Connector()
    with pytest.raises(KeyboardInterrupt):
        submit_batch_run(run_root, connector)

    assert _batch_data(paths)["state"] == "submitting"
    connector.matches = (
        BatchStatus(
            provider_name="batches/789",
            display_name=_display_name(run_root),
            raw_state="JOB_STATE_PENDING",
            state=BatchState.NONTERMINAL,
            output_file_name=None,
        ),
    )
    result = submit_batch_run(run_root, connector)

    assert result.manifest.state == "submitted"
    assert connector.create_calls == 1


def test_submit_batch_preparing_resume_keeps_cumulative_uploads_and_replaces_active(
    tmp_path: Path,
) -> None:
    from genmaster.providers.models import (
        BatchInputUpload,
        BatchPreparation,
        BatchState,
        BatchStatus,
        BatchSubmission,
    )
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    paths = RunPaths.for_root(run_root)

    class Connector(_PreparingConnector):
        def prepare_batch(self, requests, *, jsonl_path, record_upload):
            self.prepare_calls += 1
            self.requests = list(requests)
            if self.prepare_calls == 1:
                record_upload(
                    BatchInputUpload(
                        resource_name="files/old-attachment",
                        source_path=tmp_path / "old.pdf",
                        purpose="attachment",
                        uri="https://files.example/old-attachment",
                    )
                )
                raise KeyboardInterrupt
            replacement = BatchInputUpload(
                resource_name="files/new-input",
                source_path=jsonl_path,
                purpose="batch_input",
            )
            record_upload(replacement)
            return BatchPreparation(
                jsonl_path=jsonl_path,
                request_keys=tuple(request.request.job_id for request in requests),
                attachment_uploads=(),
                input_upload=replacement,
            )

        def submit_batch(self, preparation, *, display_name):
            self.create_calls += 1
            status = BatchStatus(
                provider_name="batches/replacement",
                display_name=display_name,
                raw_state="JOB_STATE_PENDING",
                state=BatchState.NONTERMINAL,
                output_file_name=None,
            )
            return BatchSubmission(
                provider_name="batches/replacement",
                display_name=display_name,
                status=status,
            )

    connector = Connector()
    with pytest.raises(KeyboardInterrupt):
        submit_batch_run(run_root, connector)
    first_manifest = _batch_data(paths)
    assert first_manifest["state"] == "preparing"
    assert first_manifest["active_upload_resource_names"] == ["files/old-attachment"]

    result = submit_batch_run(run_root, connector)

    persisted = _batch_data(paths)
    assert result.manifest.state == "submitted"
    assert connector.prepare_calls == 2
    assert connector.create_calls == 1
    assert [upload["resource_name"] for upload in persisted["uploads"]] == [
        "files/old-attachment",
        "files/new-input",
    ]
    assert persisted["active_upload_resource_names"] == ["files/new-input"]


@pytest.mark.parametrize("corruption", ["drift", "job_keys"])
def test_submit_batch_uncertain_resume_validates_before_list(
    tmp_path: Path,
    corruption: str,
) -> None:
    from genmaster.errors import ProviderAmbiguousError
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    paths = RunPaths.for_root(run_root)

    class AmbiguousConnector(_PreparingConnector):
        def submit_batch(self, preparation, *, display_name):
            self.create_calls += 1
            raise ProviderAmbiguousError("uncertain create")

    first = submit_batch_run(run_root, AmbiguousConnector())
    assert first.manifest.state == "submission_unknown"
    if corruption == "drift":
        next(paths.prompts_dir.iterdir()).write_text("drifted prompt")
        expected_error = "Run assets changed after freeze"
    else:
        _rewrite_event(
            paths,
            lambda event: event["event"] == "batch_request_prepared"
            and event["job_id"] == "0001",
            lambda event: event.update(key="wrong-key"),
        )
        expected_error = "request key not bound"
    before = _batch_data(paths)

    class ReentryConnector(_PreparingConnector):
        def __init__(self) -> None:
            super().__init__()
            self.list_calls = 0

        def list_batches_by_display_name(self, display_name):
            self.list_calls += 1
            return ()

    connector = ReentryConnector()
    with pytest.raises(ValueError, match=expected_error):
        submit_batch_run(run_root, connector)

    assert connector.list_calls == 0
    assert connector.create_calls == 0
    assert _batch_data(paths) == before


def test_submit_batch_records_uploads_in_callback_order(tmp_path: Path) -> None:
    from genmaster.providers.models import BatchInputUpload, BatchPreparation
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    paths = RunPaths.for_root(run_root)
    observations: list[tuple[list[str], list[str]]] = []

    class Connector(_PreparingConnector):
        def prepare_batch(self, requests, *, jsonl_path, record_upload):
            uploads = [
                BatchInputUpload(
                    resource_name="files/attachment-1",
                    source_path=tmp_path / "attachment.pdf",
                    purpose="attachment",
                    uri="https://files.example/attachment-1",
                ),
                BatchInputUpload(
                    resource_name="files/input-jsonl",
                    source_path=jsonl_path,
                    purpose="batch_input",
                ),
            ]
            for upload in uploads:
                record_upload(upload)
                persisted = _batch_data(paths)
                observations.append(
                    (
                        [record["resource_name"] for record in persisted["uploads"]],
                        persisted["active_upload_resource_names"],
                    )
                )
            return BatchPreparation(
                jsonl_path=jsonl_path,
                request_keys=tuple(request.request.job_id for request in requests),
                attachment_uploads=(uploads[0],),
                input_upload=uploads[1],
            )

    connector = Connector()
    result = submit_batch_run(run_root, connector)

    assert observations == [
        (["files/attachment-1"], ["files/attachment-1"]),
        (["files/attachment-1", "files/input-jsonl"], [
            "files/attachment-1",
            "files/input-jsonl",
        ]),
    ]
    assert result.manifest.state == "submitted"


def test_submit_batch_marks_missing_and_relative_attachments_as_row_failures(
    tmp_path: Path,
) -> None:
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunPaths

    missing = tmp_path / "external/missing.pdf"
    run_root = _create_attachment_batch_run(tmp_path, [str(missing), "relative.pdf"])
    connector = _PreparingConnector()

    with pytest.raises(ValueError, match="No runnable jobs remain for batch submission"):
        submit_batch_run(run_root, connector)

    paths = RunPaths.for_root(run_root)
    assert connector.prepare_calls == 0
    assert _batch(paths) is None
    for job_id, expected in [("0001", "Attached source file is missing"), ("0002", "absolute")]:
        job_manifest = _job(paths, job_id)
        report = _report(paths, job_id, "attempt_001")
        assert job_manifest.status == "failed_request"
        assert report["retryable"] is True
        assert expected in report["error"]


def test_submit_batch_prepares_only_runnable_row_and_persists_attachment_evidence(
    tmp_path: Path,
) -> None:
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunPaths

    attachment = tmp_path / "external/good.pdf"
    attachment.parent.mkdir(parents=True, exist_ok=True)
    attachment.write_bytes(b"valid attachment bytes")
    missing = tmp_path / "external/missing.pdf"
    run_root = _create_attachment_batch_run(tmp_path, [str(attachment), str(missing)])
    connector = _PreparingConnector()

    result = submit_batch_run(run_root, connector)

    paths = RunPaths.for_root(run_root)
    persisted = _batch_data(paths)
    assert [request.request.job_id for request in connector.requests] == ["0001"]
    assert result.failed_request_job_ids == ("0002",)
    assert [request["job_id"] for request in persisted["requests"]] == ["0001"]
    assert persisted["requests"][0]["file_parts"] == [
        {
            "source_path": str(attachment),
            "mime_type": "application/pdf",
            "display_name": "good.pdf",
            "sha256": hashlib.sha256(attachment.read_bytes()).hexdigest(),
        }
    ]
    assert not _has_attempt(paths, "0001", "attempt_001")
    bad_report = _report(paths, "0002", "attempt_001")
    assert bad_report["stage"] == "request"
    assert bad_report["retryable"] is True
    assert "Attached source file is missing" in bad_report["error"]


def test_submit_batch_marks_unreadable_attachment_as_row_failure(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunPaths

    attachment = tmp_path / "external/readable.pdf"
    attachment.parent.mkdir(parents=True, exist_ok=True)
    attachment.write_bytes(b"pdf")
    run_root = _create_attachment_batch_run(tmp_path, [str(attachment)])
    original_read_bytes = Path.read_bytes

    def unreadable(path: Path) -> bytes:
        if path == attachment:
            raise OSError("permission denied")
        return original_read_bytes(path)

    monkeypatch.setattr(Path, "read_bytes", unreadable)
    connector = _PreparingConnector()

    with pytest.raises(ValueError, match="No runnable jobs remain for batch submission"):
        submit_batch_run(run_root, connector)

    paths = RunPaths.for_root(run_root)
    report = _report(paths, "0001", "attempt_001")
    assert report["retryable"] is True
    assert "permission denied" in report["error"]
    assert connector.prepare_calls == 0


def test_submit_batch_does_not_call_provider_when_no_runnable_rows_remain(
    tmp_path: Path,
) -> None:
    from genmaster.runs.batch import submit_batch_run

    run_root = _create_attachment_batch_run(
        tmp_path,
        [str(tmp_path / "missing-a.pdf"), str(tmp_path / "missing-b.pdf")],
    )
    connector = _PreparingConnector()

    with pytest.raises(ValueError, match="No runnable jobs remain for batch submission"):
        submit_batch_run(run_root, connector)

    assert connector.prepare_calls == 0
    assert connector.create_calls == 0
    assert _batch(run_root) is None


def test_submit_batch_rejects_configuration_before_provider_activity(tmp_path: Path) -> None:
    from genmaster.runs.batch import submit_batch_run

    run_root = _create_batch_run(tmp_path)
    connector = _PreparingConnector()
    connector.api_format = "openai-chat"

    with pytest.raises(ValueError, match="does not match"):
        submit_batch_run(run_root, connector)

    assert connector.prepare_calls == 0
    assert _batch(run_root) is None


def test_submit_batch_persists_preparation_rejection(tmp_path: Path) -> None:
    from genmaster.errors import ProviderPermanentError
    from genmaster.runs.batch import submit_batch_run

    run_root = _create_batch_run(tmp_path)
    connector = _PreparingConnector(error=ProviderPermanentError("input rejected"))

    result = submit_batch_run(run_root, connector)

    manifest = _batch_data(run_root)
    assert result.manifest.state == "submission_failed"
    assert manifest["state"] == "submission_failed"
    assert manifest["last_error"] == "input rejected"
    assert connector.create_calls == 0


def test_submit_batch_leaves_preparing_intent_after_interruption_during_upload(
    tmp_path: Path,
) -> None:
    from genmaster.providers.models import BatchInputUpload
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    paths = RunPaths.for_root(run_root)

    class Connector(_PreparingConnector):
        def prepare_batch(self, requests, *, jsonl_path, record_upload):
            record_upload(
                BatchInputUpload(
                    resource_name="files/attachment-1",
                    source_path=tmp_path / "attachment.pdf",
                    purpose="attachment",
                    uri="https://files.example/attachment-1",
                )
            )
            raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        submit_batch_run(run_root, Connector())

    manifest = _batch_data(paths)
    assert manifest["state"] == "preparing"
    assert manifest["active_upload_resource_names"] == ["files/attachment-1"]
    assert [upload["resource_name"] for upload in manifest["uploads"]] == [
        "files/attachment-1"
    ]


@pytest.mark.parametrize("provider_state", ["SUCCEEDED", "PARTIALLY_SUCCEEDED"])
def test_reconcile_success_persists_and_validates_results_before_attempts(
    tmp_path: Path,
    provider_state: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.providers.models import (
        BatchLineResult,
        BatchState,
        BatchStatus,
        ProviderResponse,
    )
    from genmaster.runs import batch as batch_module
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    paths = RunPaths.for_root(run_root)

    class Connector(_PreparingConnector):
        def get_batch(self, provider_name):
            return BatchStatus(
                provider_name=provider_name,
                display_name=_display_name(run_root),
                raw_state=f"JOB_STATE_{provider_state}",
                state=BatchState[provider_state],
                output_file_name="files/results",
            )

        def download_batch_results(self, status):
            return (
                b'{"key":"0001","response":{"text":"Alpha"}}\n'
                b'{"key":"0002","response":{"text":"Beta"}}\n'
                b'{"key":"0003","response":{"text":"Gamma"}}\n'
            )

        def parse_batch_result_line(self, line):
            key = line.split('"key":"', 1)[1].split('"', 1)[0]
            return BatchLineResult(
                key=key,
                response=ProviderResponse(text=key),
            )

    observed: dict[str, object] = {}
    original_plan = batch_module.plan_attempt

    def inspect_staging_boundary(manifest_arg):
        if not observed:
            observed["state"] = _batch_data(paths)["state"]
            observed["results"] = paths.batch_results_file.read_text(encoding="utf-8")
            observed["attempts"] = tuple(_snapshot(paths).attempts)
        return original_plan(manifest_arg)

    monkeypatch.setattr(batch_module, "plan_attempt", inspect_staging_boundary)
    connector = Connector()
    submit_batch_run(run_root, connector)
    result = reconcile_batch_run(run_root, connector)

    assert result is not None
    assert result.state == "collected"
    assert observed["state"] == "collecting"
    assert observed["results"]
    assert observed["attempts"] == ()
    assert _has_attempt(paths, "0001", "attempt_001")

    payload = _attempt(paths, "0001", "attempt_001").request
    assert payload is not None
    assert payload["execution_mode"] == "batch"
    assert payload["recipe_name"] == "summary"
    assert payload["model"] == "gemini-3.8-flash"
    # BatchRequestRecord carries no extras, so a reconstructed request has none.
    assert payload["extra_body"] == {}
    assert payload["evidence"] == "prepared_request_intent"
    assert payload["attachment_hash_scope"] == "preparation_time"


def test_reconcile_accepts_missing_optional_request_projection_metadata(
    tmp_path: Path,
) -> None:
    from genmaster.providers.models import (
        BatchLineResult,
        BatchState,
        BatchStatus,
        ProviderResponse,
    )
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from genmaster.runs.inspect import load_job_inspection
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    paths = RunPaths.for_root(run_root)

    class Connector(_PreparingConnector):
        def get_batch(self, provider_name):
            return BatchStatus(
                provider_name=provider_name,
                display_name=_display_name(run_root),
                raw_state="JOB_STATE_SUCCEEDED",
                state=BatchState.SUCCEEDED,
                output_file_name="files/results",
            )

        def download_batch_results(self, status):
            return (
                b'{"key":"0001","response":{"text":"Alpha"}}\n'
                b'{"key":"0002","response":{"text":"Beta"}}\n'
                b'{"key":"0003","response":{"text":"Gamma"}}\n'
            )

        def parse_batch_result_line(self, line):
            key = line.split('"key":"', 1)[1].split('"', 1)[0]
            return BatchLineResult(key=key, response=ProviderResponse(text=key))

    connector = Connector()
    submit_batch_run(run_root, connector)
    collected = reconcile_batch_run(run_root, connector)
    assert collected is not None
    assert collected.state == "collected"

    # Prepared-request evidence may omit optional projection metadata.
    _rewrite_event(
        paths,
        lambda event: event["event"] == "batch_request_prepared" and event["job_id"] == "0001",
        lambda event: event["data"].pop("recipe_name", None),
    )

    result = reconcile_batch_run(run_root, Connector())
    inspection = load_job_inspection(run_root, "0001")

    assert result is not None
    assert result.state == "collected"
    assert inspection["selected_outcome"] == "completed"
    assert inspection["attempts"][0]["attachments"] == []
    assert not _has_attempt(paths, "0001", "attempt_002")


def test_reconcile_submission_failed_is_terminal_no_provider_op(
    tmp_path: Path,
) -> None:
    from genmaster.errors import ProviderPermanentError
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run

    run_root = _create_batch_run(tmp_path)

    class Connector(_PreparingConnector):
        def prepare_batch(self, requests, *, jsonl_path, record_upload):
            raise ProviderPermanentError("rejected before create")

        def get_batch(self, provider_name):
            raise AssertionError("submission_failed must not fetch provider state")

    connector = Connector()
    submitted = submit_batch_run(run_root, connector)
    result = reconcile_batch_run(run_root, connector)

    assert submitted.manifest.state == "submission_failed"
    assert result is not None
    assert result.state == "submission_failed"
    persisted = _batch_data(run_root)
    assert persisted["state"] == "submission_failed"
    assert persisted["cleanup_attempted"] is True
    assert connector.cleanup_calls == 1


def test_reconcile_submitted_without_provider_name_is_unknown_without_cleanup(
    tmp_path: Path,
) -> None:
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    connector = _PreparingConnector()
    submit_batch_run(run_root, connector)
    paths = RunPaths.for_root(run_root)
    _append_batch_state(paths, state="submitted", provider_name=None)

    result = reconcile_batch_run(run_root, connector)

    assert result is not None
    assert result.state == "submission_unknown"
    assert result.last_error == "Submitted batch is missing its provider name."
    persisted = _batch_data(paths)
    assert persisted["state"] == "submission_unknown"
    assert persisted["cleanup_attempted"] is False
    assert connector.cleanup_calls == 0


def test_reconcile_structured_output_validation_uses_shared_finalizer(
    tmp_path: Path,
) -> None:
    from genmaster.providers.models import (
        BatchLineResult,
        BatchState,
        BatchStatus,
        ProviderResponse,
    )
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path, structured_output=True)
    paths = RunPaths.for_root(run_root)

    class Connector(_PreparingConnector):
        def get_batch(self, provider_name):
            return BatchStatus(
                provider_name=provider_name,
                display_name=_display_name(run_root),
                raw_state="JOB_STATE_SUCCEEDED",
                state=BatchState.SUCCEEDED,
                output_file_name="files/results",
            )

        def download_batch_results(self, status):
            return b"0001\n0002\n0003\n"

        def parse_batch_result_line(self, line):
            responses = {
                "0001": '```json\n{"summary":"ok"}\n```',
                "0002": "not json",
                "0003": 'before {"summary":"ok"} after',
            }
            return BatchLineResult(
                key=line,
                response=ProviderResponse(text=responses[line]),
            )

    connector = Connector()
    submit_batch_run(run_root, connector)
    result = reconcile_batch_run(run_root, connector)

    assert result is not None
    assert result.state == "collected"
    assert _batch_data(paths)["state"] == "collected"
    assert _job(paths, "0002").status == "failed_validation"
    assert _report(paths, "0002", "attempt_001") == {
        "ok": False,
        "stage": "validation",
        "error": "Structured output is not valid JSON.",
    }
    failed_extraction = _attempt(paths, "0002", "attempt_001").extraction
    assert failed_extraction is not None
    assert failed_extraction["step"] is None
    assert [item["step"] for item in failed_extraction["attempts"]] == [
        "direct",
        "fenced",
        "outer-object",
    ]
    assert all(item["error"] for item in failed_extraction["attempts"])
    report = _report(paths, "0001", "attempt_001")
    assert report == {"ok": True, "structured_output": True}
    fenced = _attempt(paths, "0001", "attempt_001")
    assert fenced.parsed_output == {"summary": "ok"}
    assert fenced.raw_response == '```json\n{"summary":"ok"}\n```'
    assert fenced.extraction is not None
    assert fenced.extraction["step"] == "fenced"
    outer = _attempt(paths, "0003", "attempt_001").extraction
    assert outer is not None
    assert outer["step"] == "outer-object"


def test_reconcile_preserves_per_line_provider_error_as_retryable_attempt(
    tmp_path: Path,
) -> None:
    from genmaster.providers.models import (
        BatchLineResult,
        BatchState,
        BatchStatus,
        ProviderResponse,
    )
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    paths = RunPaths.for_root(run_root)

    class Connector(_PreparingConnector):
        def get_batch(self, provider_name):
            self.get_calls += 1
            return BatchStatus(
                provider_name=provider_name,
                display_name=_display_name(run_root),
                raw_state="JOB_STATE_PARTIALLY_SUCCEEDED",
                state=BatchState.PARTIALLY_SUCCEEDED,
                output_file_name="files/results",
            )

        def download_batch_results(self, status):
            self.download_calls += 1
            return b"0001\n0002\n0003\n"

        def parse_batch_result_line(self, line):
            if line == "0002":
                return BatchLineResult(key=line, response=None, error={"code": 429})
            return BatchLineResult(key=line, response=ProviderResponse(text="ok"))

    connector = Connector()
    submit_batch_run(run_root, connector)
    result = reconcile_batch_run(run_root, connector)

    assert result is not None
    assert result.state == "collected"
    report = _report(paths, "0002", "attempt_001")
    assert report == {
        "ok": False,
        "stage": "request",
        "error": '{"code": 429}',
        "retryable": True,
    }


def test_reconcile_mapping_crash_resumes_same_attempt_id(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.providers.models import (
        BatchLineResult,
        BatchState,
        BatchStatus,
        ProviderResponse,
    )
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    paths = RunPaths.for_root(run_root)

    class Connector(_PreparingConnector):
        def get_batch(self, provider_name):
            self.get_calls += 1
            return BatchStatus(
                provider_name=provider_name,
                display_name=_display_name(run_root),
                raw_state="JOB_STATE_SUCCEEDED",
                state=BatchState.SUCCEEDED,
                output_file_name="files/results",
            )

        def download_batch_results(self, status):
            self.download_calls += 1
            return b"0001\n0002\n0003\n"

        def parse_batch_result_line(self, line):
            return BatchLineResult(key=line, response=ProviderResponse(text="ok"))

    from genmaster.runs import batch as batch_module

    original_allocate = batch_module._allocate_collection_attempt
    raised = False

    def interrupt_mapping(paths_arg, job_id, attempt_id, **kwargs):
        nonlocal raised
        if not raised and job_id == "0001":
            raised = True
            raise KeyboardInterrupt
        return original_allocate(paths_arg, job_id, attempt_id, **kwargs)

    connector = Connector()
    submit_batch_run(run_root, connector)
    monkeypatch.setattr(batch_module, "_allocate_collection_attempt", interrupt_mapping)
    with pytest.raises(KeyboardInterrupt):
        reconcile_batch_run(run_root, connector)

    interrupted = _batch_data(paths)
    assert interrupted["state"] == "collecting"
    assert interrupted["collection_attempt_ids"]["0001"] == "attempt_001"
    assert not _has_attempt(paths, "0001", "attempt_001")

    monkeypatch.setattr(batch_module, "_allocate_collection_attempt", original_allocate)
    result = reconcile_batch_run(run_root, connector)

    assert result is not None
    assert result.state == "collected"
    assert _has_attempt(paths, "0001", "attempt_001")
    assert connector.get_calls == 1
    assert connector.download_calls == 1


def test_reconcile_report_before_collected_marker_does_not_allocate_again(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.providers.models import (
        BatchLineResult,
        BatchState,
        BatchStatus,
        ProviderResponse,
    )
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path, structured_output=True)
    paths = RunPaths.for_root(run_root)

    class Connector(_PreparingConnector):
        def get_batch(self, provider_name):
            self.get_calls += 1
            return BatchStatus(
                provider_name=provider_name,
                display_name=_display_name(run_root),
                raw_state="JOB_STATE_SUCCEEDED",
                state=BatchState.SUCCEEDED,
                output_file_name="files/results",
            )

        def download_batch_results(self, status):
            self.download_calls += 1
            return b"0001\n0002\n0003\n"

        def parse_batch_result_line(self, line):
            return BatchLineResult(
                key=line,
                response=ProviderResponse(
                    text='```json\n{"summary":"ok"}\n```',
                    provider_report={
                        "served_model": "batch-model",
                        "usage": {
                            "input_tokens": 2,
                            "output_tokens": 3,
                            "reasoning_tokens": 0,
                        },
                    },
                ),
            )

    from genmaster.runs.storage import RunStorage

    original_append = RunStorage.append
    raised = False

    def interrupt_after_report(store, event, **kwargs):
        nonlocal raised
        evidence = _snapshot(paths).attempts.get(("0001", "attempt_001"))
        if (not raised and event == "batch_state_changed"
                and kwargs["data"].get("collected") and evidence and evidence.report):
            raised = True
            raise KeyboardInterrupt
        return original_append(store, event, **kwargs)

    connector = Connector()
    submit_batch_run(run_root, connector)
    monkeypatch.setattr(RunStorage, "append", interrupt_after_report)
    with pytest.raises(KeyboardInterrupt):
        reconcile_batch_run(run_root, connector)

    interrupted = _batch_data(paths)
    assert interrupted["state"] == "collecting"
    assert interrupted["collected_job_ids"] == []
    interrupted_attempt = _attempt(paths, "0001", "attempt_001")
    assert interrupted_attempt.report is not None
    assert interrupted_attempt.provider_report == {
        "served_model": "batch-model",
        "usage": {"input_tokens": 2, "output_tokens": 3, "reasoning_tokens": 0},
    }
    assert interrupted_attempt.extraction is not None
    assert interrupted_attempt.extraction["step"] == "fenced"

    monkeypatch.setattr(RunStorage, "append", original_append)
    result = reconcile_batch_run(run_root, connector)

    assert result is not None
    assert result.state == "collected"
    assert result.collected_job_ids == ["0001", "0002", "0003"]
    reentered_attempt = _attempt(paths, "0001", "attempt_001")
    assert reentered_attempt.extraction == interrupted_attempt.extraction
    assert reentered_attempt.provider_report == interrupted_attempt.provider_report
    received_events = [
        event
        for event in _snapshot(paths).events
        if event.event == "response_received" and event.job_id == "0001"
    ]
    assert len(received_events) == 1
    assert received_events[0].data["provider_report"] == interrupted_attempt.provider_report
    assert len([
        event
        for event in _snapshot(paths).events
        if event.event == "finished" and event.job_id == "0001"
    ]) == 1
    assert connector.get_calls == 1
    assert connector.download_calls == 1


def test_reconcile_cleanup_is_terminal_and_runs_once(
    tmp_path: Path,
) -> None:
    from genmaster.providers.models import (
        BatchLineResult,
        BatchState,
        BatchStatus,
        ProviderResponse,
    )
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)
    paths = RunPaths.for_root(run_root)

    class Connector(_PreparingConnector):
        def get_batch(self, provider_name):
            self.get_calls += 1
            return BatchStatus(
                provider_name=provider_name,
                display_name=_display_name(run_root),
                raw_state="JOB_STATE_SUCCEEDED",
                state=BatchState.SUCCEEDED,
                output_file_name="files/provider-output",
            )

        def download_batch_results(self, status):
            self.download_calls += 1
            return b"0001\n0002\n0003\n"

        def parse_batch_result_line(self, line):
            return BatchLineResult(key=line, response=ProviderResponse(text="ok"))

    connector = Connector()
    submit_batch_run(run_root, connector)
    result = reconcile_batch_run(run_root, connector)

    assert result is not None
    assert result.state == "collected"
    assert connector.cleanup_calls == 1
    assert [upload.resource_name for upload in connector.cleaned_uploads[0]] == [
        "files/input-jsonl"
    ]
    assert all(
        upload.resource_name != "files/provider-output"
        for upload in connector.cleaned_uploads[0]
    )
    assert result.cleanup_attempted is True
    assert paths.batch_results_file.exists()

    events_bytes = (run_root / "events.jsonl").read_bytes()
    attempt_ids = tuple(sorted(_snapshot(run_root).attempts))
    provider_calls = (
        connector.get_calls,
        connector.download_calls,
        connector.cleanup_calls,
    )

    again = reconcile_batch_run(run_root, connector)
    assert again is not None
    assert again.state == "collected"
    assert (run_root / "events.jsonl").read_bytes() == events_bytes
    assert tuple(sorted(_snapshot(run_root).attempts)) == attempt_ids
    assert (
        connector.get_calls,
        connector.download_calls,
        connector.cleanup_calls,
    ) == provider_calls


def test_reconcile_cleanup_exception_retains_terminal_state_without_retry(
    tmp_path: Path,
) -> None:
    from genmaster.providers.models import (
        BatchLineResult,
        BatchState,
        BatchStatus,
        ProviderResponse,
    )
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run

    run_root = _create_batch_run(tmp_path)

    class Connector(_PreparingConnector):
        def get_batch(self, provider_name):
            return BatchStatus(
                provider_name=provider_name,
                display_name=_display_name(run_root),
                raw_state="JOB_STATE_SUCCEEDED",
                state=BatchState.SUCCEEDED,
                output_file_name="files/results",
            )

        def download_batch_results(self, status):
            return b"0001\n0002\n0003\n"

        def parse_batch_result_line(self, line):
            return BatchLineResult(key=line, response=ProviderResponse(text="ok"))

        def cleanup_batch_inputs(self, uploads):
            self.cleanup_calls += 1
            raise RuntimeError("cleanup unavailable")

    connector = Connector()
    submit_batch_run(run_root, connector)
    result = reconcile_batch_run(run_root, connector)

    assert result is not None
    assert result.state == "collected"
    assert result.cleanup_attempted is True
    assert result.cleanup_error == "cleanup unavailable"
    assert connector.cleanup_calls == 1
    again = reconcile_batch_run(run_root, connector)
    assert again is not None
    assert again.state == "collected"
    assert connector.cleanup_calls == 1


@pytest.mark.parametrize("mismatch", ["provider_name", "display_name"])
def test_reconcile_provider_binding_mismatch_stays_submitted_and_rethrows(
    tmp_path: Path,
    mismatch: str,
) -> None:
    from genmaster.errors import ProviderResponseError
    from genmaster.providers.models import BatchState, BatchStatus
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run

    run_root = _create_batch_run(tmp_path)

    class Connector(_PreparingConnector):
        def get_batch(self, provider_name):
            return BatchStatus(
                provider_name=(
                    "batches/other" if mismatch == "provider_name" else provider_name
                ),
                display_name=(
                    "other-display"
                    if mismatch == "display_name"
                    else _display_name(run_root)
                ),
                raw_state="JOB_STATE_RUNNING",
                state=BatchState.NONTERMINAL,
                output_file_name=None,
            )

        def download_batch_results(self, status):
            raise AssertionError("binding mismatch must not download results")

    connector = Connector()
    submit_batch_run(run_root, connector)
    with pytest.raises(ProviderResponseError):
        reconcile_batch_run(run_root, connector)

    persisted = _batch_data(run_root)
    assert persisted["state"] == "submitted"
    assert persisted["last_error"]
    assert connector.cleanup_calls == 0
    assert not _has_attempt(run_root, "0001")


@pytest.mark.parametrize("result_kind", ["empty", "parser_error"])
def test_reconcile_empty_or_parser_malformed_results_fail_before_attempts(
    tmp_path: Path,
    result_kind: str,
) -> None:
    from genmaster.providers.models import BatchState, BatchStatus
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run

    run_root = _create_batch_run(tmp_path)

    class Connector(_PreparingConnector):
        def get_batch(self, provider_name):
            return BatchStatus(
                provider_name=provider_name,
                display_name=_display_name(run_root),
                raw_state="JOB_STATE_SUCCEEDED",
                state=BatchState.SUCCEEDED,
                output_file_name="files/results",
            )

        def download_batch_results(self, status):
            return b"" if result_kind == "empty" else b"not-json\n"

        def parse_batch_result_line(self, line):
            raise ValueError("malformed provider result line")

    connector = Connector()
    submit_batch_run(run_root, connector)
    result = reconcile_batch_run(run_root, connector)

    assert result is not None
    assert result.state == "collection_failed"
    persisted = _batch_data(run_root)
    assert persisted["state"] == "collection_failed"
    assert persisted["cleanup_attempted"] is True
    assert connector.cleanup_calls == 1
    assert not _has_attempt(run_root, "0001")


@pytest.mark.parametrize(
    ("provider_state", "expected_state"),
    [
        ("UNKNOWN", "submitted"),
        ("NONTERMINAL", "submitted"),
        ("FAILED", "failed"),
        ("CANCELLED", "cancelled"),
        ("EXPIRED", "expired"),
    ],
)
def test_reconcile_persists_provider_terminal_and_nonterminal_states(
    tmp_path: Path,
    provider_state: str,
    expected_state: str,
) -> None:
    from genmaster.providers.models import BatchState, BatchStatus
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run

    state = BatchState[provider_state]
    run_root = _create_batch_run(tmp_path)

    class Connector(_PreparingConnector):
        def get_batch(self, provider_name):
            return BatchStatus(
                provider_name=provider_name,
                display_name=_display_name(run_root),
                raw_state=f"JOB_STATE_{provider_state}",
                state=state,
                output_file_name="files/results",
                error=(
                    "provider terminal detail"
                    if provider_state in {"FAILED", "CANCELLED", "EXPIRED"}
                    else None
                ),
            )

        def download_batch_results(self, status):
            raise AssertionError("non-success states must not download results")

    connector = Connector()
    submit_batch_run(run_root, connector)
    result = reconcile_batch_run(run_root, connector)

    assert result is not None
    assert result.state == expected_state
    persisted = _batch_data(run_root)
    assert persisted["provider_state"] == f"JOB_STATE_{provider_state}"
    assert persisted["output_file_name"] == "files/results"
    assert not _has_attempt(run_root, "0001")


def test_reconcile_provider_error_rethrows_and_keeps_last_known_state(
    tmp_path: Path,
) -> None:
    from genmaster.errors import ProviderTransientError
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run

    run_root = _create_batch_run(tmp_path)

    class Connector(_PreparingConnector):
        def get_batch(self, provider_name):
            raise ProviderTransientError("temporary status failure")

    connector = Connector()
    submit_batch_run(run_root, connector)
    with pytest.raises(ProviderTransientError, match="temporary status failure"):
        reconcile_batch_run(run_root, connector)

    persisted = _batch_data(run_root)
    assert persisted["state"] == "submitted"
    assert persisted["provider_state"] == "JOB_STATE_PENDING"
    assert persisted["last_error"] == "temporary status failure"


@pytest.mark.parametrize("match_count", [0, 1, 2])
def test_reconcile_uncertain_submission_recovers_only_one_exact_match(
    tmp_path: Path,
    match_count: int,
) -> None:
    from genmaster.errors import ProviderAmbiguousError
    from genmaster.providers.models import (
        BatchLineResult,
        BatchState,
        BatchStatus,
        ProviderResponse,
    )
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from genmaster.runs.storage import RunPaths

    run_root = _create_batch_run(tmp_path)

    class Connector(_PreparingConnector):
        def submit_batch(self, preparation, *, display_name):
            self.create_calls += 1
            raise ProviderAmbiguousError("uncertain create")

        def list_batches_by_display_name(self, display_name):
            return tuple(
                BatchStatus(
                    provider_name=f"batches/{index + 1}",
                    display_name=display_name,
                    raw_state="JOB_STATE_PENDING",
                    state=BatchState.NONTERMINAL,
                    output_file_name=None,
                )
                for index in range(match_count)
            )

        def get_batch(self, provider_name):
            assert match_count == 1
            return BatchStatus(
                provider_name=provider_name,
                display_name=_display_name(run_root),
                raw_state="JOB_STATE_SUCCEEDED",
                state=BatchState.SUCCEEDED,
                output_file_name="files/results",
            )

        def download_batch_results(self, status):
            return b"0001\n0002\n0003\n"

        def parse_batch_result_line(self, line):
            return BatchLineResult(
                key=line,
                response=ProviderResponse(text=line),
            )

    connector = Connector()
    submitted = submit_batch_run(run_root, connector)
    result = reconcile_batch_run(run_root, connector)

    assert result is not None
    if match_count == 1:
        assert result.state == "collected"
        assert result.provider_name == "batches/1"
    else:
        assert result.state == "submission_unknown"
    assert connector.create_calls == 1
    assert _has_attempt(run_root, "0001") is (match_count == 1)
    assert submitted.manifest.state == "submission_unknown"
    assert RunPaths.for_root(run_root).batch_results_file.exists() is (match_count == 1)


@pytest.mark.parametrize(
    "result_lines",
    [
        ["0001", "0001", "0002", "0003"],
        ["9999", "0002", "0003"],
        ["0001", "0002"],
        ["0001", "", "0002", "0003"],
    ],
    ids=["duplicate", "unknown", "missing", "blank-interior"],
)
def test_reconcile_invalid_result_set_fails_before_attempts(
    tmp_path: Path,
    result_lines: list[str],
) -> None:
    from genmaster.providers.models import (
        BatchLineResult,
        BatchState,
        BatchStatus,
        ProviderResponse,
    )
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run

    run_root = _create_batch_run(tmp_path)

    class Connector(_PreparingConnector):
        def get_batch(self, provider_name):
            return BatchStatus(
                provider_name=provider_name,
                display_name=_display_name(run_root),
                raw_state="JOB_STATE_SUCCEEDED",
                state=BatchState.SUCCEEDED,
                output_file_name="files/results",
            )

        def download_batch_results(self, status):
            return ("\n".join(result_lines) + "\n").encode()

        def parse_batch_result_line(self, line):
            return BatchLineResult(
                key=line,
                response=ProviderResponse(text=line),
            )

    connector = Connector()
    submit_batch_run(run_root, connector)
    result = reconcile_batch_run(run_root, connector)

    assert result is not None
    assert result.state == "collection_failed"
    assert _batch_data(run_root)["state"] == (
        "collection_failed"
    )
    persisted = _batch_data(run_root)
    assert persisted["cleanup_attempted"] is True
    assert connector.cleanup_calls == 1
    for job_id in ("0001", "0002", "0003"):
        assert not _has_attempt(run_root, job_id)


def test_uncertain_submission_recovery_persists_exact_match_count(tmp_path: Path) -> None:
    from genmaster.errors import ProviderAmbiguousError
    from genmaster.providers.models import BatchState, BatchStatus
    from genmaster.runs.batch import submit_batch_run

    for match_count in (0, 1, 2):
        case_root = tmp_path / f"case-{match_count}"
        run_root = _create_batch_run(case_root)

        class Connector(_PreparingConnector):
            def __init__(self) -> None:
                super().__init__()
                self.matches: tuple[BatchStatus, ...] = ()

            def submit_batch(self, preparation, *, display_name):
                self.create_calls += 1
                raise ProviderAmbiguousError("transport outcome is uncertain")

            def list_batches_by_display_name(self, display_name):
                return self.matches

        connector = Connector()
        first = submit_batch_run(run_root, connector)
        assert first.manifest.state == "submission_unknown"
        connector.matches = tuple(
            BatchStatus(
                provider_name=f"batches/{index + 1}",
                display_name=first.manifest.display_name,
                raw_state="JOB_STATE_RUNNING",
                state=BatchState.NONTERMINAL,
                output_file_name=None,
            )
            for index in range(match_count)
        )
        submit_batch_run(run_root, connector)

        persisted = _batch_data(run_root)
        assert persisted["recovery_match_count"] == match_count


@pytest.mark.parametrize(
    "state",
    [
        "preparing",
        "prepared",
        "submitting",
        "submitted",
        "submission_unknown",
        "collecting",
        "collection_failed",
    ],
)
def test_provider_owned_batch_blocks_export_and_resolution_mutations(tmp_path, monkeypatch, state):
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.execute import execute_run, skip_run_job
    from genmaster.runs.export import write_export
    from genmaster.runs.models import batch_owns_jobs
    from genmaster.runs.storage import RunPaths

    root = _create_batch_run(tmp_path)
    submit_batch_run(root, _PreparingConnector())
    paths = RunPaths.for_root(root)
    _append_batch_state(paths, state=state)
    assert batch_owns_jobs(_batch(paths))
    with pytest.raises(ValueError, match="batch"):
        write_export(root, allow_partial=True, save_override=True).path
    assert not list((root / "exports").glob("*"))
    with pytest.raises(ValueError, match="batch"):
        skip_run_job(root, "0001", reason="operator decision")
    with pytest.raises(ValueError, match="batch"):
        execute_run(root, _PreparingConnector(), job_ids=["0001"])


def test_collection_failed_refetches_known_batch_when_local_results_missing(tmp_path):
    from genmaster.providers.models import (
        BatchLineResult,
        BatchState,
        BatchStatus,
        ProviderResponse,
    )
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from genmaster.runs.storage import RunPaths

    root = _create_batch_run(tmp_path)

    class Connector(_PreparingConnector):
        results = b"bad\n"

        def get_batch(self, provider_name):
            self.get_calls += 1
            return BatchStatus(
                provider_name=provider_name,
                display_name=_display_name(root),
                raw_state="JOB_STATE_SUCCEEDED",
                state=BatchState.SUCCEEDED,
                output_file_name="files/results",
            )

        def download_batch_results(self, status):
            self.download_calls += 1
            return self.results

        def parse_batch_result_line(self, line):
            if line == "bad":
                raise ValueError("bad line")
            return BatchLineResult(key=line, response=ProviderResponse(text=line))

    connector = Connector()
    submit_batch_run(root, connector)
    failed = reconcile_batch_run(root, connector)
    assert failed is not None and failed.state == "collection_failed"
    RunPaths.for_root(root).batch_results_file.unlink()
    connector.results = b"0001\n0002\n0003\n"
    collected = reconcile_batch_run(root, connector)
    assert collected is not None and collected.state == "collected"
    assert connector.create_calls == 1
    assert connector.download_calls == 2


@pytest.mark.parametrize("later_state", ["FAILED", "CANCELLED", "EXPIRED"])
def test_failed_collection_keeps_ownership_after_later_terminal_provider_observation(
    tmp_path, later_state
):
    from genmaster.providers.models import BatchState, BatchStatus
    from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
    from genmaster.runs.execute import skip_run_job

    root = _create_batch_run(tmp_path)

    class Connector(_PreparingConnector):
        provider_state = "SUCCEEDED"

        def get_batch(self, provider_name):
            return BatchStatus(
                provider_name=provider_name,
                display_name=_display_name(root),
                raw_state=f"JOB_STATE_{self.provider_state}",
                state=BatchState[self.provider_state],
                output_file_name="files/results",
            )

        def download_batch_results(self, status):
            return b"bad\n"

        def parse_batch_result_line(self, line):
            raise ValueError("bad results")

    connector = Connector()
    submit_batch_run(root, connector)
    first = reconcile_batch_run(root, connector)
    assert first is not None and first.state == "collection_failed"
    connector.provider_state = later_state
    later = reconcile_batch_run(root, connector)
    assert later is not None and later.state == "collection_failed"
    with pytest.raises(ValueError, match="batch"):
        skip_run_job(root, "0001", reason="not needed")
    assert connector.create_calls == 1
