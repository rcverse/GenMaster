from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
import typer

pytestmark = pytest.mark.usefixtures("interactive_terminal")


class FakePrompt:
    def __init__(self, result: object | BaseException) -> None:
        self.result = result

    def execute(self) -> object:
        if isinstance(self.result, BaseException):
            raise self.result
        return self.result

def _refusal(validator: object, text: str) -> str | None:
    """What a prompt's validator says about an answer; None when it accepts it."""
    from prompt_toolkit.document import Document
    from prompt_toolkit.validation import ValidationError, Validator

    from genmaster.cli.interaction import Refusal

    assert isinstance(validator, Validator)
    try:
        validator.validate(Document(text))
    except ValidationError as error:
        assert isinstance(error, Refusal)
        return error.why
    return None


@pytest.mark.parametrize(
    ("factory_name", "invoke"),
    [
        (
            "select",
            lambda interaction: interaction.select_one(
                "Choose", [interaction.ChoiceItem("one", "One")]
            ),
        ),
        (
            "checkbox",
            lambda interaction: interaction.select_many(
                "Choose", [interaction.ChoiceItem("one", "One")]
            ),
        ),
        ("text", lambda interaction: interaction.input_text("Name")),
        ("secret", lambda interaction: interaction.input_secret("Secret")),
        ("confirm", lambda interaction: interaction.confirm("Continue?")),
    ],
)
def test_prompt_primitives_refuse_when_stdin_is_not_interactive(
    monkeypatch: pytest.MonkeyPatch,
    factory_name: str,
    invoke,
) -> None:
    from genmaster.cli import interaction

    monkeypatch.setattr(interaction, "stdin_is_interactive", lambda: False)
    execute_calls: list[str] = []

    class TrackingPrompt(FakePrompt):
        def execute(self) -> object:
            execute_calls.append(factory_name)
            return super().execute()

    monkeypatch.setattr(
        interaction.inquirer,
        factory_name,
        lambda **kwargs: TrackingPrompt(True),
    )

    with pytest.raises(ValueError, match="interactive terminal"):
        invoke(interaction)

    assert execute_calls == []


def test_select_one_returns_selected_value_and_formats_choices(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.cli import interaction

    captured: dict[str, Any] = {}

    def fake_select(**kwargs: object) -> FakePrompt:
        captured.update(kwargs)
        return FakePrompt("detailed")

    monkeypatch.setattr(interaction.inquirer, "select", fake_select)

    result = interaction.select_one(
        "Choose a prompt recipe",
        [
            interaction.ChoiceItem("concise", "Concise", "short summary"),
            interaction.ChoiceItem("detailed", "Detailed"),
        ],
        instruction="Use arrows",
    )

    assert result == "detailed"
    assert captured["message"] == "Choose a prompt recipe"
    assert captured["instruction"] == "\n    Use arrows ↑↓ to move, Enter to choose.\n"
    assert [choice.value for choice in captured["choices"]] == ["concise", "detailed"]
    assert [choice.name for choice in captured["choices"]] == [
        "Concise   short summary",
        "Detailed",
    ]


def test_select_many_requires_minimum_count(monkeypatch: pytest.MonkeyPatch) -> None:
    from genmaster.cli import interaction

    validators: list[object] = []

    def fake_checkbox(**kwargs: object) -> FakePrompt:
        validators.append(kwargs["validate"])
        return FakePrompt(["name", "description"])

    monkeypatch.setattr(interaction.inquirer, "checkbox", fake_checkbox)

    result = interaction.select_many(
        "Fields",
        [
            interaction.ChoiceItem("name", "name"),
            interaction.ChoiceItem("description", "description"),
        ],
        min_count=2,
    )

    validate = validators[0]
    assert callable(validate)
    assert validate(["name"]) == "Choose at least 2 items."
    assert validate(["name", "description"]) is True
    assert result == ["name", "description"]


def test_select_many_reprompts_when_selection_is_below_minimum(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.cli import interaction

    class RepeatingPrompt:
        def __init__(self) -> None:
            self.results = iter([[], ["a"]])
            self.execute_calls = 0

        def execute(self) -> list[str]:
            self.execute_calls += 1
            return next(self.results)

    prompt = RepeatingPrompt()
    warnings: list[str] = []

    monkeypatch.setattr(interaction.inquirer, "checkbox", lambda **kwargs: prompt)
    monkeypatch.setattr(interaction.page, "warn", warnings.append)

    result = interaction.select_many(
        "Fields",
        [interaction.ChoiceItem("a", "A")],
        min_count=1,
    )

    assert result == ["a"]
    assert prompt.execute_calls == 2
    assert warnings == ["Choose at least 1 item."]


def test_eleven_choices_switch_to_fuzzy_controls(monkeypatch: pytest.MonkeyPatch) -> None:
    from genmaster.cli import interaction

    calls: list[dict[str, object]] = []

    def fake_fuzzy(**kwargs: object) -> FakePrompt:
        calls.append(kwargs)
        return FakePrompt(["0"] if kwargs.get("multiselect") else "0")

    monkeypatch.setattr(
        interaction.inquirer,
        "fuzzy",
        fake_fuzzy,
    )
    monkeypatch.setattr(
        interaction.inquirer,
        "select",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("ordinary selector used")),
    )
    monkeypatch.setattr(
        interaction.inquirer,
        "checkbox",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("ordinary checkbox used")),
    )
    choices = [interaction.ChoiceItem(str(index), str(index)) for index in range(11)]

    assert interaction.select_one("Choose", choices) == "0"
    assert interaction.select_many("Choose", choices) == ["0"]
    assert calls[0].get("multiselect") is None
    assert calls[1]["multiselect"] is True


