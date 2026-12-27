#!/usr/bin/env python3
"""Acceptance walk for the forecast-to-execution TTY boundary.

The walk proves first-interrupt draining and second-interrupt cancellation.
It uses the installed ``genmaster`` executable and a local, gated copy of
the repository's fake OpenAI-compatible provider. It holds two requests while
a third stays queued, then checks the live region
stops before either the partial result or cancellation summary is printed.

The monitor refreshes one local region of the normal terminal, so this walk
partitions the capture by the question that starts the run and the sentence that
opens the result, rather than by alternate-screen control bytes. The bytes hold
every redraw; the screen that is left must hold one frame.
"""

from __future__ import annotations

import json
import os
import pty
import re
import select
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import termios
import threading
import time
from http.server import ThreadingHTTPServer
from pathlib import Path

import fake_provider

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from tests._terminal import screen  # noqa: E402

_ALT_ENTER = b"\x1b[?1049h"
_ALT_EXIT = b"\x1b[?1049l"
_SHOW_CURSOR = b"\x1b[?25h"
_ANSI_RE = re.compile(rb"\x1b(?:\[[0-?]*[ -/]*[@-~]|\][^\x07]*(?:\x07|\x1b\\))")

_EXECUTION_HEADING = "Sending 3 rows:"
_CANCELLED = "Run cancelled by user."
_RESULT = "2 rows have a response"
_DRAINING = "Stopped: finishing 2 requests already sent;"


class _GatedServer(ThreadingHTTPServer):
    gate: threading.Event
    started: threading.Event
    requests: int = 0
    request_lock: threading.Lock


class _GatedHandler(fake_provider.Handler):
    """Hold the first provider request until the TTY monitor is interrupted."""

    def do_POST(self) -> None:  # noqa: N802 - stdlib handler signature
        gate = self.server.gate  # type: ignore[attr-defined]
        with self.server.request_lock:  # type: ignore[attr-defined]
            self.server.requests += 1  # type: ignore[attr-defined]
            if self.server.requests == 2:  # type: ignore[attr-defined]
                self.server.started.set()  # type: ignore[attr-defined]
        if not gate.wait(timeout=8):
            return
        try:
            super().do_POST()
        except (BrokenPipeError, ConnectionResetError):
            # Ctrl-C closes the request socket before the gate is released.
            return


