"""Terminal-independent sample-set, sample-run, and comparison use cases."""

from __future__ import annotations

from contextlib import nullcontext
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path
from typing import cast

from genmaster.app import plans
from genmaster.app.errors import (
    INVALID_REQUEST,
    RECIPE_NOT_FOUND,
    RUN_NOT_FOUND,
    SAMPLE_SET_ALREADY_EXISTS,
    SAMPLE_SET_NOT_FOUND,
    AppError,
)
from genmaster.app.projects import (
    _existing_workspace_project_root,
    credential_source,
    is_credential_configured,
)
from genmaster.app.request_preview import (
    UnsendableRow,
    frozen_recipe_request_preview,
    live_recipe_request_preview,
    rows_to_send,
)
from genmaster.app.runs import (
    _EXPECTED_OPERATION_ERRORS,
    AttachmentForecast,
    ExecutionProgressCallback,
    _approved_rows,
    _attachment_forecast,
    _execution_progress_callback,
    _expected_app_error,
    _frozen_prompt_roles,
    _prepare_run_execution,
    _source_rows_for_plan,
    project_inputs,
    verify_generation_preflight,
)
from genmaster.csv_input import read_csv_headers
from genmaster.io import utc_now
from genmaster.project.models import RecipeGenerationConfig, SampleSetManifest
from genmaster.project.paths import ProjectPaths, read_json_file
from genmaster.project.sample_sets import (
    SampleSetCreateRequest as StoredSampleSetCreateRequest,
)
from genmaster.project.sample_sets import create_sample_set as create_stored_sample_set
from genmaster.project.sample_sets import list_sample_sets as list_sample_set_names
from genmaster.project.sample_sets import load_sample_set, preview_sample_set_selection
from genmaster.project.service import (
    load_project_config,
    load_recipe_config,
    recipe_prompt_fields,
    recipe_prompt_roles,
    resolve_recipe_selection,
    resolve_sample_set_selection,
    validate_recipe_for_run,
)
from genmaster.prompts import PromptRoles
from genmaster.providers.provider_options import validate_recipe_provider_options
from genmaster.providers.registry import resolve_generation_endpoint
from genmaster.runs import service as run_service
from genmaster.runs.compare import compare_sample_runs as write_sample_comparison
from genmaster.runs.execute import ProgressCallback, RunProgressEvent, execute_run
from genmaster.runs.inspect import resolve_run_log_path
from genmaster.runs.locking import project_mutation_lock
from genmaster.runs.models import RunManifest
from genmaster.runs.state import load_run_recipe_configs
from genmaster.runs.stopping import current_stop, stopping_scope
from genmaster.runs.storage import RunPaths, read_run_record, snapshot_read_operation
from genmaster.suggest import command
from genmaster.types import SchemaMode


@dataclass(frozen=True)
class CreateSampleSetRequest:
    workspace_root: Path
    project_name: str
    sample_set_name: str
    rows: int | None = None
    percent: float | None = None
    seed: int | None = None


@dataclass(frozen=True)
class SampleSetPlan:
    project_name: str
    sample_set_name: str
    selection_mode: str
    selected_row_count: int
    selected_row_indices: list[int]
    seed: int | None
    artifact_destination: Path


@dataclass(frozen=True)
class SampleSetSummary:
    sample_set_name: str
    selection_mode: str
    selected_row_count: int


@dataclass(frozen=True)
class SampleSetView:
    project_name: str
    sample_set_name: str
    sample_set_root: Path
    subset_path: Path
    manifest: SampleSetManifest


@dataclass(frozen=True)
class SampleRunRequest:
    workspace_root: Path
    project_name: str
    sample_set_name: str | None = None
    recipe_names: list[str] | None = None
    plan_id: str | None = field(default=None, kw_only=True)


