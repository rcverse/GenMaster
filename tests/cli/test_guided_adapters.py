from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from genmaster.app.recipes import RecipeDefinition
from genmaster.cli.context import InvocationContext, OutputFormat


def _context(tmp_path: Path) -> InvocationContext:
    return InvocationContext(tmp_path / "genmaster", OutputFormat.HUMAN, False)


def test_setup_cancellation_after_project_create_keeps_project(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import projects, recipes
    from genmaster.cli.guided import setup

    created: list[projects.CreateProjectRequest] = []
    monkeypatch.setattr(setup.interaction, "input_text", lambda *args, **kwargs: "demo")
    monkeypatch.setattr(setup.interaction, "select_one", lambda *args, **kwargs: "empty")
    monkeypatch.setattr(
        setup.projects,
        "create_project",
        lambda request: (
            created.append(request)
            or projects.ProjectResult("demo", tmp_path / "genmaster/projects/demo")
        ),
    )
    monkeypatch.setattr(
        setup.recipes,
        "load_recipe_form_context",
        lambda *args: recipes.RecipeFormContext("demo", ["id"], [], None),
    )
    monkeypatch.setattr(setup.interaction, "confirm", lambda *args, **kwargs: False)

    setup.run_setup(_context(tmp_path))

    assert len(created) == 1
    assert created[0].empty_source is True


def test_guided_recipe_builds_same_request_as_atomic_values(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.cli.guided import recipe as guided_recipe

    context = _context(tmp_path)
    form = recipes.RecipeFormContext(
        project_name="demo",
        source_headers=["title", "attachment"],
        preview_rows=[{"title": "Example", "attachment": ""}],
        recipe=None,
    )
    monkeypatch.setattr(guided_recipe.recipes, "load_recipe_form_context", lambda *args: form)
    # Prompt mode, the per-row provider options column ("" is its "None" choice), then the
    # generation prompts.
    selections = iter(["default", "", "gemini", "none", "none"])
    monkeypatch.setattr(
        guided_recipe.interaction,
        "select_one",
        lambda *args, **kwargs: next(selections),
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "select_prompt_file",
        lambda *args, **kwargs: Path("system.txt"),
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "choose_csv_fields",
        lambda *args, **kwargs: ["title"],
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "select_many",
        lambda *args, **kwargs: ["attachment"],
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "input_text",
        lambda *args, **kwargs: kwargs.get("default") or "",
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "input_number",
        lambda *args, **kwargs: kwargs["default"],
    )
    answers = iter([False, False, False, True])
    monkeypatch.setattr(
        guided_recipe.interaction,
        "confirm",
        lambda *args, **kwargs: next(answers),
    )

    request = guided_recipe.collect_recipe_request(context, "demo", "summary")

    assert request == recipes.CreateRecipeRequest(
        workspace_root=context.workspace_root,
        project_name="demo",
        recipe_name="summary",
        definition=RecipeDefinition(
                       api_key_env="GEMINI_API_KEY",
            prompt_mode="default",
            prompt_paths=[Path("system.txt")],
            selected_fields=["title"],
            attachment_path_fields=["attachment"],
            model="gemini-3.8-flash",
            structured_output=False,
        ),
    )


def test_guided_resolution_mutates_through_app_and_reloads(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import resolution, runs
    from genmaster.cli.guided import resolve

    summary = resolution.RunResolutionView(
        project_name="demo",
        run_name="run-1",
        label=None,
        recipe_names=["summary"],
        log_path=Path("runs/run-1/run.log"),
        batch_state=None,
        provider_owned=False,
        required_jobs=1,
        export_ready_jobs=0,
        pending_jobs=1,
        failed_jobs=0,
        skipped_jobs=0,
        partial=False,
        run_state="needs_resolution",
        next_action="resolve",
        categories=[resolution.ResolutionCategory("pending", "Pending jobs", ["0001"])],
        actions=["exit"],
    )
    job = resolution.ResolutionJobView(
        job_id="0001",
        source_row_index=0,
        recipe_name="summary",
        status="pending",
        category="pending",
        latest_attempt=None,
        selected_attempt=None,
        last_error=None,
        skip_reason=None,
        retryable=True,
        exportable=False,
        actions=["resume", "skip", "leave"],
        attempts=[],
    )
    from dataclasses import replace

    refreshed = replace(summary, required_jobs=0, pending_jobs=0, skipped_jobs=1,
                        categories=[], run_state="complete", next_action="export",
                        actions=["export", "exit"], skipped_reasons=["0001: Not needed."])
    views = iter([summary, refreshed])
    rendered = []
    selections = iter(["pending", "0001", "skip", "exit"])
    skipped: list[runs.SkipJobRequest] = []
    monkeypatch.setattr(
        resolve.resolution, "show_resolution", lambda *args: next(views)
    )
    monkeypatch.setattr(resolve.resolution, "show_resolution_job", lambda *args: job)
    monkeypatch.setattr(resolve.interaction, "select_one", lambda *args, **kwargs: next(selections))
    monkeypatch.setattr(resolve.interaction, "input_text", lambda *args, **kwargs: "Not needed.")
    monkeypatch.setattr(resolve.interaction, "confirm", lambda *args, **kwargs: True)
    monkeypatch.setattr(resolve, "render_result", lambda result, **kwargs: rendered.append(result))
    monkeypatch.setattr(
        resolve.runs,
        "skip_job",
        lambda request: (
            skipped.append(request)
            or runs.SkipJobResult("demo", "run-1", "0001", request.reason, "complete", "export")
        ),
    )

    resolve.resolve_run(_context(tmp_path), "demo", "run-1")

    assert [request.job_id for request in skipped] == ["0001"]
    assert rendered[-1] == refreshed


def test_guided_resolution_resume_uses_shared_progress_renderer(
    tmp_path: Path, monkeypatch
) -> None:
    from genmaster.app import runs
    from genmaster.cli.guided import resolve

    view = SimpleNamespace(project_name="demo", run_name="run-1")
    job = SimpleNamespace(job_id="0001", recipe_name="summary", category="pending")
    plan = runs.ResumeRunPlan(
        tmp_path / "genmaster/projects/demo/runs/run-1",
        "run-1",
        "summary",
        "Using run-1.",
        "unfinished",
        None,
        ["0001"],
    )
    callbacks = []
    monkeypatch.setattr(resolve.runs, "plan_resume", lambda request: plan)
    monkeypatch.setattr(resolve.interaction, "confirm", lambda *args, **kwargs: True)
    monkeypatch.setattr(resolve, "render_plan", lambda *args, **kwargs: None)
    monkeypatch.setattr(resolve, "render_result", lambda *args, **kwargs: None)
    monkeypatch.setattr(
        resolve.runs,
        "execute_resume",
        lambda value, callback=None: callbacks.append(callback) or object(),
    )

    class _Renderer:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    renderer = _Renderer()
    monkeypatch.setattr(resolve, "RunProgressRenderer", lambda *args, **kwargs: renderer)

    resolve._resume(_context(tmp_path), view, job)  # type: ignore[arg-type]

    assert callbacks == [renderer]


def test_guided_failure_resume_shows_billing_facts_before_consent(
    tmp_path: Path, monkeypatch
) -> None:
    from genmaster.app import runs
    from genmaster.cli.guided import resolve

    view = SimpleNamespace(project_name="demo", run_name="run-1")
    job = SimpleNamespace(job_id="0001", recipe_name="summary", category="request_failures")
    plan = runs.ResumeRunPlan(
        tmp_path / "genmaster/projects/demo/runs/run-1",
        "run-1",
        "summary",
        "Using run-1.",
        "unfinished",
        None,
        ["0001"],
        possibly_billed_count=1,
        failure_reason_counts={"timed_out": 1},
    )
    prompts: list[str] = []
    requests: list[runs.ResumeRunRequest] = []
    monkeypatch.setattr(
        resolve.runs,
        "plan_resume",
        lambda request: requests.append(request) or plan,
    )
    monkeypatch.setattr(
        resolve.interaction,
        "confirm",
        lambda prompt, **kwargs: prompts.append(prompt) or True,
    )
    monkeypatch.setattr(resolve, "render_plan", lambda *args, **kwargs: None)
    monkeypatch.setattr(resolve, "render_result", lambda *args, **kwargs: None)
    executed = []
    monkeypatch.setattr(
        resolve.runs,
        "execute_resume",
        lambda value, callback=None: executed.append(value) or object(),
    )

    resolve._resume(_context(tmp_path), view, job)  # type: ignore[arg-type]

    assert len(requests) == 1
    assert requests[0].scope == "unfinished"
    assert requests[0].rerun_resolved is False
    assert len(prompts) == 1
    assert "1 job may already have cost money" in prompts[0]
    assert "timed out: 1" in prompts[0]
    assert len(executed) == 1


def test_guided_recipe_edit_preserves_saved_defaults(tmp_path: Path, monkeypatch) -> None:
    from genmaster.app import recipes
    from genmaster.cli.guided import recipe as guided_recipe
    from genmaster.project.models import (
        RecipeConfig,
        RecipeGenerationConfig,
        RecipeInputConfig,
        RecipePromptConfig,
        RecipeSchemaConfig,
        RecipeSection,
    )

    recipe_root = tmp_path / "genmaster/projects/demo/recipes/custom"
    saved = recipes.RecipeView(
        "demo",
        "custom",
        recipe_root,
        RecipeConfig(
            recipe=RecipeSection(name="custom"),
            input=RecipeInputConfig(
                selected_fields=["title"], attachment_path_fields=["attachment"]
            ),
            prompt=RecipePromptConfig(mode="customized", prompt_file="template.txt"),
            schema=RecipeSchemaConfig(structured_output=True, schema_file="schema.json"),
            generation=RecipeGenerationConfig(
                           api_key_env="GEMINI_API_KEY",
                api_format="openai-responses",
                model="saved-model",
                max_output_tokens=200,
                thinking_level="high",
                concurrency=2,
                retry_count=1,
                strict_schema=True,
            ),
        ),
        ["template.txt", "schema.json"],
    )
    recipe_root.mkdir(parents=True, exist_ok=True)
    (recipe_root / "template.txt").write_text("Read {title}.")
    form = recipes.RecipeFormContext(
        "demo",
        ["title", "attachment"],
        [{"title": "Example", "attachment": ""}],
        saved,
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "select_one",
        lambda *args, **kwargs: kwargs.get("default"),
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "confirm",
        lambda *args, **kwargs: kwargs.get("default", False),
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "choose_csv_fields",
        lambda headers, rows, defaults: defaults,
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "select_many",
        lambda *args, **kwargs: ["attachment"],
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "input_text",
        lambda *args, **kwargs: kwargs.get("default") or "",
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "input_number",
        lambda *args, **kwargs: kwargs["default"],
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "select_prompt_file",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("prompt replaced")),
    )
    monkeypatch.setattr(
        guided_recipe.interaction,
        "select_schema_file",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("schema replaced")),
    )

    request = guided_recipe.collect_recipe_request(_context(tmp_path), "demo", "custom", form=form)

    assert request is not None
    assert request.definition.prompt_mode == "customized"
    assert request.definition.prompt_paths == [recipe_root / "template.txt"]
    assert request.definition.schema_path == recipe_root / "schema.json"
    assert request.definition.api_format == "openai-responses"
    assert request.definition.model == "saved-model"
    assert request.definition.max_output_tokens == 200
    assert request.definition.thinking_level == "high"
    assert request.definition.strict_schema is True


def test_guided_alternate_selection_replay_uses_rerun_resolved_preview(
    tmp_path, monkeypatch
):
    from genmaster.app import runs
    from genmaster.cli.guided import resolve

    prompts = []
    requests = []
    job = SimpleNamespace(job_id="0001", recipe_name="summary", category="alternate_selections")
    view = SimpleNamespace(project_name="demo", run_name="run-1")
    plan = runs.ResumeRunPlan(
        tmp_path / "genmaster/projects/demo/runs/run-1",
        "run-1",
        "summary",
        "Using run-1.",
        "unfinished",
        None,
        ["0001"],
        rerun_resolved=True,
        replay_counts={"completed": 1, "failed": 0, "skipped": 0},
    )
    monkeypatch.setattr(
        resolve.interaction, "confirm", lambda prompt, **kw: prompts.append(prompt) or False
    )
    monkeypatch.setattr(
        resolve.runs,
        "plan_resume",
        lambda request: requests.append(request) or plan,
    )
    monkeypatch.setattr(resolve, "render_plan", lambda *args, **kwargs: None)
    monkeypatch.setattr(resolve, "render_result", lambda *args, **kwargs: None)
    resolve._resume(_context(tmp_path), view, job)  # type: ignore[arg-type]
    assert len(requests) == 1
    assert requests[0].scope == "unfinished"
    assert requests[0].rerun_resolved is True
    assert "replay" in prompts[0].lower()
    assert "bill again" in prompts[0]
