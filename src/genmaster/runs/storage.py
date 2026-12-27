"""Physical run layout, publication discovery, and attempt artifact locations."""

from __future__ import annotations

import fcntl
import json
import os
import threading
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from functools import partial
from pathlib import Path
from typing import Any

from genmaster.io import atomic_write_json, atomic_write_text, utc_now, utc_timestamp
from genmaster.project.paths import ProjectPaths
from genmaster.runs.models import RunEvent, RunSnapshot


@dataclass(frozen=True)
class RunPaths:
    """Physical locations in the sole supported run format."""

    root: Path

    @classmethod
    def for_root(cls, root: Path) -> "RunPaths":
        return cls(root)

    @property
    def manifest_file(self) -> Path:
        return self.root / "run.json"

    @property
    def config_file(self) -> Path:
        store = RunStorage(self.root)
        return store.recipe_config_file(store.snapshot().run.recipe_name)

    @property
    def prompts_dir(self) -> Path:
        store = RunStorage(self.root)
        return store.recipe_asset_dir(store.snapshot().run.recipe_name, "prompts")

    @property
    def schema_dir(self) -> Path:
        store = RunStorage(self.root)
        return store.recipe_asset_dir(store.snapshot().run.recipe_name, "schema")

    @property
    def batch_dir(self) -> Path:
        return self.root / "batch"

    @property
    def batch_input_file(self) -> Path:
        return self.batch_dir / "batch_input.jsonl"

    @property
    def batch_results_file(self) -> Path:
        return self.batch_dir / "batch_results.jsonl"

    @property
    def exports_dir(self) -> Path:
        return self.root / "exports"


def is_published(run_root: Path) -> bool:
    return (run_root / "run.json").is_file()


def published_run_roots(project_root: Path) -> list[Path]:
    project = ProjectPaths.for_root(project_root)
    if not project.runs_dir.exists():
        return []
    if not project.runs_dir.resolve(strict=False).is_relative_to(
        project_root.resolve(strict=False)
    ):
        return []
    roots = []
    for candidate in sorted(path for path in project.runs_dir.iterdir() if path.is_dir()):
        try:
            root = project.run_root(candidate.name)
        except ValueError:
            continue
        if not is_published(root) and (root / "run_manifest.json").is_file():
            raise ValueError(
                f"Unconverted directory run at {root}: a pre-release GenMaster wrote it, "
                "and this version cannot read it."
            )
        if is_published(root):
            roots.append(root)
    return roots


def workspace_run_roots(workspace: Path) -> list[Path]:
    return sorted(path.parent for path in workspace.glob("projects/*/runs/*/run.json"))


def refuse_another_run(run_root: Path, approval: dict[str, Any] | None) -> None:
    """Hold a send to the run that was made for it; the caller holds the run's lock.

    Between a run's creation and that lock, a reset can remove it and another command can take
    its name.
    """
    if approval is None:
        return
    published = RunPaths.for_root(run_root).manifest_file.is_file()
    if not published or read_run_record(run_root).get("approval") != approval:
        raise ValueError(
            f"The run {run_root.name} was removed or replaced by another while this command was "
            "starting, so nothing was sent. Preview again with --dry-run."
        )


def default_log_path(run_root: Path) -> Path:
    return run_root / "run.log"


_FULLFSYNC = getattr(fcntl, "F_FULLFSYNC", None)


def _full_device_sync(fd: int) -> None:
    """Force data past the drive cache where the platform offers it (macOS)."""
    if _FULLFSYNC is not None:
        fcntl.fcntl(fd, _FULLFSYNC)
    else:
        os.fsync(fd)


@dataclass
class _AppendState:
    lock: Any
    size: int = -1
    seq: int = 0


_append_states: dict[Path, _AppendState] = {}
_read_snapshots: ContextVar[dict[Path, RunSnapshot] | None] = ContextVar(
    "run_read_snapshots", default=None
)


