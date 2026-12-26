"""Tables from outside: the one place that reads a user's CSV or Excel file.

What is read here enters a project as a comma-separated CSV, and every later step reads that copy
with ``csv_input``.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import warnings
from collections import Counter
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from genmaster.csv_input import load_source_rows, read_csv_headers

if TYPE_CHECKING:
    from openpyxl.cell.cell import Cell, MergedCell
    from openpyxl.worksheet.worksheet import Worksheet

Separator = Literal["comma", "semicolon", "tab"]

TABLE_SUFFIXES = (".csv", ".tsv", ".xlsx")
_SEPARATORS: dict[Separator, str] = {"comma": ",", "semicolon": ";", "tab": "\t"}


class SheetChoiceError(ValueError):
    """The workbook does not settle which sheet to use."""

    def __init__(self, message: str, sheets: list[str]) -> None:
        super().__init__(message)
        self.sheets = sheets


@dataclass(frozen=True)
class SourceTable:
    """What was found in the file, for the person who has to recognise it."""

    rows: int
    columns: int
    # None for a workbook, and for a CSV with one column.
    separator: Separator | None = None
    sheet: str | None = None
    # Rows and columns the workbook hides or filters out. They are included.
    hidden_rows: int = 0
    hidden_columns: int = 0
    # One value for the headings and rows as they were read.
    digest: str = ""


@dataclass(frozen=True)
class TableContent:
    found: SourceTable
    headers: list[str]
    rows: list[dict[str, str]] = field(repr=False)
    # The file is already what a project keeps, so it is copied byte for byte.
    is_comma_csv: bool = False

    def __post_init__(self) -> None:
        digest = rows_digest(self.headers, self.rows)
        object.__setattr__(self, "found", replace(self.found, digest=digest))


def rows_digest(headers: list[str], rows: list[dict[str, str]]) -> str:
    content = [headers, *([row[header] for header in headers] for row in rows)]
    return hashlib.sha256(json.dumps(content).encode()).hexdigest()


def read_table(path: Path, *, sheet: str | None = None) -> TableContent:
    """Read a user's CSV, semicolon, tab or ``.xlsx`` table."""

    suffix = path.suffix.lower()
    if path.is_file() and suffix not in TABLE_SUFFIXES:
        raise ValueError(
            f"GenMaster cannot read {path.name}. It reads Excel files that end in .xlsx, and CSV "
            "files. Open the file in your spreadsheet program, save it as .xlsx or CSV, and use "
            "that file."
        )
    if suffix == ".xlsx":
        return _read_workbook(path, sheet)
    if sheet is not None:
        raise ValueError(f"--sheet is only for an .xlsx file, and {path.name} is not one.")
    return _read_delimited(path)


def _read_delimited(path: Path) -> TableContent:
    try:
        text = path.read_bytes().decode("utf-8-sig")
    except UnicodeDecodeError:
        text = ""  # The comma reader below refuses the file, and says why.
    for name, character in _SEPARATORS.items():
        lines = _even_lines(text, character)
        if lines is None:
            continue
        if name == "comma":
            break
        headers = lines[0]
        _refuse_duplicates(headers, path.name)
        rows = [dict(zip(headers, line)) for line in lines[1:]]
        return TableContent(SourceTable(len(rows), len(headers), name), headers, rows)
    return read_comma_table(path)


def read_comma_table(path: Path) -> TableContent:
    """Read a CSV as comma separated, whatever it looks like: how 0.5.0 read every file."""

    headers = read_csv_headers(path)
    rows = load_source_rows(path)
    separator: Separator | None = "comma" if len(headers) > 1 else None
    return TableContent(
        SourceTable(len(rows), len(headers), separator), headers, rows, is_comma_csv=True
    )


def _even_lines(text: str, separator: str) -> list[list[str]] | None:
    """The file's lines, when this separator splits every one into the same two or more cells."""

    try:
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=separator)
        lines = [line for line in reader if line]
    except csv.Error:
        return None
    widths = {len(line) for line in lines}
    return lines if len(widths) == 1 and widths != {1} else None


def _refuse_duplicates(headers: list[str], where: str) -> None:
    repeated = [name for name, count in Counter(headers).items() if count > 1]
    if repeated:
        raise ValueError(f"{where} has duplicate headers: {', '.join(repeated)}.")


