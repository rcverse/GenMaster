"""Process crashes recover from the durable run event log."""

import subprocess
import sys
from pathlib import Path

import pytest


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _create_run(tmp_path: Path) -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\n",
    )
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
            selected_fields=["title", "body"],
            structured_output=False,
            schema_path=None,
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


def _complete_attempt(root: Path, job_id: str) -> None:
    from genmaster.runs.storage import RunStorage

    store = RunStorage(root)
    store.append("attempt_allocated", job_id=job_id, attempt_id="attempt_001", data={})
    store.append(
        "prepared",
        job_id=job_id,
        attempt_id="attempt_001",
        data={"request_text": "test request"},
    )
    store.append(
        "dispatched",
        job_id=job_id,
        attempt_id="attempt_001",
        data={"ordinal": 1},
    )
    store.append(
        "response_received",
        job_id=job_id,
        attempt_id="attempt_001",
        data={"raw_response": "durable answer"},
    )
    store.append(
        "finished",
        job_id=job_id,
        attempt_id="attempt_001",
        data={"report": {"ok": True, "structured_output": False}},
    )


def test_subprocess_death_after_attempt_allocation_is_proven_unsent(tmp_path: Path) -> None:
    from genmaster.runs.execute import plan_resume_job_ids, resume_run
    from genmaster.runs.state import recover_incomplete_attempts
    from genmaster.runs.storage import RunPaths, RunStorage

    run_root = _create_run(tmp_path)
    script = (
        "import os\n"
        "from pathlib import Path\n"
        "from genmaster.runs.storage import RunStorage\n"
        f"RunStorage(Path({str(run_root)!r})).append("
        "'attempt_allocated', job_id='0001', attempt_id='attempt_001', data={})\n"
        "os._exit(77)\n"
    )
    result = subprocess.run([sys.executable, "-c", script], check=False)

    assert result.returncode == 77
    recover_incomplete_attempts(RunPaths.for_root(run_root))
    evidence = RunStorage(run_root).snapshot().attempts[("0001", "attempt_001")]
    assert evidence.report is not None
    assert evidence.report["stage"] == "cancelled"
    assert evidence.dispatches == []
    assert RunStorage(run_root).snapshot().jobs[0].status == "pending"
    assert plan_resume_job_ids(run_root, job_ids=["0001"]) == ["0001"]

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            from genmaster.providers.models import ProviderResponse

            del prepared
            return ProviderResponse(text="replacement")

    assert resume_run(run_root, Connector(), job_ids=["0001"]) == ["0001"]
    snapshot = RunStorage(run_root).snapshot()
    assert snapshot.jobs[0].latest_attempt == "attempt_002"
    assert snapshot.attempts[("0001", "attempt_001")] == evidence


def test_subprocess_death_during_provider_call_recovers_as_dispatch_unknown(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import plan_resume_job_ids, resume_run
    from genmaster.runs.state import recover_incomplete_attempts
    from genmaster.runs.storage import RunPaths, RunStorage

    run_root = _create_run(tmp_path)
    script = (
        "import os\n"
        "from pathlib import Path\n"
        "from genmaster.runs.execute import execute_run\n"
        "class Killer:\n"
        "    api_format = 'gemini'\n"
        "    def generate(self, prepared):\n"
        "        os._exit(77)\n"
        f"execute_run(Path({str(run_root)!r}), Killer(), job_ids=['0001'])\n"
    )
    result = subprocess.run([sys.executable, "-c", script], check=False)

    assert result.returncode == 77
    evidence = RunStorage(run_root).snapshot().attempts[("0001", "attempt_001")]
    assert evidence.dispatches
    assert evidence.report is None
    recover_incomplete_attempts(RunPaths.for_root(run_root))

    evidence = RunStorage(run_root).snapshot().attempts[("0001", "attempt_001")]
    assert evidence.projected_report()["stage"] == "dispatch"
    assert RunStorage(run_root).snapshot().jobs[0].status == "failed_request"
    assert plan_resume_job_ids(run_root, job_ids=["0001"]) == ["0001"]

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            from genmaster.providers.models import ProviderResponse

            del prepared
            return ProviderResponse(text="replacement")

    assert resume_run(
        run_root,
        Connector(),
        job_ids=["0001"],

    ) == ["0001"]
    assert RunStorage(run_root).snapshot().jobs[0].latest_attempt == "attempt_002"


def test_subprocess_death_after_response_preserves_raw_evidence_and_fails_closed(
    tmp_path: Path,
) -> None:
    from genmaster.runs.state import recover_incomplete_attempts
    from genmaster.runs.storage import RunPaths, RunStorage

    run_root = _create_run(tmp_path)
    script = (
        "import os\n"
        "from pathlib import Path\n"
        "from genmaster.runs.storage import RunStorage\n"
        "original = RunStorage.append\n"
        "def stop_after_response(self, event, **kwargs):\n"
        "    result = original(self, event, **kwargs)\n"
        "    if event == 'response_received':\n"
        "        os._exit(77)\n"
        "    return result\n"
        "RunStorage.append = stop_after_response\n"
        "from genmaster.runs.execute import execute_run\n"
        "from genmaster.providers.models import ProviderResponse\n"
        "class Connector:\n"
        "    api_format = 'gemini'\n"
        "    def generate(self, prepared):\n"
        "        return ProviderResponse(text='durable answer')\n"
        f"execute_run(Path({str(run_root)!r}), Connector(), job_ids=['0001'])\n"
    )
    result = subprocess.run([sys.executable, "-c", script], check=False)

    assert result.returncode == 77
    evidence = RunStorage(run_root).snapshot().attempts[("0001", "attempt_001")]
    assert evidence.raw_response == "durable answer"
    assert evidence.report is None

    recover_incomplete_attempts(RunPaths.for_root(run_root))
    evidence = RunStorage(run_root).snapshot().attempts[("0001", "attempt_001")]
    assert evidence.raw_response == "durable answer"
    assert evidence.projected_report()["stage"] == "dispatch"
    assert RunStorage(run_root).snapshot().jobs[0].status == "failed_request"


def test_historical_unmarked_attempt_converts_to_explicit_uncertainty(tmp_path: Path) -> None:
    from genmaster.runs.service import RunCreateRequest
    from genmaster.runs.storage import RunStorage
    from tests.legacy_runtime import convert_legacy_run, create_legacy_run

    current_root = _create_run(tmp_path)
    project_root = current_root.parents[1]
    root = create_legacy_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143001",
            sample_set_name=None,
        )
    )
    old_attempt = root / "jobs" / "0001" / "attempts" / "attempt_001"
    old_attempt.mkdir(parents=True)
    request = old_attempt / "request.txt"
    request.write_text("historical prepared request")

    convert_legacy_run(root)
    snapshot = RunStorage(root).snapshot()
    evidence = snapshot.attempts[("0001", "attempt_001")]

    assert evidence.report is None
    assert evidence.projected_report()["stage"] == "dispatch"
    assert snapshot.jobs[0].status == "failed_request"
    legacy_request = (
        root / "legacy" / "jobs" / "0001" / "attempts" / "attempt_001" / "request.txt"
    )
    assert legacy_request.read_text() == "historical prepared request"


