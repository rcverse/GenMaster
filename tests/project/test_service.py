from pathlib import Path
from typing import Any, cast

import pytest


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_recipe_yaml_without_media_resolution_loads_as_none(tmp_path: Path) -> None:
    from genmaster.project.service import load_recipe_config

    recipe_file = tmp_path / "recipes" / "summary" / "recipe.yaml"
    _write_text(
        recipe_file,
        "\n".join(
            [
                "recipe:",
                "  name: summary",
                "input:",
                "  selected_fields: [title]",
                "prompt:",
                "  mode: default",
                "  system_prompt_file: system_prompt.txt",
                "schema:",
                "  structured_output: false",
                "generation:",
                "  model: gemini-2.5-flash",
            ]
        )
        + "\n",
    )

    recipe = load_recipe_config(tmp_path, "summary")

    assert recipe.generation.media_resolution is None


def test_project_and_run_paths_expose_expected_layout(tmp_path: Path) -> None:
    from genmaster.project.paths import ProjectPaths
    from genmaster.runs.storage import RunPaths

    project_root = tmp_path / "genmaster" / "projects" / "demo-project"
    project_paths = ProjectPaths.for_root(project_root)
    run_paths = RunPaths.for_root(project_paths.run_root("summary-production-20260319-143000"))

    assert project_paths.root == project_root
    assert project_paths.project_file == project_root / "project.yaml"
    assert project_paths.inputs_dir == project_root / "inputs"
    assert project_paths.source_csv == project_root / "inputs/source.csv"
    assert project_paths.sample_sets_dir == project_root / "inputs/sample_sets"
    assert project_paths.recipes_dir == project_root / "recipes"
    assert project_paths.runs_dir == project_root / "runs"
    assert project_paths.compare_dir == project_root / "compare"

    assert project_paths.recipe_root("summary") == project_root / "recipes/summary"
    assert project_paths.recipe_config_file("summary") == (
        project_root / "recipes/summary/recipe.yaml"
    )
    assert project_paths.sample_set_root("smoke-5") == project_root / "inputs/sample_sets/smoke-5"
    assert (
        project_paths.sample_set_file("smoke-5")
        == project_root / "inputs/sample_sets/smoke-5/sample_set.yaml"
    )
    assert project_paths.run_root("summary-production-20260319-143000") == (
        project_root / "runs/summary-production-20260319-143000"
    )

    from genmaster.runs.storage import RunStorage

    store = RunStorage(run_paths.root)
    assert run_paths.manifest_file == store.run_file == run_paths.root / "run.json"
    assert store.jobs_file == run_paths.root / "jobs.jsonl"
    assert store.events_file == run_paths.root / "events.jsonl"
    assert store.frozen_dir == run_paths.root / "frozen"
    assert run_paths.exports_dir == run_paths.root / "exports"


