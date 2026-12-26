"""Atomic run commands."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Literal, cast

import typer

from genmaster.app import answers, recipes, runs
from genmaster.app.recipes import RecipeDefinition
from genmaster.cli import interaction
from genmaster.cli.commands import _recipe_options as recipe_options
from genmaster.cli.commands._shared import (
    SHEET,
    SHOW_ROW,
    CommandOutput,
    app_call,
    invocation_context,
    require_permission,
    with_sheet,
)
from genmaster.cli.progress import ProgressDisplayContext, RunProgressRenderer
from genmaster.cli.results import DryRunResult, ExecutionCancelledResult, TerminalResult
from genmaster.cli.views import render_batch_wait_event
from genmaster.types import ApiFormat, PromptMode, SchemaMode

run_app = typer.Typer(
    help="Start, inspect, and resolve production runs; status and inspect also read sample runs.",
    no_args_is_help=True,
)


@run_app.command(
    name="apply",
    epilog=(
        "\b\nExamples:\n  genmaster run apply --id 0123456789abcdef\n"
        "  genmaster --output jsonl run apply --id 0123456789abcdef --yes\n"
        "  genmaster run apply --id 0123456789abcdef --dry-run"
    ),
)
def apply_saved_plan(
    ctx: typer.Context,
    plan_id: str = typer.Option(..., "--id", help="Saved preview ID in this workspace."),
    yes: bool = typer.Option(False, "--yes", help="Approve the saved intent and data transfer."),
    dry_run: bool = typer.Option(False, "--dry-run", help=(
        "Check a saved preview again, or see what it already did. Sends and saves nothing."
    )),
) -> None:
    """Apply a saved start, one-shot, resume, or sample preview. Replays never spend.

    Exits 1 when a batch is refused or may not have arrived; the result is still printed.
    """
    from genmaster.app import plans, samples

    context = invocation_context(ctx)
    output = CommandOutput(context, "run.apply")
    plan, consumed = app_call(
        output,
        lambda: plans.load_application(
            context.workspace_root, plan_id, headless=output.headless
        ),
    )
    output.plan(plan, title="GenMaster · Saved Plan")
    if dry_run:
        output.result(DryRunResult(), title="GenMaster · Dry Run")
        return
    if not consumed:
        if isinstance(plan, runs.ResumeRunPlan) and plan.batch_action == "abandon" and not yes:
            output.fail(
                runs.AppError(
                    runs.INVALID_REQUEST,
                    "Applying batch abandonment requires --yes as explicit attestation: "
                    + (plan.abandonment_attestation or ""),
                )
            )
        prompt = plan.abandonment_attestation if isinstance(plan, runs.ResumeRunPlan) else None
        if not require_permission(
            output,
            granted=yes,
            prompt=prompt or "Apply this saved plan and send its data?",
            flag="--yes",
        ):
            output.result(ExecutionCancelledResult(), title="GenMaster · Apply Cancelled")
            return
    if not consumed and not yes:
        plan = runs.approve_interactively(plan)
    writer = output.writer
    if writer is not None:
        result = app_call(output, lambda: plans.execute_application(plan, writer.progress))
    else:
        if isinstance(plan, samples.SampleRunPlan):
            count, run_name, names = plan.total_jobs, "sample-plan", tuple(plan.recipe_names)
            log_path = runs.default_run_log_path(plan.run_artifacts_destination)
            run_type = "sample"
        else:
            count = (
                plan.invocation_job_count
                if isinstance(plan, runs.ProductionRunPlan)
                else plan.row_count
                if isinstance(plan, runs.WrapperRunPlan)
                else len(plan.target_job_ids)
            )
            run_name, names, log_path = plan.run_name, (plan.recipe_name,), plan.log_path
            run_type = (
                "production"
                if isinstance(plan, runs.ProductionRunPlan)
                else "one-shot"
                if isinstance(plan, runs.WrapperRunPlan)
                else "resume"
            )
        progress = RunProgressRenderer(
            ProgressDisplayContext(
                project_name=(
                    plan.run_root.parents[1].name
                    if isinstance(plan, runs.ResumeRunPlan)
                    else plan.project_name
                ),
                run_type=run_type,
                run_name=run_name,
                recipe_names=names,
                total_jobs=0 if consumed else count,
                log_path=log_path,
            )
        )
        with progress:
            result = app_call(output, lambda: plans.execute_application(plan, progress))
    _execution_result(output, result, title="GenMaster · Apply Result")


def _execution_result(output: CommandOutput, result: TerminalResult, *, title: str) -> None:
    """Report finished work, with an error status when its batch was not accepted."""
    output.result(result, title=title)
    if runs.submission_fell_short(result):
        raise typer.Exit(code=1)


def _run_execution(
    output: CommandOutput,
    plan: runs.ProductionRunPlan,
) -> runs.ProductionRunResult:
    writer = output.writer
    if writer is not None:
        return app_call(
            output,
            lambda: runs.execute_run_start(plan, writer.progress),
        )
    progress = RunProgressRenderer(
        ProgressDisplayContext(
            project_name=plan.project_name,
            run_type="production",
            run_name=plan.run_name,
            recipe_names=tuple(recipe.recipe_name for recipe in plan.recipes)
            or (plan.recipe_name,),
            total_jobs=plan.invocation_job_count,
            log_path=plan.log_path,
        )
    )
    with progress:
        result = app_call(output, lambda: runs.execute_run_start(plan, progress))
    return result


@run_app.command(
    epilog=(
        "\b\nExamples:\n"
        "  genmaster run start demo --recipe summary --limit 20 --dry-run\n"
        "  After approval, use the printed plan ID:\n"
        "  genmaster run apply --id ID --yes\n"
        "  Direct --yes execution is unbound and has no saved-plan replay protection."
    )
)
def start(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project whose source and recipe to run."),
    recipe: str | None = typer.Option(
        None,
        "--recipe",
        metavar="NAME",
        help=(
            "Recipe to run. Without it, the project's default recipe, or the newest if no "
            "default is set."
        ),
    ),
    limit: int | None = typer.Option(
        None,
        "--limit",
        metavar="N",
        min=1,
        help="Bound this invocation to at most N jobs; not with --batch.",
    ),
    batch: bool = typer.Option(
        False,
        "--batch",
        help=(
            "Use Gemini's asynchronous batch API for every row; collect results with "
            "run batch-collect. Exits 1 if the batch is refused or may not have arrived."
        ),
    ),
    yes: bool = typer.Option(
        False, "--yes", help="Grant permission to execute provider requests; required headlessly."
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Save a local preview without writing run artifacts or spending."
    ),
    show_row: str | None = SHOW_ROW,
) -> None:
    """Start production work; --dry-run saves only a local preview."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "run.start")
    plan = app_call(
        output,
        lambda: runs.plan_run_start(
            runs.StartRunRequest(context.workspace_root, project, recipe, limit, batch)
        ),
    )
    shown = output.shown_requests(plan, show_row)
    if dry_run:
        plan = output.save_preview(plan)
    output.plan(plan, title="GenMaster · Run Preview", shown=shown)
    if dry_run:
        output.result(DryRunResult(), title="GenMaster · Dry Run")
        return
    if plan.existing_run_root is not None:
        output.result(_run_execution(output, plan), title="GenMaster · Existing Run")
        return
    if not require_permission(
        output,
        granted=yes,
        prompt=f"Run {plan.invocation_job_count} jobs?",
        flag="--yes",
    ):
        output.result(ExecutionCancelledResult(), title="GenMaster · Run")
        return
    if not yes:
        plan = runs.approve_interactively(plan)
    result = _run_execution(output, plan)
    _execution_result(output, result, title="GenMaster · Production Result")


