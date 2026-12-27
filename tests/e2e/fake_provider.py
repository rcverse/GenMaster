"""Local OpenAI-compatible provider stub for no-cost end-to-end walks.

Not collected by pytest (pytest only collects ``test_*.py``). Run it standalone:

    uv run python tests/e2e/fake_provider.py --port 8765 --record /tmp/calls.jsonl

Then point a recipe at it::

    --api-format openai-chat --base-url http://127.0.0.1:8765/v1

That is a supported configuration, not a test hook:
``providers/contract.py::validate_endpoint_rules`` permits plain HTTP on loopback while
forcing HTTPS everywhere else.

Failure injection is scripted with a JSON file mapping a marker that appears in
the request text to a behaviour::

    {"ROW-3": {"kind": "http_error", "status": 500, "message": "boom"},
     "ROW-4": {"kind": "http_error", "status": 429, "headers": {"Retry-After": "1"}},
     "ROW-5": {"kind": "bad_json"},
     "ROW-6": {"kind": "hang"}}

``hang`` records the request and never answers it, so the client stays waiting until it is
killed; ``reset()`` releases held requests.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import socket
import socketserver
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any


class LoopbackHTTPServer(ThreadingHTTPServer):
    """A threading HTTP server that skips ``HTTPServer``'s reverse-DNS lookup of its host.

    That lookup only fills ``server_name``, and ``socket.getfqdn("127.0.0.1")`` has taken
    35 seconds on Python 3.15 on macOS, longer than callers wait for a stub to start.
    """

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        self.server_name = "127.0.0.1"
        self.server_port = self.server_address[1]

# Scripted behaviours keyed by a marker appearing in the request text.
SCRIPT: dict[str, dict[str, Any]] = {}
# Every request payload, in arrival order. Also appended to RECORD_PATH if set.
CALLS: list[dict[str, Any]] = []
# The headers of each request in CALLS, with lower-case names.
HEADERS: list[dict[str, str]] = []
RECORD_PATH: Path | None = None
_RECORD_LOCK = threading.Lock()
# Set by reset() so held ("hang") requests end with the walk or test that made them.
_RELEASE = threading.Event()


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - stdlib signature
        """Silence the default stderr access log."""

    def do_POST(self) -> None:  # noqa: N802 - stdlib naming
        length = int(self.headers.get("Content-Length", 0))
        payload = json.loads(self.rfile.read(length) or b"{}")
        _record(payload, {name.lower(): value for name, value in self.headers.items()})

        text = json.dumps(payload.get("messages", []))
        behaviour: dict[str, Any] = {"kind": "ok"}
        for marker, spec in SCRIPT.items():
            if marker in text:
                behaviour = spec
                break

        if behaviour["kind"] == "hang":
            _RELEASE.wait()
            self.close_connection = True
            return

        if behaviour["kind"] == "http_error":
            body = json.dumps(
                {
                    "error": {
                        "type": "server_error",
                        "message": behaviour.get("message", "injected failure"),
                    }
                }
            )
            self._send(behaviour.get("status", 500), body, extra=behaviour.get("headers", {}))
            return

        time.sleep(behaviour.get("delay", 0))
        structured = payload.get("response_format", {}).get("type") == "json_schema"
        if behaviour["kind"] == "bad_json":
            content = "this is not json at all"
        elif structured and "text" not in behaviour:
            schema = payload["response_format"]["json_schema"]["schema"]
            content = json.dumps(_synthesize(schema, text))
        else:
            content = behaviour.get("text") or f"summary::{_first_user_snippet(text)}"

        self._send(
            200,
            json.dumps(
                {
                    "id": "chatcmpl-fake",
                    "object": "chat.completion",
                    "created": 0,
                    "model": behaviour.get("model", payload.get("model", "fake")),
                    "choices": [
                        {
                            "index": 0,
                            "message": {"role": "assistant", "content": content},
                            "finish_reason": behaviour.get("finish_reason", "stop"),
                        }
                    ],
                    "usage": {
                        "prompt_tokens": 1,
                        "completion_tokens": 1,
                        "completion_tokens_details": {"reasoning_tokens": 0},
                        "total_tokens": 2,
                    },
                }
            ),
        )

    def _send(self, status: int, body: str, extra: dict[str, str] | None = None) -> None:
        raw = body.encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(raw)


def _record(payload: dict[str, Any], headers: dict[str, str] | None = None) -> None:
    with _RECORD_LOCK:
        CALLS.append(payload)
        HEADERS.append(headers or {})
        if RECORD_PATH is not None:
            with RECORD_PATH.open("a", encoding="utf-8") as handle:
                handle.write(json.dumps(payload) + "\n")


def _first_user_snippet(text: str) -> str:
    match = re.search(r"[A-Za-z][A-Za-z0-9 ]{2,40}", text)
    return match.group(0).strip()[:40] if match else "row"


def _synthesize(schema: dict[str, Any], seed: str) -> Any:
    """Build a value conforming to the requested schema, so structured output parses."""

    if "enum" in schema:
        return schema["enum"][0]
    kind = schema.get("type", "string")
    if kind == "object":
        properties: dict[str, Any] = schema.get("properties", {})
        return {key: _synthesize(value, seed) for key, value in properties.items()}
    if kind == "array":
        return [_synthesize(schema.get("items", {"type": "string"}), seed)]
    if kind in ("integer", "number"):
        return 7
    if kind == "boolean":
        return True
    return f"generated::{_first_user_snippet(seed)}"


def reset() -> None:
    """Clear scripted behaviours and recorded calls between walks or tests."""

    global RECORD_PATH, _RELEASE
    with _RECORD_LOCK:
        SCRIPT.clear()
        CALLS.clear()
        HEADERS.clear()
        RECORD_PATH = None
        _RELEASE.set()
        _RELEASE = threading.Event()


def free_port() -> int:
    """A port for a server that starts later, in another process.

    The system hands out ports from 32768 or 49152 up, so one below them is not given to a parallel
    test in the meantime.
    """

    while True:
        port = random.randrange(20_000, 32_000)
        with socket.socket() as probe:
            try:
                probe.bind(("127.0.0.1", port))
            except OSError:
                continue
        return port


def serve(port: int = 8765) -> ThreadingHTTPServer:
    try:
        server = LoopbackHTTPServer(("127.0.0.1", port), Handler)
    except OSError as error:
        # Almost always a stub left running by an earlier walk. Say so plainly.
        sys.exit(f"cannot bind 127.0.0.1:{port}: {error}\nfree it, or pass --port")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main(argv: list[str] | None = None) -> None:
    global RECORD_PATH

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--script", type=Path, help="JSON file of marker -> behaviour")
    parser.add_argument("--record", type=Path, help="append every request payload as JSONL")
    args = parser.parse_args(argv)

    if args.script is not None:
        SCRIPT.update(json.loads(args.script.read_text(encoding="utf-8")))
    if args.record is not None:
        RECORD_PATH = args.record
        args.record.touch(exist_ok=True)

    serve(args.port)
    print(f"fake provider on 127.0.0.1:{args.port}", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
