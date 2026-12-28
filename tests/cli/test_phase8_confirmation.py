"""Preview approval crosses the real CLI with local connectors only."""

import json
import shlex
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from genmaster.app import runs
from genmaster.cli.app import app
from genmaster.project.service import RecipeUpsertRequest
from genmaster.providers.models import ProviderResponse
from tests._projects import create_project_with_recipe


@pytest.fixture
def prepared(tmp_path, monkeypatch):
    source = tmp_path / "source.csv"
    source.write_text("title\nAlpha\nBeta\n")
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Summarize.")
    workspace = tmp_path / "workspace"
    project = workspace / "projects/demo"
    create_project_with_recipe(
        project_root=project,
        project_name="demo",
        source_csv=source,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["title"],
            structured_output=False,
        ),
    )
    calls = []

    class Connector:
        api_format = "gemini"

        def generate(self, request):
            calls.append(request)
            return ProviderResponse(text="done")

    monkeypatch.setenv("GEMINI_API_KEY", "local-stub-only")
    monkeypatch.setattr(runs, "_prepare_run_execution", lambda *a, **k: lambda n: Connector())
    return workspace, project, source, prompt, calls


def invoke(workspace, *args):
    result = CliRunner().invoke(app, ["--workspace", str(workspace), "--output", "jsonl", *args])
    records = [json.loads(line) for line in result.stdout.splitlines() if line.startswith("{")]
    return result, records


def preview(workspace, args):
    result, records = invoke(workspace, *args, "--dry-run")
    assert result.exit_code == 0, result.stdout
    return records[0]["data"]


def test_preview_saves_only_plans_and_execution_line_replays_without_spend(prepared):
    workspace, project, _, _, calls = prepared
    before = {
        str(p.relative_to(workspace)): p.read_bytes() for p in workspace.rglob("*") if p.is_file()
    }
    args = ["run", "start", "demo", "--recipe", "summary", "--limit", "1"]
    plan = preview(workspace, args)
    again = preview(workspace, args)
    assert plan["plan_id"] != again["plan_id"]
    assert before == {
        str(p.relative_to(workspace)): p.read_bytes()
        for p in workspace.rglob("*")
        if p.is_file() and "plans" not in p.parts
    }
    assert len(list((workspace / "plans").glob("*.jsonl"))) == 2
    line = shlex.split(plan["execution_line"])
    assert "--id" in line
    executed = CliRunner().invoke(app, line[1:] + ["--yes"])
    assert executed.exit_code == 0, executed.stdout
    token = plan["plan_id"]
    first, records = invoke(workspace, "run", "apply", "--id", token, "--yes")
    assert first.exit_code == 0, first.stdout
    assert records[-1]["data"]["request_reused"] is True
    assert len(calls) == 1
    from tests.cli._run_storage import snapshot

    run_file = next((project / "runs").glob("*/run.json"))
    manifest = snapshot(run_file.parent).run
    assert manifest.approval is not None
    assert manifest.approval["route"] == "plan"
    status, records = invoke(workspace, "run", "status", "demo", manifest.run_name)
    assert status.exit_code == 0
    assert records[-1]["data"]["summary"]["approval"]["plan_id"] == token


@pytest.mark.parametrize("change", ["source", "prompt", "limit"])
def test_changed_preview_intent_refuses_before_spend(prepared, change):
    workspace, project, _, _, calls = prepared
    args = ["run", "start", "demo", "--recipe", "summary"]
    plan = preview(workspace, args)
    if change == "source":
        (project / "inputs/source.csv").write_text("title\nChanged\n")
    elif change == "prompt":
        next((project / "recipes/summary").rglob("*.txt")).write_text("Changed.")
    else:
        path = Path(plan["plan_path"])
        saved = json.loads(path.read_text())
        saved["arguments"]["limit"] = 1
        path.write_text(json.dumps(saved) + "\n")
    result, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 1
    assert "changed" in result.stdout.lower()
    assert calls == []


def test_confirmed_replay_never_replaces_deleted_run(prepared):
    workspace, project, _, _, calls = prepared
    args = ["run", "start", "demo"]
    plan = preview(workspace, args)
    first, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert first.exit_code == 0, first.stdout
    shutil.rmtree(records[-1]["data"]["run_path"])
    second, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert second.exit_code == 1
    assert "missing" in second.stdout.lower()
    assert len(calls) == 2
    assert list((project / "runs").iterdir()) == []


