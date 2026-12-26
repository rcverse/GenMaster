"""Sample aggregation must keep the worker's durable failure evidence."""

import json

from typer.testing import CliRunner

from genmaster.app import samples
from genmaster.cli.app import app
from genmaster.errors import ProviderAmbiguousError
from genmaster.runs.storage import RunStorage
from tests.app.test_samples import _sample_project


def test_sample_failure_progress_retains_status_and_operational_evidence(tmp_path, monkeypatch):
    workspace = _sample_project(tmp_path, two_recipes=True)
    samples.create_sample_set(samples.CreateSampleSetRequest(workspace, "demo", "trial", rows=2))

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            raise ProviderAmbiguousError("local simulated unknown dispatch")

    monkeypatch.setattr(samples, "verify_generation_preflight", lambda **kwargs: None)
    monkeypatch.setattr(samples, "_prepare_run_execution", lambda *args, **kwargs: Connector())
    result = CliRunner().invoke(app, [
        "--workspace", str(workspace), "--output", "jsonl", "sample", "run", "demo",
        "--sample-set", "trial", "--recipe", "summary", "--recipe", "review", "--yes",
    ])
    assert result.exit_code == 0, result.stdout
    records = [json.loads(line) for line in result.stdout.splitlines()]
    completed = [r["data"] for r in records
                 if r["event"] == "progress" and r["data"]["kind"] == "job_failed"]
    assert len(completed) == 4
    assert [event["completed_jobs"] for event in completed] == [1, 2, 3, 4]
    assert all(event["total_jobs"] == 4 for event in completed)
    for event in completed:
        assert event["job_status"] == "failed_request"
        assert event["failure_detail"] == "local simulated unknown dispatch"
        evidence = event["operational_error"]
        assert evidence["provider_subtype"] == "ambiguous"
        assert evidence["required_permission"] is None
        snapshot = RunStorage(workspace / "projects/demo/runs" / event["run_name"]).snapshot()
        report = snapshot.attempts[(event["job_id"], evidence["attempt"])].report
        assert report is not None and report["operational_error"] == evidence


def test_a_failed_sample_is_readable_by_status_and_inspect_and_names_the_resample_route(
    tmp_path, monkeypatch
):
    from genmaster.providers.models import ProviderResponse

    workspace = _sample_project(tmp_path)
    samples.create_sample_set(samples.CreateSampleSetRequest(workspace, "demo", "trial", rows=3))

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            if "Two" in prepared.request.request_text:
                raise ProviderAmbiguousError("local simulated unknown dispatch")
            return ProviderResponse(text="ok")

    monkeypatch.setattr(samples, "verify_generation_preflight", lambda **kwargs: None)
    monkeypatch.setattr(samples, "_prepare_run_execution", lambda *args, **kwargs: Connector())

    def cli(*args):
        return CliRunner().invoke(app, ["--workspace", str(workspace), "--output", "jsonl", *args])

    sampled = cli("sample", "run", "demo", "--sample-set", "trial", "--recipe", "summary", "--yes")
    assert sampled.exit_code == 0, sampled.stdout
    failed = next(
        json.loads(line)["data"]
        for line in sampled.stdout.splitlines()
        if json.loads(line)["data"].get("kind") == "job_failed"
    )
    run_name, job_id = failed["run_name"], failed["job_id"]

    status = cli("run", "status", "demo", run_name)
    assert status.exit_code == 0, status.stdout
    summary = json.loads(status.stdout)["data"]["summary"]
    assert summary["run_type"] == "sample"
    assert summary["job_counts"] == {"completed": 2, "failed_request": 1}
    assert summary["next_action"] is None

    resample = "sample run demo --sample-set trial --recipe summary --dry-run"
    for target in ([], ["--job", job_id]):
        inspected = cli("run", "inspect", "demo", run_name, *target)
        assert inspected.exit_code == 0, inspected.stdout
        inspection = json.loads(inspected.stdout)["data"]["inspection"]
        assert inspection["run_type"] == "sample"
        [step] = inspection["next_steps"]
        assert step.startswith("genmaster --workspace ") and step.endswith(resample)
        human = CliRunner().invoke(
            app, ["--workspace", str(workspace), "run", "inspect", "demo", run_name, *target],
            env={"COLUMNS": "200"},
        )
        assert human.exit_code == 0, human.output
        assert resample in human.output
        assert "run resume" not in human.output and "run skip" not in human.output

    for refused in (
        ["resume", "demo", run_name, "--dry-run"],
        ["skip", "demo", run_name, job_id, "--reason", "no"],
        ["export", "demo", run_name],
    ):
        result = cli("run", *refused)
        assert result.exit_code == 1, (refused, result.stdout)
        message = json.loads(result.stdout.splitlines()[-1])["data"]["message"]
        assert message.startswith(f"Run '{run_name}' is a sample run. "), refused
        assert f"run inspect demo {run_name} --answers" in message, message
        assert "comparison workbook" in message, message
        assert "run status" in message and "run inspect" in message, message
        assert "sample run" in message and "--dry-run" in message, message
