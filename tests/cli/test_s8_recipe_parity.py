"""S8 shared recipe authoring, imported extras and bounded one-shot execution."""
from __future__ import annotations

import json
from pathlib import Path

import pytest

from genmaster.app import plans, recipes, runs
from genmaster.project.paths import read_yaml_file
from genmaster.runs.storage import RunStorage
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.e2e import fake_responses
from tests.e2e.test_responses_wire import loopback as loopback


def inputs(tmp_path, url, *, mode="default", structured=False):
    source = tmp_path / "source.csv"
    attachment = tmp_path / "paper.pdf"
    attachment.write_text("%PDF made up")
    source.write_text("title,doc,options\n" + "".join(
        f"ROW-{i},{attachment},\n" for i in range(5)))
    instructions = tmp_path / "system_prompt.txt"
    instructions.write_text("Read carefully." if mode == "default" else "Read {title}.")
    user = tmp_path / ("user_suffix.txt" if mode == "default" else "prompt.txt")
    user.write_text("Answer briefly." if mode == "default" else "Summarize {title}.")
    schema = tmp_path / "schema.json"
    schema.write_text(json.dumps({"type": "object", "properties": {
        "answer": {"type": "string"}}, "required": ["answer"]}))
    options = ["--prompt-mode", mode, "--prompt-instructions", str(instructions),
               "--prompt-user", str(user), "--field", "title", "--attachment-field", "doc",
               "--api-format", "openai-responses", "--model", "stub-model", "--base-url", url,
               "--api-key-env", "GENMASTER_S5A_DUMMY", "--concurrency", "1", "--retry-count", "0",
               "--thinking-level", "high", "--max-output-tokens", "100", "--provider-options-field",
               "options"]
    if structured:
        options += ["--structured-output", "--schema", str(schema), "--strict-schema"]
    return source, options


def create(workspace, source, options):
    result, _ = invoke(workspace, "project", "create", "demo", "--data", str(source))
    assert result.exit_code == 0, result.stdout
    result, _ = invoke(workspace, "recipe", "create", "demo", "summary", *options)
    assert result.exit_code == 0, result.stdout


def apply(workspace, plan):
    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    return records[-1]["data"]


def test_shared_definition_nested_paths_and_pure_admission(tmp_path):
    source = tmp_path / "source.csv"
    source.write_text("title\nx\n")
    prompt = tmp_path / "prompt.txt"
    prompt.write_text("Summarize.")
    definition = recipes.RecipeDefinition(
        api_key_env="GEMINI_API_KEY",
        prompt_mode="default", prompt_paths=[prompt],
        selected_fields=["title"], attachment_path_fields=[])
    request = runs.OneShotRunRequest(tmp_path / "workspace", source, "summary", definition)
    normalized = plans.normalized_arguments(request)
    assert normalized["definition"]["prompt_paths"] == [str(prompt.resolve())]
    assert plans.request_from_evidence("run.one-shot", normalized, None) == request
    plan = runs.plan_one_shot(request)
    assert not plan.project_root.exists()