@run_app.command(
    name="one-shot",
    epilog=(
        "\b\nExamples:\n"
        "  genmaster run one-shot --data source.csv --recipe-name summary "
        "--prompt-mode default --prompt-instructions system.txt --field title "
        "--no-structured-output --api-key-env GEMINI_API_KEY --limit 2 --dry-run\n"
        "  After approval, use the printed plan ID:\n"
        "  genmaster run apply --id ID --yes"
    ),
)
def one_shot(
    ctx: typer.Context,
    data: Path = typer.Option(
        ...,
        "--data",
        metavar="FILE",
        help="Excel (.xlsx) or CSV file to run; normal project/run artifacts are still created.",
    ),
    sheet: str | None = SHEET,
    recipe_name: str = typer.Option(
        ..., "--recipe-name", metavar="NAME", help="Name for the generated recipe."
    ),
    prompt_mode: str = recipe_options.PROMPT_MODE,
    prompt_instructions: Path | None = recipe_options.PROMPT_INSTRUCTIONS,
    prompt_user: Path | None = recipe_options.PROMPT_USER,
    field: list[str] | None = recipe_options.FIELD,
    attachment_field: list[str] | None = recipe_options.ATTACHMENT_FIELD,
    provider_options_field: str | None = recipe_options.PROVIDER_OPTIONS_FIELD,
    structured_output: bool = recipe_options.STRUCTURED_OUTPUT,
    schema: Path | None = recipe_options.SCHEMA,
    schema_mode: str = recipe_options.SCHEMA_MODE,
    api_format: str = recipe_options.API_FORMAT,
    model: str | None = recipe_options.MODEL,
    base_url: str | None = recipe_options.BASE_URL,
    api_key_env: str | None = recipe_options.API_KEY_ENV,
    max_output_tokens: int | None = recipe_options.MAX_OUTPUT_TOKENS,
    thinking_level: str | None = recipe_options.THINKING_LEVEL,
    media_resolution: str | None = recipe_options.MEDIA_RESOLUTION,
    concurrency: int = recipe_options.CONCURRENCY,
    retry_count: int = recipe_options.RETRY_COUNT,
    timeout_seconds: int = recipe_options.TIMEOUT_SECONDS,
    extra_body: list[str] | None = recipe_options.EXTRA_BODY,
    extra_body_file: list[Path] | None = recipe_options.EXTRA_BODY_FILE,
    strict_schema: bool = recipe_options.STRICT_SCHEMA,
    limit: int | None = typer.Option(
        None,
        "--limit",
        metavar="N",
        help=("Send the first N source rows; freeze all rows and leave the rest pending. "
              "Not with --batch."),
    ),
    batch: bool = typer.Option(
        False,
        "--batch",
        help=(
            "Use Gemini's asynchronous batch API; requires no media resolution. "
            "Collect with run batch-collect. Exits 1 if the batch is refused or may not have "
            "arrived."
        ),
    ),
    yes: bool = typer.Option(
        False, "--yes", help="Grant permission to execute provider requests; required headlessly."
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Save a local preview without writing run artifacts or spending."
    ),
    show_row: str | None = SHOW_ROW,
) -> None:
    """Run one table while creating normal project, recipe, run, job, and attempt artifacts."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "run.one-shot")
    request = runs.OneShotRunRequest(
        workspace_root=context.workspace_root,
        data_path=data,
        recipe_name=recipe_name,
        batch=batch,
        limit=limit,
        definition=RecipeDefinition(
            prompt_mode=cast(PromptMode, prompt_mode),
            prompt_paths=app_call(
                output,
                lambda: recipes.prompt_paths_for_roles(
                    prompt_mode, prompt_instructions, prompt_user
                ),
            ),
            selected_fields=field or [],
            attachment_path_fields=attachment_field or [],
            provider_options_field=provider_options_field,
            structured_output=structured_output,
            schema_path=schema,
            schema_mode=cast(SchemaMode, schema_mode),
            api_format=cast(ApiFormat, api_format),
            model=model,
            base_url=base_url,
            api_key_env=api_key_env,
            max_output_tokens=max_output_tokens,
            thinking_level=thinking_level,
            media_resolution=media_resolution,
            concurrency=concurrency,
            retry_count=retry_count,
            timeout_seconds=timeout_seconds,
            strict_schema=strict_schema,
            extra_body=app_call(
                output, lambda: recipe_options.parse_extras(extra_body, extra_body_file)
            )
            or {},
        ),
    )
    plan = with_sheet(
        output, sheet, lambda sheet: runs.plan_one_shot(replace(request, sheet=sheet))
    )
    shown = output.shown_requests(plan, show_row)
    if dry_run:
        plan = output.save_preview(plan)
    output.plan(plan, title="GenMaster · One-shot Preview", shown=shown)
    if dry_run:
        output.result(DryRunResult(), title="GenMaster · Dry Run")
        return
    if plan.existing_run_root is not None:
        output.result(
            app_call(output, lambda: runs.execute_one_shot(plan)), title="GenMaster · Existing Run"
        )
        return
    if not require_permission(
        output,
        granted=yes,
        prompt=f"Run {plan.row_count} jobs?",
        flag="--yes",
    ):
        output.result(ExecutionCancelledResult(), title="GenMaster · One-shot")
        return
    if not yes:
        plan = runs.approve_interactively(plan)
    writer = output.writer
    if writer is not None:
        result = app_call(
            output,
            lambda: runs.execute_one_shot(plan, writer.progress),
        )
    else:
        progress = RunProgressRenderer(
            ProgressDisplayContext(
                project_name=plan.project_name,
                run_type="one-shot",
                run_name=plan.run_name,
                recipe_names=(plan.recipe_name,),
                total_jobs=plan.row_count,
                log_path=plan.log_path,
            )
        )
        with progress:
            result = app_call(output, lambda: runs.execute_one_shot(plan, progress))
    _execution_result(output, result, title="GenMaster · One-shot Result")


@run_app.command(name="list", epilog="\b\nExamples:\n  genmaster run list demo")
def list_runs(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project whose production runs to list."),
) -> None:
    """List production runs in a project."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "run.list")
    result = app_call(output, lambda: runs.list_runs(context.workspace_root, project))
    empty = "No runs yet."
    if not result and (samples := runs.count_sample_runs(context.workspace_root, project)):
        empty = f"No full runs yet. {samples} sample {'run' if samples == 1 else 'runs'}."
    output.collection(list(result), title="GenMaster · Runs", empty=empty)


