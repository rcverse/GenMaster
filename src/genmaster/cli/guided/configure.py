"""One-section guided project configuration."""

from __future__ import annotations

from collections.abc import Sequence

from genmaster.app import projects, recipes
from genmaster.app.errors import NEEDS_TERMINAL, AppError
from genmaster.cli import interaction
from genmaster.cli.context import InvocationContext
from genmaster.cli.present import HumanScreen, KvGroup
from genmaster.cli.views import render_result
from genmaster.suggest import command


def configure_project(
    context: InvocationContext, project: str, *, section: str | None = None
) -> None:
    """Edit exactly one project configuration section, then exit."""
    HumanScreen("GenMaster · Project Configure").note(f"Project: {project}").render()
    view = projects.show_project(context.workspace_root, project)
    render_result(view, title="Current project", screen=HumanScreen.inline())
    section = section or interaction.select_one(
        "Section",
        [
            interaction.ChoiceItem("defaults", "Defaults"),
            interaction.ChoiceItem("export", "Export"),
            interaction.ChoiceItem("logging", "Logging"),
            interaction.ChoiceItem("api-key", "API key"),
        ],
    )
    if section == "api-key":
        _configure_api_key(context, view)
        return
    form = recipes.load_recipe_form_context(context.workspace_root, project, None)
    if section == "defaults":
        request, changes = _project_defaults(context, view, form)
    elif section == "export":
        request, changes = _project_export(context, view, form)
    else:
        request, changes = _project_logging(context, view)
    if not changes:
        HumanScreen.inline().warning("No settings selected; nothing changed.").render()
        return
    HumanScreen.inline().review(
        [KvGroup("Changes", [(label, new) for label, (_, new) in changes.items()])],
        changes,
    ).render()
    if not interaction.confirm("Save project changes?", default=True):
        HumanScreen.inline().warning("Project configuration unchanged.").render()
        return
    render_result(
        projects.update_project(request), title="Project updated", screen=HumanScreen.inline()
    )


def _project_defaults(context, view, form):
    config = view.config.project
    selected = _fields(
        [
            ("default_recipe", "Default recipe"),
            ("default_sample_set", "Default sample set"),
            ("recipe_field", "Recipe column"),
        ]
    )
    default_recipe = default_sample_set = recipe_field = projects.UNSET
    changes: dict[str, tuple[object, object]] = {}
    if "default_recipe" in selected:
        default_recipe = _optional_known("Default recipe", config.default_recipe, view.recipes)
        changes["Default recipe"] = (config.default_recipe, default_recipe)
    if "default_sample_set" in selected:
        default_sample_set = _optional_known(
            "Default sample set", config.default_sample_set, view.sample_sets
        )
        changes["Default sample set"] = (config.default_sample_set, default_sample_set)
    if "recipe_field" in selected:
        recipe_field = _optional_known("Recipe column", config.recipe_field, form.source_headers)
        changes["Recipe column"] = (config.recipe_field, recipe_field)
    return projects.UpdateProjectRequest(
        context.workspace_root,
        view.project_name,
        default_recipe=default_recipe,
        default_sample_set=default_sample_set,
        recipe_field=recipe_field,
    ), changes


def _project_export(context, view, form):
    config = view.config.export
    selected = _fields(
        [
            ("source_columns", "Source columns"),
            ("generated_columns", "Generated columns"),
            ("column_order", "Column order"),
            ("display_names", "Display names"),
        ]
    )
    source_columns = generated_columns = column_order = display_names = projects.UNSET
    changes: dict[str, tuple[object, object]] = {}
    if "source_columns" in selected:
        choices = [
            interaction.ChoiceItem(name, name, enabled=name in config.source_columns)
            for name in form.source_headers
        ]
        source_columns = interaction.select_many(
            "Source columns",
            choices,
            min_count=0,
            instruction=f"\n{interaction.how_to_tick(choices, 'columns')}",
        )
        changes["Source columns"] = (config.source_columns, source_columns)
    if "generated_columns" in selected:
        generated_columns = _csv_list(
            interaction.input_text("Generated columns", default=", ".join(config.generated_columns))
        )
        changes["Generated columns"] = (config.generated_columns, generated_columns)
    if "column_order" in selected:
        column_order = _csv_list(
            interaction.input_text("Column order", default=", ".join(config.column_order))
        )
        changes["Column order"] = (config.column_order, column_order)
    if "display_names" in selected:
        known = list(dict.fromkeys([*form.source_headers, *config.generated_columns]))
        column = interaction.select_one(
            "Display-name column",
            [interaction.ChoiceItem(name, name) for name in known]
            + [interaction.ChoiceItem("__other__", "Enter another column")],
        )
        if column == "__other__":
            column = interaction.input_text("Column")
        display_names = dict(config.display_names)
        display_names[column] = interaction.input_text(
            "Display name", default=display_names.get(column, "")
        )
        changes["Display names"] = (config.display_names, display_names)
    return projects.UpdateProjectRequest(
        context.workspace_root,
        view.project_name,
        source_columns=source_columns,
        generated_columns=generated_columns,
        column_order=column_order,
        display_names=display_names,
    ), changes


