"""A model on this computer needs no key, and never receives one that its recipe does not name."""

from __future__ import annotations

from collections.abc import Iterator

import pytest

from genmaster.errors import GenerationConfigError, MissingApiKeyError
from genmaster.project.models import RecipeGenerationConfig
from genmaster.providers.keys import needs_api_key
from genmaster.providers.preflight import ensure_generation_preflight
from genmaster.providers.registry import build_provider_connector, validate_configuration
from tests.e2e import fake_gemini, fake_provider, fake_responses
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
