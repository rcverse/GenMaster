import re
from io import StringIO
from pathlib import Path

import pytest
from rich.console import Console


def _assert_fact(output: str, label: str, value: str) -> None:
    assert re.search(
        rf"^  {re.escape(label)}[ \t]+{re.escape(value)}[ \t]*$",
        output,
        re.MULTILINE,
    )


def test_shared_result_view_renders_app_dataclass(monkeypatch) -> None:
    from genmaster.app.projects import ProjectResult
    from genmaster.cli import colours, page
    from genmaster.cli.views import render_result

    stream = StringIO()
    monkeypatch.setattr(
        page, "_console",
        Console(file=stream, width=100, color_system=None, theme=colours.BASIC),
    )

    render_result(
        ProjectResult(
            project_name="demo",
            project_root=Path("/tmp/genmaster/projects/demo"),
            source_file=Path("/tmp/genmaster/projects/demo/inputs/source.csv"),
        ),
        title="Project",
    )

    output = stream.getvalue()
    assert "❯ GenMaster.  ▤ Project" in output
    _assert_fact(output, "Project", "demo")
    assert "/tmp/genmaster/projects/demo" in output


def test_recipe_form_context_previews_at_most_three_rows(monkeypatch) -> None:
    from genmaster.app.recipes import RecipeFormContext
    from genmaster.cli import colours, page
    from genmaster.cli.views import render_recipe_form_context

    stream = StringIO()
    monkeypatch.setattr(
        page, "_console",
        Console(file=stream, width=80, color_system=None, theme=colours.BASIC),
    )
    render_recipe_form_context(
        RecipeFormContext(
            "demo",
            ["title"],
            [{"title": value} for value in ("one", "two", "three", "four")],
            None,
        )
    )

    output = stream.getvalue()
    assert all(value in output for value in ("one", "two", "three"))
    assert "four" not in output


def test_unknown_result_requires_an_explicit_renderer() -> None:
    from genmaster.cli.views import render_result

    with pytest.raises(TypeError, match="No human result renderer"):
        render_result(object(), title="Unknown")


def test_production_result_uses_domain_groups(monkeypatch) -> None:
    from genmaster.app.runs import ProductionRunResult
    from genmaster.cli import colours, page
    from genmaster.cli.views import render_result

    stream = StringIO()
    monkeypatch.setattr(
        page, "_console",
        Console(file=stream, width=100, color_system=None, theme=colours.BASIC),
    )
    render_result(
        ProductionRunResult(
            "demo",
            "run-1",
            Path("runs/run-1"),
            Path("runs/run-1/run.log"),
            {"completed": 2},
            ["0001", "0002"],
            "ready_for_export",
            "export",
            None,
            False,
        ),
        title="Production Result",
    )

    output = stream.getvalue()
    assert "▶ Run" in output
    _assert_fact(output, "Rows", "✓ completed 2")
    assert "▣ Files\n  runs/run-1\n  runs/run-1/run.log\n" in output
    _assert_fact(output, "State", "ready_for_export")
    assert "Processed job ids" not in output
    # No phantom export path: the start screen never names a file it did not write.
    assert "output.xlsx" not in output


def test_human_review_preserves_changed_value_highlighting(monkeypatch) -> None:
    from genmaster.cli import colours, page
    from genmaster.cli.views import render_changes

    stream = StringIO()
    monkeypatch.setattr(
        page, "_console",
        Console(file=stream, width=100, color_system=None, theme=colours.BASIC),
    )
    render_changes({"Model": ("old", "new"), "Base URL": ("http://x", None)}, kind="Model")

    output = stream.getvalue()
    assert "2 settings would change. Nothing is saved yet." in output
    assert "old → new" in output
    assert "http://x → not set" in output


