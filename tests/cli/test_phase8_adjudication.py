"""External-review replay counterexamples through the real CLI."""

import shutil

import pytest

from genmaster.app import runs, samples
from tests.cli import test_phase8_confirmation
from tests.cli.test_phase8_confirmation import invoke, preview

prepared = test_phase8_confirmation.prepared


def files(root):
    return {str(path): path.read_bytes() for path in root.rglob("*") if path.is_file()}


@pytest.mark.parametrize("change", ["source", "recipe", "removed_recipe"])
def test_consumed_start_recovers_before_current_authoring_plan(prepared, monkeypatch, change):
    workspace, project, _, _, calls = prepared
    args = ["run", "start", "demo", "--recipe", "summary"]
    token = preview(workspace, args)["plan_id"]
    first, records = invoke(workspace, "run", "apply", "--id", token, "--yes")
    assert first.exit_code == 0, first.stdout
    name = records[-1]["data"]["run_name"]
    if change == "source":
        (project / "inputs/source.csv").write_text("title\nChanged\n")
    elif change == "recipe":
        next((project / "recipes/summary").rglob("*.txt")).write_text("Changed prompt.")
    else:
        shutil.rmtree(project / "recipes/summary")
    monkeypatch.setattr(
        runs, "_prepare_run_execution", lambda *a, **k: pytest.fail("provider setup")
    )
    before = files(workspace)
    dry, _ = invoke(workspace, "run", "apply", "--id", token, "--dry-run")
    assert dry.exit_code == 0, dry.stdout
    assert files(workspace) == before
    replay, records = invoke(workspace, "run", "apply", "--id", token, "--yes")
    assert replay.exit_code == 0, replay.stdout
    assert records[-1]["data"]["run_name"] == name
    assert records[-1]["data"]["request_reused"] is True
    assert records[-1]["data"]["processed_job_ids"] == []
    assert len(calls) == 2


@pytest.mark.parametrize("change", ["source", "prompt", "removed_input"])
def test_consumed_one_shot_recovers_before_input_validation(prepared, monkeypatch, change):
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
    token = preview(workspace, args)["plan_id"]
    first, records = invoke(workspace, "run", "apply", "--id", token, "--yes")
    assert first.exit_code == 0, first.stdout
    identity = records[-1]["data"]["project_name"]
    if change == "source":
        source.write_text("title\nChanged\n")
    elif change == "prompt":
        prompt.write_text("Changed.")
    else:
        source.unlink()
        prompt.unlink()
    monkeypatch.setattr(
        runs, "_prepare_run_execution", lambda *a, **k: pytest.fail("provider setup")
    )
    before = files(workspace)
    dry, _ = invoke(workspace, "run", "apply", "--id", token, "--dry-run")
    assert dry.exit_code == 0, dry.stdout
    assert files(workspace) == before
    replay, records = invoke(workspace, "run", "apply", "--id", token, "--yes")
    assert replay.exit_code == 0, replay.stdout
    assert records[-1]["data"]["project_name"] == identity
    assert records[-1]["data"]["run"]["request_reused"] is True
    assert len(calls) == 2


@pytest.mark.parametrize("change", ["recipe", "sample_set"])
def test_consumed_sample_recovers_recorded_members_before_selectors(prepared, monkeypatch, change):
    workspace, project, _, _, calls = prepared
    monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)
    result, _ = invoke(workspace, "sample-set", "create", "demo", "trial", "--rows", "1")
    assert result.exit_code == 0
    args = ["sample", "run", "demo", "--sample-set", "trial", "--recipe", "summary"]
    token = preview(workspace, args)["plan_id"]
    first, records = invoke(workspace, "run", "apply", "--id", token, "--yes")
    assert first.exit_code == 0, first.stdout
    names = [item["run_name"] for item in records[-1]["data"]["runs"]]
    if change == "recipe":
        shutil.rmtree(project / "recipes/summary")
    else:
        from genmaster.project.paths import ProjectPaths

        shutil.rmtree(ProjectPaths.for_root(project).sample_set_root("trial"))
    monkeypatch.setattr(
        samples, "_prepare_run_execution", lambda *a, **k: pytest.fail("provider setup")
    )
    before = files(workspace)
    dry, _ = invoke(workspace, "run", "apply", "--id", token, "--dry-run")
    assert dry.exit_code == 0, dry.stdout
    assert files(workspace) == before
    replay, records = invoke(workspace, "run", "apply", "--id", token, "--yes")
    assert replay.exit_code == 0, replay.stdout
    assert [item["run_name"] for item in records[-1]["data"]["runs"]] == names
    assert records[-1]["data"]["request_reused"] is True
    assert len(calls) == 1


def test_consumed_resume_recovers_before_mutable_label_resolution(prepared, monkeypatch):
    from genmaster.runs.service import RunCreateRequest, create_run

    workspace, project, _, _, calls = prepared
    first, records = invoke(workspace, "run", "start", "demo", "--limit", "1", "--yes")
    assert first.exit_code == 0
    name = records[-1]["data"]["run_name"]
    result, _ = invoke(workspace, "run", "label", "demo", name, "current")
    assert result.exit_code == 0
    args = ["run", "resume", "demo", "current"]
    token = preview(workspace, args)["plan_id"]
    applied, _ = invoke(workspace, "run", "apply", "--id", token, "--yes")
    assert applied.exit_code == 0
    second = create_run(
        RunCreateRequest(project, "summary", "production", "other", None, label="current")
    )
    assert second.name == "other"
    monkeypatch.setattr(
        runs, "_prepare_run_execution", lambda *a, **k: pytest.fail("provider setup")
    )
    before = files(workspace)
    dry, _ = invoke(workspace, "run", "apply", "--id", token, "--dry-run")
    assert dry.exit_code == 0, dry.stdout
    assert files(workspace) == before
    replay, records = invoke(workspace, "run", "apply", "--id", token, "--yes")
    assert replay.exit_code == 0, replay.stdout
    assert records[-1]["data"]["run_name"] == name
    assert records[-1]["data"]["request_reused"] is True
    assert len(calls) == 2
