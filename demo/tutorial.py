"""Rehearse the four-plus-eight tutorial using render.sh's loopback server."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path

binary, port = sys.argv[1:]
endpoint = f"http://127.0.0.1:{int(port)}"
assets = Path(__file__).resolve().parents[1] / "docs/assets"
folder = Path(tempfile.mkdtemp(prefix="genmaster-tutorial-"))


def gm(*args):
    result = subprocess.run(
        [
            binary,
            "--workspace",
            str(folder / "genmaster"),
            "--output",
            "jsonl",
            "--no-input",
            *args,
        ],
        cwd=folder,
        text=True,
        stdout=subprocess.PIPE,
        check=True,
    )
    records = result.stdout.splitlines()
    return json.loads(records[0] if "--dry-run" in args else records[-1])["data"]


def apply(plan):
    targets = [config["base_url"] for config in plan["generations"].values()]
    if targets != [endpoint]:
        raise ValueError("Expected the local demo server")
    return gm("run", "apply", "--id", plan["plan_id"], "--yes")


gm("project", "create", "review", "--data", str(assets / "abstracts.csv"))
gm(
    "recipe",
    "create",
    "review",
    "v2",
    "--prompt-mode",
    "default",
    "--prompt-instructions",
    str(assets / "screen-v2.txt"),
    "--field",
    "title",
    "--field",
    "abstract",
    "--structured-output",
    "--schema",
    str(assets / "schema.json"),
    "--api-format",
    "gemini",
    "--model",
    "gemini-3.1-flash-lite",
    "--base-url",
    endpoint,
    "--api-key-env",
    "GEMINI_API_KEY",
    "--concurrency",
    "2",
)
pilot = gm("run", "start", "review", "--recipe", "v2", "--limit", "4", "--dry-run")
assert pilot["invocation_job_count"] == 4
first = apply(pilot)
run = first["run_name"]
print(run, first["job_counts"])
gm("run", "inspect", "review", run, "--job", "0004")
rest = gm("run", "resume", "review", run, "--scope", "pending", "--dry-run")
assert len(rest["target_job_ids"]) == 8
complete = apply(rest)
assert complete["job_counts"] == {"completed": 12}
print(run, complete["job_counts"])
print(gm("run", "export", "review", run)["export_path"])
