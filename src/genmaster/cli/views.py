"""What each plan and result says on a person's screen: one true sentence, then the facts."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any
from urllib.parse import urlsplit

from rich.text import Text

from genmaster.app import answers, projects, recipes, resolution, runs, samples, skills
from genmaster.app.shown_request import ShownRequest
from genmaster.cli import page
from genmaster.cli.page import Card, Changed, Fact, Kind, NextStep, Page, Passage, Tone, counts
from genmaster.cli.present import (
    ErrorContext,
    complete_context,
    described,
    failure_context,
    infer_error_context,
)
from genmaster.cli.results import CancelledResult, ExecutionCancelledResult
from genmaster.prompts import PromptRoles
from genmaster.suggest import command
from genmaster.table_input import SourceTable

Said = tuple[str, Tone]


def _execution_stop_rows(stop: dict | None) -> list[Fact]:
    if not stop:
        return []
    return [
        ("Kill switch fired", stop["kill_switch_fired"]),
        ("Consecutive failures", stop["consecutive_failures"]),
        ("Latest error", stop["latest_error"]),
    ]


def _execution_stop_steps(
    stop: dict | None, project: str, run: str, *, sample: bool = False
) -> list[str | NextStep]:
    if not stop:
        return []
    context = infer_error_context("consecutive row failure limit reached")
    assert context is not None
    context = complete_context(context, project=project, run=run)
    # A sample run is read like any other, and cannot be resumed.
    return list(context.next_steps[:1] if sample else context.next_steps)


def render_batch_wait_event(event: runs.BatchWaitEvent) -> None:
    manifest = event.manifest
    if not page.is_titled():
        Page(
            "Batch collection",
            "Asking for the batch until it ends. Ctrl-C stops the asking, and the batch goes on.",
        ).show()
    page.say(
        f"Batch poll: {manifest.state} ({manifest.provider_state or 'provider state unavailable'})"
        + (f". {event.note}" if event.note else "")
    )


def render_plan(
    value: object, *, title: str, shown: Sequence[ShownRequest] = ()
) -> None:
    part = _plan_page(value, title)
    for request in shown:
        _render_shown_request(part, request)
    part.show()


def render_result(value: object, *, title: str, said: Said | None = None) -> None:
    result_page(value, title=title, said=said).show()


def result_page(value: object, *, title: str, said: Said | None = None) -> Page:
    """The page for one result. ``said`` is for a value that does not say what was done to it."""
    if isinstance(value, ExecutionCancelledResult):
        return Page(title, "Cancelled — nothing was executed.")
    if isinstance(value, CancelledResult):
        return Page(title, "Cancelled — nothing was changed.")
    if isinstance(value, runs.WrapperRunResult):
        part = result_page(value.run, title=title, said=said)
        return part.facts("Data", [("Project", value.project_name)])
    part = Page(title, *(said or _result_said(value)))
    if isinstance(value, runs.RunInspectionResult):
        _render_inspection(part, value)
    elif isinstance(value, answers.RunAnswersView):
        _render_answers(part, value)
    elif isinstance(value, resolution.RunResolutionView):
        _render_resolution(part, value)
    elif isinstance(value, resolution.ResolutionJobView):
        _render_resolution_job(part, value)
    else:
        for kind, rows in _result_facts(value):
            part.facts(kind, rows)
    if isinstance(value, runs.RunStatusResult):
        _render_status_notes(part, value)
    if isinstance(value, runs.SkipJobResult) and value.undo_command:
        part.next(
            [NextStep("To bring the row back with the response it has", value.undo_command)],
            title="Undo",
        )
    if isinstance(value, (runs.ProductionRunResult, runs.ResumeRunResult)):
        project, run = value.project_name, value.run_name
        answered = [
            NextStep("Read the responses", command("run", "inspect", project, run, "--answers"))
        ]
        part.next(
            _execution_stop_steps(value.execution_stop, project, run)
            + (answered if value.job_counts.get("completed") else [])
            + _next_run_step(project, run, value.next_action, run_state=value.run_state)
        )
    if isinstance(value, samples.SampleRunResult):
        for item in value.runs:
            part.next(
                _execution_stop_steps(
                    item.execution_stop, value.project_name, item.run_name, sample=True
                )
            )
    return part


def _render_status_notes(part: Page, value: runs.RunStatusResult) -> None:
    checked = value.reconciliation
    if checked.manifest is not None:
        if not checked.reconciled and checked.note is None:
            part.note("Job counts reflect local evidence. Status does not poll the provider.")
        if runs.batch_owns_jobs(checked.manifest):
            part.next(
                described(runs.batch_screen_steps(value.summary.project_name, checked.manifest))
            )
    if value.summary.evidence_warning:
        part.note(value.summary.evidence_warning, "warning")


# --- One true sentence ----------------------------------------------------------------------------


def _joined(parts: Sequence[str]) -> str:
    if len(parts) < 3:
        return (", and " if any(" and " in part for part in parts) else " and ").join(parts)
    return f"{', '.join(parts[:-1])}, and {parts[-1]}"


def _service(generations: Iterable[runs.RecipeGenerationConfig]) -> str:
    """Where requests go, in a word or two."""
    names = dict.fromkeys(
        urlsplit(item.base_url).netloc or item.base_url
        if item.base_url
        else "Gemini" if item.api_format == "gemini" else "OpenAI"
        for item in generations
    )
    return _joined(list(names)) or "the model"


# What a batch that has not been collected means for its run.
_BATCH_SAID: dict[str, Said] = {
    "preparing": ("The batch was not submitted, so none exists yet.", "warning"),
    "prepared": ("The batch was not submitted, so none exists yet.", "warning"),
    "submitting": ("The batch may exist at Google: its submission did not finish.", "warning"),
    "submitted": ("The rows are with Google as one batch, and no response is saved yet.", "plain"),
    "submission_unknown": ("It is not known whether the batch reached Google.", "warning"),
    "submission_failed": ("No batch was accepted.", "error"),
    "collecting": ("The batch's responses are being saved.", "plain"),
    "collection_failed": ("The batch's result file could not be used.", "warning"),
    "failed": ("The batch failed at Google, and gave no results.", "error"),
    "cancelled": ("The batch was cancelled at Google, and gave no results.", "error"),
    "expired": ("The batch expired at Google, and gave no results.", "error"),
    "abandoned": ("The batch was given up.", "warning"),
}
_BATCH_GAVE_NOTHING = {"submission_failed", "failed", "cancelled", "expired", "abandoned"}


def _rows_said(
    rows: Mapping[str, int],
    run_state: str,
    *,
    answered: int = 0,
    stop: dict | None = None,
    was_batch: bool = False,
) -> Said:
    """What became of a run's rows. ``answered`` of the failed ones have a chosen response."""
    done, waiting = rows.get("completed", 0), rows.get("pending", 0)
    failed = sum(count for status, count in rows.items() if status.startswith("failed"))
    sending, skipped = rows.get("sending", 0), rows.get("skipped", 0)
    total = sum(rows.values())
    batch, tone = _BATCH_SAID.get(run_state, ("", "plain"))
    if (done or answered) and run_state in _BATCH_GAVE_NOTHING:
        # Its rows were sent separately since, and the run keeps its batch's state.
        batch, was_batch = "", True
    if batch and waiting == total:
        return batch, tone
    if run_state in {"complete", "incomplete"}:
        answered = failed  # Else the run would wait for a decision.
    failed -= answered

    clauses: list[str] = []

    def clause(count: int, one: str, many: str) -> None:
        if count:
            noun = "" if clauses else " row" if count == 1 else " rows"
            every = "All " if count == total and count > 1 else ""
            clauses.append(f"{every}{count}{noun} {one if count == 1 else many}")

    clause(done, "has a response", "have a response")
    clause(
        answered, "failed and has a chosen response", "failed and have a chosen response"
    )
    clause(failed, "failed", "failed")
    clause(sending, "is being sent", "are being sent")
    unsent = not was_batch and not batch
    clause(
        waiting,
        "has not been sent" if unsent else "is waiting",
        "have not been sent" if unsent else "are waiting",
    )
    clause(skipped, "was skipped", "were skipped")
    told = f"{_joined(clauses)}." if clauses else "There are no rows."
    if stop:
        return f"GenMaster stopped after ten failures in a row. {told}", "warning"
    if batch:
        return f"{batch} {told}", tone
    if run_state == "running":
        return f"Another command is sending this run. {told}", "plain"
    if failed:
        return told, "warning" if done or answered else "error"
    return told, "success" if done or answered else "plain"


