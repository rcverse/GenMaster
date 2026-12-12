"""Object-root admission prevents paid results without named export payloads."""

import json

import pytest
from typer.testing import CliRunner

from genmaster.app import runs
from genmaster.cli.app import app
from genmaster.errors import SchemaCompatibilityError
from genmaster.runs.batch import reconcile_batch_run, submit_batch_run
from genmaster.runs.execute import execute_run
from genmaster.runs.storage import RunStorage
from tests.cli.test_plan_credentials import _create_project
from tests.runs.test_snapshot_reads import _CollectionConnector, _Connector, _sized_run


def test_recipe_cli_refuses_array_root_before_publication(tmp_path):
    project = _create_project(tmp_path)
    schema = tmp_path / "array.json"
    schema.write_text('{"type":"array","items":{"type":"string"}}')
    result = CliRunner().invoke(app, [
        "--workspace", str(tmp_path / "genmaster"), "--output", "jsonl",
        "recipe", "create", "demo", "array", "--prompt-mode", "default",
        "--prompt-instructions", str(tmp_path / "external/system.txt"), "--field", "title",
        "--structured-output", "--schema", str(schema),
        "--api-key-env", "GEMINI_API_KEY",
    ])
    assert result.exit_code == 1, result.stdout
    assert "object" in result.stdout
    assert not (project / "recipes/array").exists()


def test_frozen_array_root_is_readable_but_refuses_new_dispatch(tmp_path):
    root = _sized_run(tmp_path, 2)
    store = RunStorage(root)
    schema = store.recipe_asset_dir("summary", "schema") / "schema.json"
    schema.write_text('{"type":"array","items":{"type":"string"}}')
    assert store.snapshot().run.job_counts == {"pending": 2}

    class Connector(_Connector):
        def generate(self, prepared):
            pytest.fail("invalid root entered provider")

    with pytest.raises(SchemaCompatibilityError, match="object"):
        execute_run(root, Connector())
    assert not store.snapshot().attempts


def test_paid_historical_array_batch_collects_without_reinterpreting_output(tmp_path, monkeypatch):
    from genmaster import schema
    from genmaster.providers.models import BatchLineResult, ProviderResponse

    root = _sized_run(tmp_path, 2)
    store = RunStorage(root)
    (store.recipe_asset_dir("summary", "schema") / "schema.json").write_text(
        '{"type":"array","items":{"type":"string"}}'
    )

    class Connector(_CollectionConnector):
        def parse_batch_result_line(self, line):
            return BatchLineResult(key=json.loads(line)["key"],
                                   response=ProviderResponse(text='["value"]'))

    connector = Connector(2)
    # Construct the supported pre-correction persisted request, through its real writer.
    with monkeypatch.context() as prior:
        prior.setattr(schema, "validate_output_schema", lambda schema: None)
        submitted = submit_batch_run(root, connector)
    connector.display_name = submitted.manifest.display_name
    result = reconcile_batch_run(root, connector)
    assert result is not None and result.state == "collected"
    snapshot = store.snapshot()
    assert snapshot.run.job_counts == {"failed_validation": 2}
    assert all(e.raw_response == '["value"]' and e.parsed_output is None
               for e in snapshot.attempts.values())
    assert connector.create_calls == 1


def test_resume_preview_refuses_frozen_non_object_before_consent(tmp_path):
    from tests.app.test_resolution import _create_project, _create_run

    root = _create_run(_create_project(tmp_path))
    (RunStorage(root).recipe_asset_dir("summary", "schema") / "schema.json").write_text(
        '{"type":"array","items":{"type":"string"}}'
    )
    result = CliRunner().invoke(app, [
        "--workspace", str(tmp_path / "genmaster"), "--output", "jsonl",
        "run", "resume", "demo", root.name, "--dry-run",
    ])
    assert result.exit_code == 1 and "object" in result.stdout
    assert not (tmp_path / "genmaster/plans").exists()
    status = runs.show_run_status(runs.RunRequest(tmp_path / "genmaster", "demo", root.name))
    assert status.summary.job_counts == {"pending": 9}
