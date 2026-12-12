"""The persisted contract gate and converted historical configuration.

Run manifests are stamped with the current parameter contract version (v3), and
dispatch consults one gate: a run whose manifest predates the current version refuses
dispatch before any provider call with a create-a-new-run remedy — a frozen run is
never reinterpreted under newer rules. Reading is never gated: pre-v2 runs stay
inspectable and exportable, and an already-submitted batch still reconciles. Conversion
turns the historical singular attachment key into the current plural recipe field while
retaining unknown and demoted generation keys in immutable frozen evidence.
"""

from __future__ import annotations

from pathlib import Path

import pytest


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _legacy_project_and_run(tmp_path: Path) -> tuple[Path, Path]:
    """Create and convert a genuine directory-format run from archived code."""

    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.project.service import RecipeUpsertRequest
    from genmaster.runs.service import RunCreateRequest
    from tests._projects import create_project_with_recipe
    from tests.legacy_runtime import convert_legacy_run, create_legacy_run

    attachment = _write_text(tmp_path / "external/a.pdf", "%PDF-1.4 alpha")
    source_csv = _write_text(
        tmp_path / "external/source.csv", f"id,attachment\n1,{attachment}\n"
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Analyze each file.")
    workspace = tmp_path / "genmaster"
    project_root = workspace / "projects" / "demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=[],
            structured_output=False,
            attachment_path_fields=["attachment"],
        ),
    )
    run_root = create_legacy_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260101-000000",
            sample_set_name=None,
        )
    )

    # Rewind the frozen config to a pre-contract shape: the legacy singular attachment
    # key, a minimal generation section with omitted fields, the demoted seed/cache
    # keys (legal in a frozen v1 config), and a key no GenMaster version ever knew.
    config_file = run_root / "config.yaml"
    config = read_yaml_file(config_file)
    config["input"] = {"selected_fields": [], "attachment_path_field": "attachment"}
    config["generation"] = {
        "api_format": "gemini",
        "model": "gemini-2.5-flash",
        "seed": 7,
        "cache_enabled": True,
        "cache_ttl_seconds": 1800,
        "future_knob": True,
    }
    atomic_write_yaml(config_file, config)
    convert_legacy_run(run_root)
    return project_root, run_root


def _stamp_contract_version(run_root: Path, version: int | None) -> None:
    """Rewrite a run manifest's contract marker; None synthesizes a pre-marker run."""

    from genmaster.project.paths import atomic_write_json, read_json_file

    manifest_file = run_root / "run.json"
    manifest = read_json_file(manifest_file)
    if version is None:
        manifest.pop("parameter_contract_version", None)
    else:
        manifest["parameter_contract_version"] = version
    atomic_write_json(manifest_file, manifest)


class _FakeConnector:
    api_format = "gemini"

    def __init__(self, api_format: str = "gemini") -> None:
        self.api_format = api_format
        self.calls = 0

    def generate(self, prepared):
        from genmaster.providers.models import ProviderResponse

        del prepared
        self.calls += 1
        return ProviderResponse(text="ok")


@pytest.mark.parametrize("mode", ["default", "customized"])
def test_contract_two_refuses_sync_resume_and_batch_dispatch(tmp_path: Path, mode: str) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.execute import execute_run, resume_run
    from genmaster.runs.storage import RunPaths
    from tests.runs.test_execute import _create_project_and_run

    root = _create_project_and_run(tmp_path, structured_output=False)
    if mode == "customized":
        paths = RunPaths.for_root(root)
        config = read_yaml_file(paths.config_file)
        config["prompt"] = {"mode": "customized", "prompt_file": "prompt.txt"}
        atomic_write_yaml(paths.config_file, config)
        (paths.prompts_dir / "prompt.txt").write_text("Summarise {title}.")
    _stamp_contract_version(root, 2)
    connector = _FakeConnector()
    with pytest.raises(ValueError, match="create a new run"):
        execute_run(root, connector)
    with pytest.raises(ValueError, match="create a new run"):
        resume_run(root, connector)
    with pytest.raises(ValueError, match="create a new run"):
        submit_batch_run(root, connector)  # type: ignore[arg-type]
    assert connector.calls == 0


