"""Record the screens that the documentation shows, and check that every quoted line is real.

    uv run python scripts/doc_screens.py          # name each line that GenMaster does not print
    uv run python scripts/doc_screens.py export   # show the screens whose name has "export"

It tells the story of the pages against local stand-ins, so it spends nothing. Names of runs, IDs,
times and ports differ each time and are evened out before a page is compared. A `[...]` in a page
stands for lines left out. tests/docs/test_doc_screens.py runs the same check.
"""

from __future__ import annotations

import csv
import json
import os
import re
import runpy
import shutil
import sys
import tempfile
import threading
from collections.abc import Iterator
from contextlib import chdir
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tests._terminal import Terminal  # noqa: E402
from tests.e2e import fake_gemini, fake_provider  # noqa: E402
from typer.testing import CliRunner  # noqa: E402

from genmaster.cli.app import app  # noqa: E402

WIDTH = 90
PAGES = [ROOT / "README.md", *sorted((ROOT / "docs").glob("*.md"))]
PAGES += [page for page in sorted((ROOT / "docs").glob("*/*.md")) if page.parent.name != "dev"]
SCREEN = re.compile(r"^```console\n(.*?)^```", re.MULTILINE | re.DOTALL)


class Story:
    """The commands of the pages, in one folder, and what each printed."""

    def __init__(self, home: Path) -> None:
        self.home = home
        self.here = home / "caffeine-review"
        self.here.mkdir()
        for name in ("abstracts.csv", "screen-v1.txt", "screen-v2.txt", "schema.json"):
            shutil.copy(ROOT / "docs/assets" / name, self.here)
        self.screens: dict[str, str] = {}

    def run(self, name: str, *words: object, status: int = 0) -> str:
        env = {"HOME": str(self.home), "COLUMNS": str(WIDTH), "TERM": "dumb",
               "GEMINI_API_KEY": "demo-key", "OPENAI_API_KEY": "demo-key"}
        with chdir(self.here):
            result = CliRunner().invoke(app, [str(word) for word in words], env=env)
        if result.exit_code != status:
            raise SystemExit(f"{name}: exit {result.exit_code}\n{result.output}")
        self.screens[name] = result.output.replace(str(self.home), "~")
        return result.output

    def preview(self, name: str, *words: object) -> str:
        """Preview, and return the ID."""
        # As at a terminal, where the line to copy leaves the approval to be asked for.
        with mock.patch("genmaster.cli.interaction.stdin_is_interactive", lambda: True):
            shown = self.run(name, *words, "--dry-run")
        return re.findall(r"--id ([0-9a-f]{16})", shown)[-1]

    def send(self, name: str, *words: object, status: int = 0) -> str:
        """Preview and apply, and return the run's name."""
        plan = self.preview(f"{name}-preview", *words)
        applied = self.run(f"{name}-applied", "run", "apply", "--id", plan, "--yes", status=status)
        return re.findall(r"[\w-]+-(?:production|sample)-[\d-]+", applied)[-1]


def _recipe(prompt: str, *more: object) -> list[object]:
    return ["--prompt-mode", "default", "--prompt-instructions", prompt, "--field", "title",
            "--field", "abstract", "--structured-output", "--schema", "schema.json", *more]


def record() -> dict[str, str]:
    home = Path(tempfile.mkdtemp(prefix="genmaster-docs-")).resolve()
    try:
        story = Story(home)
        _review(story)
        _failures(story)
        _batch(story)
        _setup(story)
        return story.screens
    finally:
        shutil.rmtree(home)


