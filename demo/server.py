"""Local Gemini-format server that answers the demo's screening requests from answers.jsonl.

GenMaster reaches it as an ordinary `gemini` recipe whose base URL is this loopback address,
so every command, preview, run record and export in the recordings is GenMaster's own. Only
the answers come from answers.jsonl; each line records its source.

    python3 -I demo/server.py --port 8799 --delay 0.8
"""

import argparse
import csv
import json
import socketserver
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

HERE = Path(__file__).resolve().parent
V2_MARKER = "Answer maybe when the abstract alone cannot settle it."


def strings(value):
    """Every string inside a decoded JSON value."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for item in value.values():
            yield from strings(item)
    elif isinstance(value, list):
        for item in value:
            yield from strings(item)


class Server(ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        # Skip HTTPServer's reverse-DNS lookup of its host, which can take seconds on macOS.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = "127.0.0.1", self.server_address[1]


def handler(answers, titles, delay):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format, *args):  # noqa: A002 - stdlib signature
            pass

        def do_POST(self):  # noqa: N802 - stdlib naming
            payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            text = "\n".join(strings(payload))
            version = "v2" if V2_MARKER in text else "v1"
            row = next((row_id for title, row_id in titles.items() if title in text), None)
            answer = answers.get((version, row))
            if answer is None:
                return self.reply(404, {"error": {"code": 404, "message": f"no demo answer for "
                                                  f"{version} row {row}", "status": "NOT_FOUND"}})
            time.sleep(delay)
            content = json.dumps(answer)
            self.reply(200, {
                "id": f"demo-{version}-{row}",
                "model": payload.get("model", "demo"),
                "status": "completed",
                "steps": [{"type": "model_output", "content": [{"type": "text", "text": content}]}],
                "usage": {"total_input_tokens": len(text) // 4,
                          "total_output_tokens": len(content) // 4,
                          "total_thought_tokens": 0},
            })

        def reply(self, status, body):
            raw = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8799)
    parser.add_argument("--delay", type=float, default=0.8, help="seconds before each reply")
    parser.add_argument("--answers", type=Path, default=HERE / "answers.jsonl")
    args = parser.parse_args()

    answers = {}
    for line in args.answers.read_text().splitlines():
        record = json.loads(line)
        answers[(record["version"], record["id"])] = record["answer"]
    with (HERE / "data" / "abstracts.csv").open(newline="") as source:
        titles = {row["title"]: row["id"] for row in csv.DictReader(source)}

    server = Server(("127.0.0.1", args.port), handler(answers, titles, args.delay))
    print(f"demo server on 127.0.0.1:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        sys.exit(0)


if __name__ == "__main__":
    main()
