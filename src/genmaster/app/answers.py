"""A run's answers beside the rows they came from, read from local records only."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from genmaster.app.errors import INVALID_REQUEST, AppError
from genmaster.app.runs import (
    InspectRunRequest,
    _expected_app_error,
    _resolve_run,
    chosen_cells,
)
from genmaster.runs.export import load_export_status
from genmaster.runs.models import RunSnapshot, batch_owns_jobs, jobs_a_batch_may_have_sent
from genmaster.runs.requests import load_run_request_context
from genmaster.runs.state import job_output_config, job_recipe_name, load_run_recipe_configs
from genmaster.runs.storage import RunPaths, RunStorage, snapshot_read_operation

# A column whose answers take only a few short values is worth counting.
_TALLY_VALUES = 6
_TALLY_LENGTH = 40


@dataclass(frozen=True)
class AnsweredRow:
    job_id: str
    recipe_name: str
    status: str
    source_row_data: dict[str, str]
    # The chosen answer: a schema's properties, or `response_text`. None without a usable one.
    answer: dict[str, Any] | None
    # What came back when it cannot be used as it is, such as a cut-off or rejected answer.
    unusable_answer: str | None
    last_error: str | None
    # The latest attempt failed, so this answer is from before it.
    earlier_answer: bool = False
    # The columns the request was made from, files by name.
    sent: dict[str, str] = field(default_factory=dict)
    # The user accepted this answer although its attempt failed the check.
    accepted_after_failed_check: bool = field(default=False, metadata={"screen_only": True})


@dataclass(frozen=True)
class RunAnswersView:
    project_name: str
    run_name: str
    run_type: str
    row_count: int
    answered_rows: int
    # Rows that GenMaster never began to send. `rows` leaves them out.
    unsent_rows: int
    unsent_statuses: dict[str, int]
    # For each answer column that takes few values: how many answers have each one. Empty with
    # --job, because it would repeat what the other rows answered.
    tallies: dict[str, dict[str, int]]
    rows: list[AnsweredRow]
    # The one row asked for with --job; the row counts above still describe the whole run.
    job_id: str | None = None
    # A live batch still owes responses; any other has none left to give.
    batch_is_live: bool = field(default=False, metadata={"screen_only": True})
    # The user chose the columns, so a card shows those instead of the ones that were sent.
    columns_were_chosen: bool = field(default=False, metadata={"screen_only": True})


@snapshot_read_operation()
def show_answers(request: InspectRunRequest) -> RunAnswersView:
    """Read the chosen answer of every row that was sent, or one row's; contacts no provider."""

    _, run_root, _, _ = _resolve_run(request, allow_sample=True)
    try:
        rows = _answered_rows(run_root)
        if request.source_columns is not None:
            rows = [_with_source_columns(row, request.source_columns) for row in rows]
        snapshot = RunStorage(run_root).snapshot()
    except (OSError, ValueError) as error:
        raise _expected_app_error(error) from error
    sent = _sent_jobs(snapshot)
    unsent = {
        row.job_id: row.status for row in rows if row.job_id not in sent and row.answer is None
    }
    wanted = [row for row in rows if row.job_id not in unsent]
    if request.job_id is not None:
        wanted = [row for row in rows if row.job_id == request.job_id]
        if not wanted:
            raise AppError(
                INVALID_REQUEST,
                f"Job {request.job_id!r} does not exist in run {run_root.name!r}.",
                details={"run": run_root.name, "job": request.job_id},
            )
        if request.job_id in unsent:
            raise AppError(
                INVALID_REQUEST,
                f"Job {request.job_id!r} was never sent, so it has no response to show. "
                f"Its status is {unsent[request.job_id]}.",
                details={"run": run_root.name, "job": request.job_id},
            )
    answered = [row.answer for row in rows if row.answer is not None]
    return RunAnswersView(
        project_name=request.project_name,
        run_name=run_root.name,
        run_type=snapshot.run.run_type,
        row_count=len(rows),
        answered_rows=len(answered),
        unsent_rows=len(unsent),
        unsent_statuses=dict(Counter(unsent.values())),
        tallies=_tallies(answered) if request.job_id is None else {},
        rows=wanted,
        job_id=request.job_id,
        batch_is_live=batch_owns_jobs(snapshot.batch),
        columns_were_chosen=request.source_columns is not None,
    )


def _with_source_columns(row: AnsweredRow, columns: list[str]) -> AnsweredRow:
    cells = chosen_cells(row.source_row_data, columns)
    return replace(
        row,
        source_row_data=cells,
        sent={name: text for name, text in row.sent.items() if name in cells},
    )


def _sent_jobs(snapshot: RunSnapshot) -> set[str]:
    attempted = {attempt.job_id for attempt in snapshot.attempts.values() if attempt.was_sent}
    return attempted | jobs_a_batch_may_have_sent(snapshot.batch)


def _answered_rows(run_root: Path) -> list[AnsweredRow]:
    paths = RunPaths.for_root(run_root)
    snapshot = RunStorage(run_root).snapshot()
    configs = load_run_recipe_configs(paths, allow_retired_api_formats=True)
    columns = {
        name: load_run_request_context(paths, config, recipe_name=name).columns(config)
        for name, config in configs.items()
    }
    status = load_export_status(run_root)
    earlier = set(status["earlier_answer_job_ids"])
    ready = set(status["export_ready_job_ids"])
    rows = []
    for job in snapshot.jobs:
        config = job_output_config(configs, snapshot.run, job)
        structured = config.schema_config.structured_output
        answer = unusable = None
        if job.job_id in ready and job.selected_attempt:
            chosen = snapshot.attempts[(job.job_id, job.selected_attempt)]
            answer = (
                dict(chosen.parsed_output or {})
                if structured
                else {"response_text": chosen.raw_response}
            )
        elif job.status != "skipped" and job.latest_attempt:
            unusable = snapshot.attempts[(job.job_id, job.latest_attempt)].raw_response
        row = job.source_row_data
        attached = config.input.attachment_path_fields
        rows.append(
            AnsweredRow(
                job_id=job.job_id,
                recipe_name=job_recipe_name(job, snapshot.run),
                status=job.status,
                source_row_data=dict(row),
                answer=answer,
                unusable_answer=unusable,
                last_error=job.last_error,
                earlier_answer=job.job_id in earlier,
                accepted_after_failed_check=answer is not None and job.override_active,
                sent={
                    **{name: row.get(name, "") for name in columns[config.recipe.name]},
                    **{name: Path(row.get(name, "")).name for name in attached},
                },
            )
        )
    return rows


def _tallies(answers: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    found = {}
    for column in dict.fromkeys(name for answer in answers for name in answer):
        values = [answer.get(column) for answer in answers]
        if any(isinstance(value, (dict, list)) for value in values):
            continue
        counts = Counter(_word(value) for value in values)
        short = all(len(word) <= _TALLY_LENGTH for word in counts)
        if short and len(counts) <= _TALLY_VALUES and len(counts) < len(answers):
            found[column] = dict(counts.most_common())
    return found


def _word(value: object) -> str:
    if value is None:
        return "none"
    return str(value).lower() if isinstance(value, bool) else str(value)