def test_project_recipe_sample_set_and_run_models_round_trip_from_disk(tmp_path: Path) -> None:
    from genmaster.project.models import (
        LoggingConfig,
        ProjectConfig,
        ProjectExportConfig,
        ProjectSection,
        RecipeConfig,
        RecipeGenerationConfig,
        RecipeInputConfig,
        RecipePromptConfig,
        RecipeSchemaConfig,
        RecipeSection,
        SampleSetManifest,
    )
    from genmaster.project.paths import (
        ProjectPaths,
        atomic_write_yaml,
        read_yaml_file,
    )
    from genmaster.runs.models import ExportOverrideConfig, JobManifest, RunManifest
    from genmaster.runs.storage import RunPaths

    project_paths = ProjectPaths.for_root(tmp_path / "demo-project")
    run_paths = RunPaths.for_root(project_paths.run_root("summary-production-20260319-143000"))

    project_config = ProjectConfig(
        project=ProjectSection(
            name="demo-project",
            created_at="2026-03-19T14:00:00Z",
            source_file="source.csv",
            default_recipe="summary",
            default_sample_set="smoke-5",
        ),
        export=ProjectExportConfig(
            source_columns=["title"],
            generated_columns=["summary"],
            column_order=["title", "summary"],
            display_names={"summary": "Summary"},
        ),
        logging=LoggingConfig(file_path="logs/run.log"),
    )
    recipe_config = RecipeConfig(
        recipe=RecipeSection(name="summary", created_at="2026-03-19T14:00:00Z"),
        input=RecipeInputConfig(selected_fields=["title", "body"]),
        prompt=RecipePromptConfig(
            mode="default",
            system_prompt_file="system_prompt.txt",
        ),
        schema=RecipeSchemaConfig(structured_output=False),
        generation=RecipeGenerationConfig(api_key_env="GEMINI_API_KEY", model="gemini-2.5-flash"),
    )
    sample_set = SampleSetManifest(
        name="smoke-5",
        created_at="2026-03-19T14:00:00Z",
        source_file="source.csv",
        source_file_hash="sha256-demo",
        selection_mode="random_rows",
        requested_rows=5,
        requested_percent=None,
        seed=42,
        selected_row_count=5,
        selected_row_indices=[1, 2, 3, 4, 5],
    )
    run_manifest = RunManifest(
        run_name="summary-production-20260319-143000",
        run_type="production",
        recipe_name="summary",
        source_file="source.csv",
        source_file_hash="sha256-demo",
        sample_set_name=None,
        total_source_rows=10,
        selected_row_count=10,
        selected_row_indices=list(range(10)),
        created_at="2026-03-19T14:30:00Z",
        first_execution_at=None,
        execution_fingerprint=None,
        job_counts={"pending": 10},
    )
    job_manifest = JobManifest(
        job_id="0001",
        source_row_index=0,
        source_row_data={"title": "Alpha", "body": "First row"},
        status="pending",
        latest_attempt=None,
        selected_attempt=None,
        available_versions=0,
        override_active=False,
        override_reason=None,
        last_error=None,
    )
    export_override = ExportOverrideConfig(
        generated_columns=["summary"],
        column_order=["title", "summary"],
    )

    atomic_write_yaml(project_paths.project_file, project_config.model_dump(mode="json"))
    atomic_write_yaml(
        project_paths.recipe_config_file("summary"),
        recipe_config.model_dump(mode="json"),
    )
    atomic_write_yaml(project_paths.sample_set_file("smoke-5"), sample_set.model_dump(mode="json"))
    from genmaster.runs.storage import RunStorage

    store = RunStorage(run_paths.root)
    atomic_write_yaml(store.recipe_config_file("summary"), recipe_config.model_dump(mode="json"))
    store.initialize(run_manifest.model_dump(mode="json"), [job_manifest.model_dump(mode="json")])
    store.append("export_settings_changed", data=export_override.model_dump(mode="json"))

    loaded_project = ProjectConfig.model_validate(read_yaml_file(project_paths.project_file))
    loaded_recipe_config = RecipeConfig.model_validate(
        read_yaml_file(project_paths.recipe_config_file("summary"))
    )
    loaded_sample_set = SampleSetManifest.model_validate(
        read_yaml_file(project_paths.sample_set_file("smoke-5"))
    )
    loaded_run_manifest = store.snapshot().run
    loaded_export_override = ExportOverrideConfig.model_validate(
        store.snapshot().export_settings
    )
    loaded_job_manifest = JobManifest.model_validate(
        store.snapshot().jobs[0].model_dump(mode="json")
    )

    assert loaded_project == project_config
    assert loaded_recipe_config == recipe_config
    assert loaded_sample_set == sample_set
    assert loaded_run_manifest.run_name == run_manifest.run_name
    assert loaded_run_manifest.source_file_hash == run_manifest.source_file_hash
    assert loaded_run_manifest.selected_row_count == 1
    assert loaded_run_manifest.job_counts == {"pending": 1}
    assert loaded_export_override == export_override
    assert loaded_job_manifest == job_manifest


def test_create_project_copies_source_csv_and_persists_first_recipe(tmp_path: Path) -> None:
    from genmaster.app.projects import CreateProjectRequest, create_project
    from genmaster.project.paths import ProjectPaths, read_yaml_file
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
        update_project_settings,
    )

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    user_suffix = _write_text(tmp_path / "external/user_suffix.txt", "Keep it concise.")
    project_root = tmp_path / "genmaster" / "projects" / "demo-project"

    create_project(
        CreateProjectRequest(project_root.parent.parent, "demo-project", data_path=source_csv)
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt, user_suffix],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    update_project_settings(project_root, default_recipe="summary")

    project_paths = ProjectPaths.for_root(project_root)
    project_payload = read_yaml_file(project_paths.project_file)
    recipe_config = load_recipe_config(project_root, "summary")

    assert project_paths.source_csv.read_text() == source_csv.read_text()
    assert (project_paths.recipe_root("summary") / "system_prompt.txt").read_text() == (
        "Summarize each row."
    )
    assert (project_paths.recipe_root("summary") / "user_suffix.txt").read_text() == (
        "Keep it concise."
    )
    assert project_payload["project"]["default_recipe"] == "summary"
    assert recipe_config.input.selected_fields == ["title", "body"]
    assert recipe_config.prompt.mode == "default"
    assert recipe_config.prompt.system_prompt_file == "system_prompt.txt"
    assert recipe_config.prompt.user_suffix_file == "user_suffix.txt"


