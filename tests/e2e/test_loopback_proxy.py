"""A loopback endpoint is reached directly, whatever proxy the environment configures."""

import socket

import pytest

from genmaster.project.service import RecipeUpsertRequest
from tests._projects import create_project_with_recipe
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.e2e import fake_gemini, fake_provider, fake_responses

# api_format -> (stub, base URL path)
STUBS = {
    "gemini": (fake_gemini, ""),
    "openai-chat": (fake_provider, "/v1"),
    "openai-responses": (fake_responses, "/v1"),
}


def _refusing_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


@pytest.mark.parametrize("api_format", sorted(STUBS))
def test_loopback_requests_bypass_configured_proxies(tmp_path, monkeypatch, api_format):
    stub, path = STUBS[api_format]
    stub.reset()
    server = stub.serve(0)
    dead_proxy = f"http://127.0.0.1:{_refusing_port()}"
    for name in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy",
                 "all_proxy"):
        monkeypatch.setenv(name, dead_proxy)
    for name in ("NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("GENMASTER_PROXY_DUMMY", "dummy-loopback-only")
    source = tmp_path / "source.csv"
    source.write_text("text\nROW-1\n")
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Summarize.")
    workspace = tmp_path / "workspace"
    create_project_with_recipe(
        project_root=workspace / "projects/demo", project_name="demo", source_csv=source,
        recipe=RecipeUpsertRequest(
            recipe_name="summary", prompt_mode="default", prompt_paths=[prompt],
            selected_fields=["text"], structured_output=False, api_format=api_format,
            model="stub", base_url=f"http://127.0.0.1:{server.server_port}{path}",
            api_key_env="GENMASTER_PROXY_DUMMY", concurrency=1, retry_count=0,
        ),
    )
    try:
        plan = preview(workspace, ["run", "start", "demo", "--recipe", "summary"])
        result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
        assert result.exit_code == 0, result.stdout
        assert records[-1]["data"]["job_counts"] == {"completed": 1}
        assert len(stub.CALLS) == 1
    finally:
        server.shutdown()
        server.server_close()
        stub.reset()
