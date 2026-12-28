"""A model on this computer needs no key, and never receives one that its recipe does not name."""

from __future__ import annotations

from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler
from pathlib import Path
from threading import Thread

import httpx2
import pytest

from genmaster.errors import GenerationConfigError, MissingApiKeyError, OtherAddressError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.contract import stay_at
from genmaster.providers.gemini import DEFAULT_BASE_URL as GEMINI_ADDRESS
from genmaster.providers.gemini import GOOGLE_HOSTS
from genmaster.providers.keys import needs_api_key
from genmaster.providers.preflight import ensure_generation_preflight
from genmaster.providers.registry import build_provider_connector, validate_configuration
from tests.e2e import fake_gemini, fake_provider, fake_responses
from tests.e2e.fake_provider import LoopbackHTTPServer
from tests.e2e.operator_cli import Operator

STUBS = {
    "gemini": (fake_gemini, ""),
    "openai-chat": (fake_provider, "/v1"),
    "openai-responses": (fake_responses, "/v1"),
}
# What a shell may hold for other services. The provider libraries read each of these.
SHELL_KEYS: dict[str, str | None] = {
    name: f"decoy-{name.lower()}"
    for name in ("OPENAI_API_KEY", "OPENAI_ADMIN_KEY", "GEMINI_API_KEY", "GOOGLE_API_KEY")
}


@pytest.fixture(params=sorted(STUBS))
def local(request: pytest.FixtureRequest) -> Iterator[tuple[str, str, list[dict[str, str]]]]:
    """An API format, a local address that speaks it, and the headers that address received."""
    stub, path = STUBS[request.param]
    stub.reset()
    server = stub.serve(0)
    try:
        yield request.param, f"http://127.0.0.1:{server.server_port}{path}", stub.HEADERS
    finally:
        server.shutdown()
        server.server_close()
        stub.reset()


def _recipe(operator: Operator, api_format: str, address: str, *key: str) -> list[object]:
    prompt = operator.write("prompt.txt", "Summarise the row.")
    return ["--prompt-mode", "default", "--prompt-instructions", prompt, "--field", "title",
            "--no-structured-output", "--api-format", api_format, "--model", "stub",
            "--base-url", address, "--retry-count", "0", *key]


def test_a_local_address_is_sent_no_key_that_the_recipe_does_not_name(
    operator: Operator, local: tuple[str, str, list[dict[str, str]]]
) -> None:
    api_format, address, headers = local
    operator.project("demo", [["title"], ["ROW-1"], ["ROW-2"]])
    operator.ok("recipe", "create", "demo", "summary", *_recipe(operator, api_format, address))

    start = operator.records("run", "start", "demo", "--limit", "1", "--dry-run", env=SHELL_KEYS)
    plan = next(item["data"] for item in start if item["event"] == "plan")
    assert plan["recipes"][0]["credential_configured"] is True
    assert plan["recipes"][0]["credential_source"] == "not_needed"
    applied = operator.data("run", "apply", "--id", plan["plan_id"], "--yes", env=SHELL_KEYS)
    assert applied["job_counts"] == {"completed": 1, "pending": 1}, applied

    resume = operator.records(
        "run", "resume", "demo", applied["run_name"], "--dry-run", env=SHELL_KEYS)
    plan = next(item["data"] for item in resume if item["event"] == "plan")
    assert plan["credential_source"] == {"summary": "not_needed"}
    resumed = operator.data("run", "apply", "--id", plan["plan_id"], "--yes", env=SHELL_KEYS)
    assert resumed["job_counts"] == {"completed": 2}, resumed

    one_shot = operator.records(
        "run", "one-shot", "--data", operator.root / "demo.csv", "--recipe-name", "solo",
        *_recipe(operator, api_format, address), "--yes", env=SHELL_KEYS)
    assert one_shot[-1]["data"]["run"]["job_counts"] == {"completed": 2}, one_shot[-1]

    assert len(headers) == 4
    assert not [value for sent in headers for value in sent.values() if "decoy-" in value]


def test_the_key_header_is_left_out_when_no_key_is_named(
    operator: Operator, local: tuple[str, str, list[dict[str, str]]]
) -> None:
    api_format, address, headers = local
    operator.project("demo", [["title"], ["ROW-1"]])
    operator.ok("recipe", "create", "demo", "summary", *_recipe(operator, api_format, address))

    operator.ok("run", "start", "demo", "--yes")

    [sent] = headers
    assert not {"authorization", "x-goog-api-key"} & {name.lower() for name in sent}


def test_a_key_that_a_local_recipe_names_is_still_sent(
    operator: Operator, local: tuple[str, str, list[dict[str, str]]]
) -> None:
    api_format, address, headers = local
    operator.project("demo", [["title"], ["ROW-1"]])
    operator.ok("recipe", "create", "demo", "summary",
                *_recipe(operator, api_format, address, "--api-key-env", "LOCAL_KEY"))
    env: dict[str, str | None] = {"LOCAL_KEY": "named-and-set"}

    start = operator.records("run", "start", "demo", "--dry-run", env=env)
    plan = next(item["data"] for item in start if item["event"] == "plan")
    assert plan["recipes"][0]["credential_source"] == "environment"
    operator.data("run", "apply", "--id", plan["plan_id"], "--yes", env=env)

    assert any("named-and-set" in value for value in headers[0].values())


