"""Every screen that the documentation shows is one that GenMaster prints."""

import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("doc_screens", ROOT / "scripts/doc_screens.py")
assert _spec and _spec.loader
screens = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(screens)


def test_every_quoted_line_is_printed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    before = dict(os.environ)
    recorded = screens.record()
    assert dict(os.environ) == before

    assert screens.problems(recorded) == []
    # A page with a line that no command prints, and one whose number has changed, are noticed.
    page = tmp_path / "page.md"
    page.write_text("```console\n$ genmaster workspace\n  The workspace holds 7 projects.\n```\n")
    monkeypatch.setattr(screens, "PAGES", [page])
    monkeypatch.setattr(screens, "ROOT", tmp_path)
    assert screens.problems(recorded) == ["page.md:   The workspace holds 7 projects."]


def test_a_page_quotes_enough_to_be_worth_the_check() -> None:
    lines = [line for page in screens.PAGES for shown in screens.quoted(page) for line in shown]
    assert len(lines) > 200
