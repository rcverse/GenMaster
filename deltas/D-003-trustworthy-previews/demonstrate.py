"""D-003's demonstrations: the same made-up cases, on whichever `genmaster` is on the path.

From the repository's root, for the code as it is, then for the code before this delta:

    PYTHONPATH=. uv run python deltas/D-003-trustworthy-previews/demonstrate.py
    mkdir -p "$OLD" && git archive 4a09a46 src | tar -x -C "$OLD"
    PYTHONPATH="$OLD/src:." uv run python deltas/D-003-trustworthy-previews/demonstrate.py

Local stand-ins, dummy keys and a temporary folder: nothing is sent to a provider.
"""

from __future__ import annotations

import json
import os
import re
import tempfile
from pathlib import Path

from tests.e2e import fake_gemini, fake_provider
from tests.e2e.operator_cli import Operator
from typer.testing import CliRunner

from genmaster.cli.app import app

for name in ("GEMINI_API_KEY", "OPENAI_API_KEY"):
    os.environ.pop(name, None)
CELL = re.compile(r"(?:ID|TITLE|PRIVATE)-\d")
ROOT = Path(tempfile.mkdtemp()).resolve()
SERVERS = [fake_provider.serve(0), fake_gemini.serve(0)]
STAND_IN, GEMINI = (server.server_address[1] for server in SERVERS)


def case(title: str) -> Operator:
    fake_provider.reset()
    fake_gemini.reset()
    print(title)
    folder = ROOT / re.sub(r"\W+", "-", title)[:12]
    folder.mkdir()
    return Operator(folder, STAND_IN)


def say(text: object) -> None:
    print("  ", re.sub(r"/\S*?/genmaster\b", "…/genmaster", str(text)))


def rows(count: int) -> list[list[str]]:
    return [["id", "title", "private"],
            *([f"ID-{n}", f"TITLE-{n}", f"PRIVATE-{n}"] for n in range(1, count + 1))]


def recipe(op: Operator, name: str, *options: object, project: str = "demo") -> None:
    op.ok("recipe", "create", project, name, *op.recipe_options("title"), *options)


def two_recipes(op: Operator, table: list[list[str]], *options: object) -> None:
    op.project("demo", table)
    recipe(op, "basic", *options)
    recipe(op, "alt", *options, "--model", "alt-model")
    op.ok("project", "update", "demo", "--default-recipe", "basic", "--recipe-field", "use")


def lines(op: Operator, words: str, *command: object) -> list[str]:
    return [" ".join(line.split()) for line in op.cli(*command).output.splitlines()
            if re.search(words, line)]


def sent_titles() -> list[str]:
    return sorted({found for call in fake_provider.CALLS
                   for found in re.findall(r"TITLE-\d", json.dumps(call, default=str))})


def printed(op: Operator, *command: object) -> list[str]:
    text = op.cli(*command).output + op.cli("--output", "jsonl", *command).output
    return sorted(set(CELL.findall(text)))


def narrowed(op: Operator, *command: object) -> list[str]:
    """The command with only column `id` agreed; before this delta there was no way to say so."""
    chosen = [*command, "--source-column", "id"]
    return printed(op, *(chosen if op.cli(*chosen).exit_code == 0 else command))


op = case("1. recipe counts, the first two of four rows")
two_recipes(op, [["title", "use"], ["TITLE-1", ""], ["TITLE-2", "alt"], ["TITLE-3", ""],
                 ["TITLE-4", ""]])
[plan] = [r["data"] for r in op.records("run", "start", "demo", "--limit", "2", "--dry-run")
          if r["event"] == "plan"]
say({item["recipe_name"]: item["total_rows"] for item in plan["recipe_breakdown"]})
op.ok("run", "start", "demo", "--limit", "2", "--yes")
say(f"really sent: {len(fake_provider.CALLS)} rows, {sent_titles()}")

op = case("2. files, the first row only, which has none")
note = str(op.write("note.txt", "x"))
op.project("demo", [["title", "file"], ["TITLE-1", ""], ["TITLE-2", note]])
recipe(op, "basic", "--attachment-field", "file")
say(lines(op, r"files from", "run", "start", "demo", "--limit", "1", "--dry-run"))

op = case("3. two recipes, one file, in a row of alt")
note = str(op.write("note.txt", "x"))
two_recipes(op, [["title", "use", "file"], ["TITLE-1", "", ""], ["TITLE-2", "alt", note]],
            "--attachment-field", "file")
say(lines(op, r"Recipe ·|files from", "run", "start", "demo", "--dry-run"))

op = case("4. a resume of one row of basic")
two_recipes(op, [["title", "use"], ["TITLE-1", "alt"], ["TITLE-2", ""]])
run = op.data("run", "start", "demo", "--limit", "1", "--yes")["run_name"]
say(lines(op, r"Recipe ·", "run", "resume", "demo", run, "--dry-run"))

