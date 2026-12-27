"""Atomic sample-set and sample execution commands."""

from __future__ import annotations

import typer

from genmaster.app import runs, samples
from genmaster.cli.commands._shared import (
    SHOW_ROW,
    CommandOutput,
    app_call,
    invocation_context,
    require_permission,
)
from genmaster.cli.help import Commands
from genmaster.cli.progress import ProgressDisplayContext, RunProgressRenderer
from genmaster.cli.results import DryRunResult, ExecutionCancelledResult

sample_set_app = typer.Typer(
    cls=Commands, help="Create and inspect locked sample sets.", no_args_is_help=True
)
sample_app = typer.Typer(
    cls=Commands, help="Run and compare samples.", no_args_is_help=True
)


@sample_set_app.command(
    name="create",
    epilog="\b\nExamples:\n  genmaster sample-set create demo baseline --rows 10 --seed 42",
)
def create_sample_set(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project whose source rows to select."),
    name: str = typer.Argument(..., help="New sample-set name."),
    rows: int | None = typer.Option(
        None,
        "--rows",
        metavar="N",
        help="Select exactly N rows; mutually exclusive with --percent.",
    ),
    percent: float | None = typer.Option(
        None,
        "--percent",
        metavar="PERCENT",
        help="Select PERCENT of rows (0 < PERCENT <= 100); mutually exclusive with --rows.",
    ),
    seed: int | None = typer.Option(
        None, "--seed", metavar="N", help="Seed row selection for reproducible samples."
    ),
) -> None:
    """Create one durable locked row selection using exactly one selection mode."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "sample-set.create")
    request = samples.CreateSampleSetRequest(
        context.workspace_root, project, name, rows=rows, percent=percent, seed=seed
    )
    result = app_call(output, lambda: samples.create_sample_set(request))
    size = result.manifest.selected_row_count
    made = f"Sample set {result.sample_set_name} is saved, with {size} rows."
    output.result(result, title="Sample set created", said=(made, "success"))


@sample_set_app.command(name="list", epilog="\b\nExamples:\n  genmaster sample-set list demo")
def list_sample_sets(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project whose sample sets to list."),
) -> None:
    """List locked sample sets in a project."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "sample-set.list")
    result = app_call(output, lambda: samples.list_sample_sets(context.workspace_root, project))
    output.collection(list(result), title="Sample sets")


@sample_set_app.command(
    name="show", epilog="\b\nExamples:\n  genmaster sample-set show demo baseline"
)
def show_sample_set(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project that owns the sample set."),
    name: str = typer.Argument(..., help="Sample-set name to inspect."),
) -> None:
    """Show a locked sample set's size and files; --output jsonl adds which rows it holds."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "sample-set.show")
    result = app_call(
        output, lambda: samples.show_sample_set(context.workspace_root, project, name)
    )
    output.result(result, title="Sample set")


@sample_app.command(
    name="run",
    epilog=(
        "\b\nExamples:\n"
        "  genmaster sample run demo --sample-set baseline --recipe summary --dry-run\n"
        "  After approval, use the printed plan ID:\n"
        "  genmaster run apply --id ID --yes"
    ),
)
def run_sample(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project to sample."),
    sample_set: str | None = typer.Option(
        None,
        "--sample-set",
        metavar="NAME",
        help=(
            "Sample set to use. Without it, the project's default, or its only sample set."
        ),
    ),
    recipe: list[str] | None = typer.Option(
        None,
        "--recipe",
        metavar="NAME",
        help=(
            "Recipe to run; repeat it to compare several. Without it, the project's default "
            "recipe, or the newest if no default is set."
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
    """Plan and execute bounded sample generation; --dry-run saves only a local preview."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "sample.run")
    request = samples.SampleRunRequest(
        workspace_root=context.workspace_root,
        project_name=project,
        sample_set_name=sample_set,
        recipe_names=recipe,
    )
    plan = app_call(output, lambda: samples.plan_sample_run(request))
    shown = output.shown_requests(plan, show_row)
    if dry_run:
        plan = output.save_preview(plan)
    output.plan(plan, title="Sample preview", shown=shown)
    if dry_run:
        output.result(DryRunResult(), title="Dry run")
        return
    if not require_permission(
        output,
        granted=yes,
        prompt=f"Run {plan.total_jobs} sample jobs?",
        flag="--yes",
    ):
        output.result(ExecutionCancelledResult(), title="Sample")
        return

    if not yes:
        from genmaster.app.runs import approve_interactively

        plan = approve_interactively(plan)
    if output.writer is not None:
        callback = output.writer.progress
        result = app_call(
            output,
            lambda: samples.execute_sample_run(plan, progress_callback=callback),
        )
    else:
        progress = RunProgressRenderer(
            ProgressDisplayContext(
                project_name=plan.project_name,
                run_type="sample",
                run_name="sample-plan",
                recipe_names=tuple(plan.recipe_names),
                total_jobs=plan.total_jobs,
                log_path=runs.default_run_log_path(plan.run_artifacts_destination),
            )
        )
        with progress:
            result = app_call(
                output,
                lambda: samples.execute_sample_run(plan, progress_callback=progress),
            )
    output.result(result, title="Sample result")


@sample_app.command(
    epilog="\b\nExamples:\n  genmaster sample compare demo --run summary-sample --run review-sample"
)
def compare(
    ctx: typer.Context,
    project: str = typer.Argument(..., help="Project containing the sample runs."),
    run: list[str] = typer.Option(
        ...,
        "--run",
        metavar="NAME",
        help="Repeatable sample-run name; provide the runs to compare.",
    ),
) -> None:
    """Compare two or more existing sample runs and write a workbook."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "sample.compare")
    result = app_call(
        output,
        lambda: samples.compare_sample_runs(
            samples.CompareSampleRunsRequest(context.workspace_root, project, run)
        ),
    )
    output.result(result, title="Sample comparison")
