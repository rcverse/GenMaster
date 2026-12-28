"""Guided recipe input collection over the recipe app interface."""

from __future__ import annotations

from collections.abc import Callable, Collection
from pathlib import Path
from typing import cast

from genmaster.app import recipes
from genmaster.app.errors import RECIPE_NOT_FOUND, AppError
from genmaster.app.recipes import RecipeDefinition, RecipeGenerationConfig
from genmaster.cli import interaction, page
from genmaster.cli.context import InvocationContext
from genmaster.cli.page import Page
from genmaster.cli.views import (
    render_changes,
    render_recipe_prompt_changes,
    render_recipe_request_review,
    render_result,
)
from genmaster.types import ApiFormat, PromptMode, SchemaMode

# Sentinel choice value for the open-string curated controls (thinking level, media
# resolution): suggestions are hints, and this entry takes a custom value as free text.
_CUSTOM_VALUE = "__custom_value__"


def collect_recipe_request(
    context: InvocationContext,
    project: str,
    name: str,
    *,
    form: recipes.RecipeFormContext | None = None,
) -> recipes.CreateRecipeRequest | None:
    """Collect one complete recipe request and return None on cancellation."""
    form = form or recipes.load_recipe_form_context(context.workspace_root, project, None)
    existing = form.recipe
    page.heading("Recipe")
    prompt_mode = cast(
        PromptMode,
        interaction.select_one(
            "Prompt mode",
            [
                interaction.ChoiceItem("default", "Default"),
                interaction.ChoiceItem("customized", "Customized"),
            ],
            default=existing.config.prompt.mode if existing else "default",
        ),
    )
    keep_prompts = bool(
        existing
        and prompt_mode == existing.config.prompt.mode
        and interaction.confirm("Keep the current prompt files?", default=True)
    )
    if keep_prompts and existing is not None:
        prompt_paths = _existing_prompt_paths(existing)
    else:
        prompt_paths = _collect_prompt_paths(
            prompt_mode,
            existing if existing and existing.config.prompt.mode == prompt_mode else None,
        )
    fields, attachments = _choose_input_columns(
        form,
        list(existing.config.input.selected_fields) if existing else [],
        list(existing.config.input.attachment_path_fields) if existing else [],
    )
    provider_options_field = _select_options_field(
        form.source_headers,
        existing.config.input.provider_options_field if existing else None,
    )
    # The format is asked first: every later generation question is one the chosen
    # format actually handles.
    current_generation = existing.config.generation if existing else RecipeGenerationConfig()
    customize_generation = existing is not None or interaction.confirm(
        "Customize generation settings?", default=False, fact="Customized settings"
    )
    api_format = current_generation.api_format
    if customize_generation:
        api_format = interaction.select_one(
            "API format",
            [
                interaction.ChoiceItem("gemini", "Gemini"),
                interaction.ChoiceItem("openai-responses", "OpenAI Responses"),
                interaction.ChoiceItem("openai-chat", "OpenAI Chat Completions"),
            ],
            default=api_format,
        )
    structured = interaction.confirm(
        "Structured output?",
        default=existing.config.schema_config.structured_output if existing else False,
        fact="Structured output",
    )
    schema_mode = cast(
        SchemaMode,
        existing.config.schema_config.schema_mode if existing else "schema-in-request",
    )
    schema_path: Path | None = None
    strict = False
    if structured:
        schema_mode = cast(
            SchemaMode,
            interaction.select_one(
                "Schema mode",
                [
                    interaction.ChoiceItem("schema-in-request", "Schema in request"),
                    interaction.ChoiceItem("schema-in-prompt", "Schema in prompt"),
                ],
                default=schema_mode,
            ),
        )
        keep_schema = bool(
            existing
            and existing.config.schema_config.schema_file
            and interaction.confirm("Keep the current schema file?", default=True)
        )
        schema_path = (
            _existing_schema_path(existing)
            if keep_schema and existing is not None
            else _schema_file("Schema file")
        )
        if (
            schema_mode == "schema-in-request"
            and "strict_schema" in recipes.handled_curated_controls(cast(ApiFormat, api_format))
        ):
            strict = interaction.confirm(
                "Request strict schema enforcement?",
                default=existing.config.generation.strict_schema if existing else False,
            )
    model = current_generation.model if api_format == current_generation.api_format else ""
    base_url = current_generation.base_url
    api_key_env = current_generation.api_key_env
    max_output_tokens = current_generation.max_output_tokens
    thinking = current_generation.thinking_level
    media = current_generation.media_resolution
    concurrency = current_generation.concurrency
    retry_count = current_generation.retry_count
    timeout_seconds = current_generation.timeout_seconds
    if customize_generation:
        page.heading("Model")
        handled = recipes.handled_curated_controls(cast(ApiFormat, api_format))
        model = _model_choice(model)
        if recipes.format_allows_base_url(cast(ApiFormat, api_format)):
            base_url = _base_url(base_url)
        max_output_tokens = _prompt_optional_number(
            "Max output tokens", max_output_tokens, minimum=1
        )
        if "thinking_level" in handled:
            thinking = _select_open_control_value(
                "Thinking level",
                recipes.suggested_control_values(cast(ApiFormat, api_format), "thinking_level"),
                current=thinking,
            )
        if "media_resolution" in handled:
            media = _select_open_control_value(
                "Media resolution",
                recipes.suggested_control_values(cast(ApiFormat, api_format), "media_resolution"),
                current=media,
            )
        concurrency = interaction.input_number("Concurrency", default=concurrency, minimum=1)
        retry_count = interaction.input_number("Retry count", default=retry_count, minimum=0)
        timeout_seconds = interaction.input_number(
            "Seconds to wait for each response", default=timeout_seconds, minimum=1,
            fact="Seconds to wait",
            maximum=recipes.MAX_TIMEOUT_SECONDS,
        )
    else:
        page.heading("Model")
    local = recipes.on_this_computer(base_url)
    api_key_env = (
        interaction.input_text(
            "Which environment variable holds its key?"
            + (" None is needed on this computer." if local else ""),
            default=api_key_env
            or ("" if local else recipes.suggested_key_variable(cast(ApiFormat, api_format))),
            fact="API key variable",
        ).strip()
        or None
    )
    request = recipes.CreateRecipeRequest(
        workspace_root=context.workspace_root,
        project_name=project,
        recipe_name=name,
        definition=RecipeDefinition(
            prompt_mode=prompt_mode,
            prompt_paths=prompt_paths,
            selected_fields=fields,
            attachment_path_fields=attachments,
            provider_options_field=provider_options_field,
            structured_output=structured,
            schema_path=schema_path,
            schema_mode=schema_mode,
            api_format=cast("ApiFormat", api_format),
            model=model,
            base_url=base_url,
            api_key_env=api_key_env,
            max_output_tokens=max_output_tokens,
            thinking_level=thinking,
            media_resolution=media,
            concurrency=concurrency,
            retry_count=retry_count,
            timeout_seconds=timeout_seconds,
            strict_schema=strict,
        ),
    )
    render_recipe_request_review(request)
    if not interaction.confirm("Save this recipe?", default=True):
        page.warn("Recipe setup cancelled.")
        return None
    return request


