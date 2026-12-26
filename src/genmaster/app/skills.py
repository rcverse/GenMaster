"""Read, install and remove the packaged GenMaster operator skill.

The skill ships inside the package at ``genmaster/skills/genmaster``. Installation copies
it into the user's agent directories, resolved from ``HOME``: a canonical copy under
``~/.agents/skills`` with a ``~/.claude/skills`` symlink to it, or one real copy for a
single agent. Where both directories are one folder, a single copy serves both. Targets are
compared directly — file bytes and symlink destination — so a plan says exactly what would
change before anything is written.

A copy is GenMaster's when its SKILL.md carries GenMaster's name and version. Removal deletes
only such copies and the links an install writes; anything else at those paths stays.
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
RemovalState = Literal["remove", "remove_changed", "keep"]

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
    # The version of a copy already here that differs from this one's; None otherwise.
    installed_version: str | None = None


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


@dataclass(frozen=True)
class SkillDifference:
    """One installed copy that is not this version's, and how to look at replacing it."""

    path: Path
    installed_version: str
    version: str
    check_command: str


@dataclass(frozen=True)
class SkillRemovalTarget:
    path: Path
    kind: Literal["copy", "symlink"]
    state: RemovalState
    installed_version: str | None = None


@dataclass(frozen=True)
class SkillRemovalPlan:
    """Everything at the skill's paths, classified before any deletion."""

    version: str
    targets: list[SkillRemovalTarget]
    force_required: bool


@dataclass(frozen=True)
class SkillRemovalOutcome:
    path: Path
    outcome: Literal["removed", "kept"]


@dataclass(frozen=True)
class SkillRemovalResult:
    targets: list[SkillRemovalOutcome]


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
    canonical, claude = _install_paths(home)
    same_folder = None
    if agent == "agents":
        targets = [_copy_target(canonical, source)]
    elif agent == "claude":
        targets = [_copy_target(claude, source)]
    elif _one_folder(canonical, claude):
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
                INVALID_REQUEST,
                f"Could not install the skill at {target.path}: {error}. An agent can also read "
                "it without an install.",
                next_steps=["genmaster skill --print"],
            ) from error
        outcomes.append(SkillTargetOutcome(target.path, "installed"))
    return SkillInstallResult(outcomes)


def installed_differences(home: Path) -> list[SkillDifference]:
    """Copies GenMaster installed that no longer match this version."""

    canonical, claude = _install_paths(home)
    try:
        if _one_folder(canonical, claude) or _is_link_to(claude, canonical):
            checks = [(canonical, "")]
        else:
            checks = [(canonical, " --agent agents"), (claude, " --agent claude")]
        return [
            SkillDifference(
                path, installed, genmaster.__version__, f"genmaster skill{agent} --dry-run"
            )
            for path, agent in checks
            if (installed := _differing_version(path)) is not None
        ]
    except (OSError, RuntimeError):
        # A folder that cannot be read is for the install to report, not for a glance at status.
        return []


def plan_removal(agent: SkillAgent | None, home: Path) -> SkillRemovalPlan:
    canonical, claude = _install_paths(home)
    if agent == "claude":
        paths = [claude]
    elif _one_folder(canonical, claude):
        paths = [canonical]
    elif agent == "agents" and not _is_link_to(claude, canonical):
        paths = [canonical]
    else:
        # The link comes first and goes with its copy, so it is never left pointing at nothing.
        paths = [claude, canonical]
    targets = [_removal_target(path, canonical) for path in paths if os.path.lexists(path)]
    return SkillRemovalPlan(
        version=genmaster.__version__,
        targets=targets,
        force_required=any(target.state == "remove_changed" for target in targets),
    )


def require_removal_force(plan: SkillRemovalPlan, *, force: bool) -> None:
    """Refuse, before any deletion, to delete a copy that differs without --force."""

    if plan.force_required and not force:
        changed = [str(t.path) for t in plan.targets if t.state == "remove_changed"]
        raise AppError(
            INVALID_REQUEST,
            "Removing would delete a skill that differs from this version, and it may hold "
            f"changes of yours: {', '.join(changed)}. Re-run with --force to delete it.",
            details={"required_flag": "--force", "would_remove": changed},
        )


def apply_removal(plan: SkillRemovalPlan, *, force: bool) -> SkillRemovalResult:
    """Delete what the plan names as GenMaster's; refuse a differing copy without force."""

    require_removal_force(plan, force=force)
    outcomes = []
    for target in plan.targets:
        if target.state == "keep":
            outcomes.append(SkillRemovalOutcome(target.path, "kept"))
            continue
        try:
            _remove(target.path)
        except OSError as error:
            raise AppError(
                INVALID_REQUEST, f"Could not remove the skill at {target.path}: {error}"
            ) from error
        outcomes.append(SkillRemovalOutcome(target.path, "removed"))
    return SkillRemovalResult(outcomes)


def _install_paths(home: Path) -> tuple[Path, Path]:
    return home / ".agents" / "skills" / SKILL_NAME, home / ".claude" / "skills" / SKILL_NAME


def _one_folder(canonical: Path, claude: Path) -> bool:
    return claude.parent.resolve() == canonical.parent.resolve()


def _is_link_to(path: Path, target: Path) -> bool:
    return path.is_symlink() and Path(os.readlink(path)) == target


def _installed_version(path: Path) -> str | None:
    """The version a GenMaster skill names in its header; None for anything else."""

    try:
        text = (path / "SKILL.md").read_text(encoding="utf-8")
    except (FileNotFoundError, NotADirectoryError, UnicodeDecodeError):
        return None
    header = re.match(r"---\n(.*?)\n---\n", text, re.DOTALL)
    if header is None or re.search(rf"^name: {SKILL_NAME}$", header[1], re.MULTILINE) is None:
        return None
    version = re.search(r'^ +genmaster-version: "([^"]+)"$', header[1], re.MULTILINE)
    return version[1] if version else None


def _differing_version(path: Path) -> str | None:
    """The version of the copy GenMaster installed here, when it is not this version's."""

    if path.is_symlink() or _files(path) == _files(package_path()):
        return None
    return _installed_version(path)


def _removal_target(path: Path, canonical: Path) -> SkillRemovalTarget:
    if path.is_symlink():
        ours = _links_to_itself(path) or (path != canonical and _is_link_to(path, canonical))
        return SkillRemovalTarget(path, "symlink", "remove" if ours else "keep")
    installed = _installed_version(path)
    if installed is None:
        return SkillRemovalTarget(path, "copy", "keep")
    same = _files(path) == _files(package_path())
    return SkillRemovalTarget(path, "copy", "remove" if same else "remove_changed", installed)


def _files(root: Path) -> dict[Path, bytes]:
    return {
        path.relative_to(root): path.read_bytes() if path.is_file() else b""
        for path in sorted(root.rglob("*"))
        if (path.is_file() or path.is_symlink()) and "__pycache__" not in path.parts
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
    installed = _differing_version(path)
    return SkillTarget(path=path, kind="copy", state=state, installed_version=installed)


def _symlink_target(path: Path, link_to: Path) -> SkillTarget:
    if not os.path.lexists(path):
        state: TargetState = "create"
    elif _is_link_to(path, link_to):
        state = "current"
    else:
        state = "would_replace"
    installed = _differing_version(path)
    return SkillTarget(path, "symlink", state, link_to=link_to, installed_version=installed)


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
