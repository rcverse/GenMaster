"""Atomic workspace introspection command."""

from __future__ import annotations

import typer

from genmaster.app import projects
from genmaster.cli.commands._shared import CommandOutput, app_call, invocation_context


def workspace(ctx: typer.Context) -> None:
    """Show the resolved workspace root, its on-disk existence, and its project count."""
    context = invocation_context(ctx)
    output = CommandOutput(context, "workspace")
    status = app_call(output, lambda: projects.workspace_status(context.workspace_root))
    output.result(status, title="GenMaster · Workspace")