def _row_said(job_id: str, status: str, *, chosen: bool = False) -> Said:
    if status.startswith("failed") and chosen:
        return f"Row {job_id} failed and has a chosen response.", "warning"
    if status.startswith("failed"):
        return f"Row {job_id} failed.", "error"
    told = {
        "completed": ("has a response", "success"),
        "sending": ("is being sent", "plain"),
        "skipped": ("was skipped", "plain"),
    }
    words, tone = told.get(status, ("has no response yet", "plain"))
    return f"Row {job_id} {words}.", tone  # type: ignore[return-value]


def _result_said(value: object) -> Said:
    match value:
        case runs.ProductionRunResult() | runs.ResumeRunResult():
            if isinstance(value, runs.ResumeRunResult) and value.empty_target_reason:
                return f"Nothing was sent. {value.empty_target_reason}", "plain"
            # A resume does not say whether the run was once a batch.
            batch = value.run_state == "needs_resolution"
            if isinstance(value, runs.ProductionRunResult):
                batch = value.batch is not None or value.batch_state is not None
            stop = value.execution_stop
            return _rows_said(
                value.job_counts,
                value.run_state,
                answered=value.answered_failures,
                stop=stop,
                was_batch=batch,
            )
        case runs.RunStatusResult():
            return _result_said(value.summary)
        case runs.RunSummary():
            batch = value.batch_state is not None
            return _rows_said(
                value.job_counts,
                value.run_state,
                answered=value.answered_failures,
                was_batch=batch,
            )
        case runs.RunInspectionResult(inspection=runs.JobInspectionView() as job):
            return _row_said(job.job_id, job.status, chosen=job.selected_attempt is not None)
        case runs.RunInspectionResult(inspection=runs.RunInspectionView() as run):
            state = run.batch_state if run.batch_state not in {None, "collected"} else None
            if state is None:
                unresolved = run.pending_jobs + run.export_ready_jobs < run.required_jobs
                state = "needs_resolution" if unresolved else "complete"
            if run.liveness.get("running"):
                state = "running"
            answered = max(0, run.export_ready_jobs - run.job_counts.get("completed", 0))
            was_batch = run.batch_state is not None
            return _rows_said(run.job_counts, state, answered=answered, was_batch=was_batch)
        case resolution.ResolutionJobView():
            return _row_said(value.job_id, value.status, chosen=value.selected_attempt is not None)
        case resolution.RunResolutionView():
            told = f"{value.export_ready_jobs} of {_row_count(value.required_jobs)} can be exported"
            left = [
                f"{count} {word}"
                for count, word in ((value.failed_jobs, "failed"), (value.pending_jobs, "waiting"))
                if count
            ]
            if not left:
                return f"{told}.", "success"
            return f"{told}. {_joined(left)}.", "warning" if value.failed_jobs else "plain"
        case answers.RunAnswersView():
            return _answers_said(value)
        case runs.StopRunResult():
            return value.message, "success" if value.stopped else "plain"
        case runs.AcceptAttemptResult():
            return f"{value.attempt_id} is now the response of row {value.job_id}.", "success"
        case runs.SkipJobResult():
            return f"Row {value.job_id} will be left without a response.", "success"
        case runs.ExportResult():
            given = value.rows_written - value.rows_without_response
            return (
                f"{_row_count(value.rows_written)} written, {given} of them with a response.",
                "success",
            )
        case samples.SampleRunResult():
            total: Counter[str] = Counter()
            for item in value.runs:
                total.update(item.job_counts)
            stop = next((item.execution_stop for item in value.runs if item.execution_stop), None)
            state = "needs_resolution" if any(s.startswith("failed") for s in total) else "complete"
            told, tone = _rows_said(total, state, stop=stop)
            if len(value.runs) > 1:
                told = f"With {len(value.runs)} recipes: {told[:1].lower()}{told[1:]}"
            return told, tone
        case samples.SampleSetSummary() | samples.SampleSetView():
            size = (
                value.manifest.selected_row_count
                if isinstance(value, samples.SampleSetView)
                else value.selected_row_count
            )
            return f"Sample set {value.sample_set_name} holds {_row_count(size)}.", "plain"
        case samples.ComparisonResult():
            return f"{len(value.run_names)} runs are side by side in one workbook.", "success"
        case projects.ProjectView():
            many = _row_count(len(value.recipes), "recipe")
            return f"Project {value.project_name} has {many}.", "plain"
        case projects.ProjectSummary() | projects.ProjectResult():
            return f"Project {value.project_name}.", "plain"
        case projects.WorkspaceStatus():
            if not value.exists:
                return "There is no workspace here yet. The first project makes it.", "plain"
            many = _row_count(value.project_count or 0, "project")
            return f"The workspace holds {many}.", "plain"
        case projects.ApiKeyStatus():
            if value.variable is None:
                return "This recipe needs no key.", "plain"
            if value.is_set:
                return f"{value.variable} is set.", "success"
            return f"{value.variable} is not set.", "warning"
        case recipes.RecipeSummary():
            return f"Recipe {value.recipe_name}.", "plain"
        case recipes.RecipeView():
            taken = value.config.input
            sent = [
                _row_count(len(columns), noun)
                for columns, noun in (
                    (taken.selected_fields, "column"),
                    (taken.attachment_path_fields, "column of files"),
                )
                if columns
            ]
            model = value.config.generation.model
            return (
                f"Recipe {value.recipe_name} sends {_joined(sent) or 'nothing'} to {model}.",
                "plain",
            )
        case skills.SkillInstallResult():
            changed = [target for target in value.targets if target.outcome == "installed"]
            if not changed:
                return "The skill was already installed, and is unchanged.", "success"
            return f"The skill is installed in {_row_count(len(changed), 'place')}.", "success"
        case skills.SkillRemovalResult():
            gone = [target for target in value.targets if target.outcome == "removed"]
            if not gone:
                return "Nothing was removed.", "plain"
            return f"The skill was removed from {_row_count(len(gone), 'place')}.", "success"
    raise TypeError(f"No human result renderer for {type(value).__name__}.")


def _next_run_step(
    project: str, run: str, next_action: str | None, *, run_state: str
) -> list[NextStep]:
    """The command for a run's next action; every route a preview or local read."""

    # Only a run that never had a batch is incomplete; the provider may have had a batch's rows.
    unsent = "not yet sent" if run_state == "incomplete" else "still pending"
    steps = {
        "resume": (f"Preview the rows {unsent}",
                   command("run", "resume", project, run, "--dry-run")),
        "resolve": ("Review the failed rows", command("run", "resolve", project, run)),
        "export": ("Export the responses", command("run", "export", project, run)),
        "batch-collect": (
            "Collect the batch", command("run", "batch-collect", project, run, "--wait")
        ),
    }
    if next_action not in steps:
        return []
    description, line = steps[next_action]
    return [NextStep(description, line)]


def render_collection(
    values: Sequence[object], *, title: str, empty: str = "None found."
) -> None:
    if not values:
        Page(title, empty).show()
        return
    kinds: dict[type, tuple[str, Kind]] = {
        projects.ProjectSummary: ("project", "Data"),
        recipes.RecipeSummary: ("recipe", "Recipe"),
        samples.SampleSetSummary: ("sample set", "Data"),
        runs.RunSummary: ("run", "Run"),
    }
    noun, kind = kinds[type(values[0])]
    part = Page(title, f"{_row_count(len(values), noun)}.")
    for value in values:
        name = getattr(value, f"{noun.replace(' ', '_')}_name")
        # The heading is the name already; another fact can have the same words.
        named = {"Project", "Recipe", "Name"} if kind != "Run" else {"Name"}
        rows = [
            (label, fact)
            for _, facts in _result_facts(value)
            for label, fact in facts
            if not (label in named and fact == name)
        ]
        part.record(kind, name, rows)
    part.show()


def render_recipe_form_context(value: recipes.RecipeFormContext) -> None:
    """Each column of the source, with its first values."""
    if not value.preview_rows:
        rows: list[Fact] = [("Columns", _listed(value.source_headers))]
        Page("Your data", "The source has no rows yet.").facts("Data", rows).show()
        return
    examples = [
        (header, " | ".join(_flat(row.get(header, "")) for row in value.preview_rows[:3]))
        for header in value.source_headers
    ]
    Page("Your data", "The columns of your data, with the values of the first rows.").facts(
        "Data", [(header, _short(text)) for header, text in examples]
    ).show()


def _short(text: str, room: int = 60) -> str:
    return text if len(text) <= room else f"{text[: room - 1]}…"


def render_recipe_request_review(value: recipes.CreateRecipeRequest) -> None:
    definition = value.definition
    part = Page("Recipe", f"Recipe {value.recipe_name}, before it is saved.")
    part.facts(
        "Data",
        [
            ("Project", value.project_name),
            ("Columns to send", _listed(definition.selected_fields)),
            ("Attachment columns", _listed(definition.attachment_path_fields)),
            ("Extra settings column", definition.provider_options_field),
        ],
    ).facts(
        "Recipe",
        [
            ("Prompt mode", definition.prompt_mode),
            *_prompt_role_rows(
                recipes.recipe_request_prompt_roles(value), definition.prompt_mode
            ),
            ("Structured output", definition.structured_output),
            ("Schema", definition.schema_path),
            ("Strict schema", definition.strict_schema or None),
        ],
        name=value.recipe_name,
    )
    for kind, rows in _generation_facts(definition):
        part.facts(kind, rows)
    part.show()


