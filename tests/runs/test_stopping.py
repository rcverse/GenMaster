"""Real subprocess signals exercise execution and the real run lock."""

import os
import signal
import subprocess
import sys
import time

import pytest

from genmaster.project.service import RecipeUpsertRequest
from genmaster.runs.service import RunCreateRequest, create_run
from tests._projects import create_project_with_recipe

CHILD = """
import sys, time
from pathlib import Path
from genmaster.runs.execute import execute_run
from genmaster.providers.models import ProviderResponse
root, ready, release = map(Path, sys.argv[1:])
class Connector:
    api_format = "gemini"
    def generate(self, prepared):
        with ready.open("a") as f:
            f.write("started\\n")
        while not release.exists():
            time.sleep(.02)
        return ProviderResponse(text="done")
execute_run(root, Connector())
"""


def wait_until(predicate, timeout=5):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.02)
    raise AssertionError("subprocess did not reach expected state")


@pytest.fixture
def child(tmp_path):
    processes = []

    def spawn(concurrency, *, ignore_hangup=False):
        project = tmp_path / f"workspace/projects/demo{concurrency}"
        source = tmp_path / f"source{concurrency}.csv"
        source.write_text("title\nOne\nTwo\nThree\n")
        prompt = tmp_path / f"prompt{concurrency}.txt"
        prompt.write_text("Summarize.")
        create_project_with_recipe(
            project_root=project,
            project_name=project.name,
            source_csv=source,
            recipe=RecipeUpsertRequest(
                       api_key_env="GEMINI_API_KEY",
                recipe_name="summary",
                prompt_mode="default",
                prompt_paths=[prompt],
                selected_fields=["title"],
                structured_output=False,
                concurrency=concurrency,
            ),
        )
        root = create_run(RunCreateRequest(project, "summary", "production", "run-1", None))
        ready, release = tmp_path / f"ready{concurrency}", tmp_path / f"release{concurrency}"
        process = subprocess.Popen(
            [sys.executable, "-c", CHILD, str(root), str(ready), str(release)],
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            # nohup starts its command with SIGHUP ignored; the child inherits that.
            preexec_fn=(
                (lambda: signal.signal(signal.SIGHUP, signal.SIG_IGN)) if ignore_hangup else None
            ),
        )
        processes.append(process)
        wait_until(lambda: ready.exists() and len(ready.read_text().splitlines()) >= concurrency)
        return process, root, ready, release

    yield spawn
    for process in processes:
        if process.poll() is None:
            process.kill()
        process.communicate(timeout=5)


@pytest.mark.parametrize("concurrency", [1, 2])
@pytest.mark.parametrize("stop_signal", [signal.SIGINT, signal.SIGTERM, signal.SIGHUP])
def test_first_signal_drains_inflight_and_leaves_queued_jobs_pending(
    child, concurrency, stop_signal
):
    process, root, ready, release = child(concurrency)
    os.kill(process.pid, stop_signal)
    time.sleep(0.15)
    assert process.poll() is None
    release.touch()
    output, errors = process.communicate(timeout=5)
    assert process.returncode == 0, errors
    assert len(ready.read_text().splitlines()) == concurrency
    from genmaster.runs.storage import RunStorage

    counts = RunStorage(root).snapshot().run.job_counts
    assert counts == {"completed": concurrency, "pending": 3 - concurrency}


@pytest.mark.parametrize("concurrency", [1, 2])
def test_second_ctrl_c_exits_without_waiting_for_provider(child, concurrency):
    from genmaster.runs.storage import RunStorage

    process, root, ready, release = child(concurrency)
    os.kill(process.pid, signal.SIGINT)
    time.sleep(0.15)
    os.kill(process.pid, signal.SIGINT)
    process.wait(timeout=2)
    assert process.returncode != 0
    assert not release.exists()
    assert len(ready.read_text().splitlines()) == concurrency
    assert RunStorage(root).snapshot().attempts[("0001", "attempt_001")].dispatches


def test_inherited_hangup_ignore_survives_execution(child):
    """Under nohup a terminal hangup must not start a drain; work continues."""
    from genmaster.runs.storage import RunStorage

    process, root, ready, release = child(1, ignore_hangup=True)
    os.kill(process.pid, signal.SIGHUP)
    time.sleep(0.15)
    release.touch()
    output, errors = process.communicate(timeout=10)
    assert process.returncode == 0, errors
    assert "finishing" not in errors
    assert RunStorage(root).snapshot().run.job_counts == {"completed": 3}
