"""Recipe-level provider options: persistence, preservation, and save-time validation."""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.project.test_service import _write_text


def _create_options_project(tmp_path: Path) -> tuple[Path, Path]:
    """A project whose source CSV has a request_options column to name in a recipe."""

    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(
        tmp_path / "external/source.csv",
        "title,request_options\nAlpha,\n",
    )
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "genmaster/projects/demo-project"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo-project",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=False,
        ),
    )
    return project_root, system_prompt


def _options_update(system_prompt: Path, **overrides: object):
    from genmaster.project.service import RecipeUpsertRequest

    values: dict[str, object] = {
        "recipe_name": "summary",
        "prompt_mode": "default",
        "prompt_paths": [system_prompt],
        "selected_fields": ["title"],
        "structured_output": False,
        "api_format": "openai-chat",
        "model": "example-model",
        "api_key_env": "OPENAI_API_KEY",
        "provider_options_field": "request_options",
    }
    values.update(overrides)
    return RecipeUpsertRequest(**values)  # type: ignore[arg-type]


def test_an_options_field_round_trips_and_survives_an_unrelated_update(tmp_path: Path) -> None:
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
    )

    project_root, system_prompt = _create_options_project(tmp_path)
    create_or_update_recipe(project_root, _options_update(system_prompt))

    assert load_recipe_config(project_root, "summary").input.provider_options_field == (
        "request_options"
    )

    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=False,
            concurrency=2,
        ),
    )
    preserved = load_recipe_config(project_root, "summary")

    assert preserved.input.provider_options_field == "request_options"
    assert preserved.generation.api_format == "openai-chat"
    assert preserved.generation.concurrency == 2


def test_clearing_the_options_field_persists_an_absent_column(tmp_path: Path) -> None:
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
    )

    project_root, system_prompt = _create_options_project(tmp_path)
    create_or_update_recipe(project_root, _options_update(system_prompt))

    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=False,
            provider_options_field=None,
        ),
    )

    assert load_recipe_config(project_root, "summary").input.provider_options_field is None


def test_a_format_switch_to_gemini_preserves_the_merged_options_field(
    tmp_path: Path,
) -> None:
    """The omitted field survives the format switch because Gemini normal runs support it."""

    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
    )

    project_root, system_prompt = _create_options_project(tmp_path)
    create_or_update_recipe(project_root, _options_update(system_prompt))

    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=False,
            api_format="gemini",
            model="example-model",
        ),
    )

    moved = load_recipe_config(project_root, "summary")
    assert moved.generation.api_format == "gemini"
    assert moved.input.provider_options_field == "request_options"

    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=False,
            api_format="gemini",
            model="example-model",
            provider_options_field=None,
        ),
    )
    assert load_recipe_config(project_root, "summary").input.provider_options_field is None


def test_a_switch_to_a_supported_format_and_field_in_one_update_is_accepted(
    tmp_path: Path,
) -> None:
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
    )

    project_root, system_prompt = _create_options_project(tmp_path)

    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[system_prompt],
            selected_fields=["title"],
            structured_output=False,
            api_format="openai-chat",
            model="example-model",
            provider_options_field="request_options",
        ),
    )

    saved = load_recipe_config(project_root, "summary")
    assert saved.generation.api_format == "openai-chat"
    assert saved.input.provider_options_field == "request_options"


def test_naming_an_options_column_the_csv_lacks_is_rejected_at_save(tmp_path: Path) -> None:
    from genmaster.errors import GenerationConfigError
    from genmaster.project.service import create_or_update_recipe, load_recipe_config

    project_root, system_prompt = _create_options_project(tmp_path)

    with pytest.raises(GenerationConfigError, match="missing from the source CSV") as exc_info:
        create_or_update_recipe(
            project_root,
            _options_update(system_prompt, provider_options_field="request_optionz"),
        )

    assert "request_options" in str(exc_info.value)
    # The recipe is not half-written: it keeps its previous value.
    assert load_recipe_config(project_root, "summary").input.provider_options_field is None


def test_a_gemini_recipe_can_configure_an_options_field(tmp_path: Path) -> None:
    from genmaster.project.service import create_or_update_recipe, load_recipe_config

    project_root, system_prompt = _create_options_project(tmp_path)

    create_or_update_recipe(
        project_root, _options_update(system_prompt, api_format="gemini")
    )

    saved = load_recipe_config(project_root, "summary")
    assert saved.generation.api_format == "gemini"
    assert saved.input.provider_options_field == "request_options"


def test_forbidden_recipe_default_extras_are_rejected_regardless_of_the_options_field(
    tmp_path: Path,
) -> None:
    """A row override cannot make an invalid default valid, so the default is checked."""

    from genmaster.errors import GenerationConfigError
    from genmaster.project.service import create_or_update_recipe

    project_root, system_prompt = _create_options_project(tmp_path)

    with pytest.raises(GenerationConfigError, match="stream"):
        create_or_update_recipe(
            project_root,
            _options_update(system_prompt, extra_body={"stream": True}),
        )


def test_duplicating_a_recipe_copies_its_options_field(tmp_path: Path) -> None:
    from genmaster.project.service import (
        create_or_update_recipe,
        duplicate_recipe,
        load_recipe_config,
    )

    project_root, system_prompt = _create_options_project(tmp_path)
    create_or_update_recipe(project_root, _options_update(system_prompt))

    duplicate_recipe(
        project_root,
        source_recipe_name="summary",
        target_recipe_name="summary-copy",
    )

    copied = load_recipe_config(project_root, "summary-copy")
    assert copied.recipe.name == "summary-copy"
    assert copied.input.provider_options_field == "request_options"
