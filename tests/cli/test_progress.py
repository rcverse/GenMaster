from __future__ import annotations

import dataclasses
import re
from io import StringIO
from pathlib import Path

import pytest
from rich.console import Console

from genmaster.app.runs import ExecutionProgressEvent
from genmaster.cli import colours, page
from genmaster.cli.progress import ProgressDisplayContext, RunProgressRenderer
from tests._terminal import Terminal, python


def _context(total: int = 2) -> ProgressDisplayContext:
    return ProgressDisplayContext(
        project_name="demo",
        run_type="production",
        run_name="demo-run",
        recipe_names=("summary",),
        total_jobs=total,
        log_path=Path("runs/demo-run/run.log"),
    )


def _event(
    kind: str,
    completed: int,
    *,
    failure: str | None = None,
    job_id: str = "0001",
    run_name: str = "demo-run",
    status: str | None = None,
    total: int = 2,
) -> ExecutionProgressEvent:
    return ExecutionProgressEvent(
        kind=kind,
        run_root=Path(f"/runs/{run_name}"),
        run_name=run_name,
        run_type="production",
        total_jobs=total,
        completed_jobs=completed,
        job_id=job_id,
        failure_detail=failure,
        log_path=Path("runs/demo-run/run.log"),
        job_status=status,
    )


def test_progress_uses_app_event_without_reading_run_files() -> None:
    stream = StringIO()
    renderer = RunProgressRenderer(
        _context(), console=Console(file=stream, width=100, theme=colours.BASIC)
    )
    renderer(_event("job_failed", 1, failure="provider rejected request"))
    renderer.close()

    output = stream.getvalue()
    assert "✗ job 0001 failed · provider rejected request" in output
    assert "runs/demo-run/run.log" in output


def test_piped_human_progress_emits_only_final_frame() -> None:
    stream = StringIO()
    renderer = RunProgressRenderer(
        _context(), console=Console(file=stream, width=100, theme=colours.BASIC)
    )
    renderer(_event("job_started", 0))
    renderer(_event("job_completed", 2))
    assert stream.getvalue() == ""
    renderer.close()

    output = stream.getvalue()
    assert output.count("GenMaster.  ▶ Production run") == 1
    assert "1 / 2" in " ".join(output.split())


def test_progress_context_is_frozen() -> None:
    context = _context()
    try:
        context.total_jobs = 3  # type: ignore[misc]
    except Exception as error:
        assert type(error).__name__ == "FrozenInstanceError"
    else:
        raise AssertionError("ProgressDisplayContext must remain immutable")


def test_progress_tracks_concurrent_jobs_by_run_and_pins_failures() -> None:
    stream = StringIO()
    context = ProgressDisplayContext(
        "demo",
        "sample",
        "sample-plan",
        ("summary", "review"),
        4,
        Path("runs/run.log"),
    )
    renderer = RunProgressRenderer(
        context, console=Console(file=stream, width=80, theme=colours.BASIC)
    )
    renderer(_event("job_started", 0, run_name="summary-sample", total=4))
    renderer(_event("job_started", 0, run_name="summary-sample", total=4))
    renderer(_event("job_started", 0, run_name="review-sample", total=4))
    renderer(
        _event(
            "job_failed",
            1,
            run_name="review-sample",
            total=4,
            failure="missing category\nfull detail stays in log",
            status="failed_validation",
        )
    )
    renderer(_event("job_completed", 2, run_name="summary-sample", total=4))
    renderer(_event("job_completed", 2, run_name="summary-sample", total=4))
    renderer.close()

    output = stream.getvalue()
    normalized = " ".join(output.split())
    assert "1 succeeded" in normalized
    assert "1 failed" in normalized
    assert "0 active" in normalized
    assert "2 queued" in normalized
    assert "review-sample · job 0001 validation failed · missing category" in normalized
    assert "summary-sample · job 0001 completed" in normalized
    assert normalized.count("summary-sample · job 0001 started") == 1
    assert "runs/demo-run/run.log" in output
    assert "full detail stays in log" not in output


