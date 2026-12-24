"""Write the parts of the reference that follow from the CLI itself.

    uv run python scripts/cli_reference.py

- docs/commands/*.md: each command's facts, form, example, arguments and options, between a pair of
  comments. Everything around them is written by hand:

      <!-- cli: genmaster run start -->
      <!-- /cli -->

- docs/reference/commands.md: every command in the order of the job, between `<!-- commands -->`
  and `<!-- /commands -->`.
- docs/reference/options.md: every option, between `<!-- options -->` and `<!-- /options -->`.

What the CLI cannot say about itself, such as whether a command sends data, is in
scripts/cli_reference.toml. tests/docs/test_cli_reference.py fails when a page is out of date, or
when a command or option is missing from it.
"""

import re
import tomllib
from collections.abc import Callable
from enum import Enum
from pathlib import Path
from typing import Any, get_args

import typer

from genmaster.cli.app import app

DOCS = Path(__file__).resolve().parents[1] / "docs"
PAGES = DOCS / "commands"
COMMANDS, OPTIONS = DOCS / "reference/commands.md", DOCS / "reference/options.md"
FACTS = tomllib.loads(Path(__file__).with_suffix(".toml").read_text())
BLOCK = re.compile(r"<!-- cli: (genmaster[^\n]*?) -->\n.*?<!-- /cli -->", re.DOTALL)
FEW = 6  # A command with more options than this shows them in groups.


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
    parts = [_prose((option.help or "").removeprefix("Required. "))]
    if choices := _choices(option):
        parts.append("One of " + ", ".join(f"`{choice}`" for choice in choices) + ".")
    if _required(option):
        parts.append("**Required.**")
    elif option.is_flag and option.secondary_opts and option.default is not None:
        chosen = option.opts if option.default else option.secondary_opts
        parts.append(f"Default: `{chosen[0]}`.")
    elif not option.is_flag and option.default not in (None, (), []):
        default = option.default
        parts.append(f"Default: `{default.value if isinstance(default, Enum) else default}`.")
    return " ".join(parts)


def _table(head: str, meaning: str, rows: list[tuple[str, str]]) -> list[str]:
    cells = [(head, meaning), ("---", "---"), *rows]
    return ["", *(f"| {left} | {right.replace('|', chr(92) + '|')} |" for left, right in cells)]


def _facts(path: str) -> dict[str, Any]:
    return FACTS["commands"][path if path == "genmaster" else path.removeprefix("genmaster ")]


def _script(facts: dict[str, Any]) -> str:
    return "No. It asks questions at a terminal." if facts.get("person") else "Yes."


def _options(command: Any) -> list[Any]:
    """The options a reader may use, required ones first."""
    shown = [p for p in command.params if p.param_type_name == "option" and not p.hidden]
    return sorted(shown, key=lambda option: not _required(option))


def _required(option: Any) -> bool:
    """Some options are checked by the command itself, and only their help says they are needed."""
    return option.required or (option.help or "").startswith("Required. ")


def _grouped(options: list[Any]) -> list[tuple[str, list[Any]]]:
    if len(options) <= FEW:
        return [("Option", options)] if options else []
    groups = [
        (g["name"], [o for o in options if o.opts[0] in g["options"]]) for g in FACTS["groups"]]
    if missing := {o.opts[0] for o in options} - {n for g in FACTS["groups"] for n in g["options"]}:
        raise SystemExit(f"No group in cli_reference.toml for {', '.join(sorted(missing))}")
    return [(name, chosen) for name, chosen in groups if chosen]


def block(path: str, command: Any) -> str:
    """The generated text for one command."""
    arguments = [p for p in command.params if p.param_type_name == "argument"]
    options, facts = _options(command), _facts(path)
    if path == "genmaster":
        usage = f"{path} [GLOBAL OPTIONS] COMMAND"
    else:
        named = [a.name.upper() if a.required else f"[{a.name.upper()}]" for a in arguments]
        usage = " ".join([path, *named, *(["[OPTIONS]"] if options else [])])
    lines = [
        "| Sends data | Can cost money | Writes | Works in a script |",
        "| --- | --- | --- | --- |",
        f"| {facts['sends']} | {facts['cost']} | {facts['writes']} | {_script(facts)} |",
        "", "```text", usage, "```", "", "```bash", facts["example"], "```"]
    if arguments:
        lines += _table("Argument", "What it is", [
            (f"`{a.name.upper()}`", _prose(a.help) + ("" if a.required else " Optional."))
            for a in arguments])
    for name, chosen in _grouped(options):
        lines += _table(name, "What it does", [(_option(o), _description(o)) for o in chosen])
    return "\n".join(lines)


