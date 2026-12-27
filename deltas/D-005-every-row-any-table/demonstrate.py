# ruff: noqa
"""0.5.0 beside this checkout, on the same made-up data, against a local stand-in."""
import csv, json, os, shlex, subprocess, sys, tempfile
from datetime import datetime
from pathlib import Path
sys.path.insert(0, ".")
from tests.e2e import fake_provider
from openpyxl import Workbook, load_workbook
OLD, NEW = sys.argv[1:3]
fake_provider.reset(); srv = fake_provider.serve(0); URL = f"http://127.0.0.1:{srv.server_address[1]}/v1"
ENV = {k: v for k, v in os.environ.items() if k not in ("GEMINI_API_KEY", "OPENAI_API_KEY", "COLUMNS")} | {"TEST_KEY": "dummy", "COLUMNS": "100"}
class W:
    def __init__(s, name): s.root = Path(tempfile.mkdtemp()).resolve()/name; s.root.mkdir(); (s.root/"p.txt").write_text("Summarise.")
    def raw(s, exe, *a, js=True):
        p = subprocess.run([exe, "--workspace", s.root/"genmaster", *(["--output", "jsonl"] if js else []), "--no-input", *map(str, a)], capture_output=True, text=True, env=ENV, cwd=s.root)
        return p.returncode, p.stdout + p.stderr
    def g(s, exe, *a):
        c, o = s.raw(exe, *a); r = [json.loads(l) for l in o.splitlines() if l.startswith("{")]; return c, r
    def ok(s, exe, *a):
        c, r = s.g(exe, *a); assert c == 0, (a, r[-1:]); return r
    def screen(s, exe, *a): return s.raw(exe, *a, js=False)[1].replace(str(s.root), "~").replace("/private~","~")
    def recipe(s, exe, project, *fields, model="stub"):
        s.ok(exe, "recipe", "create", project, "s", "--prompt-mode", "default", "--prompt-instructions", s.root/"p.txt", *[x for f in fields for x in ("--field", f)], "--no-structured-output", "--api-format", "openai-chat", "--model", model, "--base-url", URL, "--api-key-env", "TEST_KEY", "--retry-count", "0")
    def plan(s, exe, *a): return next(r["data"] for r in s.ok(exe, *a, "--dry-run") if r["event"] == "plan")
    def apply(s, exe, plan): return s.ok(exe, "run", "apply", "--id", plan["plan_id"], "--yes")[-1]["data"]
def table(path):
    path = Path(path)
    if path.suffix == ".jsonl": return [json.loads(l) for l in path.read_text().splitlines()]
    if path.suffix == ".csv": return list(csv.reader(path.open(newline="")))
    return [list(r) for r in load_workbook(path).active.iter_rows(values_only=True)]
def head(t): print(f"\n=== {t}")

head("1. A run with an answered, a skipped, a failed and a waiting row")
fake_provider.SCRIPT.update({"Moss": {"kind": "http_error", "status": 400, "message": "No."}})
w = W("one"); (w.root/"d.csv").write_text("id,title\n1,Tides\n2,Lichen\n3,Moss\n4,Rain\n")
w.ok(OLD, "project", "create", "demo", "--data", w.root/"d.csv"); w.recipe(OLD, "demo", "title")
run = w.apply(OLD, w.plan(OLD, "run", "start", "demo", "--limit", "3"))["run_name"]
w.ok(OLD, "run", "skip", "demo", run, "0002", "--reason", "by hand")
for name, exe in (("0.5.0", OLD), ("now", NEW)):
    c, r = w.g(exe, "run", "export", "demo", run); print(name, "without --allow-partial:", r[-1]["data"]["code"])
    for f in ("csv", "xlsx", "jsonl"):
        d = w.ok(exe, "run", "export", "demo", run, "--allow-partial", "--format", f)[-1]["data"]; print(name, f, *table(d["export_path"]), sep="\n   ")
