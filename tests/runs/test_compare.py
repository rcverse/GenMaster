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


def test_long_text_comparison_wraps_every_sheet_and_preserves_values(tmp_path: Path) -> None:
    from genmaster.runs.compare import compare_sample_runs
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run

    text = "A long response about learning and feedback. " * 40 + "\nSecond paragraph."
    project = _create_project(tmp_path, source_text="title,body\nAlpha,One\nBeta,Two\n")
    roots = []
    for recipe in ("summary-a", "summary-b"):
        root = create_run(RunCreateRequest(project, recipe, "sample", recipe, "smoke-2"))
        execute_run(root, FakeConnector([text, "Short answer"]))
        roots.append(root)
    workbook = load_workbook(compare_sample_runs(roots).path.parent / "comparison.xlsx")
    assert len(workbook.worksheets) == 3
    for sheet in workbook.worksheets:
        body = [cell for row in sheet.iter_rows(min_row=2) for cell in row]
        assert text in [cell.value for cell in body]
        assert all(cell.alignment.wrap_text for cell in body)
        assert all(dimension.width <= 60 for dimension in sheet.column_dimensions.values())
        assert 5 <= sheet.column_dimensions["A"].width < 30


@pytest.mark.parametrize(
    ("recipes", "sheets"),
    [
        (
            ["screening-of-titles-and-abstracts-v1", "screening-of-titles-and-abstracts-v2"],
            ["Comparison", "screening-of-titles-and-abstrac", "screening-of-titles-and-abstra1"],
        ),
        (["comparison", "summary-a"], ["Comparison", "comparison1", "summary-a"]),
        (["comparison1", "comparison"], ["Comparison", "comparison1", "comparison2"]),
        # Excel refuses \\ / ? * : [ ], an apostrophe at either end, and the name History.
        (["review?draft", "review-draft"], ["Comparison", "review-draft", "review-draft1"]),
        (["'quoted'", "history"], ["Comparison", "quoted", "history1"]),
    ],
)
def test_every_comparison_sheet_has_a_unique_name_that_excel_accepts(
    tmp_path: Path, recipes: list[str], sheets: list[str]
) -> None:
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from genmaster.runs.compare import compare_sample_runs
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run

    project = tmp_path / "demo-project"
    _create_project(tmp_path)
    roots = []
    for number, recipe in enumerate(recipes):
        create_or_update_recipe(
            project,
            RecipeUpsertRequest(
                api_key_env="GEMINI_API_KEY",
                recipe_name=recipe,
                prompt_mode="default",
                prompt_paths=[tmp_path / "external/system.txt"],
                selected_fields=["title"],
                structured_output=False,
                schema_path=None,
            ),
        )
        root = create_run(RunCreateRequest(project, recipe, "sample", f"run-{number}", "smoke-2"))
        execute_run(root, FakeConnector([f"{number}-1", f"{number}-2"]))
        roots.append(root)

    workbook = load_workbook(compare_sample_runs(roots).path)

    assert workbook.sheetnames == sheets
    assert max(map(len, workbook.sheetnames)) <= 31
    # Each sheet still holds its own recipe's responses.
    for number, sheet in enumerate(workbook.worksheets[1:]):
        responses = {str(sheet.cell(row, sheet.max_column).value) for row in (2, 3)}
        assert responses == {f"{number}-1", f"{number}-2"}


def _create_project(
    tmp_path: Path,
    *,
    row_count: int = 2,
    structured_output: bool = False,
    source_text: str = "title,body\nAlpha,First row\nBeta,Second row\nGamma,Third row\n",
) -> Path:
    from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        source_text,
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    schema_path = None
    if structured_output:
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
            recipe_name="summary-a",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            retry_count=0,
            structured_output=structured_output,
            schema_path=schema_path,
        ),
    )
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary-b",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title", "body"],
            retry_count=0,
            structured_output=structured_output,
            schema_path=schema_path,
        ),
    )
    create_sample_set(
        SampleSetCreateRequest(
            project_root=project_root,
            sample_set_name="smoke-2",
            row_count=row_count,
            seed=42,
        )
    )
    return project_root