@dataclass(frozen=True)
class SampleRecipePlan:
    recipe_name: str
    generation: RecipeGenerationConfig
    structured_output: bool
    schema_mode: SchemaMode = field(kw_only=True)
    attachment_path_fields: list[str]
    attachment_forecast: AttachmentForecast | None
    provider_options_field: str | None = None
    # Presence only, never the value.
    credential_configured: bool = False
    credential_source: str | None = None
    # False on applied-plan recovery, which sends nothing and never looks the key up.
    credential_checked: bool = True
    # What the recipe renders into each request, so data transfer is approved from the plan.
    prompt_mode: str | None = None
    selected_fields: list[str] = field(default_factory=list)
    prompt_roles: PromptRoles | None = None
    # The exact request fields this recipe sends (wire-path projection; see
    # ProductionRecipePlan in app/runs.py).
    request_fields: list[str] = field(default_factory=list)
    # Sourced OpenAI strict-subset findings; these never block local schema admission.
    schema_warnings: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class SampleRunPlan:
    project_root: Path
    project_name: str
    source_file: str
    sample_set_name: str
    recipe_names: list[str]
    recipes: list[SampleRecipePlan]
    planned_run_names: dict[str, str]
    selected_row_count: int
    total_jobs: int
    structured_outputs: dict[str, bool]
    compare_destination: Path | None
    run_artifacts_destination: Path
    sample_set_message: str
    recipe_message: str | None
    # Rows this preview would send that will fail first, and cost nothing.
    unsendable_rows: list[UnsendableRow] = field(default_factory=list)
    # The preview was applied before: this describes that work, and applying it sends nothing.
    applied: bool = False
    plan_id: str | None = None
    plan_path: Path | None = None
    execution_line: str | None = None
    approval: dict | None = None


@dataclass(frozen=True)
class SampleRunItem:
    run_name: str
    recipe_name: str
    selected_row_count: int
    job_counts: dict[str, int]
    run_path: Path
    log_path: Path
    execution_stop: dict | None = None


@dataclass(frozen=True)
class SampleRunResult:
    project_name: str
    sample_set_name: str
    runs: list[SampleRunItem]
    comparison_root: Path | None
    comparison_path: Path | None
    request_reused: bool = False
    shortened_cells: int = 0
    cleaned_cells: int = 0


@dataclass(frozen=True)
class CompareSampleRunsRequest:
    workspace_root: Path
    project_name: str
    run_names: list[str]


@dataclass(frozen=True)
class ComparisonResult:
    project_name: str
    run_names: list[str]
    comparison_root: Path
    workbook_path: Path
    # Cells cut to Excel's length limit, and cells stripped of control characters.
    shortened_cells: int = 0
    cleaned_cells: int = 0


def preview_sample_set(request: CreateSampleSetRequest) -> SampleSetPlan:
    """Preview locked row selection without writing a sample-set artifact."""

    project_root = _existing_workspace_project_root(request.workspace_root, request.project_name)
    try:
        preview = preview_sample_set_selection(
            project_root=project_root,
            row_count=request.rows,
            percent=request.percent,
            seed=request.seed,
        )
        sample_set_root = ProjectPaths.for_root(project_root).sample_set_root(
            request.sample_set_name
        )
    except ValueError as exc:
        raise AppError(INVALID_REQUEST, str(exc)) from exc
    if sample_set_root.exists():
        raise AppError(
            SAMPLE_SET_ALREADY_EXISTS,
            f"Sample set {request.sample_set_name!r} already exists.",
            details={"project": request.project_name, "sample_set": request.sample_set_name},
        )
    return SampleSetPlan(
        project_name=request.project_name,
        sample_set_name=request.sample_set_name,
        selection_mode=preview.selection_mode,
        selected_row_count=preview.selected_row_count,
        selected_row_indices=preview.selected_row_indices,
        seed=request.seed,
        artifact_destination=sample_set_root,
    )


def create_sample_set(request: CreateSampleSetRequest) -> SampleSetView:
    """Create one durable locked sample selection."""

    plan = preview_sample_set(request)
    project_root = _existing_workspace_project_root(request.workspace_root, request.project_name)
    try:
        create_stored_sample_set(
            StoredSampleSetCreateRequest(
                project_root=project_root,
                sample_set_name=request.sample_set_name,
                row_count=request.rows,
                percent=request.percent,
                seed=request.seed,
            )
        )
    except ValueError as exc:
        if plan.artifact_destination.exists():
            raise AppError(
                SAMPLE_SET_ALREADY_EXISTS,
                str(exc),
                details={
                    "project": request.project_name,
                    "sample_set": request.sample_set_name,
                },
            ) from exc
        raise AppError(INVALID_REQUEST, str(exc)) from exc
    return show_sample_set(request.workspace_root, request.project_name, plan.sample_set_name)