@run_app.command(epilog="\b\nExamples:\n  genmaster run status demo run-20260830")
def status(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project containing the run."),
    run: str = typer.Argument(..., help="Run name or unique label."),
    watch: bool = typer.Option(
        False, "--watch", help="Redraw local status every second until Ctrl-C; needs a terminal."
    ),
) -> None:
    """Show a production or sample run's local state without contacting the provider."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "run.status")
    if watch:
        if context.no_input or not interaction.stdout_is_terminal():
            output.fail(
                runs.AppError(
                    "invalid_request",
                    "Status watching is for a human to observe. Headless callers "
                    "run status on their own interval.",
                )
            )
        from genmaster.cli.watch import watch_status

        watch_status(
            lambda: app_call(
                output,
                lambda: runs.show_run_status(runs.RunRequest(context.workspace_root, project, run)),
            )
        )
        return
    result = app_call(
        output,
        lambda: runs.show_run_status(runs.RunRequest(context.workspace_root, project, run)),
    )
    output.result(result, title="GenMaster · Run Status")


@run_app.command(
    epilog=(
        "\b\nExamples:\n"
        "  genmaster run batch-collect demo run-20260830\n"
        "  genmaster --output jsonl --no-input run batch-collect demo run-20260830 --wait"
    )
)
def batch_collect(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project containing the run."),
    run: str = typer.Argument(..., help="Run name or unique label."),
    wait: bool = typer.Option(
        False,
        "--wait",
        help=(
            "Poll until the batch is collected, ends or needs your attention. "
            "Exits 0 only when it was collected."
        ),
    ),
    timeout_minutes: float | None = typer.Option(
        None,
        "--timeout-minutes",
        help=(
            "Bound --wait polling to this many minutes; timeout retains provider ownership. "
            "Omit for unbounded waiting. An in-flight SDK call uses its transport timeout."
        ),
    ),
) -> None:
    """Fetch and collect existing Gemini batch work; never submit or generate.

    Exits 1 when the provider could not be asked, the results could not be saved, or the
    batch ended without results. A batch that has not ended exits 0 without --wait.
    """
    context = invocation_context(ctx)
    output = CommandOutput(context, "run.batch-collect")
    callback = output.writer.progress if output.writer is not None else render_batch_wait_event
    result = app_call(
        output,
        lambda: runs.collect_run_batch(
            runs.RunRequest(context.workspace_root, project, run),
            wait_callback=callback if wait else None,
            timeout_minutes=timeout_minutes,
        ),
    )
    output.result(result, title="GenMaster · Batch Collection")
    if result.collection_fell_short:
        raise typer.Exit(code=1)


@run_app.command(
    epilog=(
        "\b\nExamples:\n  genmaster run inspect demo run-20260830 --job 0001\n"
        "  genmaster run inspect demo run-20260830 --answers\n"
        "  genmaster run inspect demo run-20260830 --answers --source-column title"
    )
)
def inspect(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project containing the run."),
    run: str = typer.Argument(..., help="Run name or unique label."),
    job: str | None = typer.Option(
        None, "--job", metavar="JOB", help="Inspect one job id instead of the whole run."
    ),
    show_answers: bool = typer.Option(
        False,
        "--answers",
        help=(
            "Show responses beside their rows instead: the first 20, or one in full with --job. "
            "JSONL has every row that was sent. It prints your data."
        ),
    ),
    source_column: list[str] | None = typer.Option(
        None,
        "--source-column",
        metavar="COLUMN",
        help=(
            "Repeatable source column to show, with --answers or --job. Without it, every column "
            "is shown. A response or an error can still quote the others."
        ),
    ),
) -> None:
    """Inspect one production or sample run, one of its jobs, or its responses."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "run.inspect")
    request = runs.InspectRunRequest(
        context.workspace_root, project, run, job, source_columns=source_column or None
    )
    if show_answers:
        view = app_call(output, lambda: answers.show_answers(request))
        output.result(view, title="GenMaster · Responses")
        return
    result = app_call(output, lambda: runs.inspect_run(request))
    output.result(result, title="GenMaster · Run Inspection")


