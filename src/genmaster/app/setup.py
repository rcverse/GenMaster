"""The first project in one go: what guided setup chooses, checks and saves."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, cast
from urllib.parse import urlsplit

from genmaster.app import plans, projects, recipes, runs
from genmaster.app.recipes import RecipeDefinition
from genmaster.errors import GenerationConfigError
from genmaster.file_input import ATTACHMENT_COLUMN, scan_folder_rows
from genmaster.project.models import ProjectExportConfig, RecipeGenerationConfig
from genmaster.project.paths import ProjectPaths
from genmaster.project.service import check_answer_columns
from genmaster.prompts import validate_prompt_assets
from genmaster.providers.registry import check_endpoint
from genmaster.schema import answer_columns, load_and_validate_schema
from genmaster.table_input import TableContent
from genmaster.types import ApiFormat

RECIPE_NAME = "default"
PREVIEW_ROWS = 5


@dataclass(frozen=True)
class SetupChoices:
    """Everything setup asked, and what it chose by itself."""

    workspace_root: Path
    project_name: str
    source: Path
    # Which rows: a table that was read, or a folder with one row for each file.
    table: TableContent | None
    recursive: bool
    row_count: int
    # Typed text, or a file that holds it.
    prompt: str | Path
    fields: list[str]
    # A schema made from a typed list, a schema file, or None for free text.
    schema: dict[str, Any] | Path | None
    api_format: ApiFormat
    model: str
    base_url: str | None
    api_key_env: str | None
    concurrency: int = 5
    thinking_level: str | None = None
    # Stored in the project when given.
    api_key: str | None = field(default=None, repr=False)

    @property
    def generation(self) -> RecipeGenerationConfig:
        return RecipeGenerationConfig(
            api_format=self.api_format,
            model=self.model,
            base_url=self.base_url,
            api_key_env=self.api_key_env,
            concurrency=self.concurrency,
            thinking_level=self.thinking_level,
        )


def free_project_name(workspace_root: Path, source: Path) -> str:
    """A name from the user's file or folder, with a number when a project has it."""

    resolved = source.expanduser().resolve()
    base = resolved.name if resolved.is_dir() else resolved.stem
    # A name that starts with a dash would read as an option in every later command.
    base = base.strip().lstrip("-").strip() or "project"
    taken = workspace_root / "projects"
    name, number = base, 2
    while (taken / name).exists():
        name, number = f"{base}-{number}", number + 1
    return name


def count_files(folder: Path) -> tuple[int, int]:
    """The files a project would take from this folder, and from its subfolders as well."""

    here, all_of_them = (
        len(scan_folder_rows(folder, recursive=recursive)) for recursive in (False, True)
    )
    return here, all_of_them


def address_problem(address: str, api_format: ApiFormat) -> str | None:
    """Why requests cannot go to this address, for a prompt to say at once."""

    if not address.strip():
        return "Enter the address."
    try:
        check_endpoint(RecipeGenerationConfig(api_format=api_format, base_url=address.strip()))
    except GenerationConfigError as error:
        return str(error)
    return None


def suggested_key_name(address: str) -> str:
    """A variable for one service's key, from its address: api.example.com, EXAMPLE_API_KEY."""

    labels = (urlsplit(address).hostname or "").split(".")
    label = labels[-2] if len(labels) > 1 else labels[0]
    word = re.sub(r"[^A-Z0-9]+", "_", label.upper()).strip("_")
    return f"{word}_API_KEY" if word[:1].isalpha() else "SERVICE_API_KEY"


def check_prompt_file(path: Path) -> None:
    """Refuse a prompt file that a recipe would refuse, or that says nothing."""

    validate_prompt_assets("default", [path])
    if not path.read_text(encoding="utf-8").strip():
        raise ValueError(f"{path.name} is empty.")


def check_free_text(headers: list[str]) -> None:
    """Refuse free text when the table has the column that it would fill."""

    [column] = answer_columns(None)
    if column in headers:
        raise ValueError(
            f"Your table already has a column named {column}, which free text would fill. Rename "
            "that column in your file, or choose another kind of answer."
        )


def address_has_path(address: str) -> bool:
    return bool(urlsplit(address).path.strip("/"))


def check_schema_file(path: Path, headers: list[str]) -> None:
    """Refuse a schema file that a recipe, or this table's export, would refuse."""

    schema = load_and_validate_schema(path)
    check_answer_columns(
        answer_columns(schema), ProjectExportConfig(), headers=headers, project=None
    )


def key_is_in_shell(choices: SetupChoices) -> bool:
    """Whether the recipe's key is there already; a new project has no file to look in."""

    return projects.credential_source(choices.generation, env_path=None) == "environment"


def save_setup(choices: SetupChoices) -> runs.ProductionRunPlan:
    """Save the project, its default recipe and its key, then the preview of its first rows."""

    with TemporaryDirectory() as folder:
        definition = _definition(choices, Path(folder))
        headers = choices.table.headers if choices.table else ["id", ATTACHMENT_COLUMN]
        # Everything that can be refused is refused before the first write.
        recipes.admit_recipe(definition, RECIPE_NAME, headers)
        created = projects.create_project(
            projects.CreateProjectRequest(
                workspace_root=choices.workspace_root,
                project_name=choices.project_name,
                data_path=choices.source,
                recursive=choices.recursive,
                content=choices.table,
            )
        )
        recipes.create_recipe(
            recipes.CreateRecipeRequest(
                choices.workspace_root, choices.project_name, RECIPE_NAME, definition
            )
        )
    projects.update_project(
        projects.UpdateProjectRequest(
            choices.workspace_root, choices.project_name, default_recipe=RECIPE_NAME
        )
    )
    if choices.api_key and choices.api_key_env:
        projects.store_project_api_key(
            choices.workspace_root, choices.project_name, choices.api_key_env, choices.api_key
        )
    # A folder is read again when the project is made, and may hold more files by then.
    rows = created.scanned_file_count or choices.row_count
    plan = runs.plan_run_start(
        runs.StartRunRequest(
            choices.workspace_root, choices.project_name, RECIPE_NAME,
            PREVIEW_ROWS if rows > PREVIEW_ROWS else None,
        )
    )
    return cast(runs.ProductionRunPlan, plans.save_preview(plan))


def saved_so_far(workspace_root: Path, project_name: str) -> list[str]:
    """What an interrupted save left on disk, in words."""

    paths = ProjectPaths.for_root(workspace_root / "projects" / project_name)
    found = []
    if paths.project_file.exists():
        found.append(f"project {project_name}")
        if paths.recipe_config_file(RECIPE_NAME).exists():
            found.append(f"recipe {RECIPE_NAME}")
    return found


def _definition(choices: SetupChoices, folder: Path) -> RecipeDefinition:
    prompt = choices.prompt
    if isinstance(prompt, str):
        prompt = folder / "prompt.txt"
        prompt.write_text(f"{choices.prompt}\n", encoding="utf-8")
    schema = choices.schema
    if isinstance(schema, dict):
        text = json.dumps(schema, indent=2, ensure_ascii=False)
        schema = folder / "schema.json"
        schema.write_text(f"{text}\n", encoding="utf-8")
    return RecipeDefinition(
        prompt_mode="default",
        prompt_paths=[prompt],
        selected_fields=choices.fields,
        attachment_path_fields=[] if choices.table else [ATTACHMENT_COLUMN],
        structured_output=schema is not None,
        schema_path=schema,
        api_format=choices.api_format,
        model=choices.model,
        base_url=choices.base_url,
        api_key_env=choices.api_key_env,
        concurrency=choices.concurrency,
        thinking_level=choices.thinking_level,
    )
