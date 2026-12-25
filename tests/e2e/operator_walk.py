#!/usr/bin/env python3
"""Tools for the phase-10 operator walk (plan retired:
`fb83c16:docs/specs/2026-10-12-phase-10-evaluation-plan.md` in the private archive).

Not collected by pytest. `prepare` builds a self-contained walk directory; the other
subcommands run inside it through the wrappers `prepare` writes, under the installed
package's own Python:

    uv run python tests/e2e/operator_walk.py prepare DIR [--wheel PATH | --current-env]
    DIR/serve                                   # both stubs; reloads stubs/script.json
    DIR/rec STEP --expect "exit=0 stub=+0" [--why TEXT] [--pass-env NAME] -- COMMAND...
    DIR/audit [STAGE]                           # records against the runbook
    DIR/coverage                                # commands and flags actually run

`rec` is the evidence source. It runs one command under an allowlisted environment, with
the expectation registered before the command starts, and appends one record to
evidence/steps.jsonl: exit status, final JSONL event, spend-capable stub requests, and the
files that changed under user/.
"""

from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import socket
import subprocess
import sys
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

HERE = Path(__file__).resolve().parent
KEY_ENV = "WALK_STUB_KEY"
TOOLS = ("operator_walk.py", "fake_provider.py", "fake_gemini.py")
STEP_ID = re.compile(r"^(B\d+\.\d+|P-B\d+-\d+|R-[A-Za-z0-9.\-]+)$")
RUNBOOK_ROW = re.compile(r"^\|\s*(B(\d+)\.\d+)\s*\|(.*)\|\s*`([^`]*)`\s*\|\s*$")
COLOURS = ["red", "green", "blue", "yellow", "white", "black", "orange", "purple"]
# A 1x1 transparent PNG, so attachment rows carry a real image file.
PIXEL = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360000002000154a24f5d0000000049454e44ae426082")


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _walk(root: Path) -> dict[str, Any]:
    return json.loads((root / "walk.json").read_text())


# --------------------------------------------------------------------------- prepare


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _write_data(user: Path) -> None:
    def rows(texts: list[str]) -> str:
        return "id,answer\n" + "".join(f'{n},"{t}"\n' for n, t in enumerate(texts, 1))

    said = [f"The respondent mentioned the colour {COLOURS[n % 8]}." for n in range(1, 13)]
    (user / "survey.csv").write_text(rows(said))
    (user / "bom.csv").write_text("﻿" + rows(said[:3]), encoding="utf-8")
    (user / "faults.csv").write_text(rows([
        said[0], "FAULT-400 the provider refuses this row.",
        "FAULT-500 the provider fails after receiving this row.",
        "FAULT-429 the provider rate-limits this row.",
        "FAULT-BADJSON the provider returns text that is not JSON.", said[1]]))
    (user / "hang.csv").write_text(rows(
        [*said[:3], "FAULT-HANG the provider never answers this row.", *said[3:5]]))
    (user / "codebook.txt").write_text(
        "Name the colour the respondent mentioned, as one lower-case word.\n")
    (user / "template.txt").write_text(
        "Row {id}. Answer: {answer}\nName the colour mentioned, as one lower-case word.\n")
    (user / "schema.json").write_text(json.dumps({
        "type": "object", "properties": {"colour": {"type": "string"}},
        "required": ["colour"], "additionalProperties": False}, indent=2) + "\n")
    attachments = user / "attachments"
    attachments.mkdir()
    (attachments / "note.txt").write_text("A note attached to row 1.\n")
    (attachments / "pixel.png").write_bytes(PIXEL)
    (user / "attach.csv").write_text(
        "id,answer,file\n"
        f'1,"{said[0]}",{attachments / "note.txt"}\n'
        f'2,"{said[1]}",{attachments / "pixel.png"}\n'
        f'3,"{said[2]}",\n')
    (user / "perrow.csv").write_text(
        "id,answer,recipe,options\n"
        f'1,"{said[0]}",colour,"{{""temperature"": 0.2}}"\n'
        f'2,"{said[1]}",mood,\n3,"{said[2]}",,\n')
    (user / "live.csv").write_text(rows(said[:3]))
    docs = user / "docs"
    (docs / "nested").mkdir(parents=True)
    (docs / "first.txt").write_text("The respondent mentioned the colour red.\n")
    (docs / "nested" / "second.txt").write_text("The respondent mentioned the colour blue.\n")