@run_app.command(
    epilog=(
        "\b\nExamples:\n"
        "  genmaster run resume demo run-20260830 --scope unfinished --dry-run\n"
        "  genmaster run resume demo run-20260830 --job 0007 --dry-run\n"
        "  genmaster run resume demo run-20260830 --abandon-batch --dry-run\n"
        "  After approval of the preview and any required attestation:\n"
        "  genmaster run apply --id ID --yes"
    )
)
def resume(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project containing the run."),
    run: str = typer.Argument(..., help="Run name or unique label."),
    scope: Literal["unfinished", "pending"] = typer.Option(
        "unfinished",
        "--scope",
        metavar="{unfinished|pending}",
        help=(
            "Select unresolved work: unfinished or pending. Resolved jobs require "
            "--rerun-resolved."
        ),
    ),
    limit: int | None = typer.Option(
        None, "--limit", metavar="N", min=1, help="Bound this invocation to at most N jobs."
    ),
    job: list[str] | None = typer.Option(
        None, "--job", metavar="JOB", help=(
            "Repeatable job id; narrows the selection to these jobs. --scope still applies."
        ),
    ),
    rerun_resolved: bool = typer.Option(
        False,
        "--rerun-resolved",
        help=(
            "Also replay completed, accepted, or skipped jobs, whatever the scope; can bill again. "
            "Execution still requires --yes."
        ),
    ),
    abandon_batch: bool = typer.Option(
        False,
        "--abandon-batch",
        help=(
            "Give up a Gemini batch that GenMaster cannot confirm, find or collect, so that "
            "its rows can be sent and paid for again. The preview shows the statement you "
            "agree to, and sending needs --yes. If the submission was never confirmed, first "
            "check in Google's console that no batch has the name the preview shows."
        ),
    ),
    timeout_seconds: int | None = typer.Option(
        None,
        "--timeout-seconds",
        metavar="N",
        min=1,
        max=recipes.MAX_TIMEOUT_SECONDS,
        help=(
            "How long this resume waits for each response, in seconds; omit to wait as long as the "
            "run's recipe says. The run keeps its recipe."
        ),
    ),
    yes: bool = typer.Option(
        False, "--yes", help="Grant permission to execute provider requests; required headlessly."
    ),
    dry_run: bool = typer.Option(
        False, "--dry-run", help="Save a local resume preview without writing attempts or spending."
    ),
    show_row: str | None = SHOW_ROW,
) -> None:
    """Execute selected jobs of a production run; --dry-run saves only a local preview.

    Exits 1 when it sends a batch that is refused or may not have arrived.
    """
    context = invocation_context(ctx)
    output = CommandOutput(context, "run.resume")
    plan = app_call(
        output,
        lambda: runs.plan_resume(
            runs.ResumeRunRequest(
                context.workspace_root,
                project,
                run,
                scope=scope,
                limit=limit,
                job_ids=job,
                rerun_resolved=rerun_resolved,
                abandon_batch=abandon_batch,
                timeout_seconds=timeout_seconds,
            )
        ),
    )
    shown = output.shown_requests(plan, show_row)
    if dry_run:
        plan = output.save_preview(plan)
    output.plan(plan, title="GenMaster · Resume Preview", shown=shown)
    if not plan.target_job_ids and plan.batch_action is None:
        output.result(
            app_call(
                output,
                lambda: runs.empty_resume_preview(plan) if dry_run else runs.execute_resume(plan),
            ),
            title="GenMaster · No Resume Targets",
        )
        return
    if dry_run:
        output.result(DryRunResult(), title="GenMaster · Dry Run")
        return
    if plan.batch_action == "abandon" and not yes:
        output.fail(
            runs.AppError(
                runs.INVALID_REQUEST,
                "--abandon-batch requires --yes as explicit attestation: "
                + (plan.abandonment_attestation or ""),
            )
        )
    prompt = plan.abandonment_attestation or _resume_consent_prompt(plan)
    if not require_permission(
        output,
        granted=yes,
        prompt=prompt,
        flag="--yes",
    ):
        output.result(ExecutionCancelledResult(), title="GenMaster · Resume")
        return
    if not yes:
        plan = runs.approve_interactively(plan)
    writer = output.writer
    if writer is not None:
        result = app_call(output, lambda: runs.execute_resume(plan, writer.progress))
    else:
        progress = RunProgressRenderer(
            ProgressDisplayContext(
                project_name=project,
                run_type="resume",
                run_name=plan.run_name,
                recipe_names=(plan.recipe_name,),
                total_jobs=len(plan.target_job_ids),
                log_path=plan.log_path,
            )
        )
        with progress:
            result = app_call(output, lambda: runs.execute_resume(plan, progress))
    _execution_result(output, result, title="GenMaster · Resume Result")