def test_create_project_from_a_folder_generates_rows_without_copying(tmp_path: Path) -> None:
    """The folder scan is a CSV generator: one row per file, no type curation, no copy."""

    from genmaster.app.projects import CreateProjectRequest, create_project
    from genmaster.csv_input import load_source_rows
    from genmaster.project.paths import ProjectPaths
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
        update_project_settings,
    )

    source_dir = tmp_path / "external/papers"
    pdf = _write_text(source_dir / "a.pdf", "%PDF-1.4 alpha")
    notes = _write_text(source_dir / "notes.txt", "plain text")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Analyze each file.")
    project_root = tmp_path / "genmaster" / "projects" / "literature"

    source = create_project(
        CreateProjectRequest(project_root.parent.parent, "literature", data_path=source_dir)
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="coding",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=[],
            structured_output=False,
            attachment_path_fields=["attachment"],
        ),
    )
    update_project_settings(project_root, default_recipe="coding")
    scanned_file_count = source.scanned_file_count

    project_paths = ProjectPaths.for_root(project_root)
    recipe_config = load_recipe_config(project_root, "coding")
    rows = load_source_rows(project_paths.source_csv)

    assert scanned_file_count == 2
    assert [row["attachment"] for row in rows] == [str(pdf.resolve()), str(notes.resolve())]
    # The scan is a generator: it names files where they are and records nothing else.
    assert all(set(row) == {"id", "attachment"} for row in rows)
    assert not (project_root / "inputs/files").exists()
    assert recipe_config.input.selected_fields == []
    assert recipe_config.input.attachment_path_fields == ["attachment"]


def test_the_project_csv_is_copied_verbatim_with_attachment_cells_untouched(
    tmp_path: Path,
) -> None:
    """Nothing is ingested: the operator's cells are what later steps read."""

    from genmaster.app.projects import CreateProjectRequest, create_project
    from genmaster.csv_input import load_source_rows
    from genmaster.project.paths import ProjectPaths
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        update_project_settings,
    )

    external = tmp_path / "external"
    absolute = _write_text(external / "docs/absolute.pdf", "%PDF-1.4 absolute")
    png = _write_text(external / "docs/other.png", "not really a png")
    source_csv = _write_text(
        external / "source.csv",
        f"id,title,attachment\n1,Alpha,{absolute}\n2,Beta,{png}\n3,Gamma,\n",
    )
    system_prompt = _write_text(external / "system.txt", "Summarize each row.")
    project_root = tmp_path / "genmaster" / "projects" / "mixed"

    create_project(CreateProjectRequest(project_root.parent.parent, "mixed", data_path=source_csv))
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=False,
            attachment_path_fields=["attachment"],
        ),
    )
    update_project_settings(project_root, default_recipe="summary")

    project_csv = ProjectPaths.for_root(project_root).source_csv
    rows = load_source_rows(project_csv)

    assert project_csv.read_text() == source_csv.read_text()
    assert rows[0]["attachment"] == str(absolute)
    assert rows[1]["attachment"] == str(png)
    assert rows[2]["attachment"] == ""
    # No identity columns are added.
    assert all(set(row) == {"id", "title", "attachment"} for row in rows)


def test_naming_an_attachment_column_the_csv_lacks_is_rejected(tmp_path: Path) -> None:
    import pytest

    from genmaster.errors import PromptValidationError
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(tmp_path / "external/source.csv", "id,title\n1,Alpha\n")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")

    with pytest.raises(PromptValidationError, match="Attachment column"):
        create_project_with_recipe(
            project_root=tmp_path / "demo-project",
            project_name="demo-project",
            source_csv=source_csv,
            recipe=RecipeUpsertRequest(
                       api_key_env="GEMINI_API_KEY",
                recipe_name="summary",
                prompt_mode="default",
                prompt_paths=[system_prompt],
                selected_fields=["title"],
                structured_output=False,
                attachment_path_fields=["nope"],
            ),
        )


@pytest.mark.parametrize(
    ("recipe_name", "message"),
    [
        ("", "Recipe name"),
        ("   ", "Recipe name"),
        (".", "Recipe name"),
        ("..", "Recipe name"),
        ("review/../evil", "Recipe name"),
        ("review\\evil", "Recipe name"),
    ],
)
def test_create_or_update_recipe_rejects_invalid_workspace_names(
    tmp_path: Path, recipe_name: str, message: str
) -> None:
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "genmaster" / "projects" / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )

    with pytest.raises(ValueError, match=message):
        create_or_update_recipe(
            project_root,
            RecipeUpsertRequest(
                api_key_env="GEMINI_API_KEY",
                recipe_name=recipe_name,
                prompt_mode="default",
                prompt_paths=[system_prompt],
                selected_fields=["title", "body"],
                structured_output=False,
            ),
        )


