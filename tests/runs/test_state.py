from pathlib import Path


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _create_run(tmp_path: Path) -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.runs.service import RunCreateRequest, create_run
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
            schema_path=None,
        ),
    )
    return create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )


def test_load_job_manifests_follows_jobs_manifest_order(tmp_path: Path) -> None:
    import json

    from genmaster.runs.state import load_job_manifests
    from genmaster.runs.storage import RunPaths, RunStorage

    run_root = _create_run(tmp_path)
    run_paths = RunPaths.for_root(run_root)
    store = RunStorage(run_paths.root)
    records = store._read_lines(store.jobs_file)
    store.jobs_file.write_text(
        "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in reversed(records))
    )

    manifests = load_job_manifests(run_paths)

    assert [manifest.job_id for manifest in manifests] == ["0002", "0001"]


def test_load_job_manifest_loads_one_job_by_id(tmp_path: Path) -> None:
    from genmaster.runs.state import load_job_manifest
    from genmaster.runs.storage import RunPaths

    run_root = _create_run(tmp_path)
    run_paths = RunPaths.for_root(run_root)

    manifest = load_job_manifest(run_paths, "0001")

    assert manifest.job_id == "0001"
    assert manifest.source_row_index == 0
    assert manifest.source_row_data == {"title": "Alpha", "body": "First row"}