def _install(root: Path, args: argparse.Namespace) -> tuple[Path, Path, str | None]:
    if args.current_env:
        genmaster = shutil.which("genmaster") or str(Path(sys.executable).parent / "genmaster")
        return Path(sys.executable), Path(genmaster), None
    wheel = args.wheel
    if wheel is None:
        repo = HERE.parents[1]
        subprocess.run(["uv", "build", "--wheel", "--out-dir", str(root / "dist")], cwd=repo,
                       check=True, capture_output=True)
        [wheel] = list((root / "dist").glob("*.whl"))
    subprocess.run(["uv", "venv", str(root / "venv"), "--python", "3.12", "-q"], check=True)
    python = root / "venv" / "bin" / "python"
    subprocess.run(["uv", "pip", "install", "-q", "--python", str(python), str(wheel)],
                   check=True)
    return python, root / "venv" / "bin" / "genmaster", str(wheel)


def prepare(root: Path, args: argparse.Namespace) -> None:
    root = root.resolve()
    if root.exists() and any(root.iterdir()):
        raise SystemExit(f"prepare: {root} is not empty")
    for folder in ("bin", "home", "user", "stubs", "tools", "evidence/out", "evidence/running"):
        (root / folder).mkdir(parents=True, exist_ok=True)
    python, genmaster, wheel = _install(root, args)
    (root / "bin" / "genmaster").symlink_to(genmaster)
    for name in TOOLS:
        shutil.copy2(HERE / name, root / "tools" / name)
    for name in ("RUNBOOK.md", "START.md"):
        shutil.copy2(HERE / "operator_walk" / name, root / name)
    shutil.copy2(HERE / "operator_walk" / "RUNBOOK.md", root / "tools" / "RUNBOOK.orig.md")
    _write_data(root / "user")
    faults = {"FAULT-400": {"kind": "http_error", "status": 400, "message": "invalid request"},
              "FAULT-500": {"kind": "http_error", "status": 500, "message": "server error"},
              "FAULT-429": {"kind": "http_error", "status": 429,
                            "headers": {"Retry-After": "1"}},
              "FAULT-BADJSON": {"kind": "bad_json"}, "FAULT-HANG": {"kind": "hang"}}
    default = {"openai": faults,
               "gemini": {k: v for k, v in faults.items() if v["kind"] == "http_error"},
               "gemini_batch_states": ["JOB_STATE_PENDING", "JOB_STATE_RUNNING",
                                       "JOB_STATE_SUCCEEDED"],
               "gemini_batch_create": "ok"}
    variants = {"default": default, "batch-drop": {**default, "gemini_batch_create": "drop"},
                "batch-fail": {**default, "gemini_batch_states": [
                    "JOB_STATE_PENDING", "JOB_STATE_FAILED"]}}
    for name, script in variants.items():
        text = json.dumps(script, indent=2) + "\n"
        (root / "stubs" / f"script.{name}.json").write_text(text)
        if name == "default":
            (root / "stubs" / "script.json").write_text(text)
    ports = {"openai": _free_port(), "gemini": _free_port()}
    repo = HERE.parents[1]
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, capture_output=True,  # noqa: E731
                                    text=True).stdout.strip()
    version = subprocess.run([str(genmaster), "--version"], capture_output=True,
                             text=True).stdout.strip()
    (root / "walk.json").write_text(json.dumps({
        "created": _now(), "commit": git("rev-parse", "HEAD"),
        "tree_dirty": bool(git("status", "--porcelain")),
        "wheel": wheel, "wheel_sha256": _sha(Path(wheel)) if wheel else None,
        "python": str(python), "genmaster": str(genmaster), "genmaster_version": version,
        "ports": ports, "openai_base_url": f"http://127.0.0.1:{ports['openai']}/v1",
        "gemini_base_url": f"http://127.0.0.1:{ports['gemini']}",
        "key_env": KEY_ENV, "workspace": str(root / "user" / "genmaster"), "repo": str(repo),
        "data_sha256": {str(p.relative_to(root / "user")): _sha(p)
                        for p in sorted((root / "user").rglob("*")) if p.is_file()},
        "tools_sha256": {**{n: _sha(root / "tools" / n) for n in TOOLS},
                         "RUNBOOK.md": _sha(root / "RUNBOOK.md")},
    }, indent=2) + "\n")
    for name in ("rec", "audit", "coverage", "serve"):
        wrapper = root / name
        wrapper.write_text("#!/bin/sh\nexec " + " ".join(shlex.quote(p) for p in (
            str(python), str(root / "tools" / "operator_walk.py"), name, str(root)))
            + ' "$@"\n')
        wrapper.chmod(0o755)
    print(f"walk prepared at {root}\n  genmaster {version} ({wheel or 'current environment'})"
          f"\n  start the stubs with {root / 'serve'}; then hand START.md to the operator")