def list_sample_sets(workspace_root: Path, project: str) -> list[SampleSetSummary]:
    project_root = _existing_workspace_project_root(workspace_root, project)
    return [
        _sample_set_summary(load_sample_set(project_root, name))
        for name in list_sample_set_names(project_root)
    ]


def show_sample_set(workspace_root: Path, project: str, name: str) -> SampleSetView:
    project_root = _existing_workspace_project_root(workspace_root, project)
    try:
        sample_set_root = ProjectPaths.for_root(project_root).sample_set_root(name)
    except ValueError as exc:
        raise AppError(INVALID_REQUEST, str(exc)) from exc
    if not (sample_set_root / "sample_set.yaml").exists():
        candidates = list_sample_set_names(project_root)
        raise AppError(
            SAMPLE_SET_NOT_FOUND,
            f"Sample set {name!r} does not exist in project {project!r}.",
            details={
                "project": project,
                "sample_set": name,
                "candidates": candidates,
                "candidate_count": len(candidates),
            },
        )
    manifest = load_sample_set(project_root, name)
    return SampleSetView(
        project_name=project,
        sample_set_name=manifest.name,
        sample_set_root=sample_set_root,
        subset_path=sample_set_root / "subset.csv",
        manifest=manifest,
    )


@snapshot_read_operation()
def plan_sample_run(request: SampleRunRequest) -> SampleRunPlan:
    """Resolve sample selectors and return a pure multi-recipe execution plan."""

    try:
        receipt = plans.lookup(request, "sample.run")
        if receipt:
            return _replayed_sample_plan(request, receipt)
    except ValueError as exc:
        raise _expected_app_error(exc) from exc
    project_root = _existing_workspace_project_root(request.workspace_root, request.project_name)
    try:
        sample_set_name, sample_set_message = resolve_sample_set_selection(
            project_root,
            requested_sample_set_name=request.sample_set_name,
        )
        sample_set_file = ProjectPaths.for_root(project_root).sample_set_file(sample_set_name)
        if not sample_set_file.exists():
            candidates = list_sample_set_names(project_root)
            raise AppError(
                SAMPLE_SET_NOT_FOUND,
                f"Sample set {sample_set_name!r} does not exist in project "
                f"{request.project_name!r}.",
                details={
                    "project": request.project_name,
                    "sample_set": sample_set_name,
                    "candidates": candidates,
                    "candidate_count": len(candidates),
                },
            )
        inputs = [*project_inputs(project_root), sample_set_file]
        before = plans.inputs_digest(*inputs)
        staying = plans.told_to_stay(request)
        sample_set = load_sample_set(project_root, sample_set_name)
        recipe_names, recipe_message = _resolve_recipe_names(project_root, request.recipe_names)
    except AppError:
        raise
    except ValueError as exc:
        message = str(exc)
        code = SAMPLE_SET_NOT_FOUND if "sample set" in message.lower() else INVALID_REQUEST
        raise AppError(code, message) from exc

    try:
        run_service.check_sample_set_is_current(project_root, sample_set)
    except ValueError as exc:
        raise AppError(INVALID_REQUEST, str(exc)) from exc

    duplicate_names = sorted({name for name in recipe_names if recipe_names.count(name) > 1})
    if duplicate_names:
        raise AppError(
            INVALID_REQUEST,
            f"Duplicate sample recipes are not allowed: {', '.join(duplicate_names)}",
            details={"recipes": duplicate_names},
        )

    recipe_plans: list[SampleRecipePlan] = []
    unsendable_rows: list[UnsendableRow] = []
    project_config = load_project_config(project_root)
    sample_rows = _source_rows_for_plan(project_root, sample_set.name)
    headers = read_csv_headers(ProjectPaths.for_root(project_root).source_csv)
    for recipe_name in recipe_names:
        try:
            recipe_file = ProjectPaths.for_root(project_root).recipe_config_file(recipe_name)
        except ValueError as exc:
            raise AppError(INVALID_REQUEST, str(exc)) from exc
        if not recipe_file.exists():
            candidates = sorted(
                path.name
                for path in ProjectPaths.for_root(project_root).recipes_dir.iterdir()
                if path.is_dir()
            )
            raise AppError(
                RECIPE_NOT_FOUND,
                f"Recipe {recipe_name!r} does not exist in project {request.project_name!r}.",
                details={
                    "project": request.project_name,
                    "recipe": recipe_name,
                    "candidates": candidates,
                    "candidate_count": len(candidates),
                },
            )
        try:
            config = load_recipe_config(project_root, recipe_name)
        except (FileNotFoundError, ValueError) as exc:
            raise AppError(
                INVALID_REQUEST,
                f"Recipe {recipe_name!r} does not exist in project {request.project_name!r}.",
                details={"project": request.project_name, "recipe": recipe_name},
            ) from exc
        try:
            validate_recipe_for_run(
                project_root,
                config,
                headers=headers,
                remedy=_new_sample_remedy(
                    project_config.project.name, sample_set.name, recipe_name
                ),
            )
        except _EXPECTED_OPERATION_ERRORS as exc:
            raise _expected_app_error(exc) from exc
        sending = rows_to_send(
            (
                (f"{number:04d}", recipe_name, row)
                for number, row in enumerate(sample_rows, start=1)
            ),
            {recipe_name: config},
            staying,
        )
        unsendable_rows.extend(sending.unsendable)
        going = sending.going_to(recipe_name)
        recipe_plans.append(
            SampleRecipePlan(
                recipe_name=recipe_name,
                generation=resolve_generation_endpoint(config.generation),
                structured_output=config.schema_config.structured_output,
                schema_mode=config.schema_config.schema_mode,
                attachment_path_fields=list(config.input.attachment_path_fields),
                attachment_forecast=_attachment_forecast(
                    going, config.input.attachment_path_fields
                ),
                provider_options_field=config.input.provider_options_field,
                credential_configured=is_credential_configured(
                    config.generation, env_path=project_root / ".env"
                ),
                credential_source=credential_source(
                    config.generation, env_path=project_root / ".env"
                ),
                prompt_mode=config.prompt.mode,
                selected_fields=recipe_prompt_fields(project_root, config),
                prompt_roles=recipe_prompt_roles(project_root, config),
                **live_recipe_request_preview(
                    project_root, config, rows=going, batch=False,
                ),
            )
        )

    name_suffix = _name_timestamp()
    previewed_names = plans.previewed(request, "planned_run_names") or {}
    planned_names = {
        recipe_name: previewed_names.get(recipe_name) or f"{recipe_name}-sample-{name_suffix}"
        for recipe_name in recipe_names
    }
    plan = SampleRunPlan(
        project_root=project_root,
        project_name=project_config.project.name,
        source_file=project_config.project.source_file,
        sample_set_name=sample_set.name,
        recipe_names=recipe_names,
        recipes=recipe_plans,
        planned_run_names=planned_names,
        selected_row_count=sample_set.selected_row_count,
        total_jobs=sample_set.selected_row_count * len(recipe_names),
        structured_outputs={
            recipe.recipe_name: recipe.structured_output for recipe in recipe_plans
        },
        compare_destination=project_root / "compare" if len(recipe_names) >= 2 else None,
        run_artifacts_destination=project_root / "runs",
        sample_set_message=sample_set_message,
        recipe_message=recipe_message,
        unsendable_rows=unsendable_rows,
    )
    try:
        intent = _sample_intent(plan)
        plans.refuse_changed_inputs(before, *inputs)
        return replace(
            plan, **plans.preview_fields(request, "sample.run", intent)
        )
    except ValueError as exc:
        raise _expected_app_error(exc) from exc


