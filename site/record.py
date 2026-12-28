"""Record every demo on the page with GenMaster itself, against a loopback stand-in. Spends nothing.

Usage (from the repository root): uv run python site/record.py
Writes data/recorded.json: agent commands, guided setup, the four recipe steps and the comparison.
"""

import csv
import json
import os
import pty
import re
import select
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tests._terminal import screen  # noqa: E402

HERE = Path(__file__).resolve().parent
DEMO = HERE.parent / "demo"
SCRIPTED = json.loads((HERE / "data/scripted.json").read_text())
ANSWERS = {(r["version"], r["id"]): r["answer"] for r in map(json.loads, (DEMO / "answers.jsonl").read_text().splitlines())}
with (DEMO / "data/abstracts.csv").open(newline="") as fh:
    PAPERS = list(csv.DictReader(fh))
MODEL, KEY = "gemini-helium", {"GEMINI_API_KEY": "demo-key"}
seen = []
trouble = None  # set while recording a run that goes wrong: papers that have already failed once
stop_now = threading.Event()


class StandIn(BaseHTTPRequestHandler):
    """Answers in Gemini's format from the scripted answers, and accepts file uploads."""

    def log_message(self, *args):
        pass

    def reply(self, body, **headers):
        raw = json.dumps(body).encode()
        self.send_response(200)
        for name, value in {"Content-Type": "application/json", "Content-Length": str(len(raw)), **headers}.items():
            self.send_header(name.replace("_", "-"), value)
        self.end_headers()
        self.wfile.write(raw)

    def do_DELETE(self):
        self.reply({})

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get("Content-Length", 0)))
        if "upload" in self.path:
            here = f"http://127.0.0.1:{server.server_port}"
            if "start" in self.headers.get("X-Goog-Upload-Command", ""):
                return self.reply({}, X_Goog_Upload_Status="active", X_Goog_Upload_URL=f"{here}/upload/one")
            return self.reply({"file": {"name": "files/one", "uri": f"{here}/files/one", "mimeType": "application/pdf", "state": "ACTIVE"}},
                              X_Goog_Upload_Status="final")
        payload = json.loads(body)
        text = json.dumps(payload, ensure_ascii=False)
        paper = next(p for p in PAPERS if json.dumps(p["abstract"], ensure_ascii=False)[1:-1] in text)["id"]
        has_file = "files/one" in text
        seen.append({"paper": paper, "file": has_file, "payload": payload})
        if trouble is not None:
            time.sleep(0.25)
            if paper == "10":  # a slow answer, during which the run is stopped
                stop_now.set()
                time.sleep(3)
            if paper in ("4", "6", "9") and paper not in trouble:
                trouble.add(paper)
                if paper == "4":  # the provider is busy
                    raw = json.dumps({"error": {"code": 429, "message": "Too many requests", "status": "RESOURCE_EXHAUSTED"}}).encode()
                    self.send_response(429)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    return self.wfile.write(raw)
                if paper == "9":  # the connection drops before any reply
                    self.close_connection = True
                    return self.connection.close()
                return self.answer(json.dumps(SCRIPTED["wrong_format"][paper]))
        if "response_format" not in payload:
            answer = SCRIPTED["free_text_with_pdf" if has_file else "free_text"][paper]
        elif has_file:
            answer = json.dumps(SCRIPTED["with_pdf"][paper])
        else:
            answer = json.dumps(ANSWERS["v2" if "Answer maybe when" in text else "v1", paper])
        self.answer(answer)

    def answer(self, answer):
        seen[-1]["answer"] = answer
        self.reply({"id": "demo", "model": "demo", "status": "completed",
                    "steps": [{"type": "model_output", "content": [{"type": "text", "text": answer}]}],
                    "usage": {"total_input_tokens": 60, "total_output_tokens": 12, "total_thought_tokens": 0}})


server = ThreadingHTTPServer(("127.0.0.1", 0), StandIn)
threading.Thread(target=server.serve_forever, daemon=True).start()
URL = f"http://127.0.0.1:{server.server_port}"
BINARY = str(Path(sys.executable).parent / "genmaster")


def folder(name):
    root = Path(tempfile.mkdtemp(prefix="gm-page-")) / name
    root.mkdir()
    shutil.copy(DEMO / "data/abstracts.csv", root)
    shutil.copy(DEMO / "prompts/screen-v2.txt", root / "prompt.txt")
    shutil.copy(DEMO / "schema.json", root)
    return root