def test_a_manifest_without_the_version_field_reads_as_v1() -> None:
    from genmaster.runs.models import RunManifest

    manifest = RunManifest.model_validate(
        {
            "run_name": "run-1",
            "run_type": "production",
            "recipe_name": "summary",
            "source_file": "source.csv",
            "source_file_hash": "abc123",
            "total_source_rows": 1,
            "selected_row_count": 1,
            "selected_row_indices": [0],
        }
    )

    assert manifest.parameter_contract_version == 1


def test_create_run_stamps_the_current_contract_version(tmp_path: Path) -> None:
    from genmaster.project.paths import read_json_file
    from genmaster.runs.service import CURRENT_PARAMETER_CONTRACT_VERSION

    _project_root, run_root = _legacy_project_and_run(tmp_path)

    # The rewound fixture predates the marker; a freshly created run carries it.
    from genmaster.runs.service import RunCreateRequest, create_run

    fresh_root = create_run(
        RunCreateRequest(
            project_root=_project_root,
            recipe_name="summary",
            run_type="production",
            run_name="summary-production-20260102-000000",
            sample_set_name=None,
        )
    )
    manifest = read_json_file(fresh_root / "run.json")

    assert manifest["parameter_contract_version"] == CURRENT_PARAMETER_CONTRACT_VERSION
    assert run_root != fresh_root


def test_the_gate_passes_the_current_version_and_refuses_older_ones() -> None:
    from genmaster.runs.models import RunManifest
    from genmaster.runs.service import (
        CURRENT_PARAMETER_CONTRACT_VERSION,
        ensure_current_contract_version,
    )

    def manifest(version: int) -> RunManifest:
        return RunManifest.model_validate(
            {
                "run_name": "run-1",
                "run_type": "production",
                "recipe_name": "summary",
                "source_file": "source.csv",
                "source_file_hash": "abc123",
                "total_source_rows": 1,
                "selected_row_count": 1,
                "selected_row_indices": [0],
                "parameter_contract_version": version,
            }
        )

    ensure_current_contract_version(
        manifest(CURRENT_PARAMETER_CONTRACT_VERSION), project_name="demo"
    )

    assert CURRENT_PARAMETER_CONTRACT_VERSION == 4
    for stale in (0, 1, 2, 99):
        with pytest.raises(ValueError, match="parameter contract") as exc_info:
            ensure_current_contract_version(manifest(stale), project_name="demo")
        message = str(exc_info.value)
        assert "genmaster run start demo --recipe summary --dry-run" in message
        assert "exportable" in message


