from __future__ import annotations

from pathlib import Path
from typing import Literal

import pytest


@pytest.fixture(autouse=True)
def _skip_retry_backoff(skip_retry_backoff: None) -> None:
    pass


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _create_project(tmp_path: Path, *, rows: int = 9, structured: bool = True) -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source = _write_text(
        tmp_path / "external/source.csv",
        "title\n" + "".join(f"Row {index}\n" for index in range(1, rows + 1)),
    )
    prompt = _write_text(tmp_path / "external/system.txt", "Return JSON.")
    schema = _write_text(
        tmp_path / "external/schema.json",
        '{"type":"object","properties":{"value":{"type":"string"}},"required":["value"]}',
    )
    project_root = tmp_path / "genmaster/projects/demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
        source_csv=source,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["title"],
            structured_output=structured,
            schema_path=schema if structured else None,
        ),
    )
    return project_root


class _Connector:
    api_format = "gemini"

    def __init__(self, response: str | Exception) -> None:
        self.response = response

    def generate(self, prepared):
        from genmaster.providers.models import ProviderResponse

        del prepared
        if isinstance(self.response, Exception):
            raise self.response
        return ProviderResponse(text=self.response)


def _create_run(project_root: Path, name: str = "summary-production-20260831") -> Path:
    from genmaster.runs.service import RunCreateRequest, create_run

    return create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name=name,
            sample_set_name=None,
        )
    )


def _execute(
    run_root: Path, job_id: str, response: str | Exception, *, rerun_resolved=False
) -> None:
    from genmaster.runs.execute import execute_run

    execute_run(
        run_root,
        _Connector(response),
        job_ids=[job_id],
        rerun_resolved=rerun_resolved,

    )


def test_resolution_preserves_attempt_operational_evidence(tmp_path: Path) -> None:
    from genmaster.app import resolution, runs
    from genmaster.errors import ProviderAmbiguousError

    root = _create_run(_create_project(tmp_path))
    _execute(root, "0001", ProviderAmbiguousError("reply lost"))
    inspected, _ = runs.load_run_inspection_view(root.parents[1], run_name=root.name,
                                                job_id="0001")
    assert isinstance(inspected, runs.JobInspectionView)
    resolved = resolution.show_resolution_job(tmp_path / "genmaster", "demo", root.name, "0001")
    assert inspected.attempts[0].operational_error is not None
    assert resolved.attempts[0].operational_error == inspected.attempts[0].operational_error


def test_resolution_action_matrix_and_ordering(tmp_path: Path) -> None:
    from genmaster.app.resolution import show_resolution, show_resolution_job
    from genmaster.app.runs import JobInspectionView, load_run_inspection_view
    from genmaster.errors import (
        ProviderAmbiguousError,
        ProviderPermanentError,
        ProviderTransientError,
    )
    from genmaster.runs.execute import select_run_attempt, skip_run_job

    project_root = _create_project(tmp_path, rows=10)
    run_root = _create_run(project_root)
    _execute(run_root, "0002", ProviderTransientError("retry later"))
    _execute(run_root, "0003", ProviderPermanentError("do not retry"))
    _execute(run_root, "0010", ProviderAmbiguousError("request may have been dispatched"))
    _execute(run_root, "0004", "not json")
    from tests.app._run_storage import append_attempt

    # Converted evidence can preserve a parsed answer alongside validation failure.
    append_attempt(
        run_root,
        "0005",
        dispatched=True,
        raw_response='{"other":"value"}',
        report={
            "ok": False,
            "stage": "validation",
            "retryable": False,
            "error": "Structured output does not match the schema.",
        },
        parsed_output={"value": "reviewed"},
        origin="converted",
    )
    _execute(run_root, "0006", '{"value":"done"}')
    _execute(run_root, "0007", '{"value":"old"}')
    _execute(run_root, "0007", RuntimeError("new attempt failed"), rerun_resolved=True)
    _execute(run_root, "0008", '{"value":"old"}')
    _execute(run_root, "0008", '{"value":"new"}', rerun_resolved=True)
    select_run_attempt(run_root, "0008", "attempt_001")
    skip_run_job(run_root, "0009", reason="Not needed.")

    view = show_resolution(tmp_path / "genmaster", "demo", run_root.name)

    assert view.run_state == "needs_resolution"
    assert view.next_action == "resolve"
    assert [(category.category_id, category.job_ids) for category in view.categories] == [
        ("pending", ["0001"]),
        ("request_failures", ["0002", "0003", "0010"]),
        ("validation_failures", ["0004", "0005"]),
        ("alternate_selections", ["0007", "0008"]),
    ]
    assert view.skipped_jobs == 1
    assert view.skipped_reasons == ["0009: Not needed."]
    assert view.actions == ["export_partial", "exit"]

    expected = {
        "0001": ("pending", ["resume", "skip", "leave"]),
        "0002": ("request_failures", ["inspect", "resume", "skip", "leave"]),
        "0003": ("request_failures", ["inspect", "resume", "skip", "leave"]),
        "0010": ("request_failures", ["inspect", "resume", "skip", "leave"]),
        "0004": ("validation_failures", ["inspect", "resume", "skip", "leave"]),
        "0005": (
            "validation_failures",
            ["inspect", "resume", "accept", "skip", "leave"],
        ),
        "0007": (
            "alternate_selections",
            ["keep", "inspect", "resume", "accept"],
        ),
        "0008": (
            "alternate_selections",
            ["keep", "inspect", "resume", "accept"],
        ),
    }
    for job_id, (category, actions) in expected.items():
        job = show_resolution_job(tmp_path / "genmaster", "demo", run_root.name, job_id)
        assert job.category == category
        assert job.actions == actions
        inspected, _ = load_run_inspection_view(project_root, run_name=run_root.name, job_id=job_id)
        assert isinstance(inspected, JobInspectionView)
        assert job.attempts == inspected.attempts

    hidden = show_resolution_job(tmp_path / "genmaster", "demo", run_root.name, "0006")
    skipped = show_resolution_job(tmp_path / "genmaster", "demo", run_root.name, "0009")
    assert hidden.category == "resolved"
    assert hidden.actions == []
    assert skipped.category == "skipped"
    assert skipped.skip_reason == "Not needed."
    assert skipped.actions == []