@pytest.mark.parametrize(
    ("target_recipe_name", "message"),
    [
        ("", "Recipe name"),
        ("   ", "Recipe name"),
        (".", "Recipe name"),
        ("..", "Recipe name"),
        ("review/../evil", "Recipe name"),
        ("review\\evil", "Recipe name"),
    ],
)
def test_duplicate_recipe_rejects_invalid_target_names(
    tmp_path: Path, target_recipe_name: str, message: str
) -> None:
    from genmaster.project.service import RecipeUpsertRequest, duplicate_recipe
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )

    with pytest.raises(ValueError, match=message):
        duplicate_recipe(
            project_root,
            source_recipe_name="summary",
            target_recipe_name=target_recipe_name,
        )


def test_create_project_rejects_customized_prompt_with_unknown_placeholders(
    tmp_path: Path,
) -> None:
    import pytest

    from genmaster.errors import PromptValidationError
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(tmp_path / "external/source.csv", "title,body\nAlpha,First row\n")
    prompt_file = _write_text(
        tmp_path / "external/prompt.txt",
        "Write a summary for {title} using {missing_field}.",
    )

    with pytest.raises(PromptValidationError):
        create_project_with_recipe(
            project_root=tmp_path / "demo-project",
            project_name="demo-project",
            source_csv=source_csv,
            recipe=RecipeUpsertRequest(
                       api_key_env="GEMINI_API_KEY",
                recipe_name="summary",
                prompt_mode="customized",
                prompt_paths=[prompt_file],
                selected_fields=["title", "body"],
                structured_output=False,
            ),
        )


def test_create_project_rejects_selected_fields_missing_from_source_csv(tmp_path: Path) -> None:
    import pytest

    from genmaster.errors import PromptValidationError
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(tmp_path / "external/source.csv", "title,body\nAlpha,First row\n")
    prompt_file = _write_text(tmp_path / "external/system.txt", "Summarize each row.")

    with pytest.raises(PromptValidationError):
        create_project_with_recipe(
            project_root=tmp_path / "demo-project",
            project_name="demo-project",
            source_csv=source_csv,
            recipe=RecipeUpsertRequest(
                       api_key_env="GEMINI_API_KEY",
                recipe_name="summary",
                prompt_mode="default",
                prompt_paths=[prompt_file],
                selected_fields=["title", "missing"],
                structured_output=False,
            ),
        )


def test_create_project_rejects_unparseable_or_incompatible_schema(tmp_path: Path) -> None:
    import pytest

    from genmaster.errors import SchemaCompatibilityError, SchemaFileError
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(tmp_path / "external/source.csv", "title\nAlpha\n")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    bad_json_schema = _write_text(tmp_path / "external/bad-schema.json", "{not valid json}")
    incompatible_schema = _write_text(
        tmp_path / "external/incompatible-schema.json",
        '{"type":"object","required":"summary"}',
    )

    with pytest.raises(SchemaFileError):
        create_project_with_recipe(
            project_root=tmp_path / "bad-json-project",
            project_name="bad-json-project",
            source_csv=source_csv,
            recipe=RecipeUpsertRequest(
                       api_key_env="GEMINI_API_KEY",
                recipe_name="summary",
                prompt_mode="default",
                prompt_paths=[system_prompt],
                selected_fields=["title"],
                structured_output=True,
                schema_path=bad_json_schema,
            ),
        )

    with pytest.raises(SchemaCompatibilityError):
        create_project_with_recipe(
            project_root=tmp_path / "incompatible-schema-project",
            project_name="incompatible-schema-project",
            source_csv=source_csv,
            recipe=RecipeUpsertRequest(
                       api_key_env="GEMINI_API_KEY",
                recipe_name="summary",
                prompt_mode="default",
                prompt_paths=[system_prompt],
                selected_fields=["title"],
                structured_output=True,
                schema_path=incompatible_schema,
            ),
        )


def test_strict_grammar_findings_do_not_block_either_openai_format(tmp_path: Path) -> None:
    """Both OpenAI formats save strict requests outside OpenAI's documented subset.

    The preview reports the findings; general JSON Schema and export-root validation
    remain hard errors. Gemini refuses strict_schema outright (covered elsewhere).
    """

    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
    )
    from genmaster.types import ApiFormat
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(tmp_path / "external/source.csv", "title\nAlpha\n")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    schema = _write_text(
        tmp_path / "external/schema.json",
        '{"type":"object","properties":{"summary":{"allOf":[{"type":"string"}]},'
        '"score":{"type":"integer"}},"required":["summary"]}',
    )
    project_root = tmp_path / "genmaster" / "projects" / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="lenient-gemini",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=True,
            schema_path=schema,
        ),
    )
    assert load_recipe_config(project_root, "lenient-gemini").generation.strict_schema is False

    cases: list[tuple[str, ApiFormat, str]] = [
        ("strict-compatible", "openai-chat", "gpt-5.1"),
        ("strict-openai", "openai-responses", "gpt-5.6"),
    ]
    for recipe_name, api_format, model in cases:
        create_or_update_recipe(
            project_root,
            RecipeUpsertRequest(
                api_key_env="GEMINI_API_KEY",
                recipe_name=recipe_name,
                prompt_mode="default",
                prompt_paths=[system_prompt],
                selected_fields=["title"],
                structured_output=True,
                schema_path=schema,
                api_format=api_format,
                model=model,
                strict_schema=True,
            ),
        )
        assert load_recipe_config(project_root, recipe_name).generation.strict_schema is True