def test_progress_retains_three_failures_and_five_recent_events() -> None:
    stream = StringIO()
    renderer = RunProgressRenderer(
        _context(total=12), console=Console(file=stream, width=120, theme=colours.BASIC)
    )
    for index in range(1, 5):
        renderer(
            _event(
                "job_failed",
                index,
                job_id=f"{index:04d}",
                failure=f"failure {index}",
                status="failed_request",
                total=12,
            )
        )
    for index in range(5, 9):
        renderer(_event("job_started", 4, job_id=f"{index:04d}", total=12))
        renderer(_event("job_completed", index, job_id=f"{index:04d}", total=12))
    renderer.close()

    output = stream.getvalue()
    assert "failure 1" not in output
    assert "failure 2" in output
    assert "failure 4" in output
    assert "+1 more failures in the log" in output
    assert output.count("job 000") == 8
    assert "Recent activity" in output
    assert "▣ Files\n  runs/demo-run/run.log" in output


def test_narrow_progress_keeps_counts_before_bar() -> None:
    stream = StringIO()
    renderer = RunProgressRenderer(
        _context(total=1000), console=Console(file=stream, width=30, theme=colours.BASIC)
    )
    renderer(_event("job_started", 0, total=1000))
    renderer.close()

    output = " ".join(stream.getvalue().split())
    assert "0 succeeded" in output
    assert "0 failed" in output
    assert "1 active" in output
    assert "999 queued" in output
    assert "━" not in output and "─" not in output
    assert "0 / 1000" in output


@pytest.mark.parametrize(
    ("run_type", "heading"),
    [
        ("production", "Production run"),
        ("one-shot", "One-shot run"),
        ("sample", "Sample run"),
        ("resume", "Resume"),
    ],
)
@pytest.mark.parametrize("width", [50, 80, 120])
def test_progress_capture_preserves_shape_by_run_type(
    run_type: str, heading: str, width: int
) -> None:
    stream = StringIO()
    context = ProgressDisplayContext(
        "demo", run_type, "run-1", ("summary",), 1, Path("runs/run-1/run.log")
    )
    renderer = RunProgressRenderer(
        context, console=Console(file=stream, width=width, theme=colours.BASIC)
    )
    renderer(_event("job_started", 0, total=1))
    renderer(_event("job_completed", 1, total=1))
    renderer.close()

    output = stream.getvalue()
    assert f"GenMaster.  ▶ {heading}" in output
    assert "runs/demo-run/run.log" in output
    assert "1 of 1 row is done." in output
    assert "1 succeeded" in output
    assert max(map(len, output.splitlines())) <= width


def _colour_codes(output: str) -> set[int]:
    """SGR colour parameters (foreground, background, default and bright) in output."""
    colours = {*range(30, 40), *range(40, 50), *range(90, 98), *range(100, 108)}
    found: set[int] = set()
    for params in re.findall(r"\x1b\[([0-9;]*)m", output):
        found.update(int(p) for p in params.split(";") if p and int(p) in colours)
    return found


def _render_progress(*, no_color: bool) -> str:
    stream = StringIO()
    renderer = RunProgressRenderer(
        _context(),
        console=Console(
            file=stream,
            width=80,
            theme=colours.BASIC,
            force_terminal=True,
            no_color=no_color,
        ),
    )
    renderer(_event("job_completed", 1))
    renderer.close()
    return stream.getvalue()


def test_no_color_progress_emits_no_colour_codes() -> None:
    # NO_COLOR covers colour only; bold, dim and cursor control may remain.
    assert _colour_codes(_render_progress(no_color=False))
    assert not _colour_codes(_render_progress(no_color=True))


def _stop(inflight: int, completed: int) -> ExecutionProgressEvent:
    return dataclasses.replace(
        _event("run_stopping", completed, total=12), job_id=None, inflight_jobs=inflight
    )


def _retry(seconds: int) -> ExecutionProgressEvent:
    detail = f"Waiting at least {seconds} seconds before retry: 503 busy. Manual stop cancels."
    return dataclasses.replace(_event("retry_wait", 0, failure=detail), job_id=None)


def _frame(renderer: RunProgressRenderer) -> str:
    return "\n".join(str(line) for line in renderer._drawn().renderables)


