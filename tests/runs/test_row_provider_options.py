"""Per-row provider options: JSON cells, merging and validation at the request seam."""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from genmaster.project.models import RecipeConfig
from genmaster.project.paths import (
    atomic_write_yaml,
    read_yaml_file,
)
from genmaster.runs.requests import build_provider_request, load_run_request_context
from genmaster.runs.state import load_job_manifest
from genmaster.runs.storage import RunPaths, RunStorage

OPTIONS_COLUMN = "request_options"


def write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def write_csv(path: Path, *, headers: list[str], rows: list[list[str]]) -> Path:
    """A real CSV writer, so a JSON cell is quoted the way an operator's file would be."""

    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(headers)
        writer.writerows(rows)
    return path


def create_options_run(
    tmp_path: Path,
    *,
    cells: list[str],
    recipe_extras: dict | None = None,
    provider_options_field: str | None = OPTIONS_COLUMN,
    api_format: str = "openai-chat",
) -> Path:
    """Create a run whose frozen CSV has an options column and whose config names it.

    The frozen ``config.yaml`` is edited directly because the feature is YAML-only in
    this phase, and because a frozen run is the artifact under test.
    """

    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    source_csv = write_csv(
        tmp_path / "external/source.csv",
        headers=["title", OPTIONS_COLUMN],
        rows=[[f"Row {index}", cell] for index, cell in enumerate(cells, start=1)],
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
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )
    paths = RunPaths.for_root(run_root)
    config = read_yaml_file(paths.config_file)
    config["generation"]["api_format"] = api_format
    config["generation"]["model"] = "example-model"
    config["generation"]["extra_body"] = recipe_extras or {}
    if provider_options_field is not None:
        config["input"]["provider_options_field"] = provider_options_field
    atomic_write_yaml(paths.config_file, config)
    return run_root


def attempt_payload(run_root: Path, job_id: str, attempt_id: str = "attempt_001") -> dict:
    evidence = RunStorage(run_root).snapshot().attempts[(job_id, attempt_id)]
    assert evidence.request is not None
    return evidence.request


def attempt_report(run_root: Path, job_id: str, attempt_id: str = "attempt_001") -> dict:
    return RunStorage(run_root).snapshot().attempts[(job_id, attempt_id)].projected_report()


def job_status(run_root: Path, job_id: str) -> str:
    return next(
        job.status for job in RunStorage(run_root).snapshot().jobs if job.job_id == job_id
    )


def _request_for(run_root: Path, job_id: str):
    paths = RunPaths.for_root(run_root)
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))
    return (
        build_provider_request(
            paths=paths,
            config=config,
            manifest=load_job_manifest(paths, job_id),
            context=load_run_request_context(paths, config),
            schema=None,
        ),
        config,
    )


def test_a_row_cell_overrides_recipe_extras_at_the_top_level_only(tmp_path: Path) -> None:
    run_root = create_options_run(
        tmp_path,
        cells=['{"temperature":0.7,"vendor_option":{"mode":"fast"}}'],
        recipe_extras={
            "temperature": 0.2,
            "vendor_option": {"mode": "balanced", "detail": "normal"},
        },
    )

    request, config = _request_for(run_root, "0001")

    assert request.extra_body == {"temperature": 0.7, "vendor_option": {"mode": "fast"}}
    # Top-level replacement, never a recursive merge, and never a mutated default.
    assert config.generation.extra_body == {
        "temperature": 0.2,
        "vendor_option": {"mode": "balanced", "detail": "normal"},
    }


