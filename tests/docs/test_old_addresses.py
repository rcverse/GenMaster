"""Addresses that released READMEs, the agent entry page and error messages link to still work."""

import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
# Linked from the READMEs of 0.1.0 and 0.2.0, which stay on PyPI, and from docs/for-agents.md.
REFERENCE = [
    "agent-skill",
    "batch-advancement-and-waiting",
    "exit-status",
    "generation-parameter-contract",
    "job-status-and-dispatch-ownership",
    "operating-runs",
    "per-row-recipes",
    "resume-selection-and-creation-identity",
    "run-evidence",
    "saved-previews-and-plan-application",
]
GUIDE = ["quick-start", "the-job-step-by-step", "settings-and-your-provider"]


def _anchors(page: str) -> set[str]:
    headings = re.findall(r"^#+ (.+)$", (ROOT / "docs" / page).read_text(), re.MULTILINE)
    return {re.sub(r"[^\w\- ]", "", h.lower()).strip().replace(" ", "-") for h in headings}


@pytest.mark.parametrize(
    ("page", "expected"), [("cli-reference.md", REFERENCE), ("guide.md", GUIDE)]
)
def test_linked_headings_remain(page: str, expected: list[str]) -> None:
    assert not set(expected) - _anchors(page)


def test_entry_pages_keep_their_paths() -> None:
    for page in ["for-agents.md", "tutorial.md", "guide.md", "cli-reference.md"]:
        assert (ROOT / "docs" / page).is_file()