@contextmanager
def snapshot_read_operation():
    """Share a captured prefix within one read operation, never across operations."""
    if _read_snapshots.get() is not None:
        yield
        return
    token = _read_snapshots.set({})
    try:
        yield
    finally:
        _read_snapshots.reset(token)


class RunStorage:
    """Frozen rows and serialized durable events for the new run format."""

    def __init__(self, root: Path):
        self.root = root
        self.run_file = root / "run.json"
        self.jobs_file = root / "jobs.jsonl"
        self.events_file = root / "events.jsonl"
        self.frozen_dir = root / "frozen"
        self.batch_dir = root / "batch"
        self.exports_dir = root / "exports"
        self.log_file = root / "run.log"
        self._append = _append_states.setdefault(root.resolve(), _AppendState(threading.Lock()))

    def initialize(self, manifest: dict[str, Any], jobs: list[dict[str, Any]]) -> None:
        """Write a staged frozen snapshot, publishing its run marker last."""
        if self.run_file.exists():
            raise ValueError(f"Run is already published: {self.root}")
        self.root.mkdir(parents=True, exist_ok=True)
        payload = dict(manifest)
        payload["storage_format"] = 1
        for name in (
            "job_counts",
            "selected_row_count",
            "selected_row_indices",
            "approval_history",
        ):
            payload.pop(name, None)
        # Mutable/folded values are represented by events, not initial caches.
        payload.pop("first_execution_at", None)
        payload.pop("execution_fingerprint", None)
        records = [{"run_name": manifest["run_name"], **job} for job in jobs]
        for job in records:
            for name in (
                "status",
                "latest_attempt",
                "selected_attempt",
                "available_versions",
                "override_active",
                "override_reason",
                "last_error",
            ):
                job.pop(name, None)
        from genmaster.runs.state import fold_events

        fold_events(payload, records, [])
        atomic_write_text(
            self.jobs_file,
            "".join(json.dumps(job, ensure_ascii=False) + "\n" for job in records),
        )
        atomic_write_text(self.events_file, "")
        for path in [self.jobs_file, self.events_file, *sorted(self.frozen_dir.rglob("*"))]:
            if path.is_file():
                with path.open("rb") as handle:
                    os.fsync(handle.fileno())
        for directory in reversed([self.root, *sorted(self.frozen_dir.rglob("*"))]):
            if directory.is_dir():
                self._sync_directory(directory)
        atomic_write_json(self.run_file, payload)
        with self.run_file.open("rb") as handle:
            os.fsync(handle.fileno())
        self._sync_directory(self.root)
        self._sync_directory(self.root.parent)
        self._append.size = -1
        self.snapshot()

    def _records(
        self,
    ) -> tuple[dict[str, Any], list[dict[str, Any]], list[RunEvent], bytes]:
        manifest = json.loads(self.run_file.read_text())
        if manifest.get("storage_format") != 1:
            raise ValueError(f"Unsupported run storage format: {self.run_file}")
        jobs = self._read_lines(self.jobs_file)
        # Only the event log may end in an unacknowledged write; it is excluded from the
        # fold and removed by the next locked operation (repair_torn_tail).
        raw_events, torn = self._split_lines(self.events_file, allow_torn_tail=True)
        events = [RunEvent.model_validate(item) for item in raw_events]
        for expected, event in enumerate(events, 1):
            if event.seq != expected or event.run_name != manifest["run_name"]:
                raise ValueError(f"Invalid event sequence or run identity: {self.events_file}")
        return manifest, jobs, events, torn

    @staticmethod
    def _read_lines(path: Path) -> list[dict[str, Any]]:
        return RunStorage._split_lines(path, allow_torn_tail=False)[0]

    @staticmethod
    def _split_lines(path: Path, *, allow_torn_tail: bool) -> tuple[list[dict[str, Any]], bytes]:
        with path.open("rb") as handle:
            end = os.fstat(handle.fileno()).st_size
            raw = handle.read(end)
        torn = b""
        if raw and not raw.endswith(b"\n"):
            if not allow_torn_tail:
                raise ValueError(
                    f"Unreadable final record tail: {path}; preserve it for maintenance "
                    "inspection."
                )
            cut = raw.rfind(b"\n") + 1
            raw, torn = raw[:cut], raw[cut:]
        records = []
        lines = raw.splitlines(keepends=True)
        for index, line in enumerate(lines):
            try:
                records.append(json.loads(line))
            except (ValueError, UnicodeError) as error:
                if allow_torn_tail and not torn and index == len(lines) - 1:
                    torn = line
                else:
                    raise ValueError(f"Malformed record in {path}: {error}") from error
        if any(not isinstance(record, dict) for record in records):
            raise ValueError(f"Expected object records: {path}")
        return records, torn

    def snapshot(self) -> RunSnapshot:
        cached = _read_snapshots.get()
        identity = self.root.resolve()
        if cached is not None and identity in cached:
            return cached[identity]
        result = self._uncached_snapshot()
        if cached is not None:
            cached[identity] = result
        return result

    def _uncached_snapshot(self) -> RunSnapshot:
        from genmaster.runs.state import fold_events, judge_saved_responses

        try:
            manifest, jobs, events, torn = self._records()
            snapshot = fold_events(
                manifest, jobs, events, judge_saved=partial(judge_saved_responses, self)
            )
            snapshot.torn_tail_bytes = len(torn)
            return snapshot
        except (KeyError, TypeError, AttributeError, OSError) as error:
            raise ValueError(f"Malformed run storage at {self.root}: {error}") from error

    def recipe_config_file(self, recipe_name: str) -> Path:
        return self.frozen_dir / recipe_name / "recipe.yaml"

    def recipe_asset_dir(self, recipe_name: str, kind: str) -> Path:
        return self.frozen_dir / recipe_name / kind

    def frozen_fingerprint_payload(self) -> dict[str, Any]:
        run = json.loads(self.run_file.read_text())
        files = sorted(path for path in self.frozen_dir.rglob("*") if path.is_file())
        if any(not path.resolve().is_relative_to(self.root.resolve()) for path in files):
            raise ValueError("Run assets must stay inside the run workspace.")
        return {
            "source_file_hash": run["source_file_hash"],
            "source_headers": run["source_headers"],
            "jobs": self._read_lines(self.jobs_file),
            "recipes": {
                str(path.relative_to(self.frozen_dir)): path.read_bytes().hex() for path in files
            },
        }

    @staticmethod
    def _sync_directory(path: Path) -> None:
        fd = os.open(path, os.O_RDONLY)
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def repair_torn_tail(self) -> Path | None:
        """Cut an unacknowledged final event line; the caller holds the run mutation lock.

        Only a missing newline or invalid JSON on the final line is eligible. Its
        bytes are kept beside the log and the cut is recorded. A damaged interior
        or a parseable invalid event refuses before any write.
        """
        if not self.run_file.is_file() or not self.events_file.is_file():
            return None
        # Check only the final line on a clean log, not the entire growing history.
        with self.events_file.open("rb") as handle:
            size = os.fstat(handle.fileno()).st_size
            if size == 0:
                return None
            position = size
            tail = b""
            while position:
                start = max(0, position - 8192)
                handle.seek(start)
                tail = handle.read(position - start) + tail
                position = start
                boundary = tail.rfind(b"\n", 0, len(tail) - 1)
                if boundary >= 0:
                    tail = tail[boundary + 1:]
                    break
            if tail.endswith(b"\n"):
                try:
                    json.loads(tail)
                except (ValueError, UnicodeError):
                    pass
                else:
                    return None
        with self._append.lock:
            _, torn = self._split_lines(self.events_file, allow_torn_tail=True)
            if not torn:
                return None
            snapshot = self._uncached_snapshot()
            backup = self.root / f"events.jsonl.torn-{utc_timestamp()}"
            descriptor = os.open(backup, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o644)
            with os.fdopen(descriptor, "wb") as handle:
                handle.write(torn)
                handle.flush()
                os.fsync(handle.fileno())
            self._sync_directory(self.root)
            valid_length = self.events_file.stat().st_size - snapshot.torn_tail_bytes
            os.truncate(self.events_file, valid_length)
            with self.events_file.open("rb") as handle:
                os.fsync(handle.fileno())
            self._append.size = -1
        self.append(
            "tail_truncated",
            data={
                "backup": backup.name,
                "bytes": len(torn),
            },
        )
        return backup

    def append(
        self,
        event: str,
        *,
        data: dict[str, Any],
        job_id: str | None = None,
        attempt_id: str | None = None,
        key: str | None = None,
        origin: str = "runtime",
        recorded_at: str | None = None,
        barrier: bool = False,
    ) -> RunEvent:
        """Caller holds the run mutation lock; this mutex serializes its workers.

        ``barrier`` marks an append that precedes an external effect, such as a
        provider call; it is forced past the drive cache where the platform allows.
        """
        with self._append.lock:
            size = self.events_file.stat().st_size
            if size != self._append.size:
                snapshot = self._uncached_snapshot()
                if snapshot.torn_tail_bytes:
                    raise ValueError(
                        f"{self.events_file} has an incomplete final event line from an "
                        "interrupted write; a locked GenMaster command removes it before "
                        "writing."
                    )
                self._append.seq = len(snapshot.events)
                self._append.size = size
            manifest = json.loads(self.run_file.read_text())
            record = RunEvent.model_validate(
                {
                    "seq": self._append.seq + 1,
                    "event": event,
                    "recorded_at": recorded_at or utc_now(),
                    "run_name": manifest["run_name"],
                    "job_id": job_id,
                    "attempt_id": attempt_id,
                    "key": key,
                    "origin": origin,
                    "data": data,
                }
            )
            encoded = (
                json.dumps(record.model_dump(mode="json"), ensure_ascii=False) + "\n"
            ).encode()
            try:
                with self.events_file.open("ab") as handle:
                    handle.write(encoded)
                    handle.flush()
                    if barrier:
                        _full_device_sync(handle.fileno())
                    else:
                        os.fsync(handle.fileno())
            except BaseException:
                self._append.size = -1
                raise
            self._append.seq = record.seq
            self._append.size = size + len(encoded)
            return record


