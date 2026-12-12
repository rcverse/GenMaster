"""One-time storage conversion retains frozen truth and unused-plan consent."""

import json
from pathlib import Path

import pytest

from genmaster.runs.storage import RunStorage
from tests.cli.test_legacy_conversion import converter
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.legacy_runtime import invoke_legacy, preview_legacy
from tests.legacy_runtime import prepared as prepared


def _partial_run(prepared):
    workspace, _, _, _, _ = prepared
    plan = preview_legacy(prepared, ["run", "start", "demo", "--limit", "1"])
    result, records = invoke_legacy(prepared, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    return plan, Path(records[-1]["data"]["run_path"])


def test_storage_conversion_dry_run_originals_and_replay(prepared, monkeypatch):
    from genmaster.app import runs

    workspace, _, _, _, calls = prepared
    plan, root = _partial_run(prepared)
    lock_inode = (root / ".genmaster.lock").stat().st_ino
    original = {
        str(path.relative_to(root)): path.read_bytes() for path in root.rglob("*") if path.is_file()
    }
    before = {str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()}
    assert converter().convert(workspace, apply=False)
    assert before == {
        str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()
    }
    converter().convert(workspace, apply=True)
    assert (root / ".genmaster.lock").stat().st_ino == lock_inode
    store = RunStorage(root)
    assert store.run_file.is_file()
    assert [job.status for job in store.snapshot().jobs] == ["completed", "pending"]
    for name, content in original.items():
        assert (root / "legacy" / name).read_bytes() == content
    assert not (root / "input").exists()
    assert not (root / "jobs").exists()
    assert converter().convert(workspace, apply=True) == []
    monkeypatch.setattr(
        runs, "_prepare_run_execution", lambda *a, **k: pytest.fail("provider setup")
    )
    replay, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert records[-1]["data"]["request_reused"] is True
    assert len(calls) == 1


def test_unused_resume_rebind_keeps_forecast_but_refuses_removed_arguments(prepared):
    workspace, _, _, _, calls = prepared
    _, root = _partial_run(prepared)
    plan = preview_legacy(prepared, ["run", "resume", "demo", root.name])
    path = Path(plan["plan_path"])
    first = path.read_bytes().splitlines(keepends=True)[0]
    converter().convert(workspace, apply=True)
    assert path.read_bytes().splitlines(keepends=True)[0] == first
    records = [json.loads(line) for line in path.read_text().splitlines()]
    assert records[-1]["event"] == "storage_converted"
    assert records[-1]["prior_intent_fingerprint"] == records[0]["intent_fingerprint"]
    refused, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert refused.exit_code == 1
    assert len(calls) == 1
    approved, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert approved.exit_code == 1, approved.stdout
    assert "preview again" in approved.stdout
    assert "removed resume arguments" in approved.stdout
    assert len(calls) == 1
    assert RunStorage(root).snapshot().run.approval_history == []


def test_successful_conversion_remains_noop_after_stale_resume_refusal(prepared):
    workspace, _, _, _, calls = prepared
    _, root = _partial_run(prepared)
    preview_legacy(prepared, ["run", "resume", "demo", root.name])
    converter().convert(workspace, apply=True)
    refused, _ = invoke(workspace, "run", "resume", "demo", root.name, "--dry-run")
    assert refused.exit_code == 1, refused.stdout
    assert "create a new run" in refused.stdout
    before = {str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()}
    for apply in (False, True):
        assert converter().convert(workspace, apply=apply) == []
        assert before == {
            str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()
        }
    assert len(calls) == 1


def test_storage_conversion_refuses_unused_resume_drift_without_writes(prepared):
    workspace, _, _, _, _ = prepared
    _, root = _partial_run(prepared)
    preview_legacy(prepared, ["run", "resume", "demo", root.name])
    invoke_legacy(prepared, "run", "skip", "demo", root.name, "0002", "--reason", "resolved later")
    before = {str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()}
    with pytest.raises(ValueError, match="drift|changed"):
        converter().convert(workspace, apply=True)
    assert before == {
        str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()
    }


def test_storage_conversion_refuses_held_plan_lock_without_writes(prepared):
    from genmaster.app.plans import application_lock

    workspace, _, _, _, _ = prepared
    plan, _ = _partial_run(prepared)
    before = {str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()}
    with application_lock(workspace, plan["plan_id"]):
        for apply in (False, True):
            with pytest.raises(ValueError, match="lock"):
                converter().convert(workspace, apply=apply)
    assert before == {
        str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()
    }


def test_conversion_refuses_conflicting_frozen_selection_without_normalizing_it(prepared):
    workspace, _, _, _, _ = prepared
    _, root = _partial_run(prepared)
    manifest = root / "run_manifest.json"
    raw = json.loads(manifest.read_text())
    raw["selected_row_indices"] = list(reversed(raw["selected_row_indices"]))
    manifest.write_text(json.dumps(raw))
    before = {str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()}
    with pytest.raises(ValueError, match="selection"):
        converter().convert(workspace, apply=True)
    assert before == {
        str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()
    }


def test_authoring_only_conversion_keeps_the_current_singular_fallback(prepared):
    from genmaster.io import atomic_write_yaml, read_yaml_file

    workspace, project, _, _, calls = prepared
    (project / "inputs/source.csv").write_text("title,attachment\nAlpha,\nBeta,\n")
    config = project / "recipes/summary/recipe.yaml"
    raw = read_yaml_file(config)
    raw["input"].update(attachment_path_fields=[], attachment_path_field="attachment")
    atomic_write_yaml(config, raw)
    original = config.read_bytes()
    saved = preview_legacy(prepared, ["run", "start", "demo"])
    first = Path(saved["plan_path"]).read_bytes()
    converter().convert(workspace, apply=True)
    assert read_yaml_file(config)["input"]["attachment_path_fields"] == ["attachment"]
    assert "attachment_path_field" not in read_yaml_file(config)["input"]
    assert (workspace / "legacy-9.7" / config.relative_to(workspace)).read_bytes() == original
    assert Path(saved["plan_path"]).read_bytes() == first
    refused, _ = invoke(workspace, "run", "apply", "--id", saved["plan_id"])
    assert refused.exit_code == 1
    assert calls == []
    applied, _ = invoke(workspace, "run", "apply", "--id", saved["plan_id"], "--yes")
    assert applied.exit_code == 1, applied.stdout
    assert "changed" in applied.stdout.lower()
    assert calls == []
    current = preview(workspace, ["run", "start", "demo"])
    applied, _ = invoke(workspace, "run", "apply", "--id", current["plan_id"], "--yes")
    assert applied.exit_code == 0, applied.stdout
    assert len(calls) == 2


@pytest.mark.parametrize("conflict", ["legacy", "run.json"])
def test_interrupted_conversion_refuses_without_overwriting_evidence(prepared, conflict):
    workspace, _, _, _, _ = prepared
    _, root = _partial_run(prepared)
    if conflict == "legacy":
        (root / conflict).mkdir()
        (root / conflict / "operator-note").write_text("preserve partial backup")
    else:
        (root / conflict).write_text('{"storage_format": 1}\n')
    before = {str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()}
    for apply in (False, True):
        with pytest.raises(ValueError, match="Interrupted|conflicting"):
            converter().convert(workspace, apply=apply)
        assert before == {
            str(path): path.read_bytes() for path in workspace.rglob("*") if path.is_file()
        }
