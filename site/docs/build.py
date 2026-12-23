"""Build the whole website, home page and documentation, into site/public.

    uv run --group docs python site/docs/build.py           # build; stop on any warning
    uv run --group docs python site/docs/build.py --serve   # then show it at the published path
"""

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT, PUBLIC = HERE.parents[1], HERE.parent / "public"
OLD_PAGES = ("cli-reference/", "guide/")


def build() -> None:
    subprocess.run([sys.executable, str(ROOT / "site/build.py")], check=True)
    shutil.rmtree(PUBLIC / "docs", ignore_errors=True)
    run = subprocess.run(
        [sys.executable, "-m", "zensical", "build", "--clean", "--strict"],
        cwd=ROOT, capture_output=True, text=True)
    log = re.sub(r"\x1b\[[0-9;]*m", "", run.stdout + run.stderr)
    print(log.strip())
    if run.returncode or "warning" in log.lower():
        sys.exit("The documentation did not build cleanly.")
    # The index pages kept for old links would answer a search with another page of links.
    index = PUBLIC / "docs/search.json"
    search = json.loads(index.read_text())
    search["items"] = [i for i in search["items"] if not i["location"].startswith(OLD_PAGES)]
    index.write_text(json.dumps(search, ensure_ascii=False, separators=(",", ":")))


def serve(port: int) -> None:
    with tempfile.TemporaryDirectory() as folder:
        # The site is published under /GenMaster/, so preview it there: a link that only works at
        # the root of a server would otherwise look fine here and break once published.
        (Path(folder) / "GenMaster").symlink_to(PUBLIC)
        handler = partial(SimpleHTTPRequestHandler, directory=folder)
        server = ThreadingHTTPServer(("127.0.0.1", port), handler)
        print(f"Home page:     http://127.0.0.1:{port}/GenMaster/")
        print(f"Documentation: http://127.0.0.1:{port}/GenMaster/docs/  (Ctrl-C stops)")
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
