"""Write the parts of the reference that follow from the CLI itself.

    uv run python scripts/cli_reference.py              # English (default)
    uv run python scripts/cli_reference.py --lang zh    # Simplified Chinese

- docs/commands/*.md (or docs-zh/commands/*.md): each command's facts, form, example, arguments
  and options, between a pair of comments. Everything around them is written by hand:

      <!-- cli: genmaster run start -->
      <!-- /cli -->

- docs/reference/commands.md: every command in the order of the job, between `<!-- commands -->`
  and `<!-- /commands -->`.
- docs/reference/options.md: every option, between `<!-- options -->` and `<!-- /options -->`.

What the CLI cannot say about itself, such as whether a command sends data, is in
scripts/cli_reference.toml (and scripts/cli_reference.zh.toml for Simplified Chinese).
tests/docs/test_cli_reference.py fails when a page is out of date, or when a command or option
is missing from it.
"""

import argparse
import re
import tomllib
from collections.abc import Callable
from enum import Enum
from pathlib import Path
from typing import Any, get_args

import typer

from genmaster.cli.app import app

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
PAGES = DOCS / "commands"
COMMANDS, OPTIONS = DOCS / "reference/commands.md", DOCS / "reference/options.md"
FACTS = tomllib.loads(Path(__file__).with_suffix(".toml").read_text(encoding="utf-8"))
BLOCK = re.compile(r"<!-- cli: (genmaster[^\n]*?) -->\n.*?<!-- /cli -->", re.DOTALL)
FEW = 6  # A command with more options than this shows them in groups.

UI_LABELS: dict[str, dict[str, str]] = {
    "en": {
        "sends": "Sends data",
        "cost": "Can cost money",
        "writes": "Writes",
        "script": "Works in a script",
        "script_yes": "Yes.",
        "script_no": "No. It asks questions at a terminal.",
        "argument": "Argument",
        "argument_meaning": "What it is",
        "option": "Option",
        "option_meaning": "What it does",
        "optional": " Optional.",
        "required": "**Required.**",
        "one_of": "One of {choices}.",
        "default": "Default: `{value}`.",
        "cmd_col": "Command",
        "does_col": "What it does",
        "sends_col": "Sends rows, can cost",
        "writes_col": "Changes files",
        "in_script_col": "In a script",
        "yes": "Yes",
        "no": "No",
        "nothing_prefix": "Nothing",
        "form": "Form: {form}.",
        "in_commands": "In {where}: {text}",
    },
    "zh": {
        "sends": "发送数据",
        "cost": "可能产生费用",
        "writes": "写入内容",
        "script": "适合脚本调用",
        "script_yes": "是。",
        "script_no": "否，需要在终端里交互回答问题。",
        "argument": "参数",
        "argument_meaning": "说明",
        "option": "选项",
        "option_meaning": "作用",
        "optional": "（可选）",
        "required": "**必填。**",
        "one_of": "可选值：{choices}。",
        "default": "默认值：`{value}`。",
        "cmd_col": "命令",
        "does_col": "用途",
        "sends_col": "发送数据 / 可能计费",
        "writes_col": "修改文件",
        "in_script_col": "适合脚本",
        "yes": "是",
        "no": "否",
        "nothing_prefix": "无",
        "form": "写法：{form}。",
        "in_commands": "用于 {where}：{text}",
    },
}


def load_facts(lang: str = "en") -> dict[str, Any]:
    """Load command reference metadata for the requested locale."""
    if lang == "en":
        return FACTS
    path = Path(__file__).with_name(f"cli_reference.{lang}.toml")
    return tomllib.loads(path.read_text(encoding="utf-8"))


def _ui(lang: str, facts: dict[str, Any]) -> dict[str, str]:
    base = UI_LABELS[lang]
    overrides = facts.get("ui", {})
    return {**base, **overrides} if overrides else base


def _docs_dir(lang: str) -> Path:
    return DOCS if lang == "en" else ROOT / f"docs-{lang}"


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
    metavar = str(option.metavar or "")
    return metavar.strip("{}").split("|") if metavar.startswith("{") else []


def _placeholder(name: str) -> str:
    """Format a user-supplied variable name as a clear `<placeholder>` token."""
    return f"<{name.strip('<>').lower().replace('_', '-')}>"


def _option(option: Any) -> str:
    """How the option is typed. A choice's values are listed in its description."""
    if option.is_flag:
        return " / ".join(f"`{name}`" for name in [*option.opts, *option.secondary_opts])
    if _choices(option) or not option.metavar:
        value = "path" if option.name == "workspace" else option.name.split("_")[-1]
    else:
        value = option.metavar.strip("<>")
    return f"`{option.opts[0]} {_placeholder(value)}`"


def _prose(text: str | None) -> str:
    """Help text, with the option names in it set as code."""
    return re.sub(r"(?<![\w`-])(--[a-z][a-z-]*[a-z])", r"`\1`", (text or "").strip())