def test_confirmed_resume_replay_does_not_reselect_completed_targets(prepared):
    workspace, _, _, _, calls = prepared
    first, records = invoke(workspace, "run", "start", "demo", "--limit", "1", "--yes")
    assert first.exit_code == 0
    name = records[-1]["data"]["run_name"]
    args = ["run", "resume", "demo", name]
    plan = preview(workspace, args)
    token = plan["plan_id"]
    first, _ = invoke(workspace, "run", "apply", "--id", token, "--yes")
    assert first.exit_code == 0, first.stdout
    second, records = invoke(workspace, "run", "apply", "--id", token, "--yes")
    assert second.exit_code == 0, second.stdout
    assert records[-1]["data"]["request_reused"] is True
    assert records[-1]["data"]["processed_job_ids"] == []
    assert len(calls) == 2


def test_sample_confirmation_reuses_whole_comparison(prepared, monkeypatch):
    from genmaster.app import samples
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file

    workspace, project, _, _, calls = prepared
    shutil.copytree(project / "recipes/summary", project / "recipes/other")
    config_path = project / "recipes/other/recipe.yaml"
    config = read_yaml_file(config_path)
    config["recipe"]["name"] = "other"
    atomic_write_yaml(config_path, config)
    monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)
    created, _ = invoke(workspace, "sample-set", "create", "demo", "trial", "--rows", "1")
    assert created.exit_code == 0, created.stdout
    args = [
        "sample",
        "run",
        "demo",
        "--sample-set",
        "trial",
        "--recipe",
        "summary",
        "--recipe",
        "other",
    ]
    plan = preview(workspace, args)
    first, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert first.exit_code == 0, first.stdout
    comparison = records[-1]["data"]["comparison_path"]
    second, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert second.exit_code == 0, second.stdout
    assert records[-1]["data"]["request_reused"] is True
    assert records[-1]["data"]["comparison_path"] == comparison
    assert len(calls) == 2


def test_resume_preview_detects_new_attempt_on_same_resolved_job(prepared):
    workspace, _, _, _, calls = prepared
    first, records = invoke(workspace, "run", "start", "demo", "--yes")
    name = records[-1]["data"]["run_name"]
    args = [
        "run",
        "resume",
        "demo",
        name,
        "--job",
        "0001",
        "--rerun-resolved",
    ]
    old = preview(workspace, args)
    intermediate, _ = invoke(workspace, *args, "--yes")
    assert intermediate.exit_code == 0, intermediate.stdout
    before = len(calls)
    stale, _ = invoke(workspace, "run", "apply", "--id", old["plan_id"], "--yes")
    assert stale.exit_code == 1
    assert "changed" in stale.stdout.lower()
    assert len(calls) == before


def test_one_shot_confirmation_freezes_identity_and_replays_without_key(prepared):
    workspace, _, source, prompt, calls = prepared
    args = [
        "run",
        "one-shot",
        "--data",
        str(source),
        "--recipe-name",
        "summary",
        "--prompt-mode",
        "default",
        "--prompt-instructions",
        str(prompt),
        "--field",
        "title",
        "--api-key-env",
        "GEMINI_API_KEY",
    ]
    plan = preview(workspace, args)
    first, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert first.exit_code == 0, first.stdout
    name = records[-1]["data"]["project_name"]
    second, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert second.exit_code == 0, second.stdout
    assert records[-1]["data"]["project_name"] == name
    assert records[-1]["data"]["run"]["request_reused"] is True
    assert len(calls) == 2


def test_sample_interruption_replay_does_not_buy_unfinished_members(prepared, monkeypatch):
    from genmaster.app import samples
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file

    workspace, project, _, _, calls = prepared
    shutil.copytree(project / "recipes/summary", project / "recipes/other")
    config_path = project / "recipes/other/recipe.yaml"
    config = read_yaml_file(config_path)
    config["recipe"]["name"] = "other"
    atomic_write_yaml(config_path, config)
    monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)
    created, _ = invoke(workspace, "sample-set", "create", "demo", "trial", "--rows", "1")
    assert created.exit_code == 0
    args = [
        "sample",
        "run",
        "demo",
        "--sample-set",
        "trial",
        "--recipe",
        "summary",
        "--recipe",
        "other",
    ]
    plan = preview(workspace, args)
    original = samples.execute_run
    executions = []

    def interrupt(root, connector, **kwargs):
        executions.append(root)
        if len(executions) == 2:
            raise KeyboardInterrupt
        return original(root, connector, **kwargs)

    monkeypatch.setattr(samples, "execute_run", interrupt)
    first, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert first.exit_code != 0
    assert len(calls) == 1
    second, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert second.exit_code == 0, second.stdout
    assert records[-1]["data"]["request_reused"] is True
    assert len(records[-1]["data"]["runs"]) == 2
    assert len(calls) == 1


def test_concurrent_confirmed_creation_dispatches_one_identity(prepared):
    from concurrent.futures import ThreadPoolExecutor

    workspace, project, _, _, calls = prepared
    args = ["run", "start", "demo"]
    previewed = preview(workspace, args)
    from genmaster.app import plans as saved_plans

    plans = [saved_plans.load_application(workspace, previewed["plan_id"])[0] for _ in range(2)]
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(runs.execute_run_start, plans))
    assert results[0].run_path == results[1].run_path
    assert sorted(result.request_reused for result in results) == [False, True]
    assert len(calls) == 2