def test_production_forecast_shows_generation_attachment_and_batch_details(
    tmp_path: Path, monkeypatch
) -> None:
    from genmaster.app.runs import (
        AttachmentForecast,
        ProductionRecipePlan,
        ProductionRunPlan,
        RecipeRowBreakdown,
    )
    from genmaster.cli import colours, page
    from genmaster.cli.views import render_plan
    from genmaster.project.models import RecipeGenerationConfig

    stream = StringIO()
    monkeypatch.setattr(
        page, "_console",
        Console(file=stream, width=120, color_system=None, theme=colours.BASIC),
    )
    generation = RecipeGenerationConfig(
                     api_key_env="GEMINI_API_KEY",
        model="model-a",
        max_output_tokens=500,
        thinking_level="high",
    )
    render_plan(
        ProductionRunPlan(
            project_root=tmp_path / "genmaster/projects/demo",
            project_name="demo",
            source_file="source.csv",
            recipe_name="summary",
            run_name="run-1",
            label=None,
            row_count=3,
            structured_output=True,
            artifact_destination=Path("runs"),
            resolution_message="Using requested recipe 'summary'.",
            recipe_field="recipe",
            job_limit=None,
            invocation_job_count=3,
            recipe_breakdown=[RecipeRowBreakdown("summary", 3, 2, True)],
            recipes=[
                ProductionRecipePlan(
                    "summary",
                    generation,
                    True,
                    ["attachment"],
                    AttachmentForecast(2, ["one.pdf", "two.pdf"]),
                    schema_mode="schema-in-request",
                )
            ],
            batch_requested=True,
            batch_eligible=True,
            schema_mode="schema-in-request",
        ),
        title="Run Preview",
    )

    output = " ".join(stream.getvalue().split())
    for fact in (
        "3 rows would be sent to Gemini",
        "Rows all 3, from source.csv",
        "as one Gemini batch",
        "recipe chosen per row by column recipe; blank cells use summary",
        "summary: 3 rows (2 named)",
        "To gemini · model-a",
        "files from attachment (2 files; first: one.pdf, two.pdf)",
        "max output tokens 500 · thinking high",
    ):
        assert fact in output, fact