def read_run_record(root: Path) -> dict[str, Any]:
    if not is_published(root):
        raise ValueError(
            f"Missing published run.json at {root}; inspect incomplete publication. "
            "A directory run written by a pre-release GenMaster cannot be read."
        )
    return RunStorage(root).snapshot().run.model_dump(mode="json")


def write_run_record(root: Path, values: dict[str, Any]) -> None:
    store = RunStorage(root)
    previous = store.snapshot().run.model_dump(mode="json")
    if values.get("first_execution_at") != previous.get("first_execution_at"):
        store.append(
            "execution_started",
            data={
                "at": values["first_execution_at"],
                "execution_fingerprint": values["execution_fingerprint"],
            },
        )
    if values.get("execution_mode") != previous.get("execution_mode"):
        store.append("execution_mode_changed", data={"execution_mode": values["execution_mode"]})
    if values.get("label") != previous.get("label"):
        store.append("label_changed", data={"label": values["label"]})
    old_history = previous.get("approval_history", [])
    new_history = values.get("approval_history", [])
    if new_history[: len(old_history)] != old_history:
        raise ValueError("Later approvals cannot rewrite previous provenance.")
    for approval in new_history[len(old_history) :]:
        store.append("approval_recorded", data={"approval": approval})


def run_source_headers(root: Path) -> list[str]:
    return RunStorage(root).snapshot().source_headers
