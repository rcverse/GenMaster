"""Canonical CSV loading helpers for GenMaster."""

from __future__ import annotations

import csv
import hashlib
import io
from collections import Counter
from pathlib import Path
from typing import Dict, Iterable, List, TextIO

from genmaster.errors import PromptValidationError
from genmaster.io import atomic_write_text

# The module's own limit is 131,072 characters, and one cell can hold a whole paper.
csv.field_size_limit(2**31 - 1)


def _open_csv(path: Path, content: bytes | None) -> TextIO:
    """The file as text, or these bytes of it when it was read already."""

    stream = path.open("rb") if content is None else io.BytesIO(content)
    return io.TextIOWrapper(stream, newline="", encoding="utf-8-sig")


def _read_csv_header_row(path: Path, content: bytes | None) -> List[str]:
    try:
        with _open_csv(path, content) as handle:
            reader = csv.reader(handle)
            header_row = next(reader, None)
    except UnicodeDecodeError as exc:
        raise PromptValidationError(
            f"Failed to read CSV file {path}: invalid UTF-8 encoding."
        ) from exc

    if header_row is None:
        raise PromptValidationError(f"Source CSV {path} is empty.")

    duplicate_headers = [header for header, count in Counter(header_row).items() if count > 1]
    if duplicate_headers:
        joined = ", ".join(duplicate_headers)
        raise PromptValidationError(f"Source CSV {path} has duplicate headers: {joined}.")

    return header_row


def read_csv_headers(path: Path, content: bytes | None = None) -> List[str]:
    """Read CSV headers in file order."""

    return _read_csv_header_row(path, content)


def load_source_rows(path: Path, content: bytes | None = None) -> List[Dict[str, str]]:
    """Load source CSV rows as dictionaries."""

    headers = read_csv_headers(path, content)
    try:
        with _open_csv(path, content) as handle:
            reader = csv.DictReader(handle)
            rows: List[Dict[str, str]] = []
            for row_number, row in enumerate(reader, start=2):
                extra_values = row.get(None)
                if extra_values is not None:
                    raise PromptValidationError(
                        f"Source CSV {path} row {row_number} has extra values "
                        f"(expected {len(headers)} cells)."
                    )
                missing_headers = [
                    header for header in headers if row.get(header) is None
                ]
                if missing_headers:
                    missing = ", ".join(repr(header) for header in missing_headers)
                    raise PromptValidationError(
                        f"Source CSV {path} row {row_number} is missing a value for {missing}."
                    )
                rows.append({header: row[header] for header in headers})
            return rows
    except UnicodeDecodeError as exc:
        raise PromptValidationError(
            f"Failed to read CSV file {path}: invalid UTF-8 encoding."
        ) from exc


def write_source_rows(path: Path, rows: Iterable[Dict[str, str]], *, fieldnames: List[str]) -> None:
    """Write source rows back to a CSV atomically."""

    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=fieldnames)
    writer.writeheader()
    writer.writerows(rows)
    atomic_write_text(path, buffer.getvalue())


def compute_csv_hash(path: Path) -> str:
    """Compute a SHA-256 hash for the raw CSV bytes."""

    return hashlib.sha256(path.read_bytes()).hexdigest()


def count_csv_rows(path: Path) -> int:
    """Count the data rows in a CSV file, excluding the header."""

    return len(load_source_rows(path))


def validate_selected_fields(headers: Iterable[str], selected_fields: Iterable[str]) -> List[str]:
    """Fail fast when selected fields do not exist in the source CSV."""

    available_headers = list(headers)
    selected = list(selected_fields)
    missing = [field for field in selected if field not in available_headers]
    if missing:
        available = ", ".join(available_headers) if available_headers else "-"
        missing_fields = ", ".join(missing)
        raise PromptValidationError(
            "Columns to send are missing from the source CSV: "
            f"{missing_fields}. Available headers: {available}."
        )
    return selected
