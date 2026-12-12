#!/usr/bin/env python3
"""User-run live canary: three real, billed Gemini requests through GenMaster's preview route.

Run it yourself, in a terminal, with your own key already in the environment:

    uv run python scripts/live_canary.py --i-understand-this-spends

It creates a fresh workspace under the system temporary directory, previews a run of three
fixed rows with `run start --dry-run`, shows what will be sent and where, and applies the saved
preview with `run apply --id ID --yes` only after you type `spend`. It refuses to run without
the opt-in flag or without a terminal, so no agent or script can approve it for you.

What it bounds: the request count (three rows, synchronous, no automatic retries, concurrency
one) and the output per request (`max_output_tokens` 256), with the model's lowest accepted
thinking level. What it does not bound: input tokens, thinking tokens, or the provider's
prices. It claims no billing ceiling. It never reads the key; GenMaster checks only that the
named variable is set.

Rehearse the same route at zero cost first, against the repository's local stub:

    uv run python scripts/live_canary.py --rehearse
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from genmaster.project.models import DEFAULT_MODEL

ROOT = Path(__file__).resolve().parents[1]
STUB = ROOT / "tests" / "e2e" / "fake_provider.py"
ROWS = [
    ("1", "The kite was red against the sky."),
    ("2", "She painted the door green."),
    ("3", "A yellow taxi waited outside."),
]
MAX_OUTPUT_TOKENS = 256
# gemini-3.8-flash, the default model, rejects `minimal`; `low` is its lowest level
# (per-model table in docs/cli-reference.md, "Generation parameter contract").
THINKING_LEVEL = "low"
STUB_KEY_ENV = "CANARY_STUB_KEY"


def _refuse(message: str) -> int:
    print(f"live_canary: refused. {message}", file=sys.stderr)
    return 2


class GenMaster:
    def __init__(self, executable: str, workspace: Path, env: dict[str, str]) -> None:
        self.base = [executable, "--workspace", str(workspace), "--output", "jsonl", "--no-input"]
        self.env = env

    def __call__(self, *args: str) -> list[dict[str, Any]]:
        done = subprocess.run(
            [*self.base, *args], capture_output=True, text=True, env=self.env, check=False
        )
        records = [json.loads(line) for line in done.stdout.splitlines() if line.strip()]
        if done.returncode != 0 or not records or records[-1]["event"] == "error":
            detail = records[-1]["data"]["message"] if records else done.stderr.strip()
            raise SystemExit(f"live_canary: `genmaster {' '.join(args)}` failed: {detail}")
        return records


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _start_stub(record: Path) -> tuple[subprocess.Popen[bytes], str]:
    port = _free_port()
    stub = subprocess.Popen(
        [sys.executable, str(STUB), "--port", str(port), "--record", str(record)],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            socket.create_connection(("127.0.0.1", port), timeout=0.2).close()
            return stub, f"http://127.0.0.1:{port}/v1"
        except OSError:
            time.sleep(0.05)
    stub.terminate()
    raise SystemExit("live_canary: the local stub did not start.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--i-understand-this-spends", dest="opt_in", action="store_true")
    parser.add_argument("--rehearse", action="store_true", help="Use the local stub; free.")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--api-key-env", default="GEMINI_API_KEY")
    args = parser.parse_args(argv)

    if not args.rehearse:
        if not args.opt_in:
            return _refuse("A live canary spends money; pass --i-understand-this-spends.")
        if not (sys.stdin.isatty() and sys.stdout.isatty()):
            return _refuse("A live canary needs a terminal so that you, not a script, approve it.")
    executable = shutil.which("genmaster")
    if executable is None:
        return _refuse("`genmaster` is not on PATH; run this through `uv run`.")

    home = Path(tempfile.mkdtemp(prefix="genmaster-canary-"))
    print(f"Workspace and evidence: {home}")
    (home / "rows.csv").write_text("id,text\n" + "".join(f'{i},"{t}"\n' for i, t in ROWS))
    (home / "system.txt").write_text("Name the colour mentioned in the text, in one word.\n")
    env = dict(os.environ)
    stub = None
    try:
        if args.rehearse:
            stub, base_url = _start_stub(home / "stub-calls.jsonl")
            env[STUB_KEY_ENV] = "local-stub-only"
            provider = [
                "--api-format", "openai-chat", "--base-url", base_url,
                "--model", "local-model", "--api-key-env", STUB_KEY_ENV,
            ]
            destination = f"the local stub at {base_url} (free)"
        else:
            provider = [
                "--api-format", "gemini", "--model", args.model,
                "--api-key-env", args.api_key_env, "--thinking-level", THINKING_LEVEL,
            ]
            destination = "Google's Gemini API, billed to the account that owns your key"
        genmaster = GenMaster(executable, home / "genmaster", env)
        genmaster("project", "create", "canary", "--data", str(home / "rows.csv"))
        genmaster(
            "recipe", "create", "canary", "probe", "--prompt-mode", "default",
            "--prompt-instructions", str(home / "system.txt"), "--field", "text",
            "--no-structured-output", "--max-output-tokens", str(MAX_OUTPUT_TOKENS),
            "--concurrency", "1", "--retry-count", "0", *provider,
        )
        plan = genmaster("run", "start", "canary", "--recipe", "probe", "--dry-run")[0]["data"]
        [recipe] = plan["recipes"]
        generation = recipe["generation"]
        if not recipe["credential_configured"]:
            print(f"{generation['api_key_env']} is not set in this shell. Set it and run again;")
            print("the canary never reads its value. Nothing was sent.")
            return 1
        if plan["invocation_job_count"] != len(ROWS):
            raise SystemExit("live_canary: the preview does not match the three fixed rows.")

        count = plan["invocation_job_count"]
        print(f"\nPreview {plan['plan_id']}: {count} requests to {destination}.")
        thinking = generation["thinking_level"] or "the model default"
        print(f"Model {generation['model']}, thinking level {thinking},")
        limit = generation["max_output_tokens"]
        print(f"at most {limit} output tokens each, no automatic retries.")
        fields = ", ".join(recipe["selected_fields"])
        print(f"Sent per request: the prompt and one row's field(s): {fields}.")
        for row_id, text in ROWS:
            print(f"  row {row_id}: {text}")
        print("Input and thinking tokens are not bounded; there is no billing ceiling.")
        if input("\nType 'spend' to send these requests: ").strip() != "spend":
            print("Nothing was sent.")
            return 0

        result = genmaster("run", "apply", "--id", plan["plan_id"], "--yes")[-1]["data"]
        run_name = result["run_name"]
        status = genmaster("run", "status", "canary", run_name)[-1]["data"]["summary"]
        print(f"\nRun {run_name}: {status['run_state']}, job counts {status['job_counts']}.")
        if status["run_state"] == "complete":
            export = genmaster("run", "export", "canary", run_name, "--format", "csv")
            print(f"Answers: {export[-1]['data']['export_path']}")
        else:
            print("Not every request completed; inspect the run before trusting anything.")
        return 0
    finally:
        if stub is not None:
            stub.terminate()
            stub.wait(timeout=5)


if __name__ == "__main__":
    raise SystemExit(main())
