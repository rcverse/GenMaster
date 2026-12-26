"""The finished request for one row of a preview, for a person to read before approving it.

It is built by the function that builds a run's requests, from the rows and prompt files the
plan would use, so it shows what will be sent. It holds row text, so it is only made when asked
for, and it stays out of the plan and its saved file.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import TYPE_CHECKING, Any

from genmaster.app.errors import INVALID_REQUEST, AppError
from genmaster.app.projects import open_table
from genmaster.csv_input import load_source_rows
from genmaster.file_input import guess_mime_type
from genmaster.project.models import RecipeConfig
from genmaster.project.paths import ProjectPaths
from genmaster.project.sample_sets import load_sample_set
from genmaster.project.service import load_recipe_config, load_recipe_schema
from genmaster.runs.models import JobManifest
from genmaster.runs.requests import (
    RunRequestContext,
    build_provider_request,
    load_request_context,
    load_run_output_schema,
    load_run_request_context,
    render_prompt,
)
from genmaster.runs.service import resolve_row_recipes
from genmaster.runs.state import job_recipe_name, load_run_recipe_configs
from genmaster.runs.storage import RunPaths, RunStorage
from genmaster.schema import load_and_validate_schema

if TYPE_CHECKING:
    from genmaster.app.plans import SpendPlan


@dataclass(frozen=True)
class ShownFile:
    column: str
    name: str
    mime_type: str


@dataclass(frozen=True)
class ShownRequest:
    """One row's request in full. ``row`` is its job ID in the run."""

    row: str
    # The row's place in the project's data, from 1. It differs from ``row`` in a sample.
    source_row: int
    row_count: int
    recipe_name: str
    instructions: str | None
    message: str
    message_columns: list[str]
    files: list[ShownFile]
    schema: dict[str, Any] | None
    schema_mode: str
    blank_columns: list[str]
    columns_not_sent: list[str]
    # Provider fields this row sets, when the recipe names a column for them.
    row_options: dict[str, Any] | None
    # Why the row would fail before it is sent; None when it can be sent.
    problem: str | None
    # Only the columns the request uses; the others are named above, and their text stays out.
    source_row_data: dict[str, str] = field(default_factory=dict)
    # The columns each part of a customized prompt uses; None in default mode.
    part_columns: dict[str, list[str]] | None = field(
        default=None, metadata={"screen_only": True}
    )


@dataclass(frozen=True)
class _Recipe:
    config: RecipeConfig
    context: RunRequestContext
    schema: dict[str, Any] | None


def shown_requests(plan: SpendPlan, row: str) -> list[ShownRequest]:
    """Build the request for one row of ``plan``; a sample run has one for each recipe."""
    from genmaster.app import runs, samples

    try:
        if isinstance(plan, runs.ProductionRunPlan):
            rows = load_source_rows(ProjectPaths.for_root(plan.project_root).source_csv)
            number = _row_number(row, range(1, plan.invocation_job_count + 1))
            names = resolve_row_recipes(
                plan.project_root,
                default_recipe=plan.recipe_name,
                selected_row_indices=[number - 1],
                run_type="production",
            )
            name = names.cells.get(number - 1) or plan.recipe_name
            if name in names.unknown:
                raise ValueError(
                    f"The project has no recipe named {name}, which this row asks for."
                )
            recipes = [_saved_recipe(plan.project_root, name)]
            return [_show(r, number, number, len(rows), rows[number - 1]) for r in recipes]
        if isinstance(plan, runs.WrapperRunPlan):
            table = open_table(plan.source_csv, plan.table.sheet if plan.table else None)
            number = _row_number(row, range(1, plan.row_count + 1))
            recipe = _unsaved_recipe(plan, table.headers)
            return [_show(recipe, number, number, len(table.rows), table.rows[number - 1])]
        if isinstance(plan, samples.SampleRunPlan):
            rows = load_source_rows(ProjectPaths.for_root(plan.project_root).source_csv)
            chosen = load_sample_set(plan.project_root, plan.sample_set_name).selected_row_indices
            number = _row_number(row, range(1, len(chosen) + 1))
            index = chosen[number - 1]
            return [
                _show(_saved_recipe(plan.project_root, name), number, index + 1, len(chosen),
                      rows[index])
                for name in plan.recipe_names
            ]
        snapshot = RunStorage(plan.run_root).snapshot()
        jobs = {int(job.job_id): job for job in snapshot.jobs}
        number = _row_number(row, [int(job_id) for job_id in plan.target_job_ids])
        job = jobs[number]
        recipe = _frozen_recipe(plan.run_root, job_recipe_name(job, snapshot.run))
        shown = _show(recipe, number, job.source_row_index + 1, len(jobs), job.source_row_data)
        if plan.batch_action == "submit" and plan.expected_batch_state == "prepared":
            # Its request is written and its files are uploaded, so a local file stops nothing.
            shown = replace(shown, problem=None)
        return [shown]
    except (OSError, ValueError) as error:
        raise AppError(INVALID_REQUEST, str(error)) from error