def configure_recipe(context: InvocationContext, project: str, name: str) -> None:
    """Create a missing recipe or edit one selected section."""
    page.answers_beside(len("Wait for each response"))
    try:
        form = recipes.load_recipe_form_context(context.workspace_root, project, name)
    except AppError as error:
        if error.code != RECIPE_NOT_FOUND:
            raise
        form = recipes.load_recipe_form_context(context.workspace_root, project, None)
    existing = form.recipe
    if existing is None:
        told = f"A new recipe {name} for project {project}. Nothing is saved before the end."
        Page("Recipe", told).show()
        request = collect_recipe_request(context, project, name, form=form)
        if request is None:
            return
        _show_saved(recipes.create_recipe(request))
        return
    current = f"Recipe {name} of project {project}, as it is."
    render_result(existing, title="Recipe settings", said=(current, "plain"))
    section = interaction.select_one(
        "Which part do you want to change?",
        [
            interaction.ChoiceItem("prompt", "Prompt and columns"),
            interaction.ChoiceItem("schema", "Structured output"),
            interaction.ChoiceItem("generation", "Generation"),
        ],
        fact="Settings",
    )
    request, changes = _recipe_section_request(context, form, section)
    if not changes:
        page.warn("No settings selected; nothing changed.")
        return
    if section == "prompt":
        render_recipe_prompt_changes(request, changes)
    else:
        render_changes(changes, kind="Recipe")
    if not interaction.confirm("Save recipe changes?", default=True):
        page.warn("Recipe configuration unchanged.")
        return
    _show_saved(recipes.update_recipe(request))