def run(root, *args):
    done = subprocess.run([BINARY, "--workspace", "./genmaster", "--output", "jsonl", "--no-input", *args],
                          cwd=root, env={**os.environ, **KEY}, capture_output=True, text=True)
    if done.returncode:
        sys.exit(f"{args}\n{done.stdout}{done.stderr}")
    return [json.loads(line) for line in done.stdout.splitlines() if line.strip()]


def shown(args):
    """The command as typed, without the stand-in's address."""
    return re.sub(r" --base-url \S+", "", " ".join(args))


COMMON = ["--api-format", "gemini", "--model", MODEL, "--api-key-env", "GEMINI_API_KEY", "--base-url", URL]
STRUCTURED = ["--structured-output", "--schema", "schema.json"]
out = {"commands": {}}

# What the agent runs: a project, a recipe, a preview of four papers, then sending them.
root = folder("caffeine-review")
for name, args in {
    "project": ["project", "create", "caffeine-review", "--data", "abstracts.csv"],
    "recipe": ["recipe", "create", "caffeine-review", "paper-screener", "--prompt-mode", "default", "--prompt-instructions", "prompt.txt",
               "--field", "title", "--field", "abstract", *STRUCTURED, *COMMON],
    "preview": ["run", "start", "caffeine-review", "--recipe", "paper-screener", "--limit", "4", "--dry-run"],
}.items():
    out["commands"][name], out[name] = shown(args), run(root, *args)
plan = next(e for e in out["preview"] if "plan_id" in e.get("data", {}))["data"]["plan_id"]
out["plan_id"], out["commands"]["apply"] = plan, f"run apply --id {plan} --yes"
out["apply"] = run(root, "run", "apply", "--id", plan, "--yes")

# The full run: the pilot's responses were right, so the same run carries on with the other papers.
pilot_run = next(e["data"]["run_name"] for e in reversed(out["apply"]) if "run_name" in e.get("data", {}))
args = ["run", "resume", "caffeine-review", pilot_run, "--scope", "pending", "--dry-run"]
out["commands"]["rest"], out["rest"] = shown(args), run(root, *args)
rest = next(e for e in out["rest"] if "plan_id" in e.get("data", {}))["data"]["plan_id"]
out["commands"]["apply_rest"], out["apply_rest"] = f"run apply --id {rest} --yes", run(root, "run", "apply", "--id", rest, "--yes")
out["commands"]["export"], out["export"] = f"run export caffeine-review {pilot_run}", run(root, "run", "export", "caffeine-review", pilot_run)

# A run that goes wrong in four ways, then is resumed.
bad = folder("caffeine-review")
run(bad, "project", "create", "caffeine-review", "--data", "abstracts.csv")
run(bad, "recipe", "create", "caffeine-review", "paper-screener", "--prompt-mode", "default", "--prompt-instructions", "prompt.txt",
    "--field", "title", "--field", "abstract", "--concurrency", "1", *STRUCTURED, *COMMON)