def test_compare_sample_runs_creates_workbook_and_manifest(tmp_path: Path) -> None:
    from genmaster.runs.compare import compare_sample_runs
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(tmp_path)
    run_a = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-a",
            run_type="sample",
            run_name="summary-a-sample-20260319-143000",
            sample_set_name="smoke-2",
        )
    )
    run_b = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-b",
            run_type="sample",
            run_name="summary-b-sample-20260319-143100",
            sample_set_name="smoke-2",
        )
    )
    execute_run(run_a, FakeConnector(["A1", "A2"]))
    execute_run(run_b, FakeConnector(["B1", "B2"]))

    compare_root = compare_sample_runs([run_a, run_b]).path.parent
    workbook = load_workbook(compare_root / "comparison.xlsx")

    assert (compare_root / "compare_manifest.json").exists()
    assert workbook.sheetnames[0] == "Comparison"
    comparison = workbook["Comparison"]
    headers = [comparison.cell(1, column).value for column in range(1, comparison.max_column + 1)]
    assert headers == [
        "source:title",
        "source:body",
        "summary-a:response_text",
        "summary-b:response_text",
    ]
    assert {str(comparison.cell(2, 3).value), str(comparison.cell(3, 3).value)} == {
        "A1",
        "A2",
    }
    assert {str(comparison.cell(2, 4).value), str(comparison.cell(3, 4).value)} == {
        "B1",
        "B2",
    }

    second_compare_root = compare_sample_runs([run_a, run_b]).path.parent
    assert second_compare_root != compare_root
    assert second_compare_root.exists()


def test_compare_forces_untrusted_strings_to_text_and_serializes_structured_values(
    tmp_path: Path,
) -> None:
    from genmaster.runs.compare import compare_sample_runs
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(
        tmp_path,
        structured_output=True,
        source_text="title,body\n=1+1,First row\nBeta,Second row\n",
    )
    run_a = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-a",
            run_type="sample",
            run_name="summary-a-sample-20260319-143000",
            sample_set_name="smoke-2",
        )
    )
    run_b = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-b",
            run_type="sample",
            run_name="summary-b-sample-20260319-143100",
            sample_set_name="smoke-2",
        )
    )
    execute_run(run_a, FakeConnector(['{"summary":"=A1"}', '{"summary":"ok"}']))
    execute_run(run_b, FakeConnector(['{"summary":"ok"}', '{"summary":"ok"}']))
    from tests.runs.storage_support import event_records, replace_event_records

    records = event_records(run_a)
    terminal = next(
        record
        for record in records
        if record["event"] == "finished"
        and record["job_id"] == "0001"
        and record["attempt_id"] == "attempt_001"
    )
    terminal["data"]["parsed_output"] = {"summary": {"z": 1, "a": ["x", "y"]}}
    replace_event_records(run_a, records)

    compare_root = compare_sample_runs([run_a, run_b]).path.parent
    comparison = load_workbook(compare_root / "comparison.xlsx")["Comparison"]
    assert comparison["A2"].value == "=1+1"
    assert comparison["A2"].data_type == "s"
    assert comparison["C2"].value == '{"a":["x","y"],"z":1}'
    assert comparison["C2"].data_type == "s"


def test_compare_sample_runs_rejects_single_sample_run(tmp_path: Path) -> None:
    import pytest

    from genmaster.runs.compare import compare_sample_runs
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(tmp_path)
    run_a = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-a",
            run_type="sample",
            run_name="summary-a-sample-20260319-143000",
            sample_set_name="smoke-2",
        )
    )
    execute_run(run_a, FakeConnector(["A1", "A2"]))

    with pytest.raises(ValueError, match="at least two sample runs"):
        compare_sample_runs([run_a]).path.parent


