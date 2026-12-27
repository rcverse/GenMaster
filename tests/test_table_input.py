"""What a cell or a separator becomes when a table enters a project."""

from __future__ import annotations

import re
import warnings
import zipfile
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

import pytest
from openpyxl import Workbook

from genmaster.table_input import SheetChoiceError, read_table


def _book(path: Path, **sheets: list[list[Any]]) -> Path:
    workbook = Workbook()
    del workbook["Sheet"]
    for name, rows in sheets.items():
        sheet = workbook.create_sheet(name)
        for row in rows:
            sheet.append(row)
    workbook.save(path)
    return path


def _one_cell(tmp_path: Path, value: Any, number_format: str | None = None) -> str:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet["A1"], sheet["B1"], sheet["A2"], sheet["B2"] = "id", "value", "1", value
    if number_format is not None:
        sheet["B2"].number_format = number_format
    workbook.save(tmp_path / "one.xlsx")
    return read_table(tmp_path / "one.xlsx").rows[0]["value"]


def _edit_sheet(path: Path, pattern: str, replacement: str) -> None:
    """Change the sheet's own XML, for what the library cannot write."""
    with zipfile.ZipFile(path) as archive:
        sheet = archive.read("xl/worksheets/sheet1.xml").decode()
    changed, count = re.subn(pattern, replacement, sheet)
    assert count == 1
    _edit(path, "xl/worksheets/sheet1.xml", {sheet: changed})


def _edit(path: Path, name: str, changes: dict[str, str]) -> None:
    with zipfile.ZipFile(path) as archive:
        parts = {name: archive.read(name).decode() for name in archive.namelist()}
    for old, new in changes.items():
        assert parts[name].count(old) == 1
        parts[name] = parts[name].replace(old, new)
    with zipfile.ZipFile(path, "w") as archive:
        for part, content in parts.items():
            archive.writestr(part, content)


@pytest.mark.parametrize(
    ("value", "number_format", "text"),
    [
        (" kept, as it is ", None, " kept, as it is "),
        ("007", None, "007"),
        (7, None, "7"),
        (7.0, None, "7"),
        (7, "000", "007"),
        (1234, "000", "1234"),
        (-7, "000", "-007"),
        (5.5, "00", "5.5"),
        (0.1 + 0.2, None, "0.3"),
        (0.5, "0%", "0.5"),
        (1234.5, "#,##0.00 €", "1234.5"),
        (1.5e-7, None, "0.00000015"),
        (datetime(2026, 12, 26), "dd/mm/yy", "2026-12-26"),
        (date(2026, 12, 26), "d mmm", "2026-12-26"),
        (datetime(2026, 12, 26, 14, 30), "dd/mm/yy", "2026-12-26 14:30:00"),
        # Rounded, this one would move into the next year.
        (datetime(2026, 12, 31, 23, 59, 59, 750_000), None, "2026-12-31 23:59:59.750"),
        (time(9, 5), None, "09:05:00"),
        (timedelta(hours=30, minutes=5), None, "30:05:00"),
        (timedelta(minutes=-30), "[h]:mm:ss", "-00:30:00"),
        (True, None, "TRUE"),
        (False, None, "FALSE"),
        # Excel writes a carriage return this way.
        ("line one_x000D_\nline two", None, "line one\r\nline two"),
        ("#N/A", None, "#N/A"),
        (None, None, ""),
    ],
)
def test_a_cell_arrives_as_its_value(
    tmp_path: Path, value: Any, number_format: str | None, text: str
) -> None:
    assert _one_cell(tmp_path, value, number_format) == text


def test_a_long_whole_number_keeps_every_digit_the_file_has(tmp_path: Path) -> None:
    path = _book(tmp_path / "n.xlsx", Data=[["id"], [1]])
    _edit_sheet(path, r"<v>1</v></c></row></sheetData>",
                "<v>123456789012345678</v></c></row></sheetData>")
    assert read_table(path).rows == [{"id": "123456789012345678"}]