def test_a_frozen_pre_contract_run_reads_and_exports_but_never_dispatches(
    tmp_path: Path,
) -> None:
    """A run that executed under v1 keeps its artifacts readable and exportable, but
    resume/dispatch refuses with the create-a-new-run remedy before any provider call."""

    from genmaster.app.runs import (
        ExportRunRequest,
        InspectRunRequest,
        RunRequest,
        export_run,
        inspect_run,
        show_run_status,
    )
    from genmaster.project.paths import read_yaml_file
    from genmaster.runs.execute import execute_run, resume_run
    from genmaster.runs.service import CURRENT_PARAMETER_CONTRACT_VERSION
    from genmaster.runs.state import load_run_recipe_configs
    from genmaster.runs.storage import RunPaths

    project_root, run_root = _legacy_project_and_run(tmp_path)
    workspace = project_root.parent.parent

    # The run executed under the current contract, then the world moved on: rewind the
    # manifest marker to synthesize its pre-v2 state.
    _stamp_contract_version(run_root, CURRENT_PARAMETER_CONTRACT_VERSION)
    connector = _FakeConnector()
    assert execute_run(run_root, connector) == ["0001"]
    assert connector.calls == 1
    _stamp_contract_version(run_root, 1)

    configs = load_run_recipe_configs(RunPaths.for_root(run_root))
    generation = configs["summary"].generation
    # The historical reader tolerates the unknown key and keeps v1 defaults for omitted
    # fields; the legacy singular key resolves to the plural list. The demoted seed and
    # cache keys are no longer model fields at all: the lenient reader drops them
    # (pydantic extra="ignore") instead of rejecting a frozen v1 config that carries
    # them — a characterization pin for that tolerance.
    assert configs["summary"].input.attachment_path_fields == ["attachment"]
    assert not hasattr(generation, "seed")
    assert generation.concurrency == 5
    assert generation.extra_body == {}
    assert generation.media_resolution is None

    refusing = _FakeConnector()
    with pytest.raises(ValueError, match="create a new run"):
        execute_run(run_root, refusing, job_ids=["0001"])
    with pytest.raises(ValueError, match="create a new run"):
        resume_run(
            run_root,
            refusing,
            scope="unfinished",
            rerun_resolved=True,

        )
    assert refusing.calls == 0

    status = show_run_status(RunRequest(workspace, "demo", run_root.name))
    assert status.summary.job_counts == {"completed": 1}

    inspection = inspect_run(InspectRunRequest(workspace, "demo", run_root.name))
    assert inspection.inspection.run_name == run_root.name  # type: ignore[union-attr]

    result = export_run(ExportRunRequest(workspace, "demo", run_root.name))
    assert result.export_path.exists()

    # Inspection never rewrites the frozen file: the unknown and demoted keys survive
    # on disk even though the loaded model drops them.
    frozen = read_yaml_file(RunPaths.for_root(run_root).config_file)
    assert frozen["generation"]["future_knob"] is True
    assert frozen["generation"]["seed"] == 7
    assert frozen["generation"]["cache_enabled"] is True
    assert frozen["generation"]["cache_ttl_seconds"] == 1800


def test_a_pre_v2_run_with_formerly_omitted_compatible_settings_refuses_dispatch(
    tmp_path: Path,
) -> None:
    """A v1 run whose frozen compatible config carries thinking_level/seed/
    media_resolution — settings v1 omitted from the wire — is never dispatched under
    v2, where thinking maps to reasoning_effort. It stays readable and exportable."""

    from genmaster.app.runs import ExportRunRequest, InspectRunRequest, export_run, inspect_run
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run, resume_run
    from genmaster.runs.service import CURRENT_PARAMETER_CONTRACT_VERSION
    from genmaster.runs.storage import RunPaths

    project_root, run_root = _legacy_project_and_run(tmp_path)
    workspace = project_root.parent.parent

    config_file = RunPaths.for_root(run_root).config_file
    config = read_yaml_file(config_file)
    config["generation"] = {
        "api_format": "openai-chat",
        "model": "example-model",
        "thinking_level": "low",
        "seed": 7,
        "media_resolution": "high",
    }
    atomic_write_yaml(config_file, config)

    # It executed under v1 (the settings were omitted from the wire), then v2 shipped.
    _stamp_contract_version(run_root, CURRENT_PARAMETER_CONTRACT_VERSION)
    connector = _FakeConnector("openai-chat")
    assert execute_run(run_root, connector) == ["0001"]
    _stamp_contract_version(run_root, 1)

    refusing = _FakeConnector("openai-chat")
    with pytest.raises(ValueError, match="create a new run"):
        execute_run(run_root, refusing, job_ids=["0001"])
    with pytest.raises(ValueError, match="create a new run"):
        resume_run(
            run_root,
            refusing,
            scope="unfinished",
            rerun_resolved=True,

        )
    assert refusing.calls == 0

    inspection = inspect_run(InspectRunRequest(workspace, "demo", run_root.name))
    assert inspection.inspection.run_name == run_root.name  # type: ignore[union-attr]
    result = export_run(ExportRunRequest(workspace, "demo", run_root.name))
    assert result.export_path.exists()


