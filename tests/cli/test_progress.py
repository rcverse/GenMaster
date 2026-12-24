from __future__ import annotations

import dataclasses
import re
from io import StringIO
from pathlib import Path

import pytest
from rich.console import Console

from genmaster.app.runs import ExecutionProgressEvent
from genmaster.cli.present import CLI_THEME
from genmaster.cli.progress import ProgressDisplayContext, RunProgressRenderer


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
        _context(), console=Console(file=stream, width=100, theme=CLI_THEME)
    )
    renderer(_event("job_failed", 1, failure="provider rejected request"))
    renderer.close()

    output = stream.getvalue()
    assert "job 0001 failed · provider rejected request" in output
    assert "runs/demo-run/run.log" in output


def test_piped_human_progress_emits_only_final_frame() -> None:
    stream = StringIO()
    renderer = RunProgressRenderer(
        _context(), console=Console(file=stream, width=100, theme=CLI_THEME)
    )
    renderer(_event("job_started", 0))
    renderer(_event("job_completed", 2))
    assert stream.getvalue() == ""
    renderer.close()

    output = stream.getvalue()
    assert output.count("GenMaster · Production run") == 1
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
        context, console=Console(file=stream, width=80, theme=CLI_THEME)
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
    assert "│ Current" not in output
    assert "Current run log" in output
    assert "full detail stays in log" not in output


def test_progress_retains_three_failures_and_five_recent_events() -> None:
    stream = StringIO()
    renderer = RunProgressRenderer(
        _context(total=12), console=Console(file=stream, width=120, theme=CLI_THEME)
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
    assert "Full log" in output
    assert "\n  Log\n" not in output


def test_narrow_progress_keeps_counts_before_bar() -> None:
    stream = StringIO()
    renderer = RunProgressRenderer(
        _context(total=1000), console=Console(file=stream, width=38, theme=CLI_THEME)
    )
    renderer(_event("job_started", 0, total=1000))
    renderer.close()

    output = " ".join(stream.getvalue().split())
    assert "0 succeeded" in output
    assert "0 failed" in output
    assert "1 active" in output
    assert "999 queued" in output
    assert "━" not in output


@pytest.mark.parametrize(
    ("run_type", "heading", "log_label"),
    [
        ("production", "Production run", "Full log"),
        ("one-shot", "One-shot run", "Full log"),
        ("sample", "Sample run", "Current run log"),
        ("resume", "Resume", "Full log"),
    ],
)
@pytest.mark.parametrize("width", [80, 120])
def test_progress_capture_preserves_shape_by_run_type(
    run_type: str, heading: str, log_label: str, width: int
) -> None:
    stream = StringIO()
    context = ProgressDisplayContext(
        "demo", run_type, "run-1", ("summary",), 1, Path("runs/run-1/run.log")
    )
    renderer = RunProgressRenderer(
        context, console=Console(file=stream, width=width, theme=CLI_THEME)
    )
    renderer(_event("job_started", 0, total=1))
    renderer(_event("job_completed", 1, total=1))
    renderer.close()

    output = stream.getvalue()
    assert f"GenMaster · {heading}" in output
    assert log_label in output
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
            theme=CLI_THEME,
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


def test_stopped_run_says_so_beside_the_counts() -> None:
    stream = StringIO()
    renderer = RunProgressRenderer(
        _context(total=12), console=Console(file=stream, width=100, theme=CLI_THEME)
    )
    renderer(_event("job_completed", 1, total=12))
    renderer(
        ExecutionProgressEvent(
            kind="run_stopping", run_root=Path("/runs/demo-run"), run_name="demo-run",
            run_type="production", total_jobs=12, completed_jobs=1, job_id=None,
            failure_detail=None, inflight_jobs=2, log_path=Path("runs/demo-run/run.log"),
        )
    )
    # Requests already in flight finish after the stop; the notice must outlast them.
    renderer(_event("job_completed", 2, job_id="0002", total=12))
    renderer.close()

    output = stream.getvalue()
    frame = output.rsplit("GenMaster · Production run", 1)[1]
    assert "Stopped: finishing 2 requests already sent; unsent rows stay pending." in frame
    assert "Ctrl-C now quits without their responses." in " ".join(frame.split())


def test_wrapped_failure_and_log_lines_keep_their_indent() -> None:
    stream = StringIO()
    log_path = Path("/very/long/workspace/path/" + "nested/" * 8 + "run.log")
    renderer = RunProgressRenderer(
        ProgressDisplayContext(
            project_name="demo", run_type="production", run_name="demo-run",
            recipe_names=("summary",), total_jobs=2, log_path=log_path,
        ),
        console=Console(file=stream, width=60, color_system=None, theme=CLI_THEME),
    )
    failed = _event("job_failed", 1, failure="provider rejected request " + "because " * 12)
    renderer(dataclasses.replace(failed, log_path=log_path))
    renderer.close()

    lines = stream.getvalue().splitlines()
    start = next(i for i, line in enumerate(lines) if "job 0001 failed" in line)
    assert lines[start + 1].startswith("    ")
    log = next(i for i, line in enumerate(lines) if "Full log" in line)
    assert lines[log + 1].startswith("    ")


def test_stop_between_requests_says_nothing_was_in_flight() -> None:
    stream = StringIO()
    renderer = RunProgressRenderer(
        _context(total=12), console=Console(file=stream, width=100, theme=CLI_THEME)
    )
    renderer(
        ExecutionProgressEvent(
            kind="run_stopping", run_root=Path("/runs/demo-run"), run_name="demo-run",
            run_type="production", total_jobs=12, completed_jobs=4, job_id=None,
            failure_detail=None, inflight_jobs=0, log_path=Path("runs/demo-run/run.log"),
        )
    )
    renderer.close()

    frame = stream.getvalue().rsplit("GenMaster · Production run", 1)[1]
    assert "Stopped: unsent rows stay pending." in frame
    assert "finishing 0" not in frame