# --- Previews -----------------------------------------------------------------------------------

Plan = (
    runs.ProductionRunPlan
    | runs.WrapperRunPlan
    | samples.SampleRunPlan
    | runs.ResumeRunPlan
)


def _plan_page(value: object, title: str) -> Page:
    """A preview answers what leaves the machine, what each request asks, and where it goes."""
    if isinstance(value, Plan):
        if value.applied:
            return _applied_plan_page(value, title)
        asking = _asking(value)
        part = Page(title, *_plan_said(value, asking))
        data, run = _sending(value)
        part.facts("Data", data).facts("Run", run)
        _add_recipes(part, asking)
        if isinstance(value, (runs.ProductionRunPlan, runs.ResumeRunPlan)):
            part.facts("Model", _missing_key_lines(value.missing_keys_outside_send))
        return part
    if isinstance(value, samples.SampleSetPlan):
        return Page(
            title, f"{_row_count(value.selected_row_count)} would be selected. Nothing is saved."
        ).facts(
            "Data",
            [
                ("Project", value.project_name),
                ("Name", value.sample_set_name),
                ("Selection", value.selection_mode),
                ("Rows", value.selected_row_count),
                ("Seed", value.seed),
            ],
        ).facts("Files", [("Destination", value.artifact_destination)])
    if isinstance(value, skills.SkillInstallPlan):
        return _skill_install_page(value, title)
    if isinstance(value, skills.SkillRemovalPlan):
        return _skill_removal_page(value, title)
    raise TypeError(f"No human plan renderer for {type(value).__name__}.")


def _plan_said(value: Plan, asking: Mapping[str, _RecipeFacts]) -> Said:
    """What would happen, after whatever stops it from starting."""
    told, tone = _would_send(value, asking)
    if missing := _missing_keys(value, asking):
        verb, it = ("is", "it") if len(missing) == 1 else ("are", "them")
        return f"This cannot start: {_joined(missing)} {verb} missing. With {it}, {told}", "warning"
    return f"{told[:1].upper()}{told[1:]}", tone


def _would_send(value: Plan, asking: Mapping[str, _RecipeFacts]) -> Said:
    unsendable = len(value.unsendable_rows)
    service = _destination(value, asking)
    sent = "Nothing has been sent."
    if isinstance(value, runs.ResumeRunPlan):
        count = len(value.target_job_ids)
        sent = "Nothing new has been sent."
        if value.batch_action == "submit":
            return f"the batch would be submitted{service}. {sent}", "plain"
        if not count:
            told = "the batch would be given up, and no row sent." if value.batch_action else (
                "there is nothing to send."
            )
            return told, "plain"
        rows = _row_count(count)
        if value.batch_action:
            rows = f"the batch would be given up. {rows}"
    elif isinstance(value, samples.SampleRunPlan):
        count = value.total_jobs
        many = len(value.recipe_names)
        rows = _row_count(value.selected_row_count)
        if many > 1:
            rows, count = f"{rows}, with each of {many} recipes,", value.total_jobs
    else:
        count, total = _sent_of(value)
        rows = _row_count(count) if count == total else f"{count} of {_row_count(total)}"
    if unsendable:
        going = count - unsendable
        if not going:
            return f"no row can be sent: {unsendable} would fail first. {sent}", "error"
        return (
            f"{_row_count(going, 'request')} would be sent{service}, and "
            f"{_row_count(unsendable)} would fail without being sent. {sent}",
            "warning",
        )
    return f"{rows} would be sent{service}. {sent}", "plain"


def _destination(value: Plan, asking: Mapping[str, _RecipeFacts]) -> str:
    """" to" and each service that gets a row, or nothing where the plan cannot tell."""
    lost = Counter(row.recipe_name for row in value.unsendable_rows)
    each: dict[str, int] = {}
    if isinstance(value, samples.SampleRunPlan):
        each = dict.fromkeys(asking, value.selected_row_count)
    elif isinstance(value, runs.ProductionRunPlan):
        each = {item.recipe_name: item.total_rows for item in value.recipe_breakdown}
    # A resume does not say how many rows each recipe has.
    perhaps = [name for name in asking if not lost[name] or each.get(name, 0) != lost[name]]
    surely = [name for name in perhaps if not lost[name] or name in each or len(asking) == 1]
    service = _service(asking[name].generation for name in surely)
    known = service == _service(asking[name].generation for name in perhaps)
    return f" to {service}" if known else ""


def _missing_keys(value: Plan, asking: Mapping[str, _RecipeFacts]) -> list[str]:
    """Every key whose absence stops this send, also one that only later rows use."""
    names = [f.generation.api_key_env or "" for f in asking.values() if f.key_is_missing]
    if isinstance(value, (runs.ProductionRunPlan, runs.ResumeRunPlan)):
        names += value.missing_keys_outside_send.values()
    return sorted({name for name in names if name})


def _sent_of(value: runs.ProductionRunPlan | runs.WrapperRunPlan) -> tuple[int, int]:
    if isinstance(value, runs.ProductionRunPlan):
        return value.invocation_job_count, value.row_count
    return value.row_count, value.source_row_count


def _asking(value: Plan) -> dict[str, _RecipeFacts]:
    """Each recipe's requests, by the recipe's name."""
    if isinstance(value, runs.ResumeRunPlan):
        return _resume_recipes(value)
    if isinstance(value, runs.WrapperRunPlan):
        return {value.recipe_name: _recipe_facts(value, batch=value.batch_requested)}
    batch = isinstance(value, runs.ProductionRunPlan) and value.batch_requested
    return {item.recipe_name: _recipe_facts(item, batch=batch) for item in value.recipes}


def _sending(value: Plan) -> tuple[list[Fact], list[Fact]]:
    """The rows a preview would send, and the run they would belong to."""
    batch: list[Fact] = [("", "as one Gemini batch")]
    if isinstance(value, runs.ResumeRunPlan):
        return _resume_sending(value)
    if isinstance(value, samples.SampleRunPlan):
        many = len(value.recipe_names)
        data: list[Fact] = [
            (
                "Rows",
                f"{value.selected_row_count} rows of sample set {value.sample_set_name} to "
                f"{_row_count(many, 'recipe')} ({value.total_jobs} requests)",
            )
        ]
        if many > 1:
            data.append(("", f"then a workbook comparing {_listed(value.recipe_names)}"))
        data += _unsendable_lines(value.unsendable_rows, name_recipe=many > 1)
        names = list(value.planned_run_names.values())
        return data, [("Name" if len(names) == 1 else "Names", f"{_listed(names)} (new)")]
    count, total = _sent_of(value)
    which = f"all {total}" if count == total else f"the first {count} of {total}"
    if isinstance(value, runs.WrapperRunPlan):
        page.keep_whole(value.source_csv.name)
        data = [("Rows", f"{which}, from {value.source_csv.name}"), *_table_rows(value.table)]
        if value.batch_requested:
            data += batch
        data += _unsendable_lines(value.unsendable_rows)
        made = (
            f"project {value.project_name} · recipe {value.recipe_name} · run {value.run_name}"
        )
        return data, [("Creates", made)]
    data = [("Rows", f"{which}, from {value.source_file}")]
    if value.batch_requested:
        data += batch
    if value.recipe_field:
        data.append(
            (
                "",
                f"recipe chosen per row by column {value.recipe_field}; "
                f"blank cells use {value.recipe_name}",
            )
        )
        data += [
            (
                "",
                f"{item.recipe_name}: {_row_count(item.total_rows)} ({item.named_rows} named)"
                + ("" if item.is_known else ", no such recipe"),
            )
            for item in value.recipe_breakdown
        ]
    data += _unsendable_lines(value.unsendable_rows)
    return data, [("Name", f"{value.run_name} (new)")]