def test_a_stop_and_a_wait_are_said_while_they_last(monkeypatch) -> None:
    monkeypatch.setattr("os.write", lambda *args: None)
    renderer = RunProgressRenderer(
        _context(total=12), console=Console(file=StringIO(), width=100, theme=colours.BASIC)
    )
    renderer(_event("job_started", 0, total=12))
    renderer(_retry(4))
    assert "⚠ Waiting at least 4 seconds before retry: 503 busy." in _frame(renderer)
    renderer(_event("job_completed", 1, total=12))
    assert "Waiting" not in _frame(renderer)
    renderer(_event("job_started", 1, job_id="0002", total=12))
    renderer(_event("job_started", 1, job_id="0003", total=12))
    renderer(_stop(2, 1))
    frame = " ".join(_frame(renderer).split())
    assert "⚠ Stopped: finishing 2 requests already sent; unsent rows stay pending." in frame
    assert "Ctrl-C now quits without their responses." in frame


def test_a_stop_counts_the_rows_that_are_on_their_way_now(monkeypatch) -> None:
    monkeypatch.setattr("os.write", lambda *args: None)
    renderer = RunProgressRenderer(
        _context(total=12), console=Console(file=StringIO(), width=100, theme=colours.BASIC)
    )
    for job_id in ("0001", "0002", "0003"):
        renderer(_event("job_started", 0, job_id=job_id, total=12))
    # The stop came between two rows' start and their requests.
    renderer(_stop(1, 0))
    assert "finishing 3 requests already sent" in _frame(renderer)
    renderer(_event("job_not_dispatched", 0, job_id="0003", total=12))
    renderer(_event("job_completed", 1, job_id="0001", total=12))
    assert "finishing 1 request already sent" in _frame(renderer)


def test_the_last_frame_tells_what_came_of_waits_and_of_a_stop(monkeypatch) -> None:
    monkeypatch.setattr("os.write", lambda *args: None)
    stream = StringIO()
    renderer = RunProgressRenderer(
        _context(total=12), console=Console(file=stream, width=100, theme=colours.BASIC)
    )
    renderer(_retry(1))
    renderer(_retry(2))
    renderer(_stop(1, 0))
    renderer(_event("job_completed", 1, total=12))
    renderer.close()
    frame = stream.getvalue().rsplit("GenMaster.  ▶ Production run", 1)[1]
    assert "⚠ Waited 2 times before sending again. The log says why." in frame
    assert "⚠ Stopped: unsent rows stay pending." in frame
    assert "Ctrl-C" not in frame and "finishing" not in frame


WATCHED = """
import dataclasses, os, signal, sys, threading, time
from pathlib import Path
from genmaster.app.runs import ExecutionProgressEvent
from genmaster.cli.progress import ProgressDisplayContext, RunProgressRenderer
from tests._terminal import Terminal, python
log = Path("/work/a/long/folder/name/that/goes/on/and/on/projects/demo/runs/demo-run/run.log")
def event(kind, job=None, detail=None, inflight=0):
    return ExecutionProgressEvent(
        kind=kind, run_root=Path("/runs/demo"), run_name="demo-run", run_type="production",
        total_jobs=4, completed_jobs=0, job_id=job, failure_detail=detail, log_path=log,
        inflight_jobs=inflight)
renderer = RunProgressRenderer(
    ProgressDisplayContext("demo", "production", "demo-run", ("summary",), 4, log))
print("before")
with renderer:
    def work():
        for number in range(1, 4):
            renderer(event("job_started", f"000{number}"))
            for wait in range(3):
                told = f"Waiting at least {wait} seconds: " + "x" * 90
                renderer(event("retry_wait", detail=told))
                time.sleep(0.07)
            renderer(event("job_completed", f"000{number}"))
    worker = threading.Thread(target=work); worker.start(); worker.join()
    ACT
print("after")
"""


@pytest.mark.parametrize("width", [50, 80])
def test_waits_leave_one_whole_frame_on_a_real_terminal(width: int) -> None:
    with Terminal(python(WATCHED.replace("ACT", "pass")), width=width) as terminal:
        lines = terminal.finish()
    text = "\n".join(lines)
    assert terminal.output.count(b"Production run") > 5, "the frame was drawn many times"
    assert lines[0] == "before" and lines[-1] == "after"
    assert text.count("GenMaster.   ▶ Production run") == 1
    assert text.count("▶ Recent activity") == 1
    assert "Waited 9 times before sending again." in text and "Waiting at least" not in text
    # The last frame leaves the path to the terminal, so that it copies whole.
    path = "/work/a/long/folder/name/that/goes/on/and/on/projects/demo/runs/demo-run/run.log"
    assert f"  {path}\r\n".encode() in terminal.output