def test_project_config_updates_defaults_export_logging_and_recipe_workflow(
    tmp_path: Path,
) -> None:
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        duplicate_recipe,
        list_recipes,
        load_project_config,
        load_recipe_config,
        update_project_settings,
    )
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\nGamma,Third row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    review_prompt = _write_text(tmp_path / "external/review.txt", "Review {title}: {body}")
    project_root = tmp_path / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="smoke-2",
            row_count=2,
            seed=42,
        )
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="review",
            prompt_mode="customized",
            prompt_paths=[review_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="review",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["body"],
            structured_output=False,
        ),
    )
    duplicate_recipe(project_root, source_recipe_name="review", target_recipe_name="review-copy")
    update_project_settings(
        project_root,
        default_recipe="review-copy",
        default_sample_set="smoke-2",
        source_columns=["title"],
        generated_columns=["summary"],
        column_order=["title", "summary"],
        display_names={"summary": "Summary"},
        console_level="WARNING",
        file_level="INFO",
        file_path="logs/custom.log",
    )

    project_config = load_project_config(project_root)
    review_recipe = load_recipe_config(project_root, "review")
    duplicated_recipe = load_recipe_config(project_root, "review-copy")

    assert list_recipes(project_root) == ["review", "review-copy", "summary"]
    assert project_config.project.default_recipe == "review-copy"
    assert project_config.project.default_sample_set == "smoke-2"
    assert project_config.export.column_order == ["title", "summary"]
    assert project_config.export.display_names == {"summary": "Summary"}
    assert project_config.logging.console_level == "WARNING"
    assert project_config.logging.file_level == "INFO"
    assert project_config.logging.file_path == "logs/custom.log"
    assert review_recipe.input.selected_fields == ["body"]
    assert review_recipe.prompt.mode == "default"
    assert duplicated_recipe.recipe.name == "review-copy"
    assert duplicated_recipe.input.selected_fields == ["body"]


def test_create_or_update_recipe_prunes_stale_simple_assets_when_switching_to_customized(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import ProjectPaths
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(tmp_path / "external/source.csv", "title,body\nAlpha,First row\n")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    user_suffix = _write_text(tmp_path / "external/suffix.txt", "Keep it short.")
    custom_prompt = _write_text(tmp_path / "external/prompt.txt", "Review {title}: {body}")
    project_root = tmp_path / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt, user_suffix],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="customized",
            prompt_paths=[custom_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )

    recipe_root = ProjectPaths.for_root(project_root).recipe_root("summary")
    assert not (recipe_root / "system_prompt.txt").exists()
    assert not (recipe_root / "user_suffix.txt").exists()
    assert (recipe_root / "prompt.txt").exists()


def test_create_or_update_recipe_can_reuse_existing_managed_prompt_asset_when_switching_modes(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import ProjectPaths
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
    )
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(tmp_path / "external/source.csv", "title,body\nAlpha,First row\n")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )

    recipe_root = ProjectPaths.for_root(project_root).recipe_root("summary")
    existing_system_prompt = recipe_root / "system_prompt.txt"

    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="customized",
            prompt_paths=[existing_system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )

    recipe_config = load_recipe_config(project_root, "summary")
    assert recipe_config.prompt.mode == "customized"
    assert (recipe_root / "prompt.txt").read_text() == "Summarize each row."
    assert not (recipe_root / "system_prompt.txt").exists()


def test_create_or_update_recipe_prunes_stale_customized_assets_when_switching_to_simple(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import ProjectPaths
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(tmp_path / "external/source.csv", "title,body\nAlpha,First row\n")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    custom_prompt = _write_text(tmp_path / "external/prompt.txt", "Review {title}: {body}")
    project_root = tmp_path / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="customized",
            prompt_paths=[custom_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )

    recipe_root = ProjectPaths.for_root(project_root).recipe_root("summary")
    assert (recipe_root / "system_prompt.txt").exists()
    assert not (recipe_root / "prompt.txt").exists()
    assert not (recipe_root / "user_suffix.txt").exists()


def test_create_or_update_recipe_prunes_schema_when_structured_output_is_disabled(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import ProjectPaths
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(tmp_path / "external/source.csv", "title\nAlpha\n")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    schema_path = _write_text(
        tmp_path / "external/schema.json",
        '{"type":"object","properties":{"summary":{"type":"string"}},"required":["summary"]}',
    )
    project_root = tmp_path / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=True,
            schema_path=schema_path,
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=False,
        ),
    )

    recipe_root = ProjectPaths.for_root(project_root).recipe_root("summary")
    assert not (recipe_root / "schema.json").exists()


