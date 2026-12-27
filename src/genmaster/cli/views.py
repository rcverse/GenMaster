"""Shared human renderers for typed application plans and results."""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from typing import Any

import typer
from rich.text import Text

from genmaster.app import answers, projects, recipes, resolution, runs, samples, skills
from genmaster.app.shown_request import ShownRequest
from genmaster.cli.present import (
    SYMBOLS,
    AttemptLine,
    Card,
    ErrorContext,
    HumanScreen,
    KvGroup,
    NextStep,
    Passage,
    _infer_error_context,
    complete_context,
    failure_context,
    format_list,
    format_optional,
)
from genmaster.cli.results import CancelledResult, DryRunResult, ExecutionCancelledResult
from genmaster.prompts import PromptRoles
from genmaster.suggest import command
from genmaster.table_input import SourceTable


def _execution_stop_rows(
    stop: dict | None, project: str, run: str, *, sample: bool = False
) -> list[tuple]:
    if not stop:
        return []
    context = _infer_error_context("consecutive row failure limit reached")
    assert context is not None
    context = complete_context(context, project=project, run=run)
    return [
        ("Kill switch fired", stop["kill_switch_fired"]),
        ("Consecutive failures", stop["consecutive_failures"]),
        ("Latest error", stop["latest_error"]),
        # A sample run is read like any other, and cannot be resumed.
        ("Next steps", " ".join(context.next_steps[:1] if sample else context.next_steps)),
    ]


def render_batch_wait_event(event: runs.BatchWaitEvent) -> None:
    manifest = event.manifest
    typer.echo(
        f"Batch poll: {manifest.state} ({manifest.provider_state or 'provider state unavailable'})"
        + (f". {event.note}" if event.note else "")
    )


def render_plan(
    value: object,
    *,
    title: str,
    screen: HumanScreen | None = None,
    shown: Sequence[ShownRequest] = (),
) -> None:
    target = screen or HumanScreen(title)
    for group in _plan_groups(value):
        target.group(group)
    for request in shown:
        _render_shown_request(target, request)
    target.render()


def render_result(value: object, *, title: str, screen: HumanScreen | None = None) -> None:
    target = screen or HumanScreen(title)
    if isinstance(value, DryRunResult):
        target.note("Dry run — nothing was executed.")
    elif isinstance(value, ExecutionCancelledResult):
        target.note("Cancelled — nothing was executed.")
    elif isinstance(value, CancelledResult):
        target.note("Cancelled — nothing was changed.")
    elif isinstance(value, runs.RunInspectionResult):
        target.note(value.resolution_message)
        if value.inspection.evidence_warning:
            target.note(value.inspection.evidence_warning)
        _render_inspection(target, value.inspection)
    elif isinstance(value, answers.RunAnswersView):
        _render_answers(target, value)
    elif isinstance(value, resolution.RunResolutionView):
        _render_resolution(target, value)
    elif isinstance(value, resolution.ResolutionJobView):
        _render_resolution_job(target, value)
    else:
        if isinstance(value, runs.RunStatusResult) and value.reconciliation.manifest is not None:
            checked = value.reconciliation
            if not checked.reconciled and checked.note is None:
                target.note("Job counts reflect local evidence. Status does not poll the provider.")
            if runs.batch_owns_jobs(checked.manifest):
                target.next_steps(
                    runs.batch_screen_steps(
                        value.summary.project_name, value.reconciliation.manifest
                    )
                )
        if isinstance(value, runs.RunStatusResult) and value.summary.evidence_warning:
            target.note(value.summary.evidence_warning)
        for group in _result_groups(value):
            target.group(group)
        if isinstance(value, runs.SkipJobResult) and value.undo_command:
            target.next_steps(
                [NextStep("To bring the row back with the response it has", value.undo_command)],
                title="Undo",
            )
        run_result = value.run if isinstance(value, runs.WrapperRunResult) else value
        if isinstance(run_result, (runs.ProductionRunResult, runs.ResumeRunResult)):
            project, run = run_result.project_name, run_result.run_name
            answered = [
                NextStep("Read the responses", command("run", "inspect", project, run, "--answers"))
            ]
            target.next_steps(
                (answered if run_result.job_counts.get("completed") else [])
                + _next_run_step(
                    project, run, run_result.next_action, run_state=run_result.run_state
                )
            )
    target.render()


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
    values: Sequence[object],
    *,
    title: str,
    empty: str = "None found.",
    screen: HumanScreen | None = None,
) -> None:
    target = screen or HumanScreen(title)
    if not values:
        target.note(empty).render()
        return
    for index, value in enumerate(values, start=1):
        groups = _result_groups(value)
        if len(groups) == 1:
            group = groups[0]
            target.group(KvGroup(_collection_title(value, index), group.rows, group.symbol))
        else:
            for group in groups:
                target.group(group)
    target.render()


def render_recipe_form_context(
    value: recipes.RecipeFormContext, *, screen: HumanScreen | None = None
) -> None:
    target = screen or HumanScreen.inline()
    if value.preview_rows:
        target.table(
            "Source preview",
            value.source_headers,
            [
                [row.get(header, "") for header in value.source_headers]
                for row in value.preview_rows[:3]
            ],
        )
    else:
        target.group(
            KvGroup(
                "Source",
                [
                    ("Columns", format_list(value.source_headers)),
                    ("Rows", "The source has no rows yet."),
                ],
            )
        )
    target.render()