def _resume_consent_prompt(plan: runs.ResumeRunPlan) -> str:
    count = len(plan.target_job_ids)
    noun = "job" if count == 1 else "jobs"
    risk_count = plan.possibly_billed_count
    risk_noun = "job" if risk_count == 1 else "jobs"
    prompt = f"Resume {count} {noun}? {risk_count} {risk_noun} may already have cost money."
    if plan.failure_reason_counts:
        reasons = ", ".join(
            f"{reason.replace('_', ' ')}: {count}"
            for reason, count in sorted(plan.failure_reason_counts.items())
        )
        prompt += f" Last failure reasons: {reasons}."
    return prompt


@run_app.command(
    epilog=(
        "\b\nExamples:\n"
        "  genmaster run accept demo run-20260830 0001 attempt_001 "
        "--reason 'validated manually'"
    )
)
def accept(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project containing the run."),
    run: str = typer.Argument(..., help="Run name or unique label."),
    job: str = typer.Argument(..., help="Job id whose attempt to select."),
    attempt: str = typer.Argument(..., help="Immutable attempt id to select."),
    reason: str = typer.Option(
        ..., "--reason", metavar="TEXT", help="Operator reason recorded with the selection."
    ),
) -> None:
    """Accept one immutable attempt as a production job's selected output.

    It sends nothing, and brings back a skipped job. Structured output that failed its
    check cannot be accepted, whatever the reason.
    """
    context = invocation_context(ctx)
    output = CommandOutput(context, "run.accept")
    result = app_call(
        output,
        lambda: runs.accept_attempt(
            runs.AcceptAttemptRequest(context.workspace_root, project, run, job, attempt, reason)
        ),
    )
    output.result(result, title="GenMaster · Accepted Output")


