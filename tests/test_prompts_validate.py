import pytest


def test_validate_customized_prompt_accepts_selected_placeholders() -> None:
    from genmaster.prompts import validate_customized_prompt

    placeholders = validate_customized_prompt(
        "Summarize {title} using {body}.",
        selected_fields=["title", "body"],
    )

    assert placeholders == ["title", "body"]


def test_validate_customized_prompt_rejects_unknown_placeholders() -> None:
    from genmaster.errors import PromptValidationError
    from genmaster.prompts import validate_customized_prompt

    with pytest.raises(PromptValidationError, match="Selected fields: title, body"):
        validate_customized_prompt(
            "Summarize {title} using {missing}.",
            selected_fields=["title", "body"],
        )


def test_validate_prompt_assets_rejects_a_missing_file(tmp_path) -> None:
    """Knowable at configuration time, so it must not surface as a copy error later."""

    from genmaster.errors import PromptValidationError
    from genmaster.prompts import validate_prompt_assets

    with pytest.raises(PromptValidationError, match="Prompt file does not exist"):
        validate_prompt_assets("default", [tmp_path / "absent.txt"])


@pytest.mark.parametrize("template", [
    'Answer like {"code": 1}. Text: {title}',
    "{answer!r}", "{title:>10}", "{title:}", "{}", "{0}",
    "{title.upper}", "{title[0]}", "{title", "title}",
])
def test_customized_grammar_rejects_unsupported_syntax(template) -> None:
    from genmaster.errors import PromptValidationError
    from genmaster.prompts import validate_customized_prompt

    with pytest.raises(PromptValidationError, match="literal braces"):
        validate_customized_prompt(template, ["title"])


def test_escaped_field_text_is_not_disclosed(tmp_path) -> None:
    from genmaster.prompts import prompt_input_fields, validate_customized_prompt

    template = "Literal {{answer}}. Read {title} and {title}."
    path = tmp_path / "template.txt"
    path.write_text(template)
    assert validate_customized_prompt(template, ["title", "answer"]) == ["title", "title"]
    assert prompt_input_fields("customized", ["title", "answer"], path) == ["title"]