def render_recipe_request_review(value: recipes.CreateRecipeRequest) -> None:
    HumanScreen.inline().review(
        [
            KvGroup(
                "Recipe review",
                [
                    ("Project", value.project_name),
                    ("Recipe", value.recipe_name),
                    ("Prompt mode", value.definition.prompt_mode),
                    ("Columns to send", format_list(value.definition.selected_fields)),
                    *_prompt_role_rows(
                        recipes.recipe_request_prompt_roles(value), value.definition.prompt_mode),
                    ("Attachment columns", format_list(value.definition.attachment_path_fields)),
                    ("Extra settings column", value.definition.provider_options_field),
                    ("Structured output", value.definition.structured_output),
                    ("Schema", value.definition.schema_path),
                    ("API format", value.definition.api_format),
                    ("Model", value.definition.model),
                    ("Base URL", value.definition.base_url),
                    ("API key variable", value.definition.api_key_env),
                    ("Max output tokens", value.definition.max_output_tokens),
                    ("Thinking level", value.definition.thinking_level),
                    ("Media resolution", value.definition.media_resolution),
                    ("Concurrency", value.definition.concurrency),
                    ("Retries", value.definition.retry_count),
                    ("Wait for each response", f"{value.definition.timeout_seconds} s"),
                    ("Strict schema", value.definition.strict_schema),
                ],
                "◉",
            )
        ]
    ).render()


def _plan_groups(value: object) -> list[KvGroup]:
    # A preview answers, in order: what leaves the machine, where it goes, what each
    # request asks, and whether the run can start. Unset settings are not sent, so they
    # are not shown.
    if isinstance(
        value,
        (runs.ProductionRunPlan, runs.WrapperRunPlan, samples.SampleRunPlan, runs.ResumeRunPlan),
    ) and value.applied:
        return _applied_plan_groups(value)
    if isinstance(value, runs.ProductionRunPlan):
        sending = f"{value.invocation_job_count} of {value.row_count} rows from {value.source_file}"
        if value.job_limit is not None:
            sending += f" (the first {value.invocation_job_count})"
        rows: list[tuple[str, object]] = [("Sending", sending)]
        if value.batch_requested:
            rows.append(("", "as one Gemini batch"))
        if value.recipe_field:
            rows.append(
                (
                    "",
                    f"recipe chosen per row by column {value.recipe_field}; "
                    f"blank cells use {value.recipe_name}",
                )
            )
            rows.extend(
                ("", f"{item.recipe_name}: {item.total_rows} "
                 f"{'row' if item.total_rows == 1 else 'rows'} ({item.named_rows} named)"
                 + ("" if item.is_known else ", no such recipe"))
                for item in value.recipe_breakdown
            )
        rows.extend(_unsendable_lines(value.unsendable_rows))
        rows.extend(_missing_key_lines(value.missing_keys_outside_send))
        rows.append(("Run", f"{value.run_name} (new)"))
        return [
            KvGroup("Run", rows, "▶"),
            *(
                _recipe_group(item.recipe_name, _recipe_facts(item, batch=value.batch_requested))
                for item in value.recipes
            ),
        ]
    if isinstance(value, runs.WrapperRunPlan):
        sending = f"{value.row_count} of {value.source_row_count} rows from {value.source_csv.name}"
        if value.limit:
            sending += f" (the first {value.row_count})"
        rows = [("Sending", sending), *_table_rows(value.table)]
        if value.batch_requested:
            rows.append(("", "as one Gemini batch"))
        rows.extend(_unsendable_lines(value.unsendable_rows))
        rows.append(
            (
                "Creates",
                f"project {value.project_name} · recipe {value.recipe_name} · "
                f"run {value.run_name}",
            )
        )
        return [
            KvGroup("One-shot run", rows, "▶"),
            _recipe_group(value.recipe_name, _recipe_facts(value, batch=value.batch_requested)),
        ]
    if isinstance(value, samples.SampleRunPlan):
        recipes_count = len(value.recipe_names)
        rows = [
            (
                "Sending",
                f"{value.selected_row_count} rows of sample set {value.sample_set_name} to "
                f"{recipes_count} {'recipe' if recipes_count == 1 else 'recipes'} "
                f"({value.total_jobs} requests)",
            )
        ]
        if recipes_count > 1:
            rows.append(("", f"then a workbook comparing {format_list(value.recipe_names)}"))
        rows.extend(_unsendable_lines(value.unsendable_rows, name_recipe=recipes_count > 1))
        return [
            KvGroup("Sample", rows, "▶"),
            *(_recipe_group(item.recipe_name, _recipe_facts(item)) for item in value.recipes),
        ]
    if isinstance(value, samples.SampleSetPlan):
        return [
            KvGroup(
                "Sample set",
                [
                    ("Project", value.project_name),
                    ("Name", value.sample_set_name),
                    ("Selection", value.selection_mode),
                    ("Rows", value.selected_row_count),
                    ("Seed", value.seed),
                    ("Destination", value.artifact_destination),
                ],
            )
        ]
    if isinstance(value, runs.ResumeRunPlan):
        target_count = len(value.target_job_ids)
        noun = "row" if target_count == 1 else "rows"
        resume_rows: list[tuple[str, object]] = [
            ("Sending", f"{target_count} {value.scope} {noun} of {value.run_name}"),
        ]
        if value.target_job_ids:
            resume_rows.append(("", f"jobs {_job_ranges(value.target_job_ids)}"))
            if value.batch_requested:
                resume_rows.append(("", "as one Gemini batch"))
            elif value.batch_display_name:
                resume_rows.append(("", "as separate requests, not as a batch"))
        resume_rows.extend(_unsendable_lines(value.unsendable_rows))
        resume_rows.extend(_missing_key_lines(value.missing_keys_outside_send))
        if value.batch_action:
            resume_rows.extend(
                [
                    ("Batch action", value.batch_action),
                    ("Batch state", value.expected_batch_state),
                    ("Batch name", value.batch_display_name),
                    ("Attestation", value.abandonment_attestation),
                ]
            )
        if value.empty_target_reason:
            resume_rows.append(("No targets", value.empty_target_reason))
        if value.rerun_resolved:
            resume_rows.append(("Replay counts", str(value.replay_counts)))
        if value.batch_action is None:
            resume_rows.append(
                (
                    "Possibly billed",
                    f"{value.possibly_billed_count} of {target_count} {noun} "
                    "may already have cost money",
                )
            )
            if value.failure_reason_counts:
                words = {"invalid_answer": "Invalid response"}
                reasons = ", ".join(
                    f"{words.get(reason, reason.replace('_', ' ').capitalize())}: {count}"
                    for reason, count in sorted(value.failure_reason_counts.items())
                )
                resume_rows.append(("Failure reasons", reasons))
                resume_rows.append(
                    (
                        "Billing note",
                        "A declined-by-convention response has unverified billing; it is not "
                        "proof the request was free.",
                    )
                )
        resume_rows.append(("Run so far", _count_line(value.job_counts)))
        return [
            KvGroup("Resume", resume_rows, "▶"),
            *_resume_recipe_groups(value),
        ]
    if isinstance(value, skills.SkillInstallPlan):
        return [
            KvGroup(
                "Skill",
                [("Source", value.source), ("Version", value.version)],
                "▶",
            ),
            KvGroup(
                "Targets",
                [
                    row
                    for target in value.targets
                    for row in [
                        (f"{target.state} {target.kind}", target.path),
                        *([("points to", target.link_to)] if target.link_to else []),
                        *_skill_difference_rows(target.installed_version, value.version),
                    ]
                ]
                + ([("same folder", value.same_folder)] if value.same_folder else []),
            ),
        ]
    if isinstance(value, skills.SkillRemovalPlan):
        words = {"remove": "remove", "remove_changed": "remove changed", "keep": "keep"}
        rows: list[tuple[str, object]] = []
        for target in value.targets:
            rows.append((f"{words[target.state]} {target.kind}", target.path))
            if target.state == "keep":
                rows.append(("", "not installed by GenMaster"))
            elif target.state == "remove_changed":
                rows.extend(_skill_difference_rows(target.installed_version, value.version))
        return [KvGroup("Remove the skill", rows or [("Skill", "not installed")], "▶")]
    raise TypeError(f"No human plan renderer for {type(value).__name__}.")


