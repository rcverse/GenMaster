"""Write each command's usage, arguments and options into docs/commands/ from the CLI itself.

    uv run python scripts/cli_reference.py

A page holds a pair of comments for each command it describes. What lies between them is
generated; everything around them is written by hand:

    <!-- cli: genmaster run start -->
    <!-- /cli -->

tests/docs/test_cli_reference.py fails when a block is out of date or a command has none.
"""

import re
from pathlib import Path
from typing import Any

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


def _names(option: Any) -> str:
    return " / ".join(f"`{name}`" for name in [*option.opts, *option.secondary_opts])


def _value(option: Any) -> str:
    if option.is_flag:
        return ""
    metavar = option.metavar or option.name.upper()
    return " or ".join(f"`{choice}`" for choice in metavar.strip("{}<>").split("|"))


def _default(option: Any) -> str:
    if option.required:
        return "required"
    if option.default in (None, (), []):
        return ""
    if option.is_flag:
        if option.secondary_opts:
            return f"`{(option.opts if option.default else option.secondary_opts)[0]}`"
        return "on" if option.default else ""
    return f"`{option.default}`"


def _table(head: list[str], rows: list[list[str]]) -> list[str]:
    keep = [i for i in range(len(head)) if any(row[i] for row in rows)]
    lines = [[head[i] for i in keep], ["---"] * len(keep)]
    lines += [[row[i].replace("|", "\\|") for i in keep] for row in rows]
    return ["", *("| " + " | ".join(cells) + " |" for cells in lines)]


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
        rows = [[f"`{a.name.upper()}`", "" if a.required else "optional", a.help or ""]
                for a in arguments]
        lines += _table(["Argument", "Needed", "What it is"], rows)
    if options:
        rows = [[_names(o), _value(o), _default(o), o.help or ""] for o in options]
        lines += _table(["Option", "Value", "Default", "What it does"], rows)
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