def test_a_pre_v2_gemini_strict_schema_run_refuses_dispatch(tmp_path: Path) -> None:
    """A v1 run frozen from a Gemini strict_schema recipe — a combination new authoring
    refuses — is never dispatched under v2. It stays readable and exportable."""

    from genmaster.app.runs import ExportRunRequest, InspectRunRequest, export_run, inspect_run
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.runs.execute import execute_run, resume_run
    from genmaster.runs.service import CURRENT_PARAMETER_CONTRACT_VERSION
    from genmaster.runs.storage import RunPaths

    project_root, run_root = _legacy_project_and_run(tmp_path)
    workspace = project_root.parent.parent

    config_file = RunPaths.for_root(run_root).config_file
    config = read_yaml_file(config_file)
    config["generation"] = {
        "api_format": "gemini",
        "model": "gemini-2.5-flash",
        "strict_schema": True,
    }
    atomic_write_yaml(config_file, config)

    _stamp_contract_version(run_root, CURRENT_PARAMETER_CONTRACT_VERSION)
    connector = _FakeConnector()
    assert execute_run(run_root, connector) == ["0001"]
    _stamp_contract_version(run_root, 1)

    refusing = _FakeConnector()
    with pytest.raises(ValueError, match="create a new run"):
        execute_run(run_root, refusing, job_ids=["0001"])
    with pytest.raises(ValueError, match="create a new run"):
        resume_run(
            run_root,
            refusing,
            scope="unfinished",
            rerun_resolved=True,

        )
    assert refusing.calls == 0

    inspection = inspect_run(InspectRunRequest(workspace, "demo", run_root.name))
    assert inspection.inspection.run_name == run_root.name  # type: ignore[union-attr]
    result = export_run(ExportRunRequest(workspace, "demo", run_root.name))
    assert result.export_path.exists()


def test_a_stale_contract_version_refuses_batch_submission(tmp_path: Path) -> None:
    from genmaster.runs.batch import submit_batch_run

    _project_root, run_root = _legacy_project_and_run(tmp_path)
    _stamp_contract_version(run_root, 1)

    class _BatchConnector:
        api_format = "gemini"

    with pytest.raises(ValueError, match="create a new run"):
        submit_batch_run(run_root, _BatchConnector())  # type: ignore[arg-type]


@pytest.mark.parametrize("output", ["human", "jsonl"])
def test_stale_resume_dry_run_fails_before_consent_without_writing(tmp_path, monkeypatch, output):
    from typer.testing import CliRunner

    from genmaster.app import runs
    from genmaster.cli.app import app

    project, root = _legacy_project_and_run(tmp_path)
    _stamp_contract_version(root, 1)
    before = {str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()}

    def forbidden(*args, **kwargs):
        raise AssertionError("stale plan reached provider setup")

    monkeypatch.setattr(runs, "build_provider_connector", forbidden)
    result = CliRunner().invoke(app, ["--workspace", str(project.parent.parent), "--output", output,
                                    "run", "resume", "demo", root.name, "--dry-run"])
    assert result.exit_code == 1, result.stdout
    assert "create a new run" in result.stdout
    assert "Permission required" not in result.stdout
    assert {
        str(p.relative_to(root)): p.read_bytes() for p in root.rglob("*") if p.is_file()
    } == before


def test_historical_job_inspection_does_not_inherit_resume_contract_gate(tmp_path):
    from genmaster.app.runs import InspectRunRequest, JobInspectionView, inspect_run

    project, root = _legacy_project_and_run(tmp_path)
    _stamp_contract_version(root, 1)
    result = inspect_run(InspectRunRequest(project.parent.parent, "demo", root.name, "0001"))
    assert isinstance(result.inspection, JobInspectionView)
    assert result.inspection.status == "pending"
