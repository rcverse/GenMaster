"""Typed terminal values for CLI-level outcomes, and the closed result surface.

Every value a command hands to ``CommandOutput.result`` inhabits
``TerminalResult`` — including dry-run and cancellation outcomes, which the
command layer itself decides. Both output modes then render or serialize a
known shape; a bare mapping is rejected instead of crashing the human renderer
or drifting the JSONL protocol.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Union

from genmaster.app import answers, projects, recipes, resolution, runs, samples, skills


@dataclass(frozen=True)
class DryRunResult:
    """Terminal record for --dry-run: the plan was shown; nothing executed."""

    executed: bool = False


@dataclass(frozen=True)
class ExecutionCancelledResult:
    """Terminal record when the operator declines an execution permission prompt."""

    executed: bool = False
    cancelled: bool = True


@dataclass(frozen=True)
class CancelledResult:
    """Terminal record when the operator declines a destructive mutation."""

    cancelled: bool = True


TerminalResult = Union[
    DryRunResult,
    ExecutionCancelledResult,
    CancelledResult,
    projects.ProjectResult,
    projects.ProjectSummary,
    projects.ProjectView,
    projects.ApiKeyStatus,
    projects.WorkspaceStatus,
    recipes.RecipeSummary,
    recipes.RecipeView,
    runs.ProductionRunResult,
    runs.WrapperRunResult,
    runs.RunSummary,
    runs.RunStatusResult,
    runs.ResumeRunResult,
    runs.AcceptAttemptResult,
    runs.SkipJobResult,
    runs.ExportResult,
    runs.StopRunResult,
    runs.RunInspectionResult,
    answers.RunAnswersView,
    resolution.RunResolutionView,
    resolution.ResolutionJobView,
    samples.SampleRunResult,
    samples.SampleSetSummary,
    samples.SampleSetView,
    samples.ComparisonResult,
    skills.SkillText,
    skills.SkillInstallResult,
    skills.SkillRemovalResult,
]
