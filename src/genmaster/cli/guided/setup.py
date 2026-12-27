"""Guided first project: six questions, then the preview of the first rows."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from shutil import get_terminal_size
from typing import Any, cast

import typer

from genmaster.app import projects
from genmaster.app import setup as first_project
from genmaster.app.errors import SHEET_REQUIRED, AppError
from genmaster.app.recipes import DEFAULT_MODEL, on_this_computer
from genmaster.app.setup import SetupChoices
from genmaster.cli import interaction, page
from genmaster.cli.context import InvocationContext
from genmaster.cli.page import NextStep, Page
from genmaster.cli.views import render_plan
from genmaster.suggest import command
from genmaster.table_input import TableContent
from genmaster.types import ApiFormat

LOCAL_ADDRESS = "http://localhost:11434/v1"
_FOLDER = "__folder__"


def run_setup(context: InvocationContext) -> None:
    """Ask everything, save it at once, and end with the command that sends the first rows."""

    Page("Setup", "Six questions, then a preview of your first five rows.").note(
        "Setup sends nothing."
    ).facts("Files", [("Workspace", context.workspace_root)]).show()
    page.answers_beside(len("Comes back"))
    projects.refuse_lookalike_workspace(context.workspace_root)
    try:
        choices = _ask(context.workspace_root)
        _show_choices(choices)
        agreed = interaction.confirm("Save this setup?", default=True)
    except typer.Exit:
        _nothing_saved()
        raise
    if not agreed:
        _nothing_saved()
        return
    try:
        plan = first_project.save_setup(choices)
    except Exception:
        _show_saved_so_far(choices)
        raise
    render_plan(plan, title="Run preview")
    _show_ending(choices, plan.invocation_job_count, str(plan.execution_line))


def _ask(workspace_root: Path) -> SetupChoices:
    page.heading("Data")
    source, table, recursive, row_count = _ask_data()
    page.heading("Recipe")
    prompt = _ask_prompt("file" if table is None else "row")
    if table:
        fields = _ask_columns(table)
    else:
        fields = []
        page.answer("Sends", "each file")
    choices = SetupChoices(
        workspace_root=workspace_root,
        project_name=first_project.free_project_name(workspace_root, source),
        source=source,
        table=table,
        recursive=recursive,
        row_count=row_count,
        prompt=prompt,
        fields=fields,
        schema=_ask_response(table.headers if table else projects.FOLDER_SOURCE_FIELDS),
        **_ask_model(),
    )
    return replace(choices, api_key=_ask_key(choices))


def _until_accepted(ask: Callable[[], Any], check: Callable[[Any], Any]) -> Any:
    """Ask again, with the reason, while the check refuses the answer."""

    while True:
        given = ask()  # Outside the try: a prompt that cannot be shown ends setup.
        try:
            return check(given)
        except (ValueError, OSError) as error:
            page.warn(str(error))


def _ask_data() -> tuple[Path, TableContent | None, bool, int]:
    def ask() -> Path:
        chosen = interaction.select_table_file(
            "Where is your data?",
            step="1 of 6",
            fact="",
            extra=interaction.ChoiceItem(_FOLDER, "A folder", "one row for each file in it"),
        )
        if chosen == Path(_FOLDER):
            return interaction.select_existing_folder("Which folder?", fact="")
        return chosen

    def read(path: Path) -> tuple[Path, TableContent | None, bool, int]:
        path = path.expanduser()
        if path.is_dir():
            here, everywhere = first_project.count_files(path)
            recursive = everywhere > here and interaction.confirm(
                f"Include its subfolders? They hold {everywhere - here} more.",
                default=not here,
            )
            if not (rows := everywhere if recursive else here):
                raise ValueError(f"There are no files to use in {path.name}.")
            return path, None, recursive, rows
        try:
            table = projects.open_table(path, None)
        except AppError as error:
            if error.code != SHEET_REQUIRED:
                raise
            table = projects.open_table(path, interaction.choose_sheet(error))
        if not table.rows:
            raise ValueError(f"{path.name} has no rows.")
        return path, table, False, len(table.rows)

    source, table, recursive, rows = _until_accepted(ask, read)
    found = f"{rows} {'row' if rows == 1 else 'rows'}"
    found += f", with the columns {', '.join(table.headers)}" if table else ", one for each file"
    page.answer("File" if table else "Folder", source.name, found)
    if table and (hidden := _hidden_in_excel(table)):
        page.say(hidden)
    return source, table, recursive, rows


def _hidden_in_excel(table: TableContent) -> str | None:
    counts = ((table.found.hidden_rows, "row"), (table.found.hidden_columns, "column"))
    named = [f"{count} {noun}{'' if count == 1 else 's'}" for count, noun in counts if count]
    if not named:
        return None
    verb = "is" if sum(count for count, _ in counts) == 1 else "are"
    return (
        f"Excel hides {' and '.join(named)}, which {verb} included. To leave rows out, stop here "
        "with Ctrl-C and delete them from a copy of the file."
    )


def _ask_prompt(unit: str) -> str | Path:
    question = f"What should the model do with each {unit}?"
    how = interaction.select_one(
        "Where is your prompt?",
        [
            interaction.ChoiceItem("type", "Type or paste it here"),
            interaction.ChoiceItem("file", "Use a text file"),
        ],
        step="2 of 6",
        fact="",
    )
    if how == "type":
        return interaction.input_text(
            question,
            validate=lambda text: None if text.strip() else "Type what the model should do.",
            step="2 of 6",
            fact="Prompt",
        ).strip()

    def check(path: Path) -> Path:
        first_project.check_prompt_file(path)
        return path

    path = _until_accepted(
        lambda: interaction.select_prompt_file("Which text file?", fact=""), check
    )
    page.answer("Prompt", path.name)
    return path


def terminal_width() -> int:
    return get_terminal_size().columns


def _ask_columns(table: TableContent) -> list[str]:
    first = table.rows[0]
    labels = {name: name for name in table.headers}
    # The list cuts a line at the edge of the terminal, and survey questions often start alike.
    if max(map(len, labels)) > terminal_width() - 10:
        labels = {name: f"{number}. {name}" for number, name in enumerate(labels, start=1)}
        page.say("Your columns in full:")
        for label in labels.values():
            page.say(label)
    choices = [
        interaction.ChoiceItem(name, label, _short(first[name]), enabled=False, example=True)
        for name, label in labels.items()
    ]
    return interaction.select_many(
        "Which columns should the model read?",
        choices,
        step="3 of 6",
        fact="Columns",
        instruction=f"{interaction.how_to_tick(choices, 'a column')} "
        "The others stay in your table and are not sent.",
    )


def _short(value: str) -> str:
    line = " ".join(value.split())
    return line if len(line) <= 48 else f"{line[:47]}…"


def _ask_response(headers: list[str]) -> Path | None:
    def possible(kind: str) -> str:
        if kind == "text":
            first_project.check_free_text(headers)
        return kind

    kind = _until_accepted(_ask_kind, possible)
    if kind == "text":
        page.answer("Comes back", "Free text")
        return None

    def check(path: Path) -> Path:
        first_project.check_schema_file(path, headers)
        return path

    path = _until_accepted(
        lambda: interaction.select_schema_file("Which schema file?", fact=""), check
    )
    page.answer("Comes back", f"Structured output, {path.name}")
    return path


def _ask_kind() -> str:
    return interaction.select_one(
        "What should come back?",
        [
            interaction.ChoiceItem("text", "Free text"),
            interaction.ChoiceItem(
                "schema", "Structured output", "the columns in a JSON Schema file"
            ),
        ],
        step="4 of 6",
        fact="",
    )


def _ask_model() -> dict[str, Any]:
    page.heading("Model")
    service = interaction.select_one(
        "Which model should answer?",
        [
            interaction.ChoiceItem("gemini", "Google Gemini", "needs a key"),
            interaction.ChoiceItem("openai", "OpenAI", "needs a key"),
            interaction.ChoiceItem(
                "local", "A model on this computer", "such as one in Ollama; no key"
            ),
            interaction.ChoiceItem("other", "Another service", "that takes OpenAI's format"),
        ],
        step="5 of 6",
        fact="Service",
    )
    if service == "gemini":
        return dict(
            api_format="gemini", model=_model_name(DEFAULT_MODEL), base_url=None,
            api_key_env="GEMINI_API_KEY",
        )
    if service == "openai":
        return dict(
            api_format="openai-responses", model=_model_name(), base_url=None,
            api_key_env="OPENAI_API_KEY",
        )
    api_format: ApiFormat = "openai-chat"
    if service == "local":
        address = interaction.input_text(
            "What is its address?", default=LOCAL_ADDRESS, validate=_local_address_problem,
            fact="",
        ).strip()
    else:
        address = interaction.input_text(
            "What is its address, such as https://api.example.com/v1?",
            validate=lambda text: first_project.address_problem(text, api_format),
            fact="",
        ).strip()
        api_format = cast(
            ApiFormat,
            interaction.select_one(
                "Which format does it take?",
                [
                    interaction.ChoiceItem("openai-chat", "Chat Completions", "the usual one"),
                    interaction.ChoiceItem("openai-responses", "Responses"),
                ],
                fact="Format",
            ),
        )
    if not first_project.address_has_path(address) and interaction.confirm(
        "Most services need /v1 at the end. Add it?", default=True
    ):
        address = f"{address.rstrip('/')}/v1"
    page.answer("Address", address)
    model = _model_name()
    if on_this_computer(address):
        # A model here answers a few requests at once at most; the others would wait in line.
        # A small one that thinks first can take minutes over a row, and run out of room.
        return dict(
            api_format=api_format, model=model, base_url=address, api_key_env=None, concurrency=1,
            thinking_level="none" if service == "local" else None,
        )
    name = interaction.input_text(
        "What should its key be called?", default=first_project.suggested_key_name(address),
        validate=_key_name_problem, fact="Key name",
    ).strip()
    return dict(api_format=api_format, model=model, base_url=address, api_key_env=name)


def _model_name(default: str = "") -> str:
    return interaction.input_text(
        "What is the model called?", default=default,
        validate=lambda text: None if text.strip() else "Enter the name your service uses.",
        fact="Model",
    ).strip()


def _local_address_problem(text: str) -> str | None:
    if problem := first_project.address_problem(text, "openai-chat"):
        return problem
    if not on_this_computer(text.strip()):
        return "This address is on another computer: press Ctrl-C and choose Another service."
    return None


def _key_name_problem(text: str) -> str | None:
    name = text.strip()
    if name.isascii() and name.isidentifier() and name.isupper():
        return None
    return "Capitals, digits and _ only, such as EXAMPLE_API_KEY. The key itself comes next."


def _ask_key(choices: SetupChoices) -> str | None:
    if choices.api_key_env is None:
        page.answer("Key", "None needed", "The address is on this computer.")
        return None
    if first_project.key_is_in_shell(choices):
        page.answer("Key", f"{choices.api_key_env}, from your shell")
        return None
    service = choices.base_url or _service(choices)
    typed = interaction.input_secret(
        f"What is your key for {service}?",
        keys="It stays hidden. Leave it empty to add it later.",
        step="6 of 6",
        fact="",
    ).strip()
    name = choices.api_key_env
    kept = f"to be stored in this project as {name}" if typed else f"None yet; add {name} later"
    page.answer("Key", kept)
    return typed or None


def _service(choices: SetupChoices) -> str:
    return "Google Gemini" if choices.api_format == "gemini" else "OpenAI"


def _show_choices(choices: SetupChoices) -> None:
    """What is saved beside the answers, which stand above it on the page."""

    chosen: list[page.Fact] = [
        ("Project", choices.project_name),
        ("Recipe", first_project.RECIPE_NAME),
        ("Speed", f"{choices.concurrency} at a time"),
        ("Retries", f"up to {choices.generation.retry_count}, only when it is safe"),
        ("Waits", f"up to {choices.generation.timeout_seconds} seconds for a response"),
    ]
    if choices.thinking_level == "none":
        chosen.append(("Thinking", "off, so that a small model answers sooner"))
    Page("Your setup", "Nothing is saved yet.").note(
        "Setup would save your answers above. The names and the pace are GenMaster's own choice."
    ).facts("Run", chosen).next(
        [
            NextStep(
                "To change any of this later, or to use a template",
                command("recipe", "configure", choices.project_name, first_project.RECIPE_NAME),
            ),
            NextStep(
                "For an empty table or one with named columns",
                command("project", "create", "--help"),
            ),
        ],
        title="Not asked here",
    ).show()


def _nothing_saved() -> None:
    page.warn("Nothing was saved, and nothing was sent.")


def _show_saved_so_far(choices: SetupChoices) -> None:
    saved = first_project.saved_so_far(choices.workspace_root, choices.project_name)
    if not saved:
        _nothing_saved()
        return
    Page(
        "Setup",
        f"Setup stopped. Saved: {' and '.join(saved)}. Nothing was sent.",
        "warning",
    ).next(
        [
            NextStep(
                "Finish the recipe",
                command("recipe", "configure", choices.project_name, first_project.RECIPE_NAME),
            )
        ]
    ).show()


def _show_ending(choices: SetupChoices, count: int, apply_line: str) -> None:
    part = Page("Setup", "Saved. Nothing has been sent.", "success")
    if choices.api_key_env and not choices.api_key and not first_project.key_is_in_shell(choices):
        part.next(
            [
                NextStep(
                    f"No key was found for {choices.api_key_env}. Store it first",
                    command(
                        "project", "configure", choices.project_name, "--section", "api-key"
                    ),
                )
            ],
            title="Your key",
        )
    rows = "this row" if count == 1 else f"these {count} rows"
    charge = (
        "Any charge depends on the program at that address."
        if on_this_computer(choices.base_url)
        else "Your provider may charge for them."
    )
    told = f"To send {rows} to {choices.base_url or _service(choices)}, run this. {charge}"
    part.next([NextStep(told, apply_line)], title=f"Send {rows}").show()
