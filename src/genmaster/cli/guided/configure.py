"""One-section guided project configuration."""

from __future__ import annotations

from collections.abc import Sequence

from genmaster.app import projects, recipes
from genmaster.app.errors import NEEDS_TERMINAL, AppError
from genmaster.cli import interaction, page
from genmaster.cli.context import InvocationContext
from genmaster.cli.views import render_changes, render_result
from genmaster.suggest import command


def configure_project(
    context: InvocationContext, project: str, *, section: str | None = None
) -> None:
    """Edit exactly one project configuration section, then exit."""
    page.answers_beside(len("Default sample set"))
    view = projects.show_project(context.workspace_root, project)
    current = f"The settings of project {view.project_name}, as they are."
    render_result(view, title="Project settings", said=(current, "plain"))
    section = section or interaction.select_one(
        "Which settings do you want to change?",
        [
            interaction.ChoiceItem("defaults", "Defaults"),
            interaction.ChoiceItem("export", "Export"),
            interaction.ChoiceItem("logging", "Logging"),
            interaction.ChoiceItem("api-key", "API key"),
        ],
        fact="Settings",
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
        page.warn("No settings selected; nothing changed.")
        return
    render_changes(changes, kind="Data")
    if not interaction.confirm("Save project changes?", default=True):
        page.warn("Project configuration unchanged.")
        return
    saved = f"The settings of project {view.project_name} are saved."
    render_result(projects.update_project(request), title="Project", said=(saved, "success"))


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
            "Which source columns should be exported?",
            choices,
            min_count=0,
            fact="Source columns",
            instruction=f"{interaction.how_to_tick(choices, 'columns')}",
        )
        changes["Source columns"] = (config.source_columns, source_columns)
    if "generated_columns" in selected:
        generated_columns = _csv_list(
            interaction.input_text(
                "Which generated columns, with commas between them?",
                default=", ".join(config.generated_columns), fact="Generated columns",
            )
        )
        changes["Generated columns"] = (config.generated_columns, generated_columns)
    if "column_order" in selected:
        column_order = _csv_list(
            interaction.input_text(
                "In which order, with commas between them?",
                default=", ".join(config.column_order), fact="Column order",
            )
        )
        changes["Column order"] = (config.column_order, column_order)
    if "display_names" in selected:
        known = list(dict.fromkeys([*form.source_headers, *config.generated_columns]))
        column = interaction.select_one(
            "Which column gets a display name?",
            [interaction.ChoiceItem(name, name) for name in known]
            + [interaction.ChoiceItem("__other__", "Enter another column")],
            fact="",
        )
        if column == "__other__":
            column = interaction.input_text("What is the column called?", fact="")
        page.answer("Column", column)
        display_names = dict(config.display_names)
        display_names[column] = interaction.input_text(
            "What should the export call it?", default=display_names.get(column, ""),
            fact="Display name",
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
        page.warn("Create a recipe before storing its API key.")
        return
    statuses = {
        name: projects.load_api_key_status(context.workspace_root, view.project_name, name)
        for name in view.recipes
    }
    recipe = (
        interaction.select_one(
            "Which recipe's key?",
            [interaction.ChoiceItem(name, name) for name in view.recipes],
            default=view.config.project.default_recipe or view.recipes[0],
            fact="Recipe",
        )
        if len({status.variable for status in statuses.values()}) > 1
        else view.config.project.default_recipe or view.recipes[0]
    )
    status = statuses[recipe]
    render_result(status, title="API key status")
    if status.variable is None:
        page.say(
            f"Recipe {recipe} sends to an address on this computer and names no key, so it "
            "needs none."
        )
        return
    action = interaction.select_one(
        "What do you want to do with the key?",
        [
            interaction.ChoiceItem("store", "Store key"),
            interaction.ChoiceItem("remove", "Remove project key"),
            interaction.ChoiceItem("cancel", "Cancel"),
        ],
        default="store",
        fact="Key",
    )
    if action == "cancel":
        return
    value = None
    if action == "store":
        value = interaction.input_secret(
            f"What is the value of {status.variable}?", fact=status.variable
        )
        if not value.strip():
            page.warn("No key stored.")
            return
    change = "Remove stored project key" if action == "remove" else "Store masked project key"
    before = "Configured" if status.is_set else "Unset"
    render_changes({"API key": (before, change)}, kind="Model")
    if not interaction.confirm("Apply API key change?", default=False, pays_or_deletes=True):
        page.warn("API key unchanged.")
        return
    if action == "remove":
        result = projects.remove_project_api_key(
            context.workspace_root, view.project_name, status.variable
        )
    else:
        result = projects.store_project_api_key(
            context.workspace_root, view.project_name, status.variable, value or ""
        )
    render_result(result, title="API key updated")


def _fields(values: Sequence[tuple[str, str]]) -> set[str]:
    return set(
        interaction.select_many(
            "Which ones?",
            [interaction.ChoiceItem(value, label, enabled=False) for value, label in values],
            min_count=0,
            fact="To change",
        )
    )


def _known(label: str, current: str, values: Sequence[str]) -> str:
    return interaction.select_one(
        label, [interaction.ChoiceItem(value, value) for value in values], default=current
    )


def _optional_known(label: str, current: str | None, values: Sequence[str]) -> str | None:
    action = interaction.select_one(
        f"{label}: keep, change or clear it?",
        [
            interaction.ChoiceItem("keep", "Keep current"),
            *([interaction.ChoiceItem("change", "Change")] if values else []),
            interaction.ChoiceItem("clear", "Clear"),
        ],
        instruction="" if values else "This project has none to choose yet.",
        default="change" if values else "keep",
        fact="",
    )
    if action == "keep":
        page.answer(label, "Keep current")
        return current
    if action == "clear":
        page.answer(label, "Not set")
        return None
    return _known(label, current if current and current in values else values[0], values)


def _csv_list(value: str) -> list[str]:
    return [item.strip() for item in value.split(",") if item.strip()]
