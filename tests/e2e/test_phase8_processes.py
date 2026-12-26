"""Real CLI processes, real flock ownership, and a gated loopback provider."""

import json
import os
import pty
import re
import select
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

from genmaster.project.service import RecipeUpsertRequest
from tests._projects import create_project_with_recipe
from tests.e2e import fake_provider

EXECUTABLE = Path(sys.executable).parent / "genmaster"


def _read_terminal(fd, until=None, timeout=8):
    """Read a pseudo-terminal's output, without escape codes, until a text or end of output."""
    raw, deadline = b"", time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not select.select([fd], [], [], 0.1)[0]:
            continue
        try:
            chunk = os.read(fd, 65536)
        except OSError:  # the child closed its side
            break
        if not chunk:
            break
        raw += chunk
        text = re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", raw.decode(errors="replace"))
        if until is not None and until in text:
            return text
    return re.sub(r"\x1b\[[0-9;?]*[A-Za-z]", "", raw.decode(errors="replace"))


def wait_until(check, timeout=8):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if check():
            return
        time.sleep(0.02)
    raise AssertionError("CLI did not reach expected process/lock state")


@pytest.fixture
def running(tmp_path, request):
    ready, release = threading.Event(), threading.Event()
    calls = []

    class Handler(fake_provider.Handler):
        def do_POST(self):
            calls.append(1)
            ready.set()
            release.wait(8)
            try:
                super().do_POST()
            except (BrokenPipeError, ConnectionResetError):
                pass

    server = fake_provider.LoopbackHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    workspace = tmp_path / "workspace"
    project = workspace / "projects/demo"
    source, prompt = tmp_path / "source.csv", tmp_path / "prompt.txt"
    source.write_text("title\nOne\nTwo\nThree\n")
    prompt.write_text("Summarize.")
    create_project_with_recipe(
        project_root=project,
        project_name="demo",
        source_csv=source,
        recipe=RecipeUpsertRequest(
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["title"],
            structured_output=False,
            concurrency=1,
            api_format="openai-chat",
            base_url=f"http://127.0.0.1:{server.server_port}/v1",
            api_key_env="PHASE8_DUMMY_KEY",
            model="local-model",
        ),
    )
    env = {
        "PATH": str(EXECUTABLE.parent) + ":/usr/bin:/bin",
        "TERM": "dumb",
        "PHASE8_DUMMY_KEY": "local-stub-only",
    }
    selected = getattr(request, "param", "start")
    if selected.endswith("-no-ps"):
        # A sandbox that denies process inspection: neither process can run ps.
        selected = selected.removesuffix("-no-ps")
        env["PATH"] = str(EXECUTABLE.parent)
    command = selected.removeprefix("apply-")
    args = ["run", "start", "demo", "--yes"]
    if command == "one-shot":
        args = [
            "run",
            "one-shot",
            "--data",
            str(source),
            "--recipe-name",
            "summary",
            "--prompt-mode",
            "default",
            "--prompt-instructions",
            str(prompt),
            "--field",
            "title",
            "--api-format",
            "openai-chat",
            "--base-url",
            f"http://127.0.0.1:{server.server_port}/v1",
            "--api-key-env",
            "PHASE8_DUMMY_KEY",
            "--model",
            "local-model",
            "--concurrency",
            "1",
            "--yes",
        ]
    elif command in {"resume", "relocked-resume"}:
        from genmaster.runs.service import RunCreateRequest, create_run

        run_root = create_run(RunCreateRequest(project, "summary", "production", "run-1", None))
        if command == "relocked-resume":
            from genmaster.runs.locking import run_mutation_lock

            # An earlier command (apply, export, an earlier resume) already owned this lock.
            with run_mutation_lock(run_root):
                pass
        args = ["run", "resume", "demo", "run-1", "--yes"]
    elif command == "sample":
        from genmaster.project.sample_sets import SampleSetCreateRequest, create_sample_set

        create_sample_set(
            SampleSetCreateRequest(
                project_root=project,
                sample_set_name="trial",
                row_count=3,
            )
        )
        args = ["sample", "run", "demo", "--sample-set", "trial", "--recipe", "summary", "--yes"]
    if selected.startswith("apply-"):
        preview = subprocess.run(
            [
                str(EXECUTABLE),
                "--workspace",
                str(workspace),
                "--output",
                "jsonl",
                *args[:-1],
                "--dry-run",
            ],
            env=env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            check=True,
        )
        plan_id = json.loads(preview.stdout.splitlines()[0])["data"]["plan_id"]
        args = ["run", "apply", "--id", plan_id, "--yes"]
    process = subprocess.Popen(
        [str(EXECUTABLE), "--workspace", str(workspace), "--output", "jsonl", *args],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert ready.wait(8)
        root = next(workspace.glob("projects/*/runs/*/run.json")).parent
        yield workspace, root, process, release, calls, env
    finally:
        release.set()
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=8)
        server.shutdown()
        server.server_close()
        thread.join(5)


