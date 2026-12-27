"""Installed copies of the skill that no longer match, and `genmaster skill --remove`."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import genmaster
from tests.cli.test_skill_command import _invoke, _join_skill_folders, _records, _tree

VERSION = genmaster.__version__


@pytest.fixture
def home(tmp_path: Path) -> Path:
    return tmp_path


def _paths(home: Path) -> tuple[Path, Path]:
    return home / ".agents/skills/genmaster", home / ".claude/skills/genmaster"


def _install(home: Path, *args: str) -> None:
    result = _invoke(home, "skill", "--yes", *args)
    assert result.exit_code == 0, result.output


def _age(copy: Path, version: str = "0.1.0") -> None:
    """Make an installed copy the one an earlier GenMaster would have written."""
    text = (copy / "SKILL.md").read_text()
    (copy / "SKILL.md").write_text(text.replace(f'"{VERSION}"', f'"{version}"'))


def _workspace(home: Path) -> tuple[list[dict], str]:
    root = ["--workspace", str(home / "genmaster")]
    [record] = _records(_invoke(home, *root, "--output", "jsonl", "workspace"))
    return record["data"]["skill_differences"], _invoke(home, *root, "workspace").output


def _remove(home: Path, *args: str) -> tuple[int, list[dict]]:
    result = _invoke(home, "--output", "jsonl", "--no-input", "skill", "--remove", *args)
    return result.exit_code, _records(result)


def _flat(text: str) -> str:
    return " ".join(text.split())


def test_nothing_is_said_about_a_missing_or_matching_skill(home: Path) -> None:
    assert _workspace(home)[0] == []
    _install(home)
    differences, shown = _workspace(home)
    assert differences == []
    assert "Skill" not in shown


@pytest.mark.parametrize(
    ("agent", "place", "command"),
    [
        ([], 0, "genmaster skill --dry-run"),
        (["--agent", "agents"], 0, "genmaster skill --agent agents --dry-run"),
        (["--agent", "claude"], 1, "genmaster skill --agent claude --dry-run"),
    ],
)
def test_an_older_copy_is_named_by_workspace_and_by_the_dry_run(
    home: Path, agent: list[str], place: int, command: str
) -> None:
    _install(home, *agent)
    copy = _paths(home)[place]
    _age(copy)

    differences, shown = _workspace(home)
    assert differences == [
        {"path": str(copy), "installed_version": "0.1.0", "version": VERSION,
         "check_command": command}
    ]
    assert f"version 0.1.0, and this is {VERSION}" in _flat(shown)
    assert command in _flat(shown)

    preview = _invoke(home, *command.split()[1:])
    assert f"version 0.1.0, and this is {VERSION}" in _flat(preview.output)
    [plan, _] = _records(_invoke(home, "--output", "jsonl", *command.split()[1:]))
    assert plan["data"]["targets"][0]["installed_version"] == "0.1.0"


def test_a_changed_copy_of_this_version_is_named_too(home: Path) -> None:
    _install(home)
    with (_paths(home)[0] / "SKILL.md").open("a") as handle:
        handle.write("\nMy own note.\n")

    differences, shown = _workspace(home)
    assert [item["installed_version"] for item in differences] == [VERSION]
    assert "text differs" in _flat(shown)


def test_a_skill_from_somewhere_else_is_left_out(home: Path) -> None:
    canonical, claude = _paths(home)
    canonical.mkdir(parents=True)
    (canonical / "SKILL.md").write_text("---\nname: genmaster\n---\nmine\n")
    (home / "checkout").mkdir()
    claude.parent.mkdir(parents=True)
    claude.symlink_to(home / "checkout")

    assert _workspace(home)[0] == []
    code, records = _remove(home, "--yes", "--force")
    assert code == 0
    assert records[-1]["data"] == {
        "targets": [{"path": str(claude), "outcome": "kept"},
                    {"path": str(canonical), "outcome": "kept"}]
    }
    assert (canonical / "SKILL.md").exists() and claude.is_symlink()
    shown = _flat(_invoke(home, "skill", "--remove", "--dry-run").output)
    assert "not installed by GenMaster" in shown


def test_remove_deletes_the_copy_and_its_link(home: Path) -> None:
    _install(home)
    canonical, claude = _paths(home)
    neighbour = canonical.parent / "other-skill"
    neighbour.mkdir()

    code, [plan, outcome] = _remove(home, "--dry-run")
    assert code == 0
    assert plan["event"] == "plan"
    assert plan["data"]["targets"] == [
        {"path": str(claude), "kind": "symlink", "state": "remove", "installed_version": None},
        {"path": str(canonical), "kind": "copy", "state": "remove", "installed_version": VERSION},
    ]
    assert plan["data"]["force_required"] is False
    assert outcome["data"] == {"executed": False}
    assert canonical.is_dir()

    code, [_, refused] = _remove(home)
    assert code == 1
    assert refused["data"]["details"]["required_flag"] == "--yes"
    assert canonical.is_dir()

    code, [_, removed] = _remove(home, "--yes")
    assert code == 0
    assert [item["outcome"] for item in removed["data"]["targets"]] == ["removed", "removed"]
    assert not canonical.exists() and not claude.is_symlink()
    assert neighbour.is_dir()

    code, records = _remove(home, "--yes")
    assert code == 0
    assert records[-1]["data"] == {"targets": []}
    assert "no skill of GenMaster's to remove" in _flat(_invoke(home, "skill", "--remove").output)


def test_a_terminal_is_asked_before_anything_is_removed(
    home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _install(home)
    monkeypatch.setattr("genmaster.cli.interaction.stdin_is_interactive", lambda: True)

    declined = _invoke(home, "skill", "--remove", stdin="n\n")
    assert "Cancelled" in declined.output
    assert _paths(home)[0].is_dir()
    assert _invoke(home, "skill", "--remove", stdin="y\n").exit_code == 0
    assert not _paths(home)[0].exists()


@pytest.mark.parametrize("change", ["older", "edited", "added", "linked"])
def test_a_changed_copy_needs_force(home: Path, change: str) -> None:
    _install(home)
    canonical, claude = _paths(home)
    if change == "older":
        _age(canonical)
    elif change == "edited":
        (canonical / "references/send.md").write_text("mine")
    elif change == "added":
        (canonical / "notes.md").write_text("mine")
    else:
        (home / "kept").mkdir()
        (home / "kept/file").write_text("mine")
        (canonical / "kept").symlink_to(home / "kept")

    code, [plan, error] = _remove(home, "--yes")
    assert code == 1
    assert plan["data"]["force_required"] is True
    assert error["data"]["details"] == {
        "required_flag": "--force", "would_remove": [str(canonical)],
    }
    assert canonical.is_dir() and claude.is_symlink()

    assert _remove(home, "--force")[0] == 1
    assert canonical.is_dir()
    assert _remove(home, "--force", "--yes")[0] == 0
    assert not canonical.exists() and not claude.is_symlink()
    if change == "linked":
        assert (home / "kept/file").read_text() == "mine"


def test_remove_for_one_agent_leaves_the_other_but_no_broken_link(home: Path) -> None:
    canonical, claude = _paths(home)
    _install(home)
    assert _remove(home, "--agent", "claude", "--yes")[0] == 0
    assert canonical.is_dir() and not claude.is_symlink()

    _install(home, "--agent", "claude")
    assert _remove(home, "--agent", "agents", "--yes")[0] == 0
    assert not canonical.exists() and claude.is_dir()

    _invoke(home, "skill", "--force", "--yes")
    assert _remove(home, "--agent", "agents", "--yes")[0] == 0
    assert not canonical.exists() and not claude.is_symlink()


@pytest.mark.parametrize("link", [".claude/skills", ".claude", ".agents/skills"])
@pytest.mark.parametrize("agent", [[], ["--agent", "claude"], ["--agent", "agents"]])
def test_one_shared_folder_loses_its_one_copy(home: Path, link: str, agent: list[str]) -> None:
    _join_skill_folders(home, link)
    _install(home)
    _age(_paths(home)[0])
    assert len(_workspace(home)[0]) == 1

    code, records = _remove(home, "--yes", "--force", *agent)

    assert code == 0
    assert [item["outcome"] for item in records[-1]["data"]["targets"]] == ["removed"]
    assert not _paths(home)[0].exists() and not _paths(home)[1].exists()
    assert (home / link).is_symlink()


def test_the_link_to_itself_that_0_2_0_could_leave_is_removed(home: Path) -> None:
    _join_skill_folders(home, ".claude/skills")
    canonical, _ = _paths(home)
    canonical.symlink_to(canonical)

    assert _workspace(home)[0] == []
    assert _remove(home, "--yes")[0] == 0
    assert not canonical.is_symlink()


def test_print_and_remove_do_not_combine(home: Path) -> None:
    result = _invoke(home, "--output", "jsonl", "skill", "--print", "--remove")
    assert result.exit_code == 1
    assert re.search("remove --remove", _records(result)[0]["data"]["message"])


def test_removing_leaves_the_package_as_it_was(home: Path) -> None:
    package = Path(genmaster.__file__).parent / "skills" / "genmaster"
    before = _tree(package)
    _install(home)
    _remove(home, "--yes")
    assert _tree(package) == before


def test_an_old_copy_where_the_link_belongs_is_named_too(home: Path) -> None:
    _install(home, "--agent", "claude")
    same = _records(_invoke(home, "--output", "jsonl", "skill", "--dry-run"))[0]["data"]
    assert [item["installed_version"] for item in same["targets"]] == [None, None]

    _age(_paths(home)[1])
    old = _records(_invoke(home, "--output", "jsonl", "skill", "--dry-run"))[0]["data"]
    assert [item["installed_version"] for item in old["targets"]] == [None, "0.1.0"]


def test_workspace_still_answers_when_the_skills_folder_is_broken(home: Path) -> None:
    (home / ".claude").symlink_to(home / ".claude")
    _install(home, "--agent", "agents")

    assert _workspace(home)[0] == []