@pytest.mark.parametrize("mode", ["default", "customized"])
@pytest.mark.parametrize("structured", [False, True])
def test_effective_and_frozen_recipe_parity_and_saved_file_import(loopback, mode, structured):
    tmp_path, url = loopback
    workspace = tmp_path / "workspace"
    source, options = inputs(tmp_path, url, mode=mode, structured=structured)
    extras = tmp_path / "extras.json"
    extras.write_text('{"text":{"verbosity":"low"},"seed":7}')
    create(workspace, source, options + ["--extra-body-file", str(extras)])
    normal = preview(workspace, ["run", "start", "demo", "--recipe", "summary", "--limit", "2"])
    shot = preview(workspace, ["run", "one-shot", "--data", str(source), "--recipe-name", "summary",
        *options, "--extra-body-file", str(extras), "--limit", "2"])
    recipe = normal["recipes"][0]
    for key in ["generation", "selected_fields", "attachment_path_fields", "provider_options_field",
                "structured_output", "request_fields", "schema_warnings", "prompt_roles"]:
        assert shot[key] == recipe[key], key
    saved = json.loads(Path(shot["plan_path"]).read_text())["arguments"]
    assert saved["definition"]["extra_body"] == {"text": {"verbosity": "low"}, "seed": 7}
    extras.unlink()
    normal_result = apply(workspace, normal)
    shot_result = apply(workspace, shot)
    assert len(fake_responses.CALLS) == 4
    assert [c["json"] for c in fake_responses.CALLS[:2]] == [
        c["json"] for c in fake_responses.CALLS[2:]]
    normal_root = Path(normal_result["run_path"])
    shot_root = Path(shot_result["run"]["run_path"])
    configs = [read_yaml_file(RunStorage(root).recipe_config_file("summary"))
               for root in (normal_root, shot_root)]
    for config in configs:
        config["recipe"].pop("created_at")
    assert configs[0] == configs[1]
    prepared = []
    for root in (normal_root, shot_root):
        events = [json.loads(line) for line in (root / "events.jsonl").read_text().splitlines()]
        prepared.append([e["data"]["parameters"] for e in events if e["event"] == "prepared"])
    assert prepared[0] == prepared[1]
    assert prepared[1][0]["extra_body"]["seed"] == 7
    assert prepared[1][0]["text"]["verbosity"] == "low"
    assert shot_result["run"]["job_counts"]["pending"] == 3
    assert all(call["json"]["seed"] == 7 for call in fake_responses.CALLS)
    resume = preview(workspace, ["run", "resume", shot_result["project_name"], shot_root.name,
                                 "--scope", "pending"])
    apply(workspace, resume)
    assert len(fake_responses.CALLS) == 7
    for path in (
        tmp_path / "system_prompt.txt",
        tmp_path / ("user_suffix.txt" if mode == "default" else "prompt.txt"),
        tmp_path / "schema.json",
    ):
        path.unlink()
    # Both receipt and surviving approval trace recover without authoring inputs.
    for trace_only in (False, True):
        if trace_only:
            path = Path(shot["plan_path"])
            records = [json.loads(line) for line in path.read_text().splitlines()]
            path.write_text(
                "".join(json.dumps(r) + "\n" for r in records if r["event"] != "applied")
            )
        result, _ = invoke(workspace, "run", "apply", "--id", shot["plan_id"])
        assert result.exit_code == 0, result.stdout
        assert len(fake_responses.CALLS) == 7
    inspected, _ = invoke(workspace, "run", "inspect", shot_result["project_name"], shot_root.name)
    assert inspected.exit_code == 0, inspected.stdout
    exported, _ = invoke(workspace, "run", "export", shot_result["project_name"], shot_root.name,
                          "--format", "csv")
    assert exported.exit_code == 0, exported.stdout


@pytest.mark.parametrize("limit,expected", [(1, 1), (5, 5), (9, 5)])
def test_one_shot_limit_boundaries_and_replay(loopback, limit, expected):
    tmp_path, url = loopback
    source, options = inputs(tmp_path, url)
    workspace = tmp_path / "workspace"
    plan = preview(workspace, ["run", "one-shot", "--data", str(source), "--recipe-name", "summary",
                               *options, "--limit", str(limit)])
    assert plan["limit"] == limit
    result = apply(workspace, plan)
    assert len(fake_responses.CALLS) == expected
    assert result["run"]["job_counts"].get("pending", 0) == 5 - expected
    replay, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert len(fake_responses.CALLS) == expected


@pytest.mark.parametrize("route", ["create", "update", "one-shot"])
@pytest.mark.parametrize("case", ["invalid", "scalar", "missing", "inline-duplicate",
                                  "mixed-duplicate", "file-duplicate", "owned", "collision"])
