"""The user-run live canary refuses unattended spending and rehearses at zero cost."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "live_canary.py"


def _run(tmp_path: Path, *args: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
    env = {
        "PATH": f"{Path(sys.executable).parent}:/usr/bin:/bin",
        "TMPDIR": str(tmp_path),
        "HOME": str(tmp_path),
        "TERM": "dumb",
    }
    return subprocess.run(
        [sys.executable, str(SCRIPT), *args],
        input=stdin,
        capture_output=True,
        text=True,
        env=env,
        cwd=tmp_path,
        timeout=120,
    )


def _workspaces(tmp_path: Path) -> list[Path]:
    return sorted(tmp_path.glob("genmaster-canary-*"))


def test_live_canary_refuses_without_the_explicit_opt_in(tmp_path: Path) -> None:
    result = _run(tmp_path)

    assert result.returncode == 2
    assert "--i-understand-this-spends" in result.stderr
    assert _workspaces(tmp_path) == []


def test_live_canary_refuses_without_a_terminal_before_any_command(tmp_path: Path) -> None:
    result = _run(tmp_path, "--i-understand-this-spends", stdin="spend\n")

    assert result.returncode == 2
    assert "terminal" in result.stderr
    assert _workspaces(tmp_path) == []


def test_rehearsal_sends_exactly_the_bounded_requests_after_typed_approval(
    tmp_path: Path,
) -> None:
    result = _run(tmp_path, "--rehearse", stdin="spend\n")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "3 requests" in result.stdout
    assert "no billing ceiling" in result.stdout
    [workspace] = _workspaces(tmp_path)
    calls = (workspace / "stub-calls.jsonl").read_text().splitlines()
    assert len(calls) == 3
    payloads = [json.loads(call) for call in calls]
    assert all(
        payload.get("max_tokens", payload.get("max_completion_tokens")) == 256
        for payload in payloads
    )
    assert "complete" in result.stdout
    assert any(workspace.rglob("exports/*.csv"))


def test_declined_rehearsal_sends_nothing(tmp_path: Path) -> None:
    result = _run(tmp_path, "--rehearse", stdin="no\n")

    assert result.returncode == 0, result.stdout + result.stderr
    assert "Nothing was sent" in result.stdout
    [workspace] = _workspaces(tmp_path)
    record = workspace / "stub-calls.jsonl"
    assert not record.exists() or record.read_text() == ""
