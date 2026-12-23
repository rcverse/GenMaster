"""Read, install or remove the packaged operator skill."""

from __future__ import annotations

from enum import Enum
from pathlib import Path

import typer

from genmaster.app import skills
from genmaster.app.errors import INVALID_REQUEST, AppError
from genmaster.cli.commands._shared import (
    CommandOutput,
    app_call,
    invocation_context,
    require_permission,
)
from genmaster.cli.context import OutputFormat
from genmaster.cli.results import CancelledResult, DryRunResult

TITLE = "GenMaster · Skill"


class SkillAgentChoice(str, Enum):
    claude = "claude"
    agents = "agents"


def skill(
    ctx: typer.Context,
    agent: SkillAgentChoice | None = typer.Option(
        None,
        "--agent",
        help=(
            "Install for one agent only: claude (a real copy in ~/.claude/skills) or agents "
            "(~/.agents/skills). Omit for ~/.agents/skills plus a ~/.claude/skills symlink. "
            "With --remove, the one agent to remove it for."
        ),
    ),
    print_: bool = typer.Option(
        False,
        "--print",
        help="Print the skill with absolute reference paths; installs nothing.",
    ),
    remove: bool = typer.Option(
        False,
        "--remove",
        help=(
            "Delete the installed skill: only a copy or link that GenMaster installed, after "
            "showing what would go."
        ),
    ),
    force: bool = typer.Option(
        False,
        "--force",
        help="Grant permission to replace or remove an installed skill that differs.",
    ),
    dry_run: bool = typer.Option(
        False,
        "--dry-run",
        help="Show what would be installed or removed, and whether an installed copy differs.",
    ),
    yes: bool = typer.Option(
        False, "--yes", help="Grant permission to install or remove; required headlessly."
    ),
) -> None:
    """Read the GenMaster operator skill, or install or remove it for coding agents."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "skill")
    if print_:
        others = [
            flag
            for flag, given in (
                ("--agent", agent is not None),
                ("--remove", remove),
                ("--force", force),
                ("--dry-run", dry_run),
                ("--yes", yes),
            )
            if given
        ]
        if others:
            output.fail(
                AppError(
                    INVALID_REQUEST,
                    f"--print only reads the skill and takes no other option; "
                    f"remove {', '.join(others)}.",
                )
            )
        text = app_call(output, skills.print_skill)
        if context.output is OutputFormat.JSONL:
            output.result(text, title=TITLE)
        else:
            typer.echo(text.text, nl=not text.text.endswith("\n"))
        return

    chosen = agent.value if agent else None
    if remove:
        _remove(output, chosen, force=force, dry_run=dry_run, yes=yes)
        return
    plan = app_call(output, lambda: skills.plan_install(chosen, Path.home()))
    output.plan(plan, title=TITLE)
    if dry_run:
        output.result(DryRunResult(), title=TITLE)
        return
    app_call(output, lambda: skills.require_force(plan, force=force))
    if any(target.state != "current" for target in plan.targets) and not require_permission(
        output,
        granted=yes,
        prompt="Install the GenMaster skill to the locations above?",
        flag="--yes",
    ):
        output.result(CancelledResult(), title=TITLE)
        return
    output.result(app_call(output, lambda: skills.apply_install(plan, force=force)), title=TITLE)


def _remove(
    output: CommandOutput, agent: skills.SkillAgent | None, *, force: bool, dry_run: bool, yes: bool
) -> None:
    plan = app_call(output, lambda: skills.plan_removal(agent, Path.home()))
    output.plan(plan, title=TITLE)
    if dry_run:
        output.result(DryRunResult(), title=TITLE)
        return
    app_call(output, lambda: skills.require_removal_force(plan, force=force))
    if any(target.state != "keep" for target in plan.targets) and not require_permission(
        output, granted=yes, prompt="Delete the GenMaster skill shown above?", flag="--yes"
    ):
        output.result(CancelledResult(), title=TITLE)
        return
    output.result(app_call(output, lambda: skills.apply_removal(plan, force=force)), title=TITLE)
