"""Strict current-recipe parsing: unknown keys fail; demoted keys get their own remedy.

recipe.yaml is the current-authoring surface, so load_recipe_config refuses keys
GenMaster does not own instead of silently dropping them. Frozen run configs are the
historical reader's business and stay lenient (covered in tests/runs).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from genmaster.app.errors import AppError


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _write_recipe(recipe_root: Path, *, generation_lines: list[str] | None = None) -> Path:
    return _write_text(
        recipe_root / "recipe.yaml",
        "\n".join(
            [
                "recipe:",
                "  name: summary",
                "input:",
                "  selected_fields: [title]",
                "prompt:",
                "  mode: default",
                "  system_prompt_file: system_prompt.txt",
                "schema:",
                "  structured_output: false",
                "generation:",
                "  api_format: gemini",
                "  model: gemini-3.8-flash",
                *(generation_lines or []),
            ]
        )
        + "\n",
    )


def _project_with_recipe(tmp_path: Path) -> Path:
    from genmaster.project.service import RecipeUpsertRequest
    from tests._projects import create_project_with_recipe

    source_csv = _write_text(tmp_path / "external/source.csv", "title\nAlpha\n")
    system_prompt = _write_text(tmp_path / "external/system.txt", "Summarize each row.")
    project_root = tmp_path / "genmaster" / "projects" / "demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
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
    return project_root


def test_load_recipe_config_refuses_an_unknown_generation_key(tmp_path: Path) -> None:
    from genmaster.project.service import load_recipe_config

    _write_recipe(
        tmp_path / "recipes/summary", generation_lines=["  temperaturre: 0.4"]
    )

    with pytest.raises(ValueError, match="Unknown generation key") as exc_info:
        load_recipe_config(tmp_path, "summary")

    assert "temperaturre" in str(exc_info.value)
    assert "docs/cli-reference.md" in str(exc_info.value)


def test_load_recipe_config_refuses_an_unknown_top_level_section(tmp_path: Path) -> None:
    from genmaster.project.service import load_recipe_config

    recipe_file = _write_recipe(tmp_path / "recipes/summary")
    recipe_file.write_text(recipe_file.read_text() + "generatoin:\n  model: oops\n")

    with pytest.raises(ValueError, match="Unknown section") as exc_info:
        load_recipe_config(tmp_path, "summary")

    assert "generatoin" in str(exc_info.value)


def test_load_recipe_config_refuses_an_unknown_input_key(tmp_path: Path) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.project.service import load_recipe_config

    recipe_file = _write_recipe(tmp_path / "recipes/summary")
    payload = read_yaml_file(recipe_file)
    payload["input"]["selected_field"] = ["title"]
    atomic_write_yaml(recipe_file, payload)

    with pytest.raises(ValueError, match="Unknown input key"):
        load_recipe_config(tmp_path, "summary")


@pytest.mark.parametrize("key", ["seed", "cache_enabled", "cache_ttl_seconds"])
def test_load_recipe_config_gives_demoted_keys_the_moved_remedy(
    tmp_path: Path, key: str
) -> None:
    from genmaster.project.service import load_recipe_config

    value = {"seed": "7", "cache_enabled": "true", "cache_ttl_seconds": "1800"}[key]
    _write_recipe(tmp_path / "recipes/summary", generation_lines=[f"  {key}: {value}"])

    with pytest.raises(ValueError, match="moved to generation.extra_body") as exc_info:
        load_recipe_config(tmp_path, "summary")

    message = str(exc_info.value)
    assert key in message
    assert "Unknown" not in message
    assert "docs/cli-reference.md" in str(exc_info.value)


def test_legacy_singular_attachment_key_requires_explicit_conversion(tmp_path: Path) -> None:
    """Current authoring refuses the retired key rather than reinterpreting it."""

    from genmaster.project.service import load_recipe_config

    recipe_file = _write_recipe(tmp_path / "recipes/summary")
    text = recipe_file.read_text().replace(
        "  selected_fields: [title]",
        "  selected_fields: [title]\n  attachment_path_field: attachment",
    )
    recipe_file.write_text(text)

    with pytest.raises(ValueError, match="attachment_path_field"):
        load_recipe_config(tmp_path, "summary")


def test_an_unknown_key_fails_recipe_update_without_writing(tmp_path: Path) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe

    project_root = _project_with_recipe(tmp_path)
    recipe_file = project_root / "recipes/summary/recipe.yaml"
    payload = read_yaml_file(recipe_file)
    payload["generation"]["temperature"] = 0.4
    atomic_write_yaml(recipe_file, payload)
    before = recipe_file.read_bytes()

    with pytest.raises(ValueError, match="Unknown generation key"):
        create_or_update_recipe(
            project_root,
            RecipeUpsertRequest(
                api_key_env="GEMINI_API_KEY",
                recipe_name="summary",
                prompt_mode="default",
                prompt_paths=[project_root / "recipes/summary/system_prompt.txt"],
                selected_fields=["title"],
                structured_output=False,
                model="gemini-3.7-pro",
            ),
        )

    assert recipe_file.read_bytes() == before


def test_a_demoted_key_fails_recipe_update_with_the_moved_remedy(tmp_path: Path) -> None:
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe

    project_root = _project_with_recipe(tmp_path)
    recipe_file = project_root / "recipes/summary/recipe.yaml"
    payload = read_yaml_file(recipe_file)
    payload["generation"]["seed"] = 7
    atomic_write_yaml(recipe_file, payload)
    before = recipe_file.read_bytes()

    with pytest.raises(ValueError, match="moved to generation.extra_body"):
        create_or_update_recipe(
            project_root,
            RecipeUpsertRequest(
                api_key_env="GEMINI_API_KEY",
                recipe_name="summary",
                prompt_mode="default",
                prompt_paths=[project_root / "recipes/summary/system_prompt.txt"],
                selected_fields=["title"],
                structured_output=False,
                model="gemini-3.7-pro",
            ),
        )

    assert recipe_file.read_bytes() == before


def test_a_demoted_key_fails_new_run_planning_with_the_moved_remedy(tmp_path: Path) -> None:
    from genmaster.app.runs import StartRunRequest, plan_run_start
    from genmaster.project.paths import atomic_write_yaml, read_yaml_file

    project_root = _project_with_recipe(tmp_path)
    recipe_file = project_root / "recipes/summary/recipe.yaml"
    payload = read_yaml_file(recipe_file)
    payload["generation"]["cache_ttl_seconds"] = 1800
    atomic_write_yaml(recipe_file, payload)

    with pytest.raises(AppError, match="moved to generation.extra_body"):
        plan_run_start(
            StartRunRequest(
                workspace_root=tmp_path / "genmaster", project_name="demo", recipe_name="summary"
            )
        )

    assert not (project_root / "runs").exists() or not list((project_root / "runs").iterdir())


def test_duplicate_recipe_refuses_a_semantically_invalid_source(tmp_path: Path) -> None:
    """Duplicate routes through the same validator: a hand-edited refusal propagates."""

    from genmaster.project.paths import atomic_write_yaml, read_yaml_file
    from genmaster.project.service import (
        duplicate_recipe,
    )

    project_root = _project_with_recipe(tmp_path)
    recipe_file = project_root / "recipes/summary/recipe.yaml"
    payload = read_yaml_file(recipe_file)
    payload["generation"]["api_format"] = "openai-responses"
    payload["generation"]["media_resolution"] = "high"
    atomic_write_yaml(recipe_file, payload)

    with pytest.raises(ValueError, match="media_resolution"):
        duplicate_recipe(project_root, source_recipe_name="summary", target_recipe_name="copy")

    assert not (project_root / "recipes/copy").exists()


def test_create_or_update_recipe_still_saves_a_clean_recipe(tmp_path: Path) -> None:
    from genmaster.project.service import (
        RecipeUpsertRequest,
        create_or_update_recipe,
        load_recipe_config,
    )

    project_root = _project_with_recipe(tmp_path)
    create_or_update_recipe(
        project_root,
        RecipeUpsertRequest(
            api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[project_root / "recipes/summary/system_prompt.txt"],
            selected_fields=["title"],
            structured_output=False,
            model="gemini-3.7-pro",
        ),
    )

    assert load_recipe_config(project_root, "summary").generation.model == "gemini-3.7-pro"
