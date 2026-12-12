"""S6 extras admission at the real recipe-save owner."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from genmaster.errors import GenerationConfigError
from genmaster.project.service import RecipeUpsertRequest, create_or_update_recipe
from genmaster.types import ApiFormat, SchemaMode
from tests._projects import create_project_with_recipe


def _write_text(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)
    return path


def _project(tmp_path: Path) -> tuple[Path, Path]:
    source_csv = _write_text(tmp_path / "external/source.csv", "title\nAlpha\n")
    prompt = _write_text(tmp_path / "external/system.txt", "Summarize.")
    project_root = tmp_path / "genmaster/projects/demo"
    create_project_with_recipe(
        project_root=project_root,
        project_name="demo",
        source_csv=source_csv,
        recipe=RecipeUpsertRequest(
                   api_key_env="GEMINI_API_KEY",
            recipe_name="summary",
            prompt_mode="default",
            prompt_paths=[prompt],
            selected_fields=["title"],
            structured_output=False,
        ),
    )
    return project_root, prompt


def _recipe(prompt: Path, **overrides: Any) -> RecipeUpsertRequest:
    values: dict[str, Any] = {
        "recipe_name": "blocked",
        "prompt_mode": "default",
        "prompt_paths": [prompt],
        "selected_fields": ["title"],
        "structured_output": False,
        "api_format": "gemini",
        "model": "example-model",
    }
    values.update(overrides)
    return RecipeUpsertRequest(**values)


@pytest.mark.parametrize("api_format", ["gemini", "openai-responses", "openai-chat"])
def test_extra_headers_is_refused_at_save_on_every_format(
    tmp_path: Path, api_format: ApiFormat
) -> None:
    project_root, prompt = _project(tmp_path)

    with pytest.raises(GenerationConfigError) as exc_info:
        create_or_update_recipe(
            project_root,
            _recipe(
                prompt,
                api_format=api_format,
                extra_body={"extra_headers": {"X-Test": "1"}},
            ),
        )

    assert "extra_headers" in str(exc_info.value)
    assert "GenMaster has no header, query or timeout route." in str(exc_info.value)
    assert not (project_root / "recipes/blocked").exists()


@pytest.mark.parametrize(
    ("child", "generation"),
    [
        ("thinking_level", {"thinking_level": "low"}),
        ("max_output_tokens", {"max_output_tokens": 64}),
    ],
)
def test_equal_value_curated_collisions_are_refused_at_save(
    tmp_path: Path, child: str, generation: dict[str, Any]
) -> None:
    project_root, prompt = _project(tmp_path)
    value: Any = "low" if child == "thinking_level" else 64

    with pytest.raises(GenerationConfigError) as exc_info:
        create_or_update_recipe(
            project_root,
            _recipe(
                prompt,
                **generation,
                extra_body={"generation_config": {child: value}},
            ),
        )

    assert f"generation_config.{child}" in str(exc_info.value)
    assert not (project_root / "recipes/blocked").exists()


@pytest.mark.parametrize("schema_mode", ["schema-in-request", "schema-in-prompt"])
def test_gemini_schema_through_extras_is_refused_at_save_in_both_modes(
    tmp_path: Path, schema_mode: SchemaMode
) -> None:
    project_root, prompt = _project(tmp_path)
    schema_path = _write_text(
        tmp_path / "external/schema.json",
        '{"type":"object","properties":{"answer":{"type":"string"}}}',
    )

    with pytest.raises(GenerationConfigError) as exc_info:
        create_or_update_recipe(
            project_root,
            _recipe(
                prompt,
                structured_output=True,
                schema_mode=schema_mode,
                schema_path=schema_path,
                extra_body={
                    "response_format": [
                        {
                            "type": "text",
                            "mime_type": "application/json",
                            "schema": {"type": "object"},
                        }
                    ]
                },
            ),
        )

    assert "response_format" in str(exc_info.value)
    assert not (project_root / "recipes/blocked").exists()