def test_one_shot_sample_and_resume_forecasts_keep_typed_facts(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app.runs import ResumeRunPlan, WrapperRunPlan
    from genmaster.app.samples import SampleRunPlan
    from genmaster.cli import colours, page
    from genmaster.cli.views import render_plan
    from genmaster.project.models import RecipeGenerationConfig

    stream = StringIO()
    monkeypatch.setattr(
        page, "_console",
        Console(file=stream, width=120, color_system=None, theme=colours.BASIC),
    )
    generation = RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", model="model-a")
    render_plan(
        WrapperRunPlan(
            project_root=tmp_path / "genmaster/projects/generated",
            project_name="generated",
            source_csv=Path("source.csv"),
            recipe_name="summary",
            run_name="one-shot-run",
            prompt_mode="default",
            prompt_paths=[Path("system.txt")],
            selected_fields=["title"],
            structured_output=False,
            schema_path=None,
            generation=generation,
            row_count=2, source_row_count=2,
            artifact_destination=Path("runs"),
            batch_eligible=True,
            schema_mode="schema-in-request",
        ),
        title="One-shot",
    )
    render_plan(
        SampleRunPlan(
            project_root=tmp_path / "genmaster/projects/demo",
            project_name="demo",
            source_file="source.csv",
            sample_set_name="baseline",
            recipe_names=["summary"],
            recipes=[],
            planned_run_names={"summary": "summary-sample-1"},
            selected_row_count=2,
            total_jobs=2,
            structured_outputs={"summary": False},
            compare_destination=None,
            run_artifacts_destination=Path("runs"),
            sample_set_message="Using baseline.",
            recipe_message="Using summary.",
        ),
        title="Sample",
    )
    render_plan(
        ResumeRunPlan(
            run_root=Path("runs/run-1"),
            run_name="run-1",
            recipe_name="summary",
            resolution_message="Using requested run 'run-1'.",
            scope="unfinished",
            limit=None,
            target_job_ids=["0002"],
            job_counts={"completed": 1, "failed_request": 1},
        ),
        title="Resume",
    )

    output = " ".join(stream.getvalue().split())
    for fact in (
        "2 rows would be sent to Gemini",
        "Rows all 2, from source.csv",
        "Creates project generated · recipe summary · run one-shot-run",
        "Rows 2 rows of sample set baseline to 1 recipe (2 requests)",
        "1 row would be sent to the model. Nothing new has been sent.",
        "Rows 1 unfinished row jobs 0002",
        "Run so far ✓ completed 1 ✗ failed_request 1",
    ):
        assert fact in output, fact


def test_resume_forecast_shows_billing_risk_failure_reasons_and_disclosure(
    tmp_path: Path, monkeypatch
) -> None:
    from genmaster.app.runs import ResumeRunPlan
    from genmaster.cli import colours, page
    from genmaster.cli.views import render_plan

    stream = StringIO()
    monkeypatch.setattr(
        page, "_console",
        Console(file=stream, width=120, color_system=None, theme=colours.BASIC),
    )
    render_plan(
        ResumeRunPlan(
            run_root=Path("runs/run-1"),
            run_name="run-1",
            recipe_name="summary",
            resolution_message="Using requested run 'run-1'.",
            scope="unfinished",
            limit=None,
            target_job_ids=["0001", "0002"],
            possibly_billed_count=1,
            failure_reason_counts={"invalid_answer": 1, "timed_out": 1},
        ),
        title="Resume",
    )

    output = stream.getvalue()
    _assert_fact(
        output,
        "Possibly billed",
        "1 of 2 rows may already have cost money",
    )
    assert "Failure reasons" in output
    assert "Invalid response: 1" in output
    assert "Timed out: 1" in output
    assert "declined-by-convention" in output
    assert "not proof" in output


@pytest.mark.parametrize("width", [80, 120])
@pytest.mark.parametrize("latest_outcome", ["failed_request", None])
def test_resolution_capture_keeps_categories_and_attempts_at_width(
    monkeypatch, width: int, latest_outcome: str | None
) -> None:
    from genmaster.app.resolution import (
        ResolutionCategory,
        ResolutionJobView,
        RunResolutionView,
    )
    from genmaster.app.runs import JobAttemptView
    from genmaster.cli import colours, page
    from genmaster.cli.views import render_result

    stream = StringIO()
    monkeypatch.setattr(
        page, "_console",
        Console(file=stream, width=width, color_system=None, theme=colours.BASIC),
    )
    render_result(
        RunResolutionView(
            "papers",
            "summary-production-20260831",
            "August papers",
            ["summary"],
            Path("runs/summary-production-20260831/run.log"),
            None,
            False,
            1000,
            998,
            1,
            1,
            1,
            True,
            "needs_resolution",
            "resolve",
            [
                ResolutionCategory("pending", "Pending jobs", ["0001"]),
                ResolutionCategory("request_failures", "Request failures", ["0179"]),
            ],
            ["export_partial", "exit"],
            ["0009: Not needed."],
        ),
        title="Resolution",
    )
    render_result(
        ResolutionJobView(
            "0179",
            178,
            "summary",
            "failed_request",
            "request_failures",
            "attempt_002",
            "attempt_001",
            "provider timed out",
            None,
            True,
            True,
            ["keep", "inspect", "resume", "accept"],
            [
                JobAttemptView(
                    attempt_id="attempt_001",
                    attempt_path=Path("runs/run/events.jsonl"),
                    outcome="completed",
                    is_latest=False,
                    is_selected=True,
                    has_raw_response=True,
                    has_parsed_output=False,
                    has_export_payload=True,
                    selectable=True,
                    validation_stage=None,
                    validation_error=None,
                    extraction={
                        "step": "fenced",
                        "attempts": [
                            {"step": "direct", "error": "not JSON"},
                            {"step": "fenced", "error": None},
                        ],
                    },
                    attachments=[],
                ),
                JobAttemptView(
                    attempt_id="attempt_002",
                    attempt_path=Path("runs/run/events.jsonl"),
                    outcome=latest_outcome,
                    is_latest=True,
                    is_selected=False,
                    has_raw_response=False,
                    has_parsed_output=False,
                    has_export_payload=False,
                    selectable=False,
                    validation_stage="request",
                    validation_error="provider timed out",
                    extraction=None,
                    attachments=[],
                ),
            ],
        ),
        title="Job",
    )

    output = stream.getvalue()
    assert "Pending jobs: 1" in output
    assert "Request failures: 1" in output
    assert "0009: Not needed." in output
    assert "attempt_001: completed (selected)" in output
    assert f"attempt_002: {latest_outcome or 'unknown'} (latest)" in output
    assert "extraction: fenced; attempts: direct > fenced" in output
    assert max(map(len, output.splitlines())) <= width


_THINKING_LEVEL_400 = (
    "400 INVALID_ARGUMENT. {'error': {'code': 400, 'message': 'Thinking level MINIMAL "
    "is not supported for this model. Please retry with other thinking level.', "
    "'status': 'INVALID_ARGUMENT'}}"
)

_GEMINI_2_5_404 = (
    "404 NOT_FOUND. {'error': {'code': 404, 'message': 'models/gemini-2.5-flash is not "
    "found for API version v1beta, or is not supported for generateContent.', "
    "'status': 'NOT_FOUND'}}"
)


def _capture(monkeypatch) -> StringIO:
    from genmaster.cli import colours, page

    stream = StringIO()
    monkeypatch.setattr(
        page, "_console",
        Console(file=stream, width=100, color_system=None, theme=colours.BASIC),
    )
    return stream


def _job_inspection_result(last_error: str | None):
    from genmaster.app import runs

    return runs.RunInspectionResult(
        project_name="demo",
        run_name="summary-production-20260831",
        inspection=runs.JobInspectionView(
            job_id="0001",
            source_row_index=0,
            recipe_name="summary",
            status="failed_request",
            latest_attempt="attempt_001",
            selected_attempt=None,
            latest_outcome="failed_request",
            selected_outcome=None,
            override_active=False,
            override_reason=None,
            last_error=last_error,
            retryable=True,
            exportable=False,
            source_row_data={},
            attempts=[],
        ),
        resolution_message="",
        reconciliation=runs.BatchReconciliation(manifest=None, reconciled=False, note=None),
    )


def test_job_inspection_renders_remedy_for_known_provider_error(monkeypatch) -> None:
    from genmaster.cli.views import render_result

    stream = _capture(monkeypatch)
    render_result(_job_inspection_result(_THINKING_LEVEL_400), title="Job")

    output = stream.getvalue()
    assert "Unsupported thinking level" in output
    assert "Why it matters" in output
    assert "provider" in output
    assert "→ Next" in output


def test_job_inspection_without_known_error_renders_no_remedy(monkeypatch) -> None:
    from genmaster.cli.views import render_result

    stream = _capture(monkeypatch)
    render_result(_job_inspection_result("provider timed out"), title="Job")

    output = stream.getvalue()
    assert "provider timed out" in output
    assert "Why it matters" not in output


def test_job_inspection_renders_extraction_evidence(monkeypatch) -> None:
    from dataclasses import replace

    from genmaster.app import runs
    from genmaster.cli.views import render_result

    base = _job_inspection_result(None)
    attempt = runs.JobAttemptView(
        attempt_id="attempt_001",
        attempt_path=Path("runs/run/events.jsonl"),
        outcome="completed",
        is_latest=True,
        is_selected=True,
        has_raw_response=True,
        has_parsed_output=True,
        has_export_payload=True,
        selectable=True,
        validation_stage=None,
        validation_error=None,
        extraction={
            "step": "outer-object",
            "attempts": [
                {"step": "direct", "error": "not JSON"},
                {"step": "fenced", "error": "no unique fence"},
                {"step": "outer-object", "error": None},
            ],
        },
        attachments=[],
    )
    result = replace(
        base,
        inspection=replace(
            base.inspection,
            status="completed",
            selected_attempt="attempt_001",
            latest_outcome="completed",
            selected_outcome="completed",
            retryable=False,
            exportable=True,
            attempts=[attempt],
        ),
    )
    stream = _capture(monkeypatch)
    render_result(result, title="Job")

    output = " ".join(stream.getvalue().split())
    assert "extraction: outer-object; attempts: direct > fenced > outer-object" in output


def test_job_inspection_renders_provider_report_and_mismatches(monkeypatch) -> None:
    from dataclasses import replace

    from genmaster.app import runs
    from genmaster.cli.views import render_result

    base = _job_inspection_result(None)
    reported = runs.JobAttemptView(
        attempt_id="attempt_001",
        attempt_path=Path("runs/run/events.jsonl"),
        outcome="completed",
        is_latest=True,
        is_selected=True,
        has_raw_response=True,
        has_parsed_output=False,
        has_export_payload=True,
        selectable=True,
        validation_stage=None,
        validation_error=None,
        extraction=None,
        attachments=[],
        provider_report={
            "served_model": "other-model",
            "usage": {"input_tokens": 11, "output_tokens": 13, "reasoning_tokens": 2},
        },
        provider_mismatches=[
            "served_model: sent requested-model; provider reported other-model",
            "output_tokens: sent max_tokens 10; provider reported 13",
        ],
    )
    partial = replace(
        reported,
        attempt_id="attempt_002",
        provider_report={"served_model": "requested-model"},
        provider_mismatches=[],
    )
    result = replace(base.inspection, attempts=[reported, partial])

    stream = _capture(monkeypatch)
    render_result(replace(base, inspection=result), title="Job")

    output = " ".join(stream.getvalue().split())
    assert "Provider report: model other-model; tokens in 11, out 13, reasoning 2." in output
    assert "Provider mismatches: served_model: sent requested-model" in output
    assert "output_tokens: sent max_tokens 10; provider reported 13" in output
    assert "tokens in not reported, out not reported, reasoning not reported" in output


def test_run_summary_renders_provider_report_totals_and_coverage(monkeypatch) -> None:
    from genmaster.app import runs
    from genmaster.cli.views import render_result

    summary = runs.RunSummary(
        project_name="demo",
        run_name="summary-production",
        label=None,
        run_type="production",
        recipe_name="summary",
        selected_row_count=2,
        job_counts={"completed": 2},
        run_state="complete",
        next_action=None,
        run_path=Path("runs/summary-production"),
        log_path=Path("runs/summary-production/run.log"),
        batch_state=None,
        provider_report_summary={
            "attempt_count": 2,
            "reported_attempt_count": 1,
            "missing_attempt_count": 1,
            "usage_totals": {
                "input_tokens": {
                    "total": 11,
                    "reported_attempt_count": 1,
                    "missing_attempt_count": 1,
                },
                "output_tokens": {
                    "total": None,
                    "reported_attempt_count": 0,
                    "missing_attempt_count": 2,
                },
                "reasoning_tokens": {
                    "total": 2,
                    "reported_attempt_count": 1,
                    "missing_attempt_count": 1,
                },
            },
            "mismatching_row_count": 1,
        },
    )

    stream = _capture(monkeypatch)
    render_result(summary, title="Status")

    output = stream.getvalue()
    assert "Attempts reported" in output
    assert "1/2" in output
    assert "Input tokens" in output
    assert "11 across 1/2 attempts" in output
    assert "Output tokens" in output
    assert "not reported" in output
    assert "Rows with mismatches" in output


def test_run_inspection_notable_jobs_render_each_remedy_once(monkeypatch) -> None:
    from genmaster.app import runs
    from genmaster.cli.views import render_result

    def job(job_id: str, last_error: str) -> runs.NotableJobView:
        return runs.NotableJobView(
            job_id=job_id,
            status="failed_request",
            latest_attempt="attempt_001",
            selected_attempt=None,
            selected_outcome=None,
            override_active=False,
            override_reason=None,
            last_error=last_error,
        )

    stream = _capture(monkeypatch)
    render_result(
        runs.RunInspectionResult(
            project_name="demo",
            run_name="summary-production-20260831",
            inspection=runs.RunInspectionView(
                run_name="summary-production-20260831",
                label=None,
                run_type="production",
                recipe_name="summary",
                source_file="source.csv",
                sample_set_name=None,
                log_path=Path("runs/summary-production-20260831/run.log"),
                job_counts={"failed_request": 3},
                accepted_jobs=0,
                required_jobs=3,
                export_ready_jobs=0,
                partial=True,
                pending_jobs=0,
                failed_jobs=3,
                skipped_jobs=0,
                notable_jobs=[
                    job("0001", _THINKING_LEVEL_400),
                    job("0002", _THINKING_LEVEL_400),
                    job("0003", _GEMINI_2_5_404),
                ],
            ),
            resolution_message="",
            reconciliation=runs.BatchReconciliation(manifest=None, reconciled=False, note=None),
        ),
        title="Run",
    )

    output = stream.getvalue()
    assert output.count("Unsupported thinking level") == 1
    assert output.count("Gemini 2.5 model not found") == 1
    assert "current Gemini 3 model" in output


def test_resolution_job_renders_remedy_for_legacy_model_404(monkeypatch) -> None:
    from genmaster.app.resolution import ResolutionJobView
    from genmaster.cli.views import render_result

    stream = _capture(monkeypatch)
    render_result(
        ResolutionJobView(
            job_id="0179",
            source_row_index=178,
            recipe_name="summary",
            status="failed_request",
            category="request_failures",
            latest_attempt="attempt_001",
            selected_attempt=None,
            last_error=_GEMINI_2_5_404,
            skip_reason=None,
            retryable=True,
            exportable=False,
            actions=["keep", "resume"],
            attempts=[],
        ),
        title="Job",
    )

    output = stream.getvalue()
    assert "Gemini 2.5 model not found" in output
    assert "Why it matters" in output
    assert "current Gemini 3 model" in output

def test_recipe_and_plan_views_show_the_provider_options_column(
    tmp_path: Path, monkeypatch
) -> None:
    from genmaster.app import recipes
    from genmaster.app.runs import (
        ProductionRecipePlan,
        ProductionRunPlan,
        WrapperRunPlan,
    )
    from genmaster.app.samples import SampleRecipePlan, SampleRunPlan
    from genmaster.cli import colours, page
    from genmaster.cli.views import render_plan, render_result
    from genmaster.project.models import (
        RecipeConfig,
        RecipeGenerationConfig,
        RecipeInputConfig,
        RecipePromptConfig,
        RecipeSection,
    )

    stream = StringIO()
    monkeypatch.setattr(
        page, "_console",
        Console(file=stream, width=120, color_system=None, theme=colours.BASIC),
    )
    generation = RecipeGenerationConfig(
        api_key_env="GEMINI_API_KEY",
        api_format="openai-chat", model="example-model")
    render_result(
        recipes.RecipeView(
            "demo",
            "summary",
            tmp_path / "genmaster/projects/demo/recipes/summary",
            RecipeConfig(
                recipe=RecipeSection(name="summary"),
                input=RecipeInputConfig(
                    selected_fields=["title"], provider_options_field="request_options"
                ),
                prompt=RecipePromptConfig(mode="default", system_prompt_file="system.txt"),
            ),
            ["system.txt"],
        ),
        title="Recipe",
    )
    render_plan(
        ProductionRunPlan(
            project_root=tmp_path / "genmaster/projects/demo",
            project_name="demo",
            source_file="source.csv",
            recipe_name="summary",
            run_name="summary-production",
            label=None,
            row_count=2,
            structured_output=False,
            artifact_destination=tmp_path / "genmaster/projects/demo/runs",
            resolution_message="Using summary.",
            recipe_field=None,
            job_limit=None,
            invocation_job_count=2,
            recipe_breakdown=[],
            recipes=[
                ProductionRecipePlan(
                    "summary", generation, False, [], None, "request_options",
                    schema_mode="schema-in-request",
                )
            ],
            schema_mode="schema-in-request",
        ),
        title="Run Preview",
    )
    render_plan(
        SampleRunPlan(
            project_root=tmp_path / "genmaster/projects/demo",
            project_name="demo",
            source_file="source.csv",
            sample_set_name="baseline",
            recipe_names=["summary"],
            recipes=[
                SampleRecipePlan(
                    "summary",
                    generation,
                    False,
                    [],
                    None,
                    provider_options_field="request_options",
                    schema_mode="schema-in-request",
                )
            ],
            planned_run_names={"summary": "summary-sample-1"},
            selected_row_count=2,
            total_jobs=2,
            structured_outputs={"summary": False},
            compare_destination=None,
            run_artifacts_destination=tmp_path / "genmaster/projects/demo/runs",
            sample_set_message="Using baseline.",
            recipe_message="Using summary.",
        ),
        title="Sample Preview",
    )

    render_plan(
        WrapperRunPlan(
            project_root=tmp_path / "genmaster/projects/generated",
            project_name="generated",
            source_csv=Path("source.csv"),
            recipe_name="summary",
            run_name="one-shot-run",
            prompt_mode="default",
            prompt_paths=[Path("system.txt")],
            selected_fields=["title"],
            structured_output=False,
            schema_path=None,
            generation=generation,
            row_count=2, source_row_count=2,
            artifact_destination=tmp_path / "genmaster/projects/generated/runs",
            provider_options_field="request_options",
            schema_mode="schema-in-request",
        ),
        title="One-shot Preview",
    )

    output = stream.getvalue()
    assert (
        len(re.findall(r"^  Extra settings column\s+request_options\s*$", output, re.MULTILINE))
        == 1
    )
    assert output.count("extra settings per row from request_options") == 3
    assert "Unexpected error" not in output


def test_sample_run_result_names_its_comparison_workbook(monkeypatch) -> None:
    from genmaster.app import samples
    from genmaster.cli.views import render_result

    stream = _capture(monkeypatch)
    item = samples.SampleRunItem(
        "v1-sample", "v1", 8, {"completed": 8}, Path("/runs/v1"), Path("/runs/v1/run.log")
    )
    render_result(
        samples.SampleRunResult(
            "demo", "pilot", [item], Path("/compare/1"), Path("/compare/1/comparison.xlsx")
        ),
        title="Apply Result",
    )

    output = stream.getvalue()
    assert "▣ Files\n  /compare/1/comparison.xlsx\n" in output
    flat = " ".join(output.split())
    assert "Recipe v1 Rows ✓ completed 8 Name v1-sample" in flat
    assert "/runs/v1/run.log" not in output


def test_resume_and_export_results_leave_out_rows_with_nothing_to_say(monkeypatch) -> None:
    from genmaster.app import runs
    from genmaster.cli.views import render_result

    stream = _capture(monkeypatch)
    render_result(
        runs.ResumeRunResult(
            "demo", "run-1", ["0005"], {"completed": 12}, "complete", "export",
            Path("/runs/run-1"), Path("/runs/run-1/run.log"),
        ),
        title="Apply Result",
    )
    render_result(
        runs.ExportResult(
            "demo", "run-1", Path("/runs/run-1/exports/x.xlsx"), False, {"completed": 12},
            "complete", "export", 12, 0, {}, {"completed": 12}, "genmaster_status",
        ),
        title="Export Result",
    )

    output = stream.getvalue()
    assert "No targets" not in output
    assert "Batch action" not in output
    export_part = output.split("12 rows written, 12 of them", 1)[1]
    assert "Next action" not in export_part
    assert "# Jobs" not in export_part
    assert " ".join(export_part.split()).count("Rows 12 rows written: 12 with a response") == 1
    assert "Status column" not in export_part


def test_run_result_leads_with_counts_and_names_the_next_command(monkeypatch) -> None:
    from genmaster.app import runs
    from genmaster.cli.views import render_result

    stream = _capture(monkeypatch)
    render_result(
        runs.ProductionRunResult(
            "review", "v1-production-1", Path("/runs/v1"), Path("/runs/v1/run.log"),
            {"completed": 4, "pending": 8}, ["0001"], "incomplete", "resume", None, False,
        ),
        title="Apply Result",
    )

    output = " ".join(stream.getvalue().split())
    assert "4 rows have a response and 8 have not been sent." in output
    assert "Rows ✓ completed 4 ○ pending 8" in output
    assert "State incomplete" in output
    assert "genmaster run resume review v1-production-1 --dry-run" in output
    assert "# Jobs" not in output


@pytest.mark.parametrize(
    ("rows", "state", "told", "tone"),
    [
        ({"completed": 2}, "submission_failed", "All 2 rows have a response.", "success"),
        ({"completed": 1, "failed_request": 1}, "expired",
         "1 row has a response and 1 failed.", "warning"),
        ({"completed": 1, "pending": 1}, "failed",
         "1 row has a response and 1 is waiting.", "success"),
        ({"pending": 2}, "submission_failed", "No batch was accepted.", "error"),
        ({"pending": 1, "failed_request": 1}, "submitted",
         "The rows are with Google as one batch, and no response is saved yet. "
         "1 row failed and 1 is waiting.", "plain"),
        ({"failed_validation": 1}, "complete",
         "1 row failed and has a chosen response.", "success"),
        ({"pending": 3}, "incomplete", "All 3 rows have not been sent.", "plain"),
        ({"skipped": 2}, "complete", "All 2 rows were skipped.", "plain"),
        ({"sending": 1, "completed": 1}, "running",
         "Another command is sending this run. 1 row has a response and 1 is being sent.", "plain"),
        ({}, "complete", "There are no rows.", "plain"),
    ],
)
def test_the_sentence_about_a_runs_rows_is_true(rows, state, told, tone) -> None:
    from genmaster.cli.views import _rows_said

    assert _rows_said(rows, state) == (told, tone)