def _skill_difference_rows(installed: str | None, current: str) -> list[tuple[str, object]]:
    return [("installed", _skill_versions(installed, current))] if installed else []


def _skill_versions(installed: str, current: str) -> str:
    if installed == current:
        return f"version {installed} like this one, but its text differs"
    return f"version {installed}, and this is {current}"


def _from_columns(columns: Sequence[str]) -> str:
    return f"from {format_list(columns)}" if columns else ""


def _render_shown_request(screen: HumanScreen, shown: ShownRequest) -> None:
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
    files = [f"{item.name} ({item.mime_type})" for item in shown.files]
    passages.append(Passage("Files", format_list(files) if files else "none"))
    if shown.row_options is not None:
        settings = json.dumps(shown.row_options, ensure_ascii=False)
        passages.append(Passage("Extra settings", settings))
    if shown.columns_not_sent:
        passages.append(Passage("Not sent", format_list(shown.columns_not_sent)))
    title = f"Request · row {shown.row} of {shown.row_count}, as {shown.recipe_name} would send it"
    if shown.source_row != int(shown.row):
        title += f" (row {shown.source_row} of your data)"
    warning = None
    if shown.problem:
        warning = f"This row will fail without being sent. {shown.problem}"
    elif shown.blank_columns:
        warning = f"Blank in this row: {format_list(shown.blank_columns)}"
    screen.passages(title, passages, symbol=SYMBOLS["output"], warning=warning)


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
    return " ".join(text.split()) or "(blank)"


# Cards on one screen, and source columns on one card.
_CARDS_SHOWN = 20
_CARD_COLUMNS = 6


def _render_answers(screen: HumanScreen, value: answers.RunAnswersView) -> None:
    if value.job_id is not None:
        _render_one_answer(screen, value)
        return
    accepted = sum(row.accepted_after_failed_check for row in value.rows)
    usable = f"{value.answered_rows - accepted} of {value.row_count} rows have a usable response."
    if accepted:
        verb = "was" if accepted == 1 else "were"
        usable += f" {accepted} more {verb} accepted after a failed check."
    screen.note(f"{value.run_name}: {usable}")
    if value.tallies:
        screen.group(
            KvGroup(
                "How the responses fall",
                [
                    (column, " · ".join(f"{word} {count}" for word, count in counts.items()))
                    for column, counts in value.tallies.items()
                ],
                SYMBOLS["jobs"],
            )
        )
    # Rows still in a batch, or lost with one, have nothing to judge.
    handled = [row for row in value.rows if row.status != "pending" or row.answer is not None]
    screen.cards(
        [_answer_card(row, value.columns_were_chosen) for row in handled[:_CARDS_SHOWN]]
    )
    if (more := len(handled) - _CARDS_SHOWN) > 0:
        screen.closing_note(
            f"{_row_count(more, 'more row')}. Export the run, or use --output jsonl, "
            "to see them all."
        )
    for note in _unanswered_notes(value, in_batch=len(value.rows) - len(handled)):
        screen.closing_note(note)


def _row_count(count: int, noun: str = "row") -> str:
    return f"{count} {noun}" if count == 1 else f"{count} {noun}s"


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


def _render_one_answer(screen: HumanScreen, value: answers.RunAnswersView) -> None:
    [row] = value.rows
    screen.note(f"Row {row.job_id} of {value.run_name}: {row.status}.")
    screen.passages(
        "Your row",
        [Passage(name, text=text) for name, text in row.source_row_data.items()],
        symbol=SYMBOLS["entity"],
    )
    if row.answer is not None:
        notes = ["Accepted after a failed check."] if row.accepted_after_failed_check else []
        if row.earlier_answer:
            notes.append("From before a failed rerun.")
        elif notes and row.last_error:
            notes.append(row.last_error)
        warning = " ".join(notes) or None
        screen.passages(
            "The response",
            [Passage(name, text=_answer_text(item)) for name, item in row.answer.items()],
            symbol=SYMBOLS["output"],
            warning=warning,
        )
        return
    came_back = [Passage("What came back", text=row.unusable_answer)] if row.unusable_answer else []
    screen.passages(
        "No usable response",
        came_back,
        symbol=SYMBOLS["output"],
        warning=f"Not usable. {row.last_error or row.status}"
        if came_back
        else row.last_error or row.status,
    )
    if row.status == "pending":
        screen.closing_note(_batch_note(1, live=value.batch_is_live))


