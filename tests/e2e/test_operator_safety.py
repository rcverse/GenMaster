"""Faults that could cost an operator money, answers or a secret, driven through the CLI.

Every test authors its project with real commands and sends only to the loopback stub.
"""

from __future__ import annotations

import csv
import json
import os
import subprocess
import time
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner, Result

from genmaster.cli.app import app
from tests.e2e import fake_gemini, fake_provider


@dataclass
class Operator:
    """One disposable workspace and the commands an operator types in it."""

    root: Path
    port: int

    @property
    def workspace(self) -> Path:
        return self.root / "genmaster"

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}/v1"

    def cli(self, *args: object, env: dict[str, str | None] | None = None) -> Result:
        return CliRunner().invoke(
            app,
            ["--workspace", str(self.workspace), "--no-input", *map(str, args)],
            env={"TEST_KEY": "dummy", "COLUMNS": "200", "TERM": "dumb", **(env or {})},
        )

    def ok(self, *args: object, env: dict[str, str | None] | None = None) -> Result:
        result = self.cli(*args, env=env)
        assert result.exit_code == 0, result.output
        return result

    def records(
        self, *args: object, env: dict[str, str | None] | None = None
    ) -> list[dict[str, Any]]:
        result = self.cli("--output", "jsonl", *args, env=env)
        return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]

    def data(self, *args: object, env: dict[str, str | None] | None = None) -> Any:
        """The final record's data; an error record is returned as it is."""
        return self.records(*args, env=env)[-1]["data"]

    def write(self, name: str, content: object) -> Path:
        path = self.root / name
        path.write_text(content if isinstance(content, str) else json.dumps(content))
        return path

    def project(self, name: str, rows: Sequence[Sequence[str]]) -> Path:
        source = self.root / f"{name}.csv"
        with source.open("w", newline="") as handle:
            csv.writer(handle).writerows(rows)
        self.ok("project", "create", name, "--data", source)
        return self.workspace / "projects" / name

    def recipe_options(self, *fields: str, schema: dict[str, Any] | None = None) -> list[object]:
        options: list[object] = ["--prompt-mode", "default"]
        options += ["--prompt-instructions", self.write("instructions.txt", "Summarise the row.")]
        for field in fields:
            options += ["--field", field]
        options += (
            ["--structured-output", "--schema", self.write("schema.json", schema)]
            if schema is not None
            else ["--no-structured-output"]
        )
        options += ["--api-format", "openai-chat", "--model", "stub", "--base-url", self.base_url]
        return [*options, "--api-key-env", "TEST_KEY", "--retry-count", "0"]

    def recipe(
        self,
        project: str,
        *fields: str,
        schema: dict[str, Any] | None = None,
        extra: Sequence[object] = (),
    ) -> Result:
        return self.cli(
            "recipe", "create", project, "summary",
            *self.recipe_options(*fields, schema=schema), *extra,
        )

    def preview(self, *command: object) -> str:
        """Save a preview and return its ID."""
        data = self.records(*command, "--dry-run")
        assert data[-1]["event"] == "result", data[-1]
        return next(item["data"]["plan_id"] for item in data if item["event"] == "plan")

    def run(self, project: str) -> Path:
        """Preview, apply and return the new run's folder."""
        plan_id = self.preview("run", "start", project)
        return Path(self.data("run", "apply", "--id", plan_id, "--yes")["run_path"])


@pytest.fixture
def operator(tmp_path: Path) -> Iterator[Operator]:
    fake_provider.reset()
    server = fake_provider.serve(0)
    try:
        yield Operator(tmp_path, server.server_address[1])
    finally:
        server.shutdown()
        server.server_close()
        fake_provider.reset()


@pytest.fixture
def finished_run(operator: Operator) -> Path:
    """A completed two-row run of project `demo`."""
    operator.project("demo", [["id", "title"], ["ROW-1", "Alpha"], ["ROW-2", "Beta"]])
    assert operator.recipe("demo", "id", "title").exit_code == 0
    return operator.run("demo")