def _show_saved(result: recipes.RecipeView) -> None:
    saved = f"Recipe {result.recipe_name} is saved in project {result.project_name}."
    render_result(result, title="Recipe", said=(saved, "success"))


def _recipe_section_request(context, form, section):
    existing = form.recipe
    if existing is None:
        raise ValueError("Existing recipe required.")
    config = existing.config
    updates: dict[str, object] = {}
    changes: dict[str, tuple[object, object]] = {}
    if section == "prompt":
        labels = [
            ("prompt_mode", "Prompt mode"),
            ("prompt_instructions", "System prompt file" if config.prompt.mode == "customized"
             else "Prompt file"),
            ("prompt_user", "User prompt file" if config.prompt.mode == "customized"
             else "User suffix file"),
            ("selected_fields", "Columns to send"),
            ("attachment_path_fields", "Attachment columns"),
            ("provider_options_field", "Extra settings column"),
        ]
        selected = _selected_recipe_fields(labels)
        if "prompt_mode" in selected:
            value = interaction.select_one(
                "Prompt mode",
                [
                    interaction.ChoiceItem("default", "Default"),
                    interaction.ChoiceItem("customized", "Customized"),
                ],
                default=config.prompt.mode,
            )
            updates["prompt_mode"] = value
            changes["Prompt mode"] = (config.prompt.mode, value)
        mode = updates.get("prompt_mode", config.prompt.mode)
        if mode != config.prompt.mode:
            paths = _collect_prompt_paths(cast(PromptMode, mode))
            updates["prompt_paths"] = paths
            instructions = paths[0] if mode == "default" else (
                paths[1] if len(paths) > 1 else None)
            user = paths[0] if mode == "customized" else (paths[1] if len(paths) > 1 else None)
            old_instructions = (existing.recipe_root / config.prompt.system_prompt_file
                                if config.prompt.system_prompt_file else None)
            old_user_name = config.prompt.prompt_file or config.prompt.user_suffix_file
            old_user = existing.recipe_root / old_user_name if old_user_name else None
            changes["System prompt file" if mode == "customized" else "Prompt file"] = (
                old_instructions, instructions)
            changes["User prompt file" if mode == "customized" else "User suffix file"] = (
                old_user, user)
        else:
            known = [existing.recipe_root / name for name in existing.asset_files]
            for key, filename, label, required in (
                ("prompt_instructions", config.prompt.system_prompt_file,
                 "System prompt file" if mode == "customized" else "Prompt file",
                 mode == "default"),
                ("prompt_user", config.prompt.prompt_file if mode == "customized"
                 else config.prompt.user_suffix_file,
                 "User prompt file" if mode == "customized" else "User suffix file",
                 mode == "customized"),
            ):
                if key not in selected:
                    continue
                current = existing.recipe_root / filename if filename else None
                value = _choose_prompt_asset(label, current, required=required, known=known)
                if value != current:
                    updates[key] = value
                    changes[label] = (current, value)
        ask = selected & {"selected_fields", "attachment_path_fields"}
        if ask:
            fields, attachments = _choose_input_columns(
                form,
                list(config.input.selected_fields),
                list(config.input.attachment_path_fields),
                ask=ask,
            )
            if "selected_fields" in ask:
                updates["selected_fields"] = fields
                changes["Columns to send"] = (config.input.selected_fields, fields)
            if "attachment_path_fields" in ask:
                updates["attachment_path_fields"] = attachments
                changes["Attachment columns"] = (config.input.attachment_path_fields, attachments)
        if "provider_options_field" in selected:
            value = _select_options_field(form.source_headers, config.input.provider_options_field)
            updates["provider_options_field"] = value
            changes["Extra settings column"] = (
                config.input.provider_options_field,
                value,
            )
    elif section == "schema":
        selected = _selected_recipe_fields(
            [
                ("structured_output", "Structured output"),
                ("schema_path", "Schema file"),
                ("schema_mode", "Schema mode"),
                ("strict_schema", "Strict schema"),
            ]
        )
        if "structured_output" in selected:
            value = _boolean("Structured output", config.schema_config.structured_output)
            updates["structured_output"] = value
            changes["Structured output"] = (config.schema_config.structured_output, value)
        if "schema_path" in selected:
            value = _optional_path(
                "Schema file",
                _existing_schema_path(existing) if config.schema_config.schema_file else None,
            )
            updates["schema_path"] = value
            changes["Schema file"] = (config.schema_config.schema_file, value)
        if "schema_mode" in selected:
            value = cast(
                SchemaMode,
                interaction.select_one(
                    "Schema mode",
                    [
                        interaction.ChoiceItem("schema-in-request", "Schema in request"),
                        interaction.ChoiceItem("schema-in-prompt", "Schema in prompt"),
                    ],
                    default=config.schema_config.schema_mode,
                ),
            )
            updates["schema_mode"] = value
            changes["Schema mode"] = (config.schema_config.schema_mode, value)
        if "strict_schema" in selected:
            value = _boolean("Strict schema", config.generation.strict_schema)
            updates["strict_schema"] = value
            changes["Strict schema"] = (config.generation.strict_schema, value)
    else:
        updates, changes = _generation_updates(config.generation)
    request = recipes.UpdateRecipeRequest(
        context.workspace_root,
        existing.project_name,
        existing.recipe_name,
        **updates,  # type: ignore[arg-type]
    )
    return request, changes


