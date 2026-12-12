"""Tail repair preserves real saved application and read-only consumption lookup."""

from pathlib import Path

from genmaster.runs.storage import RunStorage
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.cli.test_phase8_confirmation import prepared as prepared


def test_resume_preview_applies_after_locked_tail_repair(prepared):
    workspace, project, _, _, calls = prepared
    creation = preview(workspace, ["run", "start", "demo", "--limit", "1"])
    result, records = invoke(workspace, "run", "apply", "--id", creation["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    root = Path(records[-1]["data"]["run_path"])
    tail = b'{"event":"label_changed"'
    with (root / "events.jsonl").open("ab") as handle:
        handle.write(tail)
    before = (root / "events.jsonl").read_bytes()
    resume = preview(workspace, ["run", "resume", "demo", root.name])
    assert len(calls) == 1
    assert (root / "events.jsonl").read_bytes() == before
    applied, _ = invoke(workspace, "run", "apply", "--id", resume["plan_id"], "--yes")
    assert applied.exit_code == 0, applied.stdout
    assert len(calls) == 2
    assert RunStorage(root).snapshot().run.job_counts == {"completed": 2}
    assert next(root.glob("events.jsonl.torn-*")).read_bytes() == tail


def test_unrelated_torn_run_does_not_block_first_application(prepared):
    from genmaster.runs.service import RunCreateRequest, create_run

    workspace, project, _, _, calls = prepared
    unrelated = create_run(RunCreateRequest(project, "summary", "production", "other", None))
    tail = b'{"broken"'
    with (unrelated / "events.jsonl").open("ab") as handle:
        handle.write(tail)
    before = (unrelated / "events.jsonl").read_bytes()
    creation = preview(workspace, ["run", "start", "demo", "--limit", "1"])
    result, _ = invoke(workspace, "run", "apply", "--id", creation["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    assert len(calls) == 1
    assert (unrelated / "events.jsonl").read_bytes() == before
    assert not list(unrelated.glob("events.jsonl.torn-*"))
