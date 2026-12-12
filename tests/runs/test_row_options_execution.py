"""Per-row provider options through run execution, resume, samples and batch.

The seam-level parse/merge contract lives in ``test_row_provider_options.py``; this
module covers what a run does with it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from genmaster.project.paths import (
    atomic_write_json,
    atomic_write_yaml,
    read_json_file,
    read_yaml_file,
)
from genmaster.runs.storage import RunPaths, RunStorage
from tests.runs.test_execute import FakeConnector
from tests.runs.test_row_provider_options import (
    OPTIONS_COLUMN,
    attempt_payload,
    attempt_report,
    create_options_run,
    job_status,
    write_csv,
    write_text,
)


def test_row_options_reach_the_provider_per_row_and_a_bad_cell_fails_only_its_row(
    tmp_path: Path,
) -> None:
    """The phase-3 acceptance scenario: two good rows and one malformed cell."""

    from genmaster.runs.execute import execute_run

    run_root = create_options_run(
        tmp_path,
        cells=[
            '{"temperature":0.7,"vendor_option":{"mode":"fast"}}',
            '{"temperature":0.9,"vendor_option":{"mode":"slow"}}',
            "{not json",
        ],
        recipe_extras={"temperature": 0.2, "service_tier": "flex"},
    )
    connector = FakeConnector(["first", "second"])

    processed = execute_run(run_root, connector)

    assert sorted(processed) == ["0001", "0002", "0003"]
    assert sorted(connector.extra_bodies, key=lambda extras: extras["temperature"]) == [
        {"temperature": 0.7, "service_tier": "flex", "vendor_option": {"mode": "fast"}},
        {"temperature": 0.9, "service_tier": "flex", "vendor_option": {"mode": "slow"}},
    ]
    # Each attempt records exactly the extras its own job sent.
    assert attempt_payload(run_root, "0001")["extra_body"] == {
        "temperature": 0.7,
        "service_tier": "flex",
        "vendor_option": {"mode": "fast"},
    }
    assert attempt_payload(run_root, "0002")["extra_body"] == {
        "temperature": 0.9,
        "service_tier": "flex",
        "vendor_option": {"mode": "slow"},
    }
    assert attempt_payload(run_root, "0001")["provider_options_field"] == OPTIONS_COLUMN
    assert attempt_payload(run_root, "0001")["execution_mode"] == "sync"

    # The malformed row is local, non-retryable, and never reaches the connector.
    assert job_status(run_root, "0001") == "completed"
    assert job_status(run_root, "0002") == "completed"
    assert job_status(run_root, "0003") == "failed_request"
    report = attempt_report(run_root, "0003")
    assert report["stage"] == "request"
    assert report["retryable"] is False
    assert OPTIONS_COLUMN in report["error"]
    assert "not valid JSON" in report["error"]
    from genmaster.runs.storage import RunStorage

    assert RunStorage(run_root).snapshot().attempts[("0003", "attempt_001")].request is None


def test_a_malformed_row_is_non_retryable_and_only_all_scope_runs_it_again(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import execute_run, plan_resume_job_ids, resume_run

    run_root = create_options_run(tmp_path, cells=["{not json"])

    execute_run(run_root, FakeConnector([]))

    assert job_status(run_root, "0001") == "failed_request"
    # Manual resume selects failures independently of automatic-retry eligibility.
    assert plan_resume_job_ids(run_root) == ["0001"]
    assert plan_resume_job_ids(run_root, scope="unfinished") == ["0001"]
    assert plan_resume_job_ids(
        run_root,
        scope="unfinished",
        rerun_resolved=True,

    ) == ["0001"]

    connector = FakeConnector([])
    assert resume_run(
        run_root,
        connector,
        scope="unfinished",
        rerun_resolved=True,

    ) == ["0001"]

    # Rerunning the same invalid frozen row fails again without a provider call.
    assert connector.requests == []
    assert job_status(run_root, "0001") == "failed_request"
    assert [
        attempt_id
        for job_id, attempt_id in RunStorage(run_root).snapshot().attempts
        if job_id == "0001"
    ] == ["attempt_001", "attempt_002"]


def test_resume_sends_the_frozen_merged_options_after_project_edits(tmp_path: Path) -> None:
    """A frozen run reads its own row and its own recipe, so later edits cannot reach it."""

    from genmaster.runs.execute import execute_run, resume_run

    run_root = create_options_run(
        tmp_path, cells=['{"temperature":0.7}'], recipe_extras={"temperature": 0.2}
    )
    project_root = run_root.parent.parent
    first = FakeConnector(["ok"])
    execute_run(run_root, first)
    assert first.extra_bodies == [{"temperature": 0.7}]

    # The operator edits the project CSV and the current recipe afterwards.
    write_csv(
        project_root / "inputs/source.csv",
        headers=["title", OPTIONS_COLUMN],
        rows=[["Row 1", '{"temperature":0.1}']],
    )
    recipe_file = project_root / "recipes/summary/recipe.yaml"
    edited = read_yaml_file(recipe_file)
    edited["generation"]["extra_body"] = {"temperature": 0.5}
    atomic_write_yaml(recipe_file, edited)

    second = FakeConnector(["ok"])
    resume_run(
        run_root,
        second,
        job_ids=["0001"],
        scope="unfinished",
        rerun_resolved=True,

    )

    assert second.extra_bodies == [{"temperature": 0.7}]
    payload = attempt_payload(run_root, "0001", "attempt_002")
    assert payload["extra_body"] == {"temperature": 0.7}
    frozen_job = next(
        job for job in RunStorage(run_root).snapshot().jobs if job.job_id == "0001"
    )
    assert frozen_job.source_row_data[OPTIONS_COLUMN] == '{"temperature":0.7}'


def test_a_forbidden_merged_row_option_is_non_retryable_without_a_provider_call(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import execute_run

    run_root = create_options_run(
        tmp_path, cells=['{"stream":true}'], recipe_extras={"temperature": 0.2}
    )
    connector = FakeConnector([])

    execute_run(run_root, connector)

    report = attempt_report(run_root, "0001")
    assert connector.requests == []
    assert job_status(run_root, "0001") == "failed_request"
    assert report["stage"] == "request"
    assert report["retryable"] is False
    assert "stream" in report["error"]
    assert OPTIONS_COLUMN in report["error"]


def test_a_blank_cell_still_reaches_the_provider_with_the_recipe_defaults(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import execute_run

    run_root = create_options_run(
        tmp_path, cells=[""], recipe_extras={"temperature": 0.2}
    )
    connector = FakeConnector(["ok"])

    execute_run(run_root, connector)

    assert connector.extra_bodies == [{"temperature": 0.2}]
    assert job_status(run_root, "0001") == "completed"


def test_an_old_frozen_config_without_the_field_still_executes(tmp_path: Path) -> None:
    """Missing provider_options_field means disabled: no re-save and no new error."""

    from genmaster.runs.execute import execute_run

    run_root = create_options_run(
        tmp_path,
        cells=['{"temperature":0.7}'],
        recipe_extras={"temperature": 0.2},
        provider_options_field=None,
    )
    connector = FakeConnector(["ok"])

    execute_run(run_root, connector)

    assert connector.extra_bodies == [{"temperature": 0.2}]
    assert "provider_options_field" not in attempt_payload(run_root, "0001")


def test_a_frozen_run_whose_csv_lost_the_options_column_fails_before_dispatch(
    tmp_path: Path,
) -> None:
    """Frozen headers are the authority, never the current project CSV."""

    from genmaster.errors import GenerationConfigError
    from genmaster.runs.execute import execute_run

    run_root = create_options_run(tmp_path, cells=['{"temperature":0.7}'])
    paths = RunPaths.for_root(run_root)
    run_record = read_json_file(paths.manifest_file)
    run_record["source_headers"] = ["title"]
    atomic_write_json(paths.manifest_file, run_record)
    frozen_config = paths.config_file.read_text(encoding="utf-8")
    connector = FakeConnector(["should not run"])

    with pytest.raises(GenerationConfigError, match=OPTIONS_COLUMN) as exc_info:
        execute_run(run_root, connector)

    # The remedy names a new run: the frozen run is never repaired or rewritten in place.
    message = str(exc_info.value)
    assert "cannot be repaired in place" in message
    assert "create a new run" in message
    assert OPTIONS_COLUMN in message
    assert paths.config_file.read_text(encoding="utf-8") == frozen_config
    assert connector.requests == []


def create_multi_recipe_options_run(tmp_path: Path, *, rows: list[list[str]]) -> Path:
    """Two recipes with their own options columns and defaults, selected per row."""

    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    source_csv = write_csv(
        tmp_path / "external/source.csv",
        headers=["title", "recipe", OPTIONS_COLUMN, "detailed_options"],
        rows=rows,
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
            prompt_paths=[write_text(tmp_path / "external/system.txt", "Summarize.")],
            selected_fields=["title"],
            structured_output=False,
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="detailed",
            prompt_mode="customized",
            prompt_paths=[write_text(tmp_path / "external/detailed.txt", "Detail {title}.")],
            selected_fields=["title"],
            structured_output=False,
        ),
    )
    project_file = project_root / "project.yaml"
    payload = read_yaml_file(project_file)
    payload["project"]["recipe_field"] = "recipe"
    payload["project"]["default_recipe"] = "summary"
    atomic_write_yaml(project_file, payload)

    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )
    per_recipe = {
        "summary": ({"temperature": 0.2}, OPTIONS_COLUMN),
        "detailed": ({"temperature": 0.4}, "detailed_options"),
    }
    for name, (extras, field) in per_recipe.items():
        from genmaster.runs.storage import RunStorage

        config_file = RunStorage(run_root).recipe_config_file(name)
        config = read_yaml_file(config_file)
        config["generation"]["api_format"] = "openai-chat"
        config["generation"]["model"] = "example-model"
        config["generation"]["extra_body"] = extras
        config["input"]["provider_options_field"] = field
        atomic_write_yaml(config_file, config)
    return run_root


def test_each_row_uses_its_own_recipes_options_column_and_defaults(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run

    run_root = create_multi_recipe_options_run(
        tmp_path,
        rows=[
            ["Row 1", "", '{"vendor_option":{"mode":"fast"}}', ""],
            ["Row 2", "detailed", "", '{"vendor_option":{"mode":"slow"}}'],
            ["Row 3", "detailed", '{"unused":"yes"}', ""],
        ],
    )
    connector = FakeConnector(["a", "b", "c"])

    execute_run(run_root, connector)

    extras_by_job = {
        job_id: attempt_payload(run_root, job_id)["extra_body"]
        for job_id in ("0001", "0002", "0003")
    }
    assert extras_by_job["0001"] == {"temperature": 0.2, "vendor_option": {"mode": "fast"}}
    assert extras_by_job["0002"] == {"temperature": 0.4, "vendor_option": {"mode": "slow"}}
    # The detailed recipe names detailed_options, so summary's column is not read.
    assert extras_by_job["0003"] == {"temperature": 0.4}
    assert attempt_payload(run_root, "0002")["recipe_name"] == "detailed"
    assert attempt_payload(run_root, "0002")["provider_options_field"] == "detailed_options"
    assert len(connector.requests) == 3


def test_a_mixed_recipe_run_validates_every_frozen_recipe_before_the_first_call(
    tmp_path: Path,
) -> None:
    """One unusable frozen recipe stops the run before any group reaches the provider."""

    from genmaster.errors import GenerationConfigError
    from genmaster.runs.execute import execute_run

    run_root = create_multi_recipe_options_run(
        tmp_path,
        rows=[
            ["Row 1", "", '{"vendor_option":"fast"}', ""],
            ["Row 2", "detailed", "", '{"vendor_option":"slow"}'],
        ],
    )
    # A hand-edit makes the second frozen recipe unusable before any group can call.
    from genmaster.runs.storage import RunStorage

    detailed_config = RunStorage(run_root).recipe_config_file("detailed")
    detailed = read_yaml_file(detailed_config)
    detailed["input"]["provider_options_field"] = "missing_column"
    atomic_write_yaml(detailed_config, detailed)
    connector = FakeConnector(["should not run"])

    with pytest.raises(GenerationConfigError, match="provider_options_field"):
        execute_run(run_root, connector)

    assert connector.requests == []
