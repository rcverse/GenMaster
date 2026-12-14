"""Shared human renderers for typed application plans and results."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace

import typer

from genmaster.app import projects, recipes, resolution, runs, samples, skills
from genmaster.cli.present import (
    AttemptLine,
    ErrorContext,
    HumanScreen,
    KvGroup,
    _infer_error_context,
    format_list,
    format_optional,
    operational_error_context,
)
from genmaster.cli.results import CancelledResult, DryRunResult, ExecutionCancelledResult
from genmaster.prompts import PromptRoles


def _execution_stop_rows(stop: dict | None) -> list[tuple]:
    if not stop:
        return []
    context = _infer_error_context("consecutive row failure limit reached")
    assert context is not None
    return [
        ("Kill switch fired", stop["kill_switch_fired"]),
        ("Consecutive failures", stop["consecutive_failures"]),
        ("Latest error", stop["latest_error"]),
        ("Next steps", " ".join(context.next_steps)),
    ]


def render_batch_wait_event(event: runs.BatchWaitEvent) -> None:
    manifest = event.manifest
    typer.echo(
        f"Batch poll: {manifest.state} ({manifest.provider_state or 'provider state unavailable'})"
        + (f". {event.note}" if event.note else "")
    )


def render_plan(value: object, *, title: str, screen: HumanScreen | None = None) -> None:
    target = screen or HumanScreen(title)
    for group in _plan_groups(value):
        target.group(group)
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
    elif isinstance(value, resolution.RunResolutionView):
        _render_resolution(target, value)
    elif isinstance(value, resolution.ResolutionJobView):
        _render_resolution_job(target, value)
    else:
        if isinstance(value, runs.RunStatusResult) and value.reconciliation.manifest is not None:
            target.note("Job counts reflect local evidence. Status does not poll the provider.")
            if value.summary.next_action in {"batch-collect", "resume"}:
                target.next_steps(
                    runs.batch_next_steps(
                        value.summary.project_name, value.reconciliation.manifest
                    )[:1]
                )
        if isinstance(value, runs.RunStatusResult) and value.summary.evidence_warning:
            target.note(value.summary.evidence_warning)
        for group in _result_groups(value):
            target.group(group)
    target.render()


def render_collection(
    values: Sequence[object], *, title: str, screen: HumanScreen | None = None
) -> None:
    target = screen or HumanScreen(title)
    if not values:
        target.note("None found.").render()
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
                    ("Fields", format_list(value.source_headers)),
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
                    ("Prompt files", format_list(value.definition.prompt_paths)),
                    ("Fields", format_list(value.definition.selected_fields)),
                    *_prompt_role_rows(
                        recipes.recipe_request_prompt_roles(value), value.definition.prompt_mode),
                    ("Attachment columns", format_list(value.definition.attachment_path_fields)),
                    ("Provider options column", value.definition.provider_options_field),
                    ("Structured", value.definition.structured_output),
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
                    ("Strict schema", value.definition.strict_schema),
                ],
                "◉",
            )
        ]
    ).render()


def _plan_groups(value: object) -> list[KvGroup]:
    if isinstance(value, runs.ProductionRunPlan):
        groups = [
            KvGroup(
                "Run",
                [
                    ("Project", value.project_name),
                    ("Source", value.source_file),
                    ("Recipe", value.recipe_name),
                    ("Run", value.run_name),
                    ("Rows", value.row_count),
                    ("Jobs this step", value.invocation_job_count),
                    ("Recipe column", value.recipe_field),
                    ("Resolution", value.resolution_message),
                    ("Batch", value.batch_requested),
                    ("Batch eligible", value.batch_eligible),
                ],
                "▶",
            ),
            KvGroup(
                "Output",
                [
                    ("Structured", value.structured_output),
                    ("Artifacts", value.artifact_destination),
                    ("Log", value.log_path),
                ],
                "▣",
            ),
        ]
        if value.recipe_breakdown:
            groups.append(
                KvGroup(
                    "Recipe rows",
                    [
                        (
                            item.recipe_name,
                            f"{item.total_rows} rows, {item.named_rows} named, "
                            f"{'known' if item.is_known else 'missing'}",
                        )
                        for item in value.recipe_breakdown
                    ],
                    "◉",
                )
            )
        for item in value.recipes:
            groups.append(
                KvGroup(
                    f"Recipe · {item.recipe_name}",
                    [
                        ("Prompt mode", item.prompt_mode),
                        ("Fields", format_list(item.selected_fields)),
                        *_prompt_role_rows(item.prompt_roles, item.prompt_mode),
                        ("Structured", item.structured_output),
                        ("Attachment columns", format_list(item.attachment_path_fields)),
                        ("Attachments", _attachment_summary(item.attachment_forecast)),
                        ("Provider options column", item.provider_options_field),
                        (
                            "Credential",
                            _credential(item.credential_source, item.credential_checked),
                        ),
                        *_generation_rows(
                            item.generation, item.request_fields, item.schema_warnings
                        ),
                    ],
                    "◉",
                )
            )
        return groups
    if isinstance(value, runs.WrapperRunPlan):
        return [
            KvGroup(
                "One-shot run",
                [
                    ("Project", value.project_name),
                    ("Recipe", value.recipe_name),
                    ("Run", value.run_name),
                    ("Source", value.source_csv),
                    ("Rows", value.row_count),
                    ("Limit", value.limit),
                    ("Prompt mode", value.prompt_mode),
                    ("Prompt files", format_list(value.prompt_paths)),
                    ("Fields", format_list(value.selected_fields)),
                    *_prompt_role_rows(value.prompt_roles, value.prompt_mode),
                    ("Attachment columns", format_list(value.attachment_path_fields)),
                    ("Attachments", _attachment_summary(value.attachment_forecast)),
                    ("Provider options column", value.provider_options_field),
                    ("Credential", _credential(value.credential_source, value.credential_checked)),
                    ("Structured", value.structured_output),
                    ("Schema", value.schema_path),
                    ("Batch", value.batch_requested),
                    ("Batch eligible", value.batch_eligible),
                    *_generation_rows(
                        value.generation, value.request_fields, value.schema_warnings
                    ),
                ],
                "▶",
            ),
            KvGroup(
                "Artifacts",
                [("Destination", value.artifact_destination), ("Log", value.log_path)],
                "▣",
            ),
        ]
    if isinstance(value, samples.SampleRunPlan):
        groups = [
            KvGroup(
                "Sample",
                [
                    ("Project", value.project_name),
                    ("Source", value.source_file),
                    ("Sample set", value.sample_set_name),
                    ("Recipes", format_list(value.recipe_names)),
                    (
                        "Planned runs",
                        ", ".join(
                            f"{name}={run_name}"
                            for name, run_name in value.planned_run_names.items()
                        ),
                    ),
                    ("Rows", value.selected_row_count),
                    ("Jobs", value.total_jobs),
                    ("Sample selection", value.sample_set_message),
                    ("Recipe selection", value.recipe_message),
                ],
                "▶",
            ),
            KvGroup(
                "Artifacts",
                [
                    ("Runs", value.run_artifacts_destination),
                    ("Comparison", value.compare_destination),
                ],
                "▣",
            ),
        ]
        groups.extend(
            KvGroup(
                f"Recipe · {item.recipe_name}",
                [
                    ("Prompt mode", item.prompt_mode),
                    ("Fields", format_list(item.selected_fields)),
                    *_prompt_role_rows(item.prompt_roles, item.prompt_mode),
                    ("Structured", item.structured_output),
                    ("Attachment columns", format_list(item.attachment_path_fields)),
                    ("Attachments", _attachment_summary(item.attachment_forecast)),
                    ("Provider options column", item.provider_options_field),
                    ("Credential", _credential(item.credential_source, item.credential_checked)),
                    *_generation_rows(
                        item.generation, item.request_fields, item.schema_warnings
                    ),
                ],
                "◉",
            )
            for item in value.recipes
        )
        return groups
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
        resume_rows: list[tuple[str, object]] = [
            ("Run", value.run_name),
            ("Run path", value.run_root),
            ("Recipe", value.recipe_name),
            ("Resolution", value.resolution_message),
            ("Scope", value.scope),
            ("Limit", value.limit),
            ("Jobs", format_list(value.target_job_ids)),
        ]
        if value.batch_action:
            resume_rows.extend(
                [
                    ("Batch action", value.batch_action),
                    ("Batch state", value.expected_batch_state),
                    ("Attestation", value.abandonment_attestation),
                ]
            )
        if value.empty_target_reason:
            resume_rows.append(("No targets", value.empty_target_reason))
        if value.rerun_resolved:
            resume_rows.append(("Replay counts", str(value.replay_counts)))
        if value.batch_action is None:
            target_count = len(value.target_job_ids)
            target_noun = "job" if target_count == 1 else "jobs"
            resume_rows.append(
                (
                    "Possibly billed",
                    f"{value.possibly_billed_count} of {target_count} {target_noun} "
                    "may already have cost money",
                )
            )
            if value.failure_reason_counts:
                reasons = ", ".join(
                    f"{reason.replace('_', ' ').capitalize()}: {count}"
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
        resume_rows.append(("Log", value.log_path))
        groups = [
            KvGroup("Resume", resume_rows, "▶"),
            KvGroup("Current jobs", sorted(value.job_counts.items()), "#"),
        ]
        groups.extend(
            KvGroup(
                f"Recipe · {name}",
                [
                    ("Prompt mode", value.prompt_mode.get(name)),
                    ("Fields", format_list(value.selected_fields.get(name, []))),
                    *_prompt_role_rows(value.prompt_roles.get(name), value.prompt_mode.get(name)),
                    ("Structured", value.structured_outputs.get(name, False)),
                    (
                        "Attachment columns",
                        format_list(value.attachment_path_fields.get(name, [])),
                    ),
                    ("Provider options column", value.provider_options_field.get(name)),
                    (
                        "Credential",
                        _credential(value.credential_source.get(name), value.credential_checked),
                    ),
                    *_generation_rows(
                        generation,
                        value.request_fields.get(name, []),
                        value.schema_warnings.get(name, []),
                    ),
                ],
                "◉",
            )
            for name, generation in value.generations.items()
        )
        return groups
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
                    ]
                ],
            ),
        ]
    raise TypeError(f"No human plan renderer for {type(value).__name__}.")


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
                    ("Scanned files", value.scanned_file_count),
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
                    ("Structured", value.structured_output),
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
                    ("Instructions file", config.prompt.system_prompt_file),
                    ("User template" if config.prompt.mode == "customized" else "User suffix",
                     config.prompt.prompt_file if config.prompt.mode == "customized"
                     else config.prompt.user_suffix_file),
                    ("Fields", format_list(config.input.selected_fields)),
                    ("Attachment columns", format_list(config.input.attachment_path_fields)),
                    ("Provider options column", config.input.provider_options_field),
                    ("Structured", config.schema_config.structured_output),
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
                    ("Project", value.project_name),
                    ("Run", value.run_name),
                    ("State", value.run_state),
                    *_execution_stop_rows(value.execution_stop),
                    ("Next action", value.next_action),
                    ("Request reused", value.request_reused),
                ],
                "▶",
            ),
            KvGroup("Jobs", sorted(value.job_counts.items()), "#"),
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
                ],
                "▣",
            ),
        ]
        if value.wait_result is not None:
            groups.append(
                KvGroup(
                    "Batch wait",
                    [
                        ("Outcome", value.wait_result.outcome),
                        ("Note", value.wait_result.note),
                    ],
                    "▶",
                )
            )
        elif value.reconciliation.manifest is not None:
            groups.append(
                KvGroup(
                    "Batch",
                    [
                        ("State", value.reconciliation.manifest.state),
                        ("Note", value.reconciliation.note),
                    ],
                    "▶",
                )
            )
        return groups
    if isinstance(value, runs.ResumeRunResult):
        return [
            KvGroup(
                "Run",
                [
                    ("Project", value.project_name),
                    ("Run", value.run_name),
                    ("State", value.run_state),
                    *_execution_stop_rows(value.execution_stop),
                    ("Next action", value.next_action),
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
            KvGroup("Jobs", sorted(value.job_counts.items()), "#"),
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
                    ("Partial", value.partial),
                    ("State", value.run_state),
                ],
                "▣",
            ),
            KvGroup("Jobs", sorted(value.job_counts.items()), "#"),
        ]
    if isinstance(value, samples.SampleRunResult):
        groups = [
            KvGroup(
                "Sample",
                [
                    ("Project", value.project_name),
                    ("Sample set", value.sample_set_name),
                    ("Runs", format_list([item.run_name for item in value.runs])),
                    *(
                        [("Comparison", value.comparison_path)]
                        if value.comparison_path is not None
                        else []
                    ),
                ],
                "▶",
            )
        ]
        groups.extend(
            KvGroup(
                item.recipe_name,
                [
                    ("Run", item.run_name),
                    ("Rows", item.selected_row_count),
                    *_execution_stop_rows(item.execution_stop),
                    (
                        "Jobs",
                        ", ".join(
                            f"{key}={count}" for key, count in sorted(item.job_counts.items())
                        ),
                    ),
                    ("Path", item.run_path),
                    ("Log", item.log_path),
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
                ],
                "▣",
            )
        ]
    if isinstance(value, skills.SkillInstallResult):
        return [
            KvGroup("Installed", [(target.outcome, target.path) for target in value.targets])
        ]
    raise TypeError(f"No human result renderer for {type(value).__name__}.")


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
        ("Contract permits dispatch", inspection.dispatch_contract_current),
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
            context = (
                operational_error_context(inspection.operational_error)
                if inspection.operational_error is not None
                else _infer_error_context(inspection.last_error)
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
            context = (
                operational_error_context(job.operational_error)
                if job.operational_error is not None
                else _infer_error_context(job.last_error or "")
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
        context = (
            operational_error_context(value.operational_error)
            if value.operational_error is not None
            else _infer_error_context(value.last_error)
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
        ("Strict schema", getattr(value, "strict_schema")),
        ("Extra body", getattr(value, "extra_body", None) or None),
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
    filenames = format_list(value.first_filenames)
    return f"{value.total_count} files; first: {filenames}"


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
    return [
        ("Instructions file", instructions.file if instructions else None),
        ("Instruction fields", format_list(instructions.fields if instructions else [])),
        *([("Schema block", f"Appended to instructions ({roles.schema_block})")]
          if roles.schema_block else []),
        ("User template" if mode == "customized" else "User suffix", roles.user.file),
        ("User fields", format_list(roles.user.fields)),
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