def _resume_sending(value: runs.ResumeRunPlan) -> tuple[list[Fact], list[Fact]]:
    count = len(value.target_job_ids)
    noun = "row" if count == 1 else "rows"
    data: list[Fact] = [("Rows", f"{count} {value.scope} {noun}")]
    if value.target_job_ids:
        data.append(("", f"jobs {_job_ranges(value.target_job_ids)}"))
        if value.batch_requested:
            data.append(("", "as one Gemini batch"))
        elif value.batch_display_name:
            data.append(("", "as separate requests, not as a batch"))
    data += _unsendable_lines(value.unsendable_rows)
    run: list[Fact] = [("Name", value.run_name)]
    if value.batch_action:
        run += [
            ("Batch action", value.batch_action),
            ("Batch state", value.expected_batch_state),
            ("Batch name", value.batch_display_name),
            ("Attestation", value.abandonment_attestation),
        ]
    if value.empty_target_reason:
        run.append(("No targets", value.empty_target_reason))
    if value.rerun_resolved:
        run.append(("Replay counts", value.replay_counts))
    if value.batch_action is None:
        run.append(
            (
                "Possibly billed",
                f"{value.possibly_billed_count} of {count} {noun} may already have cost money",
            )
        )
        if value.failure_reason_counts:
            words = {"invalid_answer": "Invalid response"}
            reasons = ", ".join(
                f"{words.get(reason, reason.replace('_', ' ').capitalize())}: {number}"
                for reason, number in sorted(value.failure_reason_counts.items())
            )
            run += [
                ("Failure reasons", reasons),
                (
                    "Billing note",
                    "A declined-by-convention response has unverified billing; it is not "
                    "proof the request was free.",
                ),
            ]
    run.append(("Run so far", counts(value.job_counts)))
    return data, run


def _applied_plan_page(value: Plan, title: str) -> Page:
    """What an applied preview did, in place of what it would do."""
    if isinstance(value, samples.SampleRunPlan):
        count, names = value.total_jobs, list(value.planned_run_names.values())
    elif isinstance(value, runs.ResumeRunPlan):
        count, names = len(value.target_job_ids), [value.run_name]
    else:
        count, names = _sent_of(value)[0], [value.run_name]
    approved = _row_count(count)
    if value.unsendable_rows:
        approved += f", {len(value.unsendable_rows)} of which could not be sent"
    part = Page(title, "This preview was already applied. Applying it again sends nothing.")
    part.facts("Data", [("Approved", approved)]).facts("Run", [("Name", _listed(names))])
    _add_recipes(part, _asking(value))
    return part


def _skill_install_page(value: skills.SkillInstallPlan, title: str) -> Page:
    changes = [target for target in value.targets if target.state != "current"]
    told = (
        f"The skill would be installed in {_row_count(len(changes), 'place')}."
        if changes
        else "The skill is already installed."
    )
    part = Page(title, f"{told} Nothing has been changed.")
    part.facts("Data", [("Source", value.source), ("Version", value.version)])
    for target in value.targets:
        rows: list[Fact] = [(f"{target.state} {target.kind}", target.path)]
        if target.link_to:
            rows.append(("points to", target.link_to))
        part.facts("Files", rows + _skill_difference_rows(target.installed_version, value.version))
    if value.same_folder:
        part.facts("Files", [("same folder", value.same_folder)])
    return part.labelled()


def _skill_removal_page(value: skills.SkillRemovalPlan, title: str) -> Page:
    going = [target for target in value.targets if target.state != "keep"]
    told = (
        f"The skill would be removed from {_row_count(len(going), 'place')}."
        if going
        else "There is no skill of GenMaster's to remove."
    )
    part = Page(title, f"{told} Nothing has been changed.")
    words = {"remove": "remove", "remove_changed": "remove changed", "keep": "keep"}
    for target in value.targets:
        rows: list[Fact] = [(f"{words[target.state]} {target.kind}", target.path)]
        if target.state == "keep":
            rows.append(("", "not installed by GenMaster"))
        elif target.state == "remove_changed":
            rows += _skill_difference_rows(target.installed_version, value.version)
        part.facts("Files", rows)
    return part.labelled()


def _skill_difference_rows(installed: str | None, current: str) -> list[Fact]:
    return [("installed", _skill_versions(installed, current))] if installed else []


def _skill_versions(installed: str, current: str) -> str:
    if installed == current:
        return f"version {installed} like this one, but its text differs"
    return f"version {installed}, and this is {current}"


def _from_columns(columns: Sequence[str]) -> str:
    return f"from {_listed(columns)}" if columns else ""


def _render_shown_request(part: Page, shown: ShownRequest) -> None:
    """The request as the provider will get it, then what stays behind."""
    parts = shown.part_columns
    passages = []
    if shown.instructions is not None:
        system = _from_columns(parts.get("system_instruction", []) if parts else [])
        prompt = "Prompt" if parts is None else "System prompt"
        passages.append(Passage(prompt, system, shown.instructions))
    if parts is None:
        passages.append(Passage("Message", _from_columns(shown.message_columns), shown.message))
    else:
        passages.append(Passage("User prompt", _from_columns(parts["template"]), shown.message))
    if shown.schema is not None:
        in_prompt = "prompt" if parts is None else "system prompt"
        where = in_prompt if shown.schema_mode == "schema-in-prompt" else "request"
        passages.append(
            Passage(
                "Response must match",
                f"the schema, in the {where}",
                "\n".join(_schema_lines(shown.schema)),
            )
        )
    page.keep_whole(*(item.name for item in shown.files))
    files = [f"{item.name} ({item.mime_type})" for item in shown.files]
    passages.append(Passage("Files", _listed(files) or "none"))
    if shown.row_options is not None:
        settings = json.dumps(shown.row_options, ensure_ascii=False)
        passages.append(Passage("Extra settings", settings))
    if shown.columns_not_sent:
        passages.append(Passage("Not sent", _listed(shown.columns_not_sent)))
    title = f"Request · row {shown.row} of {shown.row_count}, as {shown.recipe_name} would send it"
    if shown.source_row != int(shown.row):
        title += f" (row {shown.source_row} of your data)"
    warning = None
    if shown.problem:
        warning = f"This row will fail without being sent. {shown.problem}"
    elif shown.blank_columns:
        warning = f"Blank in this row: {_listed(shown.blank_columns)}"
    # After the facts, so that these stay beside the line that asks for approval.
    part.quote("Run", title, passages, warning=warning)


def _schema_lines(schema: dict[str, Any]) -> list[str]:
    """Each property and its kind, on one line. JSONL output carries the whole schema."""
    required = schema.get("required", [])
    lines = []
    for name, spec in schema.get("properties", {}).items():
        spec = spec if isinstance(spec, dict) else {}
        if "enum" in spec:
            kind = " | ".join(str(value) for value in spec["enum"])
        else:
            kind = spec.get("type") or spec.get("$ref", "any").rsplit("/", 1)[-1]
            kind = " or ".join(kind) if isinstance(kind, list) else str(kind)
        lines.append(f"{name}: {kind}" + ("" if name in required else " (optional)"))
    return lines


def _flat(text: str) -> str:
    return page.flat(text) or "(blank)"


# Cards on one screen, and source columns on one card.
_CARDS_SHOWN = 20
_CARD_COLUMNS = 6


def _answers_said(value: answers.RunAnswersView) -> Said:
    if value.job_id is not None:
        [row] = value.rows
        return f"Row {row.job_id} of {value.run_name}: {row.status}.", "plain"
    accepted = sum(row.accepted_after_failed_check for row in value.rows)
    usable = value.answered_rows - accepted
    told = f"{usable} of {value.row_count} rows have a usable response."
    if accepted:
        verb = "was" if accepted == 1 else "were"
        told += f" {accepted} more {verb} accepted after a failed check."
    return told, "success" if usable or accepted else "warning"


def _render_answers(part: Page, value: answers.RunAnswersView) -> None:
    if value.job_id is not None:
        _render_one_answer(part, value)
        return
    part.note(f"Run {value.run_name}.")
    # Rows still in a batch, or lost with one, have nothing to judge.
    handled = [row for row in value.rows if row.status != "pending" or row.answer is not None]
    for note in _unanswered_notes(value, in_batch=len(value.rows) - len(handled)):
        part.note(note)
    part.record(
        "Data",
        "How the responses fall",
        [
            (column, " · ".join(f"{word} {count}" for word, count in found.items()))
            for column, found in value.tallies.items()
        ],
    )
    part.cards([_answer_card(row, value.columns_were_chosen) for row in handled[:_CARDS_SHOWN]])
    if (more := len(handled) - _CARDS_SHOWN) > 0:
        part.next(
            [f"{_row_count(more, 'more row')}. Export the run, or use --output jsonl, "
             "to see them all."]
        )


def _row_count(count: int, noun: str = "row") -> str:
    first, *rest = noun.split(" of ")
    return " of ".join([f"{count} {first}{'' if count == 1 else 's'}", *rest])


def _unanswered_notes(value: answers.RunAnswersView, *, in_batch: int) -> list[str]:
    """Where the rows without a card are."""
    notes = [_batch_note(in_batch, live=value.batch_is_live)] if in_batch else []
    unsent = dict(value.unsent_statuses)
    skipped, pending = unsent.pop("skipped", 0), unsent.pop("pending", 0)
    if failed := sum(unsent.values()):
        it = "it was" if failed == 1 else "they were"
        notes.append(
            f"{_row_count(failed)} failed before {it} sent. Run inspect without --answers says why."
        )
    if skipped:
        verb = "was" if skipped == 1 else "were"
        notes.append(f"{_row_count(skipped)} {verb} skipped without being sent.")
    if pending:
        verb = "has" if pending == 1 else "have"
        notes.append(f"{_row_count(pending)} {verb} not been sent yet.")
    return notes


