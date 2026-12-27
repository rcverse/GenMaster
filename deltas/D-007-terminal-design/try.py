"""Try setup and one run in your own terminal. A stand-in on this computer answers, so nothing is sent out or paid for.

    uv run python deltas/D-007-terminal-design/try.py

Answer as you like. For Google Gemini, press Enter alone or type anything as the key. One row is refused once, so you see a retry.
"""
import csv, json, os, runpy, shutil, subprocess, sys, tempfile, threading
from pathlib import Path
R = Path(__file__).resolve().parents[2]
demo = runpy.run_path(str(R / "demo/server.py")); here = Path(tempfile.mkdtemp(prefix="genmaster-try-")) / "caffeine-review"; here.mkdir()
for name in ("abstracts.csv", "screen-v2.txt", "schema.json"): shutil.copy(R / "docs/assets" / name, here)
answers = {(e["version"], e["id"]): e["answer"] for e in map(json.loads, (R / "demo/answers.jsonl").read_text().splitlines())}
with (here / "abstracts.csv").open(newline="") as f: titles = {r["title"]: r["id"] for r in csv.DictReader(f)}
class Busy(demo["handler"](answers, titles, 0.9)):
    refused = False
    def do_POST(self):
        if not Busy.refused:
            Busy.refused = True; self.rfile.read(int(self.headers.get("Content-Length", 0)))
            body = json.dumps({"error": {"code": 503, "message": "The model is busy. Try again soon.", "status": "UNAVAILABLE"}}).encode()
            self.send_response(503)
            for name, value in (("Content-Type", "application/json"), ("Content-Length", str(len(body))), ("Retry-After", "3")): self.send_header(name, value)
            self.end_headers(); return self.wfile.write(body)
        super().do_POST()
server = demo["Server"](("127.0.0.1", 0), Busy); threading.Thread(target=server.serve_forever, daemon=True).start()
CODE = """import sys
from dataclasses import replace
from genmaster.providers import gemini, registry
gemini.DEFAULT_BASE_URL = sys.argv.pop(1)
registry.FORMATS["gemini"] = replace(registry.FORMATS["gemini"], default_base_url=gemini.DEFAULT_BASE_URL)
from genmaster.cli.app import main
sys.argv[0] = "genmaster"; main()"""
env = {k: v for k, v in os.environ.items() if k not in {"GEMINI_API_KEY", "GOOGLE_API_KEY", "OPENAI_API_KEY"}} | {"GEMINI_API_KEY": "stand-in"}
def genmaster(*words):
    print(f"\n$ genmaster {' '.join(words)}", flush=True)
    return subprocess.run([sys.executable, "-c", CODE, f"http://127.0.0.1:{server.server_port}", *words], cwd=here, env=env).returncode
try:
    if genmaster("setup") == 0 and (plans := [p for p in (here / "genmaster/plans").iterdir() if not p.name.startswith(".")]):
        genmaster("run", "apply", "--id", plans[0].stem)
        project = next((here / "genmaster/projects").iterdir()); runs = [r.name for r in (project / "runs").glob("*") if r.is_dir()]
        if runs: genmaster("run", "inspect", project.name, runs[0], "--answers")
except KeyboardInterrupt: print()
finally: server.shutdown(); shutil.rmtree(here.parent)
