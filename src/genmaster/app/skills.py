"""Read and install the packaged GenMaster operator skill.

The skill ships inside the package at ``genmaster/skills/genmaster``. Installation copies
it into the user's agent directories, resolved from ``HOME``: a canonical copy under
``~/.agents/skills`` with a ``~/.claude/skills`` symlink to it, or one real copy for a
single agent. Where both directories are one folder, a single copy serves both. Targets are
compared directly — file bytes and symlink destination — so a plan says exactly what would
change before anything is written.
"""

from __future__ import annotations

import os
import re
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import genmaster
from genmaster.app.errors import INVALID_REQUEST, AppError

SkillAgent = Literal["claude", "agents"]
TargetState = Literal["create", "current", "would_replace"]

SKILL_NAME = "genmaster"


@dataclass(frozen=True)
class SkillText:
    """The packaged SKILL.md with its reference links made absolute."""

    text: str
    package_path: Path


@dataclass(frozen=True)
class SkillTarget:
    path: Path
    kind: Literal["copy", "symlink"]
    state: TargetState
    link_to: Path | None = None


@dataclass(frozen=True)
class SkillInstallPlan:
    """Every target an install would touch, classified before any write."""

    source: Path
    version: str
    targets: list[SkillTarget]
    force_required: bool
    # The other agent's path when both skills directories are one folder: the copy serves both.
    same_folder: Path | None = None


@dataclass(frozen=True)
class SkillTargetOutcome:
    path: Path
    outcome: Literal["installed", "current"]


@dataclass(frozen=True)
class SkillInstallResult:
    targets: list[SkillTargetOutcome]


def package_path() -> Path:
    return Path(genmaster.__file__).parent / "skills" / SKILL_NAME


def print_skill() -> SkillText:
    """Return SKILL.md with each ``references/…`` link rewritten to its package path."""

    source = package_path()
    text = (source / "SKILL.md").read_text(encoding="utf-8")
    text = re.sub(r"\]\((references/[^)]+)\)", lambda m: f"]({source / m.group(1)})", text)
    return SkillText(text=text, package_path=source)


def plan_install(agent: SkillAgent | None, home: Path) -> SkillInstallPlan:
    source = package_path()
    canonical = home / ".agents" / "skills" / SKILL_NAME
    claude = home / ".claude" / "skills" / SKILL_NAME
    same_folder = None
    if agent == "agents":
        targets = [_copy_target(canonical, source)]
    elif agent == "claude":
        targets = [_copy_target(claude, source)]
    elif claude.parent.resolve() == canonical.parent.resolve():
        targets = [_copy_target(canonical, source)]
        same_folder = claude
    else:
        targets = [_copy_target(canonical, source), _symlink_target(claude, canonical)]
    return SkillInstallPlan(
        source=source,
        version=genmaster.__version__,
        targets=targets,
        force_required=any(target.state == "would_replace" for target in targets),
        same_folder=same_folder,
    )


def require_force(plan: SkillInstallPlan, *, force: bool) -> None:
    """Refuse, before any write, to replace a differing target without --force."""

    if plan.force_required and not force:
        replaced = [str(t.path) for t in plan.targets if t.state == "would_replace"]
        raise AppError(
            INVALID_REQUEST,
            "Installing would replace a skill that differs from this version: "
            f"{', '.join(replaced)}. Re-run with --force to replace it.",
            details={"required_flag": "--force", "would_replace": replaced},
        )


def apply_install(plan: SkillInstallPlan, *, force: bool) -> SkillInstallResult:
    """Write every target that is not current; refuse a differing target without force."""

    require_force(plan, force=force)
    outcomes = []
    for target in plan.targets:
        if target.state == "current":
            outcomes.append(SkillTargetOutcome(target.path, "current"))
            continue
        try:
            if target.kind == "copy":
                _write_copy(plan.source, target.path)
            else:
                assert target.link_to is not None
                _write_symlink(target.path, target.link_to)
        except OSError as error:
            raise AppError(
                INVALID_REQUEST, f"Could not install the skill at {target.path}: {error}"
            ) from error
        outcomes.append(SkillTargetOutcome(target.path, "installed"))
    return SkillInstallResult(outcomes)


def _files(root: Path) -> dict[Path, bytes]:
    return {
        path.relative_to(root): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }


def _links_to_itself(path: Path) -> bool:
    if not path.is_symlink():
        return False
    target = path.parent / os.readlink(path)
    return target.name == path.name and target.parent.resolve() == path.parent.resolve()


def _copy_target(path: Path, source: Path) -> SkillTarget:
    # A link to itself holds no skill, so writing over it replaces nothing.
    if not os.path.lexists(path) or _links_to_itself(path):
        state: TargetState = "create"
    elif path.is_dir() and not path.is_symlink() and _files(path) == _files(source):
        state = "current"
    else:
        state = "would_replace"
    return SkillTarget(path=path, kind="copy", state=state)


def _symlink_target(path: Path, link_to: Path) -> SkillTarget:
    if not os.path.lexists(path):
        state: TargetState = "create"
    elif path.is_symlink() and Path(os.readlink(path)) == link_to:
        state = "current"
    else:
        state = "would_replace"
    return SkillTarget(path=path, kind="symlink", state=state, link_to=link_to)


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif os.path.lexists(path):
        path.unlink()


def _write_copy(source: Path, path: Path) -> None:
    # Build the new copy beside the target, then swap, so an interruption never leaves
    # a half-written skill where an agent would load it.
    path.parent.mkdir(parents=True, exist_ok=True)
    staging = path.with_name(f".{path.name}.installing")
    _remove(staging)
    shutil.copytree(source, staging, ignore=shutil.ignore_patterns("__pycache__"))
    _remove(path)
    staging.rename(path)


def _write_symlink(path: Path, link_to: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    _remove(path)
    path.symlink_to(link_to, target_is_directory=True)