d = w.ok(NEW, "run", "export", "demo", run, "--allow-partial", "--answered-only", "--format", "csv")[-1]["data"]; o = w.ok(OLD, "run", "export", "demo", run, "--allow-partial", "--format", "csv")[-1]["data"]
print("with --answered-only, the CSV is byte for byte the one 0.5.0 writes:", Path(d["export_path"]).read_bytes() == Path(o["export_path"]).read_bytes())
print(*[l for l in w.screen(NEW, "run", "export", "demo", run, "--allow-partial").splitlines() if "Rows" in l or "Partial" in l], sep="\n")

head("2. One table as comma, semicolon, tab and .xlsx")
w = W("two"); rows = [["code", "when", "note"], ["007", "2026-12-26", "a, b"], ["012", "2026-01-03", ""]]
for n, m in (("comma", ","), ("semicolon", ";"), ("tab", "\t")): (w.root/f"{n}.csv").write_text("\n".join(m.join(f'"{c}"' if "," in c else c for c in r) for r in rows) + "\n")
b = Workbook(); s = b.active; s.title = "Papers"; s.append(rows[0])
for r in rows[1:]:
    s.append([int(r[0]), datetime.fromisoformat(r[1]), r[2] or None]); s.cell(s.max_row, 1).number_format = "000"; s.cell(s.max_row, 2).number_format = "dd/mm/yy"
s.row_dimensions[3].hidden = True; b.save(w.root/"excel.xlsx")
for n in ("comma.csv", "semicolon.csv", "tab.csv", "excel.xlsx"):
    c, r = w.g(OLD, "project", "create", "old-" + n.split(".")[0], "--data", w.root/n); print("0.5.0", n, r[-1]["data"].get("message") or "accepted, headings " + repr((w.root/"genmaster/projects"/("old-" + n.split(".")[0])/"inputs/source.csv").read_text().splitlines()[0]))
sent = {}
for n in ("comma.csv", "semicolon.csv", "tab.csv", "excel.xlsx"):
    p = n.split(".")[0]; before = (w.root/n).read_bytes(); o = w.screen(NEW, "project", "create", p, "--data", w.root/n); print("now  ", n, *[" ".join(l.split()) for l in o.splitlines() if "Found" in l or "Hidden" in l], sep=" | ")
    w.recipe(NEW, p, *rows[0]); fake_provider.CALLS.clear(); w.apply(NEW, w.plan(NEW, "run", "start", p)); sent[p] = sorted(json.dumps(c) for c in fake_provider.CALLS); assert (w.root/n).read_bytes() == before
print("requests identical:", all(v == sent["comma"] for v in sent.values()), "| rows each:", {k: len(v) for k, v in sent.items()}); print("   ", json.loads(sent["excel"][0])["messages"][-1]["content"].replace("\n", " / ")[:200])

head("3. A dated model name")
w = W("three"); (w.root/"d.csv").write_text("title\nTides\nMoss2\n"); fake_provider.SCRIPT.clear(); fake_provider.SCRIPT.update({"Tides": {"kind": "ok", "model": "gpt-4o-2024-08-06"}, "Moss2": {"kind": "ok", "model": "gpt-4o-mini"}})
w.ok(NEW, "project", "create", "demo", "--data", w.root/"d.csv"); w.recipe(NEW, "demo", "title", model="gpt-4o"); run = w.apply(NEW, w.plan(NEW, "run", "start", "demo"))["run_name"]
for name, exe in (("0.5.0", OLD), ("now", NEW)):
    i = w.ok(exe, "run", "inspect", "demo", run)[-1]["data"]["inspection"]; print(name, "rows with mismatches:", i["provider_report_summary"]["mismatching_row_count"], "|", *[l.strip() for l in w.screen(exe, "run", "inspect", "demo", run).splitlines() if "sent" in l.lower() and ("Can be" in l) or "Contract permits" in l])
    print("  ", [w.ok(exe, "run", "inspect", "demo", run, "--job", j)[-1]["data"]["inspection"]["attempts"][0]["provider_mismatches"] for j in ("0001", "0002")])

