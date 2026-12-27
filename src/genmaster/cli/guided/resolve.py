"""Guided resolution of one production run."""

from __future__ import annotations

from pathlib import Path

import typer

from genmaster.app import resolution, runs
from genmaster.cli import interaction
from genmaster.cli.context import InvocationContext
from genmaster.cli.present import HumanScreen, KvGroup, NextStep
from genmaster.cli.progress import (
    ExecutionCancelled,
    ProgressDisplayContext,
    RunProgressRenderer,
)
from genmaster.cli.views import render_plan, render_result
from genmaster.suggest import command

_CATEGORY_ACTION_LABELS = {"export": "Export", "export_partial": "Export", "exit": "Exit"}
_JOB_ACTION_LABELS = {
    "inspect": "Inspect attempts",
    "resume": "Resume job",
    "accept": "Accept attempt",
    "skip": "Skip job",
    "keep": "Keep current selection",
    "leave": "Leave unresolved",
}


def resolve_run(context: InvocationContext, project: str, run_selector: str | None) -> None:
    HumanScreen("GenMaster · Run Resolve").note(f"Project: {project}").render()
    run = run_selector or _select_run(context, project)
    if run is None:
        return
    current_view: resolution.RunResolutionView | None = None
    try:
        while True:
            view = resolution.show_resolution(context.workspace_root, project, run)
            current_view = view
            render_result(view, title="Resolution", screen=HumanScreen.inline())
            if view.provider_owned:
                HumanScreen.inline().warning(
                    "The provider batch still owns this run.",
                    next_steps=[
                        NextStep(
                            "Advance the batch with an explicit operator choice:",
                            command,
                        )
                        for command in view.next_steps
                    ],
                ).render()
                return
            if view.next_action == "wait":
                HumanScreen.inline().warning(
                    "Another command is still sending this run.",
                    next_steps=[
                        NextStep(
                            "Watch it until it finishes:",
                            command("run", "status", project, view.run_name, "--watch"),
                        )
                    ],
                ).render()
                return
            action = _select_category_action(view)
            if action == "exit":
                return
            if action in {"export", "export_partial"}:
                if _export(context, view, allow_partial=action == "export_partial"):
                    return
                continue
            _resolve_job(context, view, action)
    except ExecutionCancelled:
        raise
    except typer.Exit:
        resolved_run = current_view.run_name if current_view is not None else run
        log_path = (
            current_view.log_path
            if current_view is not None
            else str(runs.default_run_log_path(Path("runs") / resolved_run))
        )
        HumanScreen.inline().warning(
            "Resolution cancelled. Completed changes remain saved.",
            groups=[
                KvGroup(
                    "Run",
                    [("Run", resolved_run), ("Log", log_path)],
                    "▶",
                )
            ],
        ).render()
        raise


def _select_run(context: InvocationContext, project: str) -> str | None:
    choices = resolution.list_resolution_runs(context.workspace_root, project)
    if not choices:
        HumanScreen.inline().note("No production runs found.").render()
        return None
    return interaction.select_one(
        "Run",
        [
            interaction.ChoiceItem(
                choice.run_name,
                choice.label or choice.run_name,
                f"{choice.export_ready_jobs}/{choice.required_jobs} export ready",
            )
            for choice in choices
        ],
        searchable=True,
    )


def _select_category_action(view: resolution.RunResolutionView) -> str:
    choices = [
        *(
            interaction.ChoiceItem(category.category_id, category.label)
            for category in view.categories
        ),
        *(
            interaction.ChoiceItem(action, _CATEGORY_ACTION_LABELS[action])
            for action in view.actions
        ),
    ]
    default = next(
        (
            category.category_id
            for category in view.categories
            if category.category_id != "alternate_selections"
        ),
        view.actions[0],
    )
    return interaction.select_one("Action", choices, default=default)


def _resolve_job(
    context: InvocationContext,
    view: resolution.RunResolutionView,
    category_id: str,
) -> None:
    category = next(item for item in view.categories if item.category_id == category_id)
    job_id = interaction.select_one(
        category.label,
        [interaction.ChoiceItem(job, job) for job in category.job_ids],
        searchable=True,
    )
    job = resolution.show_resolution_job(
        context.workspace_root, view.project_name, view.run_name, job_id
    )
    render_result(job, title="Job", screen=HumanScreen.inline())
    action = interaction.select_one(
        "Job action",
        [
            interaction.ChoiceItem(
                item,
                "Replay resolved job (can bill again)"
                if item == "resume" and job.category == "alternate_selections"
                else _JOB_ACTION_LABELS[item],
            )
            for item in job.actions
        ],
        default="leave" if "leave" in job.actions else "keep",
    )
    if action in {"inspect", "keep", "leave"}:
        return
    if action == "resume":
        _resume(context, view, job)
    elif action == "accept":
        _accept(context, view, job)
    elif action == "skip":
        _skip(context, view, job)