def _batch_note(count: int, *, live: bool) -> str:
    if live:
        verb = "is" if count == 1 else "are"
        return f"{_row_count(count)} {verb} in a Gemini batch whose responses are not saved yet."
    verb, them = ("was", "it") if count == 1 else ("were", "them")
    return (
        f"{_row_count(count)} {verb} in a Gemini batch that gave no response for {them}. "
        f"Google may have charged for {them}."
    )


def _answer_card(row: answers.AnsweredRow, columns_were_chosen: bool) -> Card:
    source = list(row.source_row_data.values())
    sent = source if columns_were_chosen else list(row.sent.values()) or source[:1]
    lines = [_flat(text) for text in sent[:_CARD_COLUMNS]]
    if len(sent) > _CARD_COLUMNS:
        lines.append(f"and {len(sent) - _CARD_COLUMNS} more columns")
    if row.answer is None:
        return Card(row.job_id, f"[{row.status}]", lines, "gm.warning")
    named = len(row.answer) > 3
    headline = " · ".join(
        f"{name}: {_flat(_answer_text(item))}" if named else _flat(_answer_text(item))
        for name, item in row.answer.items()
    )
    if row.earlier_answer:
        headline += " (response from before a failed rerun)"
    if row.accepted_after_failed_check:
        headline += " (accepted after a failed check)"
    return Card(row.job_id, headline, lines)


def _render_one_answer(part: Page, value: answers.RunAnswersView) -> None:
    [row] = value.rows
    if row.status == "pending" and row.answer is None:
        part.note(_batch_note(1, live=value.batch_is_live))
    passages = [Passage(name, text=text) for name, text in row.source_row_data.items()]
    part.quote("Data", "Your row", passages)
    if row.answer is not None:
        notes = ["Accepted after a failed check."] if row.accepted_after_failed_check else []
        if row.earlier_answer:
            notes.append("From before a failed rerun.")
        elif notes and row.last_error:
            notes.append(page.outside(row.last_error))
        part.quote(
            "Data",
            "The response",
            [Passage(name, text=_answer_text(item)) for name, item in row.answer.items()],
            warning=" ".join(notes) or None,
        )
        return
    came_back = [Passage("What came back", text=row.unusable_answer)] if row.unusable_answer else []
    part.quote(
        "Data",
        "No usable response",
        came_back,
        warning=f"Not usable. {page.outside(row.last_error or row.status)}"
        if came_back
        else page.outside(row.last_error or row.status),
    )


def _answer_text(value: object) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _resume_recipes(value: runs.ResumeRunPlan) -> dict[str, _RecipeFacts]:
    return {
        name: _RecipeFacts(
            generation=generation,
            prompt_mode=value.prompt_mode.get(name),
            selected_fields=value.selected_fields.get(name, []),
            prompt_roles=value.prompt_roles.get(name),
            structured_output=value.structured_outputs.get(name, False),
            attachment_path_fields=value.attachment_path_fields.get(name, []),
            attachment_forecast=value.attachment_forecasts.get(name),
            provider_options_field=value.provider_options_field.get(name),
            credential_source=value.credential_source.get(name),
            credential_checked=value.credential_checked,
            request_fields=value.request_fields.get(name, []),
            schema_warnings=value.schema_warnings.get(name, []),
            batch=value.batch_requested,
        )
        for name, generation in value.generations.items()
    }


def _unsendable_lines(
    rows: Sequence[runs.UnsendableRow], *, name_recipe: bool = False
) -> list[Fact]:
    if not rows:
        return []
    count = "1 row" if len(rows) == 1 else f"{len(rows)} rows"
    lines: list[Fact] = [("Will fail", f"{count}, without being sent")]
    for item in rows[:5]:
        recipe = f" ({item.recipe_name})" if name_recipe else ""
        lines.append(("", f"{item.row}{recipe}: {item.reason}"))
    if len(rows) > 5:
        lines.append(("", f"and {len(rows) - 5} more"))
    return lines


def _missing_key_lines(missing: Mapping[str, str]) -> list[Fact]:
    """Keys that stop this send although only the run's other rows use them."""
    return [
        ("Will not start", f"{variable} missing, which recipe {name} needs for other rows")
        for name, variable in missing.items()
    ]


@dataclass(frozen=True)
class _RecipeFacts:
    """What one recipe's requests carry, as a preview shows it."""

    generation: runs.RecipeGenerationConfig
    prompt_mode: str | None
    selected_fields: Sequence[str]
    prompt_roles: PromptRoles | None
    structured_output: bool
    attachment_path_fields: Sequence[str]
    attachment_forecast: runs.AttachmentForecast | None
    provider_options_field: str | None
    credential_source: str | None
    credential_checked: bool
    request_fields: Sequence[str]
    schema_warnings: Sequence[str]
    batch: bool = False

    @property
    def key_is_missing(self) -> bool:
        return self.credential_checked and self.credential_source is None


def _recipe_facts(
    item: runs.ProductionRecipePlan | samples.SampleRecipePlan | runs.WrapperRunPlan,
    *,
    batch: bool = False,
) -> _RecipeFacts:
    return _RecipeFacts(
        generation=item.generation,
        prompt_mode=item.prompt_mode,
        selected_fields=item.selected_fields,
        prompt_roles=item.prompt_roles,
        structured_output=item.structured_output,
        attachment_path_fields=item.attachment_path_fields,
        attachment_forecast=item.attachment_forecast,
        provider_options_field=item.provider_options_field,
        credential_source=item.credential_source,
        credential_checked=item.credential_checked,
        request_fields=item.request_fields,
        schema_warnings=item.schema_warnings,
        batch=batch,
    )


def _add_recipes(part: Page, asking: Mapping[str, _RecipeFacts]) -> None:
    """What the requests carry, ask, and expect, where they go, and at what pace."""
    part.facts("Data", _shared("Sends", {name: _sends(f) for name, f in asking.items()}))
    for name, facts in asking.items():
        expects = (
            "structured output, checked against the schema"
            if facts.structured_output
            else "free text"
        )
        rows = [*_asking_rows(facts.prompt_roles, facts.prompt_mode), ("Response", expects)]
        if facts.schema_warnings:
            rows.append(("Schema warnings", _listed(facts.schema_warnings)))
        part.facts("Recipe", rows, name=name)
    model: dict[str, dict[str, Text | str]] = {"To": {}, "Key": {}, "Request": {}}
    pace: dict[str, str] = {}
    for name, facts in asking.items():
        generation = facts.generation
        address = f" · {generation.base_url}" if generation.base_url else ""
        model["To"][name] = f"{generation.api_format} · {generation.model}{address}"
        model["Key"][name] = _key_text(
            generation.api_key_env, facts.credential_source, facts.credential_checked
        )
        model["Request"][name] = _listed(facts.request_fields)
        pace[name] = _settings_line(generation, facts.provider_options_field, batch=facts.batch)
    for label, values in model.items():
        part.facts("Model", _shared(label, values))
    part.facts("Run", _shared("Settings", pace))


def _shared(label: str, values: Mapping[str, Text | str]) -> list[Fact]:
    """One line when every recipe has the same value, else a line for each recipe."""
    said = {name: value for name, value in values.items() if str(value)}
    if len({str(value) for value in values.values()}) <= 1:
        return [(label, value) for value in list(said.values())[:1]]
    return [
        (label if not index else "", Text.assemble(f"{name}: ", value))
        for index, (name, value) in enumerate(said.items())
    ]


def _sends(facts: _RecipeFacts) -> str:
    sends = f"columns {_listed(facts.selected_fields)}" if facts.selected_fields else "no columns"
    if not facts.attachment_path_fields:
        return f"{sends} · no files"
    sends += f" · files from {_listed(facts.attachment_path_fields)}"
    if facts.attachment_forecast is None:
        return sends
    return f"{sends} ({_attachment_summary(facts.attachment_forecast)})"


def _key_text(variable: str | None, source: str | None, checked: bool) -> Text:
    name = variable or "key"
    if not checked:
        return Text(f"{name} not checked; recovery sends nothing")
    if source == "not_needed":
        return Text("none needed for an address on this computer")
    where = {"project": "in the project's .env", "environment": "in your environment"}
    if source in where:
        return Text.assemble(("✓ ", "gm.success"), f"{name} found {where[source]}")
    return Text.assemble(("✗ ", "gm.error"), f"{name} missing")