def _answer_text(value: object) -> str:
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def _applied_plan_groups(
    value: runs.ProductionRunPlan
    | runs.WrapperRunPlan
    | samples.SampleRunPlan
    | runs.ResumeRunPlan,
) -> list[KvGroup]:
    """What an applied preview did, in place of what it would do."""
    if isinstance(value, samples.SampleRunPlan):
        count = value.total_jobs
        names = list(value.planned_run_names.values())
        groups = [_recipe_group(item.recipe_name, _recipe_facts(item)) for item in value.recipes]
    elif isinstance(value, runs.ResumeRunPlan):
        count = len(value.target_job_ids)
        names, groups = [value.run_name], _resume_recipe_groups(value)
    else:
        count = (
            value.invocation_job_count
            if isinstance(value, runs.ProductionRunPlan)
            else value.row_count
        )
        names = [value.run_name]
        items = value.recipes if isinstance(value, runs.ProductionRunPlan) else [value]
        groups = [
            _recipe_group(item.recipe_name, _recipe_facts(item, batch=value.batch_requested))
            for item in items
        ]
    status = "already applied; applying it again sends nothing"
    approved = _row_count(count)
    if value.unsendable_rows:
        approved += f", {len(value.unsendable_rows)} of which could not be sent"
    rows = [("Status", status), ("Approved", approved), ("Run", format_list(names))]
    return [KvGroup("Applied preview", rows, "▶"),
            *groups]


def _resume_recipe_groups(value: runs.ResumeRunPlan) -> list[KvGroup]:
    return [
        _recipe_group(
            name,
            _RecipeFacts(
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
            ),
        )
        for name, generation in value.generations.items()
    ]


def _unsendable_lines(
    rows: Sequence[runs.UnsendableRow], *, name_recipe: bool = False
) -> list[tuple[str, object]]:
    if not rows:
        return []
    count = "1 row" if len(rows) == 1 else f"{len(rows)} rows"
    lines: list[tuple[str, object]] = [("Will fail", f"{count}, without being sent")]
    for item in rows[:5]:
        recipe = f" ({item.recipe_name})" if name_recipe else ""
        lines.append(("", f"{item.row}{recipe}: {item.reason}"))
    if len(rows) > 5:
        lines.append(("", f"and {len(rows) - 5} more"))
    return lines


def _missing_key_lines(missing: Mapping[str, str]) -> list[tuple[str, object]]:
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


def _recipe_group(name: str, facts: _RecipeFacts) -> KvGroup:
    """One recipe's requests: where they go, what they carry, ask and expect back."""

    generation = facts.generation
    prompt_mode = facts.prompt_mode
    selected_fields = facts.selected_fields
    prompt_roles = facts.prompt_roles
    structured_output = facts.structured_output
    attachment_path_fields = facts.attachment_path_fields
    attachment_forecast = facts.attachment_forecast
    provider_options_field = facts.provider_options_field
    credential_source = facts.credential_source
    credential_checked = facts.credential_checked
    request_fields = facts.request_fields
    schema_warnings = facts.schema_warnings

    rows: list[tuple[str, object]] = [
        (
            "To",
            f"{generation.api_format} · {generation.model}"
            + (f" · {generation.base_url}" if generation.base_url else ""),
        ),
        ("Key", _key_text(generation.api_key_env, credential_source, credential_checked)),
    ]
    sends = f"columns {format_list(list(selected_fields))}"
    if attachment_path_fields:
        sends += f" · files from {format_list(list(attachment_path_fields))}"
        if attachment_forecast is not None:
            sends += f" ({_attachment_summary(attachment_forecast)})"
    else:
        sends += " · no files"
    rows.append(("Sends", sends))
    rows.extend(_asking_rows(prompt_roles, prompt_mode))
    expects = "structured output, checked against the schema" if structured_output else "free text"
    rows.append(("Response", expects))
    if settings := _settings_line(generation, provider_options_field, batch=facts.batch):
        rows.append(("Settings", settings))
    if request_fields:
        rows.append(("Request", format_list(list(request_fields))))
    if schema_warnings:
        rows.append(("Schema warnings", format_list(list(schema_warnings))))
    return KvGroup(f"Recipe · {name}", rows, "◉")


def _key_text(variable: str | None, source: str | None, checked: bool) -> Text:
    name = variable or "key"
    if not checked:
        return Text(f"{name} not checked; recovery sends nothing", style="gm.muted")
    if source == "not_needed":
        return Text("none needed for an address on this computer")
    where = {"project": "in the project's .env", "environment": "in your environment"}
    if source in where:
        return Text.assemble(
            (f"{SYMBOLS['success']} ", "gm.success"), f"{name} found {where[source]}"
        )
    return Text.assemble((f"{SYMBOLS['error']} ", "gm.error"), f"{name} missing")


def _asking_rows(roles: PromptRoles | None, mode: str | None) -> list[tuple[str, object]]:
    if roles is None:
        return [("Prompt", mode or "default")]
    instructions = roles.instructions
    if mode == "customized":
        rows: list[tuple[str, object]] = [
            ("Prompt", f"user prompt {roles.user.file} with {format_list(roles.user.fields)}")
        ]
        if instructions is not None:
            rows.append(
                ("", f"system prompt {instructions.file} with {format_list(instructions.fields)}")
            )
    else:
        rows = [("Prompt", instructions.file if instructions else "–")]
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
        parts.append(f"extra settings {format_list(sorted(generation.extra_body))}")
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


