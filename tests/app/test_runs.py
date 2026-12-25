from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Literal, cast

import pytest

from genmaster.app.recipes import RecipeDefinition


class _NoopConnector:
    api_format = "gemini"

    def generate(self, prepared):
        from genmaster.providers.models import ProviderResponse

        del prepared
        return ProviderResponse(text="ok")


def _patch_provider_connector(monkeypatch: pytest.MonkeyPatch) -> None:
    from genmaster.app import runs as app_runs

    monkeypatch.setattr(
        app_runs,
        "build_provider_connector",
        lambda generation, env_path: _NoopConnector(),
    )


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _create_project(
    tmp_path: Path,
    *,
    project_name: str = "demo",
    include_review_recipe: bool = False,
    include_sample_set: bool = False,
) -> Path:
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external" / project_name / "source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\nGamma,Third row\n",
    )
    system_prompt = _write_text(
        tmp_path / "external" / project_name / "system.txt",
        "Summarize each row.",
    )
    project_root = tmp_path / "genmaster" / "projects" / project_name
    create_project_with_recipe(
        project_root=project_root,
        project_name=project_name,
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )

    if include_review_recipe:
        review_prompt = _write_text(
            tmp_path / "external" / project_name / "review.txt",
            "Review {title}: {body}",
        )
        review_schema = _write_text(
            tmp_path / "external" / project_name / "schema.json",
            '{"type":"object","properties":{"review":{"type":"string"}},"required":["review"]}',
        )
        create_or_update_recipe(
            project_root,
            RecipeUpsertRequest(
                api_key_env="GEMINI_API_KEY",
                recipe_name="review",
                prompt_mode="customized",
                prompt_paths=[review_prompt],
                selected_fields=["title", "body"],
                structured_output=True,
                schema_path=review_schema,
            ),
        )

    if include_sample_set:
        create_sample_set(
            SampleSetCreateRequest(
                project_root=project_root,
                sample_set_name="smoke-2",
                row_count=2,
                seed=42,
            )
        )

    return project_root


def _create_run(
    project_root: Path,
    *,
    run_name: str,
    run_type: Literal["production", "sample"],
) -> Path:
    from genmaster.runs.service import RunCreateRequest, create_run

    return create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type=run_type,
            run_name=run_name,
            sample_set_name="smoke-2" if run_type == "sample" else None,
        )
    )


def _set_job_state(run_root: Path, job_id: str, status: str) -> None:
    from tests.app._run_storage import append_attempt

    if status == "failed_request":
        append_attempt(
            run_root,
            job_id,
            report={
                "ok": False,
                "stage": "request",
                "retryable": True,
                "error": "Test request failure.",
            },
        )
    elif status == "dispatch_unknown":
        append_attempt(run_root, job_id, dispatched=True)
    else:
        raise ValueError(f"Unsupported test job state: {status}")


def test_plan_run_start_resolves_explicit_recipe_and_counts_rows(
    tmp_path: Path,
) -> None:
    from genmaster.app.runs import StartRunRequest, plan_run_start

    project_root = _create_project(tmp_path, include_review_recipe=True)

    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="review"
        )
    )

    assert plan.project_root == project_root
    assert plan.project_name == "demo"
    assert plan.source_file == "source.csv"
    assert plan.recipe_name == "review"
    assert plan.run_name.startswith("review-production-")
    assert plan.row_count == 3
    assert plan.structured_output is True
    assert plan.artifact_destination == project_root / "runs"
    assert plan.resolution_message == "Using requested recipe 'review'."


def test_plan_run_start_uses_project_default_recipe(tmp_path: Path) -> None:
    from genmaster.app.runs import StartRunRequest, plan_run_start
    from genmaster.project.service import update_project_settings

    project_root = _create_project(tmp_path, include_review_recipe=True)
    update_project_settings(project_root, default_recipe="summary")

    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name=None
        )
    )

    assert plan.recipe_name == "summary"
    assert plan.resolution_message == "Using project default recipe 'summary'."


def test_plan_run_start_merges_blank_rows_into_named_default_breakdown(
    tmp_path: Path,
) -> None:
    from genmaster.app.runs import RecipeRowBreakdown, StartRunRequest, plan_run_start
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe

    project_root = _create_project(tmp_path)
    detailed_prompt = _write_text(tmp_path / "external/demo/detailed.txt", "Detail {title}.")
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="detailed",
            prompt_mode="customized",
            prompt_paths=[detailed_prompt],
            selected_fields=["title"],
            structured_output=False,
        ),
    )
    rows = (
        [f"Summary {index},Body {index},summary\n" for index in range(350)]
        + [f"Blank {index},Body {index},\n" for index in range(70)]
        + [f"Detailed {index},Body {index},detailed\n" for index in range(80)]
    )
    (project_root / "inputs" / "source.csv").write_text(
        "title,body,recipe\n" + "".join(rows),
        encoding="utf-8",
    )
    project_file = project_root / "project.yaml"
    payload = read_yaml_file(project_file)
    payload["project"]["recipe_field"] = "recipe"
    payload["project"]["default_recipe"] = "summary"
    atomic_write_yaml(project_file, payload)

    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )

    assert plan.recipe_field == "recipe"
    assert plan.row_count == 500
    assert plan.recipe_breakdown == [
        RecipeRowBreakdown(
            recipe_name="summary",
            total_rows=420,
            named_rows=350,
            is_known=True,
        ),
        RecipeRowBreakdown(
            recipe_name="detailed",
            total_rows=80,
            named_rows=80,
            is_known=True,
        ),
    ]


def test_label_run_normalizes_optional_label(tmp_path: Path) -> None:
    from genmaster.app.runs import LabelRunRequest, label_run

    project_root = _create_project(tmp_path)
    run_root = _create_run(project_root, run_name="summary-production-label", run_type="production")
    workspace = project_root.parent.parent
    labeled = label_run(LabelRunRequest(workspace, "demo", run_root.name, "  March review batch  "))
    blank = label_run(LabelRunRequest(workspace, "demo", run_root.name, "   "))

    assert labeled.label == "March review batch"
    assert blank.label is None


def test_plan_run_start_records_bounded_invocation_count(tmp_path: Path) -> None:
    from genmaster.app.runs import StartRunRequest, plan_run_start

    _create_project(tmp_path)

    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster",
            project_name="demo",
            recipe_name="summary",
            limit=2,
        )
    )

    assert plan.row_count == 3
    assert plan.job_limit == 2
    assert plan.invocation_job_count == 2


def test_execute_project_run_creates_full_run_but_only_executes_bounded_prefix(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.runs import StartRunRequest, execute_project_run, plan_run_start
    from tests.app._run_storage import snapshot

    _create_project(tmp_path)
    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster",
            project_name="demo",
            recipe_name="summary",
            limit=2,
        )
    )

    monkeypatch.setattr(app_runs, "verify_generation_preflight", lambda **kwargs: None)
    _patch_provider_connector(monkeypatch)

    run_root = execute_project_run(plan)
    run_state = snapshot(run_root)

    assert run_state.run.selected_row_indices == [0, 1, 2]
    assert [job.job_id for job in run_state.jobs] == ["0001", "0002", "0003"]
    jobs = run_state.jobs
    assert [job.status for job in jobs] == ["completed", "completed", "pending"]
    assert [job.latest_attempt for job in jobs] == ["attempt_001", "attempt_001", None]


def test_execute_project_run_without_limit_still_executes_every_job(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.runs import StartRunRequest, execute_project_run, plan_run_start
    from genmaster.runs.state import load_job_manifests
    from genmaster.runs.storage import RunPaths

    _create_project(tmp_path)
    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )

    monkeypatch.setattr(app_runs, "verify_generation_preflight", lambda **kwargs: None)
    _patch_provider_connector(monkeypatch)

    run_root = execute_project_run(plan)

    assert plan.job_limit is None
    assert plan.invocation_job_count == plan.row_count
    assert all(job.status == "completed" for job in load_job_manifests(RunPaths.for_root(run_root)))


def test_plan_sample_run_builds_recipe_map_and_compare_destination(
    tmp_path: Path,
) -> None:
    from genmaster.app.samples import SampleRunRequest, plan_sample_run

    project_root = _create_project(
        tmp_path,
        include_review_recipe=True,
        include_sample_set=True,
    )

    plan = plan_sample_run(
        SampleRunRequest(
            tmp_path / "genmaster", "demo", "smoke-2", ["summary", "review"]
        )
    )

    assert plan.project_root == project_root
    assert plan.sample_set_name == "smoke-2"
    assert plan.recipe_names == ["summary", "review"]
    assert plan.selected_row_count == 2
    assert plan.total_jobs == 4
    assert plan.structured_outputs == {"summary": False, "review": True}
    assert plan.compare_destination == project_root / "compare"
    assert plan.run_artifacts_destination == project_root / "runs"
    assert plan.sample_set_message == "Using requested sample set 'smoke-2'."


