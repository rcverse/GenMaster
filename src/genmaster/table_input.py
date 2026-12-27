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
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast
from xml.etree.ElementTree import iterparse
from zipfile import ZipFile

from genmaster.csv_input import load_source_rows, read_csv_headers

if TYPE_CHECKING:
    from openpyxl.cell.cell import Cell, MergedCell
    from openpyxl.worksheet.worksheet import Worksheet

Separator = Literal["comma", "semicolon", "tab"]

TABLE_SUFFIXES = (".csv", ".tsv", ".xlsx")
_SEPARATORS: dict[Separator, str] = {"comma": ",", "semicolon": ";", "tab": "\t"}


class SheetChoiceError(ValueError):
    """The workbook does not settle which sheet to use."""

    def __init__(self, message: str, sheets: list[str], hidden: list[str]) -> None:
        super().__init__(message)
        self.sheets = sheets
        self.hidden = hidden


@dataclass(frozen=True)
class SourceTable:
    """What was found in the file, for the person who has to recognise it."""

    rows: int
    columns: int
    # None for a workbook, and for a CSV with one column.
    separator: Separator | None = None
    sheet: str | None = None
    sheet_is_hidden: bool = False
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
    # The bytes of a file that is already what a project keeps, which are kept as they are.
    comma_csv: bytes | None = field(default=None, repr=False)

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
    content = path.read_bytes()
    try:
        text = content.decode("utf-8").lstrip("\ufeff")
    except UnicodeDecodeError:
        return read_comma_table(path, content)  # Which refuses the file, and says why.
    faults: list[tuple[Separator, _QuoteError]] = []
    for name, character in _SEPARATORS.items():
        try:
            lines = _split(text, character)
        except _QuoteError as fault:
            # One that never closes swallows rows, whatever the separator is.
            if fault.columns > 1 or (name == "comma" and fault.never_closed):
                faults.append((name, fault))
            continue
        if len({len(line) for line in lines}) != 1 or len(lines[0]) == 1:
            continue
        if name == "comma":
            return read_comma_table(path, content)
        # As in a workbook: a byte order mark inside the first heading's quotation marks.
        headers = [lines[0][0].lstrip("\ufeff"), *lines[0][1:]]
        _refuse_duplicates(headers, path.name)
        rows = [dict(zip(headers, line)) for line in lines[1:]]
        return TableContent(SourceTable(len(rows), len(headers), name), headers, rows)
    for name, fault in faults:
        # Text after a closing quote moves no cell of a comma file, which is read as it always was.
        if name != "comma" or fault.never_closed:
            raise ValueError(f"{path.name}: {fault}")
    if (row := _row_that_never_closes(text)) is not None:
        raise ValueError(f"{path.name}: {_QuoteError(row, 1, never_closed=True)}")
    return read_comma_table(path, content)


def read_comma_table(path: Path, content: bytes | None = None) -> TableContent:
    """Read a CSV as comma separated, whatever it looks like: how 0.5.0 read every file.

    The rows come from the bytes that are kept, also when the file changes meanwhile.
    """

    content = path.read_bytes() if content is None else content
    headers = read_csv_headers(path, content)
    rows = load_source_rows(path, content)
    separator: Separator | None = "comma" if len(headers) > 1 else None
    return TableContent(
        SourceTable(len(rows), len(headers), separator), headers, rows, comma_csv=content
    )


class _QuoteError(ValueError):
    """Quotation marks that do not fit this separator."""

    def __init__(self, row: int, columns: int, *, never_closed: bool) -> None:
        self.columns = columns
        self.never_closed = never_closed
        super().__init__(
            f"a quotation mark opens in row {row} and is never closed, so the rows after it would "
            "be read as one cell. Close it, or write it twice if it is part of the text."
            if never_closed
            else f"row {row} has text after a closing quotation mark. Put quotation marks around "
            "the whole cell, and write one that is part of the text twice."
        )