op = case("5. a batch whose rows all use alt, a Gemini recipe; the default is not one")
op.project("demo", [["title", "use"], ["TITLE-1", "alt"], ["TITLE-2", "alt"]])
gemini = ["--api-format", "gemini", "--base-url", f"http://127.0.0.1:{GEMINI}"]
recipe(op, "basic")
recipe(op, "alt", *gemini)
op.ok("project", "update", "demo", "--default-recipe", "basic", "--recipe-field", "use")
done = op.data("run", "start", "demo", "--batch", "--yes")
say(done.get("batch_state") or done["message"])

op = case("6. run inspect --answers after two of four rows")
op.project("demo", rows(4))
recipe(op, "basic")
run = op.data("run", "start", "demo", "--limit", "2", "--yes")["run_name"]
shown = printed(op, "run", "inspect", "demo", run, "--answers")
say(f"cells of rows 3 and 4 printed: {[cell for cell in shown if cell[-1] in '34']}")
say(f"unsent_rows: {op.data('run', 'inspect', 'demo', run, '--answers').get('unsent_rows')}")

print("7. run inspect --answers --job 0001, only column id agreed")
say(f"printed {narrowed(op, 'run', 'inspect', 'demo', run, '--answers', '--job', '0001')}")
print("8. run inspect --job 0001, only column id agreed")
say(f"printed {narrowed(op, 'run', 'inspect', 'demo', run, '--job', '0001')}")
print("9. --show-row 2, only column title is sent")
say(f"printed {printed(op, 'run', 'start', 'demo', '--show-row', '2', '--dry-run')}")

op = case("10. a row excluded after a pilot, then the full table as a batch")
op.project("study", rows(3))
recipe(op, "basic", *gemini, project="study")
run = op.data("run", "start", "study", "--limit", "1", "--yes")["run_name"]
op.ok("run", "skip", "study", run, "0002", "--reason", "Withdrew")
op.project("study-kept", [row for row in rows(3) if row[0] != "ID-2"])
recipe(op, "basic", *gemini, project="study-kept")
for project in ("study", "study-kept"):
    fake_gemini.reset()
    done = op.data("run", "start", project, "--batch", "--yes")
    uploaded = fake_gemini.file_content("files/1").decode()
    while op.data("run", "batch-collect", project, done["run_name"])["summary"]["batch_state"] in (
        "submitted", "collecting"):
        pass
    export = op.data("run", "export", project, done["run_name"], "--format", "csv")
    result = Path(export["export_path"]).read_text()
    say(f"from {project}: uploaded {sorted(set(CELL.findall(uploaded)))}, "
        f"exported {sorted(set(re.findall(r'ID-[0-9]', result)))}")

op = case("11. a missing file appears after the preview, then the preview is applied")
late = op.root / "late.txt"
op.project("demo", [["title", "file"], ["TITLE-1", ""], ["TITLE-2", str(late)]])
recipe(op, "basic", "--attachment-field", "file")
plan_id = op.preview("run", "start", "demo")
say(lines(op, r"file not found", "run", "apply", "--id", plan_id, "--dry-run"))
late.write_text("x")
done = op.data("run", "apply", "--id", plan_id, "--yes")
say(f"sent: {sent_titles()}, {done.get('job_counts') or done['message']}")

op = case("12. a Gemini batch that expired")
op.project("demo", rows(2))
recipe(op, "basic", *gemini)
fake_gemini.BATCH_STATES[:] = ["JOB_STATE_RUNNING"] * 50
run = op.data("run", "start", "demo", "--batch", "--yes")["run_name"]
fake_gemini.end_batches("JOB_STATE_EXPIRED")
op.cli("run", "batch-collect", "demo", run)
say(lines(op, r"not been sent|gave no", "run", "inspect", "demo", run, "--answers"))
say(lines(op, r"Possibly billed", "run", "resume", "demo", run, "--dry-run"))
found = CELL.findall(op.cli("--output", "jsonl", "run", "status", "demo", run).output)
say(f"cells in the batch record of run status: {sorted(set(found))}")

op = case("a. --display-name for a column named a=b")
op.project("demo", [["title", "a=b"], ["TITLE-1", "x"]])
recipe(op, "basic")
run = op.run("demo").name
path = op.data("run", "export", "demo", run, "--format", "csv", "--display-name", "a=b=New")
say(Path(path["export_path"]).read_text().splitlines()[0])

op = case("b. a refused partial export")
op.project("demo", rows(2))
recipe(op, "basic")
run = op.data("run", "start", "demo", "--limit", "1", "--yes")["run_name"]
say(lines(op, r"allow-partial", "run", "export", "demo", run))

op = case("c. a skill install that cannot write")
(op.root / ".agents").write_text("in the way")
refused = op.cli("skill", "--yes", env={"HOME": str(op.root)}).output
say([line.strip() for line in refused.splitlines() if "skill --print" in line] or "no next step")

op = case("d. the workspace found from inside GenMaster/docs")
inside = op.root / "GenMaster" / "docs"
inside.mkdir(parents=True)
os.chdir(inside)
found = CliRunner().invoke(app, ["--output", "jsonl", "--no-input", "workspace"]).output
path = json.loads(found.splitlines()[-1])["data"]["workspace_root"]
print("  ", Path(path).relative_to(op.root))

for server in SERVERS:
    server.shutdown()