def _execute_sample_run_public(
    plan: SampleRunPlan,
    *,
    progress_callback: ExecutionProgressCallback | None = None,
) -> SampleRunResult:
    """Execute all planned recipes and keep each result paired with its paths."""

    try:
        return _execute_sample_run(plan, progress_callback=progress_callback)
    except _EXPECTED_OPERATION_ERRORS as exc:
        raise _expected_app_error(exc) from exc


def _execute_sample_run(
    plan: SampleRunPlan,
    *,
    progress_callback: ExecutionProgressCallback | None,
) -> SampleRunResult:
    """Execute after the public boundary has established error translation."""

    callback = _sample_progress_callback(
        total_jobs=plan.total_jobs,
        progress_callback=_execution_progress_callback("sample", progress_callback),
    )
    # Every selected recipe is preflighted before the first one spends: checking a later
    # recipe only when its turn arrives could already have spent on an earlier one.
    headers = read_csv_headers(ProjectPaths.for_root(plan.project_root).source_csv)
    for recipe in plan.recipes:
        validate_recipe_provider_options(
            generation=recipe.generation,
            structured_output=recipe.structured_output,
            schema_mode=recipe.schema_mode,
            provider_options_field=recipe.provider_options_field,
            headers=headers,
            remedy=_new_sample_remedy(
                plan.project_name, plan.sample_set_name, recipe.recipe_name
            ),
        )
        verify_generation_preflight(
            generation=recipe.generation,
            env_path=plan.project_root / ".env",
            operation="start a sample run",
            project_name=plan.project_name,
        )

    created_runs: list[Path] = []
    with project_mutation_lock(plan.project_root):
        if plan.approval and plan.approval["plan_id"]:
            expected = plan.approval["intent_fingerprint"]
            current = run_service.fingerprint_intent(
                {
                    "arguments": plan.approval["arguments"],
                    "command": "sample.run",
                    "intent": _sample_intent(plan),
                }
            )
            if current != expected:
                raise ValueError(
                    "Sample intent changed after planning; preview again with --dry-run."
                )
        # Settled under the lock, before anything records where these runs will be.
        settled: dict[str, str] = {}
        for recipe_name, name in plan.planned_run_names.items():
            settled[recipe_name] = run_service.free_run_name(
                plan.project_root, name, beside=settled.values()
            )
        plan = replace(plan, planned_run_names=settled)
        if plan.approval:
            roots = [
                plan.project_root / "runs" / plan.planned_run_names[name]
                for name in plan.recipe_names
            ]
            workspace = Path(plan.approval["arguments"]["workspace_root"])
            plan = replace(plan, approval=plans.consume(workspace, plan.approval, roots))
        for recipe in plan.recipes:
            run_root = run_service._create_run(
                run_service.RunCreateRequest(
                    project_root=plan.project_root,
                    recipe_name=recipe.recipe_name,
                    run_type="sample",
                    run_name=plan.planned_run_names[recipe.recipe_name],
                    sample_set_name=plan.sample_set_name,
                    approval=plan.approval,
                    still_approved=plans.still_approved(
                        plan.approval,
                        lambda root, _: _sample_intent(replace(plan, project_root=root)),
                    ),
                )
            )
            created_runs.append(run_root)
    for recipe, run_root in zip(plan.recipes, created_runs, strict=True):
        if (stop := current_stop()) is not None and stop.draining:
            break
        connector = _prepare_run_execution(run_root, env_path=plan.project_root / ".env")
        execute_run(
            run_root,
            connector,
            held_back=plans.held_back(plan, recipe.recipe_name),
            approval=plan.approval,
            progress_callback=callback,
        )

    written = write_sample_comparison(created_runs) if len(created_runs) >= 2 else None
    return SampleRunResult(
        project_name=plan.project_name,
        sample_set_name=plan.sample_set_name,
        runs=[_sample_run_item(run_root) for run_root in created_runs],
        comparison_root=written.path.parent if written else None,
        comparison_path=written.path if written else None,
        shortened_cells=written.shortened_cells if written else 0,
        cleaned_cells=written.cleaned_cells if written else 0,
    )