def _split(text: str, separator: str) -> list[list[str]]:
    """The file's lines by this separator; blank lines are skipped."""

    reader = csv.reader(io.StringIO(text, newline=""), delimiter=separator, strict=True)
    lines: list[list[str]] = []
    try:
        lines.extend(line for line in reader if line)
    except csv.Error as error:
        columns = len(lines[0]) if lines else text.split("\n", 1)[0].count(separator) + 1
        never_closed = "unexpected end of data" in str(error)
        raise _QuoteError(len(lines) + 1, columns, never_closed=never_closed) from error
    return lines


def _row_that_never_closes(text: str) -> int | None:
    """The row whose quotation mark takes in the rest of a comma file, read as it always was."""

    end = "\x00the end"
    lines = [line for line in csv.reader(io.StringIO(f"{text}\n{end}\n", newline="")) if line]
    return None if lines[-1] == [end] else len(lines)


def _refuse_duplicates(headers: list[str], where: str) -> None:
    repeated = [name for name, count in Counter(headers).items() if count > 1]
    if repeated:
        raise ValueError(f"{where} has duplicate headers: {', '.join(repeated)}.")


def _read_workbook(path: Path, sheet: str | None) -> TableContent:
    from openpyxl.utils import get_column_letter

    workbook = _load_workbook(path)
    chosen = _choose_sheet(path, workbook, sheet)
    where = f"Sheet {chosen.title!r} of {path.name}"
    if any(cell.value is None for cell in _cells(chosen).values()):
        _refuse_unsaved_formulas(path, chosen.title, where)
    escaped = any(
        isinstance(cell.value, str) and "_x" in cell.value for cell in _cells(chosen).values()
    )
    unescaped = _unescaped_texts(path, chosen.title) if escaped else {}
    cells = {
        position: text
        for position, cell in _cells(chosen).items()
        if (text := _cell_text(cell, workbook.epoch, unescaped)) != ""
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
    # A byte order mark in the first heading is unseen, and no CSV can keep it there.
    cells[1, used[0]] = cells[1, used[0]].lstrip("\ufeff")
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
        sheet_is_hidden=chosen.sheet_state != "visible",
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
    hidden = [title for title, item in filled.items() if item.sheet_state != "visible"]
    listed = ", ".join(f"{title} (hidden)" if title in hidden else title for title in filled)
    if name is None:
        raise SheetChoiceError(
            f"{path.name} has data in several sheets: {listed}. Name one with --sheet.",
            list(filled),
            hidden,
        )
    raise ValueError(f"{path.name} has no data in a sheet named {name!r}. It has: {listed}.")


def _cells(sheet: Worksheet) -> Mapping[tuple[int, int], Cell | MergedCell]:
    # The library's public iterators visit every position up to the last one, which can be a stray
    # formatted cell a million rows down. This holds the cells that are in the file.
    return sheet._cells


def _workbook_parts(path: Path, sheet: str) -> tuple[ZipFile, str, str | None]:
    """The open file, and where in it this sheet and the texts its cells share are kept.

    The library's cells leave out how a value was written, which two checks here depend on.
    """
    from openpyxl.reader.excel import ExcelReader
    from openpyxl.xml.constants import SHARED_STRINGS

    reader = ExcelReader(path)
    reader.read_manifest()
    reader.read_workbook()
    parts = {item.name: relation.target for item, relation in reader.parser.find_sheets()}
    texts = reader.package.find(SHARED_STRINGS)
    return reader.archive, parts[sheet], texts.PartName.lstrip("/") if texts is not None else None


def _elements(archive: ZipFile, part: str, name: str) -> Iterator[Any]:
    """Every element of this name in one part of a workbook, each let go once it was used."""

    with archive.open(part) as stream:
        for _, element in iterparse(stream):
            if element.tag.rpartition("}")[2] == name:
                yield element
                element.clear()


def _refuse_unsaved_formulas(path: Path, sheet: str, where: str) -> None:
    """A formula nobody calculated reads as an empty cell, so its value would be lost unseen."""

    archive, part, _ = _workbook_parts(path, sheet)
    with archive:
        for element in _elements(archive, part, "c"):
            children = {child.tag.rpartition("}")[2]: child for child in element}
            saved = children.get("v")
            # A result that is empty text is saved as such: a text cell with an empty value.
            if "f" in children and (
                saved is None or (saved.text is None and element.get("t") != "str")
            ):
                raise ValueError(
                    f"{where} has a formula in cell {element.get('r', 'without an address')} and "
                    "no saved result for it. Open the file in your spreadsheet program, save it, "
                    "and try again."
                )


def _unescaped_texts(path: Path, sheet: str) -> dict[str, str]:
    """What the person typed in each cell whose text the workbook had to escape, by address.

    A workbook writes a carriage return as _x000D_, and a typed "_x000D_" as _x005F_x000D_. The
    library makes the same text of both, so its text cannot say which one a cell holds.
    """
    from openpyxl.cell.text import Text

    archive, part, shared = _workbook_parts(path, sheet)
    with archive:
        if shared is None:
            return {}
        written = [
            cast(Any, Text).from_tree(element).content
            for element in _elements(archive, shared, "si")
        ]
        typed = {number: _unescape(text) for number, text in enumerate(written) if "_x" in text}
        found: dict[str, str] = {}
        for element in _elements(archive, part, "c"):
            number = element.findtext("{*}v")
            if element.get("t") == "s" and number and int(number) in typed:
                found[element.get("r", "")] = typed[int(number)]
        return found


def _unescape(text: str) -> str:
    """Undo the workbook's escapes, once: control characters, and the underscore of a typed one."""

    def character(escape: re.Match[str]) -> str:
        code = int(escape[1], 16)
        return chr(code) if 0 < code < 0x20 or code == 0x5F else escape[0]

    return re.sub("_x([0-9A-Fa-f]{4})_", character, text)


def _cell_text(cell: Cell | MergedCell, epoch: datetime, unescaped: Mapping[str, str]) -> str:
    """The cell as text: its value, not how the sheet shows it."""
    from openpyxl.styles.numbers import is_datetime
    from openpyxl.utils.datetime import MAC_EPOCH

    value: Any = cell.value
    if value is None:
        return ""
    if isinstance(value, str):
        # A text kept in the cell itself is not among the shared ones.
        return unescaped.get(cell.coordinate) or _unescape(value)
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if (
        isinstance(value, time)
        and epoch == MAC_EPOCH
        and is_datetime(cell.number_format) in {"date", "datetime"}
    ):
        # The first day of a workbook that counts from 1904, which the library takes for a time.
        value = datetime.combine(epoch.date(), value)
    if isinstance(value, datetime):
        if value.time() == time():
            return value.date().isoformat()
        return value.isoformat(" ", "milliseconds" if value.microsecond else "seconds")
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, time):
        return value.isoformat("milliseconds" if value.microsecond else "seconds")
    if isinstance(value, timedelta):
        return _duration_text(value)
    return _number_text(value, cell.number_format)


def _duration_text(value: timedelta) -> str:
    thousandths = round(abs(value) / timedelta(milliseconds=1))
    seconds, thousandths = divmod(thousandths, 1000)
    text = f"{seconds // 3600:02d}:{seconds // 60 % 60:02d}:{seconds % 60:02d}"
    if thousandths:
        text += f".{thousandths:03d}"
    return f"-{text}" if value < timedelta() else text


def _number_text(value: int | float, number_format: str) -> str:
    # Excel keeps 15 digits, and the file can hold the noise after them, as in 0.30000000000000004.
    exact = Decimal(value) if isinstance(value, int) else Decimal(format(value, ".15g"))
    if exact != exact.to_integral_value():
        return format(exact, "f")
    digits = str(abs(int(exact)))
    if re.fullmatch("0+", number_format):
        digits = digits.zfill(len(number_format))
    return f"-{digits}" if exact < 0 else digits
