"""Create each recipe shown on the page with GenMaster, and keep the files it saves. Sends nothing.

Usage (from the repository root): uv run python site/save_recipes.py
Writes data/recipes.json: for each step, the saved files and their contents.
"""

import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEMO = HERE.parent / "demo"
GENMASTER = [str(Path(sys.executable).parent / "genmaster"), "--workspace", "./genmaster", "--no-input"]
FIELDS = ["--field", "title", "--field", "abstract"]
COMMON = ["--api-format", "gemini", "--model", "gemini-helium", "--api-key-env", "GEMINI_API_KEY"]
ASK, OWN = ["--prompt-mode", "default", "--prompt-instructions", "prompt.txt"], ["--prompt-mode", "customized", "--prompt-user", "prompt.txt"]
PAPER, SHAPE = ["--attachment-field", "paper"], ["--structured-output", "--schema", "schema.json"]
STEPS = [
    ("ask.txt", [*ASK, *FIELDS, "--no-structured-output"]),
    ("ask.txt", [*ASK, *FIELDS, *PAPER, "--no-structured-output"]),
    ("ask.txt", [*ASK, *FIELDS, *PAPER, *SHAPE]),
    ("template.txt", [*OWN, *FIELDS, *PAPER, *SHAPE, "--thinking-level", "high", "--extra-body", '{"service_tier": "priority"}']),
]
saved = []
for prompt, args in STEPS:
    root = Path(tempfile.mkdtemp(prefix="gm-recipe-"))
    (root / "papers.csv").write_text("id,title,abstract,paper\n1,A title,An abstract,\n")
    shutil.copy(HERE / "data" / prompt, root / "prompt.txt")
    shutil.copy(DEMO / "schema.json", root)
    for command in (["project", "create", "caffeine-review", "--data", "papers.csv"], ["recipe", "create", "caffeine-review", "paper-screener", *args, *COMMON]):
        done = subprocess.run([*GENMASTER, *command], cwd=root, capture_output=True, text=True)
        if done.returncode:
            sys.exit(done.stdout + done.stderr)
    folder = root / "genmaster/projects/caffeine-review/recipes/paper-screener"
    saved.append({p.name: p.read_text() for p in sorted(folder.iterdir()) if p.is_file()})
(HERE / "data/recipes.json").write_text(json.dumps(saved, ensure_ascii=False, indent=1))
for files in saved:
    print(list(files))
print(saved[3]["recipe.yaml"])