def _row_number(row: str, sent: range | list[int]) -> int:
    if not row.strip().isdecimal():
        raise ValueError(f"--show-row takes a row number, such as 12 or 0012, not {row!r}.")
    number = int(row)
    if number in sent:
        return number
    if not sent:
        raise ValueError("This preview sends no rows, so there is no request to show.")
    if isinstance(sent, range):
        described = f"rows {sent[0]:04d} to {sent[-1]:04d}"
    else:
        described = "rows " + ", ".join(f"{item:04d}" for item in sent[:10])
        described += ", ..." if len(sent) > 10 else ""
    raise ValueError(f"This preview does not send row {number:04d}. It sends {described}.")


def _saved_recipe(project_root: Path, name: str) -> _Recipe:
    config = load_recipe_config(project_root, name)
    folder = ProjectPaths.for_root(project_root).recipe_root(name)
    context = load_request_context(config, _locate({}, folder))
    return _Recipe(config, context, load_recipe_schema(project_root, config))


def _unsaved_recipe(plan: Any, headers: list[str]) -> _Recipe:
    """A one-shot's recipe, whose files are still where the user keeps them."""
    from genmaster.app.recipes import admit_recipe

    config = admit_recipe(plan.definition, plan.recipe_name, headers)
    prompt = config.prompt
    names = (
        [prompt.system_prompt_file, prompt.user_suffix_file]
        if prompt.mode == "default"
        else [prompt.prompt_file, prompt.system_prompt_file]
    )
    files = dict(zip([name for name in names if name], plan.definition.prompt_paths, strict=True))
    schema = load_and_validate_schema(plan.schema_path) if plan.schema_path else None
    return _Recipe(config, load_request_context(config, _locate(files, Path())), schema)


def _locate(files: Mapping[str, Path], folder: Path) -> Callable[[str | None], Path]:
    def asset(name: str | None) -> Path:
        assert name is not None
        return files.get(name, folder / name)

    return asset


def _frozen_recipe(run_root: Path, name: str) -> _Recipe:
    paths = RunPaths.for_root(run_root)
    configs = load_run_recipe_configs(paths)
    if name not in configs:
        raise ValueError(f"This run has no recipe named {name}, which this row asks for.")
    config = configs[name]
    return _Recipe(
        config,
        load_run_request_context(paths, config, recipe_name=name),
        load_run_output_schema(paths, config, recipe_name=name),
    )


def _show(
    recipe: _Recipe, number: int, source_row: int, row_count: int, row: dict[str, str]
) -> ShownRequest:
    config = recipe.config
    job = JobManifest(
        job_id=f"{number:04d}", source_row_index=source_row - 1, source_row_data=row
    )
    instructions, message = render_prompt(recipe.context, config, job, recipe.schema)
    problem = None
    row_options = None
    try:
        request = build_provider_request(
            config=config, manifest=job, context=recipe.context, schema=recipe.schema
        )
        if config.input.provider_options_field:
            row_options = dict(request.extra_body)
    except (OSError, ValueError) as error:
        problem = str(error)
    columns = recipe.context.columns(config)
    attached = config.input.attachment_path_fields
    used = {*columns, *attached, config.input.provider_options_field}
    return ShownRequest(
        row=job.job_id,
        source_row=source_row,
        row_count=row_count,
        recipe_name=config.recipe.name,
        instructions=instructions,
        message=message,
        message_columns=columns,
        files=[
            ShownFile(column, Path(cell).name, guess_mime_type(Path(cell)))
            for column in attached
            if (cell := row.get(column, "").strip())
        ],
        schema=recipe.schema,
        schema_mode=config.schema_config.schema_mode,
        blank_columns=[column for column in columns if not row[column].strip()],
        columns_not_sent=[column for column in row if column not in used],
        row_options=row_options,
        problem=problem,
        source_row_data={column: text for column, text in row.items() if column in used},
        part_columns=(
            recipe.context.part_columns(config) if config.prompt.mode == "customized" else None
        ),
    )
