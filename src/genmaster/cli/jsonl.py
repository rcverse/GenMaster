"""The complete GenMaster JSON Lines output boundary."""

from __future__ import annotations

import json
from collections.abc import Mapping

import typer

from genmaster.app.serialization import to_json_value

_PROTOCOL = "genmaster/v3"


class JsonlWriter:
    """Write protocol records and enforce one terminal record per command."""

    def __init__(self, command: str) -> None:
        self.command = command
        self._terminal_written = False

    @property
    def terminal_written(self) -> bool:
        return self._terminal_written

    def plan(self, data: object) -> None:
        self._write("plan", data)

    def progress(self, data: object) -> None:
        from genmaster.io import utc_now

        value = to_json_value(data)
        if isinstance(value, dict):
            value["observed_at"] = value.get("observed_at") or utc_now()
        if getattr(data, "kind", None) in {"run_stopping", "run_terminated"}:
            import os

            terminated = getattr(data, "kind", None) == "run_terminated"
            envelope = {
                "protocol": _PROTOCOL,
                "command": self.command,
                "event": "error" if terminated else "progress",
                "data": {
                    "code": "interrupted",
                    "message": "Run cancelled by user; dispatched requests remain uncertain.",
                }
                if terminated
                else value,
            }
            os.write(1, (json.dumps(envelope, ensure_ascii=False) + "\n").encode())
            if terminated:
                self._terminal_written = True
        else:
            self._write("progress", value)

    def result(self, data: object) -> None:
        self._write("result", data, terminal=True)

    def error(
        self,
        *,
        code: str,
        message: str,
        details: Mapping[str, object] | None = None,
        next_steps: list[str] | None = None,
        error_context: Mapping[str, object] | None = None,
        operational_error: object | None = None,
    ) -> None:
        data: dict[str, object] = {"code": code, "message": message}
        if details is not None:
            data["details"] = details
        if next_steps is not None:
            data["next_steps"] = next_steps
        if error_context is not None:
            data["error_context"] = error_context
        if operational_error is not None:
            data["operational_error"] = operational_error
        self._write("error", data, terminal=True)

    def _write(self, event: str, data: object, *, terminal: bool = False) -> None:
        if self._terminal_written:
            raise RuntimeError("JSON Lines terminal record has already been written.")
        typer.echo(
            json.dumps(
                {
                    "protocol": _PROTOCOL,
                    "command": self.command,
                    "event": event,
                    "data": to_json_value(data),
                },
                ensure_ascii=False,
                separators=(",", ":"),
            )
        )
        if terminal:
            self._terminal_written = True