def test_plan_sample_run_includes_planned_run_names_for_each_recipe(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app.samples import SampleRunRequest, plan_sample_run

    monkeypatch.setattr(
        "genmaster.app.samples.utc_now",
        lambda: "2026-04-21T10:15:00.123456Z",
    )
    project_root = _create_project(
        tmp_path,
        include_review_recipe=True,
        include_sample_set=True,
    )

    plan = plan_sample_run(
        SampleRunRequest(
            tmp_path / "genmaster", "demo", "smoke-2", ["summary", "review"]
        )
    )

    assert plan.project_root == project_root
    assert plan.planned_run_names == {
        "summary": "summary-sample-20260421-101500-123456",
        "review": "review-sample-20260421-101500-123456",
    }


def test_execute_sample_run_uses_planned_run_names(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app import samples as app_samples
    from genmaster.app.samples import SampleRunRequest, execute_sample_run, plan_sample_run

    monkeypatch.setattr(
        app_samples,
        "utc_now",
        lambda: "2026-04-21T10:15:00.123456Z",
    )
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    project_root = _create_project(
        tmp_path,
        include_review_recipe=True,
        include_sample_set=True,
    )
    plan = plan_sample_run(
        SampleRunRequest(
            tmp_path / "genmaster", "demo", "smoke-2", ["summary", "review"]
        )
    )

    monkeypatch.setattr(app_samples, "utc_now", lambda: "2026-04-21T10:15:01.123456Z")
    monkeypatch.setattr(app_runs, "configure_logging", lambda run_root: None)
    monkeypatch.setattr(app_samples, "execute_run", lambda run_root, connector: None)

    result = execute_sample_run(plan)
    created_runs = [run.run_path for run in result.runs]
    compare_root = result.comparison_root

    assert [run_root.name for run_root in created_runs] == [
        "summary-sample-20260421-101500-123456",
        "review-sample-20260421-101500-123456",
    ]
    assert compare_root is not None
    assert project_root.exists()


def test_plan_sample_run_rejects_duplicate_recipe_names(tmp_path: Path) -> None:
    from genmaster.app.errors import AppError
    from genmaster.app.samples import SampleRunRequest, plan_sample_run

    _create_project(
        tmp_path,
        include_review_recipe=True,
        include_sample_set=True,
    )

    with pytest.raises(AppError, match="Duplicate sample recipes"):
        plan_sample_run(
            SampleRunRequest(
                tmp_path / "genmaster", "demo", "smoke-2", ["summary", "summary"]
            )
        )


def test_execute_project_run_preflights_before_creating_run(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.runs import StartRunRequest, execute_project_run, plan_run_start

    project_root = _create_project(tmp_path)
    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )

    def fail_preflight(**kwargs) -> None:
        del kwargs
        raise ValueError("preflight failed")

    monkeypatch.setattr(app_runs, "verify_generation_preflight", fail_preflight)

    with pytest.raises(ValueError, match="preflight failed"):
        execute_project_run(plan)

    assert not (project_root / "runs" / plan.run_name).exists()


def test_project_env_key_wins_over_shell_for_run_resolution(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """A stored project key takes precedence over the shell environment."""

    from genmaster.providers.registry import build_provider_connector

    project_root = _create_project(tmp_path)
    (project_root / ".env").write_text("GEMINI_API_KEY=project-key-3x9f\n", encoding="utf-8")
    monkeypatch.setenv("GEMINI_API_KEY", "shell-key-zzzz")

    from genmaster.project.service import load_recipe_config

    generation = load_recipe_config(project_root, "summary").generation
    connector = build_provider_connector(generation, env_path=project_root / ".env")

    assert connector.api_key == "project-key-3x9f"  # type: ignore[attr-defined]


def test_execute_project_run_persists_plan_label(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from dataclasses import replace

    from genmaster.app import runs as app_runs
    from genmaster.app.runs import StartRunRequest, execute_project_run, plan_run_start
    from tests.app._run_storage import snapshot

    _create_project(tmp_path)
    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )

    monkeypatch.setattr(app_runs, "configure_logging", lambda run_root: None)
    monkeypatch.setattr(app_runs, "verify_generation_preflight", lambda **kwargs: None)
    monkeypatch.setattr(app_runs, "execute_run", lambda run_root, connector: None)
    _patch_provider_connector(monkeypatch)

    run_root = execute_project_run(replace(plan, label="March review batch"))

    assert snapshot(run_root).run.label == "March review batch"


def test_resolve_production_run_root_by_unique_label(tmp_path: Path) -> None:
    from genmaster.app.runs import resolve_production_run_root_by_selector
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(tmp_path)
    create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260511-121125",
            sample_set_name=None,
            label="final concise recipe",
        )
    )

    run_root, message = resolve_production_run_root_by_selector(
        project_root,
        run_selector="final concise recipe",
    )

    assert run_root.name == "summary-production-20260511-121125"
    assert "Using production run label" in message


def test_update_run_label_serializes_with_run_mutations(
    tmp_path: Path,
    monkeypatch,
) -> None:
    """Labeling appends a run event, so it must hold the run lock."""

    from genmaster.app.runs import update_run_label
    from genmaster.runs import locking
    from genmaster.runs.service import RunCreateRequest, create_run

    monkeypatch.setattr(locking, "DEFAULT_LOCK_TIMEOUT_SECONDS", 0.05)
    project_root = _create_project(tmp_path)
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260511-121130",
            sample_set_name=None,
        )
    )

    with locking.run_mutation_lock(run_root):
        with pytest.raises(locking.LocalMutationLockError):
            update_run_label(
                project_root,
                run_selector=run_root.name,
                label="March review",
            )


def test_resolve_production_run_root_rejects_ambiguous_label(tmp_path: Path) -> None:
    from genmaster.app.runs import resolve_production_run_root_by_selector
    from genmaster.errors import AmbiguousRunError
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(tmp_path)
    create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="run-a",
            sample_set_name=None,
            label="candidate",
        )
    )
    create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="run-b",
            sample_set_name=None,
            label="candidate",
        )
    )

    with pytest.raises(AmbiguousRunError) as error:
        resolve_production_run_root_by_selector(project_root, run_selector="candidate")

    assert error.value.run_names == ["run-a", "run-b"]


def test_execute_project_run_missing_api_key_names_project_env_and_creates_no_run(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app.runs import StartRunRequest, execute_project_run, plan_run_start
    from genmaster.errors import MissingApiKeyError

    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    project_root = _create_project(tmp_path)
    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )

    with pytest.raises(MissingApiKeyError) as exc_info:
        execute_project_run(plan)

    assert exc_info.value.env_path == project_root / ".env"
    assert not (project_root / "runs" / plan.run_name).exists()


def test_execute_project_run_forwards_progress_callback(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.runs import StartRunRequest, execute_project_run, plan_run_start
    from genmaster.runs.execute import RunProgressEvent

    _create_project(tmp_path)
    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )
    events: list[RunProgressEvent] = []

    monkeypatch.setattr(app_runs, "configure_logging", lambda run_root: None)
    monkeypatch.setattr(app_runs, "verify_generation_preflight", lambda **kwargs: None)
    _patch_provider_connector(monkeypatch)
    run_root = execute_project_run(
        plan,
        progress_callback=events.append,
    )

    assert run_root.name == plan.run_name
    assert sorted(
        (event.kind, event.job_id)
        for event in events
        if event.kind == "job_started"
    ) == [
        ("job_started", "0001"),
        ("job_started", "0002"),
        ("job_started", "0003"),
    ]
    assert sorted(
        (event.kind, event.job_id)
        for event in events
        if event.kind == "job_completed"
    ) == [
        ("job_completed", "0001"),
        ("job_completed", "0002"),
        ("job_completed", "0003"),
    ]
    assert events[-1].completed_jobs == 3
    assert events[-1].total_jobs == 3