def _generation_updates(current):
    # The section editor offers only the curated controls the recipe's current format
    # handles; switching api_format re-checks the merged result at save.
    handled = recipes.handled_curated_controls(current.api_format)
    fields = [
        ("api_format", "API format"),
        ("model", "Model"),
        ("api_key_env", "API key variable"),
        ("max_output_tokens", "Max output tokens"),
        ("concurrency", "Concurrency"),
        ("retry_count", "Retry count"),
        ("timeout_seconds", "Seconds to wait for each response"),
    ]
    if recipes.format_allows_base_url(current.api_format):
        fields.insert(2, ("base_url", "Base URL"))
    if "thinking_level" in handled:
        fields.insert(-3, ("thinking_level", "Thinking level"))
    if "media_resolution" in handled:
        fields.insert(-3, ("media_resolution", "Media resolution"))
    selected = _selected_recipe_fields(fields)
    labels = dict(fields)
    updates: dict[str, object] = {}
    changes: dict[str, tuple[object, object]] = {}
    if "api_format" in selected:
        value = interaction.select_one(
            "API format",
            [interaction.ChoiceItem(item, item)
             for item in ("gemini", "openai-responses", "openai-chat")],
            default=current.api_format,
        )
        updates["api_format"] = value
        changes["API format"] = (current.api_format, value)
        if value != current.api_format:
            selected.add("model")
            for name, label in (("base_url", "Base URL"), ("api_key_env", "API key variable")):
                if getattr(current, name) is not None:
                    selected.add(name)
                    labels[name] = f"{label} for {value}"
    # Open-string controls: per-format suggestions plus a custom entry, not a closed set.
    open_controls = {"thinking_level", "media_resolution"}
    optional = {
        "base_url",
        "api_key_env",
        "max_output_tokens",
        "thinking_level",
        "media_resolution",
    }
    numeric = {"max_output_tokens", "concurrency", "retry_count", "timeout_seconds"}
    for field in [value for value, _ in fields if value in selected]:
        if field == "api_format":
            continue
        old = getattr(current, field)
        if field in open_controls:
            value = _optional_open_control(
                labels[field],
                old,
                recipes.suggested_control_values(current.api_format, field),
            )
        elif field == "model":
            same_format = updates.get("api_format", current.api_format) == current.api_format
            value = _model_choice(old if same_format else "")
        elif field in numeric:
            value = (
                _optional_number(labels[field], old)
                if field in optional
                else interaction.input_number(
                    labels[field], default=old, minimum=0 if field == "retry_count" else 1,
                    maximum=recipes.MAX_TIMEOUT_SECONDS if field == "timeout_seconds" else None,
                    fact="Seconds to wait" if field == "timeout_seconds" else None,
                )
            )
        elif field == "api_key_env":
            local = recipes.on_this_computer(
                cast("str | None", updates.get("base_url", current.base_url))
            )
            value = (
                _optional_text(labels[field], old) if local
                else _key_variable_text(labels[field], old)
            )
        elif field in optional:
            value = _optional_text(labels[field], old)
        else:
            value = interaction.input_text(labels[field], default=old)
        updates[field] = value
        changes[labels[field]] = (old, value)
    return updates, changes


def _base_url(current: str | None) -> str | None:
    typed = interaction.input_text(
        "What is the base URL? Empty is the service's own.", default=current or "", fact=""
    ).strip()
    page.answer("Base URL", typed or "the service's own")
    return typed or None