def compare_sample_runs(request: CompareSampleRunsRequest) -> ComparisonResult:
    """Compare named sample runs from one project."""

    if len(request.run_names) < 2:
        raise AppError(INVALID_REQUEST, "Compare requires at least two sample runs.")
    project_root = _existing_workspace_project_root(request.workspace_root, request.project_name)
    run_roots: list[Path] = []
    for name in request.run_names:
        try:
            run_root = ProjectPaths.for_root(project_root).run_root(name)
        except ValueError as exc:
            raise AppError(INVALID_REQUEST, str(exc)) from exc
        if not (RunPaths.for_root(run_root).manifest_file).exists():
            raise AppError(
                RUN_NOT_FOUND,
                f"Run {name!r} does not exist in project {request.project_name!r}.",
                details={"project": request.project_name, "run": name},
            )
        run_roots.append(run_root)
    try:
        written = write_sample_comparison(run_roots)
    except ValueError as exc:
        raise AppError(INVALID_REQUEST, str(exc)) from exc
    return ComparisonResult(
        project_name=request.project_name,
        run_names=list(request.run_names),
        comparison_root=written.path.parent,
        workbook_path=written.path,
        shortened_cells=written.shortened_cells,
        cleaned_cells=written.cleaned_cells,
    )


def _sample_set_summary(manifest: SampleSetManifest) -> SampleSetSummary:
    return SampleSetSummary(
        sample_set_name=manifest.name,
        selection_mode=manifest.selection_mode,
        selected_row_count=manifest.selected_row_count,
    )