trouble = set()
FLAGS = [BINARY, "--workspace", "./genmaster", "--output", "jsonl", "--no-input"]
going = subprocess.Popen([*FLAGS, "run", "start", "caffeine-review", "--recipe", "paper-screener", "--yes"], cwd=bad, env={**os.environ, **KEY},
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
assert stop_now.wait(40)
bad_run = next((bad / "genmaster/projects/caffeine-review/runs").iterdir()).name
run(bad, "run", "stop", "caffeine-review", bad_run)
going.communicate(timeout=40)
where = bad / "genmaster/projects/caffeine-review/runs" / bad_run
out["trouble"] = {"run": bad_run, "stopped": run(bad, "run", "status", "caffeine-review", bad_run)}
first_events = len((where / "events.jsonl").read_text().splitlines())
out["trouble"]["preview"] = run(bad, "run", "resume", "caffeine-review", bad_run, "--scope", "unfinished", "--dry-run")
again = next(e for e in out["trouble"]["preview"] if "plan_id" in e.get("data", {}))["data"]["plan_id"]
run(bad, "run", "apply", "--id", again, "--yes")
out["trouble"]["resumed"] = run(bad, "run", "status", "caffeine-review", bad_run)
events = [json.loads(line) for line in (where / "events.jsonl").read_text().splitlines()]
out["trouble"]["manifest"] = json.loads((where / "run.json").read_text())
out["trouble"]["files"] = sorted(str(p.relative_to(where)) for p in where.rglob("*") if p.is_file() and not p.name.startswith("."))
out["trouble"]["events"] = [{k: e.get(k) for k in ("seq", "event", "recorded_at", "job_id", "attempt_id", "data")} for e in events if e["event"] != "prepared"]
out["trouble"]["first_events"] = first_events
trouble = None

# The comparison: the recipe the page introduces, and one with stricter criteria, on all twelve papers.
root = folder("caffeine-review")
shutil.copy(DEMO / "prompts/screen-v1.txt", root / "prompt_v1.md")
shutil.copy(DEMO / "prompts/screen-v2.txt", root / "prompt_v2.md")
run(root, "project", "create", "caffeine-review", "--data", "abstracts.csv")
run(root, "recipe", "create", "caffeine-review", "stricter-screener", "--prompt-mode", "default", "--prompt-instructions", "prompt_v2.md",
    "--field", "title", "--field", "abstract", *STRUCTURED, *COMMON)
run(root, "recipe", "create", "caffeine-review", "paper-screener", "--prompt-mode", "default", "--prompt-instructions", "prompt_v1.md",
    "--field", "title", "--field", "abstract", *STRUCTURED, *COMMON)
run(root, "sample-set", "create", "caffeine-review", "all", "--percent", "100")
out["compare_events"] = run(root, "sample", "run", "caffeine-review", "--sample-set", "all", "--recipe", "paper-screener", "--recipe", "stricter-screener", "--yes")
import openpyxl  # noqa: E402  GenMaster's own dependency

book = max(root.rglob("*.xlsx"), key=lambda p: p.stat().st_mtime)
out["compare"] = [[str(c) if c is not None else "" for c in row] for row in openpyxl.load_workbook(book).worksheets[0].iter_rows(values_only=True)]
out["compare_sheets"] = openpyxl.load_workbook(book).sheetnames

# The four recipe steps, on three papers. One of them has its full text as a PDF.
steps_root = folder("steps")
TEXT = ["Caffeine and attention in shift workers", "", "An invented paper, made for GenMaster's home page.", "",
        "Methods. We followed 1,204 shift workers for two years.", "A matched group of 402 workers had no caffeine.", "",
        "Results. The caffeine group had fewer attention lapses on night shifts."]
stream = "BT /F1 12 Tf 60 760 Td 18 TL " + " ".join(f"({line}) Tj T*" for line in TEXT) + " ET"
objects = ["<</Type/Catalog/Pages 2 0 R>>", "<</Type/Pages/Kids[3 0 R]/Count 1>>",
           "<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents 4 0 R/Resources<</Font<</F1 5 0 R>>>>>>",
           f"<</Length {len(stream)}>>stream\n{stream}\nendstream", "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
pdf, offsets = "%PDF-1.4\n", []
for i, obj in enumerate(objects, 1):
    offsets.append(len(pdf))
    pdf += f"{i} 0 obj{obj}endobj\n"
start = len(pdf)
pdf += f"xref\n0 {len(objects) + 1}\n0000000000 65535 f \n" + "".join(f"{o:010d} 00000 n \n" for o in offsets)
pdf += f"trailer<</Size {len(objects) + 1}/Root 1 0 R>>\nstartxref\n{start}\n%%EOF\n"
(steps_root / "papers").mkdir()
paper_pdf = steps_root / "papers/08-shift-workers.pdf"
paper_pdf.write_text(pdf, encoding="latin1")
with (steps_root / "papers.csv").open("w", newline="") as fh:
    writer = csv.writer(fh)
    writer.writerow(["id", "title", "abstract", "paper"])
    for p in PAPERS:
        if p["id"] in ("1", "3", "8"):
            writer.writerow([p["id"], p["title"], p["abstract"], paper_pdf if p["id"] == "8" else ""])
run(steps_root, "project", "create", "steps", "--data", "papers.csv")
FIELDS = ["--field", "title", "--field", "abstract"]
out["steps"] = []
ASK = ["--prompt-mode", "default", "--prompt-instructions", "prompt.txt"]
OWN = ["--prompt-mode", "customized", "--prompt-user", "prompt.txt"]
# The first three steps share one prompt; the last puts the data inside it.
PROMPTS = {"ask": HERE / "data/ask.txt", "files": HERE / "data/ask.txt", "schema": HERE / "data/ask.txt", "template": HERE / "data/template.txt"}
PAPER = ["--attachment-field", "paper"]
for name, args in {
    "ask": [*ASK, *FIELDS, "--no-structured-output"],
    "files": [*ASK, *FIELDS, *PAPER, "--no-structured-output"],
    "schema": [*ASK, *FIELDS, *PAPER, *STRUCTURED],
    "template": [*OWN, *FIELDS, *PAPER, *STRUCTURED, "--thinking-level", "high", "--extra-body", '{"service_tier": "priority"}'],
}.items():
    shutil.copy(PROMPTS[name], steps_root / "prompt.txt")
    run(steps_root, "recipe", "create", "steps", name, *args, *COMMON)
    before = len(seen)
    done = run(steps_root, "run", "start", "steps", "--recipe", name, "--yes")
    run_name = next(e["data"]["run_name"] for e in reversed(done) if "run_name" in e.get("data", {}))
    run(steps_root, "run", "export", "steps", run_name, "--format", "csv")
    exported = max(steps_root.rglob("exports/*.csv"), key=lambda p: p.stat().st_mtime)
    with exported.open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    out["steps"].append({"name": name, "recipe": shown(args), "sent": seen[before:], "rows": rows})
    time.sleep(0.05)

# Two recipes in one run: a column of the spreadsheet names the recipe for a row, and blank rows use the default.
mixed = folder("mixed")
shutil.copy(HERE / "data/ask.txt", mixed / "prompt.txt")
(mixed / "papers").mkdir()
shutil.copy(paper_pdf, mixed / "papers")
with (mixed / "papers.csv").open("w", newline="") as fh:
    writer = csv.writer(fh)
    writer.writerow(["id", "title", "abstract", "paper", "recipe"])
    for p in PAPERS:
        if p["id"] in ("1", "3", "8"):
            writer.writerow([p["id"], p["title"], p["abstract"], *([mixed / "papers/08-shift-workers.pdf", "full-paper-screener"] if p["id"] == "8" else ["", ""])])
run(mixed, "project", "create", "caffeine-review", "--data", "papers.csv")
run(mixed, "recipe", "create", "caffeine-review", "paper-screener", *ASK, *FIELDS, *STRUCTURED, *COMMON)
run(mixed, "recipe", "create", "caffeine-review", "full-paper-screener", *ASK, *FIELDS, *PAPER, *STRUCTURED, "--thinking-level", "high", *COMMON)
choose = ["project", "update", "caffeine-review", "--default-recipe", "paper-screener", "--recipe-field", "recipe"]
run(mixed, *choose)
before = len(seen)
done = run(mixed, "run", "start", "caffeine-review", "--recipe", "paper-screener", "--yes")
run_name = next(e["data"]["run_name"] for e in reversed(done) if "run_name" in e.get("data", {}))
run(mixed, "run", "export", "caffeine-review", run_name, "--format", "csv")
with max(mixed.rglob("exports/*.csv"), key=lambda p: p.stat().st_mtime).open(newline="") as fh:
    rows = list(csv.DictReader(fh))
out["steps"].append({"name": "mixed", "recipe": shown(choose), "sent": seen[before:], "rows": rows,
                     "project": {p.name: p.read_text() for p in (mixed / "genmaster/projects/caffeine-review").iterdir() if p.suffix == ".yaml"}})

# The same job set up by hand: guided setup, then a full run, in a real terminal session.
ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b[=>]|\x1b\][^\x07]*\x07")
DOWN, ENTER = b"\x1b[B", b"\r"
NO_KEY = {k: v for k, v in os.environ.items() if k not in KEY}  # so the key comes from the project
root = folder("caffeine-review")
# Setup asks for Google Gemini by name and takes no address, so in this session Google's address is the stand-in's.
AT_THE_STAND_IN = """import sys
from dataclasses import replace
from genmaster.providers import gemini, registry
gemini.DEFAULT_BASE_URL = sys.argv.pop(1)
registry.FORMATS["gemini"] = replace(registry.FORMATS["gemini"], default_base_url=gemini.DEFAULT_BASE_URL)
from genmaster.cli.app import main
sys.argv[0] = "genmaster"
main()"""


def session(args, script, env=os.environ | KEY):
    pid, fd = pty.fork()
    if pid == 0:
        os.chdir(root)
        os.execvpe(sys.executable, [sys.executable, "-c", AT_THE_STAND_IN, URL, *args], {**env, "TERM": "xterm-256color", "COLUMNS": "90", "LINES": "50"})
    raw, at_char, step, end = "", 0, 0, time.time() + 20
    while time.time() < end:
        if select.select([fd], [], [], 0.25)[0]:
            try:
                chunk = os.read(fd, 65536)
            except OSError:
                break
            if not chunk:
                break
            if b"\x1b[6n" in chunk:
                os.write(fd, b"\x1b[1;1R")
            if b"\x1b[c" in chunk:  # GenMaster asks what the terminal is, to choose its colours
                os.write(fd, b"\x1b[?62;22c")
            raw += chunk.decode(errors="replace")
        elif step < len(script):
            wanted, keys = script[step]
            at = ANSI.sub("", raw).find(wanted, at_char)
            if at >= 0:
                at_char, step = at + len(wanted), step + 1
                for key in keys:
                    os.write(fd, key)
                    time.sleep(0.12)
    else:
        print(ANSI.sub("", raw)[-1500:])
        os.kill(pid, 9)
        sys.exit(f"timed out waiting for {script[step][0] if step < len(script) else 'exit'}")
    os.waitpid(pid, 0)
    return "\n".join(screen(raw, 90))  # what stands there at the end, after every redraw


# The simplest recipe first, by the questions of recipe configure, in a folder of its own.
whole_demo, root = root, folder("caffeine-review")
shutil.copy(HERE / "data/ask.txt", root / "prompt.txt")
run(root, "project", "create", "caffeine-review", "--data", "abstracts.csv")
out["one_recipe"] = session(["recipe", "configure", "caffeine-review", "paper-screener"], [
    ("Prompt mode", [ENTER]), ("Prompt file", [DOWN, ENTER]), ("Add user suffix", [ENTER]),
    ("Which columns should be sent", [DOWN, b" ", DOWN, b" ", ENTER]), ("Which columns hold files", [ENTER]), ("Extra settings column", [ENTER]),
    ("Customize generation", [b"y"]), ("API format", [ENTER]), ("Structured output", [b"n"]),
    ("Enter to accept", [b"\x15", MODEL.encode(), ENTER]), ("the base URL", [ENTER]), ("Max output tokens", [ENTER]), ("Thinking level", [ENTER]),
    ("Media resolution", [ENTER]), ("Concurrency", [ENTER]), ("Retry count", [ENTER]), ("Seconds to wait", [ENTER]), ("environment variable holds", [ENTER]),
    ("Save this recipe", [ENTER])], NO_KEY)
root = whole_demo
out["setup"] = session(["setup"], [
    ("Where is your data", [ENTER]), ("Where is your prompt", [DOWN, ENTER]), ("Which text file", [DOWN, ENTER]),
    ("Which columns", [DOWN, b" ", DOWN, b" ", ENTER]), ("What should come back", [DOWN, ENTER]),
    ("Which schema file", [ENTER]), ("Which model", [ENTER]),
    ("the model called", [b"\x15", MODEL.encode(), ENTER]), ("What is your key", [KEY["GEMINI_API_KEY"].encode(), ENTER]), ("Save this setup", [ENTER])], NO_KEY)
# Send the five papers that setup previewed, read the responses, then run the rest and export. The run gets a short name between commands.
SHOW = "abstracts", "screening"
out["setup_plan"] = next((root / "genmaster/plans").iterdir()).stem
out["pilot"] = session(["run", "apply", "--id", out["setup_plan"]], [("(y/N)", [b"y\r"])], NO_KEY)
named = next((root / "genmaster/projects/abstracts/runs").iterdir()).name
run(root, "run", "label", "abstracts", named, "screening")
out["look"] = session(["run", "inspect", *SHOW, "--answers"], [], NO_KEY)
out["finish"] = session(["run", "resume", *SHOW, "--scope", "pending"], [("(y/N)", [b"y\r"])], NO_KEY)
out["save"] = session(["run", "export", *SHOW], [], NO_KEY)

# This file is public, so it does not say where this machine keeps its temporary files.
(HERE / "data/recorded.json").write_text(re.sub(r"(/private)?/var/folders/\w+/\w+/T/", "/tmp/", json.dumps(out, ensure_ascii=False, indent=1)))
print(json.dumps(out["commands"], indent=1))
print(out["apply_rest"][-1]["data"].get("job_counts"), out["export"][-1]["data"])
t = out["trouble"]
print(json.dumps(t["stopped"][-1]["data"])[:1500])
print(json.dumps([e["data"] for e in t["preview"] if "plan_id" in e.get("data", {})][0])[:2500])
print(json.dumps(t["resumed"][-1]["data"])[:900])
for e in t["events"]:
    if e["job_id"] in ("0004", "0006", "0009", "0010", "0011"):
        print(e["job_id"], e["attempt_id"], e["event"], json.dumps(e["data"])[:700])
print(t["files"])
for step in out["steps"]:
    print("==", step["name"], step["rows"][-1])