def _asking_rows(roles: PromptRoles | None, mode: str | None) -> list[Fact]:
    if roles is None:
        return [("Prompt", mode or "default")]
    instructions = roles.instructions
    if mode == "customized":
        rows: list[Fact] = [
            ("Prompt", f"user prompt {roles.user.file} with {_listed(roles.user.fields)}")
        ]
        if instructions is not None:
            rows.append(
                ("", f"system prompt {instructions.file} with {_listed(instructions.fields)}")
            )
    else:
        rows = [("Prompt", instructions.file if instructions else "none")]
        if roles.user.file:
            rows.append(("", f"then suffix {roles.user.file}"))
    if roles.schema_block:
        part = "system prompt" if mode == "customized" else "prompt"
        rows.append(("", f"schema appended to the {part} ({roles.schema_block})"))
    return rows


def _settings_line(
    generation: runs.RecipeGenerationConfig, provider_options_field: str | None, *, batch: bool
) -> str:
    # The batch service paces its own work, so neither setting applies to a batch.
    parts = (
        []
        if batch
        else [f"{generation.concurrency} at a time", f"up to {generation.retry_count} retries"]
    )
    if not batch and generation.timeout_seconds != recipes.DEFAULT_TIMEOUT_SECONDS:
        parts.append(f"waits up to {generation.timeout_seconds} s for each response")
    for label, setting in (
        ("max output tokens", generation.max_output_tokens),
        ("thinking", generation.thinking_level),
        ("media resolution", generation.media_resolution),
    ):
        if setting is not None:
            parts.append(f"{label} {setting}")
    if generation.strict_schema:
        parts.append("strict schema")
    if generation.extra_body:
        parts.append(f"extra settings {_listed(sorted(generation.extra_body))}")
    if provider_options_field:
        parts.append(f"extra settings per row from {provider_options_field}")
    return " · ".join(parts)


def _job_ranges(job_ids: Sequence[str]) -> str:
    """0005, 0006, 0007, 0009 -> 0005–0007, 0009."""

    ranges: list[list[str]] = []
    for job_id in job_ids:
        if (
            ranges
            and job_id.isdigit()
            and ranges[-1][-1].isdigit()
            and int(job_id) == int(ranges[-1][-1]) + 1
        ):
            ranges[-1].append(job_id)
        else:
            ranges.append([job_id])
    return ", ".join(group[0] if len(group) == 1 else f"{group[0]}–{group[-1]}" for group in ranges)


def _table_rows(table: SourceTable | None) -> list[Fact]:
    if table is None:
        return []
    found = f"{_row_count(table.rows, 'row')}, {_row_count(table.columns, 'column')}"
    if table.separator is not None:
        found += f", separated by {table.separator}s"
    if table.sheet is not None:
        hidden = ", which Excel hides" if table.sheet_is_hidden else ""
        found += f", from sheet {table.sheet}{hidden}"
    rows: list[Fact] = [("Found", found)]
    if table.hidden_rows or table.hidden_columns:
        hidden = [
            _row_count(count, noun)
            for count, noun in ((table.hidden_rows, "row"), (table.hidden_columns, "column"))
            if count
        ]
        rows.append(("Hidden in Excel", f"{' and '.join(hidden)}, included"))
    return rows


def _result_facts(value: object) -> list[tuple[Kind, list[Fact]]]:
    """The facts of a value, under the heading each belongs to."""
    match value:
        case runs.StopRunResult():
            return [("Run", [("Name", value.run_name), ("Stopped", value.stopped)])]
        case projects.ProjectResult():
            hidden = value.hidden_file_count
            return [
                (
                    "Data",
                    [
                        ("Project", value.project_name),
                        *_table_rows(value.table),
                        *_known("Scanned files", value.scanned_file_count),
                        *([("Hidden files left out", hidden)] if hidden else []),
                    ],
                ),
                ("Files", [("Folder", value.project_root), *_known("Source", value.source_file)]),
            ]
        case projects.ProjectSummary():
            return [
                ("Data", [("Project", value.project_name)]),
                ("Recipe", [("Default recipe", value.default_recipe)]),
                ("Files", [("Folder", value.project_root), *_known("Problem", value.problem)]),
            ]
        case projects.ProjectView():
            return [
                (
                    "Data",
                    [
                        ("Project", value.project_name),
                        ("Sample sets", _listed(value.sample_sets)),
                        ("Recipe column", value.config.project.recipe_field),
                    ],
                ),
                (
                    "Recipe",
                    [
                        ("Recipes", _listed(value.recipes)),
                        ("Default recipe", value.config.project.default_recipe),
                    ],
                ),
                ("Files", [("Folder", value.project_root)]),
            ]
        case projects.ApiKeyStatus():
            return [
                (
                    "Model",
                    [
                        ("Variable", value.variable),
                        ("Configured", value.is_set),
                        ("Source", value.source),
                        ("Suffix", value.suffix),
                    ],
                ),
                ("Files", [("Project env", value.env_path)]),
            ]
        case projects.WorkspaceStatus():
            differences: list[Fact] = [
                (
                    "Skill",
                    f"{item.path} is {_skill_versions(item.installed_version, item.version)}. "
                    f"See `{item.check_command}`",
                )
                for item in value.skill_differences
            ]
            return [
                ("Data", [("Projects", value.project_count)]),
                ("Files", [("Folder", value.workspace_root), *differences]),
            ]
        case recipes.RecipeSummary():
            return [
                (
                    "Recipe",
                    [
                        ("Recipe", value.recipe_name),
                        ("Prompt mode", value.prompt_mode),
                        ("Structured output", value.structured_output),
                    ],
                ),
                ("Model", [("Model", value.model)]),
            ]
        case recipes.RecipeView():
            return _recipe_view_facts(value)
        case runs.ProductionRunResult() | runs.ResumeRunResult():
            return _run_result_facts(value)
        case runs.RunSummary():
            return _run_summary_facts(value)
        case runs.RunStatusResult():
            ready = value.export_status
            batch = value.reconciliation.manifest
            checked: list[Fact] = []
            if batch is not None:
                checked = [("Batch", batch.state), ("Batch name", batch.display_name)]
                if value.wait_result is not None:
                    checked.append(("Batch wait", value.wait_result.outcome))
                note = value.reconciliation.note or page.outside(batch.last_error or "")
                checked.append(("Batch note", note))
            return [
                *_run_summary_facts(value.summary),
                ("Run", checked),
                (
                    "Files",
                    [
                        ("Export ready", f"{ready.export_ready_jobs}/{ready.required_jobs}"),
                        ("Partial", ready.partial),
                        *_earlier_answer_rows(ready.earlier_answer_job_ids),
                    ],
                ),
            ]
        case runs.AcceptAttemptResult() | runs.SkipJobResult():
            accepted = isinstance(value, runs.AcceptAttemptResult)
            return [
                ("Data", [("Project", value.project_name)]),
                (
                    "Run",
                    [
                        ("Name", value.run_name),
                        ("Job", value.job_id),
                        *([("Attempt", value.attempt_id)] if accepted else []),
                        ("Reason", value.reason),
                        ("State", value.run_state),
                        ("Next action", value.next_action),
                    ],
                ),
            ]
        case runs.ExportResult():
            return [
                (
                    "Data",
                    [
                        ("Project", value.project_name),
                        ("Rows", _written_line(value)),
                        *_answer_status_rows(value),
                        *_status_column_rows(value.status_column),
                        *_earlier_answer_rows(value.earlier_answer_job_ids),
                        *_excel_limit_rows(value, "export with --format csv"),
                        *_formula_rows(value.formula_like_cells),
                    ],
                ),
                (
                    "Run",
                    [
                        ("Name", value.run_name),
                        ("State", value.run_state),
                        ("Partial", value.partial),
                    ],
                ),
                ("Files", [("File", value.export_path)]),
            ]
        case samples.SampleRunResult():
            facts: list[tuple[Kind, list[Fact]]] = [
                (
                    "Data",
                    [
                        ("Project", value.project_name),
                        ("Sample set", value.sample_set_name),
                        *_excel_limit_rows(value, "read events.jsonl in the run's folder"),
                    ],
                )
            ]
            for item in value.runs:
                rows = _execution_stop_rows(item.execution_stop)
                named = [("Recipe", item.recipe_name), ("Rows", counts(item.job_counts))]
                facts.append(("Run", [*named, *rows, ("Name", item.run_name)]))
            return [*facts, ("Files", _known("Comparison", value.comparison_path))]
        case samples.SampleSetSummary():
            return [
                (
                    "Data",
                    [
                        ("Name", value.sample_set_name),
                        ("Selection", value.selection_mode),
                        ("Rows", value.selected_row_count),
                    ],
                )
            ]
        case samples.SampleSetView():
            return [
                (
                    "Data",
                    [
                        ("Project", value.project_name),
                        ("Name", value.sample_set_name),
                        ("Rows", value.manifest.selected_row_count),
                    ],
                ),
                ("Files", [("Subset", value.subset_path), ("Folder", value.sample_set_root)]),
            ]
        case samples.ComparisonResult():
            return [
                (
                    "Data",
                    [
                        ("Project", value.project_name),
                        *_excel_limit_rows(value, "read events.jsonl in the run's folder"),
                    ],
                ),
                ("Run", [("Runs", _listed(value.run_names))]),
                (
                    "Files",
                    [("Workbook", value.workbook_path), ("Folder", value.comparison_root)],
                ),
            ]
        case skills.SkillInstallResult() | skills.SkillRemovalResult():
            return [("Files", [(target.outcome, target.path) for target in value.targets])]
    raise TypeError(f"No human result renderer for {type(value).__name__}.")


