"""Listener restarts preserve request evidence across evaluation episodes."""

from __future__ import annotations

import http.client
import json
import socket
import subprocess
import sys
import time
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from tests.e2e import agent_task, fake_gemini


@contextmanager
def _running_stub(command: list[str]) -> Iterator[None]:
    with subprocess.Popen(
        command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
    ) as process:
        try:
            assert process.stdout is not None
            startup = process.stdout.readline()
            assert startup.startswith("fake "), startup
            yield
        finally:
            process.terminate()
            process.wait(timeout=10)


@pytest.mark.parametrize(
    ("entrypoint", "route", "payload"),
    [
        ("fake_provider", "/v1/chat/completions", {
            "messages": [{"role": "user", "content": "record this request"}],
        }),
        ("fake_responses", "/v1/responses", {"input": "record this request"}),
        ("fake_gemini", "/v1beta/interactions", {"input": "record this request"}),
        ("agent_task", "/v1/chat/completions", {
            "messages": [{"role": "user", "content": "record this request"}],
        }),
    ],
)
def test_restart_preserves_prior_requests_and_appends(
    tmp_path: Path, entrypoint: str, route: str, payload: dict[str, Any],
) -> None:
    script = Path(__file__).with_name(f"{entrypoint}.py")
    if entrypoint == "agent_task":
        wheel = tmp_path / "genmaster-0.0.0-py3-none-any.whl"
        wheel.write_bytes(b"stand-in wheel")
        task = agent_task.prepare(tmp_path / "task", wheel=wheel)
        port = json.loads((task / "fixture.json").read_text())["port"]
        record = task / "stub-calls.jsonl"
        command = [sys.executable, str(script), "serve", str(task)]
    else:
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        record = tmp_path / "calls.jsonl"
        command = [sys.executable, str(script), "--port", str(port), "--record", str(record)]

    before = b""
    for model in ("before-restart", "after-restart"):
        with _running_stub(command):
            assert record.read_bytes() == before, "startup changed earlier request evidence"
            request = urllib.request.Request(
                f"http://127.0.0.1:{port}{route}",
                json.dumps({**payload, "model": model}).encode(),
                {"Content-Type": "application/json"},
            )
            with urllib.request.urlopen(request, timeout=10) as response:
                assert response.status == 200
                response.read()
        after = record.read_bytes()
        assert after.startswith(before)
        before = after

    records = [json.loads(line) for line in before.splitlines()]
    bodies = records if entrypoint in {"fake_provider", "agent_task"} else [
        entry["json"] for entry in records
    ]
    assert [body["model"] for body in bodies] == ["before-restart", "after-restart"]
    if entrypoint == "agent_task":
        assert all(entry["_received_at"] for entry in records)


def test_a_batch_held_by_the_stub_does_not_reach_into_the_next_test() -> None:
    fake_gemini.reset()
    fake_gemini.BATCH_CREATE_DELAY = 0.5
    server = fake_gemini.serve(0)
    client = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=0.1)
    try:
        client.request("POST", "/v1beta/models/stub:batchGenerateContent", '{"batch": {}}')
        with pytest.raises(TimeoutError):
            client.getresponse()
        assert len(fake_gemini.CALLS) == 1

        fake_gemini.reset()
        time.sleep(0.8)

        assert fake_gemini.batch_names() == []
    finally:
        client.close()
        server.shutdown()
        server.server_close()
        fake_gemini.reset()


def test_a_batch_request_overtaken_by_a_reset_leaves_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fake_gemini.reset()
    server = fake_gemini.serve(0)
    client = http.client.HTTPConnection("127.0.0.1", server.server_address[1], timeout=5)
    read = fake_gemini.Handler._json_body

    def reset_meanwhile(self, raw: bytes):
        # The request is recorded by now, and its batch is not made yet.
        assert len(fake_gemini.CALLS) == 1
        fake_gemini.reset()
        return read(self, raw)

    monkeypatch.setattr(fake_gemini.Handler, "_json_body", reset_meanwhile)
    try:
        client.request("POST", "/v1beta/models/stub:batchGenerateContent", '{"batch": {}}')
        with pytest.raises(http.client.RemoteDisconnected):
            client.getresponse()

        assert fake_gemini.batch_names() == []
    finally:
        client.close()
        server.shutdown()
        server.server_close()
        fake_gemini.reset()
