"""The view of a running job.

The execution engine emits records, while this module owns how a person sees them. It is
deliberately unaware of provider details and never writes anything in JSON output mode.

The monitor redraws one region of the normal terminal, so the preview the operator approved stays
above it. While it runs, one thread draws and everything else only changes what there is to draw:
a second writer, such as a notice of a retry, would leave part of an old frame behind. At the end
the region is replaced by one last frame, which the terminal keeps like any other output.
"""

from __future__ import annotations

import os
import threading
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import typer
from rich.console import Console, Group
from rich.live import Live
from rich.text import Text

from genmaster.app.runs import ExecutionProgressEvent, run_log_only
from genmaster.cli import page
from genmaster.cli.page import Marked, Page

_WIDEST_BAR = 60
# The count beside the bar, such as " 1000 / 1000", and the label column before it.
_BESIDE_BAR = 29
_NARROWEST_BAR = 10

_RUN_HEADINGS: dict[str, str] = {
    "production": "Production run",
    "one-shot": "One-shot run",
    "sample": "Sample run",
    "resume": "Resume",
}


@dataclass(frozen=True)
class ProgressDisplayContext:
    """Facts that are available before an execution emits its first event."""

    project_name: str
    run_type: str
    run_name: str
    recipe_names: tuple[str, ...]
    total_jobs: int
    log_path: Path


class ExecutionCancelled(typer.Exit):
    """Exit raised after the renderer has printed the cancellation result."""


