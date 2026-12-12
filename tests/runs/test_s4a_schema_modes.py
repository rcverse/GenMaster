"""S4a schema transmission, literal rendering and unchanged local validation."""

import json
from typing import cast

import pytest

from genmaster.errors import GenerationConfigError
from genmaster.project.models import RecipeConfig, RecipeGenerationConfig
from genmaster.project.paths import read_yaml_file
from genmaster.providers.models import ProviderRequest
from genmaster.providers.registry import (
    prepare_batch_request,
    prepare_request,
    validate_configuration,
)
from genmaster.runs.requests import RunRequestContext, build_provider_request
from genmaster.runs.state import load_job_manifest
from genmaster.runs.storage import RunPaths
from genmaster.types import SchemaMode
from tests.runs.test_execute import _create_project_and_run

SCHEMA = {"type": "object", "properties": {"answer": {"type": "string", "const": "{title}"}}}
BLOCK = "Respond with only a JSON object that matches this JSON Schema:\n" + json.dumps(
    SCHEMA, separators=(",", ":")
)


@pytest.mark.parametrize("api_format", ["openai-chat", "openai-responses", "gemini"])
@pytest.mark.parametrize("mode", ["schema-in-request", "schema-in-prompt"])
def test_modes_prepare_each_format(api_format, mode):
    request = ProviderRequest(
        job_id="1",
        request_text="row",
        structured_output=True,
        schema=SCHEMA,
        system_instruction="instructions",
        file_parts=(),
        schema_mode=mode,
    )
    generation = RecipeGenerationConfig(
        api_key_env="GEMINI_API_KEY",
        api_format=api_format, model="dummy")
    parameters = prepare_request(request, generation).parameters
    assert ("schema" in json.dumps(parameters)) == (mode == "schema-in-request")
    if api_format == "gemini":
        parameters = prepare_batch_request(request, generation).parameters
        assert ("schema" in json.dumps(parameters)) == (mode == "schema-in-request")


@pytest.mark.parametrize("api_format", ["openai-chat", "openai-responses", "gemini"])
def test_mode_admission(api_format):
    generation = RecipeGenerationConfig(
        api_key_env="GEMINI_API_KEY",
        api_format=api_format, model="dummy")
    with pytest.raises(GenerationConfigError, match="requires structured output"):
        validate_configuration(generation, structured_output=False, schema_mode="schema-in-prompt")
    validate_configuration(generation, structured_output=False, schema_mode="schema-in-request")
    generation.strict_schema = True
    with pytest.raises(GenerationConfigError, match="requires schema-in-request"):
        validate_configuration(generation, structured_output=True, schema_mode="schema-in-prompt")


@pytest.mark.parametrize(
    "api_format,extra",
    [
        ("openai-chat", {"response_format": {"type": "json_object"}}),
        ("openai-responses", {"text": {"format": {"type": "json_object"}}}),
    ],
)
def test_json_object_admission_and_schema_extras(api_format, extra):
    generation = RecipeGenerationConfig(
        api_key_env="GEMINI_API_KEY",
        api_format=api_format, model="dummy", extra_body=extra)
    validate_configuration(generation, structured_output=False, schema_mode="schema-in-request")
    validate_configuration(generation, structured_output=True, schema_mode="schema-in-prompt")
    with pytest.raises(GenerationConfigError):
        validate_configuration(generation, structured_output=True, schema_mode="schema-in-request")
    request = ProviderRequest(
        job_id="1",
        request_text="JSON",
        structured_output=True,
        schema=SCHEMA,
        system_instruction=None,
        file_parts=(),
        extra_body=extra,
        schema_mode="schema-in-prompt",
    )
    assert "json_object" in json.dumps(prepare_request(request, generation).parameters)
    assert "schema" not in json.dumps(prepare_request(request, generation).parameters)
    bad = json.loads(json.dumps(extra).replace("json_object", "json_schema"))
    generation.extra_body = bad
    for structured, mode in [
        (False, "schema-in-request"),
        (True, "schema-in-request"),
        (True, "schema-in-prompt"),
    ]:
        with pytest.raises(GenerationConfigError):
            validate_configuration(
                generation, structured_output=structured, schema_mode=cast(SchemaMode, mode)
            )


