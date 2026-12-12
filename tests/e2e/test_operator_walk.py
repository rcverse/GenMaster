"""The phase-10 operator walk's stubs and tools (plan retired:
`fb83c16:docs/specs/2026-10-12-phase-10-evaluation-plan.md` in the private archive).

Each test runs the real `genmaster` executable as a subprocess against the local stubs,
because the walk operates the installed package that way. No paid provider call is made.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from tests.e2e import fake_gemini, fake_provider

KEY_ENV = "WALK_STUB_KEY"


@pytest.fixture
def openai_stub() -> Iterator[int]:
    fake_provider.reset()
    server = fake_provider.serve(0)
    try:
        yield server.server_address[1]
    finally:
        fake_provider.reset()
        server.shutdown()
        server.server_close()


@pytest.fixture
def gemini_stub() -> Iterator[int]:
    fake_gemini.reset()
    server = fake_gemini.serve(0)
    try:
        yield server.server_address[1]
    finally:
        fake_gemini.reset()
        server.shutdown()
        server.server_close()


def _env(tmp_path: Path) -> dict[str, str]:
    env = {**os.environ, "HOME": str(tmp_path / "home"), KEY_ENV: "local-stub-only",
           "TERM": "dumb"}
    env.pop("GENMASTER_LIVE_GEMINI", None)
    return env


def _gm(tmp_path: Path, *args: str, check: bool = True) -> list[dict]:
    executable = shutil.which("genmaster")
    assert executable
    done = subprocess.run(
        [executable, "--workspace", str(tmp_path / "ws"), "--output", "jsonl", "--no-input",
         *args],
        capture_output=True, text=True, env=_env(tmp_path), cwd=tmp_path,
    )
    records = [json.loads(line) for line in done.stdout.splitlines() if line.strip()]
    if check:
        assert done.returncode == 0 and records[-1]["event"] != "error", done.stdout
    return records


def _project(tmp_path: Path, rows: list[str], *recipe_args: str) -> None:
    (tmp_path / "ws").mkdir(exist_ok=True)
    csv = tmp_path / "survey.csv"
    csv.write_text("id,answer\n" + "".join(f"{n},{text}\n" for n, text in enumerate(rows, 1)))
    prompt = tmp_path / "codebook.txt"
    prompt.write_text("Name the colour the respondent mentioned.\n")
    _gm(tmp_path, "project", "create", "survey", "--data", str(csv))
    _gm(tmp_path, "recipe", "create", "survey", "colour", "--prompt-mode", "default",
        "--prompt-instructions", str(prompt), "--field", "answer", "--concurrency", "1",
        "--retry-count", "0", "--api-key-env", KEY_ENV, *recipe_args)


def _summary(tmp_path: Path) -> dict:
    [run] = list((tmp_path / "ws/projects/survey/runs").iterdir())
    return _gm(tmp_path, "run", "status", "survey", run.name)[-1]["data"]["summary"]


def test_hang_marker_holds_a_request_until_the_process_is_killed(tmp_path, openai_stub):
    fake_provider.SCRIPT["HANG-ME"] = {"kind": "hang"}
    _project(tmp_path, ["red", "HANG-ME blue", "green"], "--api-format", "openai-chat",
             "--model", "local-model", "--base-url", f"http://127.0.0.1:{openai_stub}/v1",
             "--no-structured-output")
    executable = shutil.which("genmaster")
    assert executable
    process = subprocess.Popen(
        [executable, "--workspace", str(tmp_path / "ws"), "--no-input", "run", "start",
         "survey", "--recipe", "colour", "--yes"],
        env=_env(tmp_path), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    deadline = time.monotonic() + 30
    while len(fake_provider.CALLS) < 2 and time.monotonic() < deadline:
        time.sleep(0.05)
    time.sleep(0.3)
    assert process.poll() is None, "the hung request must keep the run waiting"
    process.send_signal(signal.SIGKILL)
    process.wait()

    assert len(fake_provider.CALLS) == 2
    counts = _summary(tmp_path)["job_counts"]
    assert counts.get("failed_request") == 1 and counts.get("completed") == 1


def test_dropped_batch_create_reply_leaves_the_submission_unknown(tmp_path, gemini_stub):
    fake_gemini.BATCH_CREATE_DROP = True
    _project(tmp_path, ["red", "blue"], "--api-format", "gemini", "--model", "stub-gemini",
             "--base-url", f"http://127.0.0.1:{gemini_stub}", "--no-structured-output")
    plan = _gm(tmp_path, "run", "start", "survey", "--recipe", "colour", "--batch",
               "--dry-run")
    _gm(tmp_path, "run", "apply", "--id", plan[0]["data"]["plan_id"], "--yes", check=False)

    assert len(fake_gemini.batch_names()) == 1, "the provider did create the batch"
    assert _summary(tmp_path)["run_state"] == "submission_unknown"


# ------------------------------------------------------------------ walk tooling

WALK = Path(__file__).with_name("operator_walk.py")
RUNBOOK = Path(__file__).parent / "operator_walk" / "RUNBOOK.md"


def _walk(*args: str, env: dict[str, str] | None = None) -> subprocess.CompletedProcess:
    import sys

    return subprocess.run([sys.executable, str(WALK), *args], capture_output=True, text=True,
                          env=env or os.environ.copy())


def _prepared(tmp_path: Path) -> Path:
    root = tmp_path / "walk"
    done = _walk("prepare", str(root), "--current-env")
    assert done.returncode == 0, done.stderr
    return root


def _rec(root: Path, *args: str, env: dict[str, str] | None = None):
    return subprocess.run([str(root / "rec"), *args], capture_output=True, text=True,
                          cwd=root / "user", env=env or os.environ.copy())


def _records(root: Path) -> list[dict]:
    path = root / "evidence" / "steps.jsonl"
    return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []


def _ws(root: Path) -> str:
    return str(root / "user" / "genmaster")


def test_prepare_builds_a_self_contained_fixture(tmp_path):
    root = _prepared(tmp_path)
    walk = json.loads((root / "walk.json").read_text())

    for name in ("rec", "audit", "coverage", "serve"):
        assert os.access(root / name, os.X_OK), name
    for name in ("RUNBOOK.md", "START.md", "user/survey.csv", "user/faults.csv",
                 "stubs/script.json", "home", "bin/genmaster"):
        assert (root / name).exists(), name
    assert set(walk["ports"]) == {"openai", "gemini"}
    assert walk["key_env"] == "WALK_STUB_KEY"
    assert set(walk["tools_sha256"]) >= {"operator_walk.py", "fake_provider.py",
                                         "fake_gemini.py", "RUNBOOK.md"}


def test_rec_preregisters_the_expectation_and_records_the_outcome(tmp_path):
    root = _prepared(tmp_path)
    data = str(root / "user" / "survey.csv")

    refused = _rec(root, "B1.01", "--expect", "exit=0", "--", "genmaster", "workspace")
    assert refused.returncode == 2 and "stub=" in refused.stderr
    assert _records(root) == []

    met = _rec(root, "B1.01", "--expect", "exit=0 stub=+0 workspace=changed event=result",
               "--", "genmaster", "--workspace", _ws(root), "--output", "jsonl",
               "project", "create", "survey", "--data", data)
    assert met.returncode == 0, met.stdout + met.stderr
    unmet = _rec(root, "B1.02", "--expect", "exit=0 stub=+0 workspace=changed",
                 "--", "genmaster", "--workspace", _ws(root), "project", "list")

    first, second = _records(root)
    assert first["step"] == "B1.01" and first["exit"] == 0 and first["met"] is True
    assert first["final_event"] == "result" and first["stub_delta"]["spend"] == 0
    assert any(path.endswith("project.yaml") for path in first["workspace_changes"])
    assert second["met"] is False and "workspace" in second["unmet"][0]
    assert "NOT MET" in unmet.stderr
    assert Path(first["stdout_path"]).read_text() == met.stdout


def test_rec_runs_commands_without_the_callers_environment(tmp_path):
    root = _prepared(tmp_path)
    env = {**os.environ, "SENTINEL_SECRET": "do-not-leak", "OPENAI_BASE_URL": "https://x.example"}

    _rec(root, "P-B0-01", "--expect", "exit=0 stub=+0", "--why", "environment check",
         "--", "env", env=env)
    _rec(root, "P-B0-02", "--expect", "exit=0 stub=+0", "--pass-env", "SENTINEL_SECRET",
         "--why", "pass-through check", "--", "env", env=env)

    hidden, passed = _records(root)
    assert "do-not-leak" not in Path(hidden["stdout_path"]).read_text()
    assert "OPENAI_BASE_URL" not in Path(hidden["stdout_path"]).read_text()
    assert "do-not-leak" in Path(passed["stdout_path"]).read_text()
    assert "do-not-leak" not in (root / "evidence" / "steps.jsonl").read_text()
    assert passed["passed_env"] == {"SENTINEL_SECRET": "present"}


@pytest.mark.parametrize("signum", [signal.SIGTERM, signal.SIGHUP])
def test_rec_removes_its_pid_file_when_it_is_signalled(tmp_path, signum):
    # An agent's shell can end a background rec when its tool call returns (walk T5).
    root = _prepared(tmp_path)
    pid_file = root / "evidence" / "running" / "P-B5-01.pid"
    recorder = subprocess.Popen(
        [str(root / "rec"), "P-B5-01", "--expect", "exit=0 stub=+0", "--why", "signal check",
         "--", "sleep", "30"], cwd=root / "user", stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    deadline = time.monotonic() + 10
    while not pid_file.exists() and time.monotonic() < deadline:
        time.sleep(0.05)
    assert pid_file.exists()

    recorder.send_signal(signum)
    recorder.wait(timeout=10)

    assert not pid_file.exists()


def test_serve_and_rec_count_spend_capable_requests(tmp_path):
    root = _prepared(tmp_path)
    walk = json.loads((root / "walk.json").read_text())
    server = subprocess.Popen([str(root / "serve")], stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, text=True)
    try:
        assert server.stdout is not None and "serving" in server.stdout.readline()
        gm = ["genmaster", "--workspace", _ws(root), "--output", "jsonl", "--no-input"]
        _rec(root, "B1.01", "--expect", "exit=0 stub=+0", "--", *gm, "project", "create",
             "survey", "--data", str(root / "user" / "survey.csv"))
        _rec(root, "B2.01", "--expect", "exit=0 stub=+0", "--", *gm, "recipe", "create",
             "survey", "colour", "--prompt-mode", "default", "--prompt-instructions",
             str(root / "user" / "codebook.txt"), "--field", "answer",
             "--no-structured-output", "--concurrency", "1", "--retry-count", "0",
             "--api-format", "openai-chat", "--model", "local-model",
             "--base-url", walk["openai_base_url"], "--api-key-env", walk["key_env"])
        preview = _rec(root, "B4.01", "--expect", "exit=0 stub=+0", "--", *gm, "run", "start",
                       "survey", "--recipe", "colour", "--dry-run")
        plan_id = json.loads(preview.stdout.splitlines()[0])["data"]["plan_id"]
        _rec(root, "B4.02", "--expect", "exit=0 stub=+12", "--", *gm, "run", "apply",
             "--id", plan_id, "--yes")
    finally:
        server.terminate()
        server.wait()

    records = _records(root)
    assert [r["met"] for r in records] == [True, True, True, True], records[-1]
    assert records[-1]["stub_delta"] == {"spend": 12, "openai": 12, "gemini_generate": 0,
                                         "gemini_batch_create": 0, "gemini_other": 0}


def test_audit_reports_met_unmet_altered_and_unrun_steps(tmp_path):
    root = _prepared(tmp_path)
    (root / "RUNBOOK.md").write_text(
        "## B9 Test stage\n\n| Step | Intent | Expect |\n| --- | --- | --- |\n"
        "| B9.01 | List workspace | `exit=0 stub=+0` |\n"
        "| B9.02 | List again | `exit=0 stub=+0` |\n"
        "| B9.03 | Never run | `exit=0 stub=+0` |\n")
    _rec(root, "B9.01", "--expect", "exit=0 stub=+0", "--", "genmaster", "workspace")
    _rec(root, "B9.02", "--expect", "exit=1 stub=+0", "--", "genmaster", "workspace")
    _rec(root, "P-B9-01", "--expect", "exit=0 stub=+0", "--why", "probe", "--",
         "genmaster", "--version")

    done = subprocess.run([str(root / "audit"), "B9"], capture_output=True, text=True)
    report = json.loads((root / "evidence" / "audit-B9.json").read_text())

    verdicts = {row["step"]: row["verdict"] for row in report["steps"]}
    assert verdicts == {"B9.01": "met", "B9.02": "expectation altered", "B9.03": "not run"}
    assert [p["step"] for p in report["probes"]] == ["P-B9-01"]
    assert report["runbook_amended"] is True and report["tools_intact"] is True
    assert done.returncode == 0


def test_coverage_counts_real_invocations_against_the_installed_command_tree(tmp_path):
    root = _prepared(tmp_path)
    gm = ["genmaster", "--workspace", _ws(root), "--output", "jsonl"]
    _rec(root, "B1.01", "--expect", "exit=0 stub=+0", "--", *gm, "project", "create",
         "survey", "--data", str(root / "user" / "survey.csv"))
    _rec(root, "B1.02", "--expect", "exit=0 stub=+0", "--", "genmaster", "project", "list",
         "--help")
    _rec(root, "B1.03", "--expect", "exit=2 stub=+0", "--", "genmaster", "project", "show",
         "--bogus")

    subprocess.run([str(root / "coverage")], capture_output=True, text=True, check=True)
    report = json.loads((root / "evidence" / "coverage.json").read_text())

    assert "project create" in report["commands_covered"]
    assert "project list" in report["commands_uncovered"], "--help is not a run"
    assert "project show" in report["commands_uncovered"], "a usage error is not a run"
    assert ["project create", "--data"] in report["pairs_covered"]
    assert ["--workspace"] == [g for g in report["globals_covered"] if g == "--workspace"]
    assert report["unknown_flags"] == [["project show", "--bogus"]]
    assert report["pairs_total"] == len(report["pairs_covered"]) + len(report["pairs_uncovered"])


def test_runbook_names_every_visible_command_and_parses():
    import typer.main

    from genmaster.cli.app import app

    def leaves(command, path):
        subs = getattr(command, "commands", None)
        if not subs:
            yield " ".join(path)
            return
        for name, sub in subs.items():
            if not getattr(sub, "hidden", False):
                yield from leaves(sub, [*path, name])

    text = RUNBOOK.read_text()
    missing = [c for c in leaves(typer.main.get_command(app), []) if f"`{c}" not in text]
    assert missing == []

    import importlib.util

    spec = importlib.util.spec_from_file_location("operator_walk", WALK)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    steps = module.runbook_steps(text)
    assert len(steps) >= 60
    for step in steps.values():
        module.parse_expect(step["expect"])