class RunProgressRenderer:
    """Render one execution monitor while preserving machine-output silence."""

    def __init__(
        self,
        context: ProgressDisplayContext,
        *,
        console: Console | None = None,
    ) -> None:
        self.latest_event: ExecutionProgressEvent | None = None
        self._given_console = console
        self._context = context
        self._live: Live | None = None
        self._closed = False
        self._entered = False
        self._lock = threading.RLock()
        self._activity: deque[ExecutionProgressEvent] = deque(maxlen=5)
        self._attention: dict[tuple[Path, str], tuple[ExecutionProgressEvent, str | None]] = {}
        self._succeeded: set[tuple[Path, str]] = set()
        self._failed: set[tuple[Path, str]] = set()
        self._active: set[tuple[Path, str]] = set()
        self._current_run_name = context.run_name
        self._current_log_path = context.log_path
        self._total_jobs = context.total_jobs
        # Set once a drain starts. The event's own count is of that instant: a row may be on its
        # way just after it, or not go out at all, so the notice counts the active rows.
        self._stopping = False
        self._waiting: str | None = None
        self._waits = 0
        # The monitor reports failures itself; log lines go to the run's log file only.
        self._quiet_console = run_log_only()

    @property
    def _console(self) -> Console:
        return self._given_console or page.console()

    def __enter__(self) -> RunProgressRenderer:
        """Enter the execution screen before provider work starts."""

        if self._entered:
            return self
        self._entered = True
        self._quiet_console.__enter__()
        page.view_is_open(self.close)
        self._start_live()
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> bool:
        del exc_value, traceback
        self.close()
        self._quiet_console.__exit__(None, None, None)
        if exc_type is KeyboardInterrupt:
            Page("Run cancelled", "Run cancelled by user.", "warning").facts(
                "Run", [("Name", self._current_run_name)]
            ).facts("Files", [("Log", self._current_log_path)]).show()
            raise ExecutionCancelled(code=1)
        return False

    def __call__(self, event: ExecutionProgressEvent) -> None:
        # The two events of a stop arrive inside a signal handler, which may have interrupted
        # any of our locks. They only leave a value for the drawing thread, or write at once.
        if event.kind == "run_stopping":
            self.latest_event = event
            self._stopping = True
            if self._live is None:
                os.write(1, f"  finishing {event.inflight_jobs} in-flight requests\n".encode())
            return
        if event.kind == "run_terminated":
            self._leave_at_once()
            return
        with self._lock:
            # Keep this reference for interrupt/error summaries even if teardown already ran.
            self.latest_event = event
            if event.kind == "retry_wait":
                self._waits += 1
                self._waiting = event.failure_detail
                if self._live is None and not self._closed:
                    page.say(page.outside(event.failure_detail or ""))
                return
            self._update_state(event)
        if self._live is None and not self._closed:
            self._start_live()

    def _leave_at_once(self) -> None:
        """The process ends as soon as this returns, so the frame on the screen has to be whole."""
        self._closed = True
        live = self._live
        drawn = live is None or live._lock.acquire(timeout=0.5)
        try:
            cursor = "\x1b[?25h\n" if live is not None else ""
            os.write(
                1,
                (
                    f"{cursor}\n⚠ Run cancelled by user. "
                    "Unfinished dispatched requests remain uncertain.\n"
                ).encode(),
            )
        finally:
            if live is not None and drawn:
                live._lock.release()

    def close(self) -> None:
        """Replace the live region, if there is one, by the one frame that stays."""

        with self._lock:
            if self._closed:
                return
            self._closed = True
        if self._live is not None:
            self._live.stop()
        room = max(40, self._console.width)
        titled = page.is_titled()
        page.put(self._frame().render(room, titled=titled), self._console)
        page.mark_titled()

    def _start_live(self) -> None:
        if self._live is not None or not self._console.is_terminal:
            return
        self._live = Live(
            console=self._console,
            get_renderable=self._drawn,
            refresh_per_second=8,
            transient=True,
        )
        self._live.start(refresh=True)

    def _drawn(self) -> Group:
        room = max(40, self._console.width)
        with self._lock:
            lines = self._frame().render(room, titled=page.is_titled())
        return Group(*page.fitted(lines, self._console.width))

    def _update_state(self, event: ExecutionProgressEvent) -> None:
        self._total_jobs = event.total_jobs
        self._current_run_name = event.run_name
        self._current_log_path = event.log_path
        if event.job_id is None:
            if event.kind == "run_cancelled":
                self._remember_attention(event, event.failure_detail)
            return
        key = (event.run_root, event.job_id)
        if event.kind == "job_started":
            if key not in self._succeeded and key not in self._failed and key not in self._active:
                self._active.add(key)
                self._activity.append(event)
        elif event.kind == "job_not_dispatched":
            self._active.discard(key)
        elif event.kind == "job_completed":
            if key not in self._succeeded and key not in self._failed:
                self._active.discard(key)
                self._succeeded.add(key)
                self._activity.append(event)
                self._waiting = None
        elif event.kind == "job_failed":
            if key not in self._succeeded and key not in self._failed:
                self._active.discard(key)
                self._failed.add(key)
                self._remember_attention(event, event.failure_detail)
                self._waiting = None

    def _remember_attention(self, event: ExecutionProgressEvent, detail: str | None) -> None:
        key = (event.run_root, event.job_id or "run_cancelled")
        self._attention.pop(key, None)
        self._attention[key] = (event, detail)

    def _frame(self) -> Page:
        """What there is to see now, as one part of the page."""
        context = self._context
        done = len(self._succeeded) + len(self._failed)
        total = max(self._total_jobs, 0)
        rows = "row" if total == 1 else "rows"
        told = f"{done} of {total} {rows} {'is' if total == 1 else 'are'} done."
        if not self._closed:
            told = f"Sending {total} {rows}: {done} done."
        part = Page(_run_heading(context.run_type), told if total else "There is nothing to send.")
        part.facts(
            "Run",
            [
                ("Project", context.project_name),
                ("Recipe", ", ".join(context.recipe_names)),
                ("Name", self._current_run_name or context.run_name),
                ("Rows", self._bar(done, total)),
                ("", self._counts(done, total)),
            ],
        )
        if self._stopping:
            part.note(_stopped_line(len(self._active), over=self._closed), "warning")
        part.lines("Run", "Needs attention", self._attention_lines())
        part.lines("Run", "Recent activity", [self._activity_line(e) for e in self._activity])
        return part.facts("Files", [("Log", self._current_log_path or context.log_path)])

    def _bar(self, done: int, total: int) -> list[Text]:
        size = min(_WIDEST_BAR, self._console.width - _BESIDE_BAR)
        count = Text(f"{done} / {total}")
        if size < _NARROWEST_BAR:
            return [count]
        full = size * done // total if total else 0
        # Success has one colour, and a finished run with failures is not one.
        colour = "gm.success" if done == total and not self._failed else "gm.choice"
        return [Text.assemble(("━" * full, colour), ("─" * (size - full), "gm.label"), " ", count)]

    def _counts(self, done: int, total: int) -> list[Text]:
        active = len(self._active)
        return [
            Text(f"✓ {len(self._succeeded)} succeeded", "gm.success"),
            Text(f"✗ {len(self._failed)} failed", "gm.error" if self._failed else "gm.label"),
            Text(f"↻ {active} active", "gm.label"),
            Text(f"○ {max(total - done - active, 0)} queued", "gm.label"),
        ]

    def _attention_lines(self) -> list[Marked]:
        items = list(self._attention.values())
        lines = [self._attention_line(event, detail) for event, detail in items[-3:]]
        if (hidden := len(items) - 3) > 0:
            lines.append(Marked("", "", f"+{hidden} more failures in the log"))
        if self._waiting and not self._closed:
            lines.append(Marked("⚠", "gm.warning", self._waiting))
        elif self._waits and self._closed:
            many = "once" if self._waits == 1 else f"{self._waits} times"
            told = f"Waited {many} before sending again. The log says why."
            lines.append(Marked("⚠", "gm.warning", told))
        return lines

    def _attention_line(self, event: ExecutionProgressEvent, detail: str | None) -> Marked:
        if event.kind == "run_cancelled":
            message = "run cancelled"
        else:
            failure = {
                "failed_request": "request failed",
                "failed_validation": "validation failed",
            }.get(event.job_status or "", "failed")
            message = f"job {event.job_id} {failure}"
        if detail:
            message = f"{message} · {detail.splitlines()[0]}"
        return Marked("✗", "gm.error", self._of_run(event, message))

    def _activity_line(self, event: ExecutionProgressEvent) -> Marked:
        completed = event.kind == "job_completed"
        words = self._of_run(event, f"job {event.job_id} {'completed' if completed else 'started'}")
        return Marked("✓", "gm.success", words) if completed else Marked("↻", "gm.label", words)

    def _of_run(self, event: ExecutionProgressEvent, words: str) -> str:
        """A sample has several runs at once, so each line names its own."""
        return f"{event.run_name} · {words}" if self._context.run_type == "sample" else words


def _run_heading(run_type: str) -> str:
    return _RUN_HEADINGS[run_type.strip().lower()]


def _stopped_line(inflight: int, *, over: bool) -> str:
    if over or not inflight:
        return "Stopped: unsent rows stay pending."
    requests = "request" if inflight == 1 else "requests"
    return (
        f"Stopped: finishing {inflight} {requests} already sent; unsent rows stay pending. "
        "Ctrl-C now quits without their responses."
    )