def test_resolution_attempt_facts_and_full_export(tmp_path: Path) -> None:
    from genmaster.app.resolution import show_resolution, show_resolution_job

    project_root = _create_project(tmp_path, rows=1)
    run_root = _create_run(project_root)
    _execute(run_root, "0001", '{"value":"done"}')

    view = show_resolution(tmp_path / "genmaster", "demo", run_root.name)
    job = show_resolution_job(tmp_path / "genmaster", "demo", run_root.name, "0001")

    assert view.categories == []
    assert view.actions == ["export", "exit"]
    assert view.run_state == "complete"
    assert job.exportable is True
    assert [
        (attempt.attempt_id, attempt.has_export_payload, attempt.selectable)
        for attempt in job.attempts
    ] == [("attempt_001", True, True)]


# A pre-release GenMaster left submission_unknown without a submission ID, as here.
@pytest.mark.parametrize("state", ["submitted", "submission_unknown"])
def test_resolution_lists_newest_runs_and_stops_for_provider_owned_batch(
    tmp_path: Path, state: Literal["submitted", "submission_unknown"]
) -> None:
    from genmaster.app import resolution
    from genmaster.runs.models import BatchManifest
    from tests.app._run_storage import append_batch_state

    project_root = _create_project(tmp_path, rows=1)
    older = _create_run(project_root, "summary-production-20260830")
    newer = _create_run(project_root, "summary-production-20260831")
    batch = BatchManifest(
        run_name=newer.name,
        display_name="batch",
        state=state,
        model="gemini-test",
        api_format="gemini",
        execution_fingerprint="test",
        created_at="2026-08-31T00:00:00Z",
        updated_at="2026-08-31T00:00:00Z",
    )
    append_batch_state(newer, **batch.model_dump(mode="json"))


    choices = resolution.list_resolution_runs(tmp_path / "genmaster", "demo")
    view = resolution.show_resolution(tmp_path / "genmaster", "demo", newer.name)

    assert [choice.run_name for choice in choices] == [newer.name, older.name]
    assert view.provider_owned is True
    assert view.batch_state == state
    assert (view.run_state, view.next_action) == (state, "batch-collect")
    assert view.categories == []
    assert view.actions == ["exit"]


def test_resolution_read_work_and_facts_at_two_sizes(tmp_path, monkeypatch, record_property):
    from genmaster.app import resolution
    from genmaster.runs import inspect
    from genmaster.runs.storage import RunStorage
    from tests.runs.test_snapshot_reads import _count_builds

    counts = []
    detail_counts = []
    for size in (2, 12):
        workspace = tmp_path / str(size) / "genmaster"
        root = _create_run(_create_project(tmp_path / str(size), rows=size))
        _execute(root, "0001", '{"value":"done"}')
        original = inspect._modern_attempt_summary
        details = []

        def attempt_detail(*args):
            details.append(args[2].attempt_id)
            return original(*args)

        before = RunStorage(root).events_file.read_bytes()
        with monkeypatch.context() as patch:
            builds = _count_builds(patch, root)
            patch.setattr(inspect, "_modern_attempt_summary", attempt_detail)
            view = resolution.show_resolution(workspace, "demo", root.name)
        assert view.required_jobs == size
        assert view.export_ready_jobs == 1
        assert view.pending_jobs == size - 1
        assert view.failed_jobs == view.skipped_jobs == 0
        assert view.partial and view.run_state == "incomplete"
        assert view.next_action == "resume"
        assert view.actions == ["export_partial", "exit"]
        assert [(c.category_id, c.job_ids) for c in view.categories] == [
            ("pending", [f"{i:04d}" for i in range(2, size + 1)])
        ]
        assert view.recipe_names == ["summary"]
        detail_counts.append(len(details))
        assert RunStorage(root).events_file.read_bytes() == before
        counts.append(len(builds))
    record_property("resolution_snapshot_builds", counts)
    assert counts == [1, 1], counts
    assert detail_counts == [0, 0], detail_counts


