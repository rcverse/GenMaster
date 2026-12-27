"""Local Responses API stub for no-cost end-to-end walks.

Run standalone with ``uv run python tests/e2e/fake_responses.py --port 8767`` and
point an ``openai-responses`` recipe at ``http://127.0.0.1:8767/v1``. ``SCRIPT``
maps a marker in the request body to completed, incomplete, refused, malformed,
unsupported, unknown-status, HTTP-error, or dropped-reply behaviour. Every request
is captured with its method and path; no real provider is contacted.
"""

from __future__ import annotations

import argparse
import json
import re
import socketserver
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit


class LoopbackHTTPServer(ThreadingHTTPServer):
    """A threading HTTP server that skips ``HTTPServer``'s reverse-DNS lookup of its host.

    That lookup only fills ``server_name``, and ``socket.getfqdn("127.0.0.1")`` has taken
    35 seconds on Python 3.15 on macOS, longer than callers wait for a stub to start.
    """

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        self.server_name = "127.0.0.1"
        self.server_port = self.server_address[1]

SCRIPT: dict[str, dict[str, Any]] = {}
CALLS: list[dict[str, Any]] = []
# The headers of each request in CALLS.
HEADERS: list[dict[str, str]] = []
RECORD_PATH: Path | None = None
_LOCK = threading.Lock()
_COUNTER = 0


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        """Silence the default stderr access log."""

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length)
        try:
            payload = json.loads(raw or b"{}")
        except (UnicodeDecodeError, ValueError):
            payload = None
        self._record(raw, payload)
        if urlsplit(self.path).path != "/v1/responses":
            self._send_json(404, {"error": {"message": f"unknown POST {self.path}"}})
            return
        if not isinstance(payload, dict):
            self._send_json(400, {"error": {"message": "request body must be a JSON object"}})
            return

        text = json.dumps(payload)
        behaviour: dict[str, Any] = {"kind": "ok"}
        for marker, spec in SCRIPT.items():
            if marker in text:
                behaviour = spec
                break
        kind = behaviour["kind"]
        if kind == "drop":
            self.close_connection = True
            return
        if kind == "http_error":
            self._send_json(
                behaviour.get("status", 500),
                {"error": {"message": behaviour.get("message", "injected failure")}},
                extra=behaviour.get("headers", {}),
            )
            return

        time.sleep(behaviour.get("delay", 0))
        global _COUNTER
        with _LOCK:
            _COUNTER += 1
            response_id = f"resp-{_COUNTER}"
        status = "mystery" if kind == "unknown_status" else (
            "incomplete" if kind == "incomplete" else "completed"
        )
        content = _response_text(payload, behaviour, seed=text)
        output: list[dict[str, Any]] = []
        if kind == "refused":
            output.append(
                _message(
                    response_id,
                    [
                        {"type": "output_text", "text": content, "annotations": []},
                        {"type": "refusal", "refusal": behaviour.get("refusal", "refused")},
                    ],
                )
            )
        else:
            output.append(
                _message(
                    response_id,
                    [{"type": "output_text", "text": content, "annotations": []}],
                )
            )
        if kind == "unsupported":
            output.append(
                {
                    "type": "function_call",
                    "id": "fc-1",
                    "call_id": "call-1",
                    "name": "lookup",
                    "arguments": "{}",
                }
            )
        applied = behaviour.get("applied_settings", {})
        reasoning = dict(payload.get("reasoning", {}))
        if isinstance(applied.get("reasoning"), dict):
            reasoning.update(applied["reasoning"])
        text_config = payload.get("text", {})
        if isinstance(applied.get("text"), dict):
            text_config = {**text_config, **applied["text"]}
        response: dict[str, Any] = {
            "id": response_id,
            "object": "response",
            "created_at": 0,
            "model": applied.get("model", payload.get("model", "stub")),
            "status": status,
            "output": output,
            "usage": {
                "input_tokens": 11,
                "output_tokens": 13,
                "output_tokens_details": {"reasoning_tokens": 2},
                "total_tokens": 24,
            },
        }
        if reasoning:
            response["reasoning"] = reasoning
        if text_config:
            response["text"] = text_config
        if "max_output_tokens" in payload or "max_output_tokens" in applied:
            response["max_output_tokens"] = applied.get(
                "max_output_tokens", payload.get("max_output_tokens")
            )
        if "temperature" in payload or "temperature" in applied:
            response["temperature"] = applied.get("temperature", payload.get("temperature"))
        if kind == "incomplete":
            response["incomplete_details"] = {"reason": "max_output_tokens"}
        self._send_json(200, response)

    def _record(self, raw: bytes, payload: Any) -> None:
        entry = {
            "method": "POST",
            "path": self.path,
            "json": payload,
            "body": raw.decode("utf-8", "replace"),
        }
        with _LOCK:
            CALLS.append(entry)
            HEADERS.append(dict(self.headers))
            if RECORD_PATH is not None:
                with RECORD_PATH.open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(entry) + "\n")

    def _send_json(
        self, status: int, body: dict[str, Any], extra: dict[str, str] | None = None
    ) -> None:
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(raw)


def _message(response_id: str, content: list[dict[str, Any]]) -> dict[str, Any]:
    return {
        "type": "message",
        "id": f"msg-{response_id}",
        "role": "assistant",
        "status": "completed",
        "content": content,
    }


def _response_text(payload: dict[str, Any], behaviour: dict[str, Any], *, seed: str) -> str:
    kind = behaviour["kind"]
    if kind == "bad_json":
        return "this is not json at all"
    if "text" in behaviour:
        return str(behaviour["text"])
    schema = _request_schema(payload)
    if schema is not None:
        return json.dumps(_synthesize(schema, seed))
    if kind == "incomplete":
        return "partial answer"
    if kind == "refused":
        return "I cannot help with that."
    return f"summary::{_first_user_snippet(seed)}"


def _request_schema(payload: dict[str, Any]) -> dict[str, Any] | None:
    text = payload.get("text", {})
    fmt = text.get("format", {}) if isinstance(text, dict) else {}
    schema = fmt.get("schema") if isinstance(fmt, dict) else None
    return schema if isinstance(schema, dict) else None


def _synthesize(schema: dict[str, Any], seed: str) -> Any:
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


def _first_user_snippet(text: str) -> str:
    match = re.search(r"[A-Za-z][A-Za-z0-9 ]{2,40}", text)
    return match.group(0).strip()[:40] if match else "row"


def reset() -> None:
    global RECORD_PATH, _COUNTER
    with _LOCK:
        SCRIPT.clear()
        CALLS.clear()
        HEADERS.clear()
        RECORD_PATH = None
        _COUNTER = 0


def serve(port: int = 8767) -> ThreadingHTTPServer:
    try:
        server = LoopbackHTTPServer(("127.0.0.1", port), Handler)
    except OSError as error:
        sys.exit(f"cannot bind 127.0.0.1:{port}: {error}\nfree it, or pass --port")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main(argv: list[str] | None = None) -> None:
    global RECORD_PATH

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8767)
    parser.add_argument("--script", type=Path, help="JSON file of marker -> behaviour")
    parser.add_argument("--record", type=Path, help="append every request as JSONL")
    args = parser.parse_args(argv)
    if args.script is not None:
        SCRIPT.update(json.loads(args.script.read_text(encoding="utf-8")))
    if args.record is not None:
        RECORD_PATH = args.record
        args.record.touch(exist_ok=True)

    serve(args.port)
    print(f"fake responses on 127.0.0.1:{args.port}", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
