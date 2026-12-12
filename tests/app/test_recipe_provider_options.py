"""App-level recipe requests: round-trip, preservation and one-update validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.app.test_recipes import _create_request, _workspace_with_project


def _create_options_recipe(tmp_path: Path, workspace: Path):
    from genmaster.app.recipes import create_recipe

    return create_recipe(
        _create_request(
            tmp_path,
            workspace,
            api_format="openai-chat",
            # The compatible adapter refuses thinking until the shared mapping ships.
            thinking_level=None,
            # Media resolution is Gemini-only.
            media_resolution=None,
            provider_options_field="body",
        )
    )


def test_create_recipe_persists_and_duplicates_the_options_field(tmp_path: Path) -> None:
    from genmaster.app.recipes import (
        DuplicateRecipeRequest,
        duplicate_recipe,
        show_recipe,
    )

    workspace = _workspace_with_project(tmp_path)
    created = _create_options_recipe(tmp_path, workspace)

    assert created.config.input.provider_options_field == "body"

    copied = duplicate_recipe(DuplicateRecipeRequest(workspace, "demo", "summary", "copy"))

    assert copied.recipe_name == "copy"
    assert copied.config.input.provider_options_field == "body"
    assert show_recipe(workspace, "demo", "summary").config.input.provider_options_field == (
        "body"
    )


def test_an_unrelated_update_preserves_and_a_clear_update_removes_the_field(
    tmp_path: Path,
) -> None:
    from genmaster.app.recipes import UpdateRecipeRequest, update_recipe

    workspace = _workspace_with_project(tmp_path)
    _create_options_recipe(tmp_path, workspace)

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
            provider_options_field=None,
        )
    )

    assert preserved.config.input.provider_options_field == "body"
    assert preserved.config.input.selected_fields == ["title"]
    assert cleared.config.input.provider_options_field is None


def test_a_format_switch_to_gemini_preserves_the_options_field(tmp_path: Path) -> None:
    """Gemini normal runs support the same options column after a format switch."""

    from genmaster.app.recipes import UpdateRecipeRequest, show_recipe, update_recipe

    workspace = _workspace_with_project(tmp_path)
    _create_options_recipe(tmp_path, workspace)

    update_recipe(
        UpdateRecipeRequest(
            workspace_root=workspace,
            project_name="demo",
            recipe_name="summary",
            api_format="gemini",
            model="example-model",
            api_key_env="GEMINI_API_KEY",
        )
    )

    moved = show_recipe(workspace, "demo", "summary").config
    assert moved.generation.api_format == "gemini"
    assert moved.input.provider_options_field == "body"


def test_create_recipe_accepts_the_options_field_on_gemini(tmp_path: Path) -> None:
    from genmaster.app.recipes import create_recipe

    workspace = _workspace_with_project(tmp_path)

    created = create_recipe(
        _create_request(
            tmp_path,
            workspace,
            api_format="gemini",
            model="example-model",
            provider_options_field="body",
        )
    )

    assert created.config.generation.api_format == "gemini"
    assert created.config.input.provider_options_field == "body"


def test_create_recipe_rejects_a_missing_options_column(tmp_path: Path) -> None:
    from genmaster.app.errors import AppError
    from genmaster.app.recipes import create_recipe

    workspace = _workspace_with_project(tmp_path)

    with pytest.raises(AppError) as error:
        create_recipe(
            _create_request(
                tmp_path,
                workspace,
                api_format="openai-chat",
                provider_options_field="missing_column",
                thinking_level=None,
                media_resolution=None,
            )
        )

    assert error.value.code == "invalid_request"
    assert "missing from the source CSV" in error.value.message
    assert not (workspace / "projects/demo/recipes/summary").exists()