def _known(label: str, value: object) -> list[Fact]:
    """A fact that is left out, and not listed as unset, when there is nothing to say."""
    return [] if value is None else [(label, value)]


def _listed(values: Iterable[object]) -> str:
    return ", ".join(map(page.named, values))


def _recipe_view_facts(value: recipes.RecipeView) -> list[tuple[Kind, list[Fact]]]:
    config = value.config
    customized = config.prompt.mode == "customized"
    return [
        (
            "Data",
            [
                ("Project", value.project_name),
                ("Columns to send", _listed(config.input.selected_fields)),
                ("Attachment columns", _listed(config.input.attachment_path_fields)),
                ("Extra settings column", config.input.provider_options_field),
            ],
        ),
        (
            "Recipe",
            [
                ("Name", value.recipe_name),
                ("Prompt mode", config.prompt.mode),
                (
                    "System prompt file" if customized else "Prompt file",
                    config.prompt.system_prompt_file,
                ),
                (
                    "User prompt file" if customized else "User suffix",
                    config.prompt.prompt_file if customized else config.prompt.user_suffix_file,
                ),
                ("Structured output", config.schema_config.structured_output),
                ("Schema", config.schema_config.schema_file),
                ("Strict schema", config.generation.strict_schema or None),
                ("Assets", _listed(value.asset_files)),
            ],
        ),
        *_generation_facts(config.generation),
    ]


def _run_result_facts(
    value: runs.ProductionRunResult | runs.ResumeRunResult,
) -> list[tuple[Kind, list[Fact]]]:
    rows: list[Fact] = [
        ("Rows", counts(value.job_counts)),
        ("State", value.run_state),
        *_execution_stop_rows(value.execution_stop),
        ("Name", value.run_name),
    ]
    if isinstance(value, runs.ResumeRunResult):
        rows += _known("Batch action", value.batch_action)
    elif value.request_reused:
        rows.append(("Request reused", True))
    if isinstance(value, runs.ProductionRunResult) and (batch := value.batch) is not None:
        rows += [
            ("Batch", batch.state),
            ("Batch name", batch.display_name),
            ("Provider state", batch.provider_state),
            ("Submitted jobs", batch.submitted_job_count),
            ("Uncertain", batch.uncertain),
            ("Last error", batch.last_error),
        ]
    return [
        ("Run", rows),
        ("Files", [("Folder", value.run_path), *_known("Log", value.log_path)]),
    ]


def _run_summary_facts(value: runs.RunSummary) -> list[tuple[Kind, list[Fact]]]:
    approval = value.approval.get("route") if value.approval else "unavailable"
    return [
        ("Data", [("Selected rows", value.selected_row_count)]),
        ("Recipe", [("Recipe", value.recipe_name)]),
        ("Model", _provider_report_rows(value.provider_report_summary)),
        (
            "Run",
            [
                ("Rows", counts(value.job_counts)),
                ("State", value.run_state),
                ("Name", value.run_name),
                ("Label", value.label),
                ("Execution mode", value.execution_mode),
                ("Local execution", value.liveness.get("running", False)),
                ("Holding command", value.liveness.get("command")),
                ("Approval", approval),
                ("Later approvals", _listed(item.get("route") for item in value.approval_history)),
                ("Next action", value.next_action),
            ],
        ),
    ]


def _written_line(value: runs.ExportResult) -> str:
    missing = value.without_response_by_status
    parts = [f"{value.rows_written - value.rows_without_response} with a response"]
    parts += [f"{count} {status}" for status, count in sorted(missing.items())]
    line = f"{_row_count(value.rows_written, 'row')} written: {', '.join(parts)}"
    left_out = sum(value.job_counts.values()) - value.rows_written
    return f"{line}; {left_out} without one left out" if left_out else line


def _answer_status_rows(value: runs.ExportResult) -> list[Fact]:
    """Said when a row with a response is not simply completed, which the count above hides."""
    answered = Counter(value.rows_by_status)
    answered.subtract(value.without_response_by_status)
    answered = {status: count for status, count in answered.items() if count}
    if set(answered) <= {"completed"}:
        return []
    return [("With a response", counts(answered))]


def _status_column_rows(name: str | None) -> list[Fact]:
    """Said only when the data already uses the usual name."""
    if name in {None, runs.STATUS_COLUMN}:
        return []
    return [("Status column", f"{name}, because another column is called {runs.STATUS_COLUMN}")]


def _earlier_answer_rows(job_ids: list[str]) -> list[Fact]:
    if not job_ids:
        return []
    rows = "1 row" if len(job_ids) == 1 else f"{len(job_ids)} rows"
    shown = ", ".join(job_ids[:5]) + (", ..." if len(job_ids) > 5 else "")
    return [
        ("Earlier responses", f"{rows} ({shown}): the latest attempt failed, so the response from "
                            "before it is used"),
    ]


def _excel_limit_rows(
    value: runs.ExportResult | samples.SampleRunResult | samples.ComparisonResult, full_text: str
) -> list[Fact]:
    changes = []
    if value.shortened_cells:
        changes.append(f"{_cells(value.shortened_cells)} cut to 32,767 characters")
    if value.cleaned_cells:
        changes.append(f"control characters removed from {_cells(value.cleaned_cells)}")
    if not changes:
        return []
    return [
        ("Excel limits", f"{' and '.join(changes)}. For the full text, {full_text}"),
    ]


def _formula_rows(count: int) -> list[Fact]:
    if not count:
        return []
    begin, them = ("begins", "it") if count == 1 else ("begin", "them")
    return [
        ("Spreadsheets", f"{_cells(count)} {begin} like a formula, and a spreadsheet may run "
                         f"{them} when it opens this file. The Excel format is safe to open: "
                         "export with --format xlsx"),
    ]


def _cells(count: int) -> str:
    return "1 cell" if count == 1 else f"{count} cells"


def _render_error_context(part: Page, context: ErrorContext) -> None:
    part.record("Run", context.category, [("Why it matters", context.why)])
    part.next(list(context.next_steps))


def _for_run_type(context: ErrorContext, run_type: str) -> ErrorContext:
    # Remedies name production run commands; a sample's own next step is a new sample.
    return replace(context, next_steps=()) if run_type == "sample" else context


def _attempt_extraction_detail(attempt: runs.JobAttemptView) -> str:
    if attempt.extraction is None:
        return ""
    attempts = " > ".join(item["step"] for item in attempt.extraction["attempts"])
    step = attempt.extraction["step"] or "none"
    return f"extraction: {step}; attempts: {attempts}. "


def _attempt_provider_report_detail(attempt: runs.JobAttemptView) -> str:
    if attempt.provider_report is None:
        return "Provider report: not reported. "
    usage = attempt.provider_report.get("usage", {})
    model = attempt.provider_report.get("served_model", "not reported")
    detail = (
        f"Provider report: model {model}; "
        f"tokens in {_reported_count(usage.get('input_tokens'))}, "
        f"out {_reported_count(usage.get('output_tokens'))}, "
        f"reasoning {_reported_count(usage.get('reasoning_tokens'))}. "
    )
    if attempt.provider_mismatches:
        detail += "Provider mismatches: " + "; ".join(attempt.provider_mismatches) + ". "
    return detail


def _reported_count(value: object) -> object:
    return value if isinstance(value, int) and not isinstance(value, bool) else "not reported"


def _provider_report_rows(summary: dict[str, object]) -> list[Fact]:
    attempt_count = summary.get("attempt_count", 0)
    rows: list[Fact] = [
        ("Attempts reported", f"{summary.get('reported_attempt_count', 0)}/{attempt_count}")
    ]
    labels = (
        ("input_tokens", "Input tokens"),
        ("output_tokens", "Output tokens"),
        ("reasoning_tokens", "Reasoning tokens"),
    )
    totals = summary.get("usage_totals", {})
    for key, label in labels:
        counter = totals.get(key, {}) if isinstance(totals, dict) else {}
        if not isinstance(counter, dict) or counter.get("total") is None:
            value = f"not reported ({attempt_count} attempts)"
        else:
            value = (
                f"{counter['total']} across {counter['reported_attempt_count']}/"
                f"{attempt_count} attempts"
            )
        rows.append((label, value))
    rows.append(("Rows with mismatches", summary.get("mismatching_row_count", 0)))
    return rows


