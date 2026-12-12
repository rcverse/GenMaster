"""Canonical prompt rendering and validation helpers for GenMaster."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from string import Formatter
from typing import Dict, Iterable, List

from genmaster.errors import PromptValidationError

FIELD_NAME_PATTERN = re.compile(r"[a-zA-Z_][a-zA-Z0-9_]*")


def render_default_payload(selected_fields: Iterable[str], row: Dict[str, str]) -> str:
    """Render a default-mode payload from ordered selected fields."""

    rendered_blocks = []
    for field_name in selected_fields:
        if field_name not in row:
            raise PromptValidationError(
                f"Selected prompt-input field {field_name!r} is missing from the source row."
            )
        tag_name = field_name.upper()
        rendered_blocks.append(f"<{tag_name}>\n{row[field_name]}\n</{tag_name}>")

    return "\n\n".join(rendered_blocks)


def render_file_payload(
    row: Dict[str, str],
    selected_fields: Iterable[str] = (),
) -> str:
    """Render the request text for one attached source file."""

    fields = list(selected_fields)
    if not fields:
        return "Analyze the attached file."
    return render_default_payload(fields, row)


def _customized_parts(
    template: str, selected_fields: Iterable[str],
) -> list[tuple[str, str | None]]:
    """Parse the restricted template grammar and validate its selected fields."""
    remedy = "Use selected {field_name} placeholders and {{ or }} for literal braces."
    try:
        parsed = list(Formatter().parse(template))
    except ValueError as error:
        raise PromptValidationError(f"Malformed customized template: {error}. {remedy}") from error
    parts = []
    canonical = []
    for literal, field, specification, conversion in parsed:
        canonical.append(literal.replace("{", "{{").replace("}", "}}"))
        if field is not None:
            if not FIELD_NAME_PATTERN.fullmatch(field) or specification or conversion is not None:
                raise PromptValidationError(
                    f"Unsupported customized placeholder {field!r}, "
                    f"conversion {conversion!r}, format specification {specification!r}. {remedy}"
                )
            canonical.append("{" + field + "}")
        parts.append((literal, field))
    # Formatter.parse represents {field:} and {field} identically. Reconstruct the
    # restricted grammar to reject the empty specification as well.
    if "".join(canonical) != template:
        raise PromptValidationError(
            f"Customized templates do not support format specifications. {remedy}"
        )
    placeholders = [field for _, field in parts if field is not None]
    selected_list = list(selected_fields)
    selected = set(selected_list)
    unknown = [name for name in placeholders if name not in selected]
    if unknown:
        selected_fields_list = ", ".join(selected_list) if selected_list else "-"
        raise PromptValidationError(
            "Customized prompt contains placeholders not selected for prompt injection: "
            f"{', '.join(unknown)}. Selected fields: {selected_fields_list}."
        )
    return parts


def validate_customized_prompt(template: str, selected_fields: Iterable[str]) -> List[str]:
    """Return used fields from the same grammar that renders the request."""
    return [field for _, field in _customized_parts(template, selected_fields) if field is not None]


def render_customized_prompt(
    template: str, selected_fields: Iterable[str], row: Dict[str, str],
) -> str:
    """Render selected field values and literal text without Python formatting."""
    rendered = []
    for literal, field in _customized_parts(template, selected_fields):
        rendered.append(literal)
        if field is not None:
            if field not in row:
                raise PromptValidationError(
                    f"Selected prompt-input field {field!r} is missing from the source row."
                )
            rendered.append(row[field])
    return "".join(rendered)


@dataclass(frozen=True)
class PromptRole:
    """One request role's authored file and row fields."""

    file: str | None
    fields: list[str]


@dataclass(frozen=True)
class PromptRoles:
    instructions: PromptRole | None
    user: PromptRole
    schema_block: str | None = None

    @property
    def sent_fields(self) -> list[str]:
        fields = self.instructions.fields if self.instructions else []
        return list(dict.fromkeys([*fields, *self.user.fields]))


def analyze_prompt_roles(
    mode: str, selected_fields: Iterable[str], template_path: Path | None = None,
    instruction_path: Path | None = None, user_suffix_path: Path | None = None,
    *, schema_block: str | None = None,
) -> PromptRoles:
    """Use the rendering grammar to project files and used fields per request role."""
    selected = list(selected_fields)
    if mode != "customized":
        return PromptRoles(
            PromptRole(instruction_path.name, []) if instruction_path else None,
            PromptRole(user_suffix_path.name if user_suffix_path else None, selected),
            schema_block=schema_block,
        )
    assert template_path is not None

    def template_role(path: Path) -> PromptRole:
        used = validate_customized_prompt(path.read_text(encoding="utf-8"), selected)
        return PromptRole(path.name, list(dict.fromkeys(used)))

    return PromptRoles(
        template_role(instruction_path) if instruction_path else None,
        template_role(template_path),
        schema_block=schema_block,
    )


def prompt_input_fields(
    mode: str, selected_fields: Iterable[str], template_path: Path | None = None,
    instruction_path: Path | None = None,
) -> list[str]:
    """Project actual prompt fields without changing the authored selection."""
    return analyze_prompt_roles(mode, selected_fields, template_path, instruction_path).sent_fields


def validate_prompt_assets(prompt_mode: str, prompt_paths: Iterable[Path]) -> List[Path]:
    """Validate prompt-asset count and shape for the chosen mode."""

    paths = list(prompt_paths)
    for path in paths:
        # Knowable before execution, so it fails here rather than as a copy error later.
        if not path.is_file():
            raise PromptValidationError(f"Prompt file does not exist: {path}")
        path.read_text(encoding="utf-8")
    if prompt_mode == "default":
        if not paths:
            raise PromptValidationError("Default mode requires a system prompt file.")
        if len(paths) > 2:
            raise PromptValidationError(
                "Default mode supports only a system prompt and optional user suffix."
            )
        return paths

    if prompt_mode == "customized":
        if len(paths) not in (1, 2):
            raise PromptValidationError(
                "Customized mode requires a user template and optional instruction template."
            )
        return paths

    raise PromptValidationError(f"Unsupported prompt mode: {prompt_mode}")
