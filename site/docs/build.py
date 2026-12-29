"""Build the whole website, home page and documentation (EN and ZH), into site/public.

    uv run --group docs python site/docs/build.py           # build; stop on any warning
    uv run --group docs python site/docs/build.py --serve   # then show it at the published path
"""

import argparse
import re
import shutil
import subprocess
import sys
import tempfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pages import finish

HERE = Path(__file__).resolve().parent
ROOT, PUBLIC = HERE.parents[1], HERE.parent / "public"
BUILDS = (
    ("en", "zensical.toml", PUBLIC / "docs"),
    ("zh", "zensical.zh.toml", PUBLIC / "zh/docs"),
)


def _build_docs(lang: str, config_name: str, target_dir: Path) -> None:
    shutil.rmtree(target_dir, ignore_errors=True)
    run = subprocess.run(
        [sys.executable, "-m", "zensical", "build", "--clean", "--strict", "-f", config_name],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    log = re.sub(r"\x1b\[[0-9;]*m", "", run.stdout + run.stderr)
    if log.strip():
        print(f"[{lang}] {log.strip()}")
    if run.returncode or "warning" in log.lower():
        sys.exit(f"The {lang} documentation ({config_name}) did not build cleanly.")
    finish(ROOT, PUBLIC, lang=lang, config_name=config_name)


def build() -> None:
    subprocess.run([sys.executable, str(ROOT / "site/build.py")], check=True)
    for lang, config_name, target_dir in BUILDS:
        _build_docs(lang, config_name, target_dir)


def serve(port: int) -> None:
    with tempfile.TemporaryDirectory() as folder:
        # The site is published under /GenMaster/, so preview it there: a link that only works at
        # the root of a server would otherwise look fine here and break once published.
        (Path(folder) / "GenMaster").symlink_to(PUBLIC)
        handler = partial(SimpleHTTPRequestHandler, directory=folder)
        server = ThreadingHTTPServer(("127.0.0.1", port), handler)
        print(f"Home page (EN):     http://127.0.0.1:{port}/GenMaster/")
        print(f"Home page (ZH):     http://127.0.0.1:{port}/GenMaster/zh/")
        print(f"Documentation (EN): http://127.0.0.1:{port}/GenMaster/docs/")
        print(f"Documentation (ZH): http://127.0.0.1:{port}/GenMaster/zh/docs/  (Ctrl-C stops)")
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--serve", action="store_true")
    parser.add_argument("--port", type=int, default=8080)
    options = parser.parse_args()
    build()
    if options.serve:
        serve(options.port)
