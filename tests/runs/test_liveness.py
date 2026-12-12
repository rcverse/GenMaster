"""Liveness is observed from real locks and process identity, not stored PIDs."""

import json
import multiprocessing
import os

from genmaster.io import atomic_write_json
from genmaster.runs import locking


def hold(root, ready, release):
    with locking.run_mutation_lock(root):
        ready.set()
        release.wait(5)


def test_held_lock_reports_owner_and_stale_metadata_is_not_liveness(tmp_path):
    root = tmp_path / "run"
    root.mkdir()
    ctx = multiprocessing.get_context("spawn")
    ready, release = ctx.Event(), ctx.Event()
    process = ctx.Process(target=hold, args=(root, ready, release))
    process.start()
    try:
        assert ready.wait(5)
        state = locking.run_liveness(root)
        assert state["lock_held"] is True
        assert state["pid"] == process.pid
        assert state["started_at"]
        assert state["command"]
    finally:
        release.set()
        process.join(5)
    assert locking.run_liveness(root)["lock_held"] is False
    atomic_write_json(
        root / ".genmaster.lock",
        {"pid": os.getpid(), "started_at": "stale", "command": "genmaster run start"},
    )
    assert locking.run_liveness(root)["lock_held"] is False


def test_missing_lock_read_creates_nothing(tmp_path):
    before = list(tmp_path.iterdir())
    assert locking.run_liveness(tmp_path)["lock_held"] is False
    assert list(tmp_path.iterdir()) == before


def test_owner_metadata_is_replaced_not_appended_after_earlier_holders(tmp_path):
    """Every run lock is taken many times (creation, apply, export, resume)."""
    root = tmp_path / "run"
    root.mkdir()
    for _ in range(2):
        with locking.run_mutation_lock(root):
            pass
    ctx = multiprocessing.get_context("spawn")
    ready, release = ctx.Event(), ctx.Event()
    process = ctx.Process(target=hold, args=(root, ready, release))
    process.start()
    try:
        assert ready.wait(5)
        state = locking.run_liveness(root)
        assert state["lock_held"] is True
        assert state["pid"] == process.pid
        owner = json.loads((root / ".genmaster.lock").read_text())
        assert owner["pid"] == process.pid
    finally:
        release.set()
        process.join(5)


def test_a_stop_request_drains_only_the_execution_it_names(tmp_path):
    import time

    from genmaster.runs.stopping import (
        STOP_POLL_SECONDS,
        StopController,
        honouring_stop_requests,
        request_stop,
    )

    root = tmp_path / "run"
    root.mkdir()
    with locking.run_mutation_lock(root):
        owner = locking.read_lock_owner(root)
        controller = StopController()
        # Left behind by an earlier execution that was killed before it read it.
        request_stop(root, {**owner, "started_at": "an earlier execution"})
        with honouring_stop_requests(root, controller):
            time.sleep(STOP_POLL_SECONDS * 3)
            assert controller.draining is False
            request_stop(root, owner)
            deadline = time.monotonic() + 5
            while not controller.draining and time.monotonic() < deadline:
                time.sleep(0.02)
            assert controller.draining is True
        assert not (root / ".genmaster.stop").exists()
