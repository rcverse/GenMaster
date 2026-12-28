"""The watch loop renders each poll and exits cleanly on Ctrl+C."""

from __future__ import annotations

import pytest

from genmaster.cli.page import Page


def test_watch_status_renders_each_poll_until_interrupted(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.cli import watch

    polls: list[str] = []
    updates: list[str] = []
    sleeps: list[float] = []

    def load_status() -> str:
        polls.append(f"poll-{len(polls) + 1}")
        return polls[-1]

    class _Live:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        def __enter__(self) -> _Live:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

        def update(self, group, *, refresh: bool) -> None:
            updates.append("\n".join(line.plain for line in group.renderables))

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        if len(sleeps) == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(watch, "Live", _Live)
    monkeypatch.setattr(watch, "result_page", lambda value, *, title: Page(title, value))
    monkeypatch.setattr(watch.time, "sleep", fake_sleep)

    watch.watch_status(load_status)

    assert polls == ["poll-1", "poll-2"]
    # Each redraw is the whole page, so each has the title.
    assert updates == [f"❯ GenMaster.  ▶ Run status\n\n  {poll}" for poll in polls]
    assert sleeps == [1, 1]
