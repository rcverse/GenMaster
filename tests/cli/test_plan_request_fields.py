"""Plan previews list the exact request fields each recipe sends (S2).

A CLI dry run lists fields equal to the wire-path projection of the ``parameters`` the
``prepared`` event records when the same recipe executes on a loopback stub, with the
SDK's residual ``extra_body`` wrapper flattened and the schema body shown as its
filename. The projection is credential-free: it reads no secret, builds no client, and
never reads attachment bytes. A failure in this file means the preview would misstate
what the operator approves.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from typer.testing import CliRunner

from genmaster.cli.app import app
from genmaster.project.service import RecipeUpsertRequest
from genmaster.providers import registry
from genmaster.providers.request_fields import project_request_fields
from genmaster.runs.requests import (
    build_provider_request,
    load_run_output_schema,
    load_run_request_context,
)
from genmaster.runs.state import load_job_manifest, load_run_recipe_configs
from genmaster.runs.storage import RunPaths
from tests._projects import create_project_with_recipe
from tests.cli.test_phase8_confirmation import invoke, preview
from tests.e2e import fake_provider

SCHEMA = {
    "type": "object",
    "properties": {"zebra_answer": {"type": "string"}},
    "required": ["zebra_answer"],
    "additionalProperties": False,
}


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _schema_file(tmp_path: Path) -> Path:
    return _write(tmp_path / "external/answers.json", json.dumps(SCHEMA))


def _attachments(tmp_path: Path) -> Path:
    folder = tmp_path / "attachments"
    folder.mkdir(parents=True, exist_ok=True)
    for name in ("report.pdf", "other.pdf", "third.pdf", "clip.mp3", "photo.png"):
        (folder / name).write_bytes(b"bytes")
    return folder


def _chat_recipe(tmp_path: Path, url: str, **overrides: Any) -> RecipeUpsertRequest:
    values: dict[str, Any] = {
        "recipe_name": "summary",
        "prompt_mode": "default",
        "prompt_paths": [_write(tmp_path / "external/system.txt", "Summarize each row.")],
        "selected_fields": ["title"],
        "structured_output": True,
        "schema_path": _schema_file(tmp_path),
        "api_format": "openai-chat",
        "model": "stub",
        "base_url": url,
        "api_key_env": "GENMASTER_S2_DUMMY",
        "max_output_tokens": 800,
        "thinking_level": "high",
        "strict_schema": True,
        "extra_body": {"seed": 7, "temperature": 0.2},
        "concurrency": 1,
    }
    values.update(overrides)
    return RecipeUpsertRequest(**values)


@pytest.fixture
def loopback(tmp_path, monkeypatch):
    fake_provider.reset()
    server = fake_provider.serve(0)
    monkeypatch.setenv("GENMASTER_S2_DUMMY", "dummy-loopback-only")
    url = f"http://127.0.0.1:{server.server_port}/v1"
    yield tmp_path, url
    server.shutdown()
    server.server_close()
    fake_provider.reset()


def _plan_recipe_fields(workspace: Path, *args: str) -> list[str]:
    plan = preview(workspace, args)
    return plan["recipes"][0]["request_fields"]


def _apply(workspace: Path, plan: dict) -> dict:
    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"], "--yes")
    assert result.exit_code == 0, result.stdout
    return records[-1]["data"]


def _executed_projection(workspace: Path, run_name: str, *, job_id: str = "0001") -> list[str]:
    """Re-run the executed row's pure preparation from frozen run artifacts and project
    it exactly as the preview did — the two lists must be line-identical."""
    run_root = workspace / "projects/demo/runs" / run_name
    paths = RunPaths.for_root(run_root)
    configs = load_run_recipe_configs(paths)
    name = next(iter(configs))
    config = configs[name]
    manifest = load_job_manifest(paths, job_id)
    context = load_run_request_context(paths, config)
    schema = load_run_output_schema(paths, config, recipe_name=name)
    provider_request = build_provider_request(
        paths=paths, config=config, manifest=manifest, context=context, schema=schema
    )
    prepared = registry.prepare_request(provider_request, config.generation)
    schema_filename = (
        Path(config.schema_config.schema_file).name if config.schema_config.schema_file else None
    )
    return project_request_fields(
        prepared,
        api_format=config.generation.api_format,
        schema_filename=schema_filename,
        provider_options_field=config.input.provider_options_field,
    )


def _recorded_prepared_parameters(workspace: Path, run_name: str) -> dict[str, Any]:
    events = (
        (workspace / "projects/demo/runs" / run_name / "events.jsonl")
        .read_text()
        .splitlines()
    )
    prepared = [json.loads(line) for line in events if '"prepared"' in line]
    assert prepared, "execution must record a prepared event"
    return prepared[0]["data"]["parameters"]


def test_chat_dry_run_fields_equal_executed_evidence_projection(loopback) -> None:
    tmp_path, url = loopback
    files = _attachments(tmp_path)
    source = _write(
        tmp_path / "external/source.csv",
        "title,doc,clip\n"
        f"t1,{files}/report.pdf,{files}/clip.mp3\n"
        f"t2,{files}/other.pdf,\n",
    )
    workspace = tmp_path / "workspace"
    create_project_with_recipe(
        project_root=workspace / "projects/demo",
        project_name="demo",
        source_csv=source,
        recipe=_chat_recipe(tmp_path, url, attachment_path_fields=["doc", "clip"]),
    )
    args = ("run", "start", "demo", "--recipe", "summary", "--limit", "1")

    plan = preview(workspace, args)
    fields = plan["recipes"][0]["request_fields"]

    assert fields == [
        "seed=7",
        "max_tokens=800",
        "reasoning_effort=high",
        "response_format=json_schema (schema: schema.json, strict)",
        "temperature=0.2",
        "file (report.pdf, application/pdf)",
        "file (clip.mp3, audio/mpeg)",
    ]
    data = _apply(workspace, plan)
    assert fields == _executed_projection(workspace, data["run_name"])
    # The executed attempt recorded exactly the parameters the preview projected.
    recorded = _recorded_prepared_parameters(workspace, data["run_name"])
    assert recorded["max_tokens"] == 800
    assert recorded["seed"] == 7
    assert recorded["extra_body"] == {"temperature": 0.2}
    # And the serialized wire body carries every listed field at its listed path.
    body = fake_provider.CALLS[0]
    assert body["max_tokens"] == 800
    assert body["reasoning_effort"] == "high"
    assert body["seed"] == 7
    assert body["temperature"] == 0.2
    assert body["response_format"]["json_schema"]["schema"] == SCHEMA
    assert body["response_format"]["json_schema"]["strict"] is True


def test_responses_dry_run_fields_match_sdk_wire_body(loopback, tmp_path) -> None:
    """The real SDK serializes the previewed fields over an in-memory transport;
    the separate Responses loopback tests cover the CLI's custom-endpoint route."""
    _, url = loopback
    source = _write(tmp_path / "external/source.csv", "title\nt1\n")
    workspace = tmp_path / "workspace"
    create_project_with_recipe(
        project_root=workspace / "projects/demo",
        project_name="demo",
        source_csv=source,
        recipe=_chat_recipe(
            tmp_path,
            url,
            api_format="openai-responses",
            base_url=None,
            extra_body={
                "service_tier": "flex",
                "reasoning": {"summary": "auto"},
                "text": {"verbosity": "low"},
            },
        ),
    )

    plan = preview(workspace, ["run", "start", "demo", "--recipe", "summary"])
    fields = plan["recipes"][0]["request_fields"]

    assert fields == [
        "max_output_tokens=800",
        "reasoning.summary=auto",
        "reasoning.effort=high",
        "text.verbosity=low",
        "text.format=json_schema (schema: schema.json, strict)",
        "service_tier=flex",
        "store=false",
    ]

    # The same recipe's executed preparation serializes those exact fields onto the wire.
    from genmaster.providers.openai import OpenAIConnector
    from genmaster.runs.service import RunCreateRequest, create_run
    from tests.providers.test_sdk_transport import (
        _RESPONSES_PAYLOAD,
        _capturing_openai_client,
    )

    project_root = workspace / "projects/demo"
    run_root = create_run(
        RunCreateRequest(
            project_root=project_root,
            recipe_name="summary",
            run_type="production",
            run_name="wire-check",
            sample_set_name=None,
        )
    )
    paths = RunPaths.for_root(run_root)
    config = load_run_recipe_configs(paths)["summary"]
    manifest = load_job_manifest(paths, "0001")
    context = load_run_request_context(paths, config)
    schema = load_run_output_schema(paths, config, recipe_name="summary")
    provider_request = build_provider_request(
        paths=paths, config=config, manifest=manifest, context=context, schema=schema
    )
    generation = config.generation
    prepared = registry.prepare_request(provider_request, generation)
    assert fields == project_request_fields(
        prepared,
        api_format="openai-responses",
        schema_filename="schema.json",
        provider_options_field=None,
    )

    captured: list = []
    connector = OpenAIConnector(
        generation=generation,
        api_key="key",
        client=_capturing_openai_client(_RESPONSES_PAYLOAD, captured),
    )
    connector.generate(prepared)
    body = json.loads(captured[0].content.decode())
    assert body["max_output_tokens"] == 800
    assert body["reasoning"] == {"summary": "auto", "effort": "high"}
    assert body["text"]["verbosity"] == "low"
    assert body["text"]["format"]["schema"] == SCHEMA
    assert body["text"]["format"]["strict"] is True
    assert body["service_tier"] == "flex"
    assert body["store"] is False