def _model_choice(default: str) -> str:
    return interaction.input_text(
        "Model", default=default,
        validate=lambda value: None if value.strip() else "Enter a model for this API format.",
    )


def _choose_input_columns(
    form: recipes.RecipeFormContext,
    fields: list[str],
    attachments: list[str],
    *,
    ask: Collection[str] = ("selected_fields", "attachment_path_fields"),
) -> tuple[list[str], list[str]]:
    """Ask what each row sends until it is something: columns, files or both."""

    while True:
        if "selected_fields" in ask:
            fields = interaction.choose_csv_fields(
                form.source_headers, form.preview_rows, fields, fact=""
            )
        if "attachment_path_fields" in ask:
            choices = [
                interaction.ChoiceItem(header, header, enabled=header in attachments)
                for header in form.source_headers
            ]
            attachments = interaction.select_many(
                "Which columns hold files to attach?",
                choices,
                min_count=0,
                fact="",
                instruction=f"{interaction.how_to_tick(choices, 'columns')}",
            )
        if fields or attachments:
            for key, label, chosen in (
                ("selected_fields", "Columns to send", fields),
                ("attachment_path_fields", "Attachment columns", attachments),
            ):
                if key in ask:
                    page.answer(label, ", ".join(map(page.named, chosen)) or "None")
            return fields, attachments
        page.warn("Choose at least one column to send or one column of files.")


def _select_options_field(headers: list[str], current: str | None) -> str | None:
    """Choose at most one per-row provider options column, with an explicit "none".

    The saved value stays preselected so an operator who edits an unrelated input field
    does not silently drop a column someone else configured — and a column that has since
    disappeared from the CSV is not offered as a default.
    """

    value = interaction.select_one(
        "Extra settings column",
        [
            interaction.ChoiceItem("", "None"),
            *[interaction.ChoiceItem(header, header) for header in headers],
        ],
        default=current if current in headers else "",
    )
    return value or None


def _selected_recipe_fields(values):
    return set(
        interaction.select_many(
            "Which settings?",
            [interaction.ChoiceItem(value, label, enabled=False) for value, label in values],
            min_count=0,
            fact="To change",
        )
    )


def _boolean(label: str, current: bool) -> bool:
    return (
        interaction.select_one(
            label,
            [interaction.ChoiceItem("on", "On"), interaction.ChoiceItem("off", "Off")],
            default="on" if current else "off",
        )
        == "on"
    )


def _optional_action(label: str, *, default: str = "change") -> str:
    action = interaction.select_one(
        f"{label}: keep, change or clear it?",
        [
            interaction.ChoiceItem("keep", "Keep current"),
            interaction.ChoiceItem("change", "Change"),
            interaction.ChoiceItem("clear", "Clear"),
        ],
        default=default,
        fact="",
    )
    if action != "change":
        page.answer(label, "Keep current" if action == "keep" else "Not set")
    return action


def _optional_text(label: str, current):
    action = _optional_action(label)
    if action == "keep":
        return current
    if action == "clear":
        return None
    return interaction.input_text(label, default=current or "").strip() or None


def _key_variable_text(label: str, current):
    """Keep or change the API key variable; away from this computer it cannot be cleared."""

    action = interaction.select_one(
        f"{label}: keep or change it?",
        [
            interaction.ChoiceItem("keep", "Keep current"),
            interaction.ChoiceItem("change", "Change"),
        ],
        default="keep",
        fact="",
    )
    if action == "keep":
        page.answer(label, "Keep current")
        return current
    return interaction.input_text(
        label,
        default=current or "",
        validate=lambda value: None if value.strip() else "Enter a key variable name.",
    ).strip()


def _optional_number(label: str, current):
    action = _optional_action(label)
    if action == "keep":
        return current
    if action == "clear":
        return None
    return interaction.input_number(label, default=current or 1, minimum=0)


def _optional_open_control(label: str, current, suggestions: tuple[str, ...]):
    """Keep/clear/change an open-string control; change offers suggestions + custom."""

    action = _optional_action(label)
    if action == "keep":
        return current
    if action == "clear":
        return None
    choices = [interaction.ChoiceItem(value, value) for value in suggestions]
    choices.append(interaction.ChoiceItem(_CUSTOM_VALUE, "Custom value…"))
    value = interaction.select_one(
        label,
        choices,
        default=current if current in suggestions else _CUSTOM_VALUE,
        fact="",
    )
    if value != _CUSTOM_VALUE:
        page.answer(label, value)
    if value != _CUSTOM_VALUE:
        return value
    return _custom_control_value(label, current=current)