def test_human_preview_ends_with_approval_and_exact_line(prepared):
    workspace, _, _, _, _ = prepared
    result = CliRunner().invoke(
        app, ["--workspace", str(workspace), "run", "start", "demo", "--dry-run"]
    )
    assert result.exit_code == 0
    *_, heading, approval, line = result.stdout.splitlines()
    assert heading == "→ Send exactly this"
    assert approval == "  Spending requires the user's approval of this plan."
    assert "run apply --id" in line


def test_consumed_resume_dry_run_does_not_write_lock_or_history(prepared):
    workspace, project, _, _, _ = prepared
    result, records = invoke(workspace, "run", "start", "demo", "--limit", "1", "--yes")
    assert result.exit_code == 0
    name = records[-1]["data"]["run_name"]
    args = ["run", "resume", "demo", name]
    plan = preview(workspace, args)
    applied, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert applied.exit_code == 0
    before = {str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()}
    dry, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--dry-run")
    assert dry.exit_code == 0, dry.stdout
    assert before == {
        str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()
    }


def test_resume_manifest_trace_recovers_replay_if_receipt_is_lost(prepared, monkeypatch):
    workspace, _, _, _, calls = prepared
    started, records = invoke(workspace, "run", "start", "demo", "--limit", "1", "--yes")
    assert started.exit_code == 0
    name = records[-1]["data"]["run_name"]
    args = ["run", "resume", "demo", name]
    plan = preview(workspace, args)
    original = runs._execute_resume_jobs

    def interrupt(*args, **kwargs):
        raise KeyboardInterrupt

    monkeypatch.setattr(runs, "_execute_resume_jobs", interrupt)
    first, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert first.exit_code != 0
    monkeypatch.setattr(runs, "_execute_resume_jobs", original)
    Path(plan["plan_path"]).write_text(Path(plan["plan_path"]).read_text().splitlines()[0] + "\n")
    second, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert second.exit_code == 0, second.stdout
    assert records[-1]["data"]["request_reused"] is True
    assert len(calls) == 1


@pytest.mark.parametrize("batch", [False, True])
def test_start_without_a_key_refuses_before_using_the_preview(prepared, monkeypatch, batch):
    from genmaster.app import plans

    workspace, project, _, _, calls = prepared
    plan = preview(workspace, ["run", "start", "demo", *(["--batch"] if batch else [])])
    monkeypatch.delenv("GEMINI_API_KEY")

    refused, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")

    assert refused.exit_code == 1, refused.stdout
    assert records[-1]["data"]["code"] == "missing_key"
    assert not plans.load_application(workspace, plan["plan_id"])[1]
    assert not (project / "runs").exists() or list((project / "runs").iterdir()) == []
    assert calls == []
    if batch:
        return  # Applying with a key would reach the provider batch client.
    monkeypatch.setenv("GEMINI_API_KEY", "local-stub-only")
    applied, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert applied.exit_code == 0, applied.stdout
    assert records[-1]["data"]["request_reused"] is False
    assert len(calls) == 2


def test_resume_without_a_key_refuses_before_using_the_preview(prepared, monkeypatch):
    from genmaster.app import plans

    workspace, _, _, _, calls = prepared
    first, records = invoke(workspace, "run", "start", "demo", "--limit", "1", "--yes")
    assert first.exit_code == 0, first.stdout
    plan = preview(workspace, ["run", "resume", "demo", records[-1]["data"]["run_name"]])
    monkeypatch.delenv("GEMINI_API_KEY")

    refused, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")

    assert refused.exit_code == 1, refused.stdout
    assert records[-1]["data"]["code"] == "missing_key"
    assert not plans.load_application(workspace, plan["plan_id"])[1]
    assert len(calls) == 1
    monkeypatch.setenv("GEMINI_API_KEY", "local-stub-only")
    applied, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert applied.exit_code == 0, applied.stdout
    assert records[-1]["data"]["processed_job_ids"]
    assert len(calls) == 2


def test_human_preview_warns_before_the_approval_line_when_a_key_is_missing(
    prepared, monkeypatch
):
    workspace, _, _, _, _ = prepared
    monkeypatch.delenv("GEMINI_API_KEY")
    result = CliRunner().invoke(
        app, ["--workspace", str(workspace), "run", "start", "demo", "--dry-run"]
    )
    assert result.exit_code == 0, result.stdout
    text = " ".join(result.stdout.split())
    warning = text.index("No key found for GEMINI_API_KEY")
    assert warning < text.index("Spending requires the user's approval")
    assert "project configure demo --section api-key" in text