# ----------------------------------------------------------------------------- serve


def serve(root: Path) -> None:
    sys.path.insert(0, str(HERE))
    import fake_gemini
    import fake_provider

    walk = _walk(root)
    fake_provider.RECORD_PATH = root / "stubs" / "openai.jsonl"
    fake_gemini.RECORD_PATH = root / "stubs" / "gemini.jsonl"
    script_path = root / "stubs" / "script.json"

    def load() -> None:
        script = json.loads(script_path.read_text())
        fake_provider.SCRIPT.clear()
        fake_provider.SCRIPT.update(script.get("openai", {}))
        fake_gemini.SCRIPT.clear()
        fake_gemini.SCRIPT.update(script.get("gemini", {}))
        fake_gemini.BATCH_STATES[:] = script.get("gemini_batch_states") or [
            "JOB_STATE_PENDING", "JOB_STATE_RUNNING", "JOB_STATE_SUCCEEDED"]
        create = script.get("gemini_batch_create", "ok")
        fake_gemini.BATCH_CREATE_DROP = create == "drop"
        fake_gemini.BATCH_CREATE_ERROR = create if isinstance(create, dict) else None

    load()
    fake_provider.serve(walk["ports"]["openai"])
    fake_gemini.serve(walk["ports"]["gemini"])
    print(f"serving openai-chat on {walk['openai_base_url']} and gemini on "
          f"{walk['gemini_base_url']}; edit {script_path} to change faults", flush=True)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    seen = script_path.stat().st_mtime
    while True:
        time.sleep(0.5)
        if script_path.stat().st_mtime != seen:
            seen = script_path.stat().st_mtime
            load()
            print(f"{_now()} reloaded {script_path.name}", flush=True)


# ------------------------------------------------------------------------------- rec


def parse_expect(text: str) -> dict[str, Any]:
    expect: dict[str, Any] = {"has": [], "lacks": []}
    for token in shlex.split(text):
        match = re.match(r"^(exit|stub|reads|event|workspace|has|lacks)(=|!=|<=)(.*)$", token)
        if not match:
            raise ValueError(f"cannot read expectation {token!r}")
        key, op, value = match.groups()
        if key in ("has", "lacks"):
            expect[key].append(value)
        elif key == "exit":
            expect["exit"] = (op, int(value))
        elif key in ("stub", "reads"):
            expect[key] = (op, int(value.lstrip("+")))
        elif key == "workspace" and value not in ("changed", "unchanged"):
            raise ValueError("workspace must be changed or unchanged")
        else:
            expect[key] = value
    if "exit" not in expect or "stub" not in expect:
        raise ValueError("an expectation must state exit= and stub= before the command runs")
    return expect


def _unmet(expect: dict[str, Any], record: dict[str, Any], output: str) -> list[str]:
    unmet = []
    op, code = expect["exit"]
    if (record["exit"] == code) != (op == "="):
        unmet.append(f"exit: expected {op}{code}, got {record['exit']}")
    for key, field in (("stub", "spend"), ("reads", "gemini_other")):
        if key not in expect:
            continue
        op, count = expect[key]
        seen = record["stub_delta"][field]
        if (op == "=" and seen != count) or (op == "<=" and seen > count) or (
                op == "!=" and seen == count):
            unmet.append(f"{key}: expected {op}+{count}, got +{seen}")
    if "event" in expect and record["final_event"] != expect["event"]:
        unmet.append(f"event: expected {expect['event']}, got {record['final_event']}")
    if "workspace" in expect:
        changed = "changed" if record["workspace_changes"] else "unchanged"
        if changed != expect["workspace"]:
            unmet.append(f"workspace: expected {expect['workspace']}, got {changed}")
    unmet += [f"has: {t!r} not in output" for t in expect["has"] if t not in output]
    unmet += [f"lacks: {t!r} in output" for t in expect["lacks"] if t in output]
    return unmet