def _review(story: Story) -> None:
    """The systematic review of the tutorial, from its table to its workbook."""
    demo = runpy.run_path(str(ROOT / "demo/server.py"))
    answers = {}
    for line in (ROOT / "demo/answers.jsonl").read_text().splitlines():
        entry = json.loads(line)
        answers[entry["version"], entry["id"]] = entry["answer"]
    with (story.here / "abstracts.csv").open(newline="") as table:
        titles = {row["title"]: row["id"] for row in csv.DictReader(table)}
    server = demo["Server"](("127.0.0.1", 0), demo["handler"](answers, titles, 0))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    gemini = ["--api-format", "gemini", "--model", "gemini-3.1-flash-lite", "--api-key-env",
              "GEMINI_API_KEY", "--base-url", f"http://127.0.0.1:{server.server_port}"]
    try:
        story.run("project", "project", "create", "review", "--data", "abstracts.csv")
        story.run("workspace", "workspace")
        for version in ("v1", "v2"):
            recipe = _recipe(f"screen-{version}.txt", *gemini, "--concurrency", 2)
            story.run(f"recipe-{version}", "recipe", "create", "review", version, *recipe)
        run = story.send("four", "run", "start", "review", "--recipe", "v2", "--limit", 4)
        story.run("label", "run", "label", "review", run, "screening")
        story.run("answers", "run", "inspect", "review", "screening", "--answers")
        story.run("export-refused", "--no-input", "run", "export", "review", run, status=1)
        story.run("show-row", "run", "start", "review", "--recipe", "v2", "--dry-run",
                  "--show-row", 2)
        story.send("rest", "run", "resume", "review", "screening", "--scope", "pending")
        story.run("export", "run", "export", "review", "screening")
        story.run("skip", "run", "skip", "review", "screening", "0012", "--reason", "Duplicate")
        story.run("export-skipped", "run", "export", "review", "screening")
        story.run("sample-set", "sample-set", "create", "review", "pilot", "--rows", 8,
                  "--seed", 20)
        story.send("compare", "sample", "run", "review", "--sample-set", "pilot",
                   "--recipe", "v1", "--recipe", "v2")
    finally:
        server.shutdown()
        server.server_close()

    local = ["--api-format", "openai-chat", "--model", "stub-model", "--base-url",
             "http://127.0.0.1:8870/v1", "--api-key-env", "OPENAI_API_KEY"]
    story.run("other", "recipe", "create", "review", "other", "--prompt-mode", "default",
              "--prompt-instructions", "screen-v2.txt", "--field", "title",
              "--no-structured-output", *local)
    story.run("other-limit", "recipe", "update", "review", "other", "--max-output-tokens", 500)
    story.preview("other-preview", "run", "start", "review", "--recipe", "other", "--limit", 3)
    loose = {"type": "object", "properties": {"decision": {"type": "string"},
                                              "note": {"type": "string"}}, "required": ["decision"]}
    (story.here / "loose.json").write_text(json.dumps(loose))
    story.run("strict", "recipe", "create", "review", "strict", "--prompt-mode", "default",
              "--prompt-instructions", "screen-v2.txt", "--field", "title", "--structured-output",
              "--schema", "loose.json", "--strict-schema", "--api-format", "openai-responses",
              *local[2:])
    story.preview("strict-preview", "run", "start", "review", "--recipe", "strict", "--limit", 3)

    # A table that names a recipe for each row, one of them wrong.
    (story.here / "mixed.csv").write_text(
        "id,title,recipe\n1,One,\n2,Two,reviews\n3,Three,\n4,Four,nosuch\n5,Five,\n"
    )
    story.run("mixed", "project", "create", "mixed", "--data", "mixed.csv")
    for name in ("summary", "reviews"):
        story.run(f"mixed-{name}", "recipe", "create", "mixed", name, "--prompt-mode", "default",
                  "--prompt-instructions", "screen-v2.txt", "--field", "title",
                  "--no-structured-output", *local)
    story.run("mixed-update", "project", "update", "mixed", "--default-recipe", "summary",
              "--recipe-field", "recipe")
    story.preview("mixed-preview", "run", "start", "mixed", "--recipe", "summary")

    # An installed skill of another version.
    story.run("skill-install", "skill", "--yes")
    installed = story.home / ".agents/skills/genmaster/SKILL.md"
    installed.write_text(re.sub(r"(genmaster-version: \W?)[\d.]+", r"\g<1>0.1.0",
                                installed.read_text()))
    story.run("skill-differs", "skill", "--dry-run")


