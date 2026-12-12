"""Saved-preview/apply evidence through the real SDK on literal loopback."""

from pathlib import Path

import pytest
from typer.testing import CliRunner

from genmaster.cli.app import app
from genmaster.project.service import RecipeUpsertRequest
from tests._projects import create_project_with_recipe
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.e2e import fake_provider
from tests.runs.storage_support import snapshot


@pytest.fixture
def loopback(tmp_path, monkeypatch):
    fake_provider.reset()
    mode = {"reject": False, "retry": False, "hang": False}
    original = fake_provider.Handler

    class Handler(original):
        def do_POST(self):
            fake_provider.SCRIPT.clear()
            if mode["hang"]:
                fake_provider.SCRIPT["ROW-1"] = {"kind": "hang"}
            elif mode["reject"]:
                fake_provider.SCRIPT["ROW"] = {"kind": "http_error", "status": 400}
            elif mode["retry"] and not fake_provider.CALLS:
                fake_provider.SCRIPT["ROW"] = {
                    "kind": "http_error", "status": 429, "headers": {"Retry-After": "1"},
                }
            super().do_POST()

    monkeypatch.setattr(fake_provider, "Handler", Handler)
    server = fake_provider.serve(0)
    monkeypatch.setenv("GENMASTER_S0A_DUMMY", "dummy-loopback-only")
    source = tmp_path / "source.csv"
    source.write_text("text\nROW-1\nROW-2\n")
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Summarize.")
    workspace = tmp_path / "workspace"
    url = f"http://127.0.0.1:{server.server_port}/v1"
    create_project_with_recipe(
        project_root=workspace / "projects/demo", project_name="demo", source_csv=source,
        recipe=RecipeUpsertRequest(
            recipe_name="summary", prompt_mode="default", prompt_paths=[prompt],
            selected_fields=["text"], structured_output=False,
            api_format="openai-chat", model="stub", base_url=url,
            api_key_env="GENMASTER_S0A_DUMMY", concurrency=1,
        ),
    )
    yield workspace, source, prompt, url, mode
    server.shutdown()
    server.server_close()
    fake_provider.reset()


@pytest.mark.parametrize("route", ["start", "sample", "one-shot", "resume"])
def test_retry_saved_preview_apply_inspect_export_and_replay(loopback, route):
    workspace, source, prompt, url, mode = loopback
    args = ["run", "start", "demo", "--limit", "1"]
    if route == "one-shot":
        args = [
            "run", "one-shot", "--data", str(source), "--recipe-name", "summary",
            "--prompt-mode", "default", "--prompt-instructions", str(prompt),
            "--field", "text", "--no-structured-output", "--api-format", "openai-chat",
            "--model", "stub", "--base-url", url, "--api-key-env", "GENMASTER_S0A_DUMMY",
            "--concurrency", "1",
        ]
    elif route == "sample":
        result, _ = invoke(workspace, "sample-set", "create", "demo", "pilot", "--rows", "1")
        assert result.exit_code == 0, result.stdout
        args = ["sample", "run", "demo", "--sample-set", "pilot", "--recipe", "summary"]
    elif route == "resume":
        first = preview(workspace, args)
        result, records = invoke(workspace, "run", "apply", "--id", first["plan_id"], "--yes")
        assert result.exit_code == 0, result.stdout
        args = ["run", "resume", "demo", records[-1]["data"]["run_name"], "--scope", "pending"]
        fake_provider.CALLS.clear()
    mode["retry"] = True
    plan = preview(workspace, args)
    assert not fake_provider.CALLS
    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    data = records[-1]["data"]
    if route == "one-shot":
        data = data["run"]
    elif route == "sample":
        data = data["runs"][0]
    root = Path(data["run_path"])
    state = snapshot(root)
    retried = [e for e in state.attempts.values() if len(e.dispatches) == 2]
    assert len(retried) == 1
    assert retried[0].dispatches[1]["retry"]["status_code"] == 429
    assert all(j.available_versions == 1 for j in state.jobs if j.status == "completed")
    count = len(fake_provider.CALLS)
    assert count == (3 if route == "one-shot" else 2)
    project = root.parents[1].name
    inspected, _ = invoke(
        workspace, "run", "inspect", project, root.name, "--job", retried[0].job_id,
    )
    assert inspected.exit_code == 0, inspected.stdout
    if route != "sample":
        exported, _ = invoke(
            workspace, "run", "export", project, root.name, "--format", "csv", "--allow-partial",
        )
        assert exported.exit_code == 0, exported.stdout
    replay, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert len(fake_provider.CALLS) == count