def test_a_formula_arrives_as_its_saved_result(tmp_path: Path) -> None:
    path = _book(tmp_path / "f.xlsx", Data=[["id", "sum"], ["1", "=1+1"]])
    with pytest.raises(ValueError, match="formula in cell B2 and no saved result"):
        read_table(path)
    _edit_sheet(path, r"<f>1\+1</f><v ?/>", "<f>1+1</f><v>2</v>")
    assert read_table(path).rows == [{"id": "1", "sum": "2"}]


def test_a_formula_whose_saved_result_is_empty_text_is_an_empty_cell(tmp_path: Path) -> None:
    path = _book(tmp_path / "f.xlsx", Data=[["id", "sum"], ["1", '=IF(A2="","","")']])
    _edit_sheet(path, r'<c r="B2"[^>]*><f>(.*?)</f><v ?/>', r'<c r="B2" t="str"><f>\1</f><v></v>')
    assert read_table(path).rows == [{"id": "1", "sum": ""}]


def test_a_text_formula_with_no_result_at_all_is_refused(tmp_path: Path) -> None:
    path = _book(tmp_path / "f.xlsx", Data=[["id", "sum"], ["1", '=IF(A2="","","")']])
    _edit_sheet(path, r'<c r="B2"[^>]*><f>(.*?)</f><v ?/>', r'<c r="B2" t="str"><f>\1</f>')
    with pytest.raises(ValueError, match="formula in cell B2 and no saved result"):
        read_table(path)


def test_the_first_day_of_a_workbook_that_counts_from_1904_is_a_date(tmp_path: Path) -> None:
    from openpyxl.utils.datetime import MAC_EPOCH

    workbook = Workbook()
    workbook.epoch = MAC_EPOCH
    sheet = workbook.active
    assert sheet is not None
    for row in (["day", "at"], [0, 0.5], [1, 0.25]):
        sheet.append(row)
    for name, number_format in (("A2", "yyyy-mm-dd"), ("A3", "yyyy-mm-dd"), ("B2", "h:mm")):
        sheet[name].number_format = number_format
    workbook.save(tmp_path / "mac.xlsx")
    rows = read_table(tmp_path / "mac.xlsx").rows
    assert rows[0] == {"day": "1904-01-01", "at": "12:00:00"}
    assert rows[1]["day"] == "1904-01-02"


@pytest.mark.parametrize("shared", [True, False])
@pytest.mark.parametrize(
    ("written", "meant"),
    [
        # In each file the first two differ in what was typed, and the library reads one text
        # for both. In the second file it leaves no trace that anything was escaped.
        (
            ["a_x005F_x000D_b", "a_x000D_b", "_x005F_x000D_ then _x000D_, _xZZZZ_"],
            ["a_x000D_b", "a\rb", "_x000D_ then \r, _xZZZZ_"],
        ),
        (["a_x005F_x005F_b", "a_b", "plain"], ["a_x005F_b", "a_b", "plain"]),
    ],
)
def test_a_typed_escape_is_kept_as_it_was_typed(
    tmp_path: Path, written: list[str], meant: list[str], shared: bool
) -> None:
    path = _book(tmp_path / "e.xlsx", Data=[["a", "b", "c"], ["TEXT0", "TEXT1", "TEXT2"]])
    sheet = "xl/worksheets/sheet1.xml"
    if not shared:
        _edit(path, sheet, {f"TEXT{index}": text for index, text in enumerate(written)})
    else:
        # Excel keeps the texts apart from the cells; the library writes them into the cells.
        _edit(path, sheet, {
            f't="inlineStr"><is><t>TEXT{index}</t></is>': f't="s"><v>{index}</v>'
            for index in range(3)
        })
        kind = "application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"
        _edit(path, "[Content_Types].xml", {
            "</Types>": f'<Override PartName="/xl/sharedStrings.xml" ContentType="{kind}"/></Types>'
        })
        items = "".join(f"<si><t>{text}</t></si>" for text in written)
        space = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
        with zipfile.ZipFile(path, "a") as archive:
            archive.writestr("xl/sharedStrings.xml", f'<sst xmlns="{space}">{items}</sst>')
    assert list(read_table(path).rows[0].values()) == meant