def test_a_second_ctrl_c_leaves_one_whole_frame_too() -> None:
    act = """
    renderer(event("job_started", "0004")); renderer(event("run_stopping", inflight=1))
    time.sleep(0.3)
    renderer(event("run_terminated", inflight=2)); os._exit(1)"""
    with Terminal(python(WATCHED.replace("    ACT", act.strip("\n")))) as terminal:
        lines = terminal.finish()
    text = " ".join(" ".join(lines).split())
    assert terminal.status == 1
    assert text.count("GenMaster. ▶ Production run") == 1
    assert "Stopped: finishing 1 request already sent;" in text
    assert lines[-2] == "" and lines[-1].startswith("⚠ Run cancelled by user.")
    assert terminal.output.rindex(b"\x1b[?25h") > terminal.output.rindex(b"\x1b[?25l")


def test_piped_output_tells_a_wait_at_once(monkeypatch) -> None:
    stream = StringIO()
    console = Console(file=stream, width=80, color_system=None, theme=colours.BASIC)
    monkeypatch.setattr(page, "_console", console)
    renderer = RunProgressRenderer(_context())
    renderer(_retry(4))
    assert "Waiting at least 4 seconds before retry" in stream.getvalue()


def test_wrapped_failure_and_log_lines_keep_their_indent() -> None:
    stream = StringIO()
    log_path = Path("/very/long/workspace/path/" + "nested/" * 8 + "run.log")
    renderer = RunProgressRenderer(
        ProgressDisplayContext(
            project_name="demo", run_type="production", run_name="demo-run",
            recipe_names=("summary",), total_jobs=2, log_path=log_path,
        ),
        console=Console(file=stream, width=60, color_system=None, theme=colours.BASIC),
    )
    failed = _event("job_failed", 1, failure="provider rejected request " + "because " * 12)
    renderer(dataclasses.replace(failed, log_path=log_path))
    renderer.close()

    lines = stream.getvalue().splitlines()
    start = next(i for i, line in enumerate(lines) if "job 0001 failed" in line)
    assert lines[start].startswith("✗ job") and lines[start + 1].startswith("  ")
    # The path is one line of output, however narrow the terminal is.
    assert f"  {log_path}" in lines


def test_stop_between_requests_says_nothing_was_in_flight(monkeypatch) -> None:
    monkeypatch.setattr("os.write", lambda *args: None)
    renderer = RunProgressRenderer(
        _context(total=12), console=Console(file=StringIO(), width=100, theme=colours.BASIC)
    )
    renderer(_stop(0, 4))
    assert "⚠ Stopped: unsent rows stay pending." in _frame(renderer)
    assert "finishing" not in _frame(renderer)


@pytest.mark.parametrize(("kind", "style"), [("job_completed", "gm.success"),
                                             ("job_failed", "gm.choice")])
def test_a_full_bar_has_the_colour_of_success_only_when_nothing_failed(
    kind: str, style: str
) -> None:
    renderer = RunProgressRenderer(
        _context(total=1), console=Console(file=StringIO(), width=80, theme=colours.BASIC)
    )
    renderer(_event(kind, 1, total=1, failure="refused"))
    [bar] = renderer._bar(1, 1)
    assert bar.plain.startswith("━") and bar.spans[0].style == style


def test_an_error_during_a_run_stands_under_the_last_frame(monkeypatch) -> None:
    from genmaster.app.errors import INVALID_REQUEST, AppError
    from genmaster.cli.present import render_app_error

    stream = StringIO()
    console = Console(file=stream, width=80, color_system=None, theme=colours.BASIC)
    monkeypatch.setattr(page, "_console", console)
    with RunProgressRenderer(_context()):
        render_app_error(AppError(INVALID_REQUEST, "Refused.", next_steps=["genmaster run list x"]))
    output = stream.getvalue()
    assert output.index("0 of 2 rows are done.") < output.index("✗ Refused.")
    assert output.endswith("genmaster run list x\n") and output.count("rows are done") == 1