def _write(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8")
    return path


def _start_provider() -> _GatedServer:
    server = _GatedServer(("127.0.0.1", 0), _GatedHandler)
    server.gate = threading.Event()
    server.started = threading.Event()
    server.request_lock = threading.Lock()
    return server


def _serve_provider(server: _GatedServer) -> threading.Thread:
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return thread


def _stop_provider(server: _GatedServer, thread: threading.Thread) -> None:
    server.gate.set()
    server.shutdown()
    server.server_close()
    thread.join(timeout=5)


def _set_terminal_size(fd: int, *, width: int, lines: int = 40) -> None:
    fcntl_size = struct.pack("HHHH", lines, width, 0, 0)
    import fcntl

    fcntl.ioctl(fd, termios.TIOCSWINSZ, fcntl_size)


def _spawn_tty(executable: str, workdir: Path, *, width: int, plan_id: str) -> tuple[int, int]:
    pid, master_fd = pty.fork()
    if pid == 0:
        _set_terminal_size(0, width=width)
        child_env = os.environ.copy()
        child_env.update(
            {
                "TERM": "xterm-256color",
                "COLUMNS": str(width),
                "LINES": "40",
                "OPENAI_API_KEY": "test-key",
            }
        )
        os.chdir(workdir)
        os.execvpe(executable, [executable, "run", "apply", "--id", plan_id], child_env)
        raise AssertionError("execvpe returned")
    _set_terminal_size(master_fd, width=width)
    return pid, master_fd


def _read_available(master_fd: int, output: bytearray) -> bool:
    try:
        chunk = os.read(master_fd, 8192)
    except OSError:
        return False
    if not chunk:
        return False
    output.extend(chunk)
    return True


def _wait_for(
    master_fd: int,
    output: bytearray,
    needles: tuple[bytes, ...],
    *,
    timeout: float = 12,
) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if all(needle in output for needle in needles):
            return
        ready, _, _ = select.select([master_fd], [], [], 0.2)
        if ready and not _read_available(master_fd, output):
            break
    missing = ", ".join(repr(needle) for needle in needles if needle not in output)
    raise AssertionError(
        f"PTY did not produce {missing}\n{_ansi_stripped(bytes(output))[-4000:]}"
    )


def _finish_process(pid: int, master_fd: int, output: bytearray) -> int:
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        ready, _, _ = select.select([master_fd], [], [], 0.2)
        if ready:
            _read_available(master_fd, output)
        waited, status = os.waitpid(pid, os.WNOHANG)
        if waited == pid:
            while _read_available(master_fd, output):
                pass
            return os.waitstatus_to_exitcode(status)
    os.kill(pid, signal.SIGKILL)
    _, status = os.waitpid(pid, 0)
    raise AssertionError(f"PTY process timed out (exit {os.waitstatus_to_exitcode(status)})")


def _ansi_stripped(value: bytes) -> str:
    """Strip ANSI and carriage returns so repeated live frames read as plain text."""

    return _ANSI_RE.sub(b"", value).decode("utf-8", errors="replace").replace("\r", "")


def _assert_capture(output: bytes, *, width: int, cancel: bool) -> tuple[str, str, str]:
    summary_heading = _CANCELLED if cancel else _RESULT
    if _ALT_ENTER in output or _ALT_EXIT in output:
        raise AssertionError(f"width {width}: execution entered the alternate screen")

    text = _ansi_stripped(output)
    if _EXECUTION_HEADING not in text:
        raise AssertionError(f"width {width}: monitor never printed {_EXECUTION_HEADING!r}")
    if summary_heading not in text:
        raise AssertionError(f"width {width}: cancellation summary never printed")

    # Everything before the first execution heading is the forecast the operator
    # approved; everything from the last summary heading on is the final result.
    monitor_start = text.index(_EXECUTION_HEADING)
    summary_start = text.rindex(summary_heading)
    if summary_start < monitor_start:
        raise AssertionError(f"width {width}: summary preceded the monitor")
    forecast_text = text[:monitor_start]
    monitor_text = text[monitor_start:summary_start]
    final_text = text[summary_start:]

    for expected in (
        "GenMaster.  Saved preview",
        "3 rows would be sent to",
        "◉ Recipe",
        "⇄ Model",
        "▶ Run",
        "Apply this saved plan",
    ):
        if expected not in forecast_text:
            raise AssertionError(f"width {width}: forecast missing {expected!r}")
    for expected in (
        "Project",
        "Rows",
        "succeeded",
        "failed",
        "active",
        "queued",
        "Recent activity",
    ):
        if expected not in monitor_text:
            raise AssertionError(f"width {width}: monitor missing {expected!r}")
    # A frame that is redrawn folds a long path at the edge.
    if "run.log" not in monitor_text.replace("\n", ""):
        raise AssertionError(f"width {width}: monitor missing the log's path")
    if "job 0001 started" not in monitor_text:
        raise AssertionError(f"width {width}: monitor did not show live job activity")
    if "Current" in monitor_text:
        raise AssertionError(f"width {width}: monitor retained the retired Current row")
    if "/ 3" not in monitor_text:
        raise AssertionError(f"width {width}: monitor missing progress total")
    left = screen(output.decode("utf-8", errors="replace"), width)
    if sum("❯ GenMaster." in line for line in left) != 1:
        raise AssertionError(f"width {width}: the page has more than one title")
    if sum("Recent activity" in line for line in left) != 1:
        raise AssertionError(f"width {width}: the monitor left more than one frame")
    for forbidden in ("would be sent to", "Apply this saved plan"):
        if forbidden in monitor_text:
            raise AssertionError(f"width {width}: monitor leaked forecast text {forbidden!r}")
    if _DRAINING not in monitor_text:
        raise AssertionError(f"width {width}: first interrupt did not announce draining")
    if cancel and "remain uncertain" not in " ".join(final_text.split()):
        raise AssertionError(f"width {width}: cancellation message missing after monitor")

    # Ctrl-C must stop the live region — restoring the cursor Live hid — before the
    # cancellation summary is written beneath it.
    summary_bytes = summary_heading.encode("utf-8")
    if _SHOW_CURSOR not in output or summary_bytes not in output:
        raise AssertionError(f"width {width}: could not locate live-region teardown")
    if output.index(_SHOW_CURSOR) > output.index(summary_bytes):
        raise AssertionError(f"width {width}: summary printed before the live region stopped")
    if "Traceback" in text:
        raise AssertionError(f"width {width}: traceback appeared in PTY capture")
    return forecast_text, monitor_text, final_text


def _init_project(executable: str, workdir: Path, provider_port: int) -> None:
    source = _write(
        workdir / "source.csv",
        "id,title\n" + "".join(f"ROW-{index},Title {index}\n" for index in range(1, 4)),
    )
    prompt = _write(workdir / "system.txt", "Summarize each row.")
    project = subprocess.run(
        [
            executable,
            "project",
            "create",
            "demo",
            "--data",
            str(source),
        ],
        cwd=workdir,
        env={**os.environ, "OPENAI_API_KEY": "test-key"},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if project.returncode != 0:
        raise AssertionError(f"fixture project create failed:\n{project.stdout}\n{project.stderr}")
    recipe = subprocess.run(
        [
            executable,
            "recipe",
            "create",
            "demo",
            "summary",
            "--prompt-mode",
            "default",
            "--prompt-instructions",
            str(prompt),
            "--field",
            "title",
            "--no-structured-output",
            "--api-format",
            "openai-chat",
            "--base-url",
            f"http://127.0.0.1:{provider_port}/v1",
            "--api-key-env",
            "OPENAI_API_KEY",
            "--model",
            "fake-model",
            "--concurrency",
            "2",
        ],
        cwd=workdir,
        env={**os.environ, "OPENAI_API_KEY": "test-key"},
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    if recipe.returncode != 0:
        raise AssertionError(f"fixture recipe create failed:\n{recipe.stdout}\n{recipe.stderr}")


def _run_width(executable: str, *, width: int, cancel: bool) -> tuple[str, str, str, int]:
    server = _start_provider()
    thread: threading.Thread | None = None
    try:
        with tempfile.TemporaryDirectory(prefix=f"genmaster-pty-{width}-") as raw_workdir:
            workdir = Path(raw_workdir)
            _init_project(executable, workdir, server.server_address[1])
            preview = subprocess.run(
                [executable, "--output", "jsonl", "run", "start", "demo", "--dry-run"],
                cwd=workdir,
                env={**os.environ, "OPENAI_API_KEY": "test-key"},
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                check=True,
            )
            plan_id = json.loads(preview.stdout.splitlines()[0])["data"]["plan_id"]
            pid, master_fd = _spawn_tty(executable, workdir, width=width, plan_id=plan_id)
            # Do not fork a Python process after a serving thread exists. The
            # child is now exec'd, and only the parent starts the provider.
            thread = _serve_provider(server)
            output = bytearray()
            process_finished = False
            try:
                _wait_for(master_fd, output, (b"Apply this saved plan",))
                if _EXECUTION_HEADING.encode("utf-8") in output:
                    raise AssertionError(f"width {width}: monitor began before confirmation")
                os.write(master_fd, b"y\n")
                _wait_for(
                    master_fd,
                    output,
                    (
                        _EXECUTION_HEADING.encode("utf-8"),
                        b"Recent activity",
                        b"job 0001 started",
                    ),
                )
                deadline = time.monotonic() + 8
                while not server.started.is_set() and time.monotonic() < deadline:
                    ready, _, _ = select.select([master_fd], [], [], 0.05)
                    if ready and not _read_available(master_fd, output):
                        break
                if not server.started.is_set():
                    raise AssertionError("two provider requests did not enter the gate")
                os.write(master_fd, b"\x03")
                _wait_for(master_fd, output, (_DRAINING.encode(),))
                summary_heading = _CANCELLED if cancel else _RESULT
                if cancel:
                    os.write(master_fd, b"\x03")
                else:
                    server.gate.set()
                _wait_for(master_fd, output, (summary_heading.encode("utf-8"),))
                exit_code = _finish_process(pid, master_fd, output)
                process_finished = True
            finally:
                if not process_finished:
                    server.gate.set()
                    try:
                        os.kill(pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    try:
                        os.waitpid(pid, 0)
                    except ChildProcessError:
                        pass
                try:
                    os.close(master_fd)
                except OSError:
                    pass
            forecast, monitor, final = _assert_capture(bytes(output), width=width, cancel=cancel)
            if server.requests != 2:
                raise AssertionError("stopping dispatched a queued third request")
            run_root = next((workdir / "genmaster/projects/demo/runs").iterdir())
            from genmaster.runs.state import project_job_manifests
            from genmaster.runs.storage import RunPaths

            statuses = [job.status for job in project_job_manifests(RunPaths.for_root(run_root))]
            expected = (
                ["failed_request", "failed_request", "pending"]
                if cancel
                else ["completed", "completed", "pending"]
            )
            if statuses != expected:
                raise AssertionError(f"stopped jobs differ: {statuses}")
            return forecast, monitor, final, exit_code
    finally:
        if thread is not None:
            _stop_provider(server, thread)
        else:
            server.server_close()


def main() -> int:
    executable = shutil.which("genmaster")
    if executable is None:
        raise SystemExit("installed genmaster executable is not on PATH")
    for width in (50, 80):
        for cancel in (False, True):
            forecast, monitor, final, exit_code = _run_width(executable, width=width, cancel=cancel)
            expected = 1 if cancel else 0
            if exit_code != expected:
                raise AssertionError(
                    f"width {width}: expected exit {expected}, observed {exit_code}"
                )
            scenario = "second-interrupt cancellation" if cancel else "first-interrupt drain"
            print(f"\n===== PTY width {width}: {scenario} =====")
            print(forecast)
            print(monitor)
            print(final)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
