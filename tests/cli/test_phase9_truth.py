"""Historical dispatch explanations, owned cleanup, and comparison recovery."""

import json
import shutil
from pathlib import Path

import pytest

from genmaster.app import plans, runs, samples
from genmaster.app.recipes import RecipeDefinition
from genmaster.errors import ProviderTransientError
from genmaster.project.paths import atomic_write_yaml, read_yaml_file
from tests.cli import test_phase8_confirmation
from tests.cli.test_phase8_confirmation import invoke, preview

prepared = test_phase8_confirmation.prepared


@pytest.fixture(autouse=True)
def _skip_retry_backoff(skip_retry_backoff: None) -> None:
    pass


@pytest.mark.parametrize("output", ["human", "jsonl"])
def test_stale_contract_inspection_preserves_attempt_retry_evidence(prepared, monkeypatch, output):
    from typer.testing import CliRunner

    from genmaster.cli.app import app

    workspace, project, _, _, _ = prepared

    class Connector:
        api_format = "gemini"

        def generate(self, request):
            raise ProviderTransientError("connect failed")

    monkeypatch.setattr(runs, "_prepare_run_execution", lambda *a, **k: lambda n: Connector())
    result, records = invoke(workspace, "run", "start", "demo", "--yes")
    assert result.exit_code == 0
    root = Path(records[-1]["data"]["run_path"])
    from tests.cli._run_storage import set_parameter_contract_version

    set_parameter_contract_version(root, 1)
    before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    for extra in [[], ["--job", "0001"]]:
        result = CliRunner().invoke(
            app,
            [
                "--workspace",
                str(workspace),
                "--output",
                output,
                "run",
                "inspect",
                "demo",
                root.name,
                *extra,
            ],
        )
        assert result.exit_code == 0, result.stdout
        if output == "jsonl":
            inspection = json.loads(result.stdout.splitlines()[-1])["data"]["inspection"]
            assert inspection["dispatch_contract_current"] is False
            assert inspection["parameter_contract_version"] == 1
            assert "create a new run" in inspection["dispatch_contract_reason"].lower()
            if extra:
                assert inspection["retryable"] is False
                assert inspection["attempts"][0]["retry_safety"] == "retryable"
        else:
            assert "create a new run" in " ".join(result.stdout.lower().split())
            if extra:
                assert "retry safety: retryable" in " ".join(result.stdout.split())
    assert before == {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}


@pytest.mark.parametrize("window", ["source", "recipe", "run", "published"])
def test_one_shot_cleans_only_before_publication_and_keeps_consumption(
    prepared, monkeypatch, window
):
    workspace, _, source, prompt, calls = prepared
    initial = runs.plan_one_shot(
        runs.OneShotRunRequest(
            workspace_root=workspace,
            data_path=source,
            recipe_name="summary",
            definition=RecipeDefinition(
                           api_key_env="GEMINI_API_KEY",
                prompt_mode="default",
                prompt_paths=[prompt],
                selected_fields=["title"],
                attachment_path_fields=[],
            ),
        )
    )
    initial = plans.save_preview(initial)
    assert initial.plan_id is not None and initial.plan_path is not None
    plan, _ = plans.load_application(workspace, initial.plan_id)
    assert isinstance(plan, runs.WrapperRunPlan)
    request, _ = plans.application_request(workspace, initial.plan_id)
    assert isinstance(request, runs.OneShotRunRequest)
    if window in {"source", "recipe"}:
        name = "create_source_project" if window == "source" else "create_recipe"
        original = getattr(runs, name)

        def interrupted(*a, **k):
            original(*a, **k)
            raise KeyboardInterrupt

        monkeypatch.setattr(runs, name, interrupted)
    else:
        # The rename that puts the finished project in its place publishes its run.
        rename = runs.os.rename

        def interrupted_rename(source, target):
            if Path(target) != plan.project_root:
                return rename(source, target)
            if window == "published":
                rename(source, target)
            raise KeyboardInterrupt

        monkeypatch.setattr(runs.os, "rename", interrupted_rename)
    with pytest.raises(KeyboardInterrupt):
        runs.execute_one_shot(plan)
    assert plan.project_root.exists() is (window == "published")
    receipt = Path(initial.plan_path)
    assert receipt.is_file()
    if window != "published":
        result, _ = invoke(workspace, "run", "apply", "--id", initial.plan_id)
        assert result.exit_code == 1
        assert "missing" in result.stdout.lower()
    else:
        replay = runs.plan_one_shot(request)
        assert replay.existing_run_root == plan.project_root / "runs" / plan.run_name
    assert calls == []
    assert source.read_text() == "title\nAlpha\nBeta\n"
    assert prompt.read_text() == "Summarize."