def _resolve_recipe_names(
    project_root: Path, requested: list[str] | None
) -> tuple[list[str], str | None]:
    if requested:
        return list(requested), None
    recipe_name, message = resolve_recipe_selection(project_root, requested_recipe_name=None)
    return [recipe_name], message


def _new_sample_remedy(project: str, sample_set: str, recipe_name: str) -> str:
    line = command(
        "sample", "run", project, "--sample-set", sample_set, "--recipe", recipe_name, "--dry-run"
    )
    return f"Fix the recipe or the source CSV, then start a new sample run: `{line}`."


def _name_timestamp() -> str:
    return datetime.fromisoformat(utc_now().replace("Z", "+00:00")).strftime("%Y%m%d-%H%M%S-%f")


def _sample_progress_callback(
    *,
    total_jobs: int,
    progress_callback: ProgressCallback | None,
) -> ProgressCallback | None:
    if progress_callback is None:
        return None
    completed_by_run: dict[Path, int] = {}

    def callback(event: RunProgressEvent) -> None:
        completed_by_run[event.run_root] = max(
            completed_by_run.get(event.run_root, 0), event.completed_jobs
        )
        progress_callback(
            replace(
                event,
                total_jobs=total_jobs,
                completed_jobs=sum(completed_by_run.values()),
            )
        )

    return callback


def _sample_run_item(run_root: Path) -> SampleRunItem:
    manifest = RunManifest.model_validate(read_run_record(run_root))
    return SampleRunItem(
        run_name=manifest.run_name,
        recipe_name=manifest.recipe_name,
        selected_row_count=manifest.selected_row_count,
        job_counts=dict(manifest.job_counts),
        execution_stop=manifest.execution_stop,
        run_path=run_root,
        log_path=resolve_run_log_path(run_root),
    )


def _sample_intent(plan: SampleRunPlan) -> str:
    return run_service.fingerprint_intent(
        [
            run_service.canonical_creation_intent(
                plan.project_root,
                recipe_name=name,
                invocation={"command": "sample.run"},
                run_type="sample",
                sample_set_name=plan.sample_set_name,
            )
            for name in plan.recipe_names
        ]
    )


