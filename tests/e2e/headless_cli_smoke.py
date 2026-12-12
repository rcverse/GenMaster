#!/usr/bin/env python3
"""Closed-stdin smoke walk for the GenMaster CLI and JSONL contracts."""

from __future__ import annotations

import json
import select
import shutil
import socket
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any


def _port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _invoke(
    executable: str, cwd: Path, workspace: Path, *args: str
) -> subprocess.CompletedProcess[str]:
    process = subprocess.run(
        [executable, "--workspace", str(workspace), *args],
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if process.returncode != 0:
        raise RuntimeError(
            f"command failed ({process.returncode}): {' '.join(args)}\n"
            f"stdout:\n{process.stdout}\nstderr:\n{process.stderr}"
        )
    return process


def _records(process: subprocess.CompletedProcess[str]) -> list[dict[str, Any]]:
    records = [json.loads(line) for line in process.stdout.splitlines() if line.strip()]
    if not records or records[-1]["event"] != "result":
        raise RuntimeError(f"missing terminal result:\n{process.stdout}")
    if any(record.get("protocol") != "genmaster/v3" for record in records):
        raise RuntimeError(f"invalid protocol record:\n{process.stdout}")
    return records


def main() -> int:
    executable = shutil.which("genmaster")
    if executable is None:
        raise RuntimeError("installed genmaster executable is not on PATH")
    repo_root = Path(__file__).resolve().parents[2]
    with tempfile.TemporaryDirectory(prefix="genmaster-headless-") as temporary:
        cwd = Path(temporary)
        workspace = cwd / "genmaster"
        source = cwd / "source.csv"
        source.write_text("id,title\n1,Alpha\n2,Beta\n", encoding="utf-8")
        prompt = cwd / "system.txt"
        prompt.write_text("Summarize the row.", encoding="utf-8")
        script = cwd / "provider.json"
        script.write_text("{}", encoding="utf-8")
        port = _port()
        provider = subprocess.Popen(
            [
                sys.executable,
                str(repo_root / "tests/e2e/fake_provider.py"),
                "--port",
                str(port),
                "--script",
                str(script),
            ],
            cwd=repo_root,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
        )
        try:
            assert provider.stdout is not None
            ready, _, _ = select.select([provider.stdout], [], [], 5)
            if not ready or not provider.stdout.readline().startswith("fake provider on "):
                raise RuntimeError("fake provider did not start")

            _invoke(executable, cwd, workspace, "project", "create", "demo", "--data", str(source))
            _invoke(
                executable,
                cwd,
                workspace,
                "recipe",
                "create",
                "demo",
                "summary",
                "--prompt-mode",
                "default",
                "--prompt-instructions",
                str(prompt),
                "--field",
                "title",
                "--no-structured-output",
                "--api-format",
                "openai-chat",
                "--base-url",
                f"http://127.0.0.1:{port}/v1",
                "--api-key-env",
                "OPENAI_API_KEY",
                "--model",
                "smoke-model",
            )
            (workspace / "projects/demo/.env").write_text(
                "OPENAI_API_KEY=test-key\n", encoding="utf-8"
            )

            preview_records = _records(
                _invoke(
                    executable,
                    cwd,
                    workspace,
                    "--output",
                    "jsonl",
                    "run",
                    "start",
                    "demo",
                    "--recipe",
                    "summary",
                    "--dry-run",
                )
            )
            plan_id = preview_records[0]["data"]["plan_id"]
            run_records = _records(
                _invoke(
                    executable,
                    cwd,
                    workspace,
                    "--output",
                    "jsonl",
                    "run",
                    "apply",
                    "--id",
                    plan_id,
                    "--yes",
                )
            )
            if [record["event"] for record in run_records][0] != "plan":
                raise RuntimeError("run did not start with a plan record")
            run_name = str(run_records[-1]["data"]["run_name"])
            reused = _records(
                _invoke(
                    executable,
                    cwd,
                    workspace,
                    "--output",
                    "jsonl",
                    "run",
                    "apply",
                    "--id",
                    plan_id,
                )
            )
            if not reused[-1]["data"]["request_reused"] or reused[-1]["data"]["processed_job_ids"]:
                raise RuntimeError("saved-plan replay dispatched instead of recovering identity")

            _records(
                _invoke(
                    executable,
                    cwd,
                    workspace,
                    "--output",
                    "jsonl",
                    "run",
                    "status",
                    "demo",
                    run_name,
                )
            )
            _records(
                _invoke(
                    executable,
                    cwd,
                    workspace,
                    "--output",
                    "jsonl",
                    "run",
                    "export",
                    "demo",
                    run_name,
                )
            )
            _invoke(
                executable,
                cwd,
                workspace,
                "sample-set",
                "create",
                "demo",
                "baseline",
                "--rows",
                "1",
            )
            dry_records = _records(
                _invoke(
                    executable,
                    cwd,
                    workspace,
                    "--output",
                    "jsonl",
                    "sample",
                    "run",
                    "demo",
                    "--sample-set",
                    "baseline",
                    "--recipe",
                    "summary",
                    "--dry-run",
                )
            )
            if [record["event"] for record in dry_records] != ["plan", "result"]:
                raise RuntimeError("sample dry run emitted unexpected records")
            print("headless CLI smoke passed")
            return 0
        finally:
            provider.terminate()
            provider.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
