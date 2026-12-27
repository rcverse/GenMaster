from __future__ import annotations

import json
from pathlib import Path

import pytest

from genmaster.cli.guided import recipe as guided_recipe
from genmaster.project.paths import read_yaml_file
from tests.cli.test_phase8_confirmation import invoke, preview


def _authoring_inputs(tmp_path: Path) -> tuple[Path, Path, Path]:
    source = tmp_path / "source.csv"
    source.write_text("title\nExample\n")
    prompt = tmp_path / "system.txt"
    prompt.write_text("Read the supplied title.")
    schema = tmp_path / "schema.json"
    schema.write_text(json.dumps({"type": "object", "properties": {
        "answer": {"type": "string"}}, "required": ["answer"]}))
    return source, prompt, schema


def _create_project(workspace: Path, source: Path) -> None:
    result, _ = invoke(workspace, "project", "create", "demo", "--data", str(source))
    assert result.exit_code == 0, result.stdout


def _schema_options(
    prompt: Path,
    schema: Path,
    *,
    mode: str | None = None,
    strict_schema: bool = False,
) -> list[str]:
    options = [
        "--prompt-mode",
        "default",
        "--prompt-instructions",
        str(prompt),
        "--structured-output",
        "--schema",
        str(schema),
        "--api-key-env",
        "GEMINI_API_KEY",
    ]
    if mode is not None:
        options.extend(["--schema-mode", mode])
    if strict_schema:
        options.extend(
            ["--api-format", "openai-responses", "--model", "test-model", "--strict-schema"]
        )
    return options


def _create_schema_recipe(
    workspace: Path,
    prompt: Path,
    schema: Path,
    *,
    mode: str | None = "schema-in-prompt",
    strict_schema: bool = False,
) -> None:
    result, _ = invoke(
        workspace,
        "recipe",
        "create",
        "demo",
        "summary",
        *_schema_options(prompt, schema, mode=mode, strict_schema=strict_schema),
    )
    assert result.exit_code == 0, result.stdout


@pytest.mark.parametrize(
    ("mode_option", "expected_mode"),
    [(None, "schema-in-request"), ("schema-in-prompt", "schema-in-prompt")],
)
def test_recipe_create_and_one_shot_share_saved_schema_mode(
    tmp_path: Path, mode_option: str | None, expected_mode: str
) -> None:
    source, prompt, schema = _authoring_inputs(tmp_path)
    workspace = tmp_path / "workspace"
    _create_project(workspace, source)
    _create_schema_recipe(workspace, prompt, schema, mode=mode_option)

    config_path = workspace / "projects/demo/recipes/summary/recipe.yaml"
    saved_recipe = read_yaml_file(config_path)
    assert saved_recipe["schema"]["schema_mode"] == expected_mode

    one_shot = preview(
        workspace,
        [
            "run",
            "one-shot",
            "--data",
            str(source),
            "--recipe-name",
            "summary",
            *_schema_options(prompt, schema, mode=mode_option),
        ],
    )
    saved_plan = json.loads(Path(one_shot["plan_path"]).read_text())
    assert saved_plan["arguments"]["definition"]["schema_mode"] == saved_recipe[
        "schema"]["schema_mode"]
    assert saved_plan["arguments"]["definition"]["schema_mode"] == expected_mode


def test_recipe_update_omission_preserves_schema_mode_and_explicit_value_changes_it(
    tmp_path: Path,
) -> None:
    source, prompt, schema = _authoring_inputs(tmp_path)
    workspace = tmp_path / "workspace"
    _create_project(workspace, source)
    _create_schema_recipe(workspace, prompt, schema)
    config_path = workspace / "projects/demo/recipes/summary/recipe.yaml"

    omitted, _ = invoke(
        workspace,
        "recipe",
        "update",
        "demo",
        "summary",
        "--max-output-tokens",
        "64",
    )
    assert omitted.exit_code == 0, omitted.stdout
    assert read_yaml_file(config_path)["schema"]["schema_mode"] == "schema-in-prompt"

    explicit, _ = invoke(
        workspace,
        "recipe",
        "update",
        "demo",
        "summary",
        "--schema-mode",
        "schema-in-request",
    )
    assert explicit.exit_code == 0, explicit.stdout
    assert read_yaml_file(config_path)["schema"]["schema_mode"] == "schema-in-request"


