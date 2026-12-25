"""Every genmaster command shown in the documentation exists, with the options it shows."""

import importlib.util
import re
import shlex
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("cli_reference", ROOT / "scripts/cli_reference.py")
assert _spec and _spec.loader
reference = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(reference)

PAGES = [ROOT / "README.md", ROOT / "README.zh-CN.md", *sorted((ROOT / "docs").glob("*.md"))]
PAGES += [p for p in sorted((ROOT / "docs").glob("*/*.md")) if p.parent.name != "dev"]
PAGES += sorted((ROOT / "docs-zh").rglob("*.md"))
FENCE = re.compile(r"^```(?:bash|console)\n(.*?)^```", re.MULTILINE | re.DOTALL)
COMMANDS = reference.commands()


def _shown(page: Path) -> list[str]:
    """The genmaster command lines in a page's bash and console blocks, continuations joined."""
    lines = "\n".join(m[1] for m in FENCE.finditer(page.read_text())).replace("\\\n", " ")
    found = [line.strip().removeprefix("$ ") for line in lines.splitlines()]
    return [line for line in found if line.startswith("genmaster ")]


def _problem(line: str) -> str | None:
    words = shlex.split(line, comments=True)[1:]
    takes_value = {n: not o.is_flag for o in COMMANDS["genmaster"].params for n in o.opts}
    while words and words[0].startswith("--"):
        name = words.pop(0).split("=")[0]
        if name == "--help":
            return None
        if name not in takes_value:
            return f"unknown global option {name}"
        if takes_value[name] and words:
            words.pop(0)
    if not words:
        return None
    path = next((p for n in (2, 1) if (p := " ".join(["genmaster", *words[:n]])) in COMMANDS), None)
    if path is None:
        group = f"genmaster {words[0]} "
        listed = any(name.startswith(group) for name in COMMANDS)
        return None if listed and words[1:] == ["--help"] else "unknown command"
    known = {n for o in COMMANDS[path].params for n in [*o.opts, *o.secondary_opts]} | {"--help"}
    used = {w.split("=")[0] for w in words if w.startswith("--")}
    return f"unknown option {sorted(used - known)}" if used - known else None


@pytest.mark.parametrize("page", PAGES, ids=lambda p: str(p.relative_to(ROOT)))
def test_commands_shown_exist(page: Path) -> None:
    problems = {line: found for line in _shown(page) if (found := _problem(line))}
    assert not problems


def test_the_check_notices_a_wrong_command_and_a_wrong_option() -> None:
    assert _problem("genmaster run begin review") == "unknown command"
    assert _problem("genmaster run start review --sample 4") == "unknown option ['--sample']"
    assert _problem("genmaster --workspace W --no-input run start review --dry-run") is None