def test_gemini_dry_run_fields_cover_a_fourth_filename_type(tmp_path, monkeypatch) -> None:
    """An attachment type that appears only after the forecast's first three filenames
    is still a planned part type; the forecast examples stay bounded."""
    from tests.e2e import fake_gemini

    fake_gemini.reset()
    server = fake_gemini.serve(0)
    try:
        monkeypatch.setenv("GEMINI_API_KEY", "dummy-loopback-only")
        files = _attachments(tmp_path)
        source = _write(
            tmp_path / "external/source.csv",
            "title,doc\n"
            f"t1,{files}/report.pdf\n"
            f"t2,{files}/other.pdf\n"
            f"t3,{files}/third.pdf\n"
            f"t4,{files}/clip.mp3\n",
        )
        workspace = tmp_path / "workspace"
        url = f"http://127.0.0.1:{server.server_port}"
        create_project_with_recipe(
            project_root=workspace / "projects/demo",
            project_name="demo",
            source_csv=source,
            recipe=RecipeUpsertRequest(
                recipe_name="summary",
                prompt_mode="default",
                prompt_paths=[_write(tmp_path / "external/system.txt", "Summarize each row.")],
                selected_fields=["title"],
                structured_output=True,
                schema_path=_schema_file(tmp_path),
                api_format="gemini",
                model="gemini-test",
                base_url=url,
                api_key_env="GEMINI_API_KEY",
                max_output_tokens=800,
                thinking_level="low",
                media_resolution="medium",
                attachment_path_fields=["doc"],
                concurrency=1,
            ),
        )
        args = ("run", "start", "demo", "--recipe", "summary", "--limit", "1")

        plan = preview(workspace, args)
        fields = plan["recipes"][0]["request_fields"]

        assert fields == [
            "generation_config.max_output_tokens=800",
            "generation_config.thinking_level=low",
            "response_format=json (schema: schema.json)",
            "store=false",
            "document (report.pdf, application/pdf, media_resolution=medium)",
            "audio (clip.mp3, audio/mpeg)",
        ]
        # The old three-example forecast is not the type source: mp3 is its fourth name.
        assert plan["recipes"][0]["attachment_forecast"]["first_filenames"] == [
            "report.pdf",
            "other.pdf",
            "third.pdf",
        ]
        data = _apply(workspace, plan)
        # The preview is a recipe-level forecast: the executed first row carries only
        # its own parts, so its projection drops the audio line its rows don't use.
        executed = _executed_projection(workspace, data["run_name"])
        assert executed == [line for line in fields if not line.startswith("audio (")]
        # The recorded wire request carries every listed field at its listed path.
        interactions = [
            call for call in fake_gemini.CALLS if call["path"].endswith("/interactions")
        ]
        assert interactions, "the run must have hit the interactions endpoint"
        body = interactions[0]["json"]
        assert body["generation_config"]["max_output_tokens"] == 800
        assert body["generation_config"]["thinking_level"] == "low"
        assert body["response_format"][0]["schema"] == SCHEMA
        assert body["store"] is False
    finally:
        server.shutdown()
        server.server_close()
        fake_gemini.reset()