def test_the_preview_names_the_address_and_says_no_key_is_needed(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    operator.ok("recipe", "create", "demo", "summary",
                *_recipe(operator, "openai-chat", operator.base_url))

    shown = " ".join(operator.ok("run", "start", "demo", "--dry-run").output.split())

    assert "Key none needed for an address on this computer" in shown
    assert operator.base_url in shown
    assert "No key found" not in shown


@pytest.mark.parametrize(
    ("address", "needed"),
    [
        (None, True),
        ("https://api.example.com/v1", True),
        ("https://localhost.example.com/v1", True),
        ("https://127.0.0.1.example.com/v1", True),
        ("https://192.168.1.20/v1", True),
        ("https://0.0.0.0/v1", True),
        ("http://localhost:11434/v1", False),
        ("http://LOCALHOST:11434/v1", False),
        ("http://127.0.0.1:11434/v1", False),
        ("http://[::1]:11434/v1", False),
    ],
)
def test_only_an_address_on_this_computer_does_without_a_key(
    address: str | None, needed: bool, monkeypatch: pytest.MonkeyPatch
) -> None:
    for name, value in SHELL_KEYS.items():
        monkeypatch.setenv(name, str(value))
    generation = RecipeGenerationConfig(api_format="openai-chat", model="m", base_url=address)
    assert needs_api_key(generation) is needed

    def save() -> None:
        validate_configuration(
            generation, structured_output=False, schema_mode="schema-in-request")

    def check() -> None:
        ensure_generation_preflight(generation=generation, env_path=None, operation="start a run")

    def connect() -> None:
        build_provider_connector(generation, env_path=None)

    for step in (save, check, connect):
        if needed:
            with pytest.raises(GenerationConfigError, match="api_key_env"):
                step()
        else:
            step()

    # A named key is looked for everywhere, so a forgotten one is noticed before anything is sent.
    generation.api_key_env = "NOT_SET_ANYWHERE"
    for step in (check, connect):
        with pytest.raises(MissingApiKeyError):
            step()


def test_moving_a_keyless_recipe_to_another_computer_needs_a_key(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    operator.ok("recipe", "create", "demo", "summary",
                *_recipe(operator, "openai-chat", operator.base_url))

    moved = operator.cli("recipe", "update", "demo", "summary",
                         "--base-url", "https://api.example.com/v1")

    assert moved.exit_code == 1
    assert "api_key_env is required" in moved.output


def test_the_missing_key_message_reads_as_sentences(operator: Operator) -> None:
    operator.project("demo", [["title"], ["ROW-1"]])
    operator.ok("recipe", "create", "demo", "summary",
                *_recipe(operator, "openai-chat", "https://api.example.com/v1",
                         "--api-key-env", "EXAMPLE_KEY"))

    [error] = [item for item in operator.records("run", "start", "demo", "--yes")
               if item["event"] == "error"]

    env_file = operator.workspace / "projects/demo/.env"
    assert error["data"]["message"] == (
        "Cannot start a run: no key was found. The recipe reads its key from EXAMPLE_KEY. "
        f"Set EXAMPLE_KEY in your shell, or store the key in the project's file {env_file}."
    )


class _Elsewhere(BaseHTTPRequestHandler):
    """Another address, which counts what reaches it."""

    reached: list[dict[str, str]] = []

    def do_POST(self) -> None:  # noqa: N802 - stdlib naming
        self.reached.append(dict(self.headers))
        self.send_response(500)
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_GET = do_POST  # noqa: N815 - a 302 turns a POST into a GET, and Gemini's key stays on it

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002 - stdlib signature
        pass


@pytest.fixture
def elsewhere() -> Iterator[str]:
    _Elsewhere.reached.clear()
    server = LoopbackHTTPServer(("127.0.0.1", 0), _Elsewhere)
    Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


@pytest.mark.parametrize("status", [302, 307])
@pytest.mark.parametrize("api_format", sorted(STUBS))
def test_a_redirect_takes_neither_the_row_nor_the_key_to_another_address(
    operator: Operator, elsewhere: str, api_format: str, status: int
) -> None:
    class Redirects(_Elsewhere):
        def do_POST(self) -> None:  # noqa: N802 - stdlib naming
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            self.send_response(status)
            self.send_header("Location", f"{elsewhere}/taken")
            self.send_header("Content-Length", "0")
            self.end_headers()

    server = LoopbackHTTPServer(("127.0.0.1", 0), Redirects)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        operator.project("demo", [["title"], ["ROW-1"]])
        address = f"http://127.0.0.1:{server.server_port}/v1"
        operator.ok("recipe", "create", "demo", "summary",
                    *_recipe(operator, api_format, address, "--api-key-env", "TEST_KEY"))
        applied = operator.data("run", "start", "demo", "--yes")
        assert applied["job_counts"] == {"failed_request": 1}, applied
        run = Path(applied["run_path"]).name
        shown = " ".join(operator.ok("run", "inspect", "demo", run, "--job", "0001").output.split())
    finally:
        server.shutdown()
        server.server_close()

    assert _Elsewhere.reached == []
    assert f"The service at {address.removesuffix('/v1')} tried to pass this request on to " \
        f"{elsewhere}. GenMaster sends only to the address in the recipe" in shown
    assert "dummy" not in shown


def test_a_redirect_within_the_address_is_followed(operator: Operator) -> None:
    class Moved(fake_provider.Handler):
        def do_POST(self) -> None:  # noqa: N802 - stdlib naming
            if self.path.startswith("/v2"):
                return super().do_POST()
            self.rfile.read(int(self.headers.get("Content-Length", 0)))
            self.send_response(307)
            self.send_header("Location", "/v2/chat/completions")
            self.send_header("Content-Length", "0")
            self.end_headers()

    server = LoopbackHTTPServer(("127.0.0.1", 0), Moved)
    Thread(target=server.serve_forever, daemon=True).start()
    try:
        operator.project("demo", [["title"], ["ROW-1"]])
        address = f"http://127.0.0.1:{server.server_port}/v1"
        operator.ok("recipe", "create", "demo", "summary",
                    *_recipe(operator, "openai-chat", address, "--api-key-env", "TEST_KEY"))
        applied = operator.data("run", "start", "demo", "--yes")
    finally:
        server.shutdown()
        server.server_close()

    assert applied["job_counts"] == {"completed": 1}, applied


def test_waiting_for_a_batch_stops_when_the_service_sends_it_elsewhere(
    operator: Operator, batch_run: Path, elsewhere: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    def moved(self: fake_gemini.Handler) -> None:
        self.send_response(302)
        self.send_header("Location", f"{elsewhere}/taken")
        self.send_header("Content-Length", "0")
        self.end_headers()

    monkeypatch.setattr(fake_gemini.Handler, "do_GET", moved)
    result = operator.cli("run", "batch-collect", "demo", batch_run.name, "--wait",
                          "--timeout-minutes", "0.05")

    assert result.exit_code == 1
    assert _Elsewhere.reached == []
    shown = " ".join(result.output.split())
    assert f"tried to pass this request on to {elsewhere}" in shown
    assert "Wait timed out" not in shown


def test_a_file_is_not_uploaded_to_another_address(
    operator: Operator, elsewhere: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    fake_gemini.reset()
    server = fake_gemini.serve(0)
    monkeypatch.setattr(fake_gemini, "UPLOAD_ADDRESS", elsewhere)
    try:
        operator.project(
            "demo", [["title", "file"], ["ROW-1", str(operator.write("scan.txt", "scan"))]])
        address = f"http://127.0.0.1:{server.server_port}"
        operator.ok("recipe", "create", "demo", "summary",
                    *_recipe(operator, "gemini", address), "--attachment-field", "file")
        applied = operator.data("run", "start", "demo", "--yes")
        run = Path(applied["run_path"]).name
        shown = " ".join(operator.ok("run", "inspect", "demo", run, "--job", "0001").output.split())
    finally:
        server.shutdown()
        server.server_close()
        fake_gemini.reset()

    assert applied["job_counts"] == {"failed_request": 1}, applied
    assert _Elsewhere.reached == []
    assert f"{address} tried to pass this request on to {elsewhere}" in shown


@pytest.mark.parametrize(
    ("home", "target", "allowed"),
    [
        ("https://api.example.com/v1", "https://api.example.com/v2/x", True),
        ("https://api.example.com/v1", "https://api.example.com:443/x", True),
        ("https://api.example.com/v1", "http://api.example.com/x", False),
        ("https://api.example.com/v1", "https://api.example.com:8443/x", False),
        ("https://api.example.com/v1", "https://api.example.com.evil.test/x", False),
        # Google may serve its own API from more than one of its hosts.
        (None, "https://storage.googleapis.com/x", True),
        (None, "https://googleapis.com.evil.test/x", False),
        (None, "https://storage.googleapis.com:8443/x", False),
        # The client writes such a name in ASCII.
        ("https://bücher.example/v1", "https://xn--bcher-kva.example/x", True),
        ("https://API.example.com/v1", "https://api.example.com/x", True),
        (None, "http://generativelanguage.googleapis.com/x", False),
    ],
)
def test_requests_stay_at_the_address_of_the_recipe(
    home: str | None, target: str, allowed: bool
) -> None:
    hook = stay_at(home) if home else stay_at(GEMINI_ADDRESS, family=GOOGLE_HOSTS)
    request = httpx2.Request("POST", target)
    if allowed:
        hook(request)
    else:
        with pytest.raises(OtherAddressError):
            hook(request)