def test_execute_sample_run_preflights_before_creating_run(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app import samples as app_samples
    from genmaster.app.samples import SampleRunRequest, execute_sample_run, plan_sample_run

    project_root = _create_project(tmp_path, include_sample_set=True)
    plan = plan_sample_run(
        SampleRunRequest(tmp_path / "genmaster", "demo", "smoke-2", ["summary"])
    )

    def fail_preflight(**kwargs) -> None:
        del kwargs
        raise ValueError("preflight failed")

    monkeypatch.setattr(app_samples, "verify_generation_preflight", fail_preflight)

    with pytest.raises(ValueError, match="preflight failed"):
        execute_sample_run(plan)

    assert list((project_root / "runs").iterdir()) == []


def test_execute_sample_run_aggregates_progress_across_recipes(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app import samples as app_samples
    from genmaster.app.runs import ExecutionProgressEvent
    from genmaster.app.samples import SampleRunRequest, execute_sample_run, plan_sample_run
    from genmaster.runs.execute import RunProgressEvent

    _create_project(
        tmp_path,
        include_review_recipe=True,
        include_sample_set=True,
    )
    plan = plan_sample_run(
        SampleRunRequest(
            tmp_path / "genmaster", "demo", "smoke-2", ["summary", "review"]
        )
    )
    events: list[ExecutionProgressEvent] = []

    monkeypatch.setattr(app_samples, "verify_generation_preflight", lambda **kwargs: None)
    monkeypatch.setattr(app_runs, "configure_logging", lambda run_root: None)
    _patch_provider_connector(monkeypatch)

    def fake_execute_run(run_root, connector, progress_callback=None) -> None:
        del connector
        if progress_callback is None:
            return
        run_name = run_root.name
        for kind, completed_jobs, job_id in (
            ("job_started", 0, "0001"),
            ("job_completed", 1, "0001"),
            ("job_started", 1, "0002"),
            ("job_completed", 2, "0002"),
        ):
            progress_callback(
                RunProgressEvent(
                    kind=kind,
                    run_root=run_root,
                    run_name=run_name,
                    total_jobs=2,
                    completed_jobs=completed_jobs,
                    job_id=job_id,
                )
            )

    monkeypatch.setattr(app_samples, "execute_run", fake_execute_run)

    execute_sample_run(
        plan,
        progress_callback=events.append,
    )

    assert [event.total_jobs for event in events if event.kind == "job_completed"] == [4, 4, 4, 4]
    assert [event.completed_jobs for event in events if event.kind == "job_completed"] == [
        1,
        2,
        3,
        4,
    ]


def test_production_run_resolution_and_listing_filter_sample_runs(
    tmp_path: Path,
) -> None:
    from genmaster.app.runs import (
        list_production_run_roots,
        resolve_production_run_root,
    )

    project_root = _create_project(tmp_path, include_sample_set=True)
    production_run = _create_run(
        project_root,
        run_name="summary-production-20260414-010000",
        run_type="production",
    )
    _create_run(
        project_root,
        run_name="summary-sample-20260414-010000",
        run_type="sample",
    )

    assert list_production_run_roots(project_root) == [production_run]
    assert resolve_production_run_root(project_root, requested_run_name=None) == (
        production_run,
        "Using the only production run 'summary-production-20260414-010000'.",
    )
    assert resolve_production_run_root(
        project_root,
        requested_run_name="summary-production-20260414-010000",
    ) == (
        production_run,
        "Using requested production run 'summary-production-20260414-010000'.",
    )
    with pytest.raises(ValueError, match="Only run status and run inspect read sample runs"):
        resolve_production_run_root(
            project_root,
            requested_run_name="summary-sample-20260414-010000",
        )

    _create_run(
        project_root,
        run_name="summary-production-20260414-020000",
        run_type="production",
    )

    with pytest.raises(ValueError, match="Multiple production runs"):
        resolve_production_run_root(project_root, requested_run_name=None)


def test_plan_resume_run_jobs_returns_resolution_message_and_target_jobs(
    tmp_path: Path,
) -> None:
    from genmaster.app.runs import plan_resume_run_jobs

    project_root = _create_project(tmp_path)
    run_root = _create_run(
        project_root,
        run_name="summary-production-20260414-030000",
        run_type="production",
    )
    _set_job_state(run_root, "0002", "failed_request")

    plan = plan_resume_run_jobs(
        project_root,
        run_name=run_root.name,
        job_ids=None,
        scope="unfinished",
        limit=2,
    )

    assert plan.run_root == run_root
    assert plan.run_name == run_root.name
    assert plan.recipe_name == "summary"
    assert plan.resolution_message == f"Using requested production run '{run_root.name}'."
    assert plan.scope == "unfinished"
    assert plan.limit == 2
    assert plan.target_job_ids == ["0001", "0002"]


def test_execute_resume_executes_only_the_approved_plan_targets(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.runs import ResumeRunRequest, execute_resume, plan_resume

    project_root = _create_project(tmp_path)
    run_root = _create_run(
        project_root,
        run_name="summary-production-20260414-031000",
        run_type="production",
    )
    plan = plan_resume(
        ResumeRunRequest(
            workspace_root=project_root.parent.parent,
            project_name=project_root.name,
            run_selector=run_root.name,
            job_ids=None,
            scope="unfinished",
            limit=2,
        )
    )
    captured: dict[str, object] = {}

    monkeypatch.setattr(app_runs, "verify_generation_preflight", lambda **kwargs: None)
    monkeypatch.setattr(app_runs, "_prepare_run_execution", lambda run_root, env_path: object())

    def fake_resume_planned_run(
        run_root,
        prepare_execution,
        *,
        job_ids,
        scope,
        limit,

        rerun_resolved=False,
        progress_callback=None,
    ):
        del prepare_execution, progress_callback
        captured["run_root"] = run_root
        captured["job_ids"] = list(job_ids)
        captured["scope"] = scope
        captured["limit"] = limit
        return app_runs.ResumeExecution(list(job_ids))

    monkeypatch.setattr(app_runs, "_resume_planned_run", fake_resume_planned_run)

    assert execute_resume(plan).processed_job_ids == plan.target_job_ids
    assert captured == {
        "run_root": run_root,
        "job_ids": ["0001", "0002"],
        "scope": "unfinished",
        "limit": 2,
    }


def test_plan_resume_includes_explicit_uncertain_failure_and_discloses_risk(tmp_path: Path) -> None:
    from genmaster.app.runs import plan_resume_run_jobs
    project_root = _create_project(tmp_path)
    root = _create_run(project_root, run_name="uncertain", run_type="production")
    _set_job_state(root, "0002", "dispatch_unknown")
    plan = plan_resume_run_jobs(project_root, run_name=root.name, job_ids=["0001", "0002"])
    assert plan.target_job_ids == ["0001", "0002"]
    assert plan.possibly_billed_count == 1
    assert plan.failure_reason_counts == {"other": 1}


def test_plan_resume_deduplicates_selected_rows_before_billing_count(tmp_path: Path) -> None:
    from genmaster.app.runs import plan_resume_run_jobs
    project_root = _create_project(tmp_path)
    root = _create_run(project_root, run_name="deduplicated", run_type="production")
    _set_job_state(root, "0002", "dispatch_unknown")
    plan = plan_resume_run_jobs(project_root, run_name=root.name, job_ids=["0002", "0002"])
    assert plan.target_job_ids == ["0002"]
    assert plan.possibly_billed_count == 1


def test_plan_resume_default_selects_pending_and_uncertain_failed_rows(tmp_path: Path) -> None:
    from genmaster.app.runs import plan_resume_run_jobs
    project_root = _create_project(tmp_path)
    root = _create_run(project_root, run_name="all-unfinished", run_type="production")
    _set_job_state(root, "0002", "dispatch_unknown")
    plan = plan_resume_run_jobs(project_root, run_name=root.name, job_ids=None)
    assert plan.target_job_ids == ["0001", "0002", "0003"]
    assert plan.possibly_billed_count == 1


def test_plan_resume_billing_count_follows_selected_limit(tmp_path: Path) -> None:
    from genmaster.app.runs import plan_resume_run_jobs
    project_root = _create_project(tmp_path)
    root = _create_run(project_root, run_name="limited", run_type="production")
    _set_job_state(root, "0002", "dispatch_unknown")
    plan = plan_resume_run_jobs(project_root, run_name=root.name, job_ids=None, limit=1)
    assert plan.target_job_ids == ["0001"]
    assert plan.possibly_billed_count == 0
    assert plan.failure_reason_counts == {}


def test_plan_resume_sees_crash_projection_without_writing_recovery(tmp_path: Path) -> None:
    from genmaster.app.runs import plan_resume_run_jobs
    from genmaster.runs.storage import RunStorage
    from tests.app._run_storage import append_attempt
    project_root = _create_project(tmp_path)
    root = _create_run(project_root, run_name="crashed", run_type="production")
    append_attempt(root, "0002", dispatched=True)
    before = RunStorage(root).events_file.read_bytes()
    plan = plan_resume_run_jobs(project_root, run_name=root.name, job_ids=["0002"])
    assert plan.target_job_ids == ["0002"]
    assert plan.possibly_billed_count == 1
    assert RunStorage(root).events_file.read_bytes() == before


def test_execute_resume_refuses_a_changed_risk_snapshot_after_planning(
    tmp_path: Path,
    monkeypatch,
) -> None:
    # Plan approved 0002's re-spend while 0001 was pending. If 0001 has flipped
    # to dispatch_unknown by execution time, the exact authorized set recorded
    # in the plan — not a run-wide boolean — keeps it undispatched.
    from genmaster.app import runs as app_runs
    from genmaster.app.runs import ResumeRunRequest, execute_resume, plan_resume
    from genmaster.providers.models import ProviderResponse
    from genmaster.runs.state import load_job_manifest
    from genmaster.runs.storage import RunPaths
    from tests.app._run_storage import append_attempt

    project_root = _create_project(tmp_path)
    run_root = _create_run(
        project_root,
        run_name="summary-production-20260414-034000",
        run_type="production",
    )
    _set_job_state(run_root, "0002", "dispatch_unknown")
    plan = plan_resume(
        ResumeRunRequest(
            workspace_root=project_root.parent.parent,
            project_name=project_root.name,
            run_selector=run_root.name,
            job_ids=["0001", "0002"],
        )
    )
    assert plan.target_job_ids == ["0001", "0002"]
    assert plan.possibly_billed_count == 1

    # Drift: 0001 crashes into dispatch_unknown after the plan was approved.
    append_attempt(run_root, "0001", dispatched=True)

    class _Connector:
        api_format = "gemini"

        def __init__(self) -> None:
            self.requests: list[str] = []

        def generate(self, prepared):
            self.requests.append(prepared.request.request_text)
            return ProviderResponse(text="recovered")

    connector = _Connector()
    monkeypatch.setattr(app_runs, "verify_generation_preflight", lambda **kwargs: None)
    monkeypatch.setattr(
        app_runs, "_prepare_run_execution", lambda run_root, env_path: lambda name: connector
    )

    with pytest.raises(ValueError, match="preview again"):
        execute_resume(plan)
    assert connector.requests == []
    paths = RunPaths.for_root(run_root)
    assert load_job_manifest(paths, "0001").status == "failed_request"
    assert load_job_manifest(paths, "0002").status == "failed_request"


def test_production_run_resolution_raises_typed_no_run_error(
    tmp_path: Path,
) -> None:
    from genmaster.errors import NoProductionRunsError
    from genmaster.runs.service import resolve_production_run_root

    project_root = _create_project(tmp_path / "empty-project")

    with pytest.raises(
        NoProductionRunsError,
        match=r"No production runs exist yet\.",
    ):
        resolve_production_run_root(project_root, requested_run_name=None)


def test_production_run_resolution_raises_typed_unknown_run_error(
    tmp_path: Path,
) -> None:
    from genmaster.errors import UnknownRunError
    from genmaster.runs.service import resolve_production_run_root

    project_root = _create_project(
        tmp_path / "demo-project",
        project_name="demo-project",
    )
    _create_run(
        project_root,
        run_name="summary-production-20260414-010000",
        run_type="production",
    )

    with pytest.raises(
        UnknownRunError,
        match=r"Run 'missing-production' does not exist in project 'demo-project'\.",
    ):
        resolve_production_run_root(project_root, requested_run_name="missing-production")


def test_production_run_resolution_raises_typed_run_type_mismatch_error(
    tmp_path: Path,
) -> None:
    from genmaster.errors import RunTypeMismatchError
    from genmaster.runs.service import resolve_production_run_root

    project_root = _create_project(tmp_path / "demo-project", include_sample_set=True)
    sample_run = _create_run(
        project_root,
        run_name="summary-sample-20260414-010000",
        run_type="sample",
    )

    with pytest.raises(
        RunTypeMismatchError,
        match=(
            r"Run 'summary-sample-20260414-010000' is a sample run\. "
            r"Only run status and run inspect read sample runs"
        ),
    ):
        resolve_production_run_root(project_root, requested_run_name=sample_run.name)


def test_production_run_resolution_raises_typed_ambiguous_run_error_with_run_names(
    tmp_path: Path,
) -> None:
    from genmaster.errors import AmbiguousRunError
    from genmaster.runs.service import resolve_production_run_root

    project_root = _create_project(tmp_path / "multi-project")
    _create_run(
        project_root,
        run_name="summary-production-20260414-020000",
        run_type="production",
    )
    _create_run(
        project_root,
        run_name="summary-production-20260414-010000",
        run_type="production",
    )

    with pytest.raises(AmbiguousRunError) as exc_info:
        resolve_production_run_root(project_root, requested_run_name=None)

    assert exc_info.value.run_names == [
        "summary-production-20260414-010000",
        "summary-production-20260414-020000",
    ]
    assert "summary-production-20260414-010000" in str(exc_info.value)
    assert "summary-production-20260414-020000" in str(exc_info.value)


def test_show_run_status_returns_typed_manifest_and_export_readiness(
    tmp_path: Path,
) -> None:
    from genmaster.app.runs import ExportReadiness, RunRequest, RunSummary, show_run_status
    from genmaster.runs.execute import execute_run
    from genmaster.runs.storage import read_run_record

    project_root = _create_project(tmp_path)
    run_root = _create_run(
        project_root,
        run_name="summary-production-20260414-040000",
        run_type="production",
    )
    execute_run(run_root, _NoopConnector())

    status = show_run_status(
        RunRequest(project_root.parent.parent, project_root.name, run_root.name)
    )

    assert isinstance(status.summary, RunSummary)
    assert status.summary.run_name == run_root.name
    assert status.summary.run_type == "production"
    assert status.summary.recipe_name == "summary"
    assert read_run_record(run_root)["source_file"] == "source.csv"
    assert read_run_record(run_root)["sample_set_name"] is None
    assert status.summary.job_counts == {"completed": 3}
    assert isinstance(status.export_status, ExportReadiness)
    assert status.export_status.accepted_jobs == 3
    assert status.export_status.export_ready_jobs == 3
    assert status.export_status.partial is False
    assert status.summary.next_action == "export"


def test_inspect_run_reports_default_and_per_job_recipes(tmp_path: Path) -> None:
    from genmaster.app.runs import InspectRunRequest, RunInspectionView, inspect_run
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(tmp_path)
    review_prompt = _write_text(tmp_path / "external/demo/review.txt", "Review {title}.")
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="review",
            prompt_mode="customized",
            prompt_paths=[review_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    source_csv = project_root / "inputs" / "source.csv"
    source_csv.write_text(
        "title,body,recipe\nAlpha,First row,\nBeta,Second row,review\nGamma,Third row,\n",
        encoding="utf-8",
    )
    project_file = project_root / "project.yaml"
    payload = read_yaml_file(project_file)
    payload["project"]["recipe_field"] = "recipe"
    payload["project"]["default_recipe"] = "summary"
    atomic_write_yaml(project_file, payload)
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260414-040100",
            sample_set_name=None,
        )
    )
    execute_run(run_root, _NoopConnector())

    result = inspect_run(
        InspectRunRequest(project_root.parent.parent, project_root.name, run_root.name)
    )

    assert isinstance(result.inspection, RunInspectionView)
    assert result.inspection.recipe_name == "summary"
    assert [
        inspect_run(InspectRunRequest(
            project_root.parent.parent, project_root.name, run_root.name, job_id=job
        )).inspection.recipe_name
        for job in ("0001", "0002", "0003")
    ] == ["summary", "review", "summary"]


def test_show_run_status_derives_job_counts_from_run_snapshot(
    tmp_path: Path,
) -> None:
    import json

    from genmaster.app import runs as app_runs
    from tests.app._run_storage import snapshot

    project_root = _create_project(tmp_path)
    run_root = _create_run(
        project_root,
        run_name="summary-production-20260414-041000",
        run_type="production",
    )
    status = app_runs.show_run_status(
        app_runs.RunRequest(project_root.parent.parent, project_root.name, run_root.name)
    )
    persisted = json.loads((run_root / "run.json").read_text(encoding="utf-8"))
    assert "job_counts" not in persisted
    assert status.summary.job_counts == snapshot(run_root).run.job_counts == {"pending": 3}


def test_status_and_run_inspection_views_expose_provider_report_summary(
    tmp_path: Path,
) -> None:
    from genmaster.app.runs import (
        RunInspectionView,
        RunRequest,
        load_run_inspection_view,
        show_run_status,
    )
    from genmaster.providers.models import ProviderResponse
    from genmaster.runs.execute import execute_run

    class Connector:
        api_format = "gemini"

        def generate(self, prepared):
            del prepared
            return ProviderResponse(
                text="ok",
                provider_report={
                    "usage": {
                        "input_tokens": 2,
                        "output_tokens": 3,
                        "reasoning_tokens": 1,
                    }
                },
            )

    project_root = _create_project(tmp_path)
    run_root = _create_run(
        project_root,
        run_name="summary-production-provider-report",
        run_type="production",
    )
    execute_run(run_root, Connector())

    request = RunRequest(project_root.parent.parent, project_root.name, run_root.name)
    first = show_run_status(request)
    second = show_run_status(request)
    inspection, _ = load_run_inspection_view(
        project_root,
        run_name=run_root.name,
        job_id=None,
    )

    expected = {
        "attempt_count": 3,
        "reported_attempt_count": 3,
        "missing_attempt_count": 0,
        "usage_totals": {
            "input_tokens": {
                "total": 6,
                "reported_attempt_count": 3,
                "missing_attempt_count": 0,
            },
            "output_tokens": {
                "total": 9,
                "reported_attempt_count": 3,
                "missing_attempt_count": 0,
            },
            "reasoning_tokens": {
                "total": 3,
                "reported_attempt_count": 3,
                "missing_attempt_count": 0,
            },
        },
        "mismatching_row_count": 0,
    }
    assert first.summary.provider_report_summary == expected
    assert second.summary.provider_report_summary == expected
    assert isinstance(inspection, RunInspectionView)
    assert inspection.provider_report_summary == expected


def test_load_run_inspection_view_returns_typed_run_and_job_views(
    tmp_path: Path,
) -> None:
    from genmaster.app.runs import JobInspectionView, RunInspectionView, load_run_inspection_view
    from genmaster.runs.execute import execute_run

    project_root = _create_project(tmp_path)
    run_root = _create_run(
        project_root,
        run_name="summary-production-20260414-050000",
        run_type="production",
    )
    execute_run(run_root, _NoopConnector())

    run_view, run_resolution_message = load_run_inspection_view(
        project_root,
        run_name=run_root.name,
        job_id=None,
    )
    job_view, job_resolution_message = load_run_inspection_view(
        project_root,
        run_name=run_root.name,
        job_id="0001",
    )

    assert isinstance(run_view, RunInspectionView)
    assert run_view.run_name == run_root.name
    assert run_view.job_counts == {"completed": 3}
    assert run_view.export_ready_jobs == 3
    assert run_resolution_message == f"Using requested production run '{run_root.name}'."
    assert isinstance(job_view, JobInspectionView)
    assert job_view.job_id == "0001"
    assert job_view.attempts[0].attempt_id == "attempt_001"
    assert job_view.attempts[0].attempt_path.name == "events.jsonl"
    assert job_view.attempts[0].provider_report is None
    assert job_view.attempts[0].provider_mismatches == []
    assert job_resolution_message == f"Using requested production run '{run_root.name}'."


def test_load_run_inspection_view_rejects_malformed_notable_jobs(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app import runs as app_runs

    project_root = _create_project(tmp_path)
    run_root = _create_run(
        project_root,
        run_name="summary-production-20260414-051000",
        run_type="production",
    )

    def malformed_run_inspection(run_root_arg: Path) -> dict[str, object]:
        del run_root_arg
        return {
            "run_name": run_root.name,
            "run_type": "production",
            "recipe_name": "summary",
            "source_file": "source.csv",
            "sample_set_name": None,
            "log_path": run_root / "run.log",
            "job_counts": {},
            "accepted_jobs": 0,
            "required_jobs": 3,
            "export_ready_jobs": 0,
            "partial": True,
            "pending_jobs": 3,
            "failed_jobs": 0,
            "skipped_jobs": 0,
            "notable_jobs": "not a list",
        }

    monkeypatch.setattr(app_runs, "load_run_inspection", malformed_run_inspection)

    with pytest.raises(TypeError, match="notable_jobs"):
        app_runs.load_run_inspection_view(project_root, run_name=run_root.name, job_id=None)


def test_load_run_inspection_view_rejects_malformed_job_detail(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app import runs as app_runs

    project_root = _create_project(tmp_path)
    run_root = _create_run(
        project_root,
        run_name="summary-production-20260414-052000",
        run_type="production",
    )

    def malformed_job_inspection(run_root_arg: Path, job_id: str) -> dict[str, object]:
        del run_root_arg, job_id
        return {
            "job_id": "0001",
            "source_row_index": 0,
            "status": "pending",
            "latest_attempt": None,
            "selected_attempt": None,
            "latest_outcome": None,
            "selected_outcome": None,
            "override_active": False,
            "override_reason": None,
            "last_error": None,
            "source_row_data": [],
            "attempts": "not a list",
        }

    monkeypatch.setattr(app_runs, "load_job_inspection", malformed_job_inspection)

    with pytest.raises(TypeError, match="source_row_data"):
        app_runs.load_run_inspection_view(project_root, run_name=run_root.name, job_id="0001")


def test_export_status_returns_typed_export_readiness(tmp_path: Path) -> None:
    from genmaster.app.runs import ExportReadiness, export_status
    from genmaster.runs.execute import execute_run, skip_run_job

    project_root = _create_project(tmp_path)
    run_root = _create_run(
        project_root,
        run_name="summary-production-20260414-060000",
        run_type="production",
    )
    execute_run(run_root, _NoopConnector())
    skip_run_job(run_root, "0003", reason="Out of scope")

    readiness = export_status(project_root, run_name=run_root.name)

    assert isinstance(readiness, ExportReadiness)
    assert readiness.total_jobs == 3
    assert readiness.required_jobs == 2
    assert readiness.accepted_jobs == 2
    assert readiness.export_ready_jobs == 2
    assert readiness.pending_jobs == 0
    assert readiness.failed_jobs == 0
    assert readiness.skipped_jobs == 1
    assert readiness.partial is False


def test_recommend_next_run_action_exports_when_run_is_ready() -> None:
    from genmaster.app.runs import ExportReadiness, recommend_next_run_action

    readiness = ExportReadiness(
        total_jobs=3,
        required_jobs=3,
        accepted_jobs=3,
        export_ready_jobs=3,
        partial=False,
        pending_jobs=0,
        failed_jobs=0,
        skipped_jobs=0,
    )

    assert recommend_next_run_action(readiness) == "export"


def test_recommend_next_run_action_resolves_when_run_is_not_ready() -> None:
    from genmaster.app.runs import ExportReadiness, recommend_next_run_action

    readiness = ExportReadiness(
        total_jobs=3,
        required_jobs=3,
        accepted_jobs=1,
        export_ready_jobs=1,
        partial=True,
        pending_jobs=1,
        failed_jobs=1,
        skipped_jobs=0,
        unresolved_failed_jobs=1,
    )

    assert recommend_next_run_action(readiness) == "resolve"


def test_summarize_project_attachments_returns_none_without_attachment_field(
    tmp_path: Path,
) -> None:
    from genmaster.app import runs as app_runs

    project_root = _create_project(tmp_path)
    out = app_runs.summarize_project_attachments(
        project_root=project_root,
        recipe_name="summary",
    )
    assert out is None


def _create_attachment_project(tmp_path: Path, *, project_name: str = "papers") -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_dir = tmp_path / "external" / "papers"
    for label in ("a.pdf", "b.pdf", "c.pdf"):
        _write_text(source_dir / label, f"%PDF-1.4 {label}")
    system_prompt = _write_text(
        tmp_path / "external" / "system.txt",
        "Analyze each file.",
    )
    project_root = tmp_path / "genmaster" / "projects" / project_name
    create_project_with_recipe(
        project_root=project_root,
        project_name=project_name,
        source_csv=source_dir,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="coding",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=[],
            structured_output=False,
        ),
    )
    return project_root


def test_summarize_project_attachments_counts_attachment_rows(
    tmp_path: Path,
) -> None:
    from genmaster.app import runs as app_runs

    project_root = _create_attachment_project(tmp_path)
    out = app_runs.summarize_project_attachments(
        project_root=project_root,
        recipe_name="coding",
    )
    assert out is not None
    assert out.total_count == 3
    assert out.first_filenames == ["a.pdf", "b.pdf", "c.pdf"]


def test_summarize_project_attachments_respects_sample_set_selection(
    tmp_path: Path,
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set

    project_root = _create_attachment_project(tmp_path)
    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="pick-2",
            row_count=2,
            seed=42,
        )
    )
    out = app_runs.summarize_project_attachments(
        project_root=project_root,
        recipe_name="coding",
        sample_set_name="pick-2",
    )
    assert out is not None
    assert out.total_count == 2
    assert len(out.first_filenames) == 2


class _FakeBatchConnector:
    """Scripted batch-capable connector for app-layer batch tests."""

    api_format = "gemini"

    def __init__(
        self,
        *,
        submit_error: Exception | None = None,
        get_script: Sequence[object] | None = None,
        list_script: list[object] | None = None,
        results_text: str | None = None,
    ) -> None:
        self.submit_error = submit_error
        self.get_script = list(get_script or [])
        self.list_script = list(list_script or [])
        self.results_text = results_text
        self.prepare_calls = 0
        self.create_calls = 0
        self.get_calls = 0
        self.list_calls = 0
        self.download_calls = 0
        self.cleanup_calls = 0

    def prepare_batch(self, requests, *, jsonl_path, record_upload):
        from genmaster.providers.models import BatchInputUpload, BatchPreparation

        self.prepare_calls += 1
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

        del preparation
        self.create_calls += 1
        self.display_name = display_name
        if self.submit_error is not None:
            raise self.submit_error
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
        from genmaster.providers.models import BatchStatus

        del provider_name
        self.get_calls += 1
        if not self.get_script:
            raise RuntimeError("No scripted get_batch response left.")
        scripted = self.get_script.pop(0)
        if isinstance(scripted, Exception):
            raise scripted
        assert isinstance(scripted, BatchStatus)
        from dataclasses import replace

        if scripted.display_name == "summary-production-20260401-010000":
            scripted = replace(scripted, display_name=self.display_name)
        return scripted

    def list_batches_by_display_name(self, display_name):
        from genmaster.providers.models import BatchStatus

        del display_name
        self.list_calls += 1
        if not self.list_script:
            raise RuntimeError("No scripted list response left.")
        scripted = self.list_script.pop(0)
        if isinstance(scripted, Exception):
            raise scripted
        from dataclasses import replace

        return tuple(
            replace(item, display_name=self.display_name)
            if item.display_name == "summary-production-20260401-010000" else item
            for item in cast(Sequence[BatchStatus], scripted)
        )

    def download_batch_results(self, status):
        del status
        self.download_calls += 1
        if self.results_text is None:
            raise RuntimeError("No scripted results configured.")
        return self.results_text.encode("utf-8")

    def parse_batch_result_line(self, line):
        import json

        from genmaster.providers.models import BatchLineResult, ProviderResponse

        record = json.loads(line)
        response = record.get("response")
        return BatchLineResult(
            key=record["key"],
            response=(ProviderResponse(text=response["text"]) if response is not None else None),
            error=record.get("error"),
        )

    def cleanup_batch_inputs(self, uploads):
        del uploads
        self.cleanup_calls += 1


def _batch_status(
    *,
    raw_state: str,
    state: str,
    display_name: str | None = "summary-production-20260401-010000",
    output_file_name: str | None = None,
):
    from genmaster.providers.models import BatchState, BatchStatus

    return BatchStatus(
        provider_name="batches/123",
        display_name=display_name,
        raw_state=raw_state,
        state=BatchState[state],
        output_file_name=output_file_name,
    )


def _create_batch_submitted_run(tmp_path: Path, connector: _FakeBatchConnector) -> Path:
    from genmaster.runs.batch import submit_batch_run

    project_root = _create_project(tmp_path)
    run_root = _create_run(
        project_root,
        run_name="summary-production-20260401-010000",
        run_type="production",
    )
    submit_batch_run(run_root, connector)
    return run_root


def test_wait_for_batch_run_returns_immediately_without_a_batch(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app.runs import wait_for_batch_run

    project_root = _create_project(tmp_path)
    run_root = _create_run(
        project_root,
        run_name="summary-production-20260401-010000",
        run_type="production",
    )
    connector = _FakeBatchConnector()
    _patch_batch_connector(monkeypatch, connector)

    result = wait_for_batch_run(run_root, env_path=None, sleep=lambda _: None)

    assert result.outcome == "no_batch"
    assert result.manifest is None
    assert connector.get_calls == 0
    assert connector.list_calls == 0


def test_wait_for_batch_run_collects_after_live_polls(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app.runs import wait_for_batch_run
    from tests.app._run_storage import snapshot

    connector = _FakeBatchConnector(
        get_script=[
            _batch_status(raw_state="JOB_STATE_RUNNING", state="NONTERMINAL"),
            _batch_status(
                raw_state="JOB_STATE_SUCCEEDED",
                state="SUCCEEDED",
                output_file_name="files/results",
            ),
        ],
        results_text=(
            '{"key":"0001","response":{"text":"Alpha"}}\n'
            '{"key":"0002","response":{"text":"Beta"}}\n'
            '{"key":"0003","response":{"text":"Gamma"}}\n'
        ),
    )
    run_root = _create_batch_submitted_run(tmp_path, connector)
    _patch_batch_connector(monkeypatch, connector)
    sleeps: list[float] = []
    events: list[str] = []

    result = wait_for_batch_run(
        run_root,
        env_path=None,
        sleep=sleeps.append,
        on_event=lambda event: events.append(event.manifest.state),
    )

    assert result.outcome == "collected"
    assert result.manifest is not None
    assert result.manifest.state == "collected"
    assert sleeps == [30.0]
    assert events[0] == "submitted"
    assert events[-1] == "collected"
    assert connector.get_calls == 2
    assert connector.download_calls == 1
    assert connector.create_calls == 1  # polling never resubmits
    assert snapshot(run_root).run.job_counts == {"completed": 3}


def test_wait_for_batch_run_backs_off_through_transient_failures(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app.runs import wait_for_batch_run
    from genmaster.errors import ProviderTransientError

    connector = _FakeBatchConnector(
        get_script=[
            ProviderTransientError("connection reset"),
            ProviderTransientError("connection reset"),
            _batch_status(
                raw_state="JOB_STATE_SUCCEEDED",
                state="SUCCEEDED",
                output_file_name="files/results",
            ),
        ],
        results_text=(
            '{"key":"0001","response":{"text":"Alpha"}}\n'
            '{"key":"0002","response":{"text":"Beta"}}\n'
            '{"key":"0003","response":{"text":"Gamma"}}\n'
        ),
    )
    run_root = _create_batch_submitted_run(tmp_path, connector)
    _patch_batch_connector(monkeypatch, connector)
    sleeps: list[float] = []
    notes: list[str | None] = []

    result = wait_for_batch_run(
        run_root,
        env_path=None,
        sleep=sleeps.append,
        on_event=lambda event: notes.append(event.note),
    )

    assert result.outcome == "collected"
    assert sleeps == [30.0, 60.0]
    assert any(note and "connection reset" in note for note in notes)


def test_wait_for_batch_run_stops_on_permanent_failure(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app.runs import wait_for_batch_run
    from genmaster.errors import ProviderPermanentError

    connector = _FakeBatchConnector(
        get_script=[ProviderPermanentError("API key rejected")],
    )
    run_root = _create_batch_submitted_run(tmp_path, connector)
    _patch_batch_connector(monkeypatch, connector)
    sleeps: list[float] = []

    result = wait_for_batch_run(run_root, env_path=None, sleep=sleeps.append)

    assert result.outcome == "permanent_failure"
    assert result.manifest is not None
    assert result.manifest.state == "submitted"
    assert "API key rejected" in (result.note or "")
    assert sleeps == []


def test_wait_for_batch_run_stops_on_terminal_provider_failure(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app.runs import wait_for_batch_run

    connector = _FakeBatchConnector(
        get_script=[
            _batch_status(raw_state="JOB_STATE_FAILED", state="FAILED"),
        ],
    )
    run_root = _create_batch_submitted_run(tmp_path, connector)
    _patch_batch_connector(monkeypatch, connector)

    result = wait_for_batch_run(run_root, env_path=None, sleep=lambda _: None)

    assert result.outcome == "terminal_failure"
    assert result.manifest is not None
    assert result.manifest.state == "failed"
    assert connector.download_calls == 0


def test_wait_for_batch_run_exits_on_multiple_display_name_matches(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app.runs import wait_for_batch_run
    from genmaster.errors import ProviderAmbiguousError

    connector = _FakeBatchConnector(
        submit_error=ProviderAmbiguousError("transport outcome is uncertain"),
        list_script=[
            [
                _batch_status(raw_state="JOB_STATE_RUNNING", state="NONTERMINAL"),
                _batch_status(raw_state="JOB_STATE_RUNNING", state="NONTERMINAL"),
            ],
        ],
    )
    project_root = _create_project(tmp_path)
    run_root = _create_run(
        project_root,
        run_name="summary-production-20260401-010000",
        run_type="production",
    )
    from genmaster.runs.batch import submit_batch_run

    submit_batch_run(run_root, connector)
    _patch_batch_connector(monkeypatch, connector)
    sleeps: list[float] = []

    result = wait_for_batch_run(run_root, env_path=None, sleep=sleeps.append)

    assert result.outcome == "unresolved"
    assert result.manifest is not None
    assert result.manifest.state == "submission_unknown"
    assert result.manifest.recovery_match_count == 2
    assert connector.create_calls == 1
    assert sleeps == []


def test_wait_for_batch_run_keeps_polling_on_zero_display_name_matches(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app.runs import wait_for_batch_run
    from genmaster.errors import ProviderAmbiguousError

    connector = _FakeBatchConnector(
        submit_error=ProviderAmbiguousError("transport outcome is uncertain"),
        list_script=[
            [],
            [_batch_status(raw_state="JOB_STATE_RUNNING", state="NONTERMINAL")],
        ],
        get_script=[
            _batch_status(
                raw_state="JOB_STATE_SUCCEEDED",
                state="SUCCEEDED",
                output_file_name="files/results",
            ),
        ],
        results_text=(
            '{"key":"0001","response":{"text":"Alpha"}}\n'
            '{"key":"0002","response":{"text":"Beta"}}\n'
            '{"key":"0003","response":{"text":"Gamma"}}\n'
        ),
    )
    project_root = _create_project(tmp_path)
    run_root = _create_run(
        project_root,
        run_name="summary-production-20260401-010000",
        run_type="production",
    )
    from genmaster.runs.batch import submit_batch_run

    submit_batch_run(run_root, connector)
    _patch_batch_connector(monkeypatch, connector)
    sleeps: list[float] = []

    result = wait_for_batch_run(run_root, env_path=None, sleep=sleeps.append)

    assert result.outcome == "collected"
    assert connector.create_calls == 1
    assert connector.list_calls == 2
    assert sleeps == [30.0]


def test_wait_for_batch_run_returns_unresolved_for_unsubmitted_preparation(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app.runs import wait_for_batch_run
    from tests.app._run_storage import append_batch_state

    connector = _FakeBatchConnector()
    run_root = _create_batch_submitted_run(tmp_path, connector)
    append_batch_state(
        run_root,
        state="prepared",
        provider_name=None,
        provider_state=None,
    )
    _patch_batch_connector(monkeypatch, connector)
    sleeps: list[float] = []

    result = wait_for_batch_run(run_root, env_path=None, sleep=sleeps.append)

    assert result.outcome == "unresolved"
    assert result.manifest is not None
    assert result.manifest.state == "prepared"
    assert connector.get_calls == 0
    assert connector.create_calls == 1  # the original submission only
    assert sleeps == []


def test_wait_for_batch_run_propagates_interruption_without_resubmitting(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app.runs import wait_for_batch_run
    from tests.app._run_storage import snapshot

    connector = _FakeBatchConnector(
        get_script=[
            _batch_status(raw_state="JOB_STATE_RUNNING", state="NONTERMINAL"),
        ],
    )
    run_root = _create_batch_submitted_run(tmp_path, connector)
    _patch_batch_connector(monkeypatch, connector)

    def interrupt(_seconds: float) -> None:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        wait_for_batch_run(run_root, env_path=None, sleep=interrupt)

    persisted = snapshot(run_root).batch
    assert persisted is not None
    assert persisted.state == "submitted"
    assert persisted.provider_state == "JOB_STATE_RUNNING"
    assert connector.create_calls == 1
    assert connector.cleanup_calls == 0


def _patch_batch_connector(
    monkeypatch: pytest.MonkeyPatch,
    connector: _FakeBatchConnector,
) -> None:
    from genmaster.app import runs as app_runs

    monkeypatch.setattr(
        app_runs,
        "build_provider_connector",
        lambda generation, env_path: connector,
    )


def test_execute_project_batch_run_rejects_non_gemini_before_creating_run(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app.runs import StartRunRequest, execute_project_batch_run, plan_run_start
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/demo/source.csv",
        "title,body\nAlpha,First row\n",
    )
    system_prompt = _write_text(
        tmp_path / "external/demo/system.txt",
        "Summarize each row.",
    )
    project_root = tmp_path / "genmaster" / "projects" / "demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
            api_format="openai-chat",
            model="example-model",
        ),
    )
    connector = _FakeBatchConnector()
    _patch_batch_connector(monkeypatch, connector)
    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )

    with pytest.raises(ValueError, match="Batch runs require the gemini API format"):
        execute_project_batch_run(plan)

    assert not (project_root / "runs" / plan.run_name).exists()
    assert connector.prepare_calls == 0
    assert connector.create_calls == 0


def test_execute_project_batch_run_rejects_media_resolution_before_creating_run(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app.runs import StartRunRequest, execute_project_batch_run, plan_run_start
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/demo/source.csv",
        "title,body\nAlpha,First row\n",
    )
    system_prompt = _write_text(
        tmp_path / "external/demo/system.txt",
        "Summarize each row.",
    )
    project_root = tmp_path / "genmaster" / "projects" / "demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[project_root / "recipes" / "summary" / "system_prompt.txt"],
            selected_fields=["title", "body"],
            structured_output=False,
            media_resolution="ultra_high",
        ),
    )
    connector = _FakeBatchConnector()
    _patch_batch_connector(monkeypatch, connector)
    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )

    with pytest.raises(ValueError, match="Batch runs cannot carry media_resolution"):
        execute_project_batch_run(plan)

    assert not (project_root / "runs" / plan.run_name).exists()
    assert connector.prepare_calls == 0
    assert connector.create_calls == 0


def test_execute_project_batch_run_refuses_a_mixed_recipe_run_before_creating_it(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster.app.runs import StartRunRequest, execute_project_batch_run, plan_run_start
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/demo/source.csv",
        "title,body,recipe\nAlpha,First row,\nBeta,Second row,review\n",
    )
    system_prompt = _write_text(
        tmp_path / "external/demo/system.txt",
        "Summarize each row.",
    )
    review_prompt = _write_text(
        tmp_path / "external/demo/review.txt",
        "Review {title}.",
    )
    project_root = tmp_path / "genmaster" / "projects" / "demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="review",
            prompt_mode="customized",
            prompt_paths=[review_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    project_file = project_root / "project.yaml"
    payload = read_yaml_file(project_file)
    payload["project"]["recipe_field"] = "recipe"
    payload["project"]["default_recipe"] = "summary"
    atomic_write_yaml(project_file, payload)

    connector = _FakeBatchConnector()
    _patch_batch_connector(monkeypatch, connector)
    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )

    with pytest.raises(ValueError, match=r"runs one recipe.*2 \(review, summary\)"):
        execute_project_batch_run(plan)

    assert not (project_root / "runs" / plan.run_name).exists()
    assert connector.prepare_calls == 0
    assert connector.create_calls == 0


def test_execute_project_batch_run_submits_without_allocating_attempts(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from dataclasses import replace

    from genmaster.app.runs import StartRunRequest, execute_project_batch_run, plan_run_start
    from tests.app._run_storage import snapshot

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    _create_project(tmp_path)
    connector = _FakeBatchConnector()
    _patch_batch_connector(monkeypatch, connector)
    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
        )
    )

    submission = execute_project_batch_run(replace(plan, label="March batch"))

    assert submission.run_name == plan.run_name
    assert submission.manifest.state == "submitted"
    assert submission.manifest.provider_name == "batches/123"
    assert submission.failed_request_job_ids == ()
    assert connector.prepare_calls == 1
    assert connector.create_calls == 1
    state = snapshot(submission.run_root)
    assert state.run.label == "March batch"
    assert state.attempts == {}


def test_plan_run_start_is_pure_and_contains_presenter_facts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.runs import StartRunRequest, plan_run_start

    project_root = _create_project(tmp_path)
    monkeypatch.setattr(
        app_runs,
        "build_provider_connector",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("provider contacted")),
    )

    plan = plan_run_start(
        StartRunRequest(tmp_path / "genmaster", "demo", "summary", limit=1)
    )

    assert plan.project_root == project_root
    assert plan.generations["summary"].model == "gemini-3.8-flash"
    assert plan.attachment_forecasts == {"summary": None}
    assert plan.log_path.is_relative_to(project_root / "runs" / plan.run_name)
    assert plan.batch_eligible is True
    assert plan.invocation_job_count == 1
    assert list((project_root / "runs").iterdir()) == []


def test_execute_run_start_emits_enriched_events_and_bounded_success_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.runs import (
        ExecutionProgressEvent,
        StartRunRequest,
        execute_run_start,
        plan_run_start,
    )

    _create_project(tmp_path)
    plan = plan_run_start(
        StartRunRequest(tmp_path / "genmaster", "demo", "summary", limit=1)
    )
    monkeypatch.setattr(app_runs, "verify_generation_preflight", lambda **kwargs: None)
    _patch_provider_connector(monkeypatch)
    events: list[ExecutionProgressEvent] = []

    result = execute_run_start(plan, events.append)

    assert events[0].kind == "job_started"
    assert events[-1].kind == "job_completed"
    assert all(event.run_type == "production" for event in events)
    assert all(event.log_path.is_relative_to(result.run_path) for event in events)
    assert result.processed_job_ids == ["0001"]
    assert result.job_counts == {"completed": 1, "pending": 2}
    assert result.run_state == "incomplete"
    assert result.next_action == "resume"


def test_execution_progress_includes_failed_job_detail(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.runs import (
        ExecutionProgressEvent,
        StartRunRequest,
        execute_run_start,
        plan_run_start,
    )

    _create_project(tmp_path)
    plan = plan_run_start(
        StartRunRequest(tmp_path / "genmaster", "demo", "summary", limit=1)
    )
    monkeypatch.setattr(app_runs, "verify_generation_preflight", lambda **kwargs: None)

    class FailingConnector:
        api_format = "gemini"

        def generate(self, prepared):
            del prepared
            raise RuntimeError("model unavailable")

    monkeypatch.setattr(
        app_runs,
        "build_provider_connector",
        lambda generation, env_path: FailingConnector(),
    )
    events: list[ExecutionProgressEvent] = []

    execute_run_start(plan, events.append)

    failed = [event for event in events if event.failure_detail is not None]
    assert len(failed) == 1
    assert failed[0].job_id == "0001"
    assert failed[0].failure_detail == "RuntimeError: model unavailable"
    # A failure without affirmative resend-safety evidence fails closed.
    assert failed[0].job_status == "failed_request"


def test_run_status_inspection_list_and_label_use_workspace_selectors(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.runs import (
        InspectRunRequest,
        LabelRunRequest,
        RunRequest,
        StartRunRequest,
        execute_run_start,
        inspect_run,
        label_run,
        list_runs,
        plan_run_start,
        show_run_status,
    )

    workspace = tmp_path / "genmaster"
    _create_project(tmp_path)
    plan = plan_run_start(StartRunRequest(workspace, "demo", "summary", limit=1))
    monkeypatch.setattr(app_runs, "verify_generation_preflight", lambda **kwargs: None)
    _patch_provider_connector(monkeypatch)
    executed = execute_run_start(plan)

    listed = list_runs(workspace, "demo")
    status = show_run_status(RunRequest(workspace, "demo", executed.run_name))
    inspection = inspect_run(InspectRunRequest(workspace, "demo", executed.run_name))
    labelled = label_run(
        LabelRunRequest(workspace, "demo", executed.run_name, "candidate")
    )

    assert [run.run_name for run in listed] == [executed.run_name]
    assert status.summary.run_name == executed.run_name
    assert inspection.run_name == executed.run_name
    assert labelled.label == "candidate"


def test_one_shot_plan_is_pure_and_execution_returns_normal_artifacts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.runs import (
        ExecutionProgressEvent,
        OneShotRunRequest,
        execute_one_shot,
        plan_one_shot,
    )

    workspace = tmp_path / "genmaster"
    source = _write_text(tmp_path / "external/one-shot.csv", "title\nAlpha\n")
    prompt = _write_text(tmp_path / "external/system.txt", "Summarize.")
    request = OneShotRunRequest(
        workspace_root=workspace,
        data_path=source,
        recipe_name="summary",
        definition=RecipeDefinition(
                       api_key_env="GEMINI_API_KEY",
            media_resolution="high",
            strict_schema=False,
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["title"],
            attachment_path_fields=[],
        ),
    )
    plan = plan_one_shot(request)
    assert not plan.project_root.exists()

    monkeypatch.setattr(app_runs, "verify_generation_preflight", lambda **kwargs: None)
    _patch_provider_connector(monkeypatch)
    events: list[ExecutionProgressEvent] = []
    result = execute_one_shot(plan, events.append)

    assert result.project_root == plan.project_root
    assert (result.project_root / "project.yaml").exists()
    assert (result.project_root / "recipes/summary/recipe.yaml").exists()
    assert result.run.run_state == "complete"
    assert events
    assert all(event.run_type == "one-shot" for event in events)


def test_expected_provider_failure_becomes_stable_app_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.errors import AppError
    from genmaster.app.runs import StartRunRequest, execute_run_start, plan_run_start
    from genmaster.errors import ProviderPermanentError

    _create_project(tmp_path)
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-local-only")
    plan = plan_run_start(StartRunRequest(tmp_path / "genmaster", "demo", "summary"))
    monkeypatch.setattr(
        app_runs,
        "execute_project_run",
        lambda *args, **kwargs: (_ for _ in ()).throw(ProviderPermanentError("denied")),
    )

    with pytest.raises(AppError) as error:
        execute_run_start(plan)

    assert error.value.code == "provider_failure"


def test_allowed_partial_export_is_a_successful_typed_result(tmp_path: Path) -> None:
    from genmaster.app.runs import ExportRunRequest, export_run
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(tmp_path)
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-partial",
            sample_set_name=None,
        )
    )
    execute_run(run_root, _NoopConnector(), job_ids=["0001"])

    result = export_run(
        ExportRunRequest(
            tmp_path / "genmaster",
            "demo",
            run_root.name,
            allow_partial=True,
        )
    )

    assert result.partial is True
    assert result.export_path.exists()
    assert result.run_state == "incomplete"


def test_resume_accept_and_skip_return_complete_typed_results(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.runs import (
        AcceptAttemptRequest,
        ExecutionProgressEvent,
        ResumeRunRequest,
        SkipJobRequest,
        accept_attempt,
        execute_resume,
        plan_resume,
        skip_job,
    )
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(tmp_path)
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-actions",
            sample_set_name=None,
        )
    )
    execute_run(run_root, _NoopConnector(), job_ids=["0001"])
    workspace = tmp_path / "genmaster"

    accepted = accept_attempt(
        AcceptAttemptRequest(
            workspace,
            "demo",
            run_root.name,
            "0001",
            "attempt_001",
            "Reviewed.",
        )
    )
    skipped = skip_job(
        SkipJobRequest(workspace, "demo", run_root.name, "0003", "Not needed.")
    )
    plan = plan_resume(
        ResumeRunRequest(workspace, "demo", run_root.name, job_ids=["0002"])
    )
    monkeypatch.setattr(app_runs, "verify_generation_preflight", lambda **kwargs: None)
    _patch_provider_connector(monkeypatch)
    events: list[ExecutionProgressEvent] = []
    resumed = execute_resume(plan, events.append)

    assert accepted.attempt_id == "attempt_001"
    assert skipped.job_id == "0003"
    assert resumed.processed_job_ids == ["0002"]
    assert resumed.run_state == "complete"
    assert events
    assert all(event.run_type == "resume" for event in events)


def test_active_batch_blocks_sync_mutation_with_stable_code(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app.errors import AppError
    from genmaster.app.runs import (
        SkipJobRequest,
        StartRunRequest,
        execute_run_start,
        plan_run_start,
        skip_job,
    )
    from genmaster.errors import ProviderTransientError

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    _create_project(tmp_path)
    connector = _FakeBatchConnector(
        get_script=[ProviderTransientError("provider unavailable")]
    )
    _patch_batch_connector(monkeypatch, connector)
    plan = plan_run_start(
        StartRunRequest(tmp_path / "genmaster", "demo", "summary", batch=True)
    )
    submitted = execute_run_start(plan)

    with pytest.raises(AppError) as error:
        skip_job(
            SkipJobRequest(
                tmp_path / "genmaster",
                "demo",
                submitted.run_name,
                "0001",
                "Not needed.",
            )
        )

    assert error.value.code == "active_or_uncertain_batch"


def test_mixed_recipe_plan_contains_per_recipe_schema_and_attachment_facts(
    tmp_path: Path,
) -> None:
    from genmaster.app.runs import StartRunRequest, plan_run_start
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        update_project_settings,
    )
    from tests._projects import create_project_with_recipe

    source = _write_text(
        tmp_path / "external/mixed.csv",
        "title,recipe,attachment\nAlpha,,\nBeta,review,\n",
    )
    system = _write_text(tmp_path / "external/system.txt", "Summarize.")
    custom = _write_text(tmp_path / "external/custom.txt", "Review {title}.")
    schema = _write_text(
        tmp_path / "external/schema.json",
        '{"type":"object","properties":{"review":{"type":"string"}},"required":["review"]}',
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
            prompt_paths=[system],
            selected_fields=["title"],
            structured_output=False,
            attachment_path_fields=["attachment"],
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="review",
            prompt_mode="customized",
            prompt_paths=[custom],
            selected_fields=["title"],
            structured_output=True,
            schema_path=schema,
            attachment_path_fields=[],
        ),
    )
    update_project_settings(
        project_root,
        default_recipe="summary",
        recipe_field="recipe",
    )

    plan = plan_run_start(StartRunRequest(tmp_path / "genmaster", "demo"))
    recipes = {recipe.recipe_name: recipe for recipe in plan.recipes}

    assert recipes["summary"].structured_output is False
    assert recipes["summary"].attachment_path_fields == ["attachment"]
    assert recipes["review"].structured_output is True
    assert recipes["review"].attachment_path_fields == []


def test_batch_result_retains_provider_and_failed_request_facts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app.runs import StartRunRequest, execute_run_start, plan_run_start

    monkeypatch.setenv("GEMINI_API_KEY", "test-key")
    _create_project(tmp_path)
    connector = _FakeBatchConnector()
    _patch_batch_connector(monkeypatch, connector)
    plan = plan_run_start(
        StartRunRequest(tmp_path / "genmaster", "demo", "summary", batch=True)
    )

    result = execute_run_start(plan)

    assert result.batch is not None
    assert result.batch.state == "submitted"
    assert result.batch.provider_name == "batches/123"
    assert result.batch.provider_state == "JOB_STATE_PENDING"
    assert result.batch.submitted_job_count == 3
    assert result.batch.failed_request_job_ids == []
    assert result.batch.model == "gemini-3.8-flash"


def test_one_shot_preserves_default_recipe_and_missing_data_is_typed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.app import runs as app_runs
    from genmaster.app.errors import AppError
    from genmaster.app.runs import OneShotRunRequest, execute_one_shot, plan_one_shot
    from genmaster.project.service import load_project_config

    workspace = tmp_path / "genmaster"
    prompt = _write_text(tmp_path / "external/system.txt", "Summarize.")
    with pytest.raises(AppError) as missing:
        plan_one_shot(
            OneShotRunRequest(
                workspace_root=workspace,
                data_path=tmp_path / "missing.csv",
                recipe_name="summary",
                definition=RecipeDefinition(
                               api_key_env="GEMINI_API_KEY",
                    prompt_mode="default",
                    prompt_paths=[prompt],
                    selected_fields=["title"],
                    attachment_path_fields=[],
                ),
            )
        )
    assert missing.value.code == "invalid_request"

    source = _write_text(tmp_path / "external/source.csv", "title\nAlpha\n")
    plan = plan_one_shot(
        OneShotRunRequest(
            workspace_root=workspace,
            data_path=source,
            recipe_name="summary",
            definition=RecipeDefinition(
                           api_key_env="GEMINI_API_KEY",
                prompt_mode="default",
                prompt_paths=[prompt],
                selected_fields=["title"],
                attachment_path_fields=[],
            ),
        )
    )
    monkeypatch.setattr(app_runs, "verify_generation_preflight", lambda **kwargs: None)
    _patch_provider_connector(monkeypatch)
    result = execute_one_shot(plan)

    assert load_project_config(result.project_root).project.default_recipe == "summary"


def test_duplicate_run_label_is_typed_ambiguity_with_candidates(tmp_path: Path) -> None:
    from genmaster.app.errors import AppError
    from genmaster.app.runs import RunRequest, show_run_status
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(tmp_path)
    names = ["summary-production-one", "summary-production-two"]
    for name in names:
        create_run(
            RunCreateRequest(
                project_root=project_root,
                recipe_name="summary",
                run_type="production",
                run_name=name,
                sample_set_name=None,
                label="candidate",
            )
        )

    with pytest.raises(AppError) as error:
        show_run_status(RunRequest(tmp_path / "genmaster", "demo", "candidate"))

    assert error.value.code == "ambiguous_run"
    assert error.value.details == {"project": "demo", "candidates": names, "candidate_count": 2}


def test_inspection_surfaces_dispatch_marker_and_retry_evidence(tmp_path):
    from genmaster.app.runs import JobInspectionView, load_run_inspection_view
    from genmaster.errors import ProviderAmbiguousError
    from genmaster.runs.execute import execute_run

    project = _create_project(tmp_path)
    root = _create_run(project, run_name="summary-production-evidence", run_type="production")

    class Connector(_NoopConnector):
        def generate(self, prepared):
            raise ProviderAmbiguousError("reply lost")

    execute_run(root, Connector(), job_ids=["0001"])
    view, _ = load_run_inspection_view(project, run_name=root.name, job_id="0001")
    assert isinstance(view, JobInspectionView)
    assert view.attempts[0].dispatch_marker_present is True
    assert view.attempts[0].retry_safety == "requires_approval"
    assert any(attempt.possibly_billed for attempt in view.attempts)


@pytest.mark.parametrize("transient", [False, True])
def test_batch_wait_timeout_caps_sleep_and_makes_no_late_provider_check(
    tmp_path, monkeypatch, transient
):
    from genmaster.app import runs
    from genmaster.errors import ProviderTransientError

    script = (
        [ProviderTransientError("connection failed")] * 4
        if transient
        else [_batch_status(raw_state="JOB_STATE_RUNNING", state="NONTERMINAL")] * 4
    )
    connector = _FakeBatchConnector(get_script=script)
    root = _create_batch_submitted_run(tmp_path, connector)
    _patch_batch_connector(monkeypatch, connector)
    now = [0.0]
    sleeps = []
    monkeypatch.setattr(runs.time, "monotonic", lambda: now[0])

    def sleep(seconds):
        sleeps.append(seconds)
        now[0] += seconds

    result = runs.wait_for_batch_run(root, env_path=None, sleep=sleep, timeout_minutes=0.75)
    assert result.outcome == "timeout"
    assert result.manifest is not None
    assert result.manifest.state == "submitted"
    assert sleeps == [30.0, 15.0]
    assert connector.get_calls == 2
    assert connector.create_calls == 1


def test_status_wait_lock_failure_is_clean_app_error(tmp_path, monkeypatch):
    from genmaster.app import runs
    from genmaster.app.errors import AppError
    from genmaster.runs.locking import LocalMutationLockError

    connector = _FakeBatchConnector(
        get_script=[_batch_status(raw_state="JOB_STATE_RUNNING", state="NONTERMINAL")]
    )
    root = _create_batch_submitted_run(tmp_path, connector)
    _patch_batch_connector(monkeypatch, connector)
    reconcile = runs.reconcile_batch_run
    calls = [0]

    def busy_during_wait(*args):
        calls[0] += 1
        if calls[0] == 1:
            return reconcile(*args)
        raise LocalMutationLockError(root / ".genmaster.lock", 0)

    monkeypatch.setattr(runs, "reconcile_batch_run", busy_during_wait)
    monkeypatch.setattr(runs.time, "sleep", lambda s: None)
    with pytest.raises(AppError) as error:
        runs.collect_run_batch(
            runs.RunRequest(tmp_path / "genmaster", "demo", root.name), wait_callback=lambda e: None
        )
    assert "Local mutation lock" in str(error.value)


def test_status_timeout_budget_includes_first_provider_poll(tmp_path, monkeypatch):
    from genmaster.app import runs

    connector = _FakeBatchConnector(
        get_script=[_batch_status(raw_state="JOB_STATE_RUNNING", state="NONTERMINAL")] * 3
    )
    root = _create_batch_submitted_run(tmp_path, connector)
    _patch_batch_connector(monkeypatch, connector)
    now = [0.0]
    monkeypatch.setattr(runs.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(runs.time, "sleep", lambda s: now.__setitem__(0, now[0] + s))
    get = connector.get_batch

    def slow_poll(provider_name):
        now[0] += 45
        return get(provider_name)

    connector.get_batch = slow_poll
    result = runs.collect_run_batch(
        runs.RunRequest(tmp_path / "genmaster", "demo", root.name),
        wait_callback=lambda e: None,
        timeout_minutes=0.5,
    )
    assert result.wait_result is not None
    assert result.wait_result.outcome == "timeout"
    assert connector.get_calls == 1


def test_prepared_batch_inspect_and_resolve_name_resume_as_owning_action(tmp_path, monkeypatch):
    from genmaster.app import resolution, runs
    from tests.app._run_storage import append_batch_state

    connector = _FakeBatchConnector()
    root = _create_batch_submitted_run(tmp_path, connector)
    append_batch_state(root, state="prepared", provider_name=None)
    _patch_batch_connector(monkeypatch, connector)
    inspected = runs.inspect_run(runs.InspectRunRequest(tmp_path / "genmaster", "demo", root.name))
    view = resolution.show_resolution(tmp_path / "genmaster", "demo", root.name)
    assert inspected.inspection.provider_owned is True
    assert view.provider_owned is True
    assert view.next_action == "resume"
    assert inspected.inspection.next_steps == [f"genmaster run resume demo {root.name} --dry-run"]
    assert view.next_steps == inspected.inspection.next_steps


def test_zero_match_uncertainty_times_out_without_abandoning_or_creating(tmp_path, monkeypatch):
    from genmaster.app import runs
    from genmaster.errors import ProviderAmbiguousError

    connector = _FakeBatchConnector(
        submit_error=ProviderAmbiguousError("lost reply"), list_script=[[], []]
    )
    root = _create_batch_submitted_run(tmp_path, connector)
    _patch_batch_connector(monkeypatch, connector)
    now = [0.0]
    monkeypatch.setattr(runs.time, "monotonic", lambda: now[0])

    def sleep(s):
        now[0] += s

    result = runs.wait_for_batch_run(root, env_path=None, sleep=sleep, timeout_minutes=0.5)
    assert result.outcome == "timeout"
    assert result.manifest is not None
    assert result.manifest.state == "submission_unknown"
    assert connector.create_calls == 1
    assert connector.list_calls == 1


@pytest.mark.parametrize("marked", [False, True])
@pytest.mark.parametrize("operation", ["plan", "inspect_run", "inspect_job"])
def test_read_paths_project_interrupted_attempt_without_writing(
    tmp_path, monkeypatch, marked, operation
):
    from genmaster.app import runs
    from tests.app._run_storage import append_attempt

    project = _create_project(tmp_path)
    root = _create_run(project, run_name="pure", run_type="production")
    append_attempt(root, "0001", dispatched=marked)
    before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}

    def forbidden(*args, **kwargs):
        raise AssertionError("read path constructed a provider or acquired a lock")

    monkeypatch.setattr(runs, "build_provider_connector", forbidden)
    monkeypatch.setattr(runs, "run_mutation_lock", forbidden)
    workspace = tmp_path / "genmaster"
    if operation == "plan":
        view = runs.plan_resume(runs.ResumeRunRequest(workspace, "demo", root.name))
        assert view.target_job_ids == ["0001", "0002", "0003"]
        assert view.job_counts == (
            {"failed_request": 1, "pending": 2} if marked else {"pending": 3}
        )
    else:
        view = runs.inspect_run(
            runs.InspectRunRequest(
                workspace, "demo", root.name, "0001" if operation == "inspect_job" else None
            )
        ).inspection
        if operation == "inspect_job":
            assert isinstance(view, runs.JobInspectionView)
            if marked:
                assert view.last_error is not None
                assert view.status == "failed_request"
                assert view.attempts[0].outcome == "failed_request"
                assert view.attempts[0].retry_safety == "requires_approval"
                assert "delivery is unknown" in view.last_error.lower()
            else:
                assert view.status == "pending"
                assert view.attempts[0].outcome == "cancelled"
                assert view.attempts[0].dispatch_marker_present is False
        else:
            assert isinstance(view, runs.RunInspectionView)
            assert view.job_counts == (
                {"failed_request": 1, "pending": 2} if marked else {"pending": 3}
            )
    assert {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    } == before


def test_batch_plan_and_inspect_use_only_persisted_state(tmp_path, monkeypatch):
    from genmaster.app import runs

    connector = _FakeBatchConnector()
    root = _create_batch_submitted_run(tmp_path, connector)
    before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}

    def forbidden(*args, **kwargs):
        raise AssertionError("pure read constructed a provider")

    monkeypatch.setattr(runs, "build_provider_connector", forbidden)
    workspace = tmp_path / "genmaster"
    inspected = runs.inspect_run(runs.InspectRunRequest(workspace, "demo", root.name))
    assert inspected.reconciliation.reconciled is False
    assert isinstance(inspected.inspection, runs.RunInspectionView)
    assert inspected.inspection.batch_state == "submitted"
    with pytest.raises(runs.AppError, match="active or uncertain batch"):
        runs.plan_resume(runs.ResumeRunRequest(workspace, "demo", root.name))
    assert {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    } == before


