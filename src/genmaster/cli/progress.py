"""Human execution progress rendering.

The execution engine emits records, while this module owns the terminal presentation of those
records. In particular, it is deliberately unaware of provider details and never writes
anything in JSON or text output modes.

The monitor refreshes one local region of the normal terminal. It never enters the terminal's
alternate screen, so the forecast the operator approved stays visible above the live region and
the final frame stays in scrollback under it.
"""

from __future__ import annotations

import os
import threading
from collections import deque
from dataclasses import dataclass
from pathlib import Path

import typer
from rich.console import Console, RenderableType
from rich.live import Live
from rich.panel import Panel
from rich.progress import BarColumn, Progress, TextColumn
from rich.table import Table
from rich.text import Text

from genmaster.app.runs import ExecutionProgressEvent, run_log_only
from genmaster.cli.present import CLI_THEME, SYMBOLS, HumanScreen, KvGroup, semantic_heading

_MAX_LAYOUT_WIDTH = 116
# Below this the full progress line cannot hold a useful bar beside its label and count.
_MIN_BAR_LAYOUT_WIDTH = 40
# "Jobs" plus both column gaps plus room for the "<completed> / <total>" count.
_BAR_WIDTH_RESERVE = 20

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
        self._console = console or Console(theme=CLI_THEME)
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
        # Set once a drain starts; requests already in flight keep reporting after it.
        self._stopping_inflight: int | None = None
        # The monitor reports failures itself; log lines go to the run's log file only.
        self._quiet_console = run_log_only()

    def __enter__(self) -> RunProgressRenderer:
        """Enter the execution screen before provider work starts."""

        with self._lock:
            if self._entered:
                return self
            self._entered = True
            self._quiet_console.__enter__()
            if self._should_render() and self._console.is_terminal:
                self._start_live()
        return self

    def __exit__(self, exc_type: object, exc_value: object, traceback: object) -> bool:
        del exc_value, traceback
        self.close()
        self._quiet_console.__exit__(None, None, None)
        if exc_type is KeyboardInterrupt:
            HumanScreen("GenMaster · Run Cancelled").warning(
                "Run cancelled by user.",
                groups=[
                    KvGroup(
                        "Run",
                        [
                            ("Run", self._current_run_name),
                            ("Log", self._current_log_path),
                        ],
                        SYMBOLS["execution"],
                    )
                ],
            ).render()
            raise ExecutionCancelled(code=1)
        return False

    def __call__(self, event: ExecutionProgressEvent) -> None:
        # Signal callbacks must not enter Rich locks or join its refresh thread.
        # A second Ctrl-C can interrupt the first notification's rendering.
        if event.kind == "retry_wait":
            self.latest_event = event
            os.write(1, f"\n{event.failure_detail}\n".encode())
            return
        if event.kind == "run_stopping":
            self.latest_event = event
            self._stopping_inflight = event.inflight_jobs or 0
            os.write(1, f"\nfinishing {event.inflight_jobs} in-flight requests\n".encode())
            return
        if event.kind == "run_terminated":
            self._closed = True
            cursor = "\x1b[?25h" if self._console.is_terminal else ""
            os.write(
                1,
                (
                    cursor + "\nGenMaster · Run Cancelled\nRun cancelled by user. "
                    "Unfinished dispatched requests remain uncertain.\n"
                ).encode(),
            )
            return
        with self._lock:
            # Keep this reference for interrupt/error summaries even if teardown already ran.
            self.latest_event = event
            self._update_state(event)
            if self._closed or not self._should_render():
                return
            if self._live is None:
                if self._console.is_terminal:
                    self._start_live()
                return
            self._live.update(self._build_renderable(), refresh=True)

    def close(self) -> None:
        """Restore the original terminal and, for piped human output, print one final frame."""

        with self._lock:
            if self._closed:
                return
            self._closed = True

            if self._live is not None:
                # Stop the live region before the caller prints its result, so the final
                # monitor frame settles into scrollback and the summary lands beneath it.
                self._live.stop()
                return

            if self._should_render():
                # Non-TTY human output is append-only and intentionally emits no intermediate
                # cards. This is the sole frame written by the renderer.
                self._console.print(self._build_renderable())
                self._console.print()

    def _should_render(self) -> bool:
        return True

    def _start_live(self) -> None:
        if self._live is not None:
            return
        self._live = Live(
            self._build_renderable(),
            console=self._console,
            refresh_per_second=4,
            screen=False,
            transient=False,
        )
        self._live.start(refresh=True)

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
        elif event.kind == "job_failed":
            if key not in self._succeeded and key not in self._failed:
                self._active.discard(key)
                self._failed.add(key)
                self._remember_attention(event, event.failure_detail)

    def _remember_attention(self, event: ExecutionProgressEvent, detail: str | None) -> None:
        key = (event.run_root, event.job_id or "run_cancelled")
        self._attention.pop(key, None)
        self._attention[key] = (event, detail)

    def _build_renderable(self) -> Table:
        """Build the whole monitor as one fixed-width stack.

        Every part is laid out inside a single grid of ``layout_width`` so a long run
        name, failure snippet, or log path folds instead of widening the monitor past
        the card beside it.
        """

        context = self._context
        log_path = self._current_log_path or context.log_path
        layout_width = self._layout_width()

        stack = Table.grid()
        stack.width = layout_width
        stack.expand = False
        stack.add_column(overflow="fold")
        blocks = [
            semantic_heading(
                SYMBOLS["heading"],
                f"GenMaster · {_run_heading(context.run_type)}",
                title_style="gm.heading",
            ),
            self._card(layout_width),
            self._jobs_block(layout_width),
            self._attention_block(),
            self._activity_block(),
            self._log_footer(log_path),
        ]
        for index, block in enumerate(item for item in blocks if item is not None):
            if index:
                stack.add_row(Text())
            stack.add_row(block)
        return stack

    def _layout_width(self) -> int:
        available_width = max(1, self._console.width - 2)
        return min(_MAX_LAYOUT_WIDTH, available_width)

    def _card(self, layout_width: int) -> Panel:
        context = self._context
        rows = Table.grid(padding=(0, 4))
        if layout_width >= 100:
            rows.add_column(style="gm.label", no_wrap=True)
            rows.add_column(overflow="fold", ratio=1)
            rows.add_column(style="gm.label", no_wrap=True)
            rows.add_column(overflow="fold", ratio=1)
            rows.add_row(
                "Project",
                context.project_name,
                "Recipe",
                ", ".join(context.recipe_names) or "-",
            )
            rows.add_row("Run", self._current_run_name or context.run_name, "", "")
        else:
            rows.add_column(style="gm.label", no_wrap=True)
            rows.add_column(overflow="fold")
            rows.add_row("Project", context.project_name)
            rows.add_row("Recipe", ", ".join(context.recipe_names) or "-")
            rows.add_row("Run", self._current_run_name or context.run_name)
        # expand must stay on: with expand=False Rich treats width as a maximum and
        # shrinks the card to its content, breaking the shared left-edge width system.
        return Panel(rows, width=layout_width, border_style="gm.border")

    def _jobs_block(self, layout_width: int) -> RenderableType:
        total_jobs = max(self._total_jobs, 0)
        succeeded = len(self._succeeded)
        failed = len(self._failed)
        active = len(self._active)
        processed = succeeded + failed
        queued = max(total_jobs - processed - active, 0)
        block = Table.grid()
        block.add_column(overflow="fold")
        if layout_width >= _MIN_BAR_LAYOUT_WIDTH:
            progress = Progress(
                TextColumn("Jobs"),
                BarColumn(
                    bar_width=max(1, layout_width - _BAR_WIDTH_RESERVE),
                    style="gm.progress_remaining",
                    complete_style="gm.progress",
                    finished_style="gm.progress_finished",
                ),
                TextColumn("{task.completed} / {task.total}"),
                console=self._console,
                auto_refresh=False,
                expand=False,
            )
            progress.add_task("Jobs", total=total_jobs, completed=processed)
            block.add_row(progress)
        block.add_row(
            Text.assemble(
                (f"{SYMBOLS['success']} {succeeded} succeeded", "gm.success"),
                "    ",
                (f"{SYMBOLS['error']} {failed} failed", "gm.error" if failed else "gm.muted"),
            )
        )
        block.add_row(
            Text.assemble(
                (f"{SYMBOLS['execution']} {active} active", "gm.accent"),
                "    ",
                (f"○ {queued} queued", "gm.muted"),
            )
        )
        if self._stopping_inflight is not None:
            inflight = self._stopping_inflight
            finishing = (
                "" if inflight == 0
                else f" finishing {inflight} request{'' if inflight == 1 else 's'} already sent;"
            )
            quitting = "" if inflight == 0 else " Ctrl-C now quits without their responses."
            block.add_row(
                Text(
                    f"{SYMBOLS['warning']} Stopped:{finishing} unsent rows stay pending.{quitting}",
                    style="gm.warning",
                )
            )
        return block

    def _attention_block(self) -> Table | None:
        if not self._attention:
            return None
        items = list(self._attention.values())
        block = Table.grid()
        block.add_column(overflow="fold")
        block.add_row(semantic_heading(SYMBOLS["warning"], "Attention"))
        for event, detail in items[-3:]:
            block.add_row(_attention_line(event, detail, sample=self._context.run_type == "sample"))
        hidden = len(items) - 3
        if hidden > 0:
            block.add_row(Text(f"  +{hidden} more failures in the log", style="gm.muted"))
        return block

    def _activity_block(self) -> Table | None:
        if not self._activity:
            return None
        block = Table.grid()
        block.add_column(overflow="fold")
        block.add_row(semantic_heading(SYMBOLS["execution"], "Recent activity"))
        for event in self._activity:
            block.add_row(_activity_line(event, sample=self._context.run_type == "sample"))
        return block

    def _log_footer(self, log_path: Path) -> Table:
        label = "Current run log" if self._context.run_type == "sample" else "Full log"
        return _marked_line(SYMBOLS["output"], "gm.muted", Text(f"{label}  {log_path}", "gm.muted"))