def test_gemini_batch_plan_uses_the_batch_spelling(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "dummy")
    source = _write(tmp_path / "external/source.csv", "title\nt1\n")
    workspace = tmp_path / "workspace"
    create_project_with_recipe(
        project_root=workspace / "projects/demo",
        project_name="demo",
        source_csv=source,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[_write(tmp_path / "external/system.txt", "Summarize.")],
            selected_fields=["title"],
            structured_output=True,
            schema_path=_schema_file(tmp_path),
            api_format="gemini",
            model="gemini-test",
            max_output_tokens=800,
            thinking_level="low",
        ),
    )

    fields = _plan_recipe_fields(workspace, "run", "start", "demo", "--batch")

    assert fields == [
        "generation_config.max_output_tokens=800",
        "generation_config.thinking_config.thinking_level=LOW",
        "generation_config.response_format=json (schema: schema.json)",
    ]


def test_options_column_adds_the_rows_note(loopback) -> None:
    tmp_path, url = loopback
    source = _write(
        tmp_path / "external/source.csv",
        'title,options\nt1,"{""seed"": 9}"\n',
    )
    workspace = tmp_path / "workspace"
    create_project_with_recipe(
        project_root=workspace / "projects/demo",
        project_name="demo",
        source_csv=source,
        recipe=_chat_recipe(tmp_path, url, provider_options_field="options"),
    )

    fields = _plan_recipe_fields(workspace, "run", "start", "demo", "--recipe", "summary")

    assert fields[-1] == "rows may add or replace fields from options"
    assert fields[:-1] == [
        "seed=7",
        "max_tokens=800",
        "reasoning_effort=high",
        "response_format=json_schema (schema: schema.json, strict)",
        "temperature=0.2",
    ]