def _failures(story: Story) -> None:
    """A run whose rows fail in each way, and one that was killed while it was sending."""
    fake_provider.reset()
    server = fake_provider.serve(0)
    local = ["--api-format", "openai-chat", "--model", "stub-model", "--base-url",
             f"http://127.0.0.1:{server.server_address[1]}/v1", "--api-key-env", "OPENAI_API_KEY"]
    with (story.here / "abstracts.csv").open(newline="") as table:
        titles = [row["title"] for row in csv.DictReader(table)]
    fine = {"kind": "ok", "text": '{"decision": "include", "reason": "An adult trial."}'}
    odd = {"kind": "ok", "text": '{"decision": "probably", "reason": "Unclear."}'}
    busy = {"kind": "http_error", "status": 429, "message": "Rate limit reached"}
    refused = {"kind": "http_error", "status": 400, "message": "The request was refused"}
    try:
        for project, bad in (("failing", {2: busy, 4: refused, 6: odd, 9: odd}), ("killed", {})):
            fake_provider.SCRIPT.clear()
            for index, title in enumerate(titles):
                fake_provider.SCRIPT[title] = bad.get(index, fine)
            story.run(f"{project}-project", "project", "create", project, "--data",
                      "abstracts.csv")
            story.run(f"{project}-recipe", "recipe", "create", project, "screen",
                      *_recipe("screen-v2.txt", *local, "--retry-count", 0, "--concurrency", 2))
            if project == "failing":
                run = story.send("failing", "run", "start", project)
                story.run("failing-inspect", "run", "inspect", project, run)
                story.preview("failing-resume", "run", "resume", project, run)
                continue
            # The same table as setup leaves it, with its first five rows sent.
            story.run("after-setup-project", "project", "create", "abstracts", "--data",
                      "abstracts.csv")
            story.run("after-setup-recipe", "recipe", "create", "abstracts", "default",
                      *_recipe("screen-v2.txt", *local))
            story.send("after-setup", "run", "start", "abstracts", "--limit", 5)
            for title in titles[6:8]:
                fake_provider.SCRIPT[title] = {"kind": "hang"}
            fake_provider.CALLS.clear()
            plan = story.preview("killed-preview", "run", "start", project)
            _kill_while_sending(story, plan)
            [run_folder] = (story.here / f"genmaster/projects/{project}/runs").iterdir()
            story.run("killed-status", "run", "status", project, run_folder.name)
            story.preview("killed-pending", "run", "resume", project, run_folder.name,
                          "--scope", "pending")
            story.preview("killed-all", "run", "resume", project, run_folder.name)
    finally:
        fake_provider.reset()
        server.shutdown()
        server.server_close()


def _genmaster(*words: object) -> list[str]:
    code = "import sys; sys.argv[0] = 'genmaster'; from genmaster.cli.app import main; main()"
    return [sys.executable, "-c", code, *map(str, words)]


def _kill_while_sending(story: Story, plan: str) -> None:
    env = {"HOME": str(story.home), "OPENAI_API_KEY": "demo-key"}
    command = _genmaster("run", "apply", "--id", plan, "--yes")
    with Terminal(command, width=WIDTH, cwd=story.here, env=env) as terminal:
        # The stand-in holds the seventh and the eighth request.
        terminal.until(lambda: len(fake_provider.CALLS) == 8)
        terminal.until(lambda: "2 active" in "\n".join(terminal.lines))
        terminal.press("\x03")
        terminal.until(lambda: "finishing 2 requests" in " ".join(terminal.lines))
        while terminal._read(0.2):
            if "Stopped" in "\n".join(terminal.lines):
                break
        story.screens["stopping"] = "\n".join(terminal.lines)
        # Leaving the terminal kills the program, as a power cut would.


def _batch(story: Story) -> None:
    fake_gemini.reset()
    server = fake_gemini.serve(0)
    gemini = ["--api-format", "gemini", "--model", "gemini-3.1-flash-lite", "--api-key-env",
              "GEMINI_API_KEY", "--base-url", f"http://127.0.0.1:{server.server_address[1]}"]
    start = ["run", "start", "batched", "--batch"]
    try:
        story.run("batch-project", "project", "create", "batched", "--data", "abstracts.csv")
        story.run("batch-recipe", "recipe", "create", "batched", "v2",
                  *_recipe("screen-v2.txt", *gemini))
        fake_gemini.BATCH_STATES[:] = ["JOB_STATE_PENDING"] * 2 + ["JOB_STATE_SUCCEEDED"] * 9
        run = story.send("batch", *start)
        with mock.patch("genmaster.app.runs.time.sleep", lambda seconds: None):
            story.run("batch-collect", "run", "batch-collect", "batched", run, "--wait")
        fake_gemini.BATCH_STATES[:] = ["JOB_STATE_SUCCEEDED"] * 9
        fake_gemini.RESULT_LINE_OVERRIDES["0003"] = " "
        run = story.send("batch-blank", *start)
        story.run("batch-rejected", "run", "batch-collect", "batched", run, status=1)
        _interrupted_batch(story, start)
    finally:
        fake_gemini.reset()
        server.shutdown()
        server.server_close()


