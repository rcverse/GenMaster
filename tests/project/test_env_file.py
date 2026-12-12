"""Line-preserving edits to a project .env file."""

from __future__ import annotations

import os
import stat
from pathlib import Path

import pytest

from genmaster.project.env_file import remove_project_env_key, write_project_env_key


def test_write_appends_to_existing_file_and_preserves_other_lines(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("# shell notes\nOTHER_VAR=keep-me\n", encoding="utf-8")

    write_project_env_key(env_path, var_name="GEMINI_API_KEY", value="key-one-3x9f")

    assert env_path.read_text(encoding="utf-8") == (
        "# shell notes\nOTHER_VAR=keep-me\nGEMINI_API_KEY=key-one-3x9f\n"
    )


def test_write_replaces_the_existing_var_line_in_place(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text(
        "GEMINI_API_KEY=old-key\n# keep this comment\nOTHER_VAR=keep-me\n",
        encoding="utf-8",
    )

    write_project_env_key(env_path, var_name="GEMINI_API_KEY", value="new-key-ab12")

    assert env_path.read_text(encoding="utf-8") == (
        "GEMINI_API_KEY=new-key-ab12\n# keep this comment\nOTHER_VAR=keep-me\n"
    )


def test_write_creates_a_private_file(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"

    write_project_env_key(env_path, var_name="GEMINI_API_KEY", value="key-one-3x9f")

    assert env_path.read_text(encoding="utf-8") == "GEMINI_API_KEY=key-one-3x9f\n"
    mode = stat.S_IMODE(os.stat(env_path).st_mode)
    assert mode == 0o600


def test_write_leaves_an_existing_files_mode_alone(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("OTHER_VAR=keep-me\n", encoding="utf-8")
    os.chmod(env_path, 0o644)

    write_project_env_key(env_path, var_name="GEMINI_API_KEY", value="key-one-3x9f")

    assert stat.S_IMODE(os.stat(env_path).st_mode) == 0o644


def test_write_refuses_a_blank_value(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"

    with pytest.raises(ValueError, match="blank"):
        write_project_env_key(env_path, var_name="GEMINI_API_KEY", value="   ")

    assert not env_path.exists()


def test_remove_deletes_only_the_named_line(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text(
        "GEMINI_API_KEY=key-one-3x9f\n# keep this comment\nOTHER_VAR=keep-me\n",
        encoding="utf-8",
    )

    removed = remove_project_env_key(env_path, var_name="GEMINI_API_KEY")

    assert removed is True
    assert env_path.read_text(encoding="utf-8") == "# keep this comment\nOTHER_VAR=keep-me\n"


def test_remove_returns_false_when_the_var_is_absent(tmp_path: Path) -> None:
    env_path = tmp_path / ".env"
    env_path.write_text("OTHER_VAR=keep-me\n", encoding="utf-8")

    removed = remove_project_env_key(env_path, var_name="GEMINI_API_KEY")

    assert removed is False
    assert env_path.read_text(encoding="utf-8") == "OTHER_VAR=keep-me\n"


def test_remove_returns_false_when_the_file_is_absent(tmp_path: Path) -> None:
    assert remove_project_env_key(tmp_path / ".env", var_name="GEMINI_API_KEY") is False
