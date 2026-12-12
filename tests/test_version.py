from __future__ import annotations

import tomllib
from pathlib import Path


def test_package_versions_match_pyproject() -> None:
    from genmaster import __version__

    project = tomllib.loads(
        (Path(__file__).parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]

    assert __version__ == "0.1.0"
    assert project["version"] == "0.1.0"
    assert project["requires-python"] == ">=3.12"
    assert "google-genai==2.25.0" in project["dependencies"]
