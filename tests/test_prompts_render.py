import pytest


def test_render_default_payload_uses_selected_fields_in_order() -> None:
    from genmaster.prompts import render_default_payload

    payload = render_default_payload(
        selected_fields=["body", "title"],
        row={"title": "Alpha", "body": "First row", "category": "A"},
    )

    assert payload == (
        "<BODY>\nFirst row\n</BODY>\n\n"
        "<TITLE>\nAlpha\n</TITLE>"
    )


def test_render_default_payload_rejects_missing_fields() -> None:
    from genmaster.errors import PromptValidationError
    from genmaster.prompts import render_default_payload

    with pytest.raises(PromptValidationError):
        render_default_payload(selected_fields=["missing"], row={"title": "Alpha"})


def test_render_file_payload_uses_plain_default_without_metadata() -> None:
    from genmaster.prompts import render_file_payload

    assert render_file_payload({}) == "Analyze the attached file."


def test_render_file_payload_can_include_selected_metadata_fields() -> None:
    from genmaster.prompts import render_file_payload

    payload = render_file_payload({"filename": "a.pdf"}, selected_fields=["filename"])

    assert "FILENAME" in payload
    assert "a.pdf" in payload


def test_render_zero_selected_fields_has_no_generated_text() -> None:
    from genmaster.prompts import render_default_payload

    assert render_default_payload([], {"title": "private"}) == ""
