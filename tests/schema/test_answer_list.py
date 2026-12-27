"""One answer from a list, typed as words, becomes a schema like any other."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from genmaster.errors import RuntimeOutputValidationError
from genmaster.schema import (
    answer_list_problem,
    answer_list_schema,
    load_and_validate_schema,
    openai_strict_schema_warnings,
    split_answer_list,
    validate_runtime_output,
)


def _passes(schema: dict, **response: object) -> bool:
    try:
        validate_runtime_output(json.dumps(response), True, schema)
    except RuntimeOutputValidationError:
        return False
    return True


def test_the_typed_words_are_the_only_answers(tmp_path: Path) -> None:
    schema = answer_list_schema(split_answer_list(" include,exclude ,  not sure "), reason=False)

    assert _passes(schema, answer="include")
    assert _passes(schema, answer="not sure")
    assert not _passes(schema, answer="probably")
    assert not _passes(schema, answer="Include")
    assert not _passes(schema, answer="")
    assert not _passes(schema)
    assert not _passes(schema, answer="include", reason="Adults.")


def test_a_reason_is_asked_for_only_when_wanted() -> None:
    schema = answer_list_schema(["yes", "no"], reason=True)

    assert "short" in schema["properties"]["reason"]["description"]
    assert _passes(schema, answer="yes", reason="Adults.")
    assert not _passes(schema, answer="yes")


@pytest.mark.parametrize("reason", [True, False])
def test_the_schema_is_accepted_where_a_schema_file_is(tmp_path: Path, reason: bool) -> None:
    file = tmp_path / "schema.json"
    file.write_text(json.dumps(answer_list_schema(["ja", "nein", "vielleicht später"], reason)))

    assert list(load_and_validate_schema(file)["properties"])[0] == "answer"
    assert not openai_strict_schema_warnings(
        json.loads(file.read_text()), api_format="openai-chat", strict_schema=True
    )


@pytest.mark.parametrize(
    ("typed", "problem"),
    [
        ("", "at least two"),
        ("   ", "at least two"),
        (",", "empty"),
        ("include exclude maybe", "at least two"),
        ("include", "at least two"),
        ("include,, maybe", "empty"),
        ("include, exclude,", "empty"),
        ("include, exclude, include", "'include' is there twice"),
        ("Yes, no, yes", "'yes' is there twice"),
        ("yes, no", None),
        ("1, 2, 3", None),
    ],
)
def test_a_list_that_cannot_work_is_refused_with_its_reason(
    typed: str, problem: str | None
) -> None:
    said = answer_list_problem(typed)

    assert said is None if problem is None else said is not None and problem in said