def test_a_gemini_row_replaces_generation_config_at_the_top_level(tmp_path: Path) -> None:
    """The existing row rule applies before Gemini composes curated children."""

    from genmaster.providers.registry import prepare_request

    run_root = create_options_run(
        tmp_path,
        cells=[
            '{"generation_config":{"stop_sequences":["ROW"]},'
            '"service_tier":"priority"}'
        ],
        recipe_extras={
            "generation_config": {"temperature": 0.2, "stop_sequences": ["RECIPE"]},
            "service_tier": "flex",
            "vendor_option": {"mode": "kept"},
        },
        api_format="gemini",
    )
    _set_frozen_thinking(run_root, "low")

    request, config = _request_for(run_root, "0001")
    prepared = prepare_request(request, config.generation)

    assert request.extra_body == {
        "generation_config": {"stop_sequences": ["ROW"]},
        "service_tier": "priority",
        "vendor_option": {"mode": "kept"},
    }
    assert config.generation.extra_body == {
        "generation_config": {"temperature": 0.2, "stop_sequences": ["RECIPE"]},
        "service_tier": "flex",
        "vendor_option": {"mode": "kept"},
    }
    assert prepared.parameters == {
        "service_tier": "priority",
        "extra_body": {
            "generation_config": {
                "stop_sequences": ["ROW"],
                "thinking_level": "low",
            },
            "vendor_option": {"mode": "kept"},
        },
    }


def test_recipe_extras_survive_keys_the_row_does_not_name(tmp_path: Path) -> None:
    run_root = create_options_run(
        tmp_path,
        cells=['{"temperature":0.7}'],
        recipe_extras={"temperature": 0.2, "service_tier": "flex"},
    )

    request, _config = _request_for(run_root, "0001")

    assert request.extra_body == {"temperature": 0.7, "service_tier": "flex"}


@pytest.mark.parametrize("cell", ["", "   ", "\t"])
def test_a_blank_cell_means_no_override(tmp_path: Path, cell: str) -> None:
    run_root = create_options_run(
        tmp_path, cells=[cell], recipe_extras={"temperature": 0.2}
    )

    request, _config = _request_for(run_root, "0001")

    assert request.extra_body == {"temperature": 0.2}


def test_a_json_null_stays_a_literal_value(tmp_path: Path) -> None:
    run_root = create_options_run(
        tmp_path,
        cells=['{"reasoning_effort":null}'],
        recipe_extras={"temperature": 0.2},
    )

    request, _config = _request_for(run_root, "0001")

    assert request.extra_body == {"temperature": 0.2, "reasoning_effort": None}


def test_two_rows_produce_two_isolated_extras_dictionaries(tmp_path: Path) -> None:
    run_root = create_options_run(
        tmp_path,
        cells=['{"vendor_option":{"mode":"fast"}}', '{"vendor_option":{"mode":"slow"}}'],
        recipe_extras={"vendor_option": {"mode": "balanced"}},
    )

    first, config = _request_for(run_root, "0001")
    second, _config = _request_for(run_root, "0002")

    assert first.extra_body == {"vendor_option": {"mode": "fast"}}
    assert second.extra_body == {"vendor_option": {"mode": "slow"}}
    assert first.extra_body is not second.extra_body
    assert config.generation.extra_body == {"vendor_option": {"mode": "balanced"}}


def test_a_row_may_name_an_unknown_extra_without_model_specific_validation(
    tmp_path: Path,
) -> None:
    run_root = create_options_run(
        tmp_path,
        cells=['{"vendor_secret_option":"fast"}'],
        recipe_extras={"temperature": 0.2},
    )

    request, _config = _request_for(run_root, "0001")

    assert request.extra_body == {"temperature": 0.2, "vendor_secret_option": "fast"}