def test_one_shot_does_not_touch_preexisting_unpublished_directory(prepared):
    workspace, _, source, prompt, _ = prepared
    plan = runs.plan_one_shot(
        runs.OneShotRunRequest(
            workspace_root=workspace,
            data_path=source,
            recipe_name="summary",
            definition=RecipeDefinition(
                           api_key_env="GEMINI_API_KEY",
                prompt_mode="default",
                prompt_paths=[prompt],
                selected_fields=["title"],
                attachment_path_fields=[],
            ),
        )
    )
    plan.project_root.mkdir(parents=True)
    owned = plan.project_root / "user.txt"
    owned.write_text("keep")
    made = runs.execute_one_shot(plan)
    assert made.project_name == f"{plan.project_name}-2"
    assert owned.read_text() == "keep"
    assert list(plan.project_root.iterdir()) == [owned]


@pytest.mark.parametrize("window", ["receipt_lost", "receipt_not_updated", "between_publications"])
def test_sample_shared_identity_recovers_comparison_or_refuses_missing_members(
    prepared, monkeypatch, window
):
    from tests.cli._run_storage import snapshot

    workspace, project, _, _, calls = prepared
    shutil.copytree(project / "recipes/summary", project / "recipes/other")
    config_path = project / "recipes/other/recipe.yaml"
    config = read_yaml_file(config_path)
    config["recipe"]["name"] = "other"
    atomic_write_yaml(config_path, config)
    monkeypatch.setattr(samples, "_prepare_run_execution", runs._prepare_run_execution)
    result, _ = invoke(workspace, "sample-set", "create", "demo", "trial", "--rows", "1")
    assert result.exit_code == 0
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
    original = samples.run_service._create_run
    published = []

    def create(request):
        if window == "between_publications" and published:
            raise KeyboardInterrupt
        root = original(request)
        published.append(root)
        return root

    monkeypatch.setattr(samples.run_service, "_create_run", create)
    execute = samples.execute_run

    def dispatch(*a, **k):
        assert len(published) == 2
        for root in published:
            approval = snapshot(root).run.approval
            assert approval is not None
            assert approval["run_roots"] == [str(p) for p in published]
        return execute(*a, **k)

    monkeypatch.setattr(samples, "execute_run", dispatch)
    first, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    receipt = Path(plan["plan_path"])
    if window == "between_publications":
        assert first.exit_code != 0
        assert calls == []
        receipt.write_text(receipt.read_text().splitlines()[0] + "\n")
    elif window == "receipt_lost":
        assert first.exit_code == 0, first.stdout
        receipt.write_text(receipt.read_text().splitlines()[0] + "\n")
    else:
        assert first.exit_code == 0
        receipt.write_text("\n".join(receipt.read_text().splitlines()[:2]) + "\n")
    before = {str(p): p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    replay, recovered = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    if window == "between_publications":
        assert replay.exit_code == 1
        assert "missing" in replay.stdout.lower()
    else:
        assert replay.exit_code == 0, replay.stdout
        assert recovered[-1]["data"]["comparison_path"] == records[-1]["data"]["comparison_path"]
        assert len(calls) == 2
    # Replay may update the token lock owner, but never an execution artifact.
    assert all(
        Path(name).read_bytes() == data
        for name, data in before.items()
        if not name.endswith(".lock")
    )
