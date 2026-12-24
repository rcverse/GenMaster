"""The command reference in docs/commands/ matches the installed CLI."""

import importlib.util
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("cli_reference", ROOT / "scripts/cli_reference.py")
assert _spec and _spec.loader
reference = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(reference)


def test_every_command_is_documented_once() -> None:
    assert Counter(reference.documented()) == Counter(reference.commands().keys())


def test_generated_blocks_match_the_cli() -> None:
    stale = [
        page.name
        for page in reference.pages()
        if reference.render(page.read_text()) != page.read_text()
    ]
    assert not stale, "run `uv run python scripts/cli_reference.py`"


def test_the_command_list_has_every_command_once() -> None:
    listed = [f"genmaster {name}" for step in reference.FACTS["steps"] for name in step["commands"]]
    assert Counter([*listed, "genmaster"]) == Counter(reference.commands().keys())
    known = {name.removeprefix("genmaster ") for name in reference.commands()}
    assert set(reference.FACTS["commands"]) == known


def test_every_argument_and_option_says_what_it_is() -> None:
    silent = [
        f"{path} {parameter.name}"
        for path, command in reference.commands().items()
        for parameter in command.params
        if not getattr(parameter, "hidden", False) and not (parameter.help or "").strip()
    ]
    assert not silent
