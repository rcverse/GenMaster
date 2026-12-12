import multiprocessing
from pathlib import Path

import pytest


def _hold_lock(lock_path: str, ready: object, release: object) -> None:
    from genmaster.runs.locking import local_mutation_lock

    with local_mutation_lock(Path(lock_path), timeout=1.0):
        ready.set()  # type: ignore[attr-defined]
        release.wait(5.0)  # type: ignore[attr-defined]


def test_multiprocess_contention_fails_with_bounded_domain_error(tmp_path: Path) -> None:
    from genmaster.runs.locking import LocalMutationLockError, local_mutation_lock

    lock_path = tmp_path / "project.lock"
    context = multiprocessing.get_context("spawn")
    ready = context.Event()
    release = context.Event()
    process = context.Process(target=_hold_lock, args=(str(lock_path), ready, release))
    process.start()
    try:
        assert ready.wait(5.0)
        with pytest.raises(LocalMutationLockError, match="already in use"):
            with local_mutation_lock(lock_path, timeout=0.05, poll_interval=0.01):
                raise AssertionError("lock should be held by the child process")
    finally:
        release.set()
        process.join(5.0)
    assert process.exitcode == 0


def test_lock_is_released_after_exception(tmp_path: Path) -> None:
    from genmaster.runs.locking import local_mutation_lock

    lock_path = tmp_path / "project.lock"
    with pytest.raises(RuntimeError, match="boom"):
        with local_mutation_lock(lock_path, timeout=0.05):
            raise RuntimeError("boom")

    with local_mutation_lock(lock_path, timeout=0.05):
        pass


def test_distinct_lock_scopes_do_not_block(tmp_path: Path) -> None:
    from genmaster.runs.locking import local_mutation_lock

    project_a = tmp_path / "project-a.lock"
    project_b = tmp_path / "project-b.lock"
    with local_mutation_lock(project_a, timeout=0.05):
        with local_mutation_lock(project_b, timeout=0.05):
            pass