def _select_open_control_value(label: str, suggestions: tuple[str, ...], *, current):
    """Offer omission ("Use model default"), the format's suggestions, and custom text."""

    choices = [interaction.ChoiceItem("", "Use model default")]
    choices += [interaction.ChoiceItem(value, value) for value in suggestions]
    choices.append(interaction.ChoiceItem(_CUSTOM_VALUE, "Custom value…"))
    if current is None:
        default = ""
    else:
        default = current if current in suggestions else _CUSTOM_VALUE
    value = interaction.select_one(label, choices, default=default, fact="")
    if value != _CUSTOM_VALUE:
        page.answer(label, value or "Use model default")
        return value or None
    return _custom_control_value(label, current=current)


def _custom_control_value(label: str, *, current) -> str:
    return interaction.input_text(
        label,
        default=current or "",
        validate=lambda text: None if text.strip() else "Enter a value.",
    ).strip()


def _optional_path(label: str, current: Path | None):
    action = _optional_action(label)
    if action == "keep":
        return current
    if action == "clear":
        return None
    return _schema_file(label)


def _prompt_optional_number(label: str, current: int | None, *, minimum: int) -> int | None:
    action = _optional_action(label, default="keep" if current is not None else "clear")
    if action == "keep":
        return current
    if action == "clear":
        return None
    return interaction.input_number(
        label, default=current if current is not None else minimum, minimum=minimum
    )


def _existing_prompt_paths(value: recipes.RecipeView) -> list[Path]:
    prompt = value.config.prompt
    filenames = (
        [prompt.system_prompt_file, prompt.user_suffix_file]
        if prompt.mode == "default"
        else [prompt.prompt_file, prompt.system_prompt_file]
    )
    return [value.recipe_root / filename for filename in filenames if filename is not None]


def _existing_schema_path(value: recipes.RecipeView) -> Path:
    filename = value.config.schema_config.schema_file
    if filename is None:
        raise ValueError("The existing recipe has no schema file.")
    return value.recipe_root / filename


def _choose_prompt_asset(
    label: str, current: Path | None, *, required: bool, known: list[Path],
) -> Path | None:
    if current is not None:
        choices = [interaction.ChoiceItem("keep", "Keep current file"),
                   interaction.ChoiceItem("replace", "Replace file")]
        if not required:
            choices.append(interaction.ChoiceItem("clear", "Clear file"))
        action = interaction.select_one(label, choices, default="keep", fact="")
        if action == "keep":
            page.answer(label, "Keep current file")
            return current
        if action == "clear":
            page.answer(label, "Not set")
            return None
    elif not required and not interaction.confirm(f"Add {label.lower()}?", default=False):
        return None
    path = _accepted_file(
        lambda: interaction.select_prompt_file(label, known_paths=known, fact=""),
        recipes.check_prompt_file,
    )
    page.answer(label, page.named(path.name))
    return path


def _schema_file(label: str) -> Path:
    path = _accepted_file(
        lambda: interaction.select_schema_file(label, fact=""), recipes.check_schema_file
    )
    page.answer(label, page.named(path.name))
    return path


def _accepted_file(ask: Callable[[], Path], refuse: Callable[[Path], None]) -> Path:
    def check(path: Path) -> Path:
        refuse(path)
        return path

    return interaction.until_accepted(ask, check)


def _collect_prompt_paths(
    mode: PromptMode, existing: recipes.RecipeView | None = None,
) -> list[Path]:
    known = [existing.recipe_root / name for name in existing.asset_files] if existing else []
    prompt = existing.config.prompt if existing else None
    instructions = (
        existing.recipe_root / prompt.system_prompt_file
        if existing and prompt and prompt.system_prompt_file else None
    )
    user_name = prompt.prompt_file if prompt and mode == "customized" else (
        prompt.user_suffix_file if prompt else None)
    user = existing.recipe_root / user_name if existing and user_name else None
    if mode == "default":
        instructions = _choose_prompt_asset(
            "Prompt file", instructions, required=True, known=known)
        user = _choose_prompt_asset("User suffix file", user, required=False, known=known)
    else:
        user = _choose_prompt_asset("User prompt file", user, required=True, known=known)
        instructions = _choose_prompt_asset(
            "System prompt file", instructions, required=False, known=known)
    return recipes.prompt_paths_for_roles(mode, instructions, user)