def test_update_project_settings_rejects_missing_default_recipe(tmp_path: Path) -> None:
    import pytest

    from genmaster.project.service import RecipeUpsertRequest, update_project_settings
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(tmp_path / "external/source.csv", "title,body\nAlpha,First row\n")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )

    with pytest.raises(ValueError, match="Default recipe"):
        update_project_settings(project_root, default_recipe="missing-recipe")


def test_update_project_settings_rejects_missing_default_sample_set(tmp_path: Path) -> None:
    import pytest

    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set
    from genmaster.project.service import RecipeUpsertRequest, update_project_settings
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )

    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="smoke-2",
            row_count=2,
            seed=42,
        )
    )

    with pytest.raises(ValueError, match="Default sample set"):
        update_project_settings(project_root, default_sample_set="missing-sample-set")


def test_default_resolution_uses_project_defaults_then_latest_or_only_choice(
    tmp_path: Path,
) -> None:
    import pytest

    from genmaster.project.paths import ProjectPaths, atomic_write_yaml, read_yaml_file
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        resolve_recipe_selection,
        resolve_sample_set_selection,
        update_project_settings,
    )
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\nGamma,Third row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    review_prompt = _write_text(tmp_path / "external/review.txt", "Review {title}: {body}")
    project_root = tmp_path / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    # Mimic a project created before the default_recipe pin: existing projects
    # on disk are never backfilled, so the no-default fallback still matters.
    project_paths = ProjectPaths.for_root(project_root)
    payload = read_yaml_file(project_paths.project_file)
    payload["project"]["default_recipe"] = None
    atomic_write_yaml(project_paths.project_file, payload)
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="review",
            prompt_mode="customized",
            prompt_paths=[review_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="smoke-2",
            row_count=2,
            seed=42,
        )
    )

    recipe_name, recipe_message = resolve_recipe_selection(
        project_root,
        requested_recipe_name=None,
    )
    sample_set_name, sample_message = resolve_sample_set_selection(
        project_root,
        requested_sample_set_name=None,
    )

    assert recipe_name == "review"
    assert "latest recipe" in recipe_message.lower()
    assert sample_set_name == "smoke-2"
    assert "only sample set" in sample_message.lower()

    update_project_settings(
        project_root,
        default_recipe="summary",
        default_sample_set="smoke-2",
    )
    recipe_name, recipe_message = resolve_recipe_selection(
        project_root,
        requested_recipe_name=None,
    )
    sample_set_name, sample_message = resolve_sample_set_selection(
        project_root,
        requested_sample_set_name=None,
    )

    assert recipe_name == "summary"
    assert "default recipe" in recipe_message.lower()
    assert sample_set_name == "smoke-2"
    assert "default sample set" in sample_message.lower()

    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="smoke-3",
            row_count=3,
            seed=99,
        )
    )
    update_project_settings(project_root, default_sample_set=None)

    with pytest.raises(ValueError):
        resolve_sample_set_selection(project_root, requested_sample_set_name=None)


def test_default_resolution_rejects_stale_default_recipe_pointer(tmp_path: Path) -> None:
    import pytest

    from genmaster.project.paths import ProjectPaths, atomic_write_yaml, read_yaml_file
    from genmaster.project.service import RecipeUpsertRequest, resolve_recipe_selection
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )

    project_paths = ProjectPaths.for_root(project_root)
    payload = read_yaml_file(project_paths.project_file)
    payload["project"]["default_recipe"] = "missing-recipe"
    atomic_write_yaml(project_paths.project_file, payload)

    with pytest.raises(ValueError, match="Default recipe"):
        resolve_recipe_selection(project_root, requested_recipe_name=None)


def test_default_resolution_rejects_stale_default_sample_set_pointer(tmp_path: Path) -> None:
    import pytest

    from genmaster.project.paths import ProjectPaths, atomic_write_yaml, read_yaml_file
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set
    from genmaster.project.service import RecipeUpsertRequest, resolve_sample_set_selection
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="smoke-2",
            row_count=2,
            seed=42,
        )
    )

    project_paths = ProjectPaths.for_root(project_root)
    payload = read_yaml_file(project_paths.project_file)
    payload["project"]["default_sample_set"] = "missing-sample-set"
    atomic_write_yaml(project_paths.project_file, payload)

    with pytest.raises(ValueError, match="Default sample set"):
        resolve_sample_set_selection(project_root, requested_sample_set_name=None)