def _description(
    option: Any,
    ui: dict[str, str] | None = None,
    facts: dict[str, Any] | None = None,
) -> str:
    labels = ui or UI_LABELS["en"]
    opt_help = (facts or {}).get("option_help", {}).get(option.opts[0])
    raw_help = opt_help if opt_help is not None else option.help
    parts = [_prose((raw_help or "").removeprefix("Required. "))]
    if choices := _choices(option):
        formatted = ", ".join(f"`{choice}`" for choice in choices)
        parts.append(labels["one_of"].format(choices=formatted))
    if _required(option):
        parts.append(labels["required"])
    elif option.is_flag and option.secondary_opts and option.default is not None:
        chosen = option.opts if option.default else option.secondary_opts
        parts.append(labels["default"].format(value=chosen[0]))
    elif not option.is_flag and option.default not in (None, (), []):
        default = option.default
        val = default.value if isinstance(default, Enum) else default
        parts.append(labels["default"].format(value=val))
    return " ".join(parts)


def _table(head: str, meaning: str, rows: list[tuple[str, str]]) -> list[str]:
    cells = [(head, meaning), ("---", "---"), *rows]
    return ["", *(f"| {left} | {right.replace('|', chr(92) + '|')} |" for left, right in cells)]


def _facts(path: str, facts: dict[str, Any] | None = None) -> dict[str, Any]:
    source = facts if facts is not None else FACTS
    key = path if path == "genmaster" else path.removeprefix("genmaster ")
    return source["commands"][key]


def _script(facts: dict[str, Any], ui: dict[str, str] | None = None) -> str:
    labels = ui or UI_LABELS["en"]
    return labels["script_no"] if facts.get("person") else labels["script_yes"]


def _options(command: Any) -> list[Any]:
    """The options a reader may use, required ones first."""
    shown = [p for p in command.params if p.param_type_name == "option" and not p.hidden]
    return sorted(shown, key=lambda option: not _required(option))


def _required(option: Any) -> bool:
    """Some options are checked by the command itself, and only their help says they are needed."""
    return option.required or (option.help or "").startswith("Required. ")


def _grouped(
    options: list[Any],
    facts: dict[str, Any] | None = None,
    ui: dict[str, str] | None = None,
) -> list[tuple[str, list[Any]]]:
    labels = ui or UI_LABELS["en"]
    source = facts if facts is not None else FACTS
    if len(options) <= FEW:
        return [(labels["option"], options)] if options else []
    groups = [
        (g["name"], [o for o in options if o.opts[0] in g["options"]]) for g in source["groups"]]
    grouped_opts = {n for g in source["groups"] for n in g["options"]}
    if missing := {o.opts[0] for o in options} - grouped_opts:
        raise SystemExit(f"No group in cli_reference.toml for {', '.join(sorted(missing))}")
    return [(name, chosen) for name, chosen in groups if chosen]


def block(
    path: str,
    command: Any,
    *,
    lang: str = "en",
    facts: dict[str, Any] | None = None,
) -> str:
    """The generated text for one command."""
    loaded = facts if facts is not None else load_facts(lang)
    ui = _ui(lang, loaded)
    arguments = [p for p in command.params if p.param_type_name == "argument"]
    options, cmd_facts = _options(command), _facts(path, loaded)
    if path == "genmaster":
        usage = f"{path} [GLOBAL OPTIONS] <command>"
    else:
        named = [
            _placeholder(a.name) if a.required else f"[{_placeholder(a.name)}]"
            for a in arguments
        ]
        usage = " ".join([path, *named, *(["[OPTIONS]"] if options else [])])
    lines = [
        f"| {ui['sends']} | {ui['cost']} | {ui['writes']} | {ui['script']} |",
        "| --- | --- | --- | --- |",
        (
            f"| {cmd_facts['sends']} | {cmd_facts['cost']} "
            f"| {cmd_facts['writes']} | {_script(cmd_facts, ui)} |"
        ),
        "", "```text", usage, "```", "", "```bash", cmd_facts["example"], "```"]
    if arguments:
        arg_help = loaded.get("argument_help", {})
        arg_rows = [
            (
                f"`{_placeholder(a.name)}`",
                _prose(arg_help.get(f"{path}:{a.name}", a.help))
                + ("" if a.required else ui["optional"]),
            )
            for a in arguments
        ]
        lines += _table(ui["argument"], ui["argument_meaning"], arg_rows)
    for name, chosen in _grouped(options, loaded, ui):
        lines += _table(name, ui["option_meaning"], [
            (_option(o), _description(o, ui, loaded)) for o in chosen])
    return "\n".join(lines)


def _home(path: str, *, lang: str = "en") -> str:
    """Where a command's entry is, from a page in docs/reference/."""
    pages_dir = _docs_dir(lang) / "commands"
    anchor = "global-options" if path == "genmaster" else path.replace(" ", "-")
    if pages_dir.is_dir():
        for page in sorted(pages_dir.glob("*.md")):
            if f"<!-- cli: {path} -->" in page.read_text(encoding="utf-8"):
                return f"../commands/{page.name}#{anchor}"
    if lang != "en":
        for page in sorted(PAGES.glob("*.md")):
            if f"<!-- cli: {path} -->" in page.read_text(encoding="utf-8"):
                return f"https://rcverse.github.io/GenMaster/docs/commands/{page.stem}/#{anchor}"
    raise SystemExit(f"No entry for {path} in {pages_dir}/")