def test_compare_rejects_frozen_run_drift_before_writing_artifact(tmp_path: Path) -> None:
    import pytest

    from genmaster.errors import ExecutionFingerprintMismatchError
    from genmaster.runs.compare import compare_sample_runs
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run
    from genmaster.runs.storage import RunPaths

    project_root = _create_project(tmp_path)
    run_a = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-a",
            run_type="sample",
            run_name="summary-a-sample-20260319-143000",
            sample_set_name="smoke-2",
        )
    )
    run_b = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-b",
            run_type="sample",
            run_name="summary-b-sample-20260319-143100",
            sample_set_name="smoke-2",
        )
    )
    execute_run(run_a, FakeConnector(["A1", "A2"]))
    execute_run(run_b, FakeConnector(["B1", "B2"]))
    (RunPaths.for_root(run_b).prompts_dir / "system_prompt.txt").write_text(
        "drifted", encoding="utf-8"
    )

    with pytest.raises(ExecutionFingerprintMismatchError, match="Run assets changed"):
        compare_sample_runs([run_a, run_b]).path.parent


def test_compare_sample_runs_rejects_incompatible_inputs(tmp_path: Path) -> None:
    import pytest

    from genmaster.runs.compare import compare_sample_runs
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(tmp_path)
    sample_run = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-a",
            run_type="sample",
            run_name="summary-a-sample-20260319-143000",
            sample_set_name="smoke-2",
        )
    )
    production_run = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-b",
            run_type="production",
            run_name="summary-b-production-20260319-143100",
            sample_set_name=None,
        )
    )

    with pytest.raises(ValueError, match="sample"):
        compare_sample_runs([sample_run, production_run]).path.parent


def test_compare_sample_runs_rejects_reordered_job_manifest(tmp_path: Path) -> None:
    import pytest

    from genmaster.runs.compare import compare_sample_runs
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests.runs.storage_support import replace_frozen_jobs

    project_root = _create_project(tmp_path)
    run_a = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-a",
            run_type="sample",
            run_name="summary-a-sample-20260319-143000",
            sample_set_name="smoke-2",
        )
    )
    run_b = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-b",
            run_type="sample",
            run_name="summary-b-sample-20260319-143100",
            sample_set_name="smoke-2",
        )
    )
    execute_run(run_a, FakeConnector(["A1", "A2"]))
    execute_run(run_b, FakeConnector(["B1", "B2"]))

    from genmaster.runs.storage import RunStorage

    store = RunStorage(run_b)
    records = [json.loads(line) for line in store.jobs_file.read_text().splitlines()]
    records.reverse()
    replace_frozen_jobs(run_b, records)

    from genmaster.errors import ExecutionFingerprintMismatchError

    with pytest.raises(ExecutionFingerprintMismatchError, match="Run assets changed"):
        compare_sample_runs([run_a, run_b]).path.parent


def test_truncated_frozen_jobs_rejects_events_for_missing_job(tmp_path: Path) -> None:
    import pytest

    from genmaster.runs.compare import compare_sample_runs
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests.runs.storage_support import replace_frozen_jobs

    project_root = _create_project(tmp_path)
    run_a = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-a",
            run_type="sample",
            run_name="summary-a-sample-20260319-143000",
            sample_set_name="smoke-2",
        )
    )
    run_b = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-b",
            run_type="sample",
            run_name="summary-b-sample-20260319-143100",
            sample_set_name="smoke-2",
        )
    )
    execute_run(run_a, FakeConnector(["A1", "A2"]))
    execute_run(run_b, FakeConnector(["B1", "B2"]))

    from genmaster.runs.storage import RunStorage

    store = RunStorage(run_b)
    records = [json.loads(store.jobs_file.read_text().splitlines()[0])]
    replace_frozen_jobs(run_b, records)

    with pytest.raises(ValueError, match="unknown job"):
        compare_sample_runs([run_a, run_b]).path.parent


def test_compare_sample_runs_renders_failed_skipped_and_pending_distinctly(
    tmp_path: Path,
) -> None:
    from genmaster.errors import ProviderTransientError
    from genmaster.runs.compare import compare_sample_runs
    from genmaster.runs.execute import execute_run, skip_run_job
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(tmp_path, row_count=3)
    run_a = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-a",
            run_type="sample",
            run_name="summary-a-sample-20260319-143000",
            sample_set_name="smoke-2",
        )
    )
    run_b = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-b",
            run_type="sample",
            run_name="summary-b-sample-20260319-143100",
            sample_set_name="smoke-2",
        )
    )

    execute_run(run_a, FakeConnector(["A1", "A2", "A3"]))
    execute_run(
        run_b,
        FakeConnector([ProviderTransientError("request failed")]),
        job_ids=["0001"],
        rerun_resolved=True,

    )
    skip_run_job(run_b, "0002", reason="Not needed")

    compare_root = compare_sample_runs([run_a, run_b]).path.parent
    workbook = load_workbook(compare_root / "comparison.xlsx")
    comparison = workbook["Comparison"]

    assert comparison.cell(2, 4).value == "[FAILED_REQUEST]"
    assert comparison.cell(3, 4).value == "[SKIPPED]"
    assert comparison.cell(4, 4).value == "[PENDING]"