def _table_rows(table: SourceTable | None) -> list[tuple[str, object]]:
    if table is None:
        return []
    found = f"{_row_count(table.rows, 'row')}, {_row_count(table.columns, 'column')}"
    if table.separator is not None:
        found += f", separated by {table.separator}s"
    if table.sheet is not None:
        hidden = ", which Excel hides" if table.sheet_is_hidden else ""
        found += f", from sheet {table.sheet}{hidden}"
    rows: list[tuple[str, object]] = [("Found", found)]
    if table.hidden_rows or table.hidden_columns:
        hidden = [
            _row_count(count, noun)
            for count, noun in ((table.hidden_rows, "row"), (table.hidden_columns, "column"))
            if count
        ]
        rows.append(("Hidden in Excel", f"{' and '.join(hidden)}, included"))
    return rows


def _count_line(counts: dict[str, int]) -> str:
    return " · ".join(f"{status} {count}" for status, count in sorted(counts.items())) or "–"


def _result_groups(value: object) -> list[KvGroup]:
    if isinstance(value, runs.StopRunResult):
        return [
            KvGroup(
                "Stop",
                [("Run", value.run_name), ("Stopped", value.stopped), ("Outcome", value.message)],
            )
        ]
    if isinstance(value, projects.ProjectResult):
        return [
            KvGroup(
                "Project",
                [
                    ("Project", value.project_name),
                    ("Workspace", value.project_root),
                    ("Source", value.source_file),
                    *_table_rows(value.table),
                    ("Scanned files", value.scanned_file_count),
                    *(
                        [("Hidden files left out", value.hidden_file_count)]
                        if value.hidden_file_count
                        else []
                    ),
                ],
            )
        ]
    if isinstance(value, projects.ProjectSummary):
        return [
            KvGroup(
                "Project",
                [
                    ("Project", value.project_name),
                    ("Default recipe", value.default_recipe),
                    ("Path", value.project_root),
                    *([("Problem", value.problem)] if value.problem else []),
                ],
            )
        ]
    if isinstance(value, projects.ProjectView):
        return [
            KvGroup(
                "Project",
                [
                    ("Project", value.project_name),
                    ("Path", value.project_root),
                    ("Default recipe", value.config.project.default_recipe),
                    ("Recipe column", value.config.project.recipe_field),
                ],
            ),
            KvGroup(
                "Resources",
                [
                    ("Recipes", format_list(value.recipes)),
                    ("Sample sets", format_list(value.sample_sets)),
                ],
            ),
        ]
    if isinstance(value, projects.ApiKeyStatus):
        return [
            KvGroup(
                "API key",
                [
                    ("Variable", value.variable),
                    ("Configured", value.is_set),
                    ("Source", value.source),
                    ("Suffix", value.suffix),
                    ("Project env", value.env_path),
                ],
            )
        ]
    if isinstance(value, projects.WorkspaceStatus):
        return [
            KvGroup(
                "Workspace",
                [
                    ("Root", value.workspace_root),
                    ("Exists", value.exists),
                    ("Projects", value.project_count),
                    *(
                        (
                            "Skill",
                            f"{item.path} is "
                            f"{_skill_versions(item.installed_version, item.version)}. "
                            f"See {item.check_command}",
                        )
                        for item in value.skill_differences
                    ),
                ],
            )
        ]
    if isinstance(value, recipes.RecipeSummary):
        return [
            KvGroup(
                "Recipe",
                [
                    ("Recipe", value.recipe_name),
                    ("Prompt mode", value.prompt_mode),
                    ("Model", value.model),
                    ("Structured output", value.structured_output),
                ],
                "◉",
            )
        ]
    if isinstance(value, recipes.RecipeView):
        config = value.config
        return [
            KvGroup(
                "Recipe",
                [
                    ("Project", value.project_name),
                    ("Recipe", value.recipe_name),
                    ("Prompt mode", config.prompt.mode),
                    ("System prompt file" if config.prompt.mode == "customized" else "Prompt file",
                     config.prompt.system_prompt_file),
                    ("User prompt file" if config.prompt.mode == "customized" else "User suffix",
                     config.prompt.prompt_file if config.prompt.mode == "customized"
                     else config.prompt.user_suffix_file),
                    ("Columns to send", format_list(config.input.selected_fields)),
                    ("Attachment columns", format_list(config.input.attachment_path_fields)),
                    ("Extra settings column", config.input.provider_options_field),
                    ("Structured output", config.schema_config.structured_output),
                    ("Schema", config.schema_config.schema_file),
                ],
                "◉",
            ),
            KvGroup(
                "Generation",
                [
                    *_generation_rows(config.generation),
                    ("Assets", format_list(value.asset_files)),
                ],
                "⚙",
            ),
        ]
    if isinstance(value, runs.ProductionRunResult):
        groups = [
            KvGroup(
                "Run",
                [
                    ("Rows", _count_line(value.job_counts)),
                    ("State", value.run_state),
                    *_execution_stop_rows(
                        value.execution_stop, value.project_name, value.run_name
                    ),
                    ("Run", value.run_name),
                    *([("Request reused", True)] if value.request_reused else []),
                ],
                "▶",
            ),
            KvGroup(
                "Artifacts",
                [
                    ("Run", value.run_path),
                    ("Log", value.log_path),
                ],
                "▣",
            ),
        ]
        if value.batch is not None:
            groups.append(
                KvGroup(
                    "Batch",
                    [
                        ("State", value.batch.state),
                        ("Name", value.batch.display_name),
                        ("Provider state", value.batch.provider_state),
                        ("Submitted jobs", value.batch.submitted_job_count),
                        ("Uncertain", value.batch.uncertain),
                        ("Last error", value.batch.last_error),
                    ],
                    "▶",
                )
            )
        return groups
    if isinstance(value, runs.WrapperRunResult):
        return [
            KvGroup("Project", [("Project", value.project_name), ("Path", value.project_root)]),
            *_result_groups(value.run),
        ]
    if isinstance(value, runs.RunSummary):
        return [
            KvGroup(
                "Run",
                [
                    ("Run", value.run_name),
                    ("Label", value.label),
                    ("Recipe", value.recipe_name),
                    ("Rows", value.selected_row_count),
                    ("State", value.run_state),
                    ("Execution mode", value.execution_mode),
                    ("Local execution", value.liveness.get("running", False)),
                    ("Holding command", value.liveness.get("command")),
                    ("Approval", value.approval.get("route") if value.approval else "unavailable"),
                    ("Later approvals", [item.get("route") for item in value.approval_history]),
                    ("Next action", value.next_action),
                ],
                "▶",
            ),
            _provider_report_summary_group(value.provider_report_summary),
        ]
    if isinstance(value, runs.RunStatusResult):
        groups = [
            *_result_groups(value.summary),
            KvGroup("Jobs", sorted(value.summary.job_counts.items()), "#"),
            KvGroup(
                "Export",
                [
                    (
                        "Ready",
                        f"{value.export_status.export_ready_jobs}/{value.export_status.required_jobs}",
                    ),
                    ("Partial", value.export_status.partial),
                    ("Pending", value.export_status.pending_jobs),
                    ("Failed", value.export_status.failed_jobs),
                    *_earlier_answer_rows(value.export_status.earlier_answer_job_ids),
                ],
                "▣",
            ),
        ]
        if (manifest := value.reconciliation.manifest) is not None:
            batch_rows: list[tuple[str, object]] = [
                ("State", manifest.state),
                ("Name", manifest.display_name),
            ]
            if value.wait_result is not None:
                batch_rows.append(("Wait", value.wait_result.outcome))
            batch_rows.append(("Note", value.reconciliation.note or manifest.last_error))
            groups.append(KvGroup("Batch", batch_rows, "▶"))
        return groups
    if isinstance(value, runs.ResumeRunResult):
        return [
            KvGroup(
                "Run",
                [
                    ("Rows", _count_line(value.job_counts)),
                    ("State", value.run_state),
                    *_execution_stop_rows(
                        value.execution_stop, value.project_name, value.run_name
                    ),
                    ("Run", value.run_name),
                    *(
                        [("No targets", value.empty_target_reason)]
                        if value.empty_target_reason is not None
                        else []
                    ),
                    *(
                        [("Batch action", value.batch_action)]
                        if value.batch_action is not None
                        else []
                    ),
                ],
                "▶",
            ),
            KvGroup(
                "Artifacts",
                [("Run", value.run_path), ("Log", value.log_path)],
                "▣",
            ),
        ]
    if isinstance(value, runs.AcceptAttemptResult):
        return [
            KvGroup(
                "Accepted attempt",
                [
                    ("Project", value.project_name),
                    ("Run", value.run_name),
                    ("Job", value.job_id),
                    ("Attempt", value.attempt_id),
                    ("Reason", value.reason),
                    ("State", value.run_state),
                    ("Next action", value.next_action),
                ],
                "✓",
            )
        ]
    if isinstance(value, runs.SkipJobResult):
        return [
            KvGroup(
                "Skipped job",
                [
                    ("Project", value.project_name),
                    ("Run", value.run_name),
                    ("Job", value.job_id),
                    ("Reason", value.reason),
                    ("State", value.run_state),
                    ("Next action", value.next_action),
                ],
                "⊘",
            )
        ]
    if isinstance(value, runs.ExportResult):
        return [
            KvGroup(
                "Export",
                [
                    ("Project", value.project_name),
                    ("Run", value.run_name),
                    ("Path", value.export_path),
                    ("Rows", _written_line(value)),
                    *_answer_status_rows(value),
                    *_status_column_rows(value.status_column),
                    ("Partial", value.partial),
                    *_earlier_answer_rows(value.earlier_answer_job_ids),
                    *_excel_limit_rows(value, "export with --format csv"),
                    *_formula_rows(value.formula_like_cells),
                    ("State", value.run_state),
                ],
                "▣",
            ),
        ]
    if isinstance(value, samples.SampleRunResult):
        groups = [
            KvGroup(
                "Sample",
                [
                    ("Project", value.project_name),
                    ("Sample set", value.sample_set_name),
                    *(
                        [("Comparison", value.comparison_path)]
                        if value.comparison_path is not None
                        else []
                    ),
                    *_excel_limit_rows(value, "read events.jsonl in the run's folder"),
                ],
                "▶",
            )
        ]
        groups.extend(
            KvGroup(
                item.recipe_name,
                [
                    ("Rows", _count_line(item.job_counts)),
                    *_execution_stop_rows(
                        item.execution_stop, value.project_name, item.run_name, sample=True
                    ),
                    ("Run", item.run_name),
                ],
                "◉",
            )
            for item in value.runs
        )
        return groups
    if isinstance(value, samples.SampleSetSummary):
        return [
            KvGroup(
                "Sample set",
                [
                    ("Name", value.sample_set_name),
                    ("Selection", value.selection_mode),
                    ("Rows", value.selected_row_count),
                ],
            )
        ]
    if isinstance(value, samples.SampleSetView):
        return [
            KvGroup(
                "Sample set",
                [
                    ("Project", value.project_name),
                    ("Name", value.sample_set_name),
                    ("Rows", value.manifest.selected_row_count),
                    ("Subset", value.subset_path),
                    ("Path", value.sample_set_root),
                ],
            )
        ]
    if isinstance(value, samples.ComparisonResult):
        return [
            KvGroup(
                "Comparison",
                [
                    ("Project", value.project_name),
                    ("Runs", format_list(value.run_names)),
                    ("Workbook", value.workbook_path),
                    ("Path", value.comparison_root),
                    *_excel_limit_rows(value, "read events.jsonl in the run's folder"),
                ],
                "▣",
            )
        ]
    if isinstance(value, skills.SkillInstallResult):
        return [
            KvGroup("Installed", [(target.outcome, target.path) for target in value.targets])
        ]
    if isinstance(value, skills.SkillRemovalResult):
        done = [(target.outcome, target.path) for target in value.targets]
        return [KvGroup("Removed", done or [("nothing", "no skill was installed")])]
    raise TypeError(f"No human result renderer for {type(value).__name__}.")


