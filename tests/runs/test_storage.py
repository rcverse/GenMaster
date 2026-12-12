"""The storage seam preserves creation and durable pre-call evidence."""

from pathlib import Path

from genmaster.providers.models import ProviderResponse
from genmaster.runs.execute import execute_run
from tests.runs.test_service import _create_project_with_sample_set, _create_run


def test_storage_discovers_published_creation_and_frozen_rows(tmp_path: Path) -> None:
    from genmaster.runs.state import load_job_manifests
    from genmaster.runs.storage import RunPaths, published_run_roots

    project = _create_project_with_sample_set(tmp_path / "demo")
    root = _create_run(project, run_name="trial", run_type="production")
    assert published_run_roots(project) == [root]
    paths = RunPaths.for_root(root)
    assert paths.manifest_file.is_file()
    assert [job.source_row_data["title"] for job in load_job_manifests(paths)] == [
        "Alpha",
        "Beta",
        "Gamma",
    ]


def test_storage_exposes_dispatch_evidence_before_provider_entry(tmp_path: Path) -> None:
    from genmaster.runs.storage import RunStorage

    project = _create_project_with_sample_set(tmp_path / "demo")
    root = _create_run(project, run_name="trial", run_type="production")
    store = RunStorage(root)
    calls = []

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            evidence = store.snapshot().attempts[("0001", "attempt_001")]
            assert evidence.request is not None
            assert evidence.request["job_id"] == "0001"
            assert evidence.dispatches[0]["job_id"] == "0001"
            assert evidence.dispatches[0]["attempt_id"] == "attempt_001"
            assert evidence.report is None
            calls.append(prepared)
            return ProviderResponse(text="done")

    assert execute_run(root, Connector(), job_ids=["0001"]) == ["0001"]
    assert len(calls) == 1
    evidence = store.snapshot().attempts[("0001", "attempt_001")]
    assert evidence.report is not None
    assert evidence.report["ok"]
