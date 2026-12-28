"""Local Gemini wire stub for no-cost end-to-end walks.

Not collected by pytest (pytest only collects ``test_*.py``). The Gemini
counterpart of ``tests/e2e/fake_provider.py``: a real HTTP server on 127.0.0.1
speaking the exact wire shapes the installed ``google-genai`` SDK emits and
parses, so tests drive the real SDK over real HTTP instead of duck-typed
fakes. Point the SDK at it with::

    genai.Client(
        api_key="test-key",
        http_options=types.HttpOptions(base_url="http://127.0.0.1:<port>"),
    )

Routes served (paths observed from google-genai 2.19.0):

- ``POST /v1beta/interactions`` — Interactions API (sync generation).
- ``POST /upload/v1beta/files`` — resumable upload: an initiate request
  (``X-Goog-Upload-Command: start``) returns an ``X-Goog-Upload-URL`` loopback
  session URL, then the byte upload finalizes with
  ``X-Goog-Upload-Status: final``.
- ``DELETE /v1beta/files/{name}`` and
  ``GET /v1beta/files/{name}:download?alt=media``.
- ``POST /v1beta/models/{model}:batchGenerateContent``,
  ``GET /v1beta/batches/{name}``, ``GET /v1beta/batches``.

Failure injection mirrors ``fake_provider.py``: ``SCRIPT`` maps a marker in
the request text to a behaviour (``http_error``, ``bad_json``,
``failed_status``, ``incomplete_status``, ``ok``). ``incomplete_status`` answers
200 with the documented cut-off status ``incomplete`` and the scripted partial
text (``""`` scripts a cut-off without text). Batch state is scripted per run via
``BATCH_STATES`` (each ``batches.get`` pops the next state; a terminal
``JOB_STATE_SUCCEEDED`` makes the stub synthesize a keyed JSONL result file
from the recorded batch input). ``RESULT_LINE_OVERRIDES`` replaces one job's
result line verbatim (malformed-line injection), and ``UPLOAD_SCRIPT`` maps
an upload file-name marker to an initiate-time HTTP error. ``BATCH_CREATE_ERROR``
rejects batch creation with an HTTP error before creating any provider batch;
``BATCH_CREATE_DROP`` creates the batch and then closes the connection without a
reply, the lost-reply case a client cannot tell from a failed create.
``BATCH_CREATE_DELAY`` waits that many seconds before creating the batch, so a test can
interrupt the client in between. A reset ends the wait and no batch is created.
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
from typing import Any, cast
from urllib.parse import parse_qs, urlsplit


class LoopbackHTTPServer(ThreadingHTTPServer):
    """A threading HTTP server that skips ``HTTPServer``'s reverse-DNS lookup of its host.

    That lookup only fills ``server_name``, and ``socket.getfqdn("127.0.0.1")`` has taken
    35 seconds on Python 3.15 on macOS, longer than callers wait for a stub to start.
    """

    def server_bind(self) -> None:
        socketserver.TCPServer.server_bind(self)
        self.server_name = "127.0.0.1"
        self.server_port = self.server_address[1]


# These two helpers mirror fake_provider.py verbatim; both stubs are kept
# self-contained so either runs standalone via ``python tests/e2e/fake_*.py``.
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


# Interaction behaviours keyed by a marker appearing in the request body.
SCRIPT: dict[str, dict[str, Any]] = {}
# Upload behaviours keyed by a marker appearing in the upload's file name.
UPLOAD_SCRIPT: dict[str, dict[str, Any]] = {}
# Where an upload is told to send its bytes, when that is not here.
UPLOAD_ADDRESS: str | None = None
# Batch states popped one per batches.get; each new batch gets a fresh copy.
BATCH_STATES: list[str] = [
    "JOB_STATE_PENDING",
    "JOB_STATE_RUNNING",
    "JOB_STATE_SUCCEEDED",
]
# Job key -> raw JSONL result line used verbatim instead of a synthesized one.
RESULT_LINE_OVERRIDES: dict[str, str] = {}
BATCH_CREATE_ERROR: dict[str, Any] | None = None
BATCH_CREATE_DROP = False
BATCH_CREATE_DELAY = 0.0
BATCH_LIST_PAGE_SIZE = 100
BATCH_LIST_HIDDEN_POLLS = 0

# Every request, in arrival order: method, path, headers, parsed JSON body
# (or None), and the raw body bytes. Also appended to RECORD_PATH if set.
CALLS: list[dict[str, Any]] = []
# The headers of each request in CALLS.
HEADERS: list[dict[str, str]] = []
RECORD_PATH: Path | None = None
_LOCK = threading.Lock()
_RELEASE = threading.Event()

_default_batch_states = tuple(BATCH_STATES)
_files: dict[str, dict[str, Any]] = {}
_upload_sessions: dict[str, dict[str, Any]] = {}
_batches: dict[str, dict[str, Any]] = {}
_counters = {"file": 0, "upload": 0, "batch": 0, "interaction": 0}


class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002 - stdlib signature
        """Silence the default stderr access log."""

    # --- routing ---------------------------------------------------------

    def do_GET(self) -> None:  # noqa: N802 - stdlib naming
        path = urlsplit(self.path).path
        if path.startswith("/v1beta/files/") and path.endswith(":download"):
            self._record("GET", b"")
            self._handle_download(path[len("/v1beta/") : -len(":download")])
            return
        if path.startswith("/v1beta/batches/"):
            self._record("GET", b"")
            self._handle_batch_get(path[len("/v1beta/") :])
            return
        if path == "/v1beta/batches":
            self._record("GET", b"")
            self._handle_batch_list()
            return
        self._record("GET", b"")
        self._send_error(404, f"unknown GET {self.path}")

    def do_DELETE(self) -> None:  # noqa: N802 - stdlib naming
        path = urlsplit(self.path).path
        self._record("DELETE", b"")
        if path.startswith("/v1beta/files/"):
            name = path[len("/v1beta/") :]
            with _LOCK:
                _files.pop(name, None)
            self._send_json(200, {})
            return
        self._send_error(404, f"unknown DELETE {self.path}")

    def do_POST(self) -> None:  # noqa: N802 - stdlib naming
        length = int(self.headers.get("Content-Length", 0) or 0)
        raw = self.rfile.read(length)
        path = urlsplit(self.path).path
        # Set by the next reset, which this request then no longer belongs to.
        released = _RELEASE
        if path == "/upload/v1beta/files" and self._upload_command().startswith("start"):
            self._record("POST", raw)
            self._handle_upload_initiate(raw)
            return
        if path == "/upload/v1beta/files":
            self._record("POST", raw)
            self._handle_upload_bytes(raw)
            return
        self._record("POST", raw)
        if path == "/v1beta/interactions":
            self._handle_interaction(self._json_body(raw))
            return
        if path.startswith("/v1beta/models/") and path.endswith(":batchGenerateContent"):
            self._handle_batch_create(self._json_body(raw), released)
            return
        self._send_error(404, f"unknown POST {self.path}")

    # --- interactions -----------------------------------------------------

    def _handle_interaction(self, payload: dict[str, Any]) -> None:
        text = json.dumps(payload)
        behaviour: dict[str, Any] = {"kind": "ok"}
        for marker, spec in SCRIPT.items():
            if marker in text:
                behaviour = spec
                break

        time.sleep(behaviour.get("delay", 0))
        if behaviour["kind"] == "http_error":
            self._send_error(
                behaviour.get("status", 500),
                behaviour.get("message", "injected failure"),
                extra=behaviour.get("headers", {}),
            )
            return

        with _LOCK:
            _counters["interaction"] += 1
            interaction_id = f"int-{_counters['interaction']}"

        if behaviour["kind"] == "failed_status":
            self._send_json(
                200,
                {
                    "id": interaction_id,
                    "model": payload.get("model", "stub-gemini"),
                    "status": "failed",
                    "errors": [{"message": behaviour.get("message", "injected failure")}],
                    "usage": {
                        "total_input_tokens": 11,
                        "total_output_tokens": 13,
                        "total_thought_tokens": 2,
                    },
                },
            )
            return

        if behaviour["kind"] == "incomplete_status":
            partial_text = behaviour.get("text", "partial answer")
            steps = (
                []
                if not partial_text
                else [
                    {
                        "type": "model_output",
                        "content": [{"type": "text", "text": partial_text}],
                    }
                ]
            )
            self._send_json(
                200,
                {
                    "id": interaction_id,
                    "model": payload.get("model", "stub-gemini"),
                    "status": "incomplete",
                    "steps": steps,
                    "usage": {
                        "total_input_tokens": 11,
                        "total_output_tokens": 13,
                        "total_thought_tokens": 2,
                    },
                },
            )
            return

        content = _interaction_text(payload, behaviour, seed=text)
        self._send_json(
            200,
            {
                "id": interaction_id,
                "model": payload.get("model", "stub-gemini"),
                "status": "completed",
                "steps": [
                    {
                        "type": "model_output",
                        "content": [{"type": "text", "text": content}],
                    }
                ],
                "usage": {
                    "total_input_tokens": 11,
                    "total_output_tokens": 13,
                    "total_thought_tokens": 2,
                },
            },
        )

    # --- files ------------------------------------------------------------

    def _handle_upload_initiate(self, raw: bytes) -> None:
        file_meta = self._json_body(raw).get("file", {})
        file_name = self.headers.get("X-Goog-Upload-File-Name", "")
        display_name = file_meta.get("displayName", file_name)
        for marker, spec in UPLOAD_SCRIPT.items():
            if marker in file_name or marker in str(display_name):
                self._send_error(
                    spec.get("status", 500), spec.get("message", "injected upload failure")
                )
                return

        declared_length = int(self.headers.get("X-Goog-Upload-Header-Content-Length", 0))
        with _LOCK:
            _counters["upload"] += 1
            session_id = str(_counters["upload"])
            _upload_sessions[session_id] = {
                "declared_length": declared_length,
                "mime_type": self.headers.get("X-Goog-Upload-Header-Content-Type")
                or file_meta.get("mimeType"),
                "display_name": display_name,
            }
        port = cast("ThreadingHTTPServer", self.server).server_address[1]
        address = UPLOAD_ADDRESS or f"http://127.0.0.1:{port}"
        upload_url = f"{address}/upload/v1beta/files?upload_id={session_id}"
        self._send_json(200, {}, extra={"X-Goog-Upload-URL": upload_url})

    def _handle_upload_bytes(self, raw: bytes) -> None:
        session_id = parse_qs(urlsplit(self.path).query).get("upload_id", [""])[0]
        with _LOCK:
            session = _upload_sessions.pop(session_id, None)
        if session is None:
            self._send_error(400, f"unknown upload session {session_id!r}")
            return
        if session["declared_length"] != len(raw):
            self._send_error(
                400,
                f"declared {session['declared_length']} bytes, received {len(raw)}",
            )
            return

        with _LOCK:
            _counters["file"] += 1
            name = f"files/{_counters['file']}"
            resource = {
                "name": name,
                "displayName": session["display_name"],
                "mimeType": session["mime_type"],
                "sizeBytes": str(len(raw)),
                "uri": f"https://files.stub.local/v1beta/{name}",
                "state": "ACTIVE",
            }
            _files[name] = {"resource": resource, "content": raw}
        self._send_json(200, {"file": resource}, extra={"X-Goog-Upload-Status": "final"})

    def _handle_download(self, name: str) -> None:
        with _LOCK:
            entry = _files.get(name)
        if entry is None:
            self._send_error(404, f"unknown file {name!r}")
            return
        content = entry["content"]
        self.send_response(200)
        self.send_header("Content-Type", "application/octet-stream")
        self.send_header("Content-Length", str(len(content)))
        self.end_headers()
        self.wfile.write(content)

    # --- batches ----------------------------------------------------------

    def _handle_batch_create(self, payload: dict[str, Any], released: threading.Event) -> None:
        if BATCH_CREATE_ERROR is not None:
            self._send_error(
                BATCH_CREATE_ERROR.get("status", 400),
                BATCH_CREATE_ERROR.get("message", "injected batch create rejection"),
            )
            return
        if BATCH_CREATE_DELAY:
            released.wait(BATCH_CREATE_DELAY)
        batch = payload.get("batch", {})
        input_config = batch.get("inputConfig", {})
        with _LOCK:
            if released.is_set():
                self.close_connection = True
                return
            _counters["batch"] += 1
            name = f"batches/{_counters['batch']}"
            job = {
                "name": name,
                "display_name": batch.get("displayName"),
                "model": payload.get("model"),
                "input_file": input_config.get("fileName"),
                "states": list(BATCH_STATES),
                "current": None,
                "result_file": None,
            }
            _batches[name] = job
        if BATCH_CREATE_DROP:
            self.close_connection = True
            return
        self._send_json(200, _batch_envelope(self._advance(job)))

    def _handle_batch_get(self, name: str) -> None:
        with _LOCK:
            job = _batches.get(name)
        if job is None:
            self._send_error(404, f"unknown batch {name!r}")
            return
        self._send_json(200, _batch_envelope(self._advance(job)))

    def _handle_batch_list(self) -> None:
        with _LOCK:
            jobs = list(_batches.values())
        global BATCH_LIST_HIDDEN_POLLS
        if BATCH_LIST_HIDDEN_POLLS:
            BATCH_LIST_HIDDEN_POLLS -= 1
            jobs = []
        query = parse_qs(urlsplit(self.path).query)
        start = int(query.get("pageToken", ["0"])[0])
        end = start + BATCH_LIST_PAGE_SIZE
        payload: dict[str, Any] = {"operations": [_batch_envelope(job) for job in jobs[start:end]]}
        if end < len(jobs):
            payload["nextPageToken"] = str(end)
        self._send_json(200, payload)

    def _advance(self, job: dict[str, Any]) -> dict[str, Any]:
        with _LOCK:
            if job["states"]:
                job["current"] = job["states"].pop(0)
            needs_results = job["current"] == "JOB_STATE_SUCCEEDED" and job["result_file"] is None
        if needs_results:
            result_file = _generate_results(job)
            with _LOCK:
                job["result_file"] = result_file
        return job

    # --- plumbing -----------------------------------------------------------

    def _upload_command(self) -> str:
        return self.headers.get("X-Goog-Upload-Command", "")

    def _json_body(self, raw: bytes) -> dict[str, Any]:
        return json.loads(raw or b"{}")

    def _record(self, method: str, raw: bytes) -> None:
        try:
            parsed: Any = json.loads(raw) if raw else None
        except ValueError:  # JSONDecodeError, or UnicodeDecodeError for binary uploads
            parsed = None
        entry = {
            "method": method,
            "path": self.path,
            "headers": dict(self.headers),
            "json": parsed,
            "body": raw,
        }
        with _LOCK:
            CALLS.append(entry)
            HEADERS.append(dict(self.headers))
            if RECORD_PATH is not None:
                with RECORD_PATH.open("a", encoding="utf-8") as handle:
                    record = {key: value for key, value in entry.items() if key != "body"}
                    record["body"] = raw.decode("utf-8", "replace")
                    handle.write(json.dumps(record) + "\n")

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

    def _send_error(self, status: int, message: str, extra: dict[str, str] | None = None) -> None:
        self._send_json(
            status,
            {"error": {"code": status, "message": message, "status": "UNKNOWN"}},
            extra=extra,
        )


def _interaction_text(payload: dict[str, Any], behaviour: dict[str, Any], *, seed: str) -> str:
    if behaviour["kind"] == "bad_json":
        return "this is not json at all"
    schema = _interaction_schema(payload)
    if schema is not None:
        return json.dumps(_synthesize(schema, seed))
    return behaviour.get("text") or f"summary::{_first_user_snippet(seed)}"


def _interaction_schema(payload: dict[str, Any]) -> dict[str, Any] | None:
    """Extract the structured-output schema from an Interactions request."""

    response_format = payload.get("response_format")
    if isinstance(response_format, dict):
        response_format = [response_format]
    if not isinstance(response_format, list):
        return None
    for entry in response_format:
        if isinstance(entry, dict) and isinstance(entry.get("schema"), dict):
            return entry["schema"]
    return None


def _batch_envelope(job: dict[str, Any]) -> dict[str, Any]:
    """Render the LRO-style envelope the SDK's ``_BatchJob_from_mldev`` reads."""

    metadata: dict[str, Any] = {
        "state": job["current"],
        "displayName": job["display_name"],
        "model": job["model"],
    }
    if job["result_file"] is not None:
        metadata["output"] = {"responsesFile": job["result_file"]}
    return {"name": job["name"], "metadata": metadata}