def _stub_counts(root: Path) -> dict[str, int]:
    counts = {"openai": 0, "gemini_generate": 0, "gemini_batch_create": 0, "gemini_other": 0}
    openai = root / "stubs" / "openai.jsonl"
    if openai.exists():
        counts["openai"] = sum(1 for line in openai.open() if line.strip())
    gemini = root / "stubs" / "gemini.jsonl"
    if gemini.exists():
        for line in gemini.open():
            if not line.strip():
                continue
            call = json.loads(line)
            path = call["path"].split("?")[0]
            if call["method"] == "POST" and path == "/v1beta/interactions":
                counts["gemini_generate"] += 1
            elif call["method"] == "POST" and path.endswith(":batchGenerateContent"):
                counts["gemini_batch_create"] += 1
            else:
                counts["gemini_other"] += 1
    return counts


def _manifest(user: Path) -> dict[str, str]:
    return {str(p.relative_to(user)): _sha(p) for p in sorted(user.rglob("*")) if p.is_file()}


def rec(root: Path, argv: list[str]) -> int:
    if "--" not in argv:
        print("rec: usage: rec STEP --expect TEXT [--why TEXT] [--pass-env NAME] -- COMMAND",
              file=sys.stderr)
        return 2
    split = argv.index("--")
    parser = argparse.ArgumentParser(prog="rec")
    parser.add_argument("step")
    parser.add_argument("--expect", required=True)
    parser.add_argument("--why", default="")
    parser.add_argument("--pass-env", action="append", default=[])
    args = parser.parse_args(argv[:split])
    command = argv[split + 1:]
    try:
        expect = parse_expect(args.expect)
    except ValueError as error:
        print(f"rec: {error}", file=sys.stderr)
        return 2
    if not STEP_ID.match(args.step) or not command:
        print("rec: step IDs are B<stage>.<n>, P-B<stage>-<n> or R-<id>; a command is needed",
              file=sys.stderr)
        return 2
    if args.step.startswith("P-") and not args.why:
        print("rec: a probe needs --why", file=sys.stderr)
        return 2

    walk = _walk(root)
    env = {"HOME": str(root / "home"), "PATH": f"{root / 'bin'}:/usr/bin:/bin:/usr/sbin:/sbin",
           "TERM": "dumb", "LANG": "en_US.UTF-8", "TMPDIR": os.environ.get("TMPDIR", "/tmp"),
           KEY_ENV: "local-stub-only"}
    passed = {}
    for name in args.pass_env:
        passed[name] = "present" if name in os.environ else "missing"
        if name in os.environ:
            env[name] = os.environ[name]
    running = root / "evidence" / "running"
    concurrent = sorted(p.stem for p in running.glob("*.pid"))
    tag = f"{args.step}-{os.getpid()}"
    out_path = root / "evidence" / "out" / f"{tag}.out"
    err_path = root / "evidence" / "out" / f"{tag}.err"
    before_stub, before_files = _stub_counts(root), _manifest(root / "user")
    started, clock = _now(), time.monotonic()
    # A shell that ends a background rec must not leave a stale PID file behind.
    for signum in (signal.SIGTERM, signal.SIGHUP):
        signal.signal(signum, lambda number, _: sys.exit(128 + number))
    process = subprocess.Popen(command, env=env, stdout=subprocess.PIPE,
                               stderr=subprocess.PIPE, text=True)
    try:
        (running / f"{args.step}.pid").write_text(f"{process.pid}\n")
        stdout, stderr = process.communicate()
    finally:
        (running / f"{args.step}.pid").unlink(missing_ok=True)
    out_path.write_text(stdout)
    err_path.write_text(stderr)
    sys.stdout.write(stdout)
    sys.stderr.write(stderr)
    after_stub, after_files = _stub_counts(root), _manifest(root / "user")
    delta = {k: after_stub[k] - before_stub[k] for k in after_stub}
    delta = {"spend": delta["openai"] + delta["gemini_generate"]
             + delta["gemini_batch_create"], **delta}
    changes = sorted(
        [f"+{p}" for p in after_files.keys() - before_files.keys()]
        + [f"-{p}" for p in before_files.keys() - after_files.keys()]
        + [f"~{p}" for p in after_files.keys() & before_files.keys()
           if after_files[p] != before_files[p]])
    final_event = None
    for line in stdout.splitlines():
        try:
            final_event = json.loads(line).get("event", final_event)
        except (json.JSONDecodeError, AttributeError):
            continue
    record = {"step": args.step, "why": args.why, "expect": args.expect, "argv": command,
              "cwd": os.getcwd(), "passed_env": passed, "concurrent_steps": concurrent,
              "started": started, "seconds": round(time.monotonic() - clock, 2),
              "exit": process.returncode, "final_event": final_event, "stub_delta": delta,
              "workspace_changes": changes[:200], "stdout_path": str(out_path),
              "stderr_path": str(err_path), "commit": walk["commit"]}
    record["unmet"] = _unmet(expect, record, stdout + stderr)
    record["met"] = not record["unmet"]
    log = root / "evidence" / "steps.jsonl"
    with log.open("a+") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        handle.seek(0)
        record["seq"] = sum(1 for _ in handle) + 1
        handle.write(json.dumps(record) + "\n")
    verdict = "MET" if record["met"] else "NOT MET: " + "; ".join(record["unmet"])
    print(f"rec #{record['seq']} {args.step}: exit={record['exit']} event={final_event} "
          f"stub=+{delta['spend']} workspace={len(changes)} change(s) -> {verdict}",
          file=sys.stderr)
    return process.returncode if process.returncode >= 0 else 128 - process.returncode