@pytest.mark.parametrize(
    "report",
    [
        {"ok": "yes", "stage": "request"},
        {"ok": False, "stage": "unknown"},
    ],
)
def test_fold_rejects_malformed_terminal_attempt_events(tmp_path: Path, report: dict) -> None:
    from genmaster.runs.storage import RunStorage

    root = _create_run(tmp_path)
    store = RunStorage(root)
    store.append("attempt_allocated", job_id="0001", attempt_id="attempt_001", data={})
    store.append(
        "finished",
        job_id="0001",
        attempt_id="attempt_001",
        data={"report": report},
    )

    with pytest.raises(ValueError, match="Terminal evidence"):
        store.snapshot()


@pytest.mark.parametrize("skipped", [False, True])
def test_read_projection_does_not_rewrite_terminal_evidence(tmp_path: Path, skipped: bool) -> None:
    from genmaster.runs.state import project_job_manifests, recover_incomplete_attempts
    from genmaster.runs.storage import RunPaths, RunStorage

    root = _create_run(tmp_path)
    _complete_attempt(root, "0001")
    if skipped:
        RunStorage(root).append("skipped", job_id="0001", data={"reason": "not needed"})
    paths = RunPaths.for_root(root)
    before = RunStorage(root).events_file.read_bytes()

    projected = project_job_manifests(paths)
    recovered = recover_incomplete_attempts(paths)

    assert projected[0].status == ("skipped" if skipped else "completed")
    assert [job.model_dump() for job in recovered] == [job.model_dump() for job in projected]
    assert RunStorage(root).events_file.read_bytes() == before


def test_export_recovery_runs_under_lock_and_keeps_dispatch_unknown_unexportable(
    tmp_path: Path, monkeypatch
) -> None:
    from genmaster.errors import PartialExportRequiredError
    from genmaster.runs import export
    from genmaster.runs.locking import LocalMutationLockError, run_mutation_lock
    from genmaster.runs.state import recover_incomplete_attempts
    from genmaster.runs.storage import RunStorage

    root = _create_run(tmp_path)
    store = RunStorage(root)
    for job_id in ("0001", "0002"):
        store.append("attempt_allocated", job_id=job_id, attempt_id="attempt_001", data={})
        store.append(
            "prepared",
            job_id=job_id,
            attempt_id="attempt_001",
            data={"request_text": "prepared"},
        )
        store.append(
            "dispatched",
            job_id=job_id,
            attempt_id="attempt_001",
            data={"ordinal": 1},
        )
    assert export.load_export_status(root)["failed_jobs"] == 2
    observed = []

    def locked_recovery(paths):
        with pytest.raises(LocalMutationLockError):
            with run_mutation_lock(root, timeout=0):
                pass
        observed.append(True)
        return recover_incomplete_attempts(paths)

    monkeypatch.setattr(export, "recover_incomplete_attempts", locked_recovery)
    with pytest.raises(PartialExportRequiredError):
        export.write_export(root)
    assert observed == [True]
