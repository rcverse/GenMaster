"""Fresh CLI creation uses the settled layout and retired inputs refuse."""

from pathlib import Path

import pytest

from genmaster.io import atomic_write_json
from genmaster.project.models import RecipeInputConfig
from genmaster.runs.storage import RunStorage, read_run_record
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.cli.test_phase8_confirmation import prepared as prepared


def test_cli_creates_only_log_run_storage(prepared):
    workspace, _, _, _, calls = prepared
    saved = preview(workspace, ["run", "start", "demo", "--limit", "1"])
    result, records = invoke(workspace, "run", "apply", "--id", saved["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    root = Path(records[-1]["data"]["run_path"])
    assert (root / "run.json").is_file()
    assert (root / "jobs.jsonl").is_file()
    assert (root / "events.jsonl").is_file()
    assert (root / "frozen/summary/recipe.yaml").is_file()
    assert not (root / "input").exists()
    assert not (root / "jobs").exists()
    assert not (root / "exports").exists()
    assert not (root / "schema").exists()
    assert [job.status for job in RunStorage(root).snapshot().jobs] == ["completed", "pending"]
    assert len(calls) == 1


def test_unconverted_directory_run_is_refused(tmp_path: Path):
    root = tmp_path / "old"
    atomic_write_json(root / "run_manifest.json", {"run_name": "old"})
    with pytest.raises(ValueError, match="convert|directory"):
        read_run_record(root)


def test_singular_attachment_input_is_rejected_after_conversion_exists():
    with pytest.raises(ValueError, match="attachment_path_field"):
        RecipeInputConfig.model_validate({"attachment_path_field": "attachment"})
