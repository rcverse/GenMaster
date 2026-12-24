"""Small local file locks for serializing durable run mutations."""

from __future__ import annotations

import errno
import fcntl
import json
import os
import shlex
import subprocess
import time
from contextlib import contextmanager
from contextvars import ContextVar
from pathlib import Path
from typing import Iterator

from genmaster.io import utc_now

HOLDING_COMMAND: ContextVar[str] = ContextVar("genmaster_command", default="genmaster")

DEFAULT_LOCK_TIMEOUT_SECONDS = 10.0
DEFAULT_LOCK_POLL_INTERVAL_SECONDS = 0.05


class LocalMutationLockError(ValueError):
    """Raised when another local process holds a mutation lock too long.

    This is a ``ValueError`` because the CLI treats that as its operator-error
    channel: a busy workspace is an actionable message, not a crash.
    """

    def __init__(self, lock_path: Path, timeout: float) -> None:
        self.lock_path = lock_path
        self.timeout = timeout
        super().__init__(
            f"Local mutation lock is already in use: {lock_path} "
            f"(waited {timeout:.2f}s). Try again after the other operation finishes."
        )


@contextmanager
def project_mutation_lock(
    project_root: Path,
    *,
    timeout: float | None = None,
) -> Iterator[None]:
    """Serialize mutations that create or replace project-level artifacts."""

    lock_path = project_root.resolve(strict=False) / ".genmaster.lock"
    with local_mutation_lock(lock_path, timeout=timeout):
        yield


@contextmanager
def run_mutation_lock(
    run_root: Path,
    *,
    timeout: float | None = None,
) -> Iterator[None]:
    """Serialize mutations belonging to one run workspace.

    Every locked operation first removes an unacknowledged final event line, so no
    mutation reads or appends behind a torn write.
    """
    from genmaster.runs.storage import RunStorage

    lock_path = run_root.resolve(strict=False) / ".genmaster.lock"
    with local_mutation_lock(lock_path, timeout=timeout):
        RunStorage(run_root).repair_torn_tail()
        yield


@contextmanager
def local_mutation_lock(
    lock_path: Path,
    *,
    timeout: float | None = None,
    poll_interval: float | None = None,
) -> Iterator[None]:
    """Hold an exclusive bounded-wait lock at ``lock_path``.

    The lock is advisory and process-local to the supported macOS/Linux
    workspace. The lock file holds owner metadata; no
    paid-work state is stored in it. Owner metadata may remain after release.

    ``None`` resolves to the module defaults at call time so the bounds stay
    overridable rather than frozen into every caller's signature.
    """

    timeout = DEFAULT_LOCK_TIMEOUT_SECONDS if timeout is None else timeout
    poll_interval = DEFAULT_LOCK_POLL_INTERVAL_SECONDS if poll_interval is None else poll_interval
    if timeout < 0:
        raise ValueError("Lock timeout must be non-negative.")
    if poll_interval <= 0:
        raise ValueError("Lock poll interval must be greater than zero.")

    lock_path = lock_path.absolute()
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + timeout
    with lock_path.open("a+") as handle:
        while True:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as error:
                if error.errno not in {errno.EACCES, errno.EAGAIN}:
                    raise
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    raise LocalMutationLockError(lock_path, timeout) from None
                time.sleep(min(poll_interval, remaining))
        owner = {
            "pid": os.getpid(),
            "started_at": utc_now(),
            "process_start": process_identity(os.getpid())[0],
            "command": "genmaster " + HOLDING_COMMAND.get().replace(".", " "),
        }
        # "a+" appends every write, so clear earlier owners before writing this one.
        handle.truncate(0)
        json.dump(owner, handle)
        handle.flush()
        try:
            yield
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def process_identity(pid: int) -> tuple[str, bool]:
    """Check one process's start identity and executable arguments without exposing them."""
    try:
        result = subprocess.run(
            ["ps", "-p", str(pid), "-o", "lstart=", "-o", "command="],
            capture_output=True,
            text=True,
            check=False,
        )
    except OSError:
        return "", False
    parts = result.stdout.strip().split(maxsplit=5)
    if result.returncode or len(parts) != 6:
        return "", False
    start = " ".join(parts[:5])
    try:
        arguments = shlex.split(parts[5])
    except ValueError:
        return start, False
    # Installed console entry point, or Python's module invocation. An arbitrary
    # script mentioning GenMaster in its source is not an executable identity.
    is_genmaster = any(Path(arg).name == "genmaster" for arg in arguments[:2])
    is_genmaster = is_genmaster or any(
        arguments[index : index + 2] == ["-m", "genmaster.cli.app"]
        for index in range(len(arguments) - 1)
    )
    return start, is_genmaster


def read_lock_owner(run_root: Path) -> dict:
    """Read the run lock's owner metadata; empty when absent or unreadable."""
    try:
        owner = json.loads((run_root / ".genmaster.lock").read_text())
    except (OSError, ValueError):
        return {}
    return owner if isinstance(owner, dict) else {}


GENERATION_COMMANDS = frozenset(
    {
        "genmaster run start",
        "genmaster run one-shot",
        "genmaster run resume",
        "genmaster run apply",
        "genmaster sample run",
    }
)


def is_sending_elsewhere(liveness: dict) -> bool:
    """Whether another process is generating; one reporting its own result has finished."""
    return (
        liveness["lock_held"]
        and liveness["command"] in GENERATION_COMMANDS
        and liveness["pid"] != os.getpid()
    )


def run_liveness(run_root: Path) -> dict:
    """Probe an existing lock without creating it or changing its owner metadata.

    A held flock is the liveness evidence: the OS releases it when its holder exits,
    so a held lock always has a live holder. Process identity (``ps``) is extra
    evidence that the recorded PID is that holder; sandboxes may deny it.
    """
    path = run_root / ".genmaster.lock"
    inactive = {
        "lock_held": False,
        "running": False,
        "identity_verified": False,
        "pid": None,
        "started_at": None,
        "process_start": None,
        "command": None,
    }
    try:
        handle = path.open("r")
    except FileNotFoundError:
        return inactive
    with handle:
        try:
            fcntl.flock(handle.fileno(), fcntl.LOCK_SH | fcntl.LOCK_NB)
        except BlockingIOError:
            pass
        else:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            return inactive
        held = {**inactive, "lock_held": True, "running": True}
        try:
            owner = json.load(handle)
        except (ValueError, OSError):
            return held
        pid = owner.get("pid")
        if not isinstance(pid, int) or pid <= 0:
            return held
        start, identified = process_identity(pid)
        return {
            **held,
            **owner,
            "identity_verified": identified and bool(start) and start == owner.get("process_start"),
        }