@pytest.mark.parametrize(
    ("cell", "match"),
    [
        ("{not json", "not valid JSON"),
        ('["one","two"]', "holds a JSON array"),
        ("42", "holds a JSON number"),
        ('"just-a-string"', "holds a JSON string"),
        ("true", "holds a JSON boolean"),
        ("null", "holds a JSON null"),
        ("NaN", "non-finite"),
        ("Infinity", "non-finite"),
        ('{"temperature":Infinity}', "non-finite"),
        ('{"temperature":-Infinity}', "non-finite"),
        # Ordinary literals that overflow float64 never reach parse_constant.
        ("1e999", "non-finite"),
        ("-1e999", "non-finite"),
        ('{"temperature":1e999}', "non-finite"),
        ('{"vendor_option":[1e-999,2e999]}', "non-finite"),
        ('{"a":{"b":[{"c":1e999}]}}', "non-finite"),
    ],
)
def test_a_cell_that_is_not_a_finite_json_object_fails_the_row(
    tmp_path: Path, cell: str, match: str
) -> None:
    from genmaster.errors import RowOptionsError

    run_root = create_options_run(tmp_path, cells=[cell])

    with pytest.raises(RowOptionsError, match=match) as exc_info:
        _request_for(run_root, "0001")

    # The error names the column and the reason.
    assert OPTIONS_COLUMN in str(exc_info.value)


def test_a_row_options_error_never_echoes_the_cell_contents(tmp_path: Path) -> None:
    from genmaster.errors import RowOptionsError

    secret = "do-not-echo-this-value"
    run_root = create_options_run(tmp_path, cells=[f'["{secret}"]'])

    with pytest.raises(RowOptionsError) as exc_info:
        _request_for(run_root, "0001")

    assert secret not in str(exc_info.value)


def test_nested_non_finite_numbers_are_rejected_wherever_they_sit(tmp_path: Path) -> None:
    """Python's parser turns an overflowing literal into inf without calling
    parse_constant, so every parsed value has to be checked, not just the top level."""

    from genmaster.errors import RowOptionsError

    nested_in_object = create_options_run(
        tmp_path / "object", cells=['{"x":1e999}']
    )
    nested_in_array = create_options_run(
        tmp_path / "array", cells=['{"x":{"y":[0.5,2e999]}}']
    )

    with pytest.raises(RowOptionsError, match="non-finite") as object_error:
        _request_for(nested_in_object, "0001")
    with pytest.raises(RowOptionsError, match="non-finite") as array_error:
        _request_for(nested_in_array, "0001")

    assert OPTIONS_COLUMN in str(object_error.value)
    assert OPTIONS_COLUMN in str(array_error.value)


def test_a_finite_underflowing_number_is_accepted_as_zero(tmp_path: Path) -> None:
    """Underflow is a finite value, so it stays the endpoint's business."""

    run_root = create_options_run(tmp_path, cells=['{"x":1e-999}'])

    request, _config = _request_for(run_root, "0001")

    assert request.extra_body == {"x": 0.0}


def test_a_row_missing_the_configured_cell_is_an_explicit_error(tmp_path: Path) -> None:
    """An internally inconsistent row is not the same thing as a blank cell."""

    from genmaster.errors import RowOptionsError

    run_root = create_options_run(tmp_path, cells=['{"temperature":0.7}'])
    from tests.runs.storage_support import job, replace_frozen_job

    source_row_data = dict(job(run_root, "0001").source_row_data)
    source_row_data.pop(OPTIONS_COLUMN)
    replace_frozen_job(run_root, "0001", source_row_data=source_row_data)

    with pytest.raises(RowOptionsError, match=OPTIONS_COLUMN) as exc_info:
        _request_for(run_root, "0001")

    assert "frozen" in str(exc_info.value)


def test_a_forbidden_merged_row_option_fails_the_row(tmp_path: Path) -> None:
    from genmaster.errors import RowOptionsError

    run_root = create_options_run(
        tmp_path, cells=['{"stream":true}'], recipe_extras={"temperature": 0.2}
    )

    with pytest.raises(RowOptionsError, match="stream") as exc_info:
        _request_for(run_root, "0001")

    message = str(exc_info.value)
    assert OPTIONS_COLUMN in message
    assert "generation.extra_body" in message


