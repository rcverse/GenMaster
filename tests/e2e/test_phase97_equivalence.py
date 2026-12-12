"""Compare actual baseline CLI records and exported values across conversion."""

from pathlib import Path
from shutil import copytree

import pytest
from openpyxl import load_workbook

from tests.cli.test_legacy_conversion import converter
from tests.cli.test_phase8_confirmation import invoke
from tests.legacy_runtime import invoke_legacy, preview_legacy
from tests.legacy_runtime import prepared as prepared


def _cells(path):
    workbook = load_workbook(path)
    return {
        sheet.title: {
            "rows": list(sheet.values),
            "freeze_panes": sheet.freeze_panes,
            "auto_filter": sheet.auto_filter.ref,
        }
        for sheet in workbook
    }


@pytest.mark.parametrize("decision", ["pending", "skip", "accept"])
def test_conversion_matches_status_inspection_and_exports(prepared, decision):
    workspace, _, _, _, calls = prepared
    plan = preview_legacy(prepared, ["run", "start", "demo", "--limit", "1"])
    first, records = invoke_legacy(prepared, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert first.exit_code == 0, first.stdout
    root = Path(records[-1]["data"]["run_path"])
    if decision == "skip":
        result, _ = invoke_legacy(
            prepared, "run", "skip", "demo", root.name, "0002", "--reason", "operator reason"
        )
        assert result.exit_code == 0, result.stdout
    if decision == "accept":
        result, _ = invoke_legacy(
            prepared, "run", "accept", "demo", root.name, "0001", "attempt_001",
            "--reason", "selected original answer",
        )
        assert result.exit_code == 0, result.stdout
    _, old_status = invoke_legacy(prepared, "run", "status", "demo", root.name)
    old_inspections = {}
    for job_id in ("0001", "0002"):
        _, old_inspections[job_id] = invoke_legacy(
            prepared, "run", "inspect", "demo", root.name, "--job", job_id
        )
        assert {record["protocol"] for record in old_inspections[job_id]} == {"genmaster/v2"}
    exported = {}
    for kind in ("jsonl", "xlsx"):
        result, records = invoke_legacy(
            prepared, "run", "export", "demo", root.name, "--allow-partial", "--format", kind
        )
        assert result.exit_code == 0, result.stdout
        path = Path(records[-1]["data"]["export_path"])
        exported[kind] = path.read_bytes() if kind == "jsonl" else _cells(path)

    converter().convert(workspace, apply=True)
    _, new_status = invoke(workspace, "run", "status", "demo", root.name)
    # Phase 10 added one v2 field after the baseline: no torn final event line here.
    assert new_status[-1]["data"]["summary"].pop("evidence_warning") is None
    # 0.3.2 added liveness evidence that ps confirmed the lock owner; no owner here.
    assert new_status[-1]["data"]["summary"]["liveness"].pop("identity_verified") is False
    assert {record["protocol"] for record in old_status} == {"genmaster/v2"}
    assert {record["protocol"] for record in new_status} == {"genmaster/v3"}
    # Legacy evidence remains v2; only the current CLI envelope uses the v3 marker.
    for record in new_status:
        record["protocol"] = "genmaster/v2"
    assert old_status[-1]["data"]["export_status"].pop("dispatch_unknown_jobs") == 0
    assert "dispatch_unknown_jobs" not in new_status[-1]["data"]["export_status"]
    # 0.3.16 adds provider-report coverage as additive status evidence.
    assert new_status[-1]["data"]["summary"].pop("provider_report_summary") == {
        "attempt_count": 1,
        "reported_attempt_count": 0,
        "missing_attempt_count": 1,
        "usage_totals": {
            key: {"total": None, "reported_attempt_count": 0, "missing_attempt_count": 1}
            for key in ("input_tokens", "output_tokens", "reasoning_tokens")
        },
        "mismatching_row_count": 0,
    }
    assert new_status == old_status  # Remaining status facts match this fixture.
    for job_id, expected in old_inspections.items():
        # The approved physical-path change is explicit, with no other normalization.
        for attempt in expected[-1]["data"]["inspection"]["attempts"]:
            assert attempt["attempt_path"] == str(
                root / "jobs" / job_id / "attempts" / attempt["attempt_id"]
            )
            attempt["attempt_path"] = str(root / "events.jsonl")
        _, actual = invoke(workspace, "run", "inspect", "demo", root.name, "--job", job_id)
        assert actual[-1]["data"]["inspection"].pop("evidence_warning") is None
        # 0.3.3 added run_type to job inspection, as run inspection already had.
        assert actual[-1]["data"]["inspection"].pop("run_type") == "production"
        # The archived run is contract 2. Its evidence still matches, while current
        # inspection states the contract-4 dispatch refusal and fresh-run remedy.
        view = actual[-1]["data"]["inspection"]
        old_view = expected[-1]["data"]["inspection"]
        assert view["parameter_contract_version"] == old_view["parameter_contract_version"] == 2
        assert old_view["current_parameter_contract_version"] == 2
        assert view["current_parameter_contract_version"] == 4
        assert old_view["dispatch_contract_current"] is True
        assert view["dispatch_contract_current"] is False
        assert view["retryable"] is False
        assert old_view["retryable"] is (old_view["status"] == "pending")
        assert old_view["dispatch_contract_reason"] is None
        assert "v2 cannot dispatch under current contract v4" in view["dispatch_contract_reason"]
        assert view["next_steps"] == [
            "genmaster run start demo --recipe summary --dry-run"
        ]
        for key in ("current_parameter_contract_version", "dispatch_contract_current",
                    "dispatch_contract_reason", "next_steps", "retryable"):
            old_view[key] = view[key]
        assert {record["protocol"] for record in actual} == {"genmaster/v3"}
        for record in actual:
            record["protocol"] = "genmaster/v2"
        assert old_view.pop("respend_required") is (job_id == "0001")
        assert "respend_required" not in view
        for item in view["attempts"]:
            assert item["extraction"] is None
            assert item.pop("possibly_billed") is True  # This fixture received an answer.
            # 0.3.16 adds unavailable report fields to attempts without them.
            assert item.pop("provider_report") is None
            assert item.pop("provider_mismatches") == []
        for item in old_view["attempts"]:
            item["extraction"] = None
        assert actual == expected
    for kind, expected in exported.items():
        result, records = invoke(
            workspace, "run", "export", "demo", root.name, "--allow-partial", "--format", kind
        )
        assert result.exit_code == 0, result.stdout
        path = Path(records[-1]["data"]["export_path"])
        assert (path.read_bytes() if kind == "jsonl" else _cells(path)) == expected
    replay, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert records[-1]["data"]["request_reused"] is True
    assert len(calls) == 1


def test_sample_comparison_membership_and_workbook_values_match(prepared):
    from genmaster.io import atomic_write_yaml, read_yaml_file
    from genmaster.runs.compare import compare_sample_runs

    workspace, project, _, _, calls = prepared
    copytree(project / "recipes/summary", project / "recipes/other")
    config = project / "recipes/other/recipe.yaml"
    raw = read_yaml_file(config)
    raw["recipe"]["name"] = "other"
    atomic_write_yaml(config, raw)
    result, _ = invoke_legacy(prepared, "sample-set", "create", "demo", "trial", "--rows", "2")
    assert result.exit_code == 0, result.stdout
    plan = preview_legacy(
        prepared, ["sample", "run", "demo", "--sample-set", "trial",
                   "--recipe", "summary", "--recipe", "other"]
    )
    result, records = invoke_legacy(prepared, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    comparison = Path(records[-1]["data"]["comparison_path"])
    expected = _cells(comparison)
    roots = [Path(item["run_path"]) for item in records[-1]["data"]["runs"]]
    converter().convert(workspace, apply=True)
    actual = compare_sample_runs(roots) / "comparison.xlsx"
    assert _cells(actual) == expected
    replay, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert records[-1]["data"]["comparison_path"] == str(comparison)
    assert [item["run_path"] for item in records[-1]["data"]["runs"]] == list(map(str, roots))
    assert records[-1]["data"]["request_reused"] is True
    assert len(calls) == 4