def test_selection_boundaries_canonicalize_requested_and_default_workspace_names(
    tmp_path: Path,
) -> None:
    from genmaster.app.runs import StartRunRequest, plan_run_start
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_project_config,
        resolve_recipe_selection,
        resolve_sample_set_selection,
        update_project_settings,
    )
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\n",
    )
    summary_prompt = _write_text(tmp_path / "external/summary.txt", "Summarize each row.")
    review_prompt = _write_text(tmp_path / "external/review.txt", "Review {title}: {body}")
    project_root = tmp_path / "genmaster" / "projects" / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[summary_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="review",
            prompt_mode="customized",
            prompt_paths=[review_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="smoke-2",
            row_count=2,
            seed=42,
        )
    )

    update_project_settings(
        project_root,
        default_recipe=" review ",
        default_sample_set=" smoke-2 ",
    )

    recipe_name, recipe_message = resolve_recipe_selection(
        project_root,
        requested_recipe_name=" review ",
    )
    sample_set_name, sample_message = resolve_sample_set_selection(
        project_root,
        requested_sample_set_name=" smoke-2 ",
    )
    plan = plan_run_start(
        StartRunRequest(
            workspace_root=tmp_path / "genmaster",
            project_name="demo-project",
            recipe_name=" review ",
        )
    )
    project_config = load_project_config(project_root)

    assert project_config.project.default_recipe == "review"
    assert project_config.project.default_sample_set == "smoke-2"
    assert recipe_name == "review"
    assert recipe_message == "Using requested recipe 'review'."
    assert sample_set_name == "smoke-2"
    assert sample_message == "Using requested sample set 'smoke-2'."
    assert plan.recipe_name == "review"
    assert plan.run_name.startswith("review-production-")


def test_recipe_generation_settings_persist_on_create_or_update(tmp_path: Path) -> None:
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
    )
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    review_prompt = _write_text(tmp_path / "external/review.txt", "Review {title}: {body}")
    project_root = tmp_path / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="review",
            prompt_mode="customized",
            prompt_paths=[review_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
            model="gemini-2.5-pro",
            max_output_tokens=2048,
            media_resolution="high",
            concurrency=2,
            retry_count=3,
        ),
    )

    recipe_config = load_recipe_config(project_root, "review")

    assert recipe_config.generation.model == "gemini-2.5-pro"
    assert recipe_config.generation.max_output_tokens == 2048
    assert recipe_config.generation.media_resolution == "high"
    assert recipe_config.generation.concurrency == 2
    assert recipe_config.generation.retry_count == 3


def test_recipe_generation_update_distinguishes_omitted_from_explicit_none(
    tmp_path: Path,
) -> None:
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
    )
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
            max_output_tokens=2048,
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["body"],
            structured_output=False,
        ),
    )

    preserved_config = load_recipe_config(project_root, "summary")
    assert preserved_config.generation.max_output_tokens == 2048

    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=False,
            max_output_tokens=None,
        ),
    )

    cleared_config = load_recipe_config(project_root, "summary")
    assert cleared_config.generation.max_output_tokens is None


def test_recipe_generation_provider_fields_persist_and_update(tmp_path: Path) -> None:
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
    )
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
            api_format="openai-chat",
            model="example-model",
            base_url="https://api.openai.com/v1",
            api_key_env="OPENAI_API_KEY",
        ),
    )

    initial_config = load_recipe_config(project_root, "summary")
    assert initial_config.generation.api_format == "openai-chat"
    assert initial_config.generation.base_url == "https://api.openai.com/v1"
    assert initial_config.generation.api_key_env == "OPENAI_API_KEY"

    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["body"],
            structured_output=False,
            api_format="openai-chat",
            model="example-model",
            base_url=None,
            api_key_env="OPENAI_API_KEY",
        ),
    )

    updated_config = load_recipe_config(project_root, "summary")
    assert updated_config.generation.api_format == "openai-chat"
    assert updated_config.generation.base_url is None
    assert updated_config.generation.api_key_env == "OPENAI_API_KEY"


def test_recipe_generation_update_rejects_invalid_provider_fields(tmp_path: Path) -> None:
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
    )
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "demo-project"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )

    with pytest.raises(ValueError, match="api_format"):
        create_or_update_recipe(
            project_root,
            RecipeUpsertRequest(
                api_key_env="GEMINI_API_KEY",
                recipe_name="summary",
                prompt_mode="default",
                prompt_paths=[system_prompt],
                selected_fields=["body"],
                structured_output=False,
                api_format=cast(Any, "poe"),
                model="example-model",
            ),
        )

    recipe_config = load_recipe_config(project_root, "summary")
    assert recipe_config.generation.api_format == "gemini"


