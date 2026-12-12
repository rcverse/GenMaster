from pathlib import Path

import pytest


def _write_bytes(path: Path, content: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
    return path


# --- resolve_attachment_path ------------------------------------------------


def test_an_absolute_cell_resolves_to_itself(tmp_path: Path) -> None:
    from genmaster.file_input import resolve_attachment_path

    target = _write_bytes(tmp_path / "docs/report.pdf", b"%PDF-1.4 report")

    assert resolve_attachment_path(str(target)) == target
    assert resolve_attachment_path(f"  {target}  ") == target


def test_a_tilde_cell_expands_to_the_home_directory(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.file_input import resolve_attachment_path

    home = tmp_path / "home"
    target = _write_bytes(home / "from-home.pdf", b"%PDF-1.4 home")
    monkeypatch.setenv("HOME", str(home))

    assert resolve_attachment_path("~/from-home.pdf") == target


def test_a_relative_cell_is_rejected(tmp_path: Path) -> None:
    """A relative path means different files from different working directories."""

    from genmaster.file_input import resolve_attachment_path

    _write_bytes(tmp_path / "report.pdf", b"%PDF-1.4 report")

    with pytest.raises(ValueError, match="must be absolute"):
        resolve_attachment_path("report.pdf")
    with pytest.raises(ValueError, match="must be absolute"):
        resolve_attachment_path("../report.pdf")


def test_a_blank_cell_is_rejected(tmp_path: Path) -> None:
    """Callers skip blank cells; reaching here with one is a caller bug."""

    from genmaster.file_input import resolve_attachment_path

    with pytest.raises(ValueError, match="blank"):
        resolve_attachment_path("   ")


# --- guess_mime_type --------------------------------------------------------


def test_uncurated_file_types_get_a_guessed_or_default_mime_type(tmp_path: Path) -> None:
    """The .pdf allowlist is gone; a provider error is the authority on file types."""

    from genmaster.file_input import guess_mime_type

    assert guess_mime_type(tmp_path / "chart.png") == "image/png"
    assert guess_mime_type(tmp_path / "notes.txt") == "text/plain"
    assert guess_mime_type(tmp_path / "report.pdf") == "application/pdf"
    assert guess_mime_type(tmp_path / "blob.unknownext") == "application/octet-stream"


# --- sha256_bytes -----------------------------------------------------------


def test_sha256_hashes_the_bytes_it_is_given(tmp_path: Path) -> None:
    import hashlib

    from genmaster.file_input import sha256_bytes

    payload = b"%PDF-1.4 report"

    assert sha256_bytes(payload) == hashlib.sha256(payload).hexdigest()
    assert sha256_bytes(payload) != sha256_bytes(payload + b" edited")


# --- scan_folder_rows -------------------------------------------------------


def test_folder_scan_generates_one_row_per_file_naming_it_where_it_is(tmp_path: Path) -> None:
    from genmaster.file_input import scan_folder_rows

    source_dir = tmp_path / "papers"
    pdf = _write_bytes(source_dir / "a.pdf", b"%PDF-1.4 alpha")
    txt = _write_bytes(source_dir / "b.txt", b"plain text")
    _write_bytes(source_dir / "nested/c.pdf", b"%PDF-1.4 nested")

    rows = scan_folder_rows(source_dir, recursive=False)

    assert [row["id"] for row in rows] == ["0001", "0002"]
    assert [row["attachment"] for row in rows] == [str(pdf.resolve()), str(txt.resolve())]
    # Nothing else is recorded: no hash, no mime type, no copy.
    assert all(set(row) == {"id", "attachment"} for row in rows)
    assert not (source_dir / "files").exists()


def test_folder_scan_includes_subfolders_only_when_asked(tmp_path: Path) -> None:
    from genmaster.file_input import scan_folder_rows

    source_dir = tmp_path / "papers"
    _write_bytes(source_dir / "a.pdf", b"%PDF-1.4 alpha")
    nested = _write_bytes(source_dir / "nested/c.pdf", b"%PDF-1.4 nested")

    assert len(scan_folder_rows(source_dir, recursive=False)) == 1
    assert [row["attachment"] for row in scan_folder_rows(source_dir, recursive=True)][1] == str(
        nested.resolve()
    )


def test_folder_scan_of_an_empty_folder_yields_no_rows(tmp_path: Path) -> None:
    from genmaster.file_input import scan_folder_rows

    source_dir = tmp_path / "papers"
    source_dir.mkdir()

    assert scan_folder_rows(source_dir, recursive=False) == []


def test_folder_scan_rejects_a_non_directory(tmp_path: Path) -> None:
    from genmaster.file_input import scan_folder_rows

    csv_path = _write_bytes(tmp_path / "source.csv", b"id\n1\n")

    with pytest.raises(ValueError, match="directory"):
        scan_folder_rows(csv_path, recursive=False)
