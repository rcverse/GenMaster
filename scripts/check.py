"""Run the trusted check, with its parts at once: tests, lint, types and the website.

    uv run python scripts/check.py              # everything
    uv run python scripts/check.py tests/cli    # these tests, with lint and types

It prints one line for each part and what failed, and exits 1 when any part failed. Each part's
whole output is in the folder that the last line names.
"""

import subprocess
import sys
import tempfile
import time
from pathlib import Path

# One worker for each core. Sixteen on ten cores made timing tests fail.
TESTS = ["pytest", "-n", "auto", "--dist", "worksteal", "-q", "--durations=10"]
SITE = ["--locked", "--group", "docs", "python", "site/docs/build.py"]


def main(chosen: list[str]) -> int:
    parts = {"tests": [*TESTS, *chosen], "lint": ["ruff", "check"], "types": ["pyright"]}
    if not chosen:
        parts["website"] = SITE
    folder = Path(tempfile.mkdtemp(prefix="genmaster-check-"))
    start = time.monotonic()
    running = {}
    for name, command in parts.items():
        with (folder / f"{name}.txt").open("w") as out:
            running[name] = subprocess.Popen(["uv", "run", *command], stdout=out, stderr=out)
    failed = False
    for name, process in running.items():
        failed |= process.wait() != 0
        lines = (folder / f"{name}.txt").read_text().rstrip().splitlines() or ["no output"]
        print(f"{name}: {'FAILED' if process.returncode else 'passed'} · {lines[-1].strip()}")
        if process.returncode:
            told = [line for line in lines if line.startswith(("FAILED", "ERROR"))]
            print("\n".join(f"  {line}" for line in told or lines[-15:]))
    print(f"{time.monotonic() - start:.0f} s · {folder}")
    return int(failed)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
