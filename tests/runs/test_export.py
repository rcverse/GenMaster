import csv
import json
from pathlib import Path

import pytest
from openpyxl import load_workbook


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


class FakeConnector:
    api_format = "gemini"

    def __init__(self, responses: list[str | Exception]) -> None:
        self._responses = responses

    def generate(self, prepared):
        from genmaster.providers.models import ProviderResponse

        del prepared
        if not self._responses:
            raise RuntimeError("No fake responses left.")
        response = self._responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return ProviderResponse(text=response)


def test_long_text_export_wraps_bounded_columns_without_changing_values(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import write_export

    text = "A long response about learning and feedback. " * 40 + "\nSecond paragraph."
    root = _create_structured_run(tmp_path)
    execute_run(root, FakeConnector([
        json.dumps({"summary": text, "label": "long"}),
        json.dumps({"summary": "Short answer", "label": "short"}),
    ]))
    workbook = load_workbook(write_export(root).path)
    sheet = workbook.active
    assert sheet is not None
    assert sheet["A2"].value == "Alpha"
    assert sheet["B2"].value == text
    assert sheet["B3"].value == "Short answer"
    assert sheet.column_dimensions["B"].width <= 60
    assert 5 <= sheet.column_dimensions["A"].width < 30
    assert all(cell.alignment.wrap_text for row in sheet.iter_rows(min_row=2) for cell in row)
    with write_export(root, format="csv").path.open(newline="") as handle:
        assert list(csv.DictReader(handle))[0]["Summary"] == text
    rows = [
        json.loads(line)
        for line in write_export(root, format="jsonl").path.read_text().splitlines()
    ]
    assert rows[0]["Summary"] == text


def _create_structured_run(
    tmp_path: Path,
    *,
    source_text: str = "title,body\nAlpha,First row\nBeta,Second row\n",
) -> Path:
    from genmaster.project.service import RecipeUpsertRequest, update_project_settings
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        source_text,
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    schema_path = _write_text(
        tmp_path / "external/schema.json",
        (
            '{"type":"object","properties":{"summary":{"type":"string"},'
            '"label":{"type":"string"}},"required":["summary","label"]}'
        ),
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
            selected_fields=["title", "body"],
            structured_output=True,
            schema_path=schema_path,
        ),
    )
    update_project_settings(
        project_root,
        source_columns=["title"],
        generated_columns=["summary"],
        column_order=["title", "summary"],
        display_names={"summary": "Summary"},
    )
    from genmaster.project.paths import ProjectPaths, atomic_write_yaml
    from genmaster.project.service import load_recipe_config

    recipe_config = load_recipe_config(project_root, "summary")
    recipe_config.generation.concurrency = 1
    atomic_write_yaml(
        ProjectPaths.for_root(project_root).recipe_config_file("summary"),
        recipe_config.model_dump(mode="json", by_alias=True),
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


def test_export_uses_project_defaults_then_run_overrides_without_mutating_frozen_config(
    tmp_path: Path,
) -> None:
    from genmaster.project.paths import read_yaml_file
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import write_export
    from genmaster.runs.storage import RunPaths

    run_root = _create_structured_run(tmp_path)
    run_paths = RunPaths.for_root(run_root)

    execute_run(
        run_root,
        FakeConnector(
            [
                '{"summary":"Short alpha","label":"A"}',
                '{"summary":"Short beta","label":"B"}',
            ]
        ),
    )
    export_path = write_export(
        run_root,
        source_columns=["body"],
        generated_columns=["label"],
        column_order=["label", "body"],
        display_names={"label": "Label"},
        save_override=True,
    ).path

    workbook = load_workbook(export_path)
    sheet = workbook.active
    assert sheet is not None

    headers = [sheet.cell(1, column).value for column in range(1, 3)]
    rows_by_body = {
        sheet.cell(row, 2).value: sheet.cell(row, 1).value
        for row in range(2, sheet.max_row + 1)
    }
    frozen_config = read_yaml_file(run_paths.config_file)

    assert headers == ["Label", "body"]
    assert rows_by_body == {"First row": "A", "Second row": "B"}
    assert "export" not in frozen_config
    assert sheet.freeze_panes == "A2"
    assert sheet.auto_filter.ref is not None
    assert sheet["A1"].font.bold is True
    assert sheet["A1"].alignment.horizontal == "center"
    assert sheet["A1"].fill.fgColor.rgb != sheet["B1"].fill.fgColor.rgb


def test_export_requires_allow_partial_for_failed_validation_without_prior_output(
    tmp_path: Path,
) -> None:
    from genmaster.errors import PartialExportRequiredError
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import write_export

    run_root = _create_structured_run(tmp_path)

    execute_run(
        run_root,
        FakeConnector(
            [
                '{"summary":42,"label":"A"}',
                '{"summary":"Short beta","label":"B"}',
            ]
        ),
    )
    with pytest.raises(PartialExportRequiredError) as exc_info:
        write_export(run_root).path

    assert exc_info.value.pending_jobs == 0
    assert exc_info.value.failed_jobs == 1
    assert exc_info.value.skipped_jobs == 0
    assert exc_info.value.required_jobs == 2
    assert exc_info.value.export_ready_jobs == 1
    assert exc_info.value.partial is True
    assert "allow-partial" in str(exc_info.value)

    export_path = write_export(run_root, allow_partial=True).path
    workbook = load_workbook(export_path)
    sheet = workbook.active
    assert sheet is not None

    rows_by_title = {
        title: (summary, status)
        for title, summary, *_, status in sheet.iter_rows(min_row=2, values_only=True)
    }

    assert rows_by_title == {
        "Alpha": (None, "failed_validation"),
        "Beta": ("Short beta", "completed"),
    }


def test_skipped_job_keeps_its_row_without_its_response_and_is_not_required(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run, skip_run_job
    from genmaster.runs.export import load_export_status, write_export

    run_root = _create_structured_run(tmp_path)

    execute_run(
        run_root,
        FakeConnector(
            [
                '{"summary":"Short alpha","label":"A"}',
                '{"summary":"Short beta","label":"B"}',
            ]
        ),
    )
    skip_run_job(run_root, "0002", reason="Not needed")

    export_status = load_export_status(run_root)
    export_path = write_export(run_root).path
    workbook = load_workbook(export_path)
    sheet = workbook.active

    assert export_status["total_jobs"] == 2
    assert export_status["required_jobs"] == 1
    assert export_status["accepted_jobs"] == 1
    assert export_status["export_ready_jobs"] == 1
    assert export_status["partial"] is False
    assert sheet is not None
    rows_by_title = {
        title: (summary, status)
        for title, summary, *_, status in sheet.iter_rows(min_row=2, values_only=True)
    }
    assert rows_by_title == {"Alpha": ("Short alpha", "completed"), "Beta": (None, "skipped")}


def test_export_requires_partial_confirmation_when_jobs_failed_or_pending(
    tmp_path: Path,
) -> None:
    from genmaster.errors import PartialExportRequiredError, ProviderPermanentError
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import write_export

    run_root = _create_structured_run(tmp_path)

    execute_run(run_root, FakeConnector([ProviderPermanentError("boom")]), job_ids=["0001"])

    with pytest.raises(PartialExportRequiredError) as exc_info:
        write_export(run_root).path

    assert exc_info.value.pending_jobs == 1
    assert exc_info.value.failed_jobs == 1
    assert not hasattr(exc_info.value, "dispatch_unknown_jobs")
    assert exc_info.value.skipped_jobs == 0
    assert exc_info.value.required_jobs == 2
    assert exc_info.value.export_ready_jobs == 0
    assert exc_info.value.partial is True


def test_export_partial_confirmation_counts_dispatch_unknown_jobs(
    tmp_path: Path,
) -> None:
    # A dispatch-unknown job is neither pending nor an ordinary failure, but it
    # blocks a full export all the same — the count names it explicitly.
    from genmaster.errors import PartialExportRequiredError, ProviderAmbiguousError
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import load_export_status, write_export

    run_root = _create_structured_run(tmp_path)

    execute_run(
        run_root,
        FakeConnector([ProviderAmbiguousError("maybe dispatched")]),
        job_ids=["0001"],
    )

    status = load_export_status(run_root)
    assert status["failed_jobs"] == 1
    assert "dispatch_unknown_jobs" not in status

    with pytest.raises(PartialExportRequiredError) as exc_info:
        write_export(run_root).path

    assert not hasattr(exc_info.value, "dispatch_unknown_jobs")
    assert exc_info.value.failed_jobs == 1
    assert "failed=1" in str(exc_info.value)


def test_export_rejects_unknown_source_columns(tmp_path: Path) -> None:
    from genmaster.runs.export import write_export

    run_root = _create_structured_run(tmp_path)

    with pytest.raises(ValueError, match="Unknown source columns"):
        write_export(run_root, source_columns=["missing"]).path


def test_export_rejects_unknown_generated_columns(tmp_path: Path) -> None:
    from genmaster.runs.export import write_export

    run_root = _create_structured_run(tmp_path)

    with pytest.raises(ValueError, match="Unknown generated columns"):
        write_export(run_root, generated_columns=["missing"]).path


def test_export_rejects_column_order_entries_outside_selected_columns(tmp_path: Path) -> None:
    from genmaster.runs.export import write_export

    run_root = _create_structured_run(tmp_path)

    with pytest.raises(ValueError, match="Unknown column_order entries"):
        write_export(
            run_root,
            source_columns=["title"],
            generated_columns=["summary"],
            column_order=["title", "missing"],
        ).path


def test_export_rejects_frozen_run_drift_before_writing_workbook(tmp_path: Path) -> None:
    from genmaster.errors import ExecutionFingerprintMismatchError
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import write_export
    from genmaster.runs.storage import RunPaths

    run_root = _create_structured_run(tmp_path)
    execute_run(
        run_root,
        FakeConnector([
            '{"summary":"Short alpha","label":"A"}',
            '{"summary":"Short beta","label":"B"}',
        ]),
    )
    paths = RunPaths.for_root(run_root)
    (paths.prompts_dir / "system_prompt.txt").write_text("drifted", encoding="utf-8")

    with pytest.raises(ExecutionFingerprintMismatchError, match="Run assets changed"):
        write_export(run_root).path


def test_export_forces_untrusted_strings_to_text_and_serializes_structured_values(
    tmp_path: Path,
) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import write_export
    from tests.runs.storage_support import event_records, replace_event_records

    run_root = _create_structured_run(
        tmp_path,
        source_text="title,body\n=1+1,First row\n",
    )
    execute_run(run_root, FakeConnector(['{"summary":"=SUM(A1:A2)","label":"@user"}']))
    records = event_records(run_root)
    terminal = next(
        record
        for record in records
        if record["event"] == "finished"
        and record["job_id"] == "0001"
        and record["attempt_id"] == "attempt_001"
    )
    terminal["data"]["parsed_output"] = {
        "summary": {"b": 2, "a": [1, 2]},
        "label": ["x", "y"],
    }
    replace_event_records(run_root, records)

    export_path = write_export(
        run_root,
        source_columns=["title"],
        generated_columns=["summary", "label"],
        column_order=["title", "summary", "label"],
    ).path
    sheet = load_workbook(export_path).active
    assert sheet is not None
    assert sheet["A2"].value == "=1+1"
    assert sheet["A2"].data_type == "s"
    assert sheet["B2"].value == '{"a":[1,2],"b":2}'
    assert sheet["B2"].data_type == "s"
    assert sheet["C2"].value == '["x","y"]'
    assert sheet["C2"].data_type == "s"


def test_export_default_name_does_not_overwrite_same_second_artifact(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import write_export

    run_root = _create_structured_run(tmp_path)
    execute_run(
        run_root,
        FakeConnector(['{"summary":"A","label":"A"}', '{"summary":"B","label":"B"}']),
    )

    first = write_export(run_root).path
    second = write_export(run_root).path

    assert first != second
    assert first.exists()
    assert second.exists()


def test_export_atomic_failure_preserves_existing_output_and_temp_cleanup(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.runs import export as export_module
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import write_export

    run_root = _create_structured_run(tmp_path)
    execute_run(
        run_root,
        FakeConnector(['{"summary":"A","label":"A"}', '{"summary":"B","label":"B"}']),
    )
    existing = run_root / "exports" / "existing.xlsx"
    existing.parent.mkdir(parents=True, exist_ok=True)
    existing.write_bytes(b"existing workbook")

    def fail_save(self, path):
        del self, path
        raise OSError("simulated workbook failure")

    monkeypatch.setattr(export_module.Workbook, "save", fail_save)
    with pytest.raises(OSError, match="simulated workbook failure"):
        write_export(run_root, output_path=existing).path

    assert existing.read_bytes() == b"existing workbook"
    assert list(existing.parent.glob(f".{existing.name}.*.tmp")) == []


# --- Per-job recipes: export across recipes -------------------------------------


def _create_mixed_recipe_run(tmp_path: Path) -> Path:
    """A run whose rows split between a structured recipe and a plain-text one."""

    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,recipe\nAlpha,\nBeta,detailed\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    detailed_prompt = _write_text(tmp_path / "external/detailed.txt", "Detail {title}.")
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
            recipe_name="detailed",
            prompt_mode="customized",
            prompt_paths=[detailed_prompt],
            selected_fields=["title"],
            structured_output=False,
        ),
    )
    project_file = project_root / "project.yaml"
    payload = read_yaml_file(project_file)
    payload["project"]["recipe_field"] = "recipe"
    payload["project"]["default_recipe"] = "summary"
    atomic_write_yaml(project_file, payload)
    return create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-143000",
            sample_set_name=None,
        )
    )