def test_blank_attachment_cells_contribute_no_part_lines(loopback) -> None:
    tmp_path, url = loopback
    source = _write(tmp_path / "external/source.csv", "title,doc\nt1,\nt2,\n")
    workspace = tmp_path / "workspace"
    create_project_with_recipe(
        project_root=workspace / "projects/demo",
        project_name="demo",
        source_csv=source,
        recipe=_chat_recipe(tmp_path, url, attachment_path_fields=["doc"]),
    )

    fields = _plan_recipe_fields(workspace, "run", "start", "demo", "--recipe", "summary")

    assert fields == [
        "seed=7",
        "max_tokens=800",
        "reasoning_effort=high",
        "response_format=json_schema (schema: schema.json, strict)",
        "temperature=0.2",
    ]


def test_sample_plan_lists_fields_per_recipe(loopback) -> None:
    tmp_path, url = loopback
    source = _write(tmp_path / "external/source.csv", "title\nt1\nt2\n")
    workspace = tmp_path / "workspace"
    create_project_with_recipe(
        project_root=workspace / "projects/demo",
        project_name="demo",
        source_csv=source,
        recipe=_chat_recipe(tmp_path, url),
    )
    result, _ = invoke(workspace, "sample-set", "create", "demo", "pilot", "--rows", "1")
    assert result.exit_code == 0, result.stdout

    plan = preview(
        workspace,
        ["sample", "run", "demo", "--sample-set", "pilot", "--recipe", "summary"],
    )

    assert plan["recipes"][0]["request_fields"] == [
        "seed=7",
        "max_tokens=800",
        "reasoning_effort=high",
        "response_format=json_schema (schema: schema.json, strict)",
        "temperature=0.2",
    ]


def test_mixed_recipe_plan_projects_each_recipe_from_its_own_rows(loopback, tmp_path) -> None:
    """With a recipe column, each recipe's part types come from the rows routed to it:
    a type used only by another recipe's rows does not leak into this recipe's list."""
    tmp_path, url = loopback
    files = _attachments(tmp_path)
    source = _write(
        tmp_path / "external/source.csv",
        "title,which,doc\n"
        f"t1,summary,{files}/report.pdf\n"
        f"t2,review,{files}/photo.png\n",
    )
    workspace = tmp_path / "workspace"
    project_root = workspace / "projects/demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
        source_csv=source,
        recipe=_chat_recipe(tmp_path, url, attachment_path_fields=["doc"]),
    )
    from genmaster.project.service import create_or_update_recipe, update_project_settings

    create_or_update_recipe(
        project_root,
        _chat_recipe(
            tmp_path,
            url,
            recipe_name="review",
            attachment_path_fields=["doc"],
            max_output_tokens=None,
            thinking_level=None,
            extra_body={},
        ),
    )
    update_project_settings(project_root, recipe_field="which")

    plan = preview(workspace, ["run", "start", "demo"])

    fields = {item["recipe_name"]: item["request_fields"] for item in plan["recipes"]}
    assert fields["summary"] == [
        "seed=7",
        "max_tokens=800",
        "reasoning_effort=high",
        "response_format=json_schema (schema: schema.json, strict)",
        "temperature=0.2",
        "file (report.pdf, application/pdf)",
    ]
    assert fields["review"] == [
        "response_format=json_schema (schema: schema.json, strict)",
        "image (photo.png, image/png)",
    ]