def _home(path: str) -> str:
    """Where a command's entry is, from a page in docs/reference/."""
    for page in sorted(PAGES.glob("*.md")):
        if f"<!-- cli: {path} -->" in page.read_text():
            anchor = "global-options" if path == "genmaster" else path.replace(" ", "-")
            return f"../commands/{page.name}#{anchor}"
    raise SystemExit(f"No entry for {path} in docs/commands/")


def _short(path: str) -> str:
    return path.removeprefix("genmaster ")


def command_list() -> str:
    """Every command, in the order of the job."""
    lines: list[str] = []
    for step in FACTS["steps"]:
        lines += ["", f"## {step['name']}", "", step["about"]]
        lines += [
            "", "| Command | What it does | Sends rows, can cost | Changes files | In a script |",
            "| --- | --- | --- | --- | --- |"]
        for name in step["commands"]:
            path, facts = f"genmaster {name}", FACTS["commands"][name]
            cells = [
                f"[`{path}`]({_home(path)})", facts["does"], re.split(r"[.,]", facts["sends"])[0],
                "No" if facts["writes"].startswith("Nothing") else "Yes",
                _script(facts).split(".")[0]]
            lines.append(f"| {' | '.join(cells)} |")
    return "\n".join(lines).strip()


def option_list() -> str:
    """Every option, in alphabetical order, with the commands that take it."""
    found: dict[str, dict[str, list[str]]] = {}
    spelled: dict[str, str] = {}
    for path, command in commands().items():
        for option in _options(command):
            name = option.opts[0]
            spelled.setdefault(name, _option(option))
            found.setdefault(name, {}).setdefault(_description(option), []).append(path)
    lines: list[str] = []
    for name in sorted(found):
        lines += ["", f"## `{name}`"]
        if spelled[name] != f"`{name}`":
            lines += ["", f"Form: {spelled[name]}."]
        for text, paths in found[name].items():
            where = ", ".join(f"[`{_short(p)}`]({_home(p)})" for p in paths)
            lines += ["", f"In {where}: {text}"]
        if name in FACTS["notes"]:
            lines += ["", FACTS["notes"][name]]
    return "\n".join(lines).strip()


def _between(text: str, name: str, content: Callable[[], str]) -> str:
    mark = re.compile(rf"<!-- {name} -->\n.*?<!-- /{name} -->", re.DOTALL)
    return mark.sub(lambda _: f"<!-- {name} -->\n\n{content()}\n\n<!-- /{name} -->", text)


def render(text: str) -> str:
    """The page with every generated part brought up to date."""
    known = commands()

    def fill(match: re.Match[str]) -> str:
        path = match[1]
        if path not in known:
            raise SystemExit(f"No such command: {path}")
        return f"<!-- cli: {path} -->\n\n{block(path, known[path])}\n\n<!-- /cli -->"

    text = _between(BLOCK.sub(fill, text), "commands", command_list)
    return _between(text, "options", option_list)


def pages() -> list[Path]:
    """The pages with generated parts."""
    return [*sorted(PAGES.glob("*.md")), COMMANDS, OPTIONS]


def documented() -> list[str]:
    """The commands that have a block, in page order."""
    return [m[1] for page in sorted(PAGES.glob("*.md")) for m in BLOCK.finditer(page.read_text())]


if __name__ == "__main__":
    for page in pages():
        page.write_text(render(page.read_text()))
    missing = sorted(set(commands()) - set(documented()))
    print(f"{len(documented())} commands written")
    for name in missing:
        print(f"no block for {name}")