def _project_logging(context, view):
    config = view.config.logging
    selected = _fields(
        [
            ("console_level", "Console level"),
            ("file_level", "File level"),
            ("file_path", "Log path"),
        ]
    )
    console_level = file_level = file_path = projects.UNSET
    changes: dict[str, tuple[object, object]] = {}
    levels = ["DEBUG", "INFO", "WARNING", "ERROR"]
    if "console_level" in selected:
        console_level = _known("Console level", config.console_level, levels)
        changes["Console level"] = (config.console_level, console_level)
    if "file_level" in selected:
        file_level = _known("File level", config.file_level, levels)
        changes["File level"] = (config.file_level, file_level)
    if "file_path" in selected:
        file_path = interaction.input_text("Log path", default=config.file_path)
        changes["Log path"] = (config.file_path, file_path)
    return projects.UpdateProjectRequest(
        context.workspace_root,
        view.project_name,
        console_level=console_level,
        file_level=file_level,
        file_path=file_path,
    ), changes


def api_key_terminal_refusal(context: InvocationContext, project: str) -> AppError | None:
    """Refuse the API key section when the user's own terminal is unavailable.

    The key is typed by the user and never passed as a flag, so the refusal names the
    terminal command and the two places a key can be set instead.
    """
    if not context.no_input and interaction.stdin_is_interactive():
        return None
    view = projects.show_project(context.workspace_root, project)
    statuses = [
        projects.load_api_key_status(context.workspace_root, view.project_name, name)
        for name in view.recipes
    ]
    named = {status.variable for status in statuses if status.variable}
    if not named:
        return None
    variables = " or ".join(sorted(named))
    return AppError(
        NEEDS_TERMINAL,
        "Storing a key needs the user's own terminal: the key is typed there and never "
        "passed as a flag. In a terminal, run: "
        f"`{command('project', 'configure', project, '--section', 'api-key')}`. "
        f"Or set {variables} in your shell, or add it to "
        f"{statuses[0].env_path}.",
        details={"project": project},
    )


def _configure_api_key(context: InvocationContext, view: projects.ProjectView) -> None:
    if not view.recipes:
        HumanScreen.inline().warning("Create a recipe before storing its API key.").render()
        return
    statuses = {
        name: projects.load_api_key_status(context.workspace_root, view.project_name, name)
        for name in view.recipes
    }
    recipe = (
        interaction.select_one(
            "Recipe",
            [interaction.ChoiceItem(name, name) for name in view.recipes],
            default=view.config.project.default_recipe or view.recipes[0],
        )
        if len({status.variable for status in statuses.values()}) > 1
        else view.config.project.default_recipe or view.recipes[0]
    )
    status = statuses[recipe]
    render_result(status, title="API key status", screen=HumanScreen.inline())
    if status.variable is None:
        HumanScreen.inline().note(
            f"Recipe {recipe} sends to an address on this computer and names no key, so it "
            "needs none."
        ).render()
        return
    action = interaction.select_one(
        "API key action",
        [
            interaction.ChoiceItem("store", "Store key"),
            interaction.ChoiceItem("remove", "Remove project key"),
            interaction.ChoiceItem("cancel", "Cancel"),
        ],
        default="store",
    )
    if action == "cancel":
        return
    value = None
    if action == "store":
        value = interaction.input_secret(status.variable)
        if not value.strip():
            HumanScreen.inline().warning("No key stored.").render()
            return
    change = "Remove stored project key" if action == "remove" else "Store masked project key"
    HumanScreen.inline().review(
        [KvGroup("Changes", [("API key", change)])],
        {"API key": ("Configured" if status.is_set else "Unset", change)},
    ).render()
    if not interaction.confirm("Apply API key change?", default=False):
        HumanScreen.inline().warning("API key unchanged.").render()
        return
    if action == "remove":
        result = projects.remove_project_api_key(
            context.workspace_root, view.project_name, status.variable
        )
    else:
        result = projects.store_project_api_key(
            context.workspace_root, view.project_name, status.variable, value or ""
        )
    render_result(result, title="API key updated", screen=HumanScreen.inline())


def _fields(values: Sequence[tuple[str, str]]) -> set[str]:
    return set(
        interaction.select_many(
            "Settings to change",
            [interaction.ChoiceItem(value, label, enabled=False) for value, label in values],
            min_count=0,
        )
    )


def _known(label: str, current: str, values: Sequence[str]) -> str:
    return interaction.select_one(
        label, [interaction.ChoiceItem(value, value) for value in values], default=current
    )


def _optional_known(label: str, current: str | None, values: Sequence[str]) -> str | None:
    action = interaction.select_one(
        f"{label} action",
        [
            interaction.ChoiceItem("keep", "Keep current"),
            *([interaction.ChoiceItem("change", "Change")] if values else []),
            interaction.ChoiceItem("clear", "Clear"),
        ],
        instruction="" if values else "This project has none to choose yet.",
        default="change" if values else "keep",
    )
    if action == "keep":
        return current
    if action == "clear":
        return None
    return _known(label, current if current and current in values else values[0], values)


def _csv_list(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]