def test_bad_extras_refuse_without_writes(tmp_path, route, case):
    source, options = inputs(tmp_path, "http://127.0.0.1:8767/v1")
    workspace = tmp_path / "workspace"
    if route != "one-shot":
        create(workspace, source, options)
    first, second = tmp_path / "a.json", tmp_path / "b.json"
    first.write_text('{"seed":7}')
    second.write_text('{"seed":7}')
    cases = {"invalid": ["--extra-body", "{"], "scalar": ["--extra-body", "[]"],
        "missing": ["--extra-body-file", str(tmp_path / "missing.json")],
        "inline-duplicate": ["--extra-body", '{"seed":7}', "--extra-body", '{"seed":7}'],
        "mixed-duplicate": ["--extra-body", '{"seed":7}', "--extra-body-file", str(first)],
        "file-duplicate": ["--extra-body-file", str(first), "--extra-body-file", str(second)],
        "owned": ["--extra-body", '{"model":"other"}'],
        "collision": ["--extra-body-file", str(first)]}
    if case == "collision":
        first.write_text('{"max_output_tokens":100}')
    args = ["recipe", route, "demo", "summary"]
    if route == "create":
        args = ["recipe", "create", "demo", "other", *options]
    elif route == "one-shot":
        args = ["run", "one-shot", "--data", str(source), "--recipe-name", "summary", *options,
                "--dry-run"]
    before = {p: p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    result, _ = invoke(workspace, *args, *cases[case])
    assert result.exit_code == 1, result.stdout
    if "duplicate" in case:
        assert "seed" in result.stdout
    assert before == {p: p.read_bytes() for p in workspace.rglob("*") if p.is_file()}


def test_extras_merge_order_update_replace_clear_and_row_merge(tmp_path):
    source, options = inputs(tmp_path, "http://127.0.0.1:8767/v1")
    workspace = tmp_path / "workspace"
    file = tmp_path / "extras.json"
    file.write_text('{"text":{"verbosity":"low"}}')
    create(
        workspace, source, options + ["--extra-body", '{"seed":7}', "--extra-body-file", str(file)]
    )
    path = workspace / "projects/demo/recipes/summary/recipe.yaml"
    expected = {"seed": 7, "text": {"verbosity": "low"}}
    assert read_yaml_file(path)["generation"]["extra_body"] == expected
    for args, extras in [(["--model", "stub-model"], expected),
                         (["--extra-body-file", str(file), "--extra-body", '{"seed":7}'], expected),
                         (["--extra-body", '{"temperature":0.2}'], {"temperature": 0.2}),
                         (["--extra-body", "{}"], {})]:
        result, _ = invoke(workspace, "recipe", "update", "demo", "summary", *args)
        assert result.exit_code == 0, result.stdout
        assert read_yaml_file(path)["generation"]["extra_body"] == extras


@pytest.mark.parametrize("args", [["--limit", "0"], ["--limit", "-1"],
                                  ["--limit", "2", "--batch"]])
def test_invalid_limit_refuses_before_preview_or_project(tmp_path, args):
    source, options = inputs(tmp_path, "http://127.0.0.1:8767/v1")
    workspace = tmp_path / "workspace"
    result, _ = invoke(
        workspace,
        "run",
        "one-shot",
        "--data",
        str(source),
        "--recipe-name",
        "summary",
        *options,
        *args,
        "--dry-run",
    )
    assert result.exit_code == 1, result.stdout
    assert not list(workspace.rglob("*.jsonl"))
    assert not (workspace / "projects").exists()


def test_recipe_option_defaults_and_help_have_one_owner():
    import inspect

    from genmaster.cli.commands import recipe, run

    create_parameters = inspect.signature(recipe.create).parameters
    shot_parameters = inspect.signature(run.one_shot).parameters
    for name in (
        "prompt_mode",
        "prompt_instructions",
        "prompt_user",
        "field",
        "attachment_field",
        "provider_options_field",
        "structured_output",
        "schema",
        "api_format",
        "model",
        "base_url",
        "api_key_env",
        "max_output_tokens",
        "thinking_level",
        "media_resolution",
        "concurrency",
        "retry_count",
        "strict_schema",
        "extra_body",
        "extra_body_file",
    ):
        assert create_parameters[name].default is shot_parameters[name].default, name


def test_imported_extras_keep_per_row_top_level_replacement(loopback):
    import csv

    tmp_path, url = loopback
    source, options = inputs(tmp_path, url)
    rows = list(csv.DictReader(source.open()))
    rows[0]["options"] = json.dumps({"seed": 9, "text": {"verbosity": "high"}})
    with source.open("w") as handle:
        writer = csv.DictWriter(handle, fieldnames=["title", "doc", "options"])
        writer.writeheader()
        writer.writerows(rows)
    workspace = tmp_path / "workspace"
    plan = preview(workspace, ["run", "one-shot", "--data", str(source), "--recipe-name", "summary",
        *options, "--extra-body", '{"seed":7,"text":{"verbosity":"low"},"service_tier":"flex"}',
        "--limit", "2"])
    apply(workspace, plan)
    bodies = [call["json"] for call in fake_responses.CALLS]
    assert bodies[0]["seed"] == 9 and bodies[1]["seed"] == 7
    assert bodies[0]["text"]["verbosity"] == "high"
    assert bodies[1]["text"]["verbosity"] == "low"
    assert all(body["service_tier"] == "flex" for body in bodies)


@pytest.mark.parametrize("trace_only", [False, True])
def test_flat_applied_one_shot_evidence_recovers_without_original_assets(loopback, trace_only):
    from tests.runs.storage_support import event_records, replace_event_records

    tmp_path, url = loopback
    source, options = inputs(tmp_path, url)
    workspace = tmp_path / "workspace"
    plan = preview(workspace, ["run", "one-shot", "--data", str(source), "--recipe-name", "summary",
                               *options, "--limit", "1"])
    result = apply(workspace, plan)
    root = Path(result["run"]["run_path"])
    path = Path(plan["plan_path"])
    records = [json.loads(line) for line in path.read_text().splitlines()]
    arguments = records[0]["arguments"]
    definition = arguments.pop("definition")
    arguments.update(definition)
    if trace_only:
        records = [record for record in records if record["event"] != "applied"]
        manifest_path = root / "run.json"
        manifest = json.loads(manifest_path.read_text())
        manifest["approval"]["arguments"] = arguments
        manifest_path.write_text(json.dumps(manifest))
        events = event_records(root)
        for event in events:
            if event["event"] == "approval_recorded":
                event["data"]["approval"]["arguments"] = arguments
        replace_event_records(root, events)
    path.write_text("".join(json.dumps(record) + "\n" for record in records))
    source.unlink()
    (tmp_path / "system_prompt.txt").unlink()
    (tmp_path / "user_suffix.txt").unlink()
    before = {p: p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    replay, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"])
    assert replay.exit_code == 0, replay.stdout
    assert len(fake_responses.CALLS) == 1
    assert before == {p: p.read_bytes() for p in workspace.rglob("*") if p.is_file()}


def test_flat_unapplied_one_shot_preview_refuses_with_preview_again_before_writes(tmp_path):
    source, options = inputs(tmp_path, "http://127.0.0.1:8767/v1")
    workspace = tmp_path / "workspace"
    plan = preview(workspace, ["run", "one-shot", "--data", str(source), "--recipe-name", "summary",
                               *options])
    path = Path(plan["plan_path"])
    record = json.loads(path.read_text())
    arguments = record["arguments"]
    arguments.update(arguments.pop("definition"))
    path.write_text(json.dumps(record) + "\n")
    before = {p: p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
    result, _ = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 1, result.stdout
    assert "preview again" in result.stdout
    assert before == {p: p.read_bytes() for p in workspace.rglob("*") if p.is_file()}
