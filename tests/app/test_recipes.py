from __future__ import annotations

import json
from pathlib import Path

import pytest


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _workspace_with_project(tmp_path: Path) -> Path:
    from genmaster.app.projects import CreateProjectRequest, create_project

    workspace = tmp_path / "genmaster"
    source = _write(
        tmp_path / "external/source.csv",
        "title,body,attachment\nA,One,\nB,Two,\nC,Three,\nD,Four,\nE,Five,\n",
    )
    create_project(
        CreateProjectRequest(
            workspace_root=workspace,
            project_name="demo",
            data_path=source,
        )
    )
    return workspace


def _create_request(tmp_path: Path, workspace: Path, **changes: object):
    from genmaster.app.recipes import CreateRecipeRequest

    values: dict[str, object] = {
        "workspace_root": workspace,
        "project_name": "demo",
        "recipe_name": "summary",
        "prompt_mode": "default",
        "prompt_paths": [_write(tmp_path / "prompts/system.txt", "Summarize the row.")],
        "selected_fields": ["title", "body"],
        "attachment_path_fields": ["attachment"],
        "structured_output": False,
        "schema_path": None,
        "api_format": "gemini",
        "model": "gemini-2.5-flash",
        "base_url": None,
        "api_key_env": "GEMINI_API_KEY",
        "max_output_tokens": 100,
        "thinking_level": "low",
        "media_resolution": "medium",
        "concurrency": 2,
        "retry_count": 1,
        "strict_schema": False,
    }
    values.update(changes)
    from genmaster.app.recipes import RecipeDefinition

    identity = {
        name: values.pop(name) for name in ["workspace_root", "project_name", "recipe_name"]
    }
    return CreateRecipeRequest(**identity, definition=RecipeDefinition(**values))  # type: ignore[arg-type]


def test_create_show_list_and_form_context_are_complete(tmp_path: Path) -> None:
    from genmaster.app.recipes import (
        create_recipe,
        list_recipes,
        load_recipe_form_context,
        show_recipe,
    )

    workspace = _workspace_with_project(tmp_path)
    created = create_recipe(_create_request(tmp_path, workspace))

    assert show_recipe(workspace, "demo", "summary") == created
    assert created.config.input.selected_fields == ["title", "body"]
    assert created.config.input.attachment_path_fields == ["attachment"]
    assert created.config.generation.media_resolution == "medium"
    assert created.asset_files == ["system_prompt.txt"]
    assert list_recipes(workspace, "demo")[0].recipe_name == "summary"

    context = load_recipe_form_context(workspace, "demo", "summary")
    assert context.source_headers == ["title", "body", "attachment"]
    assert [row["title"] for row in context.preview_rows] == ["A", "B", "C", "D"]
    assert context.recipe == created
    assert "Summarize the row" not in repr(created)


def test_create_recipe_persists_strict_schema_and_all_generation_settings(
    tmp_path: Path,
) -> None:
    from genmaster.app.recipes import create_recipe

    workspace = _workspace_with_project(tmp_path)
    schema = tmp_path / "schema.json"
    schema.write_text(
        json.dumps(
            {
                "type": "object",
                "properties": {"summary": {"type": "string"}},
                "required": ["summary"],
                "additionalProperties": False,
            }
        )
    )
    view = create_recipe(
        _create_request(
            tmp_path,
            workspace,
            structured_output=True,
            schema_path=schema,
            strict_schema=True,
            api_format="openai-chat",
            base_url="https://example.test/v1",
            api_key_env="EXAMPLE_KEY",
            # The compatible adapter refuses thinking until the shared mapping ships.
            thinking_level=None,
            # Media resolution is Gemini-only.
            media_resolution=None,
        )
    )

    assert view.config.schema_config.structured_output is True
    assert view.config.schema_config.schema_file == "schema.json"
    assert view.config.generation.strict_schema is True
    assert view.config.generation.api_format == "openai-chat"
    assert view.config.generation.base_url == "https://example.test/v1"
    assert view.asset_files == ["schema.json", "system_prompt.txt"]


def test_update_distinguishes_unset_clear_false_zero_and_empty_list(tmp_path: Path) -> None:
    from genmaster.app.recipes import UpdateRecipeRequest, create_recipe, update_recipe

    workspace = _workspace_with_project(tmp_path)
    initial = create_recipe(_create_request(tmp_path, workspace))

    preserved = update_recipe(
        UpdateRecipeRequest(
            workspace_root=workspace,
            project_name="demo",
            recipe_name="summary",
            selected_fields=["title"],
        )
    )
    cleared = update_recipe(
        UpdateRecipeRequest(
            workspace_root=workspace,
            project_name="demo",
            recipe_name="summary",
            attachment_path_fields=[],
            base_url=None,
            max_output_tokens=None,
            thinking_level=None,
            media_resolution=None,
            retry_count=0,
            strict_schema=False,
        )
    )

    assert preserved.config.generation.max_output_tokens == 100
    assert preserved.config.generation == initial.config.generation
    assert preserved.config.input.selected_fields == ["title"]
    assert cleared.config.input.attachment_path_fields == []
    assert cleared.config.generation.max_output_tokens is None
    assert cleared.config.generation.thinking_level is None
    assert cleared.config.generation.media_resolution is None
    assert cleared.config.generation.retry_count == 0