def test_cli_failure_limit_discloses_trigger_and_partial_export_requires_consent(loopback):
    workspace, source, _, _, mode = loopback
    # Replace the project input before a preview; all 200 rows belong to this run.
    (workspace / "projects/demo/inputs/source.csv").write_text(
        "text\n" + "".join(f"ROW-{n}\n" for n in range(200))
    )
    mode["reject"] = True
    plan = preview(workspace, ["run", "start", "demo"])
    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    data = records[-1]["data"]
    assert data["execution_stop"]["kill_switch_fired"] is True
    assert data["execution_stop"]["consecutive_failures"] == 10
    assert data["execution_stop"]["latest_error"]
    assert data["job_counts"]["pending"] == 190
    assert len(fake_provider.CALLS) == 10
    resume = preview(workspace, ["run", "resume", "demo", data["run_name"]])
    assert resume["possibly_billed_count"] == 0
    assert resume["failure_reason_counts"] == {"rejected": 10}
    exported, _ = invoke(workspace, "run", "export", "demo", data["run_name"], "--format", "csv")
    assert exported.exit_code == 1
    assert "--allow-partial" in exported.stdout
    # Human result carries the same trigger and a concrete recovery remedy.
    human = CliRunner().invoke(app, [
        "--workspace", str(workspace), "run", "apply", "--id", plan["plan_id"],
    ])
    assert human.exit_code == 0, human.stdout
    assert "Kill switch fired" in human.stdout
    assert "Latest error" in human.stdout
    assert "preview a resume" in " ".join(human.stdout.split())


def test_read_timeout_resume_preview_discloses_risk_then_apply_recovers(loopback, monkeypatch):
    from genmaster.providers.openai_compatible import OpenAICompatibleConnector

    workspace, _, _, _, mode = loopback
    monkeypatch.setattr(OpenAICompatibleConnector, "SDK_TIMEOUT_SECONDS", 0.5)
    mode["hang"] = True
    plan = preview(workspace, ["run", "start", "demo"])
    try:
        result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
        assert result.exit_code == 0, result.stdout
        data = records[-1]["data"]
        assert data["job_counts"] == {"completed": 1, "failed_request": 1}
        assert len(fake_provider.CALLS) == 2  # SDK and app performed no automatic resend.
        resume = preview(workspace, ["run", "resume", "demo", data["run_name"]])
        assert resume["target_job_ids"] == ["0001"]
        assert resume["possibly_billed_count"] == 1
        assert resume["failure_reason_counts"] == {"timed_out": 1}
        root = Path(data["run_path"])
        evidence = snapshot(root).attempts[("0001", "attempt_001")]
        assert evidence.projected_report()["possibly_billed"] is True
        assert evidence.projected_report()["stage"] == "dispatch"
    finally:
        mode["hang"] = False
        fake_provider.reset()  # Release the server's already-received hung request.
    result, records = invoke(workspace, "run", "apply", "--id", resume["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    assert records[-1]["data"]["job_counts"] == {"completed": 2}
    assert len(fake_provider.CALLS) == 1
    recovered, _ = invoke(workspace, "run", "apply", "--id", resume["plan_id"])
    assert recovered.exit_code == 0, recovered.stdout
    assert len(fake_provider.CALLS) == 1
    exported, _ = invoke(workspace, "run", "export", "demo", data["run_name"], "--format", "csv")
    assert exported.exit_code == 0, exported.stdout