def test_resolution_reloads_after_accept_skip_and_resume(tmp_path):
    from genmaster.app.resolution import show_resolution, show_resolution_job
    from genmaster.runs.execute import select_run_attempt, skip_run_job

    root = _create_run(_create_project(tmp_path, rows=2))
    workspace = tmp_path / "genmaster"
    _execute(root, "0001", '{"value":"old"}')
    _execute(root, "0001", "not json", rerun_resolved=True)
    initial = show_resolution(workspace, "demo", root.name)
    assert initial.export_ready_jobs == 1
    assert initial.categories[1].job_ids == ["0001"]
    select_run_attempt(root, "0001", "attempt_001")
    accepted = show_resolution_job(workspace, "demo", root.name, "0001")
    assert accepted.selected_attempt == "attempt_001"
    assert accepted.attempts[0].is_selected
    skip_run_job(root, "0002", reason="Reviewed and omitted.")
    skipped = show_resolution(workspace, "demo", root.name)
    assert skipped.required_jobs == skipped.export_ready_jobs == 1
    assert skipped.skipped_jobs == 1 and skipped.pending_jobs == 0
    assert skipped.skipped_reasons == ["0002: Reviewed and omitted."]
    assert skipped.actions == ["export", "exit"]
    _execute(root, "0001", '{"value":"new"}', rerun_resolved=True)
    resumed = show_resolution_job(workspace, "demo", root.name, "0001")
    assert resumed.latest_attempt == resumed.selected_attempt == "attempt_003"
    assert len(resumed.attempts) == 3
    final = show_resolution(workspace, "demo", root.name)
    assert final.categories == [] and final.run_state == "complete"


def test_resolution_individual_and_list_reads_use_one_projection(tmp_path, monkeypatch):
    from genmaster.app import resolution
    from tests.runs.test_snapshot_reads import _count_builds

    root = _create_run(_create_project(tmp_path, rows=2))
    _execute(root, "0001", '{"value":"old"}')
    _execute(root, "0001", '{"value":"new"}', rerun_resolved=True)
    workspace = tmp_path / "genmaster"
    with monkeypatch.context() as patch:
        builds = _count_builds(patch, root)
        job = resolution.show_resolution_job(workspace, "demo", root.name, "0001")
    assert len(builds) == 1
    assert [a.attempt_id for a in job.attempts] == ["attempt_001", "attempt_002"]
    with monkeypatch.context() as patch:
        builds = _count_builds(patch, root)
        choices = resolution.list_resolution_runs(workspace, "demo")
    assert len(builds) == 1
    assert [(c.run_name, c.export_ready_jobs, c.pending_jobs) for c in choices] == [
        (root.name, 1, 1)
    ]


def test_run_inspection_summary_matches_full_job_without_attempt_detail(tmp_path, monkeypatch):
    from genmaster.errors import ProviderAmbiguousError
    from genmaster.runs import inspect

    root = _create_run(_create_project(tmp_path, rows=2))
    _execute(root, "0001", ProviderAmbiguousError("reply lost"))
    expected = inspect.load_job_inspection(root, "0001")
    expected = {k: v for k, v in expected.items() if k not in {
        "attempts", "source_row_data", "source_row_index", "latest_outcome"
    }}

    def discarded_detail(*args):
        raise AssertionError("Run inspection must not build full attempt detail")

    monkeypatch.setattr(inspect, "_modern_attempt_summary", discarded_detail)
    summary = inspect.load_run_inspection(root)
    assert summary["notable_jobs"][0] == expected
    assert expected["operational_error"] is not None



def test_resolution_unstructured_selection_uses_recorded_response(tmp_path):
    from genmaster.app.resolution import show_resolution, show_resolution_job
    from genmaster.errors import ProviderTransientError
    from tests.app._run_storage import append_attempt

    root = _create_run(_create_project(tmp_path, rows=2, structured=False))
    _execute(root, "0001", "Recorded answer")
    _execute(root, "0001", ProviderTransientError("later failed"), rerun_resolved=True)
    # Supported converted evidence can lack a response. It must not make an
    # alternate selection exportable merely because the recipe is unstructured.
    append_attempt(root, "0002", report={"ok": True}, origin="converted")
    _execute(root, "0002", ProviderTransientError("later failed"), rerun_resolved=True)
    view = show_resolution(tmp_path / "genmaster", "demo", root.name)
    assert [(c.category_id, c.job_ids) for c in view.categories] == [
        ("request_failures", ["0002"]), ("alternate_selections", ["0001"])
    ]
    for job_id, category in [("0001", "alternate_selections"), ("0002", "request_failures")]:
        job = show_resolution_job(tmp_path / "genmaster", "demo", root.name, job_id)
        assert job.category == category
        assert job.exportable == (job_id == "0001")