@pytest.mark.parametrize(
    ("schema_mode", "strict_prompted", "strict_value"),
    [
        ("schema-in-request", True, True),
        ("schema-in-prompt", False, False),
    ],
)
@pytest.mark.usefixtures("any_file_will_do")
def test_guided_create_passes_schema_mode_and_gates_strict(
    tmp_path: Path,
    monkeypatch,
    schema_mode: str,
    strict_prompted: bool,
    strict_value: bool,
) -> None:
    from genmaster.app import recipes
    from genmaster.cli.context import InvocationContext, OutputFormat

    context = InvocationContext(tmp_path / "genmaster", OutputFormat.HUMAN, False)
    form = recipes.RecipeFormContext("demo", ["title"], [], None)
    select_calls: list[tuple[str, list[str], str | None]] = []
    confirm_calls: list[str] = []

    def select_one(message, choices, **kwargs):
        values = [choice.value for choice in choices]
        select_calls.append((message, values, kwargs.get("default")))
        if message == "Prompt mode":
            return "default"
        if message == "API format":
            return "openai-responses"
        if message == "Schema mode":
            return schema_mode
        if message == "Extra settings column (openai formats only)":
            return ""
        return kwargs.get("default") if kwargs.get("default") is not None else values[0]

    def confirm(message, **kwargs):
        confirm_calls.append(message)
        return message in {
            "Customize generation settings?",
            "Structured output?",
            "Save this recipe?",
            "Request strict schema enforcement?",
        }

    monkeypatch.setattr(guided_recipe.interaction, "select_one", select_one)
    monkeypatch.setattr(guided_recipe.interaction, "confirm", confirm)
    monkeypatch.setattr(
        guided_recipe.interaction, "select_prompt_file", lambda *args, **kwargs: Path("system.txt")
    )
    monkeypatch.setattr(
        guided_recipe.interaction, "select_schema_file", lambda *args, **kwargs: Path("schema.json")
    )
    monkeypatch.setattr(guided_recipe.interaction, "choose_csv_fields", lambda *a, **k: ["title"])
    monkeypatch.setattr(guided_recipe.interaction, "select_many", lambda *args, **kwargs: [])
    monkeypatch.setattr(guided_recipe, "_model_choice", lambda _default: "test-model")
    monkeypatch.setattr(guided_recipe.interaction, "input_text",
                        lambda *args, **kwargs: kwargs.get("default", ""))
    monkeypatch.setattr(
        guided_recipe.interaction, "input_number", lambda _message, **kwargs: kwargs["default"]
    )
    monkeypatch.setattr(guided_recipe, "render_recipe_request_review", lambda *args, **kwargs: None)

    request = guided_recipe.collect_recipe_request(context, "demo", "summary", form=form)

    assert request is not None
    assert request.definition.schema_mode == schema_mode
    assert request.definition.strict_schema is strict_value
    schema_choices = next(call for call in select_calls if call[0] == "Schema mode")
    assert schema_choices[1] == ["schema-in-request", "schema-in-prompt"]
    assert schema_choices[2] == "schema-in-request"
    assert ("Request strict schema enforcement?" in confirm_calls) is strict_prompted


def test_guided_edit_passes_schema_mode_without_changing_strict_setting(
    tmp_path: Path, monkeypatch
) -> None:
    from genmaster.app import recipes
    from genmaster.cli.context import InvocationContext, OutputFormat

    source, prompt, schema = _authoring_inputs(tmp_path)
    workspace = tmp_path / "workspace"
    _create_project(workspace, source)
    _create_schema_recipe(
        workspace,
        prompt,
        schema,
        mode="schema-in-request",
        strict_schema=True,
    )
    saved_recipe = recipes.show_recipe(workspace, "demo", "summary")
    context = InvocationContext(workspace, OutputFormat.HUMAN, False)
    form = recipes.RecipeFormContext(
        "demo", ["title"], [{"title": "Example"}], saved_recipe
    )
    offered: list[str] = []
    offered_fields: list[str] = []

    def select_fields(fields):
        offered_fields.extend(field for field, _label in fields)
        return {"schema_mode"}

    monkeypatch.setattr(guided_recipe, "_selected_recipe_fields", select_fields)

    def select_one(message, choices, **kwargs):
        offered.extend(choice.value for choice in choices)
        assert message == "Schema mode"
        return "schema-in-prompt"

    monkeypatch.setattr(guided_recipe.interaction, "select_one", select_one)

    request, changes = guided_recipe._recipe_section_request(context, form, "schema")

    assert request.schema_mode == "schema-in-prompt"
    assert request.strict_schema is recipes.UNSET
    assert offered == ["schema-in-request", "schema-in-prompt"]
    assert "strict_schema" in offered_fields
    assert changes["Schema mode"] == ("schema-in-request", "schema-in-prompt")