def test_resume_plan_lists_the_frozen_fields_not_the_edited_recipe(loopback) -> None:
    tmp_path, url = loopback
    source = _write(tmp_path / "external/source.csv", "title\nt1\nt2\n")
    workspace = tmp_path / "workspace"
    project_root = workspace / "projects/demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
        source_csv=source,
        recipe=_chat_recipe(tmp_path, url),
    )
    plan = preview(workspace, ["run", "start", "demo", "--recipe", "summary", "--limit", "1"])
    data = _apply(workspace, plan)

    # A later recipe edit cannot change the frozen run's preview.
    from genmaster.project.service import create_or_update_recipe

    create_or_update_recipe(
        project_root,
        _chat_recipe(tmp_path, url, max_output_tokens=50, extra_body={}),
    )
    resume = preview(workspace, ["run", "resume", "demo", data["run_name"]])

    assert resume["request_fields"] == {
        "summary": [
            "seed=7",
            "max_tokens=800",
            "reasoning_effort=high",
            "response_format=json_schema (schema: schema.json, strict)",
            "temperature=0.2",
        ]
    }


def test_applied_replay_shows_frozen_fields_without_original_assets(loopback) -> None:
    tmp_path, url = loopback
    files = _attachments(tmp_path)
    source = _write(
        tmp_path / "external/source.csv",
        f"title,doc\nt1,{files}/report.pdf\n",
    )
    workspace = tmp_path / "workspace"
    project_root = workspace / "projects/demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
        source_csv=source,
        recipe=_chat_recipe(tmp_path, url, attachment_path_fields=["doc"]),
    )
    plan = preview(workspace, ["run", "start", "demo", "--recipe", "summary"])
    expected = plan["recipes"][0]["request_fields"]
    data = _apply(workspace, plan)

    # Delete the original prompt/schema inputs and edit the live recipe: the replay
    # still shows the frozen facts and makes no further request. The edit admits fresh
    # copies, so remove the external originals again afterwards.
    (tmp_path / "external/system.txt").unlink()
    (tmp_path / "external/answers.json").unlink()
    from genmaster.project.service import create_or_update_recipe

    create_or_update_recipe(
        project_root,
        _chat_recipe(tmp_path, url, max_output_tokens=5, extra_body={"seed": 1}),
    )
    (tmp_path / "external/system.txt").unlink()
    (tmp_path / "external/answers.json").unlink()
    calls_before = len(fake_provider.CALLS)
    result, records = invoke(workspace, "run", "apply", "--id", plan["plan_id"])

    assert result.exit_code == 0, result.stdout
    replayed = next(record for record in records if record["event"] == "plan")
    assert replayed["data"]["recipes"][0]["request_fields"] == expected
    assert len(fake_provider.CALLS) == calls_before
    assert data["run_name"]


def test_one_shot_plan_lists_fields_and_matches_execution(loopback) -> None:
    tmp_path, url = loopback
    files = _attachments(tmp_path)
    source = _write(
        tmp_path / "external/source.csv",
        f"title,doc\nt1,{files}/report.pdf\n",
    )
    prompt = _write(tmp_path / "external/system.txt", "Summarize each row.")
    schema = _schema_file(tmp_path)
    workspace = tmp_path / "workspace"

    plan = preview(
        workspace,
        ["run", "one-shot",
         "--data", str(source),
         "--recipe-name", "summary",
         "--prompt-mode", "default",
         "--prompt-instructions", str(prompt),
         "--field", "title",
         "--structured-output",
         "--schema", str(schema),
         "--api-format", "openai-chat",
         "--model", "stub",
         "--base-url", url,
         "--api-key-env", "GENMASTER_S2_DUMMY",
         "--max-output-tokens", "800",
         "--thinking-level", "high",
         "--strict-schema",
         "--attachment-field", "doc",
         "--concurrency", "1",
         ],
    )

    assert plan["request_fields"] == [
        "max_tokens=800",
        "reasoning_effort=high",
        "response_format=json_schema (schema: answers.json, strict)",
        "file (report.pdf, application/pdf)",
    ]
    data = _apply(workspace, plan)
    run_root = workspace / "projects" / data["project_name"] / "runs" / data["run"]["run_name"]
    paths = RunPaths.for_root(run_root)
    config = load_run_recipe_configs(paths)["summary"]
    manifest = load_job_manifest(paths, "0001")
    context = load_run_request_context(paths, config)
    schema_dict = load_run_output_schema(paths, config, recipe_name="summary")
    provider_request = build_provider_request(
        paths=paths, config=config, manifest=manifest, context=context, schema=schema_dict
    )
    prepared = registry.prepare_request(provider_request, config.generation)
    assert plan["request_fields"] == project_request_fields(
        prepared,
        api_format="openai-chat",
        schema_filename="answers.json",
        provider_options_field=None,
    )


