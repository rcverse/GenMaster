"""Guided run resolution: menu, export, job-action and cancellation branches."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from genmaster.cli.context import InvocationContext, OutputFormat


def _context(tmp_path: Path) -> InvocationContext:
    return InvocationContext(tmp_path / "genmaster", OutputFormat.HUMAN, False)


def _view(**overrides: object):
    from genmaster.app import resolution

    values: dict[str, object] = {
        "project_name": "demo",
        "run_name": "run-1",
        "label": None,
        "recipe_names": ["summary"],
        "log_path": Path("runs/run-1/run.log"),
        "batch_state": None,
        "provider_owned": False,
        "required_jobs": 1,
        "export_ready_jobs": 0,
        "pending_jobs": 1,
        "failed_jobs": 0,
        "skipped_jobs": 0,
        "partial": False,
        "run_state": "needs_resolution",
        "next_action": "resolve",
        "categories": [],
        "actions": ["exit"],
    }
    values.update(overrides)
    return resolution.RunResolutionView(**values)  # type: ignore[arg-type]


def _category(*job_ids: str):
    from genmaster.app import resolution

    return resolution.ResolutionCategory("pending", "Pending jobs", list(job_ids))


def _job(**overrides: object):
    values: dict[str, object] = {
        "job_id": "0001",
        "recipe_name": "summary",
        "category": "pending",
        "actions": ["inspect", "resume", "skip", "leave"],
        "attempts": [],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_resolve_without_runs_notes_and_returns(tmp_path: Path, monkeypatch) -> None:
    from genmaster.cli.guided import resolve

    monkeypatch.setattr(resolve.resolution, "list_resolution_runs", lambda *args: [])
    monkeypatch.setattr(
        resolve.interaction,
        "select_one",
        lambda *args, **kwargs: pytest.fail("prompted without runs"),
    )

    resolve.resolve_run(_context(tmp_path), "demo", None)


def test_resolve_provider_owned_run_warns_and_returns(tmp_path: Path, monkeypatch) -> None:
    from genmaster.cli.guided import resolve

    view = _view(
        provider_owned=True,
        next_steps=["genmaster run batch-collect demo run-1 --wait"],
    )
    monkeypatch.setattr(resolve.resolution, "show_resolution", lambda *args: view)
    monkeypatch.setattr(resolve, "render_result", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        resolve.interaction,
        "select_one",
        lambda *args, **kwargs: pytest.fail("prompted for provider-owned run"),
    )

    resolve.resolve_run(_context(tmp_path), "demo", "run-1")


def test_resolve_export_declined_returns_to_the_menu(tmp_path: Path, monkeypatch) -> None:
    from genmaster.cli.guided import resolve

    view = _view(actions=["export", "exit"])
    monkeypatch.setattr(resolve.resolution, "show_resolution", lambda *args: view)
    selections = iter(["export", "exit"])
    monkeypatch.setattr(
        resolve.interaction, "select_one", lambda *args, **kwargs: next(selections)
    )
    monkeypatch.setattr(resolve.interaction, "confirm", lambda *args, **kwargs: False)
    monkeypatch.setattr(
        resolve.runs, "export_run", lambda *args: pytest.fail("exported after decline")
    )
    monkeypatch.setattr(resolve, "render_result", lambda *args, **kwargs: None)

    resolve.resolve_run(_context(tmp_path), "demo", "run-1")


def test_resolve_export_confirmed_writes_and_returns(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import runs
    from genmaster.cli.guided import resolve

    view = _view(actions=["export", "exit"], export_ready_jobs=1)
    monkeypatch.setattr(resolve.resolution, "show_resolution", lambda *args: view)
    monkeypatch.setattr(resolve.interaction, "select_one", lambda *args, **kwargs: "export")
    monkeypatch.setattr(resolve.interaction, "confirm", lambda *args, **kwargs: True)
    exported: list[runs.ExportRunRequest] = []
    monkeypatch.setattr(
        resolve.runs, "export_run", lambda request: exported.append(request) or object()
    )
    monkeypatch.setattr(resolve, "render_result", lambda *args, **kwargs: None)

    resolve.resolve_run(_context(tmp_path), "demo", "run-1")

    assert len(exported) == 1
    assert exported[0].allow_partial is False


def test_resolve_job_inspect_reads_without_mutating(tmp_path: Path, monkeypatch) -> None:
    from genmaster.cli.guided import resolve

    view = _view(categories=[_category("0001")])
    monkeypatch.setattr(resolve.resolution, "show_resolution", lambda *args: view)
    monkeypatch.setattr(
        resolve.resolution, "show_resolution_job", lambda *args: _job()
    )
    selections = iter(["pending", "0001", "inspect", "exit"])
    monkeypatch.setattr(
        resolve.interaction, "select_one", lambda *args, **kwargs: next(selections)
    )
    monkeypatch.setattr(resolve, "render_result", lambda *args, **kwargs: None)
    for name in ("skip_job", "accept_attempt", "plan_resume"):
        monkeypatch.setattr(
            resolve.runs, name, lambda *args: pytest.fail(f"{name} called for inspect")
        )

    resolve.resolve_run(_context(tmp_path), "demo", "run-1")


def test_resolve_resume_without_targets_executes_nothing(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import runs
    from genmaster.cli.guided import resolve

    view = SimpleNamespace(project_name="demo", run_name="run-1")
    plan = runs.ResumeRunPlan(
        tmp_path / "genmaster/projects/demo/runs/run-1",
        "run-1",
        "summary",
        "Using run-1.",
        "unfinished",
        None,
        [],
    )
    monkeypatch.setattr(resolve.runs, "plan_resume", lambda request: plan)
    monkeypatch.setattr(
        resolve.interaction,
        "confirm",
        lambda *args, **kwargs: pytest.fail("confirmed an empty resume"),
    )
    monkeypatch.setattr(resolve, "render_plan", lambda *args, **kwargs: None)
    monkeypatch.setattr(resolve, "render_result", lambda *args, **kwargs: None)
    executed: list[object] = []
    monkeypatch.setattr(
        resolve.runs, "execute_resume", lambda *args: executed.append(args) or object()
    )

    resolve._resume(_context(tmp_path), view, _job())  # type: ignore[arg-type]

    assert len(executed) == 1


def test_resolve_resume_declined_after_preview_executes_nothing(
    tmp_path: Path, monkeypatch
) -> None:
    from genmaster.app import runs
    from genmaster.cli.guided import resolve

    view = SimpleNamespace(project_name="demo", run_name="run-1")
    plan = runs.ResumeRunPlan(
        tmp_path / "genmaster/projects/demo/runs/run-1",
        "run-1",
        "summary",
        "Using run-1.",
        "unfinished",
        None,
        ["0001"],
    )
    monkeypatch.setattr(resolve.runs, "plan_resume", lambda request: plan)
    monkeypatch.setattr(resolve.interaction, "confirm", lambda *args, **kwargs: False)
    monkeypatch.setattr(resolve, "render_plan", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        resolve.runs,
        "execute_resume",
        lambda *args, **kwargs: pytest.fail("executed after decline"),
    )

    resolve._resume(_context(tmp_path), view, _job())  # type: ignore[arg-type]


def test_resolve_accept_failed_validation_passes_the_reason(
    tmp_path: Path, monkeypatch
) -> None:
    from genmaster.app import runs
    from genmaster.cli.guided import resolve

    view = SimpleNamespace(project_name="demo", run_name="run-1")
    job = _job(
        attempts=[
            SimpleNamespace(attempt_id="a1", selectable=True, outcome="failed_validation")
        ]
    )
    monkeypatch.setattr(resolve.interaction, "select_one", lambda *args, **kwargs: "a1")
    monkeypatch.setattr(resolve.interaction, "input_text", lambda *args, **kwargs: "Reviewed")
    monkeypatch.setattr(resolve.interaction, "confirm", lambda *args, **kwargs: True)
    accepted: list[runs.AcceptAttemptRequest] = []
    monkeypatch.setattr(
        resolve.runs, "accept_attempt", lambda request: accepted.append(request) or object()
    )
    monkeypatch.setattr(resolve, "render_result", lambda *args, **kwargs: None)

    resolve._accept(_context(tmp_path), view, job)  # type: ignore[arg-type]

    assert len(accepted) == 1
    assert accepted[0].attempt_id == "a1"
    assert accepted[0].reason == "Reviewed"


def test_resolve_skip_declined_does_not_mutate(tmp_path: Path, monkeypatch) -> None:
    from genmaster.cli.guided import resolve

    view = SimpleNamespace(project_name="demo", run_name="run-1")
    monkeypatch.setattr(resolve.interaction, "input_text", lambda *args, **kwargs: "Later.")
    monkeypatch.setattr(resolve.interaction, "confirm", lambda *args, **kwargs: False)
    monkeypatch.setattr(
        resolve.runs, "skip_job", lambda *args: pytest.fail("skipped after decline")
    )

    resolve._skip(_context(tmp_path), view, _job())  # type: ignore[arg-type]


def test_resolve_cancellation_warns_with_run_context_and_reraises(
    tmp_path: Path, monkeypatch
) -> None:
    import typer

    from genmaster.cli.guided import resolve

    view = _view(categories=[_category("0001")])
    monkeypatch.setattr(resolve.resolution, "show_resolution", lambda *args: view)
    monkeypatch.setattr(resolve.resolution, "show_resolution_job", lambda *args: _job())
    selections = iter(["pending", "0001", "skip"])
    monkeypatch.setattr(
        resolve.interaction, "select_one", lambda *args, **kwargs: next(selections)
    )
    monkeypatch.setattr(resolve.interaction, "input_text", lambda *args, **kwargs: "Later.")
    monkeypatch.setattr(resolve.interaction, "confirm", lambda *args, **kwargs: True)
    monkeypatch.setattr(resolve, "render_result", lambda *args, **kwargs: None)

    def cancel(*args: object) -> object:
        raise typer.Exit(1)

    monkeypatch.setattr(resolve.runs, "skip_job", cancel)

    with pytest.raises(typer.Exit):
        resolve.resolve_run(_context(tmp_path), "demo", "run-1")


def test_resolve_execution_cancellation_propagates(tmp_path: Path, monkeypatch) -> None:
    from genmaster.cli.guided import resolve
    from genmaster.cli.progress import ExecutionCancelled

    monkeypatch.setattr(resolve.resolution, "show_resolution", lambda *args: _view())
    monkeypatch.setattr(resolve, "render_result", lambda *args, **kwargs: None)

    def cancelled(*args: object, **kwargs: object) -> object:
        raise ExecutionCancelled()

    monkeypatch.setattr(resolve.interaction, "select_one", cancelled)

    with pytest.raises(ExecutionCancelled):
        resolve.resolve_run(_context(tmp_path), "demo", "run-1")


def test_resolve_lists_runs_and_searches_the_selector(tmp_path: Path, monkeypatch) -> None:
    from genmaster.cli.guided import resolve

    choices = [
        SimpleNamespace(run_name="run-1", label=None, export_ready_jobs=0, required_jobs=1)
    ]
    monkeypatch.setattr(resolve.resolution, "list_resolution_runs", lambda *args: choices)
    monkeypatch.setattr(
        resolve.resolution, "show_resolution", lambda *args: _view(actions=["exit"])
    )
    monkeypatch.setattr(resolve, "render_result", lambda *args, **kwargs: None)
    searchable: list[object] = []
    selections = iter(["run-1", "exit"])

    def select_one(message, items, **kwargs):
        searchable.append(kwargs.get("searchable"))
        return next(selections)

    monkeypatch.setattr(resolve.interaction, "select_one", select_one)

    resolve.resolve_run(_context(tmp_path), "demo", None)

    assert searchable[0] is True


def test_resolve_job_dispatches_resume_through_the_menu(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import runs
    from genmaster.cli.guided import resolve

    view = _view(categories=[_category("0001")])
    plan = runs.ResumeRunPlan(
        tmp_path / "genmaster/projects/demo/runs/run-1",
        "run-1",
        "summary",
        "Using run-1.",
        "unfinished",
        None,
        [],
    )
    monkeypatch.setattr(resolve.resolution, "show_resolution", lambda *args: view)
    monkeypatch.setattr(resolve.resolution, "show_resolution_job", lambda *args: _job())
    selections = iter(["pending", "0001", "resume", "exit"])
    monkeypatch.setattr(
        resolve.interaction, "select_one", lambda *args, **kwargs: next(selections)
    )
    monkeypatch.setattr(resolve.runs, "plan_resume", lambda request: plan)
    monkeypatch.setattr(resolve, "render_plan", lambda *args, **kwargs: None)
    monkeypatch.setattr(resolve, "render_result", lambda *args, **kwargs: None)
    monkeypatch.setattr(resolve.runs, "execute_resume", lambda *args: object())

    resolve.resolve_run(_context(tmp_path), "demo", "run-1")


def test_resume_replay_of_a_resolved_job_requires_preview_consent(
    tmp_path: Path, monkeypatch
) -> None:
    from genmaster.app import runs
    from genmaster.cli.guided import resolve

    view = SimpleNamespace(project_name="demo", run_name="run-1")
    job = _job(category="alternate_selections")
    plan = runs.ResumeRunPlan(
        tmp_path / "genmaster/projects/demo/runs/run-1",
        "run-1",
        "summary",
        "Using run-1.",
        "unfinished",
        None,
        ["0001"],
        rerun_resolved=True,
        replay_counts={"completed": 1, "failed": 0, "skipped": 0},
    )
    planned: list[runs.ResumeRunRequest] = []
    monkeypatch.setattr(
        resolve.runs,
        "plan_resume",
        lambda request: planned.append(request) or plan,
    )
    monkeypatch.setattr(resolve, "render_plan", lambda *args, **kwargs: None)
    monkeypatch.setattr(resolve, "render_result", lambda *args, **kwargs: None)
    monkeypatch.setattr(resolve.interaction, "confirm", lambda *args, **kwargs: False)

    resolve._resume(_context(tmp_path), view, job)  # type: ignore[arg-type]

    assert len(planned) == 1
    assert planned[0].scope == "unfinished"
    assert planned[0].rerun_resolved is True


def test_resolve_accept_declined_does_not_mutate(tmp_path: Path, monkeypatch) -> None:
    from genmaster.cli.guided import resolve

    view = SimpleNamespace(project_name="demo", run_name="run-1")
    job = _job(
        attempts=[SimpleNamespace(attempt_id="a1", selectable=True, outcome="completed")]
    )
    monkeypatch.setattr(resolve.interaction, "select_one", lambda *args, **kwargs: "a1")
    monkeypatch.setattr(resolve.interaction, "confirm", lambda *args, **kwargs: False)
    monkeypatch.setattr(
        resolve.runs, "accept_attempt", lambda *args: pytest.fail("accepted after decline")
    )

    resolve._accept(_context(tmp_path), view, job)  # type: ignore[arg-type]