def _read_workbook(path: Path, sheet: str | None) -> TableContent:
    from openpyxl.utils import get_column_letter

    chosen = _choose_sheet(path, _load_workbook(path), sheet)
    where = f"Sheet {chosen.title!r} of {path.name}"
    _refuse_unsaved_formulas(path, chosen, where)
    cells = {
        position: text
        for position, cell in _cells(chosen).items()
        if (text := _cell_text(cell)) != ""
    }
    last_row = max(row for row, _ in cells)
    last_column = max(column for _, column in cells)
    if not any(row == 1 for row, _ in cells):
        raise ValueError(
            f"{where} has nothing in row 1. Put the column headings there, and the data below."
        )
    # An empty column between two others holds nothing, so it is left out.
    used = sorted({column for _, column in cells})
    for column in used:
        if not cells.get((1, column), "").strip():
            raise ValueError(
                f"{where} has values in column {get_column_letter(column)} but no heading for it "
                "in row 1. Give the column a heading, or clear it."
            )
    headers = [cells[1, column] for column in used]
    _refuse_duplicates(headers, where)
    rows = [
        {cells[1, column]: cells.get((row, column), "") for column in used}
        for row in range(2, last_row + 1)
    ]
    hidden_columns = {
        column
        for dimension in chosen.column_dimensions.values()
        if dimension.hidden
        for column in range(dimension.min or 0, min(dimension.max or 0, last_column) + 1)
    }
    found = SourceTable(
        rows=len(rows),
        columns=len(headers),
        sheet=chosen.title,
        hidden_rows=sum(
            dimension.hidden and 2 <= row <= last_row
            for row, dimension in chosen.row_dimensions.items()
        ),
        hidden_columns=len(hidden_columns.intersection(used)),
    )
    return TableContent(found, headers, rows)


def _load_workbook(path: Path) -> Any:
    from openpyxl import load_workbook

    path.stat()  # A missing file is refused as missing, not as unreadable.
    with warnings.catch_warnings(record=True) as raised:
        warnings.simplefilter("always")
        try:
            workbook = load_workbook(path, data_only=True)
        # The library lets many kinds of error through for a file it cannot read.
        except Exception as error:
            raise ValueError(
                f"GenMaster could not open {path.name} as an Excel file. If it has a password, "
                "take the password off. Otherwise open it in your spreadsheet program and save it "
                "again as .xlsx."
            ) from error
    for item in raised:
        # The library would put #VALUE! in place of the number.
        if bad := re.match(r"Cell (\w+) is marked as a date but", str(item.message)):
            raise ValueError(
                f"Cell {bad[1]} of {path.name} is formatted as a date, and its number is not one "
                "Excel can show as a date. Correct the cell or change its format."
            )
    return workbook


def _choose_sheet(path: Path, workbook: Any, name: str | None) -> Worksheet:
    filled = {
        item.title: item
        for item in workbook.worksheets
        if any(cell.value not in {None, ""} for cell in _cells(item).values())
    }
    if not filled:
        raise ValueError(f"{path.name} has no data in any sheet.")
    if name is None and len(filled) == 1:
        return next(iter(filled.values()))
    if name in filled:
        return filled[name]
    listed = ", ".join(filled)
    if name is None:
        raise SheetChoiceError(
            f"{path.name} has data in several sheets: {listed}. Name one with --sheet.",
            list(filled),
        )
    raise ValueError(f"{path.name} has no data in a sheet named {name!r}. It has: {listed}.")


def _cells(sheet: Worksheet) -> Mapping[tuple[int, int], Cell | MergedCell]:
    # The library's public iterators visit every position up to the last one, which can be a stray
    # formatted cell a million rows down. This holds the cells that are in the file.
    return sheet._cells


def _refuse_unsaved_formulas(path: Path, sheet: Worksheet, where: str) -> None:
    """A formula nobody calculated reads as an empty cell, so its value would be lost unseen."""
    from openpyxl import load_workbook

    # A result that is empty text has a type of its own. Without one it is a blank cell with a
    # format, or a formula without a saved result, and only the formulas themselves can tell.
    unsure = {
        position
        for position, cell in _cells(sheet).items()
        if cell.value is None and cell.data_type == "n"
    }
    if not unsure:
        return
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        formulas = _cells(load_workbook(path)[sheet.title])
    for position in sorted(unsure):
        if formulas[position].data_type == "f":
            raise ValueError(
                f"{where} has a formula in cell {formulas[position].coordinate} and no saved "
                "result for it. Open the file in your spreadsheet program, save it, and try again."
            )


def _cell_text(cell: Cell | MergedCell) -> str:
    """The cell as text: its value, not how the sheet shows it."""

    value: Any = cell.value
    if value is None:
        return ""
    if isinstance(value, str):
        return value.replace("_x000D_", "\r")  # How a workbook writes a carriage return.
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, datetime):
        value = _whole_second(value)
        return value.strftime("%Y-%m-%d" if value.time() == time() else "%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return _whole_second(datetime.combine(date(2000, 1, 1), value)).strftime("%H:%M:%S")
    if isinstance(value, timedelta):
        minutes, seconds = divmod(round(value.total_seconds()), 60)
        return f"{minutes // 60:02d}:{minutes % 60:02d}:{seconds:02d}"
    return _number_text(value, cell.number_format)


def _whole_second(value: datetime) -> datetime:
    """Excel keeps times as fractions of a day, which land a little beside the second."""
    return (value + timedelta(microseconds=500_000)).replace(microsecond=0)


def _number_text(value: int | float, number_format: str) -> str:
    # Excel keeps 15 digits, and the file can hold the noise after them, as in 0.30000000000000004.
    exact = Decimal(value) if isinstance(value, int) else Decimal(format(value, ".15g"))
    if exact != exact.to_integral_value():
        return format(exact, "f")
    digits = str(abs(int(exact)))
    if re.fullmatch("0+", number_format):
        digits = digits.zfill(len(number_format))
    return f"-{digits}" if exact < 0 else digits