def _written_line(value: runs.ExportResult) -> str:
    missing = value.without_response_by_status
    parts = [f"{value.rows_written - value.rows_without_response} with a response"]
    parts += [f"{count} {status}" for status, count in sorted(missing.items())]
    line = f"{_row_count(value.rows_written, 'row')} written: {', '.join(parts)}"
    left_out = sum(value.job_counts.values()) - value.rows_written
    return f"{line}; {left_out} without one left out" if left_out else line


def _answer_status_rows(value: runs.ExportResult) -> list[tuple[str, object]]:
    """Said when a row with a response is not simply completed, which the count above hides."""
    answered = Counter(value.rows_by_status)
    answered.subtract(value.without_response_by_status)
    answered = {status: count for status, count in answered.items() if count}
    if set(answered) <= {"completed"}:
        return []
    return [("With a response", _count_line(answered))]


def _status_column_rows(name: str | None) -> list[tuple[str, object]]:
    """Said only when the data already uses the usual name."""
    if name in {None, runs.STATUS_COLUMN}:
        return []
    return [("Status column", f"{name}, because another column is called {runs.STATUS_COLUMN}")]


def _earlier_answer_rows(job_ids: list[str]) -> list[tuple[str, object]]:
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
) -> list[tuple[str, object]]:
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