def test_every_update_field_defaults_to_the_unset_sentinel(tmp_path: Path) -> None:
    from dataclasses import fields

    from genmaster.app.recipes import UNSET, UpdateRecipeRequest

    request = UpdateRecipeRequest(tmp_path, "demo", "summary")
    patch_fields = fields(UpdateRecipeRequest)[3:]

    assert patch_fields
    assert all(getattr(request, field.name) is UNSET for field in patch_fields)


def test_create_update_and_duplicate_enforce_distinct_existence_rules(tmp_path: Path) -> None:
    from genmaster.app.errors import AppError
    from genmaster.app.recipes import (
        DuplicateRecipeRequest,
        UpdateRecipeRequest,
        create_recipe,
        duplicate_recipe,
        update_recipe,
    )

    workspace = _workspace_with_project(tmp_path)
    create_recipe(_create_request(tmp_path, workspace))

    with pytest.raises(AppError) as create_error:
        create_recipe(_create_request(tmp_path, workspace))
    with pytest.raises(AppError) as update_error:
        update_recipe(
            UpdateRecipeRequest(workspace, "demo", "missing", selected_fields=[])
        )

    duplicated = duplicate_recipe(
        DuplicateRecipeRequest(workspace, "demo", "summary", "copy")
    )
    with pytest.raises(AppError) as duplicate_error:
        duplicate_recipe(DuplicateRecipeRequest(workspace, "demo", "summary", "copy"))

    assert create_error.value.code == "recipe_already_exists"
    assert update_error.value.code == "recipe_not_found"
    assert duplicated.recipe_name == "copy"
    assert duplicate_error.value.code == "recipe_already_exists"


def test_recipe_validation_errors_are_typed_and_do_not_create_assets(tmp_path: Path) -> None:
    from genmaster.app.errors import AppError
    from genmaster.app.recipes import create_recipe

    workspace = _workspace_with_project(tmp_path)
    missing_prompt = tmp_path / "missing.txt"

    with pytest.raises(AppError) as error:
        create_recipe(
            _create_request(tmp_path, workspace, prompt_paths=[missing_prompt])
        )

    assert error.value.code == "invalid_request"
    assert not (workspace / "projects/demo/recipes/summary").exists()


def test_invalid_recipe_name_is_a_typed_request_error(tmp_path: Path) -> None:
    from genmaster.app.errors import AppError
    from genmaster.app.recipes import create_recipe

    workspace = _workspace_with_project(tmp_path)

    with pytest.raises(AppError) as error:
        create_recipe(_create_request(tmp_path, workspace, recipe_name="../escape"))

    assert error.value.code == "invalid_request"


def test_create_openai_recipe_persists_extra_body(tmp_path: Path) -> None:
    from genmaster.app.recipes import create_recipe

    workspace = _workspace_with_project(tmp_path)
    view = create_recipe(
        _create_request(
            tmp_path,
            workspace,
            api_format="openai-responses",
            model="gpt-5.6",
            media_resolution=None,
            extra_body={"service_tier": "flex"},
        )
    )

    assert view.config.generation.api_format == "openai-responses"
    assert view.config.generation.extra_body == {"service_tier": "flex"}


@pytest.mark.parametrize(
    ("overrides", "match"),
    [
        ({"api_format": "openai-responses", "model": "gpt-5.6"}, None),
        (
            {
                "api_format": "openai-responses",
                "model": "gpt-5.6",
                "base_url": "https://proxy.example.test/v1",
            },
            None,
        ),
        (
            {
                "api_format": "openai-responses",
                "model": "gpt-5.6",
                "extra_body": {"model": "gpt-5.5"},
            },
            "model",
        ),
    ],
)
def test_create_recipe_validates_openai_format_settings(
    tmp_path: Path, overrides: dict, match: str | None
) -> None:
    from genmaster.app.errors import AppError
    from genmaster.app.recipes import create_recipe

    workspace = _workspace_with_project(tmp_path)
    # media_resolution defaults to a value only the gemini format can carry.
    request_overrides = {"media_resolution": None, **overrides}

    if match is None:
        view = create_recipe(_create_request(tmp_path, workspace, **request_overrides))
        assert view.config.generation.api_format == "openai-responses"
        return

    with pytest.raises(AppError) as error:
        create_recipe(_create_request(tmp_path, workspace, **request_overrides))

    assert error.value.code == "invalid_request"
    assert match in error.value.message
    assert not (workspace / "projects/demo/recipes/summary").exists()


def test_create_recipe_accepts_gemini_extras(tmp_path: Path) -> None:
    from genmaster.app.recipes import create_recipe

    workspace = _workspace_with_project(tmp_path)

    view = create_recipe(
        _create_request(
            tmp_path,
            workspace,
            api_format="gemini",
            media_resolution=None,
            extra_body={"generation_config": {"temperature": 0.2}},
        )
    )

    assert view.config.generation.api_format == "gemini"
    assert view.config.generation.extra_body == {
        "generation_config": {"temperature": 0.2}
    }