@pytest.mark.parametrize(
    "running",
    ["start", "relocked-resume", "apply-start", "apply-resume", "start-no-ps",
     "sample", "apply-sample"],
    indirect=True,
)
def test_run_stop_drains_the_lock_owner_and_waits_for_release(running):
    workspace, root, process, release, calls, env = running
    from genmaster.runs.locking import run_liveness

    owner = run_liveness(root)
    assert owner["lock_held"] is True
    assert owner["running"] is True
    assert owner["pid"] == process.pid
    # The run writes run_stopping straight to stdout when it acknowledges the stop request.
    # Release the parked call only after that: before it, the contract allows more dispatch.
    lines, acknowledged = [], threading.Event()

    def read_run_output():
        for line in process.stdout:
            lines.append(line)
            if '"kind": "run_stopping"' in line:
                acknowledged.set()

    reader = threading.Thread(target=read_run_output, daemon=True)
    reader.start()
    stopper = subprocess.Popen(
        [
            str(EXECUTABLE),
            "--workspace",
            str(workspace),
            "--output",
            "jsonl",
            "run",
            "stop",
            "demo",
            root.name,
        ],
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        assert acknowledged.wait(8), "the run did not acknowledge the stop request"
        assert stopper.poll() is None
        assert process.poll() is None
        release.set()
        output, errors = stopper.communicate(timeout=8)
        assert stopper.returncode == 0, errors + output
        assert json.loads(output.splitlines()[-1])["data"]["stopped"] is True
        process.wait(timeout=8)
        reader.join(8)
        output, errors = "".join(lines), process.stderr.read()
        assert process.returncode == 0, errors
        assert len(calls) == 1
        assert run_liveness(root)["lock_held"] is False
        progress = [
            json.loads(line)["data"]
            for line in output.splitlines()
            if json.loads(line)["event"] == "progress"
        ]
        assert any(
            item["kind"] == "run_stopping" and item["inflight_jobs"] == 1 for item in progress
        )
        assert all(item["observed_at"] for item in progress)
    finally:
        if stopper.poll() is None:
            stopper.kill()
        stopper.communicate(timeout=5)


@pytest.mark.parametrize("running", ["start", "start-no-ps"], indirect=True)
def test_status_of_an_executing_run_says_wait_not_resolve(running):
    # The in-flight row has a dispatch marker and no response yet; it is not a failure.
    workspace, root, process, release, calls, env = running
    result = subprocess.run(
        [
            str(EXECUTABLE),
            "--workspace",
            str(workspace),
            "--output",
            "jsonl",
            "run",
            "status",
            "demo",
            root.name,
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    release.set()
    assert result.returncode == 0, result.stderr
    summary = json.loads(result.stdout.splitlines()[-1])["data"]["summary"]
    assert summary["liveness"]["running"] is True
    assert summary["run_state"] == "running"
    assert summary["next_action"] == "wait"


def test_watch_stays_open_after_completion_and_quit_does_not_mutate(running):
    workspace, root, process, release, calls, env = running
    release.set()
    process.communicate(timeout=8)
    before = {str(file): file.read_bytes() for file in root.rglob("*") if file.is_file()}
    # The watch draws in a terminal; a pipe would hold every frame until exit, leaving no
    # sign that startup finished and Ctrl-C is the watch's own quit rather than an interrupt.
    terminal, child_side = pty.openpty()
    watcher = subprocess.Popen(
        [
            str(EXECUTABLE),
            "--workspace",
            str(workspace),
            "run",
            "status",
            "demo",
            root.name,
            "--watch",
        ],
        env={**env, "TERM": "xterm"},  # Rich draws live frames only on a capable terminal
        stdin=child_side,
        stdout=child_side,
        stderr=subprocess.PIPE,
        text=True,
    )
    os.close(child_side)
    try:
        output = _read_terminal(terminal, until="Run Status")
        assert "Run Status" in output, "the watch drew no status"
        time.sleep(1.2)
        assert watcher.poll() is None
        watcher.send_signal(signal.SIGINT)
        output += _read_terminal(terminal)
        errors = watcher.communicate(timeout=5)[1]
        assert watcher.returncode == 0, errors
        assert "complete" in output
        assert "export" in output
        assert before == {
            str(file): file.read_bytes() for file in root.rglob("*") if file.is_file()
        }
        assert len(calls) == 3
    finally:
        if watcher.poll() is None:
            watcher.kill()
        watcher.communicate(timeout=5)
        os.close(terminal)


def test_stop_refuses_an_unrelated_process_even_while_lock_is_held(running):
    workspace, root, process, release, calls, env = running
    # Keep the real lock held, but replace its metadata with another live process.
    from genmaster.runs.locking import process_identity

    path = root / ".genmaster.lock"
    with path.open("w") as stream:
        json.dump(
            {
                "pid": os.getpid(),
                "process_start": process_identity(os.getpid())[0],
                "started_at": "now",
                "command": "genmaster run start",
            },
            stream,
        )
    result = subprocess.run(
        [
            str(EXECUTABLE),
            "--workspace",
            str(workspace),
            "--output",
            "jsonl",
            "run",
            "stop",
            "demo",
            root.name,
        ],
        env=env,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 1
    assert "nothing was stopped" in result.stdout
    assert "kill" not in result.stdout
    assert process.poll() is None
    release.set()


@pytest.mark.parametrize(
    "running",
    [
        "one-shot",
        "resume",
        "sample",
        "apply-start",
        "apply-one-shot",
        "apply-resume",
        "apply-sample",
    ],
    indirect=True,
)
def test_first_signal_drains_each_cli_execution_path(running):
    workspace, root, process, release, calls, env = running
    process.send_signal(signal.SIGTERM)
    time.sleep(0.15)
    assert process.poll() is None
    release.set()
    output, errors = process.communicate(timeout=8)
    assert process.returncode == 0, errors
    from genmaster.runs.storage import RunStorage

    counts = RunStorage(root).snapshot().run.job_counts
    assert counts == {"completed": 1, "pending": 2}
    assert len(calls) == 1
    records = [json.loads(line) for line in output.splitlines()]
    assert records[-1]["event"] == "result"
    assert any(
        item["event"] == "progress" and item["data"]["kind"] == "run_stopping" for item in records
    )


def test_second_ctrl_c_jsonl_ends_with_one_error_and_recoverable_markers(running):
    workspace, root, process, release, calls, env = running
    from genmaster.runs.storage import RunStorage

    process.send_signal(signal.SIGINT)
    time.sleep(.15)
    process.send_signal(signal.SIGINT)
    output, errors = process.communicate(timeout=2)
    assert process.returncode == 1, errors
    records = [json.loads(line) for line in output.splitlines()]
    assert records[-1]["event"] == "error"
    assert len([item for item in records if item["event"] in {"result", "error"}]) == 1
    evidence = RunStorage(root).snapshot().attempts[("0001", "attempt_001")]
    assert evidence.dispatches
    assert len(calls) == 1