def _interrupted_batch(story: Story, start: list[object]) -> None:
    from genmaster.providers.gemini import GeminiConnector

    def interrupt(*_: object, **__: object) -> None:
        raise KeyboardInterrupt

    plan = story.preview("batch-stopped-preview", *start)
    with mock.patch.object(GeminiConnector, "submit_batch", interrupt):
        story.run("batch-stopped", "run", "apply", "--id", plan, "--yes", status=1)


def _setup(story: Story) -> None:
    """Setup, answered as the pages say, for Gemini and for a model on this computer."""
    enter, down, space, clear = "\r", "\x1b[B", " ", "\x15"
    for folder, model in (
        ("gemini", [("Which model should", enter), ("the model called?", enter),
                    ("What is your key", "demo-key\r")]),
        ("local", [("Which model should", down * 2 + enter), ("What is its address?", enter),
                   ("the model called?", f"{clear}qwen3.5:2b\r")]),
    ):
        here = story.home / folder
        here.mkdir()
        for name in ("abstracts.csv", "screen-v2.txt", "schema.json"):
            shutil.copy(ROOT / "docs/assets" / name, here)
        questions = [
            ("Where is your data?", enter), ("Where is your prompt?", down + enter),
            ("Which text file?", down * 2 + enter),
            ("should the model read?", down + space + down + space + enter),
            ("What should come back?", down + enter), ("Which schema file?", enter), *model,
            ("Save this setup?", "y"),
        ]
        env = {"HOME": str(story.home), "GEMINI_API_KEY": "", "OPENAI_API_KEY": ""}
        with Terminal(_genmaster("setup"), width=WIDTH, cwd=here, env=env) as terminal:
            for words, keys in questions:
                terminal.until(lambda words=words: words in "\n".join(terminal.lines))
                while terminal._read(0.12):
                    pass
                terminal.press(keys)
            shown = "\n".join(terminal.finish())
        story.screens[f"setup-{folder}"] = shown.replace(str(story.home), "~")


def even(text: str) -> str:
    """Names, IDs, times and ports in one form, and spaces at line ends gone."""
    text = re.sub(r"\d{8}-\d{6}(-\d+)?", "STAMP", text)
    text = re.sub(r"\b(?:[0-9a-f]{32}|[0-9a-f]{16})\b", "ID", text)
    text = re.sub(r"127\.0\.0\.1:\d+", "127.0.0.1:PORT", text)
    # The pages tell one story of the project `review`; here each scene has a project of its own.
    text = re.sub(r"\b(?:batched|failing|killed)\b(?= [\w-]*STAMP|/runs)", "review", text)
    return re.sub(r"[ \t]+$", "", text, flags=re.MULTILINE)


def quoted(page: Path) -> Iterator[list[str]]:
    """Each screen of GenMaster's on a page, without its command and the lines left out."""
    for block in SCREEN.finditer(page.read_text()):
        lines = block[1].splitlines()
        typed = [line for line in lines if line.startswith("$ ")]
        if typed and not all(line.startswith("$ genmaster") for line in typed):
            continue  # Another program printed this.
        yield [line for line in lines if line.strip() not in {"", "[...]"} and line not in typed]


def problems(screens: dict[str, str]) -> list[str]:
    real = {line for screen in screens.values() for line in even(screen).splitlines()}
    return [
        f"{page.relative_to(ROOT)}: {line}"
        for page in PAGES
        for screen in quoted(page)
        for line in screen
        if even(line) not in real
    ]


def main(names: list[str]) -> int:
    os.environ.pop("COLUMNS", None)
    screens = record()
    if names:
        for name, screen in screens.items():
            if any(part in name for part in names):
                print(f"\n######## {name}\n{screen}")
        return 0
    found = problems(screens)
    print("\n".join(found) or "Every quoted line is one that GenMaster prints.")
    return int(bool(found))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