def test_project_settings_reject_run_log_paths_outside_run_root(tmp_path: Path) -> None:
    from genmaster.project.service import RecipeUpsertRequest, update_project_settings
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,body\nAlpha,First row\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "demo-project"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            structured_output=False,
        ),
    )

    for bad_path in ("/tmp/genmaster.log", "../outside.log", "logs/../../outside.log"):
        with pytest.raises(ValueError, match="Run log path"):
            update_project_settings(project_root, file_path=bad_path)


def test_customized_prompt_mode_works_alongside_an_attachment(tmp_path: Path) -> None:
    """The folder/CSV fork is gone, and with it the simple-mode-only restriction."""

    from genmaster.project.service import RecipeUpsertRequest, load_recipe_config
    from tests._projects import create_project_with_recipe

    source_dir = tmp_path / "external/papers"
    _write_text(source_dir / "a.pdf", "%PDF-1.4 alpha")
    prompt = _write_text(tmp_path / "external/prompt.txt", "Analyze item {id}.")
    project_root = tmp_path / "genmaster" / "projects" / "literature"

    create_project_with_recipe(
        project_root=project_root,
        project_name="literature",
        source_csv=source_dir,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="coding",
            prompt_mode="customized",
            prompt_paths=[prompt],
            selected_fields=["id"],
            structured_output=False,
        ),
    )

    recipe_config = load_recipe_config(project_root, "coding")

    assert recipe_config.prompt.mode == "customized"
    assert recipe_config.input.attachment_path_fields == ["attachment"]


def test_an_attachment_column_survives_a_settings_only_recipe_update(tmp_path: Path) -> None:
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
    )
    from tests._projects import create_project_with_recipe

    source_dir = tmp_path / "external/papers"
    _write_text(source_dir / "a.pdf", "%PDF-1.4 alpha")
    prompt = _write_text(tmp_path / "external/system.txt", "Analyze each file.")
    project_root = tmp_path / "genmaster" / "projects" / "literature"
    create_project_with_recipe(
        project_root=project_root,
        project_name="literature",
        source_csv=source_dir,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="coding",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=[],
            structured_output=False,
        ),
    )

    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="coding",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=[],
            structured_output=False,
        ),
    )
    kept = load_recipe_config(project_root, "coding").input.attachment_path_fields

    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="coding",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=[],
            structured_output=False,
            attachment_path_fields=[],
        ),
    )
    cleared = load_recipe_config(project_root, "coding").input.attachment_path_fields

    assert kept == ["attachment"]
    assert cleared == []


def test_saving_a_recipe_rejects_a_non_loopback_http_base_url(tmp_path: Path) -> None:
    """Knowable when the recipe is saved, so the operator is not told at run time."""

    from genmaster.errors import GenerationConfigError
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(tmp_path / "external/source.csv", "title\nAlpha\n")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")

    with pytest.raises(GenerationConfigError, match="HTTPS"):
        create_project_with_recipe(
            project_root=tmp_path / "genmaster/projects/demo-project",
            project_name="demo-project",
            source_csv=source_csv,
            recipe=RecipeUpsertRequest(
                       api_key_env="GEMINI_API_KEY",
                recipe_name="summary",
                prompt_mode="default",
                prompt_paths=[system_prompt],
                selected_fields=["title"],
                api_format="openai-chat",
                model="example-model",
                base_url="http://example.com/v1",
            ),
        )


def test_saving_a_recipe_accepts_a_loopback_http_base_url(tmp_path: Path) -> None:
    """Plain HTTP on loopback is a supported configuration, not a test hook."""

    from genmaster.project.service import RecipeUpsertRequest, load_recipe_config
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(tmp_path / "external/source.csv", "title\nAlpha\n")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "genmaster/projects/demo-project"

    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            api_format="openai-chat",
            model="example-model",
            base_url="http://127.0.0.1:8765/v1",
        ),
    )

    assert load_recipe_config(project_root, "summary").generation.base_url == (
        "http://127.0.0.1:8765/v1"
    )


def test_saving_a_recipe_rejects_extra_body_response_modes(tmp_path: Path) -> None:
    """A response mode the adapter cannot consume fails at save, before any rewrite."""

    from genmaster.errors import GenerationConfigError
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
    )
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(tmp_path / "external/source.csv", "title\nAlpha\n")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "genmaster/projects/demo-project"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
        ),
    )

    with pytest.raises(GenerationConfigError, match="stream") as exc_info:
        create_or_update_recipe(
            project_root,
            RecipeUpsertRequest(
                api_key_env="GEMINI_API_KEY",
                recipe_name="summary",
                prompt_mode="default",
                prompt_paths=[system_prompt],
                selected_fields=["title"],
                api_format="openai-chat",
                model="example-model",
                extra_body={"stream": True},
            ),
        )

    assert "generation.extra_body" in str(exc_info.value)
    saved = load_recipe_config(project_root, "summary")
    assert saved.generation.api_format == "gemini"
    assert saved.generation.extra_body == {}