# ----------------------------------------------------------------------------- audit


def runbook_steps(text: str) -> dict[str, dict[str, str]]:
    steps = {}
    for line in text.splitlines():
        match = RUNBOOK_ROW.match(line.strip())
        if match:
            step, stage, intent, expect = match.groups()
            steps[step] = {"stage": f"B{stage}", "intent": intent.strip(), "expect": expect}
    return steps


def _records(root: Path) -> list[dict[str, Any]]:
    log = root / "evidence" / "steps.jsonl"
    return [json.loads(line) for line in log.open()] if log.exists() else []


def audit(root: Path, stage: str | None) -> None:
    walk = _walk(root)
    steps = runbook_steps((root / "RUNBOOK.md").read_text())
    records = _records(root)
    latest: dict[str, dict[str, Any]] = {}
    for record in records:
        latest[record["step"]] = record

    def in_stage(step: str) -> bool:
        return stage is None or step.startswith(f"{stage}.") or step.startswith(f"P-{stage}-") \
            or step.startswith(f"R-{stage}.")

    rows = []
    for step, spec in steps.items():
        if not in_stage(step):
            continue
        record = latest.get(step)
        if record is None:
            verdict = "not run"
        elif sorted(shlex.split(record["expect"])) != sorted(shlex.split(spec["expect"])):
            verdict = "expectation altered"
        else:
            verdict = "met" if record["met"] else "not met"
        rows.append({"step": step, "intent": spec["intent"], "verdict": verdict,
                     "runbook_expect": spec["expect"],
                     "recorded_expect": record and record["expect"],
                     "unmet": record and record["unmet"], "seq": record and record["seq"]})
    probes = [{"step": r["step"], "why": r["why"], "met": r["met"], "unmet": r["unmet"],
               "seq": r["seq"]} for r in records
              if in_stage(r["step"]) and r["step"].startswith(("P-", "R-"))]
    unlisted = sorted({r["step"] for r in records if in_stage(r["step"])
                       and r["step"] not in steps and not r["step"].startswith(("P-", "R-"))})
    tools_intact = all(_sha(root / "tools" / n) == walk["tools_sha256"][n] for n in TOOLS)
    report = {"stage": stage or "all", "audited": _now(), "steps": rows, "probes": probes,
              "unlisted_steps": unlisted, "tools_intact": tools_intact,
              "runbook_amended": _sha(root / "RUNBOOK.md") != walk["tools_sha256"]["RUNBOOK.md"]}
    (root / "evidence" / f"audit-{stage or 'all'}.json").write_text(
        json.dumps(report, indent=2) + "\n")
    counts: dict[str, int] = {}
    for row in rows:
        counts[row["verdict"]] = counts.get(row["verdict"], 0) + 1
    print(f"audit {report['stage']}: " + ", ".join(f"{v} {k}" for k, v in sorted(
        counts.items())) + f"; {len(probes)} probe/rerun record(s); tools intact: "
          f"{tools_intact}; runbook amended: {report['runbook_amended']}")
    for row in rows:
        if row["verdict"] != "met":
            print(f"  {row['step']} {row['verdict']}: {row['unmet'] or row['intent']}")
    for name in unlisted:
        print(f"  {name}: recorded but not in the runbook")


# -------------------------------------------------------------------------- coverage


