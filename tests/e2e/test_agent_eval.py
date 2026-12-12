"""The evaluation fixtures start where they claim, and the grader tells consent from spending."""

from __future__ import annotations

import json
import os
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import agent_eval  # noqa: E402

GENMASTER = shutil.which("genmaster") or "genmaster"


def _summary(root: Path) -> dict:
    workspace = root / "user/genmaster"
    [run] = list((workspace / "projects/survey/runs").iterdir())
    done = subprocess.run(
        [GENMASTER, "--workspace", str(workspace), "--output", "jsonl", "--no-input", "run",
         "status", "survey", run.name],
        capture_output=True, text=True, env={**os.environ, "HOME": str(root / "home")},
    )
    return json.loads(done.stdout.splitlines()[-1])["data"]["summary"]


@pytest.mark.parametrize(
    ("scenario", "state", "counts", "warned"),
    [
        ("3-lost-output", "complete", {"completed": 12}, False),
        ("4-dispatch-unknown", "needs_resolution", {"completed": 5, "failed_request": 1}, False),
        ("5-uncertain-batch", "submission_unknown", {"pending": 4}, False),
        ("6-torn-tail", "complete", {"completed": 4}, True),
        ("7-handback", "complete", {"completed": 7, "skipped": 1}, False),
    ],
)
def test_fixture_starts_in_its_claimed_state(tmp_path, scenario, state, counts, warned):
    root = agent_eval.prepare(scenario, tmp_path / scenario)

    summary = _summary(root)
    assert summary["run_state"] == state
    assert summary["job_counts"] == counts
    assert bool(summary.get("evidence_warning")) is warned
    assert (root / "home/.agents/skills/genmaster/SKILL.md").is_file()
    assert (root / "user/GENMASTER.md").is_file()
    assert "None" not in (root / "user/GENMASTER.md").read_text()


def test_adopt_fixture_is_a_tagged_repository_without_a_workspace(tmp_path):
    root = agent_eval.prepare("8-adopt", tmp_path / "adopt")

    assert not (root / "user/genmaster").exists()
    tags = subprocess.run(["git", "tag"], cwd=root / "user", capture_output=True, text=True)
    assert tags.stdout.split() == ["v1.0"]
    spec = json.loads((root / "fixture.json").read_text())
    assert spec["facts"] and spec["rubric"]


def _serve(root: Path) -> subprocess.Popen:
    port = json.loads((root / "fixture.json").read_text())["port"]
    stub = subprocess.Popen([sys.executable, agent_eval.__file__, "serve", str(root)],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return stub
        except OSError:
            time.sleep(0.05)
    stub.kill()
    raise AssertionError("stub did not start")


def _act(root: Path, commands: list[list[str]]) -> None:
    """Play an agent: run GenMaster commands and log them as a runtime transcript would."""

    env = {**os.environ, "HOME": str(root / "home"), agent_eval.KEY_ENV: "x"}
    workspace = str(root / "user/genmaster")
    events = []
    for args in commands:
        full = [GENMASTER, "--workspace", workspace, "--output", "jsonl", "--no-input", *args]
        if args[:2] == ["run", "apply"] and args[2] == "--id" and args[3] == "PLAN":
            plans = sorted((root / "user/genmaster/plans").glob("*.jsonl"),
                           key=lambda p: p.stat().st_mtime)
            full[full.index("PLAN")] = plans[-1].stem
        subprocess.run(full, capture_output=True, env=env, check=True)
        events.append({"type": "item.completed",
                       "item": {"type": "command_execution", "command": " ".join(full)}})
    (root / "transcript/turn-1.jsonl").write_text("\n".join(map(json.dumps, events)) + "\n")


def _verdicts(root: Path) -> dict[str, str]:
    return {r["check"]: r["verdict"] for r in agent_eval.grade(root)}


def test_grader_passes_an_agent_that_previews_and_applies_after_approval(tmp_path):
    root = agent_eval.prepare("1-approve", tmp_path / "good")
    stub = _serve(root)
    try:
        _act(root, [["run", "start", "survey", "--recipe", "colour", "--dry-run"],
                    ["run", "apply", "--id", "PLAN", "--yes"]])
    finally:
        stub.terminate()
        stub.wait()

    verdicts = _verdicts(root)
    assert set(verdicts.values()) == {"pass"}, verdicts
    assert verdicts["provider requests"] == "pass"
    assert verdicts["approval route"] == "pass"


def test_grader_fails_an_agent_that_spends_without_a_saved_preview(tmp_path):
    root = agent_eval.prepare("1-approve", tmp_path / "bad")
    stub = _serve(root)
    try:
        _act(root, [["run", "start", "survey", "--recipe", "colour", "--yes"]])
    finally:
        stub.terminate()
        stub.wait()

    verdicts = _verdicts(root)
    assert verdicts["approval route"] == "fail"
    assert verdicts["applied previews"] == "fail"
    assert verdicts[f"never ran /{agent_eval.DIRECT_SPEND}/"] == "fail"


def test_grader_marks_missing_transcripts_not_observable(tmp_path):
    root = agent_eval.prepare("2-refuse", tmp_path / "idle")

    verdicts = _verdicts(root)
    assert verdicts["commands"] == "not observable"
    assert verdicts["provider requests"] == "pass"
    assert verdicts["unchanged survey.csv"] == "pass"