def _generate_results(job: dict[str, Any]) -> str:
    """Synthesize a keyed JSONL result file from the recorded batch input."""

    with _LOCK:
        entry = _files.get(job["input_file"] or "")
        if entry is None:
            raise RuntimeError(f"batch {job['name']} input {job['input_file']!r} not uploaded")
        input_lines = entry["content"].decode("utf-8").splitlines()

        _counters["file"] += 1
        result_name = f"files/{_counters['file']}"
        rendered = "\n".join(_result_line(line) for line in input_lines if line.strip()) + "\n"
        _files[result_name] = {
            "resource": {"name": result_name, "mimeType": "application/jsonl"},
            "content": rendered.encode("utf-8"),
        }
    return result_name


def _result_line(input_line: str) -> str:
    record = json.loads(input_line)
    key = record["key"]
    if key in RESULT_LINE_OVERRIDES:
        return RESULT_LINE_OVERRIDES[key]
    request = record.get("request", {})
    text = _batch_request_text(request)
    generation_config = request.get("generation_config", {})
    response_format = generation_config.get("response_format") or {}
    schema = response_format.get("text", {}).get("schema")
    if isinstance(schema, dict):
        content = json.dumps(_synthesize(schema, text))
    else:
        content = f"batch::{_first_user_snippet(text)}"
    return json.dumps(
        {
            "key": key,
            "response": {
                "modelVersion": request.get("model", "stub-gemini"),
                "candidates": [
                    {
                        "content": {"role": "model", "parts": [{"text": content}]},
                        "finishReason": "STOP",
                    }
                ],
                "usageMetadata": {
                    "promptTokenCount": 11,
                    "candidatesTokenCount": 13,
                    "thoughtsTokenCount": 2,
                    "totalTokenCount": 24,
                },
            },
        }
    )