@pytest.mark.parametrize(
    "prompt_mode,instructions,expected",
    [
        ("default", "literal {title}", "literal {title}"),
        ("customized", "  For {title}\n", "  For Alpha\n"),
        ("customized", None, None),
    ],
)
@pytest.mark.parametrize("mode", ["schema-in-request", "schema-in-prompt"])
def test_literal_schema_block_after_rendering(tmp_path, prompt_mode, instructions, expected, mode):
    root = _create_project_and_run(tmp_path, structured_output=True)
    paths = RunPaths.for_root(root)
    config = RecipeConfig.model_validate(read_yaml_file(paths.config_file))
    config.schema_config.schema_mode = mode
    config.prompt.mode = prompt_mode
    assets = {"template": "{title}"} if prompt_mode == "customized" else {}
    if instructions is not None:
        assets["system_instruction"] = instructions
    context = RunRequestContext(prepared_prompt_assets=assets)
    request = build_provider_request(
        paths=paths,
        config=config,
        manifest=load_job_manifest(paths, "0001"),
        context=context,
        schema=SCHEMA,
    )
    assert request.schema == SCHEMA  # local validation/export retain the schema
    assert request.schema_mode == mode
    wanted = (
        (expected + "\n\n" if expected else "") + BLOCK if mode == "schema-in-prompt" else expected
    )
    assert request.system_instruction == wanted


def test_schema_block_disclosure_has_filename_without_contents(tmp_path):
    from genmaster.cli.views import _prompt_role_rows
    from genmaster.prompts import analyze_prompt_roles

    template = tmp_path / "user.txt"
    template.write_text("{title}")
    roles = analyze_prompt_roles("customized", ["title"], template, schema_block="schema.json")
    assert roles.schema_block == "schema.json"
    assert roles.sent_fields == ["title"]
    assert ("Schema block", "Appended to instructions (schema.json)") in _prompt_role_rows(
        roles, "customized"
    )


@pytest.mark.parametrize("alias", ["schema", "schema_config"])
def test_yaml_mode_admission_and_duplicate(tmp_path, alias):
    from genmaster.project.paths import atomic_write_yaml
    from genmaster.project.service import duplicate_recipe, load_recipe_config

    root = _create_project_and_run(tmp_path, structured_output=True)
    # The helper's authored project is the run's grandparent.
    project = root.parent.parent
    path = project / "recipes/summary/recipe.yaml"
    payload = read_yaml_file(path)
    payload[alias] = payload.pop("schema") if alias != "schema" else payload["schema"]
    payload[alias]["schema_mode"] = "schema-in-prompt"
    atomic_write_yaml(path, payload)
    assert load_recipe_config(project, "summary").schema_config.schema_mode == "schema-in-prompt"
    duplicate_recipe(project, source_recipe_name="summary", target_recipe_name="copy")
    assert load_recipe_config(project, "copy").schema_config.schema_mode == "schema-in-prompt"
    payload["generation"]["strict_schema"] = True
    atomic_write_yaml(path, payload)
    with pytest.raises(ValueError, match="requires schema-in-request"):
        load_recipe_config(project, "summary")
    with pytest.raises(ValueError):
        duplicate_recipe(project, source_recipe_name="summary", target_recipe_name="bad")
    assert not (project / "recipes/bad").exists()


@pytest.mark.parametrize("mode", ["schema-in-request", "schema-in-prompt"])
def test_batch_uses_sync_renderer_and_keeps_local_schema(tmp_path, mode):
    from genmaster.project.paths import atomic_write_yaml
    from genmaster.providers.gemini import _batch_generate_content_request
    from genmaster.runs.batch import submit_batch_run
    from genmaster.runs.storage import RunStorage
    from tests.runs.test_batch import _create_batch_run, _PreparingConnector

    root = _create_batch_run(tmp_path, structured_output=True)
    store = RunStorage(root)
    path = store.recipe_config_file("summary")
    payload = read_yaml_file(path)
    payload["schema"]["schema_mode"] = mode
    atomic_write_yaml(path, payload)
    connector = _PreparingConnector()
    submit_batch_run(root, connector)
    prepared = connector.requests[0]
    schema = prepared.request.schema
    assert schema is not None
    instructions = "Summarize each row."
    if mode == "schema-in-prompt":
        instructions += (
            "\n\nRespond with only a JSON object that matches this JSON Schema:\n"
            + json.dumps(schema, separators=(",", ":"))
        )
    assert prepared.request.system_instruction == instructions
    assert prepared.request.schema_mode == mode
    body = _batch_generate_content_request(prepared, uploads_by_identity={})
    assert body["system_instruction"]["parts"] == [{"text": instructions}]
    assert ("response_format" in body.get("generation_config", {})) == (mode == "schema-in-request")
    batch = store.snapshot().batch
    assert batch is not None
    assert batch.requests[0].parameters == prepared.parameters


def test_one_shot_schema_block_names_the_authored_schema_file(tmp_path):
    from genmaster.app.recipes import RecipeDefinition, definition_prompt_roles

    prompt = tmp_path / "instructions.txt"
    prompt.write_text("Summarize.")
    definition = RecipeDefinition(
                     api_key_env="GEMINI_API_KEY",
        prompt_mode="default",
        prompt_paths=[prompt],
        selected_fields=[],
        attachment_path_fields=[],
        structured_output=True,
        schema_mode="schema-in-prompt",
        schema_path=tmp_path / "answer-format.json",
    )
    assert definition_prompt_roles(definition).schema_block == "answer-format.json"
