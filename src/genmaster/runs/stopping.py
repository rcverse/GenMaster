"""Invocation-scoped draining for synchronous execution on macOS/Linux."""

from __future__ import annotations

import json
import os
import signal
import threading
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Callable, Iterator

from genmaster.io import atomic_write_json
from genmaster.runs.locking import read_lock_owner

# `run stop` asks through a file, so stopping needs neither process inspection nor
# permission to signal another process (sandboxes often deny both).
STOP_REQUEST_FILE = ".genmaster.stop"
STOP_POLL_SECONDS = 0.2


class StopController:
    def __init__(self) -> None:
        self.draining = False
        self.inflight = 0
        self.wait_reason: str | None = None
        self.consecutive_failures = 0
        self.execution_stop: dict | None = None
        self._cooldown_until = 0.0
        self._cooldown_lock = threading.Lock()
        self.on_signal: Callable[[str, int], None] | None = None

    def pause_calls(self, delay: float) -> None:
        """Publish a 429 minimum wait to every worker in this invocation."""
        with self._cooldown_lock:
            self._cooldown_until = max(self._cooldown_until, time.monotonic() + delay)

    def wait_before_call(self, delay: float = 0) -> bool:
        deadline = time.monotonic() + delay
        while not self.draining:
            with self._cooldown_lock:
                remaining = max(deadline, self._cooldown_until) - time.monotonic()
            if remaining <= 0:
                return True
            time.sleep(min(0.1, remaining))
        return False

    def finished_row(self, status: str, error: str | None) -> bool:
        """Called in terminal completion order; the failure drain stays latched."""
        if self.draining or status == "pending":
            return False
        if status == "completed":
            self.consecutive_failures = 0
        else:
            self.consecutive_failures += 1
        if self.consecutive_failures < 10:
            return False
        self.execution_stop = {
            "kill_switch_fired": True,
            "consecutive_failures": self.consecutive_failures,
            "latest_error": error,
        }
        self.drain()
        return True

    def handle(self, signum, frame) -> None:
        del frame
        if self.draining and signum == signal.SIGINT:
            if self.on_signal:
                self.on_signal("run_terminated", self.inflight)
            # Python cannot cancel a running SDK call in a worker thread. End the
            # process so no worker can write after the OS releases its run lock.
            # Unfinished durable dispatch markers recover as failed_request with uncertain delivery.
            os._exit(1)
        self.drain()

    def drain(self) -> None:
        self.draining = True
        if self.on_signal:
            self.on_signal("run_stopping", self.inflight)
        else:
            os.write(2, f"finishing {self.inflight} in-flight requests\n".encode())


_CURRENT: ContextVar[StopController | None] = ContextVar("genmaster_stop", default=None)


def current_stop() -> StopController | None:
    return _CURRENT.get()


@contextmanager
def stopping_scope() -> Iterator[StopController]:
    existing = current_stop()
    if existing is not None:
        yield existing
        return
    controller = StopController()
    token = _CURRENT.set(controller)
    previous = {}
    if threading.current_thread() is threading.main_thread():
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            # nohup launches with SIGHUP ignored; keep that, so a closed terminal
            # does not drain a run the operator deliberately detached.
            if signum == signal.SIGHUP and signal.getsignal(signum) == signal.SIG_IGN:
                continue
            previous[signum] = signal.signal(signum, controller.handle)
    try:
        yield controller
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)
        _CURRENT.reset(token)


def request_stop(run_root: Path, owner: dict) -> Path:
    """Ask the execution named by ``owner`` (its lock metadata) to drain."""
    path = run_root / STOP_REQUEST_FILE
    atomic_write_json(path, {"pid": owner["pid"], "started_at": owner["started_at"]})
    return path


@contextmanager
def honouring_stop_requests(run_root: Path, controller: StopController) -> Iterator[None]:
    """Drain on a stop request bound to this execution; the caller holds the run lock.

    The request names the lock owner it was written for, so a request left behind by an
    earlier, killed execution never stops this one. Removing the file acknowledges it.
    """
    owner = read_lock_owner(run_root)
    path = run_root / STOP_REQUEST_FILE
    done = threading.Event()

    def watch() -> None:
        while not done.wait(STOP_POLL_SECONDS):
            try:
                request = json.loads(path.read_text())
            except (OSError, ValueError):
                continue
            if (request.get("pid"), request.get("started_at")) != (
                owner.get("pid"),
                owner.get("started_at"),
            ):
                continue
            path.unlink(missing_ok=True)
            if not controller.draining:
                controller.drain()

    watcher = threading.Thread(target=watch, name="genmaster-stop-request", daemon=True)
    watcher.start()
    try:
        yield
    finally:
        done.set()
        watcher.join()
        path.unlink(missing_ok=True)