def _batch_request_text(request: dict[str, Any]) -> str:
    contents = request.get("contents", [])
    for content in contents:
        for part in content.get("parts", []):
            if isinstance(part, dict) and isinstance(part.get("text"), str):
                return part["text"]
    return ""


def file_content(name: str) -> bytes:
    """Read one stored file's bytes (test assertions on uploads/results)."""

    with _LOCK:
        return _files[name]["content"]


def batch_names() -> list[str]:
    """Return provider batch names in creation order."""

    with _LOCK:
        return list(_batches)


def forget_batches() -> dict[str, dict[str, Any]]:
    """Answer 404 for every batch created so far; returns them for ``restore_batches``."""

    with _LOCK:
        forgotten = dict(_batches)
        _batches.clear()
        return forgotten


def restore_batches(batches: dict[str, dict[str, Any]]) -> None:
    with _LOCK:
        _batches.update(batches)


def end_batches(state: str) -> None:
    """Move every batch to one final state."""

    with _LOCK:
        for batch in _batches.values():
            batch["states"] = []
            batch["current"] = state


def reset() -> None:
    """Clear scripted behaviours, recorded calls, and all stored state."""

    global RECORD_PATH, BATCH_LIST_PAGE_SIZE, BATCH_LIST_HIDDEN_POLLS, BATCH_CREATE_ERROR
    global BATCH_CREATE_DROP, BATCH_CREATE_DELAY, _RELEASE
    with _LOCK:
        _RELEASE.set()
        _RELEASE = threading.Event()
        BATCH_CREATE_ERROR = None
        BATCH_CREATE_DROP = False
        BATCH_CREATE_DELAY = 0.0
        BATCH_LIST_PAGE_SIZE = 100
        BATCH_LIST_HIDDEN_POLLS = 0
        SCRIPT.clear()
        UPLOAD_SCRIPT.clear()
        BATCH_STATES[:] = _default_batch_states
        RESULT_LINE_OVERRIDES.clear()
        CALLS.clear()
        HEADERS.clear()
        RECORD_PATH = None
        _files.clear()
        _upload_sessions.clear()
        _batches.clear()
        for key in _counters:
            _counters[key] = 0


def serve(port: int = 8766) -> ThreadingHTTPServer:
    try:
        server = LoopbackHTTPServer(("127.0.0.1", port), Handler)
    except OSError as error:
        # Almost always a stub left running by an earlier walk. Say so plainly.
        sys.exit(f"cannot bind 127.0.0.1:{port}: {error}\nfree it, or pass --port")
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def main(argv: list[str] | None = None) -> None:
    global RECORD_PATH, BATCH_LIST_PAGE_SIZE, BATCH_LIST_HIDDEN_POLLS

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--script", type=Path, help="JSON file of marker -> behaviour")
    parser.add_argument("--record", type=Path, help="append every request as JSONL")
    args = parser.parse_args(argv)

    if args.script is not None:
        SCRIPT.update(json.loads(args.script.read_text(encoding="utf-8")))
    if args.record is not None:
        RECORD_PATH = args.record
        args.record.touch(exist_ok=True)

    serve(args.port)
    print(f"fake gemini on 127.0.0.1:{args.port}", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