def _execute_sample_approved(plan: SampleRunPlan, *, progress_callback=None) -> SampleRunResult:
    if plan.approval is None:
        return _execute_sample_run_public(plan, progress_callback=progress_callback)
    request = plans.request_from_evidence(
        "sample.run", plan.approval["arguments"], plan.approval["plan_id"]
    )

    try:
        with (
            plans.application_lock(request.workspace_root, request.plan_id)
            if request.plan_id
            else nullcontext()
        ):
            receipt = plans.lookup(request, "sample.run")
            if receipt:
                return cast(SampleRunResult, plans.recovered_result("sample.run", receipt))
            if request.plan_id or plan.approval["route"] == "interactive":
                plans.recheck(
                    plan,
                    plan_sample_run(request),
                    changed="Previewed sample intent changed; preview again with --dry-run.",
                )
            result = _execute_sample_run_public(plan, progress_callback=progress_callback)
            if request.plan_id and result.comparison_path:
                plans.append_record(
                    request.workspace_root,
                    request.plan_id,
                    {
                        "event": "compared",
                        "id": request.plan_id,
                        "path": str(result.comparison_path),
                    },
                )
            return result
    except _EXPECTED_OPERATION_ERRORS as exc:
        raise _expected_app_error(exc) from exc


def _recorded_comparison(roots: list[Path]) -> Path | None:
    """Recover one existing workbook by exact ordered member identities, without writes."""
    candidates = []
    expected = [str(root) for root in roots]
    for path in sorted((roots[0].parents[1] / "compare").glob("*/compare_manifest.json")):
        if (
            read_json_file(path).get("runs") == expected
            and (path.parent / "comparison.xlsx").is_file()
        ):
            candidates.append(path.parent)
    # Multiple explicit comparisons can use the same runs. No evidence identifies
    # which one the original invocation returned; do not choose by timestamp.
    return candidates[0] if len(candidates) == 1 else None


def execute_sample_run(plan: SampleRunPlan, *, progress_callback=None) -> SampleRunResult:
    with stopping_scope():
        return _execute_sample_approved(plan, progress_callback=progress_callback)


def _replayed_sample_plan(request: SampleRunRequest, receipt: dict) -> SampleRunPlan:
    roots = [Path(root) for root in receipt["run_roots"]]
    manifests = [RunManifest.model_validate(read_run_record(root)) for root in roots]
    # Replay creates no new comparison or generation. Its identities and selection
    # are recorded on the member runs, independent of authoring recipes/sample sets.
    project = roots[0].parents[1]
    forecast = plans.approved_forecast(request.workspace_root, receipt["plan_id"])
    recipes = []
    for root, manifest in zip(roots, manifests, strict=True):
        going = _approved_rows(root, receipt, forecast).going_to(manifest.recipe_name)
        config = load_run_recipe_configs(
            RunPaths.for_root(root), allow_retired_api_formats=True
        )[manifest.recipe_name]
        roles = _frozen_prompt_roles(root, config)
        recipes.append(SampleRecipePlan(
            recipe_name=manifest.recipe_name, generation=config.generation,
            structured_output=config.schema_config.structured_output,
            schema_mode=config.schema_config.schema_mode,
            attachment_path_fields=list(config.input.attachment_path_fields),
            attachment_forecast=_attachment_forecast(
                going, config.input.attachment_path_fields
            ),
            provider_options_field=config.input.provider_options_field,
            prompt_mode=config.prompt.mode, selected_fields=roles.sent_fields, prompt_roles=roles,
            credential_checked=False,
            **frozen_recipe_request_preview(
                root, config, rows=going, batch=manifest.execution_mode == "batch",
            ),
        ))
    return SampleRunPlan(
        project_root=project,
        project_name=project.name,
        source_file=manifests[0].source_file,
        sample_set_name=manifests[0].sample_set_name or "",
        recipe_names=[manifest.recipe_name for manifest in manifests],
        recipes=recipes,
        planned_run_names={manifest.recipe_name: manifest.run_name for manifest in manifests},
        selected_row_count=manifests[0].selected_row_count,
        total_jobs=sum(manifest.selected_row_count for manifest in manifests),
        unsendable_rows=[UnsendableRow(**item) for item in forecast.get("unsendable_rows", [])],
        structured_outputs={},
        compare_destination=project / "compare" if len(roots) >= 2 else None,
        run_artifacts_destination=roots[0].parent,
        sample_set_message=(
            "Plan already applied; recovering recorded sample runs without dispatch."
        ),
        recipe_message=None,
        applied=True,
        **plans.replay_fields(request, "sample.run", receipt),
    )
