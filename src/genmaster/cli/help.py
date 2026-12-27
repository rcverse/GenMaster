"""The help's lists of commands, with whole sentences."""

from __future__ import annotations

from textwrap import wrap
from typing import Any

from typer.core import TyperGroup


class Commands(TyperGroup):
    """A group whose list says all of each command's first sentence, wrapped under itself."""

    def format_commands(self, ctx: Any, formatter: Any) -> None:
        rows = []
        for name in self.list_commands(ctx):
            command = self.get_command(ctx, name)
            if command is not None and not command.hidden:
                rows.append((name, _first_sentence(command)))
        if not rows:
            return
        beside = max(len(name) for name, _ in rows) + 2
        with formatter.section("Commands"):
            margin = " " * formatter.current_indent
            room = max(20, formatter.width - len(margin) - beside)
            for name, sentence in rows:
                # At spaces alone: an option's name has hyphens and stays whole.
                for line in wrap(sentence, room, break_on_hyphens=False, break_long_words=False):
                    formatter.write(f"{margin}{name:<{beside}}{line}\n")
                    name = ""


def _first_sentence(command: Any) -> str:
    text = " ".join((command.short_help or command.help or "").split("\n\n")[0].split())
    sentence, stop, _ = text.partition(". ")
    return sentence + stop.strip()