def test_a_forbidden_recipe_default_extras_key_fails_the_row_too(tmp_path: Path) -> None:
    """A row override cannot hide an invalid default: the merged extras are validated."""

    from genmaster.errors import RowOptionsError

    run_root = create_options_run(
        tmp_path, cells=['{"temperature":0.7}'], recipe_extras={"stream": True}
    )

    with pytest.raises(RowOptionsError, match="stream"):
        _request_for(run_root, "0001")


def test_no_configured_field_keeps_a_fresh_copy_of_the_recipe_extras(tmp_path: Path) -> None:
    run_root = create_options_run(
        tmp_path,
        cells=['{"temperature":0.7}', '{"temperature":0.9}'],
        recipe_extras={"temperature": 0.2},
        provider_options_field=None,
    )

    first, config = _request_for(run_root, "0001")
    second, _config = _request_for(run_root, "0002")

    assert first.extra_body == {"temperature": 0.2}
    assert second.extra_body == {"temperature": 0.2}
    assert first.extra_body is not second.extra_body
    first.extra_body["temperature"] = 0.9
    assert config.generation.extra_body == {"temperature": 0.2}


def test_an_unconfigured_recipe_ignores_a_column_that_happens_to_hold_json(
    tmp_path: Path,
) -> None:
    run_root = create_options_run(
        tmp_path,
        cells=["{not json"],
        recipe_extras={"temperature": 0.2},
        provider_options_field=None,
    )

    request, _config = _request_for(run_root, "0001")

    assert request.extra_body == {"temperature": 0.2}


def test_row_options_errors_are_not_swallowed_by_the_retryable_row_data_branch() -> None:
    """The dedicated executor catch clause depends on this not being a ValueError."""

    from genmaster.errors import GenMasterError, RowOptionsError

    assert issubclass(RowOptionsError, GenMasterError)
    assert not issubclass(RowOptionsError, ValueError)
    assert not issubclass(RowOptionsError, OSError)


def _set_frozen_thinking(run_root: Path, level: str) -> None:
    paths = RunPaths.for_root(run_root)
    config = read_yaml_file(paths.config_file)
    config["generation"]["thinking_level"] = level
    atomic_write_yaml(paths.config_file, config)


def test_a_row_effort_overrides_when_the_curated_thinking_is_unset(tmp_path: Path) -> None:
    """Contract v2: the merged row extras carry the effort decision when the recipe
    does not, and preparation wires it as reasoning_effort."""

    from genmaster.providers.registry import prepare_request

    run_root = create_options_run(tmp_path, cells=['{"reasoning_effort":"none"}'])

    request, config = _request_for(run_root, "0001")

    assert request.extra_body == {"reasoning_effort": "none"}
    prepared = prepare_request(request, config.generation)
    assert prepared.parameters == {"reasoning_effort": "none"}


def test_a_row_effort_is_refused_when_the_curated_thinking_is_set(tmp_path: Path) -> None:
    """One owner per decision: even an equal extras effort is refused, row-locally."""

    from genmaster.errors import RowOptionsError

    run_root = create_options_run(tmp_path, cells=['{"reasoning_effort":"low"}'])
    _set_frozen_thinking(run_root, "low")

    with pytest.raises(RowOptionsError) as exc_info:
        _request_for(run_root, "0001")

    message = str(exc_info.value)
    assert OPTIONS_COLUMN in message
    assert "reasoning_effort" in message
    assert "thinking_level" in message


def test_a_row_container_shape_error_fails_the_row(tmp_path: Path) -> None:
    """A scalar where GenMaster composes children is a shape error, never a silent
    replace — and the message names the field, not the cell contents."""

    from genmaster.errors import RowOptionsError

    run_root = create_options_run(
        tmp_path, cells=['{"response_format":"json_object"}'], api_format="openai-chat"
    )

    with pytest.raises(RowOptionsError) as exc_info:
        _request_for(run_root, "0001")

    message = str(exc_info.value)
    assert OPTIONS_COLUMN in message
    assert "response_format" in message
    assert "object" in message