def _formula_rows(count: int) -> list[tuple[str, object]]:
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


def _render_error_context(screen: HumanScreen, context: ErrorContext) -> None:
    screen.group(KvGroup(context.category, [("Why it matters", context.why)]))
    screen.next_steps(list(context.next_steps))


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


def _provider_report_summary_group(summary: dict[str, object]) -> KvGroup:
    attempt_count = summary.get("attempt_count", 0)
    rows: list[tuple[str, object]] = [
        (
            "Attempts reported",
            f"{summary.get('reported_attempt_count', 0)}/{attempt_count}",
        )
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
    return KvGroup("Provider report", rows, "▶")


def _render_inspection(
    screen: HumanScreen,
    inspection: runs.RunInspectionView | runs.JobInspectionView,
) -> None:
    screen.group(KvGroup("Dispatch contract", [
        ("Frozen version", inspection.parameter_contract_version),
        ("Current version", inspection.current_parameter_contract_version),
        ("Can be sent", inspection.dispatch_contract_current),
    ]))
    if inspection.dispatch_contract_reason:
        screen.bullets("Dispatch blocked", [inspection.dispatch_contract_reason])
    if isinstance(inspection, runs.JobInspectionView):
        screen.group(
            KvGroup(
                "Job",
                [
                    ("Job", inspection.job_id),
                    ("Status", inspection.status),
                    ("Selected attempt", inspection.selected_attempt),
                    ("Latest attempt", inspection.latest_attempt),
                    ("Last error", inspection.last_error),
                    ("Batch owns jobs", inspection.provider_owned),
                ],
                "#",
            )
        ).attempts(
            [
                AttemptLine(
                    attempt.attempt_id,
                    attempt.outcome or format_optional(None),
                    is_latest=attempt.is_latest,
                    is_selected=attempt.is_selected,
                    detail=(
                        "Projected recovery, not persisted. " if attempt.recovery_projected else ""
                    )
                    + f"Possibly billed: {attempt.possibly_billed}; "
                    f"dispatch marker: {attempt.dispatch_marker_present}; "
                    f"retry safety: {attempt.retry_safety}. "
                    + _attempt_provider_report_detail(attempt)
                    + _attempt_extraction_detail(attempt)
                    + (attempt.validation_error or ""),
                )
                for attempt in inspection.attempts
            ]
        )
        screen.next_steps(inspection.next_steps)
        if inspection.last_error:
            context = failure_context(
                inspection.operational_error, inspection.last_error, recipe=inspection.recipe_name
            )
            if context is not None:
                _render_error_context(screen, _for_run_type(context, inspection.run_type))
        return
    screen.group(
        KvGroup(
            "Execution",
            [
                ("Mode", inspection.execution_mode),
                ("Local execution", inspection.liveness.get("running", False)),
                (
                    "Approval",
                    inspection.approval.get("route") if inspection.approval else "unavailable",
                ),
                ("Later approvals", [item.get("route") for item in inspection.approval_history]),
            ],
        )
    )
    screen.group(
        KvGroup(
            "Run",
            [
                ("Run", inspection.run_name),
                ("Label", inspection.label),
                ("Recipe", inspection.recipe_name),
                (
                    "Export ready",
                    f"{inspection.export_ready_jobs}/{inspection.required_jobs}",
                ),
                ("Partial", inspection.partial),
                ("Batch owns jobs", inspection.provider_owned),
                ("Batch state", inspection.batch_state),
            ],
            "▶",
        )
    ).group(KvGroup("Jobs", sorted(inspection.job_counts.items()), "#"))
    screen.group(_provider_report_summary_group(inspection.provider_report_summary))
    screen.next_steps(inspection.next_steps)
    if inspection.notable_jobs:
        screen.bullets(
            "Jobs needing attention",
            [
                f"{job.job_id}: {job.status} · {format_optional(job.last_error)}"
                for job in inspection.notable_jobs
            ],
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
            _render_error_context(screen, _for_run_type(context, inspection.run_type))
    else:
        screen.note("No notable jobs.")


def _render_resolution(screen: HumanScreen, value: resolution.RunResolutionView) -> None:
    screen.group(
        KvGroup(
            "Run",
            [
                ("Run", value.run_name),
                ("Label", value.label),
                ("Recipes", format_list(value.recipe_names)),
                ("State", value.run_state),
                ("Batch", value.batch_state),
                ("Batch owns jobs", value.provider_owned),
                ("Next action", value.next_action),
                ("Log", value.log_path),
            ],
            "▶",
        )
    )
    screen.group(
        KvGroup(
            "Jobs",
            [
                ("Required", value.required_jobs),
                ("Export ready", value.export_ready_jobs),
                ("Pending", value.pending_jobs),
                ("Failed", value.failed_jobs),
                ("Skipped", value.skipped_jobs),
            ],
            "#",
        )
    )
    screen.next_steps(value.next_steps)
    if value.categories:
        screen.bullets(
            "Resolution",
            [f"{category.label}: {len(category.job_ids)}" for category in value.categories],
            symbol="#",
            style="gm.section",
        )
    if value.skipped_reasons:
        screen.bullets("Skipped jobs", value.skipped_reasons, symbol="#", style="gm.muted")


def _render_resolution_job(screen: HumanScreen, value: resolution.ResolutionJobView) -> None:
    screen.group(
        KvGroup(
            "Job",
            [
                ("Job", value.job_id),
                ("Status", value.status),
                ("Recipe", value.recipe_name),
                ("Source row", value.source_row_index),
                ("Selected attempt", value.selected_attempt),
                ("Latest attempt", value.latest_attempt),
                ("Last error", value.last_error),
            ],
            "#",
        )
    )
    screen.attempts(
        [
            AttemptLine(
                item.attempt_id,
                item.outcome or "unknown",
                is_latest=item.is_latest,
                is_selected=item.is_selected,
                detail=f"Possibly billed: {item.possibly_billed}; "
                f"dispatch marker: {item.dispatch_marker_present}; "
                f"retry safety: {item.retry_safety}. "
                + _attempt_extraction_detail(item)
                + (item.validation_error or ""),
            )
            for item in value.attempts
        ]
    )
    if value.last_error:
        context = failure_context(
            value.operational_error, value.last_error, recipe=value.recipe_name
        )
        if context is not None:
            _render_error_context(screen, context)


def _credential(source: str | None, checked: bool) -> str:
    """A plan's key status in words: where it was found, missing, or not checked."""

    if not checked:
        return "not checked; recovery sends nothing"
    return {
        "project": "configured, from the project's .env",
        "environment": "configured, from the environment",
        "not_needed": "none needed for an address on this computer",
    }.get(source or "", "missing")


def _generation_rows(
    value: object,
    request_fields: Sequence[str] = (),
    schema_warnings: Sequence[str] = (),
) -> list[tuple[str, object]]:
    rows: list[tuple[str, object]] = [
        ("API format", getattr(value, "api_format")),
        ("Model", getattr(value, "model")),
        ("Base URL", getattr(value, "base_url")),
        ("API key variable", getattr(value, "api_key_env")),
        ("Max output tokens", getattr(value, "max_output_tokens")),
        ("Thinking level", getattr(value, "thinking_level")),
        ("Media resolution", getattr(value, "media_resolution")),
        ("Concurrency", getattr(value, "concurrency")),
        ("Retries", getattr(value, "retry_count")),
        ("Wait for each response", f"{getattr(value, 'timeout_seconds')} s"),
        ("Strict schema", getattr(value, "strict_schema")),
        ("Extra settings", getattr(value, "extra_body", None) or None),
    ]
    # The exact request fields the recipe sends, in the format's own spelling; the
    # operator checks each one in the provider's documentation.
    if request_fields:
        rows.append(("Request fields", format_list(request_fields)))
    if schema_warnings:
        rows.append(("Schema warnings", format_list(schema_warnings)))
    return rows


def _attachment_summary(value: runs.AttachmentForecast | None) -> str:
    if value is None:
        return "none"
    files = "1 file" if value.total_count == 1 else f"{value.total_count} files"
    if not value.first_filenames:
        return files
    return f"{files}; first: {format_list(value.first_filenames)}"


def _collection_title(value: object, index: int) -> str:
    for name in ("project_name", "recipe_name", "sample_set_name", "run_name"):
        item = getattr(value, name, None)
        if item:
            return str(item)
    return f"Item {index}"


def _prompt_role_rows(roles: PromptRoles | None, mode: str | None) -> list[tuple[str, object]]:
    if roles is None:
        return []
    instructions = roles.instructions
    customized = mode == "customized"
    prompt = "System prompt" if customized else "Prompt"
    message = "user prompt" if customized else "message"
    return [
        (f"{prompt} file", instructions.file if instructions else None),
        (f"Columns in {prompt.lower()}", format_list(instructions.fields if instructions else [])),
        *([("Schema block", f"Appended to {prompt.lower()} ({roles.schema_block})")]
          if roles.schema_block else []),
        ("User prompt file" if customized else "User suffix", roles.user.file),
        (f"Columns in {message}", format_list(roles.user.fields)),
    ]


def render_recipe_prompt_changes(
    request: recipes.UpdateRecipeRequest, changes: dict[str, tuple[object, object]],
) -> None:
    proposed = recipes.preview_recipe_update(request)
    HumanScreen.inline().review(
        [KvGroup("Changes", [(label, new) for label, (_, new) in changes.items()]),
         KvGroup("Prompt roles", _prompt_role_rows(
             recipes.recipe_request_prompt_roles(proposed), proposed.definition.prompt_mode))],
        changes,
    ).render()