def test_input_text_adapts_validation_error_to_inquirer(monkeypatch: pytest.MonkeyPatch) -> None:
    from genmaster.cli import interaction

    captured: dict[str, Any] = {}

    def fake_text(**kwargs: object) -> FakePrompt:
        captured.update(kwargs)
        return FakePrompt("summary")

    monkeypatch.setattr(interaction.inquirer, "text", fake_text)

    result = interaction.input_text(
        "Recipe name",
        default="draft",
        validate=lambda value: "Required." if not value.strip() else None,
    )

    assert _refusal(captured["validate"], "") == "Required."
    assert _refusal(captured["validate"], "ok") is None
    assert captured["default"] == "draft"
    assert result == "summary"


def test_confirm_returns_bool(monkeypatch: pytest.MonkeyPatch) -> None:
    from genmaster.cli import interaction

    captured: dict[str, Any] = {}

    def fake_confirm(**kwargs: object) -> FakePrompt:
        captured.update(kwargs)
        return FakePrompt(True)

    monkeypatch.setattr(interaction.inquirer, "confirm", fake_confirm)

    assert interaction.confirm("Save recipe?", default=True) is True
    assert captured["message"] == "Save recipe?"
    assert captured["default"] is True


def test_numeric_and_filepath_inputs_use_inquirer_controls(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.cli import interaction

    selected = tmp_path / "source.csv"
    selected.write_text("id\n")
    captured: dict[str, dict[str, object]] = {}

    def fake_number(**kwargs: object) -> FakePrompt:
        captured["number"] = kwargs
        return FakePrompt("4")

    def fake_filepath(**kwargs: object) -> FakePrompt:
        captured["filepath"] = kwargs
        return FakePrompt(str(selected))

    monkeypatch.setattr(interaction.inquirer, "text", fake_number)
    monkeypatch.setattr(interaction.inquirer, "filepath", fake_filepath)

    assert interaction.input_number("Retries", default=2, minimum=0) == 4
    assert interaction.input_filepath(
        "Source CSV",
        validate=lambda path: path.is_file(),
        error="Choose a file.",
    ) == selected
    assert captured["number"]["default"] == "2"
    assert captured["filepath"]["message"] == "Source CSV"


def test_choose_csv_fields_uses_three_examples_without_shortcut_noise(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.cli import interaction

    captured: dict[str, Any] = {}

    def fake_select_many(
        message: str,
        choices: list[interaction.ChoiceItem],
        *,
        min_count: int = 1,
        instruction: str = "",
        fact: str | None = None,
    ) -> list[str]:
        captured["message"] = message
        captured["choices"] = choices
        captured["min_count"] = min_count
        captured["instruction"] = instruction
        return ["name", "price"]

    monkeypatch.setattr(interaction, "select_many", fake_select_many)

    result = interaction.choose_csv_fields(
        ["name", "price", "category"],
        [
            {"name": "Lamp", "price": "12.00", "category": "Lighting"},
            {"name": "Desk", "price": "99.00", "category": "Furniture"},
            {"name": "Bottle", "price": "24.00", "category": "Outdoors"},
            {"name": "Chair", "price": "49.00", "category": "Office"},
        ],
        [],
    )

    assert result == ["name", "price"]
    assert captured["message"] == "Which columns should be sent?"
    assert captured["min_count"] == 0
    assert captured["instruction"] == (
        "Space selects columns. Enter accepts. To send only files, select none."
    )
    assert [choice.value for choice in captured["choices"]] == ["name", "price", "category"]
    assert [choice.enabled for choice in captured["choices"]] == [False, False, False]
    assert captured["choices"][0].description == "Lamp | Desk | Bottle | ..."
    assert captured["choices"][0].example is True


def test_csv_field_choice_examples_use_example_label(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from genmaster.cli import interaction

    captured: dict[str, Any] = {}

    def fake_checkbox(**kwargs: object) -> FakePrompt:
        captured.update(kwargs)
        return FakePrompt(["name"])

    monkeypatch.setattr(interaction.inquirer, "checkbox", fake_checkbox)

    interaction.choose_csv_fields(["name"], [{"name": "TrailLight Bottle"}], [])

    choice = captured["choices"][0]
    assert choice.name == "name   e.g. TrailLight Bottle"


def test_schema_candidates_are_shallow_and_end_with_manual_path(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.cli import interaction

    schema_file = tmp_path / "schema.json"
    schema_file.write_text("{}")
    nested = tmp_path / "nested"
    nested.mkdir()
    (nested / "hidden.json").write_text("{}")
    captured: list[interaction.ChoiceItem] = []
    monkeypatch.chdir(tmp_path)

    def fake_select(_message: str, choices: list[interaction.ChoiceItem], **_kwargs) -> str:
        captured.extend(choices)
        return interaction.ENTER_ANOTHER_PATH

    monkeypatch.setattr(interaction, "select_one", fake_select)
    monkeypatch.setattr(interaction, "input_filepath", lambda *args, **kwargs: schema_file)

    assert interaction.select_schema_file("Schema file") == schema_file
    assert [choice.label for choice in captured] == ["schema.json", "Enter another path"]


def test_manual_path_choice_does_not_make_ten_candidates_fuzzy(
    tmp_path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.cli import interaction

    for index in range(10):
        (tmp_path / f"{index}.csv").write_text("id\n")
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        interaction.inquirer,
        "select",
        lambda **kwargs: FakePrompt(kwargs["choices"][0].value),
    )
    monkeypatch.setattr(
        interaction.inquirer,
        "fuzzy",
        lambda **kwargs: (_ for _ in ()).throw(AssertionError("fuzzy selector used")),
    )

    assert interaction.select_table_file("Source file") == tmp_path / "0.csv"


def test_native_picker_code_is_removed() -> None:
    from genmaster.cli import interaction

    assert not hasattr(interaction, "_run_native_picker")
    assert not hasattr(interaction, "_run_macos_picker")
    assert not hasattr(interaction, "_run_tk_picker")


def test_choose_recipes_uses_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    from genmaster.cli import interaction

    captured: dict[str, Any] = {}

    def fake_select_many(
        message: str,
        choices: list[interaction.ChoiceItem],
        *,
        min_count: int = 1,
        instruction: str = "",
        fact: str | None = None,
    ) -> list[str]:
        captured["message"] = message
        captured["choices"] = choices
        captured["min_count"] = min_count
        captured["instruction"] = instruction
        return ["concise"]

    monkeypatch.setattr(interaction, "select_many", fake_select_many)

    result = interaction.choose_recipes(["concise", "detailed"], ["concise"])

    assert result == ["concise"]
    assert captured["message"] == "Which recipes?"
    assert captured["min_count"] == 1
    assert [choice.enabled for choice in captured["choices"]] == [True, False]


def test_keyboard_interrupt_exits_cleanly(monkeypatch: pytest.MonkeyPatch) -> None:
    from genmaster.cli import interaction

    warnings: list[str] = []

    def fake_select(**kwargs: object) -> FakePrompt:
        return FakePrompt(KeyboardInterrupt())

    def fake_warning(title: str) -> None:
        warnings.append(title)

    monkeypatch.setattr(interaction.inquirer, "select", fake_select)
    monkeypatch.setattr(interaction.page, "warn", fake_warning)

    with pytest.raises(typer.Exit) as exc_info:
        interaction.select_one("Choose", [interaction.ChoiceItem("one", "One")])

    assert exc_info.value.exit_code == 1
    assert warnings == ["Cancelled"]


def test_input_number_validator_bounds(monkeypatch: pytest.MonkeyPatch) -> None:
    from genmaster.cli import interaction

    captured: dict[str, Any] = {}

    def fake_number(**kwargs: object) -> FakePrompt:
        captured.update(kwargs)
        return FakePrompt("3")

    monkeypatch.setattr(interaction.inquirer, "text", fake_number)

    assert interaction.input_number("Count", default=2, minimum=1, maximum=4) == 3
    validate = captured["validate"]
    assert _refusal(validate, "abc") == "Enter a whole number."
    assert _refusal(validate, "0") == "Enter 1 or more."
    assert _refusal(validate, "5") == "Enter 4 or less."
    assert _refusal(validate, "3") is None


def test_validate_existing_path_branches(tmp_path: Path) -> None:
    from genmaster.cli import interaction

    assert interaction._validate_existing_path("  ", lambda p: True, "Nope.") == (
        "Path is required."
    )
    assert interaction._validate_existing_path(
        str(tmp_path / "missing"), lambda p: True, "Nope."
    ) == "Path does not exist."
    assert interaction._validate_existing_path(str(tmp_path), lambda p: False, "Nope.") == "Nope."
    assert interaction._validate_existing_path(str(tmp_path), lambda p: True, "Nope.") is None


def test_path_picker_wrappers_delegate_with_their_predicates(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.cli import interaction

    file_path = tmp_path / "a.txt"
    file_path.write_text("x")
    calls: list[dict[str, Any]] = []
    sentinel = tmp_path / "picked"
    monkeypatch.setattr(
        interaction,
        "_select_existing_path",
        lambda message, **kwargs: calls.append(kwargs) or sentinel,
    )

    assert interaction.select_existing_file("Pick") is sentinel
    assert interaction.select_existing_folder("Pick") is sentinel
    assert calls[0]["error"] == "Choose an existing file."
    assert calls[1]["error"] == "Choose an existing folder."
    assert calls[0]["validate"](file_path) is True
    assert calls[0]["validate"](tmp_path) is False
    assert calls[1]["validate"](tmp_path) is True


def test_select_prompt_file_delegates_with_known_paths(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from genmaster.cli import interaction

    known = [tmp_path / "system.txt"]
    captured: dict[str, Any] = {}

    def fake_select_file(message: str, *, known_paths=(), fact=None) -> Path:
        captured["known_paths"] = known_paths
        return known[0]

    monkeypatch.setattr(interaction, "select_existing_file", fake_select_file)

    assert interaction.select_prompt_file("Pick", known_paths=known) == known[0]
    assert captured["known_paths"] == known