def _attempts(
    part: Page, attempts: Sequence[runs.JobAttemptView], *, unnamed: str, reports: bool = False
) -> None:
    lines = []
    for attempt in attempts:
        flags = [
            word
            for word, given in (("selected", attempt.is_selected), ("latest", attempt.is_latest))
            if given
        ]
        head = f"{attempt.attempt_id}: {attempt.outcome or unnamed}"
        details = [
            f"{head} ({', '.join(flags)})" if flags else head,
            "Projected recovery, not persisted." if reports and attempt.recovery_projected else "",
            f"Possibly billed: {attempt.possibly_billed}; "
            f"dispatch marker: {attempt.dispatch_marker_present}; "
            f"retry safety: {attempt.retry_safety}.",
            _attempt_provider_report_detail(attempt) if reports else "",
            _attempt_extraction_detail(attempt),
            attempt.validation_error or "",
        ]
        lines.append("\n".join(filter(None, map(page.flat, details))))
    part.lines("Run", "Attempts", lines or ["none"])


def _render_inspection(part: Page, value: runs.RunInspectionResult) -> None:
    inspection = value.inspection
    if value.resolution_message and not value.resolution_message.startswith("Using requested"):
        # A label can move to another run, so it says which one it found.
        part.note(f"{value.resolution_message.rstrip('.')}, which is {value.run_name}.")
    contract: list[Fact] = [
        ("Frozen version", inspection.parameter_contract_version),
        ("Current version", inspection.current_parameter_contract_version),
        ("Can be sent", inspection.dispatch_contract_current),
    ]
    if inspection.evidence_warning:
        part.note(inspection.evidence_warning, "warning")
    if inspection.dispatch_contract_reason:
        part.note(f"Dispatch blocked. {inspection.dispatch_contract_reason}", "warning")
    if isinstance(inspection, runs.JobInspectionView):
        part.facts(
            "Run",
            [
                ("Name", value.run_name),
                ("Job", inspection.job_id),
                ("Status", inspection.status),
                ("Selected attempt", inspection.selected_attempt),
                ("Latest attempt", inspection.latest_attempt),
                ("Last error", inspection.last_error),
                ("Batch owns jobs", inspection.provider_owned),
                *contract,
            ],
        )
        _attempts(part, inspection.attempts, unnamed="no outcome", reports=True)
        part.next(described(inspection.next_steps))
        if inspection.last_error:
            context = failure_context(
                inspection.operational_error, inspection.last_error, recipe=inspection.recipe_name
            )
            if context is not None:
                _render_error_context(part, _for_run_type(context, inspection.run_type))
        return
    approval = inspection.approval.get("route") if inspection.approval else "unavailable"
    part.facts("Recipe", [("Recipe", inspection.recipe_name)])
    part.facts("Model", _provider_report_rows(inspection.provider_report_summary))
    part.facts(
        "Run",
        [
            ("Rows", counts(inspection.job_counts)),
            ("Name", inspection.run_name),
            ("Label", inspection.label),
            ("Mode", inspection.execution_mode),
            ("Local execution", inspection.liveness.get("running", False)),
            ("Approval", approval),
            ("Later approvals", _listed(item.get("route") for item in inspection.approval_history)),
            ("Batch owns jobs", inspection.provider_owned),
            ("Batch state", inspection.batch_state),
            *contract,
        ],
    )
    ready = f"{inspection.export_ready_jobs}/{inspection.required_jobs}"
    part.facts("Files", [("Export ready", ready), ("Partial", inspection.partial)])
    part.next(described(inspection.next_steps))
    if not inspection.notable_jobs:
        part.note("No notable jobs.")
        return
    part.lines(
        "Run",
        "Jobs needing attention",
        [f"{job.job_id}: {job.status} · {page.flat(job.last_error or 'no error')}"
         for job in inspection.notable_jobs],
    )
    rendered_categories: set[str] = set()
    for job in inspection.notable_jobs:
        context = failure_context(
            job.operational_error,
            job.last_error,
            run=inspection.run_name,
            recipe=inspection.recipe_name,
        )
        if context is None or context.category in rendered_categories:
            continue
        rendered_categories.add(context.category)
        _render_error_context(part, _for_run_type(context, inspection.run_type))


def _render_resolution(part: Page, value: resolution.RunResolutionView) -> None:
    part.facts("Recipe", [("Recipes", _listed(value.recipe_names))])
    part.facts(
        "Run",
        [
            ("Name", value.run_name),
            ("Label", value.label),
            ("State", value.run_state),
            ("Batch", value.batch_state),
            ("Batch owns jobs", value.provider_owned),
            ("Next action", value.next_action),
            ("Required", value.required_jobs),
            ("Export ready", value.export_ready_jobs),
            ("Pending", value.pending_jobs),
            ("Failed", value.failed_jobs),
            ("Skipped", value.skipped_jobs),
        ],
    )
    part.facts("Files", [("Log", value.log_path)])
    if value.categories:
        part.lines(
            "Run",
            "Resolution",
            [f"{category.label}: {len(category.job_ids)}" for category in value.categories],
        )
    if value.skipped_reasons:
        part.lines("Run", "Skipped jobs", [page.flat(reason) for reason in value.skipped_reasons])


def _render_resolution_job(part: Page, value: resolution.ResolutionJobView) -> None:
    part.facts(
        "Data", [("Source row", value.source_row_index)]
    ).facts("Recipe", [("Recipe", value.recipe_name)]).facts(
        "Run",
        [
            ("Job", value.job_id),
            ("Status", value.status),
            ("Selected attempt", value.selected_attempt),
            ("Latest attempt", value.latest_attempt),
            ("Last error", value.last_error),
        ],
    )
    _attempts(part, value.attempts, unnamed="unknown")
    if value.last_error:
        context = failure_context(
            value.operational_error, value.last_error, recipe=value.recipe_name
        )
        if context is not None:
            _render_error_context(part, context)


def _generation_facts(
    value: recipes.RecipeDefinition | runs.RecipeGenerationConfig,
) -> list[tuple[Kind, list[Fact]]]:
    return [
        (
            "Model",
            [
                ("API format", value.api_format),
                ("Model", value.model),
                ("Base URL", value.base_url),
                ("API key variable", value.api_key_env),
                ("Max output tokens", value.max_output_tokens),
                ("Thinking level", value.thinking_level),
                ("Media resolution", value.media_resolution),
                ("Extra settings", value.extra_body or None),
            ],
        ),
        (
            "Run",
            [
                ("Concurrency", value.concurrency),
                ("Retries", value.retry_count),
                ("Wait for each response", f"{value.timeout_seconds} s"),
            ],
        ),
    ]


def _attachment_summary(value: runs.AttachmentForecast | None) -> str:
    if value is None:
        return "none"
    files = "1 file" if value.total_count == 1 else f"{value.total_count} files"
    if not value.first_filenames:
        return files
    page.keep_whole(*value.first_filenames)
    return f"{files}; first: {_listed(value.first_filenames)}"


def _prompt_role_rows(roles: PromptRoles | None, mode: str | None) -> list[Fact]:
    if roles is None:
        return []
    instructions = roles.instructions
    customized = mode == "customized"
    prompt = "System prompt" if customized else "Prompt"
    message = "user prompt" if customized else "message"
    block = f"Appended to {prompt.lower()} ({roles.schema_block})"
    return [
        (f"{prompt} file", instructions.file if instructions else None),
        (f"Columns in {prompt.lower()}", _listed(instructions.fields if instructions else [])),
        *([("Schema block", block)] if roles.schema_block else []),
        ("User prompt file" if customized else "User suffix", roles.user.file),
        (f"Columns in {message}", _listed(roles.user.fields)),
    ]


def render_changes(changes: Mapping[str, tuple[object, object]], *, kind: Kind) -> None:
    """What an edit would change, before it is saved."""
    many = _row_count(len(changes), "setting")
    Page("Changes", f"{many} would change. Nothing is saved yet.").facts(
        kind, [(label, Changed(old, new)) for label, (old, new) in changes.items()]
    ).show()


def render_recipe_prompt_changes(
    request: recipes.UpdateRecipeRequest, changes: dict[str, tuple[object, object]],
) -> None:
    proposed = recipes.preview_recipe_update(request)
    roles = recipes.recipe_request_prompt_roles(proposed)
    many = _row_count(len(changes), "setting")
    Page("Changes", f"{many} would change. Nothing is saved yet.").facts(
        "Recipe", [(label, Changed(old, new)) for label, (old, new) in changes.items()]
    ).record(
        "Recipe", "Prompt roles", _prompt_role_rows(roles, proposed.definition.prompt_mode)
    ).show()
