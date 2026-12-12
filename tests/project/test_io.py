import re
from pathlib import Path


def test_io_round_trips_json_and_yaml(tmp_path: Path) -> None:
    from genmaster.io import (
        atomic_write_json,
        atomic_write_yaml,
        read_json_file,
        read_yaml_file,
    )

    json_path = tmp_path / "artifacts" / "payload.json"
    yaml_path = tmp_path / "artifacts" / "payload.yaml"
    payload = {"name": "demo", "count": 2}

    atomic_write_json(json_path, payload)
    atomic_write_yaml(yaml_path, payload)

    assert read_json_file(json_path) == payload
    assert read_yaml_file(yaml_path) == payload


def test_io_round_trips_atomic_text(tmp_path: Path) -> None:
    from genmaster.io import atomic_write_text

    text_path = tmp_path / "artifacts" / "request.txt"

    atomic_write_text(text_path, "hello\nworld\n")

    assert text_path.read_text() == "hello\nworld\n"


def test_atomic_write_text_preserves_crlf_bytes(
    tmp_path: Path,
    monkeypatch,
) -> None:
    from genmaster import io as io_module

    text_path = tmp_path / "artifacts" / "raw_response.txt"
    original_named_temporary_file = io_module.tempfile.NamedTemporaryFile

    def windows_newline_tempfile(*args, **kwargs):
        if kwargs.get("mode") == "w" and kwargs.get("newline") is None:
            kwargs["newline"] = "\r\n"
        return original_named_temporary_file(*args, **kwargs)

    monkeypatch.setattr(io_module.tempfile, "NamedTemporaryFile", windows_newline_tempfile)

    io_module.atomic_write_text(text_path, "alpha\r\nbeta\r\n")

    assert text_path.read_bytes() == b"alpha\r\nbeta\r\n"


def test_io_utc_helpers_shape() -> None:
    from genmaster.io import utc_now, utc_timestamp

    assert re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\.\d{6}Z", utc_now())
    assert re.fullmatch(r"\d{8}-\d{6}", utc_timestamp())
