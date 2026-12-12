import hashlib
from pathlib import Path

import pytest


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def test_csv_loader_reads_headers_and_rows_in_order(tmp_path: Path) -> None:
    from genmaster.csv_input import load_source_rows, read_csv_headers

    source_csv = _write_text(
        tmp_path / "source.csv",
        "title,body,category\nAlpha,First row,A\nBeta,Second row,B\n",
    )

    assert read_csv_headers(source_csv) == ["title", "body", "category"]
    assert load_source_rows(source_csv) == [
        {"title": "Alpha", "body": "First row", "category": "A"},
        {"title": "Beta", "body": "Second row", "category": "B"},
    ]


def test_csv_helpers_compute_hash_and_count_rows(tmp_path: Path) -> None:
    from genmaster.csv_input import compute_csv_hash, count_csv_rows

    source_csv = _write_text(
        tmp_path / "source.csv",
        "title,body\nAlpha,First row\nBeta,Second row\n",
    )

    assert compute_csv_hash(source_csv) == hashlib.sha256(source_csv.read_bytes()).hexdigest()
    assert count_csv_rows(source_csv) == 2


def test_csv_headers_reject_invalid_encoding_duplicate_headers_and_empty_input(
    tmp_path: Path,
) -> None:
    from genmaster.csv_input import count_csv_rows, read_csv_headers, validate_selected_fields
    from genmaster.errors import PromptValidationError

    invalid_encoding_csv = tmp_path / "invalid-encoding.csv"
    invalid_encoding_csv.write_bytes(b"title,body\nAlpha,\xff\n")

    with pytest.raises(PromptValidationError, match="UTF-8"):
        read_csv_headers(invalid_encoding_csv)

    invalid_body_csv = tmp_path / "invalid-body.csv"
    invalid_body_csv.write_bytes(b"title,body\n" + (b"Alpha,First row\n" * 10000) + b"Beta,\xff\n")

    with pytest.raises(PromptValidationError, match="UTF-8"):
        count_csv_rows(invalid_body_csv)

    duplicate_headers_csv = _write_text(tmp_path / "duplicate.csv", "title,title\nAlpha,Beta\n")
    with pytest.raises(PromptValidationError, match="duplicate headers"):
        read_csv_headers(duplicate_headers_csv)

    empty_csv = _write_text(tmp_path / "empty.csv", "")
    with pytest.raises(PromptValidationError, match="empty"):
        read_csv_headers(empty_csv)

    with pytest.raises(PromptValidationError, match="Available headers: title, body"):
        validate_selected_fields(["title", "body"], ["missing"])


@pytest.mark.parametrize(
    ("csv_text", "expected"),
    [
        ("title,body\nAlpha\n", "row 2 is missing a value for 'body'"),
        ("title,body\nAlpha,First,Extra\n", "row 2 has extra values"),
    ],
)
def test_csv_loader_rejects_rows_with_wrong_number_of_cells(
    tmp_path: Path, csv_text: str, expected: str
) -> None:
    from genmaster.csv_input import load_source_rows
    from genmaster.errors import PromptValidationError

    source_csv = _write_text(tmp_path / "malformed.csv", csv_text)
    with pytest.raises(PromptValidationError, match=expected):
        load_source_rows(source_csv)


def test_csv_loader_strips_an_excel_byte_order_mark(tmp_path: Path) -> None:
    from genmaster.csv_input import compute_csv_hash, load_source_rows, read_csv_headers

    raw = "\ufeffid,title\n1,Alpha\n".encode("utf-8")
    source_csv = tmp_path / "source.csv"
    source_csv.write_bytes(raw)

    assert read_csv_headers(source_csv) == ["id", "title"]
    assert load_source_rows(source_csv) == [{"id": "1", "title": "Alpha"}]
    assert compute_csv_hash(source_csv) == hashlib.sha256(raw).hexdigest()


def test_project_recipe_can_select_the_first_column_of_a_bom_csv(tmp_path: Path) -> None:
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_csv = tmp_path / "external/source.csv"
    source_csv.parent.mkdir(parents=True)
    source_csv.write_bytes("\ufeffid,title\n1,Alpha\n".encode("utf-8"))
    prompt = _write_text(tmp_path / "external/system.txt", "Summarise.")

    create_project_with_recipe(
        project_root=tmp_path / "demo",
        project_name="demo",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["id", "title"],
            structured_output=False,
        ),
    )

    from genmaster.project.paths import ProjectPaths, read_yaml_file

    stored = read_yaml_file(
        ProjectPaths.for_root(tmp_path / "demo").recipe_config_file("summary")
    )
    assert stored["input"]["selected_fields"] == ["id", "title"]