def test_compare_sample_runs_renders_dispatch_unknown_distinctly(
    tmp_path: Path,
) -> None:
    from genmaster.errors import ProviderAmbiguousError
    from genmaster.runs.compare import compare_sample_runs
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(tmp_path, row_count=2)
    run_a = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-a",
            run_type="sample",
            run_name="summary-a-sample-20260319-143000",
            sample_set_name="smoke-2",
        )
    )
    run_b = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-b",
            run_type="sample",
            run_name="summary-b-sample-20260319-143100",
            sample_set_name="smoke-2",
        )
    )

    execute_run(run_a, FakeConnector(["A1", "A2"]))
    execute_run(
        run_b,
        FakeConnector([ProviderAmbiguousError("maybe dispatched")]),
        job_ids=["0001"],
    )
    execute_run(run_b, FakeConnector(["B2"]), job_ids=["0002"])

    compare_root = compare_sample_runs([run_a, run_b]).path.parent
    workbook = load_workbook(compare_root / "comparison.xlsx")
    comparison = workbook["Comparison"]

    assert comparison.cell(2, 4).value == "[FAILED_REQUEST]"
    assert comparison.cell(3, 4).value == "B2"


def test_compare_sample_runs_shows_skipped_placeholder_even_when_selected_attempt_exists(
    tmp_path: Path,
) -> None:
    from genmaster.runs.compare import compare_sample_runs
    from genmaster.runs.execute import execute_run, skip_run_job
    from genmaster.runs.service import RunCreateRequest, create_run

    project_root = _create_project(tmp_path)
    run_a = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-a",
            run_type="sample",
            run_name="summary-a-sample-20260319-143000",
            sample_set_name="smoke-2",
        )
    )
    run_b = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-b",
            run_type="sample",
            run_name="summary-b-sample-20260319-143100",
            sample_set_name="smoke-2",
        )
    )

    execute_run(run_a, FakeConnector(["A1", "A2"]))
    execute_run(run_b, FakeConnector(["B1", "B2"]))
    skip_run_job(run_b, "0001", reason="Not needed")

    compare_root = compare_sample_runs([run_a, run_b]).path.parent
    workbook = load_workbook(compare_root / "comparison.xlsx")
    comparison = workbook["Comparison"]

    assert comparison.cell(2, 4).value == "[SKIPPED]"


def test_compare_sample_runs_shows_a_response_saved_before_a_crash(
    tmp_path: Path,
) -> None:
    from genmaster.runs.compare import compare_sample_runs
    from genmaster.runs.execute import execute_run
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests.runs.storage_support import remove_event_records

    project_root = _create_project(tmp_path, structured_output=True)
    run_a = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-a",
            run_type="sample",
            run_name="summary-a-sample-20260319-143000",
            sample_set_name="smoke-2",
        )
    )
    run_b = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary-b",
            run_type="sample",
            run_name="summary-b-sample-20260319-143100",
            sample_set_name="smoke-2",
        )
    )

    execute_run(run_a, FakeConnector(['{"summary":"A1"}', '{"summary":"A2"}']))
    execute_run(run_b, FakeConnector(['{"summary":"B"}', '{"summary":"B"}']))

    remove_event_records(
        run_b, event="finished", job_id="0001", attempt_id="attempt_001"
    )

    compare_root = compare_sample_runs([run_a, run_b]).path.parent
    workbook = load_workbook(compare_root / "comparison.xlsx")
    comparison = workbook["Comparison"]

    assert comparison.cell(2, 4).value == "B"