def test_mixed_recipe_run_exports_one_sheet_with_a_union_header(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import list_available_generated_columns, write_export

    run_root = _create_mixed_recipe_run(tmp_path)
    connectors = {
        "summary": FakeConnector(['{"summary": "Alpha summary"}']),
        "detailed": FakeConnector(["Beta details"]),
    }
    execute_run(run_root, lambda recipe_name: connectors[recipe_name])

    assert list_available_generated_columns(run_root) == ["summary", "response_text"]

    export_path = write_export(run_root).path
    sheet = load_workbook(export_path).active
    assert sheet is not None

    headers = [sheet.cell(1, column).value for column in range(1, 5)]
    assert headers == ["title", "recipe", "summary", "response_text"]
    rows = {
        sheet.cell(row, 1).value: [
            sheet.cell(row, column).value or "" for column in range(2, 5)
        ]
        for row in range(2, sheet.max_row + 1)
    }
    # Each row fills only the columns its own recipe produces; the rest stay blank.
    assert rows["Alpha"] == ["", "Alpha summary", ""]
    assert rows["Beta"] == ["detailed", "", "Beta details"]


def _clear_export_defaults(run_root: Path) -> None:
    from genmaster.project.service import update_project_settings

    update_project_settings(
        run_root.parents[1],
        source_columns=[],
        generated_columns=[],
        column_order=[],
        display_names={},
    )


def test_collision_remedy_covers_only_unstructured_source_column(tmp_path: Path) -> None:
    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import write_export
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests._projects import create_project_with_recipe

    source = _write_text(tmp_path / "source.csv", "response_text\nInput\n")
    prompt = _write_text(tmp_path / "prompt.txt", "Return text.")
    project = tmp_path / "demo-project"
    create_project_with_recipe(
        project_root=project,
        project_name="demo-project",
        source_csv=source,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["response_text"],
            structured_output=False,
        ),
    )
    root = create_run(RunCreateRequest(project, "summary", "production", "plain", None))
    _clear_export_defaults(root)
    execute_run(root, FakeConnector(["answer"]))
    for format in ("xlsx", "csv", "jsonl"):
        with pytest.raises(ValueError, match="rename the source CSV header"):
            write_export(root, source_columns=["response_text"], format=format).path
    assert not (root / "exports").exists()


