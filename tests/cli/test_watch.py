"""The watch loop renders each poll and exits cleanly on Ctrl+C."""

from __future__ import annotations

import pytest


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

    def fake_render(value: str, *, title: str) -> None:
        print(f"{title}: {value}")

    class _Live:
        def __init__(self, *args: object, **kwargs: object) -> None:
            pass

        def __enter__(self) -> _Live:
            return self

        def __exit__(self, *args: object) -> bool:
            return False

        def update(self, renderable: object, *, refresh: bool) -> None:
            updates.append(str(renderable))

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        if len(sleeps) == 2:
            raise KeyboardInterrupt

    monkeypatch.setattr(watch, "Live", _Live)
    monkeypatch.setattr(watch, "render_result", fake_render)
    monkeypatch.setattr(watch.time, "sleep", fake_sleep)

    watch.watch_status(load_status)

    assert polls == ["poll-1", "poll-2"]
    assert updates == [
        "GenMaster · Run Status: poll-1",
        "GenMaster · Run Status: poll-2",
    ]
    assert sleeps == [1, 1]