@pytest.mark.parametrize(
    "state,abandon,refuses",
    [
        ("preparing", False, True),
        ("prepared", False, True),
        ("collection_failed", True, True),
        ("submission_unknown", True, True),
        ("collection_failed", False, False),
    ],
)
def test_resume_contract_gate_distinguishes_dispatch_from_paid_recovery(
    tmp_path, monkeypatch, state, abandon, refuses
):
    from genmaster.app import runs
    from tests.app._run_storage import append_batch_state
    from tests.cli._run_storage import set_parameter_contract_version

    root = _create_batch_submitted_run(tmp_path, _FakeBatchConnector())
    set_parameter_contract_version(root, 1)
    append_batch_state(root, state=state, recovery_match_count=0, submission_id=None)
    before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}

    def forbidden(*args, **kwargs):
        raise AssertionError("plan constructed a connector")

    monkeypatch.setattr(runs, "build_provider_connector", forbidden)
    request = runs.ResumeRunRequest(
        tmp_path / "genmaster", "demo", root.name, abandon_batch=abandon
    )
    if refuses:
        with pytest.raises(runs.AppError, match="create a new run"):
            runs.plan_resume(request)
    else:
        with pytest.raises(runs.AppError, match="batch-collect"):
            runs.plan_resume(request)
    assert {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    } == before