def _resume(
    context: InvocationContext,
    view: resolution.RunResolutionView,
    job: resolution.ResolutionJobView,
) -> None:
    rerun_resolved = job.category == "alternate_selections"
    plan = runs.plan_resume(
        runs.ResumeRunRequest(
            context.workspace_root,
            view.project_name,
            view.run_name,
            scope="unfinished",
            job_ids=[job.job_id],
            rerun_resolved=rerun_resolved,
        )
    )
    render_plan(plan, title="Resume forecast", screen=HumanScreen.inline())
    count = len(plan.target_job_ids)
    if not count:
        render_result(
            runs.execute_resume(plan), title="No resume targets", screen=HumanScreen.inline()
        )
        return
    noun = "job" if count == 1 else "jobs"
    prompt = (
        f"Replay resolved job {job.job_id}? Its earlier dispatch history records provider work; "
        "replaying can bill again."
        if rerun_resolved
        else _resume_consent_prompt(plan, noun=noun)
    )
    if not interaction.confirm(prompt, default=False):
        return
    progress = RunProgressRenderer(
        ProgressDisplayContext(
            project_name=view.project_name,
            run_type="resume",
            run_name=view.run_name,
            recipe_names=(job.recipe_name,),
            total_jobs=count,
            log_path=plan.log_path,
        )
    )
    with progress:
        result = runs.execute_resume(runs.approve_interactively(plan), progress)
    render_result(result, title="Resume result", screen=HumanScreen.inline())


def _resume_consent_prompt(plan: runs.ResumeRunPlan, *, noun: str) -> str:
    risk_count = plan.possibly_billed_count
    risk_noun = "job" if risk_count == 1 else "jobs"
    prompt = (
        f"Resume {len(plan.target_job_ids)} {noun}? "
        f"{risk_count} {risk_noun} may already have cost money."
    )
    if plan.failure_reason_counts:
        reasons = ", ".join(
            f"{reason.replace('_', ' ')}: {count}"
            for reason, count in sorted(plan.failure_reason_counts.items())
        )
        prompt += f" Last failure reasons: {reasons}."
    return prompt


def _accept(
    context: InvocationContext,
    view: resolution.RunResolutionView,
    job: resolution.ResolutionJobView,
) -> None:
    attempts = [attempt for attempt in job.attempts if attempt.selectable]
    attempt_id = interaction.select_one(
        "Attempt",
        [
            interaction.ChoiceItem(
                attempt.attempt_id, attempt.attempt_id, attempt.outcome or "unknown"
            )
            for attempt in attempts
        ],
    )
    attempt = next(item for item in attempts if item.attempt_id == attempt_id)
    reason = (
        interaction.input_text(
            "Reason", validate=lambda value: None if value.strip() else "Reason is required."
        )
        if attempt.outcome == "failed_validation"
        else None
    )
    if not interaction.confirm(f"Accept {attempt_id} for job {job.job_id}?", default=False):
        return
    result = runs.accept_attempt(
        runs.AcceptAttemptRequest(
            context.workspace_root,
            view.project_name,
            view.run_name,
            job.job_id,
            attempt_id,
            reason,
        )
    )
    render_result(result, title="Accepted output", screen=HumanScreen.inline())


def _skip(
    context: InvocationContext,
    view: resolution.RunResolutionView,
    job: resolution.ResolutionJobView,
) -> None:
    reason = interaction.input_text(
        "Reason", validate=lambda value: None if value.strip() else "Reason is required."
    )
    if not interaction.confirm(f"Skip job {job.job_id}?", default=False):
        return
    result = runs.skip_job(
        runs.SkipJobRequest(
            context.workspace_root,
            view.project_name,
            view.run_name,
            job.job_id,
            reason,
        )
    )
    render_result(result, title="Skipped job", screen=HumanScreen.inline())


def _export(
    context: InvocationContext,
    view: resolution.RunResolutionView,
    *,
    allow_partial: bool,
) -> bool:
    if not interaction.confirm(
        f"Export every row? {view.export_ready_jobs} of "
        f"{view.required_jobs + view.skipped_jobs} have a response.",
        default=False,
    ):
        return False
    result = runs.export_run(
        runs.ExportRunRequest(
            context.workspace_root,
            view.project_name,
            view.run_name,
            allow_partial=allow_partial,
        )
    )
    render_result(result, title="Export result", screen=HumanScreen.inline())
    return True