def _short(path: str) -> str:
    return path.removeprefix("genmaster ")


def command_list(*, lang: str = "en", facts: dict[str, Any] | None = None) -> str:
    """Every command, in the order of the job."""
    loaded = facts if facts is not None else load_facts(lang)
    ui = _ui(lang, loaded)
    lines: list[str] = []
    for step in loaded["steps"]:
        lines += ["", f"## {step['name']}", "", step["about"]]
        lines += [
            "",
            (
                f"| {ui['cmd_col']} | {ui['does_col']} | {ui['sends_col']} "
                f"| {ui['writes_col']} | {ui['in_script_col']} |"
            ),
            "| --- | --- | --- | --- | --- |",
        ]
        for name in step["commands"]:
            if name not in loaded["commands"]:
                continue
            path, cmd_facts = f"genmaster {name}", loaded["commands"][name]
            cells = [
                f"[`{path}`]({_home(path, lang=lang)})",
                cmd_facts["does"],
                re.split(r"[.,。，]", cmd_facts["sends"])[0],
                ui["no"] if cmd_facts["writes"].startswith(ui["nothing_prefix"]) else ui["yes"],
                re.split(r"[.。，,]", _script(cmd_facts, ui))[0],
            ]
            lines.append(f"| {' | '.join(cells)} |")
    return "\n".join(lines).strip()


def option_list(*, lang: str = "en", facts: dict[str, Any] | None = None) -> str:
    """Every option, in alphabetical order, with the commands that take it."""
    loaded = facts if facts is not None else load_facts(lang)
    ui = _ui(lang, loaded)
    found: dict[str, dict[str, list[str]]] = {}
    spelled: dict[str, str] = {}
    for path, command in commands().items():
        for option in _options(command):
            name = option.opts[0]
            spelled.setdefault(name, _option(option))
            found.setdefault(name, {}).setdefault(_description(option, ui, loaded), []).append(path)
    lines: list[str] = []
    for name in sorted(found):
        lines += ["", f"## `{name}`"]
        if spelled[name] != f"`{name}`":
            lines += ["", ui["form"].format(form=spelled[name])]
        for text, paths in found[name].items():
            where = ", ".join(f"[`{_short(p)}`]({_home(p, lang=lang)})" for p in paths)
            lines += ["", ui["in_commands"].format(where=where, text=text)]
        if name in loaded.get("notes", {}):
            lines += ["", loaded["notes"][name]]
    return "\n".join(lines).strip()


def _between(text: str, name: str, content: Callable[[], str]) -> str:
    mark = re.compile(rf"<!-- {name} -->\n.*?<!-- /{name} -->", re.DOTALL)
    return mark.sub(lambda _: f"<!-- {name} -->\n\n{content()}\n\n<!-- /{name} -->", text)


def render(text: str, *, lang: str = "en", facts: dict[str, Any] | None = None) -> str:
    """The page with every generated part brought up to date."""
    known = commands()
    loaded = facts if facts is not None else load_facts(lang)

    def fill(match: re.Match[str]) -> str:
        path = match[1]
        if path not in known:
            raise SystemExit(f"No such command: {path}")
        rendered = block(path, known[path], lang=lang, facts=loaded)
        return f"<!-- cli: {path} -->\n\n{rendered}\n\n<!-- /cli -->"

    text = _between(
        BLOCK.sub(fill, text), "commands", lambda: command_list(lang=lang, facts=loaded)
    )
    return _between(text, "options", lambda: option_list(lang=lang, facts=loaded))


def pages(*, lang: str = "en") -> list[Path]:
    """The pages with generated parts."""
    docs = _docs_dir(lang)
    cmd_pages = sorted((docs / "commands").glob("*.md")) if (docs / "commands").is_dir() else []
    ref_paths = (docs / "reference/commands.md", docs / "reference/options.md")
    refs = [p for p in ref_paths if p.is_file()]
    return [*cmd_pages, *refs]


def documented(*, lang: str = "en") -> list[str]:
    """The commands that have a block, in page order."""
    cmd_dir = _docs_dir(lang) / "commands"
    if not cmd_dir.is_dir():
        return []
    return [
        m[1]
        for page in sorted(cmd_dir.glob("*.md"))
        for m in BLOCK.finditer(page.read_text(encoding="utf-8"))
    ]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lang", choices=("en", "zh"), default="en")
    args = parser.parse_args()
    loaded_facts = load_facts(args.lang)
    for page in pages(lang=args.lang):
        updated = render(page.read_text(encoding="utf-8"), lang=args.lang, facts=loaded_facts)
        page.write_text(updated, encoding="utf-8")
    docs_list = documented(lang=args.lang)
    missing = sorted(set(commands()) - set(docs_list))
    print(f"[{args.lang}] {len(docs_list)} commands written")
    for name in missing:
        print(f"no block for {name}")