def test_planning_needs_no_credential_or_attachment_bytes(loopback, monkeypatch) -> None:
    """Field preparation needs no secret, client or file read: patch credential
    resolution and the request-layer file reader to fail, and planning still lists."""
    tmp_path, url = loopback
    files = _attachments(tmp_path)
    source = _write(
        tmp_path / "external/source.csv",
        f"title,doc\nt1,{files}/report.pdf\n",
    )
    workspace = tmp_path / "workspace"
    create_project_with_recipe(
        project_root=workspace / "projects/demo",
        project_name="demo",
        source_csv=source,
        recipe=_chat_recipe(tmp_path, url, attachment_path_fields=["doc"]),
    )

    def _no_secret(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("preview preparation resolved a credential")

    def _no_bytes(*args: Any, **kwargs: Any) -> None:
        raise AssertionError("preview preparation read attachment bytes")

    monkeypatch.setattr(
        "genmaster.providers.keys.resolve_provider_api_key", _no_secret
    )
    monkeypatch.setattr("genmaster.runs.requests.build_file_parts", _no_bytes)
    monkeypatch.delenv("GENMASTER_S2_DUMMY", raising=False)

    fields = _plan_recipe_fields(workspace, "run", "start", "demo", "--recipe", "summary")

    assert "max_tokens=800" in fields
    assert "file (report.pdf, application/pdf)" in fields


def test_plan_json_carries_no_prompt_or_schema_content(loopback) -> None:
    tmp_path, url = loopback
    source = _write(tmp_path / "external/source.csv", "title\nt1\n")
    workspace = tmp_path / "workspace"
    prompt = _write(
        tmp_path / "external/system.txt", "quixotic-bonobo instructions never shown"
    )
    create_project_with_recipe(
        project_root=workspace / "projects/demo",
        project_name="demo",
        source_csv=source,
        recipe=_chat_recipe(tmp_path, url, prompt_paths=[prompt]),
    )

    result, records = invoke(
        workspace, "run", "start", "demo", "--recipe", "summary", "--dry-run"
    )

    assert result.exit_code == 0, result.stdout
    rendered = json.dumps(records)
    assert "zebra_answer" not in rendered
    assert "additionalProperties" not in rendered
    assert "quixotic-bonobo" not in rendered
    # The credential presence indicators survive; the value never appears.
    plan = next(record for record in records if record["event"] == "plan")
    recipe = plan["data"]["recipes"][0]
    assert recipe["credential_configured"] is True
    assert recipe["credential_source"] == "environment"
    assert "dummy-loopback-only" not in rendered


def test_human_plan_shows_the_request_fields_row(loopback, monkeypatch) -> None:
    from rich.console import Console

    from genmaster.cli import present

    tmp_path, url = loopback
    # The card wraps at the console width; a fixed-width console keeps each request field
    # on one line instead of depending on how rich detects the runner's terminal.
    monkeypatch.setattr(
        present, "_CONSOLE", Console(width=200, color_system=None, theme=present.CLI_THEME)
    )
    source = _write(tmp_path / "external/source.csv", "title\nt1\n")
    workspace = tmp_path / "workspace"
    create_project_with_recipe(
        project_root=workspace / "projects/demo",
        project_name="demo",
        source_csv=source,
        recipe=_chat_recipe(tmp_path, url),
    )

    result = CliRunner().invoke(
        app,
        ["--workspace", str(workspace), "run", "start", "demo", "--recipe", "summary",
         "--dry-run"],
    )

    assert result.exit_code == 0, result.stdout
    assert "Request fields" in result.stdout
    assert "max_tokens=800" in result.stdout
    request_lines = result.stdout[result.stdout.index("Request fields"):].splitlines()[:6]
    assert "response_format=json_schema (schema: schema.json, strict)" in result.stdout, (
        request_lines
    )