@pytest.mark.parametrize("reason", ["", "  "])
def test_a_blank_skip_reason_is_refused_and_leaves_the_run_unchanged(
    operator: Operator, finished_run: Path, reason: str
) -> None:
    events = (finished_run / "events.jsonl").read_bytes()

    refused = operator.data("run", "skip", "demo", finished_run.name, "0002", "--reason", reason)

    assert refused["code"] == "invalid_request"
    assert "reason" in refused["message"]
    assert (finished_run / "events.jsonl").read_bytes() == events
    operator.ok("run", "status", "demo", finished_run.name)


def test_a_run_that_records_an_empty_skip_reason_still_opens(
    operator: Operator, finished_run: Path
) -> None:
    """GenMaster 0.2.0 wrote the empty reason before refusing it."""
    from genmaster.runs.storage import RunStorage

    RunStorage(finished_run).append("skipped", job_id="0002", data={"reason": ""})

    status = operator.data("run", "status", "demo", finished_run.name)
    assert status["summary"]["job_counts"] == {"completed": 1, "skipped": 1}
    operator.ok("run", "list", "demo")
    operator.ok("project", "show", "demo")
    operator.ok("run", "inspect", "demo", finished_run.name, "--job", "0002")
    operator.ok("run", "export", "demo", finished_run.name)


def _object(**properties: Any) -> dict[str, Any]:
    return {
        "type": "object",
        "properties": properties,
        "required": list(properties),
        "additionalProperties": False,
    }


@pytest.fixture
def web_schema() -> Iterator[tuple[str, list[str]]]:
    """A loopback web address that serves a schema, and every request it received."""
    import threading
    from http.server import BaseHTTPRequestHandler

    fetched: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
            pass

        def do_GET(self) -> None:  # noqa: N802
            fetched.append(self.path)
            body = b'{"type": "string"}'
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

    server = fake_provider.LoopbackHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}/shared.json", fetched
    finally:
        server.shutdown()
        server.server_close()


_BROKEN_SCHEMAS = {
    "points nowhere": _object(ok={"$ref": "#/$defs/nope"}),
    "missing anchor": _object(ok={"$ref": "#nope"}),
    "another file": _object(ok={"$ref": "shared.json"}),
    "inside a used definition": {
        **_object(ok={"$ref": "#/$defs/a"}),
        "$defs": {"a": {"type": "array", "items": {"$ref": "#/$defs/nope"}}},
    },
    "refers to itself": _object(ok={"$ref": "#/properties/ok"}),
    "refers to itself through anyOf": {
        **_object(ok={"$ref": "#/$defs/a"}),
        "$defs": {"a": {"anyOf": [{"$ref": "#/$defs/b"}]}, "b": {"$ref": "#/$defs/a"}},
    },
    "refers to itself after a nested value": {
        **_object(ok={"$ref": "#/$defs/a"}),
        "$defs": {
            "a": {"$ref": "#/$defs/list", "anyOf": [{"$ref": "#/$defs/b"}]},
            "b": {"$ref": "#/$defs/a"},
            "list": {"type": "array", "items": {"$ref": "#/$defs/b"}},
        },
    },
}


@pytest.mark.parametrize("schema", _BROKEN_SCHEMAS.values(), ids=_BROKEN_SCHEMAS)
def test_an_unusable_schema_reference_is_refused_when_the_recipe_is_saved(
    operator: Operator, schema: dict[str, Any]
) -> None:
    root = operator.project("demo", [["title"], ["ROW-1"]])

    refused = operator.recipe("demo", "title", schema=schema)

    assert refused.exit_code == 1
    assert "Schema reference" in refused.output
    assert "$defs" in refused.output
    assert not (root / "recipes/summary").exists()


def test_a_schema_is_never_fetched_from_the_web(
    operator: Operator, web_schema: tuple[str, list[str]]
) -> None:
    address, fetched = web_schema
    operator.project("demo", [["title"], ["ROW-1"]])

    refused = operator.recipe("demo", "title", schema=_object(ok={"$ref": address}))

    assert refused.exit_code == 1
    assert address in refused.output
    assert fetched == []