@pytest.mark.parametrize("export_format", ["xlsx", "csv", "jsonl"])
def test_export_refuses_a_source_column_named_like_a_generated_column(
    tmp_path: Path, export_format: str
) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import write_export

    run_root = _create_structured_run(
        tmp_path, source_text="title,body,label\nAlpha,First row,\nBeta,Second row,\n"
    )
    _clear_export_defaults(run_root)
    execute_run(
        run_root,
        FakeConnector([
            '{"summary":"Short alpha","label":"A"}',
            '{"summary":"Short beta","label":"B"}',
        ]),
    )

    with pytest.raises(ValueError) as exc_info:
        write_export(run_root, format=export_format).path

    message = str(exc_info.value)
    assert "'label'" in message
    assert "--source-column" in message and "--generated-column" in message
    assert not (run_root / "exports").exists()


def test_export_collision_remedy_keeps_the_generated_value(tmp_path: Path) -> None:
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import write_export

    run_root = _create_structured_run(
        tmp_path, source_text="title,body,label\nAlpha,First row,\nBeta,Second row,\n"
    )
    _clear_export_defaults(run_root)
    execute_run(
        run_root,
        FakeConnector([
            '{"summary":"Short alpha","label":"A"}',
            '{"summary":"Short beta","label":"B"}',
        ]),
    )

    export_path = write_export(
        run_root, source_columns=["title", "body"], format="jsonl"
    ).path

    rows = [line for line in export_path.read_text().splitlines() if line]
    assert '"label": "A"' in rows[0] and '"label": "B"' in rows[1]


def test_export_refuses_a_source_column_named_response_text(tmp_path: Path) -> None:
    from genmaster.project.paths import ProjectPaths, atomic_write_yaml
    from genmaster.project.service import load_recipe_config
    from genmaster.runs.execute import execute_run
    from genmaster.runs.export import write_export
    from genmaster.runs.service import RunCreateRequest, create_run

    structured_root = _create_structured_run(
        tmp_path, source_text="title,body,response_text\nAlpha,First row,\n"
    )
    project_root = structured_root.parents[1]
    config = load_recipe_config(project_root, "summary")
    config.schema_config.structured_output = False
    config.schema_config.schema_file = None
    atomic_write_yaml(
        ProjectPaths.for_root(project_root).recipe_config_file("summary"),
        config.model_dump(mode="json", by_alias=True),
    )
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260319-150000",
            sample_set_name=None,
        )
    )
    _clear_export_defaults(run_root)
    execute_run(run_root, FakeConnector(["Plain answer"]))

    with pytest.raises(ValueError, match="'response_text'"):
        write_export(run_root, format="csv").path
