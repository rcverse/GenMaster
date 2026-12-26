"""`genmaster skill`: read the packaged operator skill, or install it under a temporary HOME."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from typer.testing import CliRunner, Result

import genmaster
from genmaster.cli.app import app

PACKAGE = Path(genmaster.__file__).parent / "skills" / "genmaster"


def _invoke(home: Path, *args: str, stdin: str | None = None) -> Result:
    return CliRunner().invoke(
        app, list(args), input=stdin, env={"HOME": str(home), "COLUMNS": "200", "TERM": "dumb"}
    )


def _records(result: Result) -> list[dict]:
    return [json.loads(line) for line in result.stdout.splitlines() if line.strip()]


def _tree(root: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(root)): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file() and "__pycache__" not in path.parts
    }


def _expected_print() -> str:
    text = (PACKAGE / "SKILL.md").read_text()
    return re.sub(r"\]\((references/[^)]+)\)", lambda m: f"]({PACKAGE / m.group(1)})", text)


def test_print_shows_the_packaged_skill_with_absolute_reference_links(tmp_path: Path) -> None:
    result = _invoke(tmp_path, "skill", "--print")

    assert result.exit_code == 0, result.stdout
    assert result.stdout.rstrip("\n") == _expected_print().rstrip("\n")
    assert "](references/" not in result.stdout
    for link in re.findall(r"\]\((/[^)]+)\)", result.stdout):
        assert Path(link).is_file(), link
    assert not (tmp_path / ".agents").exists() and not (tmp_path / ".claude").exists()


def test_print_in_jsonl_is_one_result_with_text_and_package_path(tmp_path: Path) -> None:
    result = _invoke(tmp_path, "--output", "jsonl", "skill", "--print")

    assert result.exit_code == 0, result.stdout
    [record] = _records(result)
    assert record["command"] == "skill"
    assert record["event"] == "result"
    assert record["data"] == {"text": _expected_print(), "package_path": str(PACKAGE)}


@pytest.mark.parametrize(
    "extra", [["--agent", "claude"], ["--force"], ["--dry-run"], ["--yes"]]
)
def test_print_with_any_other_option_is_an_invalid_request(
    tmp_path: Path, extra: list[str]
) -> None:
    result = _invoke(tmp_path, "--output", "jsonl", "skill", "--print", *extra)

    assert result.exit_code == 1
    [record] = _records(result)
    assert record["event"] == "error"
    assert record["data"]["code"] == "invalid_request"
    assert "--print" in record["data"]["message"]


def test_default_dry_run_plans_a_copy_and_a_symlink_and_writes_nothing(tmp_path: Path) -> None:
    result = _invoke(tmp_path, "--output", "jsonl", "skill", "--dry-run")

    assert result.exit_code == 0, result.stdout
    plan, outcome = _records(result)
    canonical = tmp_path / ".agents/skills/genmaster"
    assert plan["event"] == "plan"
    assert plan["data"]["source"] == str(PACKAGE)
    assert plan["data"]["version"] == genmaster.__version__
    assert plan["data"]["force_required"] is False
    assert plan["data"]["targets"] == [
        {
            "path": str(canonical),
            "kind": "copy",
            "state": "create",
            "link_to": None,
            "installed_version": None,
        },
        {
            "path": str(tmp_path / ".claude/skills/genmaster"),
            "kind": "symlink",
            "state": "create",
            "link_to": str(canonical),
            "installed_version": None,
        },
    ]
    assert outcome["event"] == "result" and outcome["data"] == {"executed": False}
    assert not (tmp_path / ".agents").exists() and not (tmp_path / ".claude").exists()


def test_human_dry_run_names_each_target_and_its_state_at_80_columns(tmp_path: Path) -> None:
    result = CliRunner().invoke(
        app, ["skill", "--dry-run"], env={"HOME": str(tmp_path), "COLUMNS": "80", "TERM": "dumb"}
    )

    assert result.exit_code == 0, result.stdout
    flat = re.sub(r"\s+", "", result.stdout)
    assert re.sub(r"\s+", "", str(tmp_path / ".agents/skills/genmaster")) in flat
    assert re.sub(r"\s+", "", str(tmp_path / ".claude/skills/genmaster")) in flat
    assert "create copy" in result.stdout and "create symlink" in result.stdout
    assert "…" not in result.stdout
    assert "nothing was executed" in result.stdout


def test_default_install_writes_the_canonical_copy_and_links_claude_to_it(
    tmp_path: Path,
) -> None:
    result = _invoke(tmp_path, "--output", "jsonl", "skill", "--yes")

    assert result.exit_code == 0, result.stdout
    canonical = tmp_path / ".agents/skills/genmaster"
    link = tmp_path / ".claude/skills/genmaster"
    assert _tree(canonical) == _tree(PACKAGE)
    assert link.is_symlink() and Path(link.readlink()) == canonical
    assert _records(result)[-1]["data"] == {
        "targets": [
            {"path": str(canonical), "outcome": "installed"},
            {"path": str(link), "outcome": "installed"},
        ]
    }

    again = _invoke(tmp_path, "--output", "jsonl", "skill")
    assert again.exit_code == 0, again.stdout
    plan, outcome = _records(again)
    assert [target["state"] for target in plan["data"]["targets"]] == ["current", "current"]
    assert [target["outcome"] for target in outcome["data"]["targets"]] == ["current", "current"]


def test_agent_agents_installs_only_the_canonical_copy(tmp_path: Path) -> None:
    result = _invoke(tmp_path, "--output", "jsonl", "skill", "--agent", "agents", "--yes")

    assert result.exit_code == 0, result.stdout
    assert _tree(tmp_path / ".agents/skills/genmaster") == _tree(PACKAGE)
    assert not (tmp_path / ".claude").exists()


def test_agent_claude_installs_a_real_copy_only(tmp_path: Path) -> None:
    result = _invoke(tmp_path, "--output", "jsonl", "skill", "--agent", "claude", "--yes")

    assert result.exit_code == 0, result.stdout
    target = tmp_path / ".claude/skills/genmaster"
    assert not target.is_symlink()
    assert _tree(target) == _tree(PACKAGE)
    assert not (tmp_path / ".agents").exists()


def test_a_differing_target_refuses_without_force_before_any_write(tmp_path: Path) -> None:
    old = tmp_path / ".claude/skills/genmaster"
    old.mkdir(parents=True)
    (old / "SKILL.md").write_text("an older skill\n")

    result = _invoke(tmp_path, "--output", "jsonl", "skill", "--yes")

    assert result.exit_code == 1
    plan, error = _records(result)
    assert [t["state"] for t in plan["data"]["targets"]] == ["create", "would_replace"]
    assert plan["data"]["force_required"] is True
    assert error["event"] == "error"
    assert "--force" in error["data"]["message"]
    assert error["data"]["details"]["required_flag"] == "--force"
    assert (old / "SKILL.md").read_text() == "an older skill\n"
    assert not (tmp_path / ".agents").exists()


def test_force_replaces_a_differing_copy_and_a_wrong_symlink(tmp_path: Path) -> None:
    canonical = tmp_path / ".agents/skills/genmaster"
    canonical.mkdir(parents=True)
    (canonical / "stale.md").write_text("stale\n")
    link = tmp_path / ".claude/skills/genmaster"
    link.parent.mkdir(parents=True)
    link.symlink_to(tmp_path / "elsewhere")

    result = _invoke(tmp_path, "--output", "jsonl", "skill", "--force", "--yes")

    assert result.exit_code == 0, result.stdout
    assert _tree(canonical) == _tree(PACKAGE)
    assert link.is_symlink() and Path(link.readlink()) == canonical
    leftovers = [p.name for p in canonical.parent.iterdir() if p.name != "genmaster"]
    assert leftovers == []


def test_headless_install_without_yes_requires_permission_and_writes_nothing(
    tmp_path: Path,
) -> None:
    result = _invoke(tmp_path, "--output", "jsonl", "skill")

    assert result.exit_code == 1
    plan, error = _records(result)
    assert plan["event"] == "plan"
    assert error["data"]["details"]["required_flag"] == "--yes"
    assert not (tmp_path / ".agents").exists() and not (tmp_path / ".claude").exists()


def test_declining_the_prompt_cancels_without_writing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("genmaster.cli.interaction.stdin_is_interactive", lambda: True)

    result = _invoke(tmp_path, "skill", stdin="n\n")

    assert result.exit_code == 0, result.stdout
    assert "Cancelled" in result.stdout
    assert not (tmp_path / ".agents").exists() and not (tmp_path / ".claude").exists()


def _join_skill_folders(home: Path, link: str) -> None:
    (home / ".agents/skills").mkdir(parents=True)
    if link == ".claude/skills":
        (home / ".claude").mkdir()
        (home / ".claude/skills").symlink_to(home / ".agents/skills")
    elif link == ".claude":
        (home / ".claude").symlink_to(home / ".agents")
    else:
        (home / ".agents/skills").rmdir()
        (home / ".claude/skills").mkdir(parents=True)
        (home / ".agents/skills").symlink_to(home / ".claude/skills")


@pytest.mark.parametrize("link", [".claude/skills", ".claude", ".agents/skills"])
def test_one_shared_skills_folder_gets_one_real_copy(tmp_path: Path, link: str) -> None:
    _join_skill_folders(tmp_path, link)

    plan, result = _records(_invoke(tmp_path, "--output", "jsonl", "skill", "--yes"))

    canonical = tmp_path / ".agents/skills/genmaster"
    claude = tmp_path / ".claude/skills/genmaster"
    assert [target["path"] for target in plan["data"]["targets"]] == [str(canonical)]
    assert plan["data"]["same_folder"] == str(claude)
    assert [target["path"] for target in result["data"]["targets"]] == [str(canonical)]
    assert not canonical.is_symlink()
    assert _tree(canonical) == _tree(claude) == _tree(PACKAGE)

    again = _records(_invoke(tmp_path, "--output", "jsonl", "skill", "--yes"))[-1]
    assert [target["outcome"] for target in again["data"]["targets"]] == ["current"]


def test_a_skill_linked_to_itself_is_repaired_without_force(tmp_path: Path) -> None:
    _join_skill_folders(tmp_path, ".claude/skills")
    canonical = tmp_path / ".agents/skills/genmaster"
    canonical.symlink_to(canonical)

    result = _invoke(tmp_path, "skill", "--yes")

    assert result.exit_code == 0, result.output
    assert "same folder" in result.output
    assert _tree(canonical) == _tree(PACKAGE)


def test_an_install_that_cannot_write_says_how_to_read_the_skill(tmp_path: Path) -> None:
    # A file where the folder must go fails for every user, unlike a permission bit.
    (tmp_path / ".agents").write_text("in the way")

    screen = _invoke(tmp_path, "skill", "--yes")
    [record] = [item for item in _records(_invoke(tmp_path, "--output", "jsonl", "skill", "--yes"))
                if item["event"] == "error"]

    assert screen.exit_code == 1
    assert "Could not install the skill" in screen.output
    assert "genmaster skill --print" in screen.output
    assert record["data"]["next_steps"] == ["genmaster skill --print"]