def test_every_preview_refuses_a_saved_schema_with_an_unusable_reference(
    operator: Operator,
) -> None:
    """A recipe saved by GenMaster 0.2.0, or edited by hand, is caught before it is paid for."""
    root = operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title", schema=_object(ok={"type": "string"})).exit_code == 0
    operator.ok("sample-set", "create", "demo", "pilot", "--rows", "1")
    saved = operator.preview("run", "start", "demo")
    broken = json.dumps(_BROKEN_SCHEMAS["points nowhere"])
    (root / "recipes/summary/schema.json").write_text(broken)
    options = operator.recipe_options("title", schema=_BROKEN_SCHEMAS["points nowhere"])
    source = operator.root / "demo.csv"

    for command in (
        ["run", "start", "demo", "--dry-run"],
        ["run", "apply", "--id", saved, "--yes"],
        ["sample", "run", "demo", "--sample-set", "pilot", "--recipe", "summary", "--dry-run"],
        ["run", "one-shot", "--data", source, "--recipe-name", "x", *options, "--dry-run"],
    ):
        error = operator.data(*command)
        assert error["code"] == "invalid_request", command
        assert "Schema reference '#/$defs/nope'" in error["message"], command
    assert fake_provider.CALLS == []


@pytest.mark.parametrize("kind", ["points nowhere", "refers to itself", "web"])
def test_a_run_frozen_with_an_unusable_reference_keeps_its_answers_and_refuses_more_requests(
    operator: Operator,
    web_schema: tuple[str, list[str]],
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    address, fetched = web_schema
    schema = _BROKEN_SCHEMAS.get(kind) or _object(ok={"$ref": address})
    fake_provider.SCRIPT["ROW-"] = {"kind": "ok"}
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    with monkeypatch.context() as earlier:
        # GenMaster 0.2.0 accepted these schemas.
        earlier.setattr("genmaster.schema.validate_schema_references", lambda schema: None)
        assert operator.recipe("demo", "title", schema=schema).exit_code == 0
        run = operator.run("demo")

    assert fetched == []
    status = operator.data("run", "status", "demo", run.name)
    assert status["summary"]["job_counts"] == {"failed_validation": 2}
    job = operator.data("run", "inspect", "demo", run.name, "--job", "0001")
    assert "cannot be checked" in job["inspection"]["last_error"]
    assert '{"ok"' in (run / "events.jsonl").read_text().replace('\\"', '"')
    calls = len(fake_provider.CALLS)
    error = operator.data("run", "resume", "demo", run.name, "--dry-run")
    assert "Schema reference" in error["message"]
    assert len(fake_provider.CALLS) == calls == 2


@pytest.mark.parametrize(
    "schema",
    [
        {**_object(ok={"$ref": "#/$defs/a"}), "$defs": {"a": {"type": "string"}}},
        {**_object(ok={"$ref": "#name"}), "$defs": {"a": {"$anchor": "name", "type": "string"}}},
        {
            "$id": "https://example.com/answer.json",
            **_object(ok={"$ref": "answer.json#/$defs/a"}),
            "$defs": {"a": {"type": "string"}},
        },
        {
            "$schema": "http://json-schema.org/draft-07/schema#",
            **_object(ok={"$ref": "#/definitions/a"}),
            "definitions": {"a": {"type": "string"}},
        },
        {
            **_object(ok={"type": "string"}),
            "properties": {
                "ok": {"type": "string"},
                "children": {"type": "array", "items": {"$ref": "#"}},
            },
        },
        _object(ok={"$ref": "https://json-schema.org/draft/2020-12/schema"}),
        _object(ok={"enum": [{"$ref": "#/a/literal/value"}, "x"]}),
    ],
    ids=["defs", "anchor", "own id", "draft 7", "tree", "metaschema", "literal"],
)
def test_references_inside_one_schema_file_are_accepted(schema: dict[str, Any]) -> None:
    from genmaster.schema import validate_schema_references

    validate_schema_references(schema)


_SHELL_ACCOUNT = {
    "OPENAI_ORG_ID": "org-from-shell",
    "OPENAI_PROJECT_ID": "proj-from-shell",
    "OPENAI_CUSTOM_HEADERS": "X-Extra: from-shell\nAuthorization: Bearer from-shell",
}


@pytest.mark.parametrize("api_format", ["openai-chat", "openai-responses"])
def test_openai_account_settings_in_the_shell_do_not_reach_another_endpoint(
    operator: Operator, api_format: str
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title", extra=["--api-format", api_format]).exit_code == 0
    preview = operator.ok("run", "start", "demo", "--dry-run", env=dict(_SHELL_ACCOUNT))
    assert "OPENAI_ORG_ID" not in preview.output

    operator.ok("run", "start", "demo", "--yes", env=dict(_SHELL_ACCOUNT))

    [headers] = fake_provider.HEADERS
    assert not [name for name, value in headers.items() if "from-shell" in value]
    assert not {"openai-organization", "openai-project"} & set(headers)
    assert headers["authorization"] == "Bearer dummy"


def test_openai_account_settings_for_openai_itself_are_named_in_the_preview(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    openai = ["--base-url", "https://api.openai.com/v1"]
    assert operator.recipe("demo", "title", extra=openai).exit_code == 0

    preview = operator.ok("run", "start", "demo", "--dry-run", env=dict(_SHELL_ACCOUNT))

    assert "OpenAI-Organization from OPENAI_ORG_ID" in preview.output
    assert "OpenAI-Project from OPENAI_PROJECT_ID" in preview.output
    assert "from-shell" not in preview.output
    assert "CUSTOM_HEADERS" not in preview.output

    from genmaster.providers.openai import sdk_client

    for name, value in _SHELL_ACCOUNT.items():
        monkeypatch.setenv(name, value)
    client = sdk_client(api_key="dummy", base_url="https://api.openai.com/v1", timeout=1)
    sent = {name: value for name, value in client.default_headers.items() if value}
    assert sent["OpenAI-Organization"] == "org-from-shell"
    assert sent["OpenAI-Project"] == "proj-from-shell"
    assert "X-Extra" not in sent


@pytest.mark.parametrize("api_format", ["gemini", "openai-chat", "openai-responses"])
@pytest.mark.parametrize(
    ("address", "reason"),
    [
        ("http://example.com/v1", "HTTPS"),
        ("example.com/v1", "HTTPS"),
        ("https://example.com/v1?api-version=1", "query string"),
        ("https://example.com/v1#part", "query string"),
    ],
)
def test_an_unsafe_or_unusable_address_is_refused_in_every_format(
    operator: Operator, api_format: str, address: str, reason: str
) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])

    refused = operator.recipe(
        "demo", "title", extra=["--api-format", api_format, "--base-url", address]
    )

    assert refused.exit_code == 1
    assert reason in refused.output


def test_an_address_accepted_by_an_earlier_version_is_refused_before_sending(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GenMaster 0.2.0 let the gemini format use plain HTTP to any host."""
    # Reaches this computer, and is not one of the loopback addresses the rule allows.
    address = f"http://0.0.0.0:{operator.port}/v1"
    monkeypatch.setenv("NO_PROXY", "*")
    operator.project("demo", [["title"], ["ROW-1"]])
    with monkeypatch.context() as earlier:
        earlier.setattr("genmaster.providers.registry.validate_endpoint_rules", lambda *_: None)
        assert operator.recipe("demo", "title", extra=["--base-url", address]).exit_code == 0
        run = operator.run("demo")
        saved = operator.preview("run", "start", "demo")
    sent = len(fake_provider.CALLS)

    for command in (
        ["run", "start", "demo", "--dry-run"],
        ["run", "apply", "--id", saved, "--yes"],
        ["run", "resume", "demo", run.name, "--rerun-resolved", "--dry-run"],
    ):
        assert "HTTPS" in operator.data(*command)["message"], command
    assert len(fake_provider.CALLS) == sent == 1
    operator.ok("run", "export", "demo", run.name)


@pytest.mark.parametrize("recursive", [False, True])
def test_a_folder_source_leaves_hidden_files_out_and_says_so(
    operator: Operator, recursive: bool
) -> None:
    folder = operator.root / "papers"
    (folder / ".git").mkdir(parents=True)
    (folder / "sub/.cache").mkdir(parents=True)
    for name in ("a.pdf", ".env", ".DS_Store", ".git/config", "sub/b.pdf", "sub/.cache/c.pdf"):
        (folder / name).write_text("content")

    options = ["--recursive"] if recursive else []
    created = operator.data("project", "create", "demo", "--data", folder, *options)

    source = Path(created["source_file"]).read_text()
    attached = [Path(row["attachment"]).name for row in csv.DictReader(source.splitlines())]
    assert attached == (["a.pdf", "b.pdf"] if recursive else ["a.pdf"])
    assert created["scanned_file_count"] == len(attached)
    assert created["hidden_file_count"] == (4 if recursive else 2)
    shown = operator.ok("project", "create", "again", "--data", folder, *options)
    assert "Hidden files left out" in shown.output


def _rename_source_column(project_root: Path, old: str, new: str) -> None:
    source = project_root / "inputs/source.csv"
    header, rest = source.read_text().split("\n", 1)
    source.write_text(",".join(new if n == old else n for n in header.split(",")) + "\n" + rest)


@pytest.mark.parametrize("column", ["title", "file"])
def test_a_column_missing_from_the_data_is_refused_before_a_preview(
    operator: Operator, column: str
) -> None:
    attached = operator.write("a.txt", "content")
    root = operator.project("demo", [["id", "title", "file"], ["1", "ROW-1", str(attached)]])
    assert operator.recipe("demo", "title", extra=["--attachment-field", "file"]).exit_code == 0
    operator.ok("sample-set", "create", "demo", "pilot", "--rows", "1")
    saved = operator.preview("run", "start", "demo")
    _rename_source_column(root, column, "renamed")

    for command in (
        ["run", "start", "demo", "--dry-run"],
        ["run", "apply", "--id", saved, "--yes"],
    ):
        message = operator.data(*command)["message"]
        assert f"'{column}'" in message and "renamed" in message, command
    sample = operator.data("sample", "run", "demo", "--recipe", "summary", "--dry-run")
    assert "message" in sample
    assert fake_provider.CALLS == []


def test_a_selected_column_no_template_uses_may_be_missing(operator: Operator) -> None:
    root = operator.project("demo", [["title", "note"], ["ROW-1", "x"]])
    template = operator.write("template.txt", "Read {title}.")
    created = operator.cli(
        "recipe", "create", "demo", "summary", "--prompt-mode", "customized",
        "--prompt-user", template, *operator.recipe_options("title", "note")[4:],
    )
    assert created.exit_code == 0, created.output
    _rename_source_column(root, "note", "renamed")

    operator.preview("run", "start", "demo")


def test_a_row_that_would_carry_nothing_fails_unsent(operator: Operator) -> None:
    attached = operator.write("a.txt", "content")
    operator.project("demo", [["id", "file"], ["1", ""], ["2", str(attached)]])
    assert operator.recipe("demo", extra=["--attachment-field", "file"]).exit_code == 0

    run = operator.run("demo")

    status = operator.data("run", "status", "demo", run.name)
    assert status["summary"]["job_counts"] == {"failed_request": 1, "completed": 1}
    assert len(fake_provider.CALLS) == 1
    failed = operator.data("run", "inspect", "demo", run.name, "--job", "0001")["inspection"]
    assert "nothing to send" in failed["last_error"]


def test_a_frozen_row_without_its_attachment_column_fails_unsent(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    """GenMaster 0.2.0 could freeze a run whose data had lost the column."""
    attached = operator.write("a.txt", "content")
    root = operator.project("demo", [["title", "file"], ["ROW-1", str(attached)]])
    assert operator.recipe("demo", "title", extra=["--attachment-field", "file"]).exit_code == 0
    _rename_source_column(root, "file", "renamed")
    with monkeypatch.context() as earlier:
        earlier.setattr(
            "genmaster.project.service._check_recipe_columns", lambda *args, **kwargs: None
        )
        run = operator.run("demo")

    assert fake_provider.CALLS == []
    failed = operator.data("run", "inspect", "demo", run.name, "--job", "0001")["inspection"]
    assert "'file'" in failed["last_error"]


def test_an_answer_named_like_an_exported_column_is_refused_before_a_preview(
    operator: Operator,
) -> None:
    rows = [["id", "title"], ["1", "ROW-1"]]
    schema = _object(title={"type": "string"}, ok={"type": "string"})
    operator.project("demo", rows)
    assert operator.recipe("demo", "title", schema=schema).exit_code == 0
    operator.ok("sample-set", "create", "demo", "pilot", "--rows", "1")
    one_shot = ["run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name", "x"]
    one_shot += operator.recipe_options("title", schema=schema)

    for command in (
        ["run", "start", "demo"],
        ["sample", "run", "demo", "--sample-set", "pilot", "--recipe", "summary"],
        one_shot,
    ):
        message = operator.data(*command, "--dry-run")["message"]
        assert "'title'" in message and "export" in message, command

    operator.ok("project", "update", "demo", "--source-column", "id")
    run = operator.run("demo")
    assert len(fake_provider.CALLS) == 1
    exported = operator.data("run", "export", "demo", run.name, "--format", "csv")
    header = Path(exported["export_path"]).read_text().splitlines()[0]
    assert header == "id,title,ok"


def test_a_response_text_column_in_the_data_is_refused_for_a_text_recipe(
    operator: Operator,
) -> None:
    operator.project("demo", [["title", "response_text"], ["ROW-1", "x"]])
    assert operator.recipe("demo", "title").exit_code == 0

    assert "'response_text'" in operator.data("run", "start", "demo", "--dry-run")["message"]


@pytest.fixture
def batch_run(operator: Operator) -> Iterator[Path]:
    """A run of project `demo` whose Gemini batch is with the (stand-in) provider."""
    fake_gemini.reset()
    fake_gemini.BATCH_STATES[:] = ["JOB_STATE_RUNNING"] * 50
    server = fake_gemini.serve(0)
    try:
        operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
        address = f"http://127.0.0.1:{server.server_address[1]}"
        gemini = ["--api-format", "gemini", "--base-url", address]
        assert operator.recipe("demo", "title", extra=gemini).exit_code == 0
        plan_id = operator.preview("run", "start", "demo", "--batch")
        applied = operator.data("run", "apply", "--id", plan_id, "--yes")
        assert applied["batch"]["state"] == "submitted"
        yield Path(applied["run_path"])
    finally:
        server.shutdown()
        server.server_close()
        fake_gemini.reset()


@pytest.mark.parametrize("command", ["reset", "remove"])
def test_deleting_a_project_is_refused_while_a_run_is_sending(
    operator: Operator, command: str
) -> None:
    fake_provider.SCRIPT["ROW-1"] = {"kind": "hang"}
    root = operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    arguments = ["--workspace", str(operator.workspace), "--no-input", "run", "start", "demo"]
    sending = subprocess.Popen(
        ["genmaster", *arguments, "--yes"],
        env={**os.environ, "TEST_KEY": "dummy"},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 20
        while not fake_provider.CALLS and time.monotonic() < deadline:
            time.sleep(0.05)
        [run] = [path for path in (root / "runs").iterdir() if path.is_dir()]

        refused = operator.data("project", command, "demo", "--force")

        assert run.name in refused["message"]
        assert f"genmaster run stop demo {run.name}" in refused["message"]
        assert (run / "run.json").is_file()
    finally:
        fake_provider.reset()
        sending.wait(timeout=30)
    operator.ok("project", command, "demo", "--force")
    assert not run.exists()


@pytest.mark.parametrize("command", ["reset", "remove"])
def test_deleting_a_project_is_refused_while_a_batch_may_be_live(
    operator: Operator, batch_run: Path, command: str
) -> None:
    refused = operator.data("project", command, "demo", "--force")

    assert refused["code"] == "active_or_uncertain_batch"
    assert f"genmaster run batch-collect demo {batch_run.name}" in refused["message"]
    assert (batch_run / "run.json").is_file()

    fake_gemini.BATCH_STATES[:] = ["JOB_STATE_FAILED"]
    fake_gemini.end_batches("JOB_STATE_FAILED")
    operator.ok("run", "batch-collect", "demo", batch_run.name)
    operator.ok("project", command, "demo", "--force")
    assert not batch_run.exists()


def test_a_batch_the_provider_no_longer_has_can_be_given_up(
    operator: Operator, batch_run: Path
) -> None:
    abandon = ["run", "resume", "demo", batch_run.name, "--abandon-batch", "--dry-run"]
    assert "abandon" in operator.data(*abandon)["message"]
    kept = fake_gemini.forget_batches()

    collected = operator.data("run", "batch-collect", "demo", batch_run.name)
    assert collected["reconciliation"]["manifest"]["state"] == "submitted"
    shown = operator.cli("run", "batch-collect", "demo", batch_run.name).output
    assert "--abandon-batch --dry-run" in shown

    plan = operator.records(*abandon)[0]["data"]
    assert "no longer" in plan["abandonment_attestation"]
    assert plan["target_job_ids"] == ["0001", "0002"]

    # The batch turning up again withdraws the permission before anything is sent.
    fake_gemini.restore_batches(kept)
    sent = len(fake_gemini.CALLS)
    refused = operator.data("run", "apply", "--id", plan["plan_id"], "--yes")
    assert "batch-collect" in refused["message"]
    assert all(call["method"] == "GET" for call in fake_gemini.CALLS[sent:])

    fake_gemini.forget_batches()
    operator.ok("run", "batch-collect", "demo", batch_run.name)
    applied = operator.data("run", "apply", "--id", operator.preview(*abandon[:-1]), "--yes")
    assert applied["job_counts"] == {"completed": 2}


def test_a_project_whose_batch_is_lost_can_be_deleted_without_paying(
    operator: Operator, batch_run: Path
) -> None:
    fake_gemini.forget_batches()
    operator.ok("run", "batch-collect", "demo", batch_run.name)

    operator.ok("project", "reset", "demo", "--force")

    assert not batch_run.exists()


def _runs(project_root: Path) -> list[str]:
    return sorted(path.name for path in (project_root / "runs").iterdir() if path.is_dir())


def test_two_runs_started_in_the_same_second_are_both_created(
    operator: Operator, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    monkeypatch.setattr("genmaster.app.runs.utc_timestamp", lambda: "20261223-120000")
    saved = [operator.preview("run", "start", "demo") for _ in range(2)]

    names = [
        operator.data("run", "apply", "--id", plan_id, "--yes")["run_name"] for plan_id in saved
    ]
    names.append(operator.data("run", "start", "demo", "--yes")["run_name"])

    first = "summary-production-20261223-120000"
    assert names == [first, f"{first}-2", f"{first}-3"]
    assert _runs(root) == names
    assert len(fake_provider.CALLS) == 3
    for plan_id, name in zip(saved, names, strict=False):
        assert operator.data("run", "apply", "--id", plan_id)["run_name"] == name
    operator.ok("run", "export", "demo", names[1])


def test_an_id_recorded_against_another_previews_run_is_not_reported_as_applied(
    operator: Operator,
) -> None:
    """GenMaster 0.2.0 wrote this record when two runs started in the same second."""
    operator.project("demo", [["title"], ["ROW-1"]])
    assert operator.recipe("demo", "title").exit_code == 0
    lost = operator.preview("run", "start", "demo")
    run = operator.run("demo")
    record = {"event": "applied", "id": lost, "at": "2026-12-23T12:00:00Z", "route": "yes",
              "runs": [str(run.resolve())]}
    with (operator.workspace / "plans" / f"{lost}.jsonl").open("a") as handle:
        handle.write(json.dumps(record) + "\n")

    for command in (["run", "apply", "--id", lost], ["run", "apply", "--id", lost, "--yes"]):
        refused = operator.data(*command)
        assert "never sent anything" in refused["message"]
        assert run.name in refused["message"]
    assert len(fake_provider.CALLS) == 1


def _rerun(operator: Operator, run: Path, job: str) -> None:
    command = ["run", "resume", "demo", run.name, "--job", job, "--rerun-resolved"]
    operator.ok("run", "apply", "--id", operator.preview(*command), "--yes")


def test_an_export_names_rows_that_carry_an_earlier_answer(
    operator: Operator, finished_run: Path
) -> None:
    clean = operator.data("run", "export", "demo", finished_run.name, "--format", "csv")
    assert clean["earlier_answer_job_ids"] == []
    fake_provider.SCRIPT["ROW-1"] = {"kind": "http_error", "status": 500}
    _rerun(operator, finished_run, "0001")

    exported = operator.data("run", "export", "demo", finished_run.name, "--format", "csv")
    assert exported["partial"] is False
    assert exported["earlier_answer_job_ids"] == ["0001"]
    assert len(Path(exported["export_path"]).read_text().splitlines()) == 3
    shown = operator.ok("run", "export", "demo", finished_run.name).output
    assert "Earlier answers" in shown and "0001" in shown

    status = operator.data("run", "status", "demo", finished_run.name)
    assert status["export_status"]["earlier_answer_job_ids"] == ["0001"]
    assert status["summary"]["job_counts"] == {"completed": 1, "failed_request": 1}
    assert status["summary"]["run_state"] == "complete"
    assert status["summary"]["next_action"] == "export"
    assert "Earlier answers" in operator.ok("run", "status", "demo", finished_run.name).output


def test_accepting_a_failed_answer_completes_the_run(operator: Operator) -> None:
    fake_provider.SCRIPT["ROW-1"] = {"kind": "ok", "text": "cut off", "finish_reason": "length"}
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo")
    before = operator.data("run", "status", "demo", run.name)["summary"]
    assert before["run_state"] == "needs_resolution"

    accepted = operator.data(
        "run", "accept", "demo", run.name, "0001", "attempt_001", "--reason", "Long enough"
    )

    assert accepted["run_state"] == "complete"
    status = operator.data("run", "status", "demo", run.name)
    assert status["summary"]["run_state"] == "complete"
    assert status["export_status"]["earlier_answer_job_ids"] == []
    resumed = operator.records("run", "resume", "demo", run.name, "--dry-run")
    assert resumed[0]["data"]["target_job_ids"] == []


def test_an_xlsx_export_counts_the_cells_it_had_to_change(operator: Operator) -> None:
    fake_provider.SCRIPT["ROW-1"] = {"kind": "ok", "text": "x" * 40_000}
    fake_provider.SCRIPT["ROW-2"] = {"kind": "ok", "text": "bell\x07 rings"}
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"], ["ROW-3"]])
    assert operator.recipe("demo", "title").exit_code == 0
    run = operator.run("demo")

    xlsx = operator.data("run", "export", "demo", run.name)
    assert (xlsx["shortened_cells"], xlsx["cleaned_cells"]) == (1, 1)
    shown = operator.ok("run", "export", "demo", run.name).output
    assert "1 cell cut to 32,767 characters" in shown
    assert "control characters removed from 1 cell" in shown
    assert "--format csv" in shown

    full = operator.data("run", "export", "demo", run.name, "--format", "csv")
    assert (full["shortened_cells"], full["cleaned_cells"]) == (0, 0)
    assert "x" * 40_000 in Path(full["export_path"]).read_text()
    assert "Excel" not in operator.ok("run", "export", "demo", run.name, "--format", "csv").output


def test_a_comparison_counts_the_cells_it_had_to_change(operator: Operator) -> None:
    fake_provider.SCRIPT["ROW-1"] = {"kind": "ok", "text": "x" * 40_000}
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    assert operator.recipe("demo", "title").exit_code == 0
    operator.ok("recipe", "duplicate", "demo", "summary", "second")
    operator.ok("sample-set", "create", "demo", "pilot", "--rows", "2")
    both = ["--recipe", "summary", "--recipe", "second"]

    sampled = operator.data("sample", "run", "demo", "--sample-set", "pilot", *both, "--yes")

    assert (sampled["shortened_cells"], sampled["cleaned_cells"]) == (2, 0)
    names = [run["run_name"] for run in sampled["runs"]]
    shown = operator.ok("sample", "compare", "demo", "--run", names[0], "--run", names[1]).output
    assert "2 cells cut to 32,767 characters" in shown