def test_a_blank_cell_with_a_format_is_no_formula(tmp_path: Path) -> None:
    assert _one_cell(tmp_path, None, "0.00") == ""


def test_a_date_excel_cannot_show_is_refused_by_its_cell(tmp_path: Path) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        with pytest.raises(ValueError, match="Cell B2 of one.xlsx is formatted as a date"):
            _one_cell(tmp_path, 99_999_999, "yyyy-mm-dd")


def test_empty_edges_are_dropped_and_an_empty_row_between_stays(tmp_path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    for row in (["id", None, "text"], ["1", None, "a"], [], ["3", None, "c"]):
        sheet.append(row)
    sheet["F900000"].number_format = "0.00"
    workbook.save(tmp_path / "edges.xlsx")

    content = read_table(tmp_path / "edges.xlsx")
    assert content.headers == ["id", "text"]
    assert [row["id"] for row in content.rows] == ["1", "", "3"]
    found = content.found
    assert (found.rows, found.columns, found.sheet, found.separator) == (3, 2, "Sheet", None)


@pytest.mark.parametrize(
    ("rows", "reason"),
    [
        ([["id"], ["1", None, "x"]], "values in column C but no heading"),
        ([[], ["id"], ["1"]], "nothing in row 1"),
        ([["id", "id"], ["1", "2"]], "duplicate headers: id"),
        ([], "no data in any sheet"),
    ],
)
def test_a_sheet_that_is_no_table_is_refused(
    tmp_path: Path, rows: list[list[Any]], reason: str
) -> None:
    with pytest.raises(ValueError, match=reason):
        read_table(_book(tmp_path / "bad.xlsx", Data=rows))


def test_hidden_rows_and_columns_are_included_and_counted(tmp_path: Path) -> None:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    for row in (["id", "a", "b", "c"], ["1", "x", "y", "z"], ["2", "x", "y", "z"]):
        sheet.append(row)
    sheet.row_dimensions[3].hidden = True
    sheet.row_dimensions[50].hidden = True
    sheet.column_dimensions.group("B", "C", hidden=True)
    workbook.save(tmp_path / "hidden.xlsx")

    content = read_table(tmp_path / "hidden.xlsx")
    assert content.rows[1] == {"id": "2", "a": "x", "b": "y", "c": "z"}
    assert (content.found.hidden_rows, content.found.hidden_columns) == (1, 2)


def test_only_sheets_with_data_are_a_choice(tmp_path: Path) -> None:
    rows = [["id"], ["1"]]
    one = _book(tmp_path / "one.xlsx", Notes=[], Papers=rows)
    assert read_table(one).found.sheet == "Papers"
    with pytest.raises(ValueError, match="no data in a sheet named 'Notes'. It has: Papers"):
        read_table(one, sheet="Notes")

    two = _book(tmp_path / "two.xlsx", Papers=rows, Empty=[], Codes=[["code"], ["9"]])
    with pytest.raises(SheetChoiceError) as refused:
        read_table(two)
    assert (refused.value.sheets, refused.value.hidden) == (["Papers", "Codes"], [])
    assert read_table(two, sheet="Codes").rows == [{"code": "9"}]


def test_a_hidden_sheet_is_never_used_without_saying_so(tmp_path: Path) -> None:
    workbook = Workbook()
    workbook.create_sheet("Codes").append(["code"])
    workbook["Codes"].append(["9"])
    workbook["Codes"].sheet_state = "hidden"
    workbook.save(tmp_path / "h.xlsx")
    found = read_table(tmp_path / "h.xlsx").found
    assert (found.sheet, found.sheet_is_hidden) == ("Codes", True)

    workbook["Sheet"].append(["title"])
    workbook.save(tmp_path / "h.xlsx")
    with pytest.raises(SheetChoiceError, match=r"Sheet, Codes \(hidden\)") as refused:
        read_table(tmp_path / "h.xlsx")
    assert refused.value.hidden == ["Codes"]


@pytest.mark.parametrize("name", ["old.xls", "table.ods", "notes.txt", "macro.xlsm"])
def test_other_files_are_refused_with_what_to_do(tmp_path: Path, name: str) -> None:
    (tmp_path / name).write_bytes(b"x")
    with pytest.raises(ValueError, match="save it as .xlsx or CSV"):
        read_table(tmp_path / name)


def test_a_file_that_is_no_workbook_inside_is_refused(tmp_path: Path) -> None:
    (tmp_path / "fake.xlsx").write_bytes(b"not a workbook")
    with pytest.raises(ValueError, match="could not open fake.xlsx as an Excel file"):
        read_table(tmp_path / "fake.xlsx")


@pytest.mark.parametrize(
    ("text", "separator", "headers", "first"),
    [
        ("id;text\n1;a, b\n", "semicolon", ["id", "text"], ["1", "a, b"]),
        ("id\ttext\n1\ta;b\n", "tab", ["id", "text"], ["1", "a;b"]),
        ("id,text\n1,a;b\n", "comma", ["id", "text"], ["1", "a;b"]),
        # Commas inside the numbers do not make a comma file.
        ("id;share\n1;0,5\n2;1,5\n", "semicolon", ["id", "share"], ["1", "0,5"]),
        # Both split every row in two: the comma wins.
        ("a,b;c\n1,2;3\n", "comma", ["a", "b;c"], ["1", "2;3"]),
        ('id;text\r\n\r\n1;"a\r\nb;c"\r\n', "semicolon", ["id", "text"], ["1", "a\r\nb;c"]),
        ("\ufeffid;text\n1;é\n", "semicolon", ["id", "text"], ["1", "é"]),
        ("text\nplain\n", None, ["text"], ["plain"]),
        # A byte order mark inside the quotation marks is as unseen as one before them.
        ('"\ufefftitle";"other"\n"1";"2"\n', "semicolon", ["title", "other"], ["1", "2"]),
        # Only one separator fits the quotation marks.
        ('"id";"last, first"\n"1";"Doe, Jane"\n', "semicolon", ["id", "last, first"],
         ["1", "Doe, Jane"]),
        ('"id"\t"first;last"\n"1"\t"Jane;Doe"\n', "tab", ["id", "first;last"],
         ["1", "Jane;Doe"]),
        ('id,size\n1,5" pipe\n', "comma", ["id", "size"], ["1", '5" pipe']),
        # No separator splits every row alike, so nothing is guessed.
        ("text\none; two\n", None, ["text"], ["one; two"]),
    ],
)
def test_the_separator_is_the_one_that_splits_every_row_alike(
    tmp_path: Path, text: str, separator: str | None, headers: list[str], first: list[str]
) -> None:
    path = tmp_path / "t.csv"
    path.write_bytes(text.encode())
    content = read_table(path)
    assert content.found.separator == separator
    assert content.headers == headers
    assert list(content.rows[0].values()) == first
    assert (content.comma_csv is not None) is (separator in {"comma", None})


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ('id,text\n1,"only\n2,lost\n', "opens in row 2 and is never closed"),
        ('id;text\n1;"only\n2;lost\n', "opens in row 2 and is never closed"),
        ('text\n"only\nlost\n', "opens in row 2 and is never closed"),
        ('id,text\n1,"a"b\n2,"only\n3,lost\n', "opens in row 3 and is never closed"),
        ('id;text\n1;"a"b\n', "row 2 has text after a closing quotation mark"),
    ],
)
def test_quotation_marks_that_would_move_cells_are_refused(
    tmp_path: Path, text: str, reason: str
) -> None:
    (tmp_path / "q.csv").write_text(text)
    with pytest.raises(ValueError, match=reason):
        read_table(tmp_path / "q.csv")


def test_a_tsv_file_is_read_like_a_csv(tmp_path: Path) -> None:
    (tmp_path / "t.tsv").write_text("id\ttext\n1\ta\n")
    found = read_table(tmp_path / "t.tsv").found
    assert (found.rows, found.columns, found.separator) == (1, 2, "tab")


def test_one_cell_can_hold_a_whole_paper(tmp_path: Path) -> None:
    paper = "word " * 60_000
    (tmp_path / "long.csv").write_text(f"id,text\n1,{paper}\n")
    assert read_table(tmp_path / "long.csv").rows == [{"id": "1", "text": paper}]