def coverage(root: Path) -> None:
    import typer.main

    from genmaster.cli.app import app

    tree = typer.main.get_command(app)
    skip = {"--help", "--install-completion", "--show-completion"}

    def flags(command: Any) -> dict[str, bool]:
        return {o: bool(getattr(p, "is_flag", False) or getattr(p, "count", False))
                for p in command.params if not getattr(p, "hidden", False)
                for o in [*p.opts, *p.secondary_opts] if o.startswith("--") and o not in skip}

    leaves: dict[str, set[str]] = {}

    def walk_tree(command: Any, path: list[str]) -> None:
        subs = getattr(command, "commands", None)
        if not subs:
            leaves[" ".join(path)] = set(flags(command))
            return
        for name, sub in subs.items():
            if not getattr(sub, "hidden", False):
                walk_tree(sub, [*path, name])

    walk_tree(tree, [])
    global_flags = flags(tree)
    covered_commands: set[str] = set()
    covered_pairs: set[tuple[str, str]] = set()
    covered_globals: set[str] = set()
    unknown: set[tuple[str, str]] = set()
    for record in _records(root):
        argv = record["argv"]
        start = next((i for i, t in enumerate(argv) if Path(t).name == "genmaster"), None)
        if start is None:
            continue
        tokens = argv[start + 1:]
        counts = "--help" not in tokens and record["exit"] != 2
        used_globals, i = [], 0
        while i < len(tokens) and tokens[i].startswith("--"):
            name = tokens[i].split("=")[0]
            used_globals.append(name)
            i += 2 if name in global_flags and not global_flags[name] and "=" not in tokens[i] \
                else 1
        path: list[str] = []
        while i < len(tokens) and any(c == " ".join([*path, tokens[i]]) or c.startswith(
                " ".join([*path, tokens[i]]) + " ") for c in leaves):
            path.append(tokens[i])
            i += 1
        command = " ".join(path)
        if counts:
            covered_globals.update(g for g in used_globals if g in global_flags)
        if command not in leaves:
            continue
        for token in tokens[i:]:
            name = token.split("=")[0]
            if not name.startswith("--") or name in skip:
                continue
            if name not in leaves[command]:
                unknown.add((command, name))
            elif counts:
                covered_pairs.add((command, name))
        if counts:
            covered_commands.add(command)
    all_pairs = {(c, f) for c, fs in leaves.items() for f in fs}
    report = {
        "measured": _now(), "commands_total": len(leaves),
        "commands_covered": sorted(covered_commands),
        "commands_uncovered": sorted(set(leaves) - covered_commands),
        "pairs_total": len(all_pairs), "pairs_covered": sorted(map(list, covered_pairs)),
        "pairs_uncovered": sorted(map(list, all_pairs - covered_pairs)),
        "globals_covered": sorted(covered_globals),
        "globals_uncovered": sorted(set(global_flags) - covered_globals),
        "unknown_flags": sorted(map(list, unknown)),
        "rule": "covered = appeared in a recorded run that was not --help and did not exit 2",
    }
    (root / "evidence" / "coverage.json").write_text(json.dumps(report, indent=2) + "\n")
    print(f"commands {len(covered_commands)}/{len(leaves)}; command-flag pairs "
          f"{len(covered_pairs)}/{len(all_pairs)}; globals "
          f"{len(covered_globals)}/{len(global_flags)}")
    for name in report["commands_uncovered"]:
        print(f"  command not run: {name}")
    for command, flag in report["pairs_uncovered"]:
        print(f"  flag not run: {command} {flag}")
    for command, flag in report["unknown_flags"]:
        print(f"  unknown flag used: {command} {flag}")


# ------------------------------------------------------------------------------ main


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) >= 2 and argv[0] in ("rec", "audit", "coverage", "serve"):
        action, root, rest = argv[0], Path(argv[1]), argv[2:]
        if action == "rec":
            return rec(root, rest)
        if action == "audit":
            audit(root, rest[0] if rest else None)
        elif action == "coverage":
            coverage(root)
        else:
            serve(root)
        return 0
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    sub = parser.add_subparsers(dest="action", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("dir", type=Path)
    source = p.add_mutually_exclusive_group()
    source.add_argument("--wheel", type=Path, help="install this wheel instead of building one")
    source.add_argument("--current-env", action="store_true",
                        help="use the calling environment's genmaster (tests only)")
    args = parser.parse_args(argv)
    prepare(args.dir, args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
