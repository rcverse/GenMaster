"""Fixture construction through project scaffolding and recipe authoring."""

from dataclasses import replace
from pathlib import Path
from shutil import copy2

from genmaster.csv_input import load_source_rows, read_csv_headers
from genmaster.file_input import ATTACHMENT_COLUMN, FOLDER_SOURCE_FIELDS, scan_folder_rows
from genmaster.project.service import (
    ProjectScaffoldRequest,
    RecipeUpsertRequest,
    create_or_update_recipe,
    scaffold_project,
    update_project_settings,
)


def create_project_with_recipe(
    *,
    project_root: Path,
    project_name: str,
    source_csv: Path,
    recipe: RecipeUpsertRequest,
    recursive: bool = False,
) -> int | None:
    """Build test data at a chosen root and explicitly select its default recipe."""
    folder = source_csv.is_dir()
    rows = (
        scan_folder_rows(source_csv, recursive=recursive)
        if folder else load_source_rows(source_csv)
    )
    headers = FOLDER_SOURCE_FIELDS if folder else read_csv_headers(source_csv)
    scaffold_project(ProjectScaffoldRequest(project_root, project_name, headers, rows))
    if folder:
        recipe = replace(recipe, attachment_path_fields=[ATTACHMENT_COLUMN])
    else:
        copy2(source_csv, project_root / "inputs/source.csv")
    create_or_update_recipe(project_root, recipe)
    update_project_settings(project_root, default_recipe=recipe.recipe_name)
    return len(rows) if folder else None
