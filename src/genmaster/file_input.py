"""Attachment paths for source rows.

An attachment cell holds an absolute path to a file that stays where the operator put it.
Nothing is copied and nothing is hashed ahead of time. The request layer reads the bytes,
hashes what it read, and records that hash in the attempt. A file that cannot be read fails
its own row and leaves the rest of the run alone.

File types are not curated. `mimetypes` guesses, `application/octet-stream` is the fallback,
and a provider that cannot take the file says so itself.
"""

from __future__ import annotations

import hashlib
import mimetypes
from pathlib import Path

ATTACHMENT_COLUMN = "attachment"
DEFAULT_MIME_TYPE = "application/octet-stream"
FOLDER_SOURCE_FIELDS = ["id", ATTACHMENT_COLUMN]


def resolve_attachment_path(cell: str) -> Path:
    """Resolve one non-blank attachment cell to the absolute path it names.

    Absolute only. A CSV of relative paths means different things from different working
    directories, and the folder scan writes absolute paths anyway.
    """

    raw = cell.strip()
    if not raw:
        raise ValueError("Attachment cell is blank.")

    candidate = Path(raw).expanduser()
    if not candidate.is_absolute():
        raise ValueError(
            f"Attachment path must be absolute: {raw}. "
            "Write the full path to the file, or start it with ~."
        )
    return candidate


def scan_folder_rows(source_dir: Path, *, recursive: bool) -> list[dict[str, str]]:
    """Generate one source row per file in a folder, naming each file where it already is."""

    if not source_dir.is_dir():
        raise ValueError("Source collection path must be a directory.")

    discovered = source_dir.rglob("*") if recursive else source_dir.iterdir()
    files = sorted(
        (path for path in discovered if path.is_file()),
        key=lambda path: path.relative_to(source_dir).as_posix(),
    )
    return [
        {"id": f"{index:04d}", ATTACHMENT_COLUMN: str(path.resolve(strict=False))}
        for index, path in enumerate(files, start=1)
    ]


def guess_mime_type(path: Path) -> str:
    """Guess a mime type from the file name, falling back to octet-stream."""

    return mimetypes.guess_type(path.name)[0] or DEFAULT_MIME_TYPE


def sha256_bytes(payload: bytes) -> str:
    """Hash bytes already in hand, so an attachment is read once per attempt."""

    return hashlib.sha256(payload).hexdigest()