@pytest.mark.parametrize("output", ["human", "jsonl"])
@pytest.mark.parametrize("terminal", [False, True])
def test_status_projects_coherent_counts_and_readiness_without_writes(tmp_path, output, terminal):
    import json

    from typer.testing import CliRunner

    from genmaster.cli.app import app
    from tests.app._run_storage import append_attempt

    project = _create_project(tmp_path)
    root = _create_run(project, run_name="status-crash", run_type="production")
    for job in ["0001", "0002", "0003"]:
        if terminal:
            append_attempt(
                root,
                job,
                dispatched=True,
                raw_response="durable answer",
                report={"ok": True, "structured_output": False},
            )
        else:
            append_attempt(root, job, dispatched=True)
    before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    invoked = CliRunner().invoke(
        app, ["--workspace", str(project.parent.parent), "--output", output,
              "run", "status", "demo", root.name]
    )
    assert invoked.exit_code == 0, invoked.stdout
    if output == "jsonl":
        result = json.loads(invoked.stdout)["data"]
        assert result["summary"]["job_counts"] == {
            "completed" if terminal else "failed_request": 3
        }
        assert result["summary"]["run_state"] == ("complete" if terminal else "needs_resolution")
        assert result["summary"]["next_action"] == ("export" if terminal else "resolve")
        assert result["export_status"]["pending_jobs"] == 0
        assert result["export_status"]["export_ready_jobs"] == (3 if terminal else 0)
        assert result["export_status"]["failed_jobs"] == (0 if terminal else 3)
    else:
        assert ("completed" if terminal else "failed_request") in invoked.stdout
        assert "pending" not in invoked.stdout
    assert {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    } == before