head("4. Previews saved by 0.5.0, applied now")
fake_provider.SCRIPT.clear(); w = W("four"); (w.root/"d.csv").write_text("id,title\n1,A row\n2,B row\n3,C row\n"); w.ok(OLD, "project", "create", "demo", "--data", w.root/"d.csv"); w.recipe(OLD, "demo", "title"); w.ok(OLD, "sample-set", "create", "demo", "x", "--rows", "2")
base = w.apply(OLD, w.plan(OLD, "run", "start", "demo", "--limit", "1"))["run_name"]
print("another run already has the second of its clock:", base); import time; first = w.plan(OLD, "run", "start", "demo")["run_name"]; time.sleep(1.2)
print("a preview of the same second shows", first)
plans = {"run start": w.plan(OLD, "run", "start", "demo"), "resume": w.plan(OLD, "run", "resume", "demo", base), "sample": w.plan(OLD, "sample", "run", "demo", "--sample-set", "x", "--recipe", "s"),
  "one-shot": w.plan(OLD, "run", "one-shot", "--data", w.root/"d.csv", "--recipe-name", "q", "--prompt-mode", "default", "--prompt-instructions", w.root/"p.txt", "--field", "title", "--no-structured-output", "--api-format", "openai-chat", "--model", "stub", "--base-url", URL, "--api-key-env", "TEST_KEY")}
for k, p in plans.items():
    fake_provider.CALLS.clear(); d = w.apply(NEW, p); n = len(fake_provider.CALLS); again = w.apply(NEW, p); got = d.get("run", d).get("run_name") or d["runs"][0]["run_name"]; told = p.get("run_name") or list(p["planned_run_names"].values())[0]
    print(f"{k}: sent {n}, again {len(fake_provider.CALLS) - n}; name as previewed: {got == told}")
(w.root/"odd.csv").write_text('id;title\n1;"a\nb"\n2;end\n'); p = w.plan(OLD, "run", "one-shot", "--data", w.root/"odd.csv", "--recipe-name", "q", "--prompt-mode", "default", "--prompt-instructions", w.root/"p.txt", "--no-structured-output", "--api-format", "openai-chat", "--model", "stub", "--base-url", URL, "--api-key-env", "TEST_KEY")
fake_provider.CALLS.clear(); d = w.apply(NEW, p); print("a file 0.5.0 read as", p["row_count"], "comma rows, previewed there and applied here: sent", len(fake_provider.CALLS))
print("0.5.0 reads the run this version made:", w.g(OLD, "run", "status", "demo", plans["run start"]["run_name"])[0] == 0)

head("5. The run list, and commands to paste")
w = W("five"); (w.root/"d.csv").write_text("title\nTides\nMoss\n"); fake_provider.SCRIPT["Moss"] = {"kind": "http_error", "status": 401, "message": "Incorrect API key provided."}
w.ok(NEW, "project", "create", "demo", "--data", w.root/"d.csv"); w.recipe(NEW, "demo", "title"); w.ok(NEW, "sample-set", "create", "demo", "x", "--rows", "1")
for _ in range(2): w.ok(NEW, "sample", "run", "demo", "--sample-set", "x", "--recipe", "s", "--yes")
for name, exe in (("0.5.0", OLD), ("now", NEW)): print(name, w.screen(exe, "run", "list", "demo").split("\n", 1)[1].strip())
run = w.apply(NEW, w.plan(NEW, "run", "start", "demo"))["run_name"]
for name, exe in (("0.5.0", OLD), ("now", NEW)): print(name, w.screen(exe, "run", "inspect", "demo", run, "--job", "0002").split("→", 1)[1])
srv.shutdown()
