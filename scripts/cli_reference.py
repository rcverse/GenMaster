"""Write each command's usage, arguments and options into docs/commands/ from the CLI itself.

    uv run python scripts/cli_reference.py

A page holds a pair of comments for each command it describes. What lies between them is
generated; everything around them is written by hand:

    <!-- cli: genmaster run start -->
    <!-- /cli -->

tests/docs/test_cli_reference.py fails when a block is out of date or a command has none.
"""

import re
from enum import Enum
from pathlib import Path
from typing import Any, get_args

import typer

from genmaster.cli.app import app

PAGES = Path(__file__).resolve().parents[1] / "docs" / "commands"
BLOCK = re.compile(r"<!-- cli: (genmaster[^\n]*?) -->\n.*?<!-- /cli -->", re.DOTALL)


def commands() -> dict[str, Any]:
    """Every command by its full name; plain `genmaster` stands for the global options."""
    found: dict[str, Any] = {}

    def walk(command: Any, path: str) -> None:
        children = getattr(command, "commands", None)
        if children is None or path == "genmaster":
            found[path] = command
        for name, child in (children or {}).items():
            walk(child, f"{path} {name}")

    walk(typer.main.get_command(app), "genmaster")
    return found


def _choices(option: Any) -> list[str]:
    annotation = option.type_descriptor.annotation
    for candidate in [annotation, *get_args(annotation)]:
        if isinstance(candidate, type) and issubclass(candidate, Enum):
            return [str(member.value) for member in candidate]
    metavar = option.metavar or ""
    return metavar.strip("{}").split("|") if metavar.startswith("{") else []


def _option(option: Any) -> str:
    """How the option is typed. A choice's values are listed in its description."""
    if option.is_flag:
        return " / ".join(f"`{name}`" for name in [*option.opts, *option.secondary_opts])
    if _choices(option) or not option.metavar:
        value = "PATH" if option.name == "workspace" else option.name.split("_")[-1]
    else:
        value = option.metavar.strip("<>")
    return f"`{option.opts[0]} {value.upper()}`"


def _prose(text: str | None) -> str:
    """Help text, with the option names in it set as code."""
    return re.sub(r"(?<![\w`-])(--[a-z][a-z-]*[a-z])", r"`\1`", (text or "").strip())


def _description(option: Any) -> str:
    parts = [_prose(option.help)]
    if choices := _choices(option):
        parts.append("One of " + ", ".join(f"`{choice}`" for choice in choices) + ".")
    if option.required:
        parts.append("**Required.**")
    elif option.is_flag and option.secondary_opts:
        chosen = option.opts if option.default else option.secondary_opts
        parts.append(f"Default: `{chosen[0]}`.")
    elif not option.is_flag and option.default not in (None, (), []):
        default = option.default
        parts.append(f"Default: `{default.value if isinstance(default, Enum) else default}`.")
    return " ".join(parts)


def _table(head: str, rows: list[tuple[str, str]]) -> list[str]:
    cells = [(head, "What it does" if head == "Option" else "What it is"), ("---", "---"), *rows]
    return ["", *(f"| {left} | {right.replace('|', chr(92) + '|')} |" for left, right in cells)]


def block(path: str, command: Any) -> str:
    """The generated text for one command."""
    arguments = [p for p in command.params if p.param_type_name == "argument"]
    options = [p for p in command.params if p.param_type_name == "option" and not p.hidden]
    if path == "genmaster":
        usage = f"{path} [GLOBAL OPTIONS] COMMAND"
    else:
        named = [a.name.upper() if a.required else f"[{a.name.upper()}]" for a in arguments]
        usage = " ".join([path, *named, *(["[OPTIONS]"] if options else [])])
    lines = ["```text", usage, "```"]
    if arguments:
        lines += _table("Argument", [
            (f"`{a.name.upper()}`", _prose(a.help) + ("" if a.required else " Optional."))
            for a in arguments])
    if options:
        lines += _table("Option", [(_option(o), _description(o)) for o in options])
    return "\n".join(lines)


def render(text: str) -> str:
    """The page with every generated block brought up to date."""
    known = commands()

    def fill(match: re.Match[str]) -> str:
        path = match[1]
        if path not in known:
            raise SystemExit(f"No such command: {path}")
        return f"<!-- cli: {path} -->\n\n{block(path, known[path])}\n\n<!-- /cli -->"

    return BLOCK.sub(fill, text)


def documented() -> list[str]:
    """The commands that have a block, in page order."""
    return [m[1] for page in sorted(PAGES.glob("*.md")) for m in BLOCK.finditer(page.read_text())]


if __name__ == "__main__":
    for page in sorted(PAGES.glob("*.md")):
        page.write_text(render(page.read_text()))
    missing = sorted(set(commands()) - set(documented()))
    print(f"{len(documented())} commands written")
    for name in missing:
        print(f"no block for {name}")