@run_app.command(
    epilog="\b\nExamples:\n  genmaster run skip demo run-20260830 0001 --reason 'not applicable'"
)
def skip(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project containing the run."),
    run: str = typer.Argument(..., help="Run name or unique label."),
    job: str = typer.Argument(..., help="Job id to skip."),
    reason: str = typer.Option(
        ..., "--reason", metavar="TEXT", help="Operator reason recorded for the skipped job."
    ),
) -> None:
    """Skip one production-run job with an operator reason, at once and without asking."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "run.skip")
    result = app_call(
        output,
        lambda: runs.skip_job(
            runs.SkipJobRequest(context.workspace_root, project, run, job, reason)
        ),
    )
    output.result(result, title="GenMaster · Skipped Job")


@run_app.command(
    epilog=(
        "\b\nExamples:\n"
        "  genmaster run export demo run-20260830\n"
        "  genmaster run export demo run-20260830 --allow-partial "
        "--display-name abstract=Abstract"
    )
)
def export(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project containing the run."),
    run: str = typer.Argument(..., help="Run name or unique label."),
    format: runs.ExportFormat = typer.Option(
        runs.ExportFormat.XLSX,
        "--format",
        help=(
            "Export artifact format; selection and readiness rules are the same for all formats. "
            "Text that begins like a formula is safe to open in xlsx, and csv leaves it to the "
            "spreadsheet."
        ),
    ),
    allow_partial: bool = typer.Option(
        False,
        "--allow-partial",
        help=(
            "Export while rows are pending or failed; the file says so on each of them. Without "
            "it, a terminal asks and a script is refused."
        ),
    ),
    answered_only: bool = typer.Option(
        False,
        "--answered-only",
        help="Write only the rows that have a response, and no genmaster_status column.",
    ),
    source_column: list[str] | None = typer.Option(
        None, "--source-column", metavar="COLUMN", help="Repeatable source column to include."
    ),
    generated_column: list[str] | None = typer.Option(
        None, "--generated-column", metavar="COLUMN", help="Repeatable generated column to include."
    ),
    column_order: list[str] | None = typer.Option(
        None, "--column-order", metavar="COLUMN", help="Repeatable output column order."
    ),
    display_name: list[str] | None = typer.Option(
        None,
        "--display-name",
        metavar="COLUMN=NAME",
        help="Repeatable output header rename in COLUMN=NAME form.",
    ),
    save_override: bool = typer.Option(
        False,
        "--save-override",
        help="Save these selections for later exports of this run only.",
    ),
) -> None:
    """Export a production run's selected outputs, with explicit permission for partial data."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "run.export")
    display_names = None
    if display_name is not None:
        display_names = app_call(
            output,
            lambda: runs.read_display_names(
                runs.RunRequest(context.workspace_root, project, run), display_name
            ),
        )
    request = runs.ExportRunRequest(
        context.workspace_root,
        project,
        run,
        allow_partial,
        source_column,
        generated_column,
        column_order,
        display_names,
        save_override,
        format.value,
        answered_only,
    )
    try:
        result = runs.export_run(request)
    except runs.AppError as error:
        if error.code != runs.PARTIAL_EXPORT_REQUIRED or output.headless:
            output.fail(error)
        counts = error.details
        if not typer.confirm(
            f"{counts['export_ready_jobs']} of {counts['required_jobs']} rows have a response; "
            f"{counts['pending_jobs']} are pending and {counts['failed_jobs']} failed. "
            f"Export {'only the rows with a response' if answered_only else 'every row'}?",
            default=False,
        ):
            output.result(ExecutionCancelledResult(), title="GenMaster · Export")
            return
        result = app_call(output, lambda: runs.export_run(replace(request, allow_partial=True)))
    output.result(result, title="GenMaster · Export Result")


@run_app.command(epilog="\b\nExamples:\n  genmaster run label demo run-20260830 final")
def label(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project containing the run."),
    run: str = typer.Argument(..., help="Run name to label."),
    label: str = typer.Argument(..., help="Human-readable label; duplicates are allowed."),
) -> None:
    """Set a human label on a production run for later selection."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "run.label")
    result = app_call(
        output,
        lambda: runs.label_run(runs.LabelRunRequest(context.workspace_root, project, run, label)),
    )
    output.result(result, title="GenMaster · Run Label")


@run_app.command(name="stop", epilog="\b\nExamples:\n  genmaster run stop demo run-20260830")
def stop(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project containing the run."),
    run: str = typer.Argument(..., help="Run name or unique label."),
) -> None:
    """Drain a run's local synchronous generation and wait for its lock to release."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "run.stop")
    result = app_call(
        output, lambda: runs.stop_run(runs.RunRequest(context.workspace_root, project, run))
    )
    output.result(result, title="GenMaster · Run Stop")