def _run_heading(run_type: str) -> str:
    return _RUN_HEADINGS[run_type.strip().lower()]


def _activity_line(event: ExecutionProgressEvent, *, sample: bool) -> Table:
    marker, marker_style, detail = _format_activity(event)
    if sample:
        detail = f"{event.run_name} · {detail}"
    return _marked_line(marker, marker_style, Text(detail))


def _format_activity(event: ExecutionProgressEvent) -> tuple[str, str, str]:
    job_id = event.job_id
    if event.kind == "job_completed":
        detail = f"job {job_id} completed" if job_id is not None else "job completed"
        return (SYMBOLS["success"], "gm.success", detail)
    if event.kind == "job_started":
        detail = f"job {job_id} started" if job_id is not None else "job started"
        return (SYMBOLS["execution"], "gm.accent", detail)
    return (SYMBOLS["execution"], "gm.accent", event.kind.replace("_", " "))


def _attention_line(
    event: ExecutionProgressEvent, detail: str | None, *, sample: bool
) -> Table:
    if event.kind == "run_cancelled":
        message = "run cancelled"
    else:
        failure = {
            "failed_request": "request failed",
            "failed_validation": "validation failed",
        }.get(event.job_status or "", "failed")
        message = f"job {event.job_id} {failure}"
    if sample:
        message = f"{event.run_name} · {message}"
    if detail:
        message = f"{message} · {detail.splitlines()[0]}"
    return _marked_line(SYMBOLS["error"], "gm.error", Text(message))


def _marked_line(marker: str, marker_style: str, body: Text) -> Table:
    """An indented marker and its text; wrapped text continues under the text, not the margin."""

    line = Table.grid(padding=(0, 1))
    line.add_column(no_wrap=True)
    line.add_column(overflow="fold")
    line.add_row(Text.assemble("  ", (marker, marker_style)), body)
    return line
