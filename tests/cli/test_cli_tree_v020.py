from __future__ import annotations

import ast
import json
import re
import tomllib
from pathlib import Path

import typer
from typer.main import get_command
from typer.testing import CliRunner

from genmaster import __version__
from genmaster.cli.app import app

EXPECTED_LEAVES = {
    "setup",
    "skill",
    "workspace",
    "project create",
    "project list",
    "project show",
    "project update",
    "project configure",
    "project reset",
    "project remove",
    "recipe create",
    "recipe list",
    "recipe show",
    "recipe update",
    "recipe duplicate",
    "recipe configure",
    "sample-set create",
    "sample-set list",
    "sample-set show",
    "sample run",
    "sample compare",
    "run start",
    "run apply",
    "run one-shot",
    "run list",
    "run status",
    "run stop",
    "run batch-collect",
    "run inspect",
    "run resolve",
    "run resume",
    "run accept",
    "run skip",
    "run export",
    "run label",
}


def _leaves(command, prefix: tuple[str, ...] = ()) -> set[str]:
    commands = getattr(command, "commands", None)
    if commands is None:
        return {" ".join(prefix)}
    result: set[str] = set()
    for name, child in commands.items():
        result.update(_leaves(child, (*prefix, name)))
    return result


def test_only_v020_command_tree_is_registered() -> None:
    assert _leaves(get_command(app)) == EXPECTED_LEAVES


def test_typer_is_pinned_without_a_direct_click_dependency() -> None:
    project = tomllib.loads(
        (Path(__file__).parents[2] / "pyproject.toml").read_text(encoding="utf-8")
    )["project"]

    assert "typer==0.29.3" in project["dependencies"]
    assert not any(dependency.lower().startswith("click") for dependency in project["dependencies"])


def test_global_options_are_fixed_and_old_output_modes_are_gone() -> None:
    help_result = CliRunner().invoke(app, ["--help"])
    assert help_result.exit_code == 0
    assert "--version" in help_result.stdout
    assert "--workspace" in help_result.stdout
    assert "--output" in help_result.stdout
    assert "--no-input" in help_result.stdout
    assert "--json" not in help_result.stdout
    assert "human or jsonl" in help_result.stdout


def test_version_prints_package_version() -> None:
    result = CliRunner().invoke(app, ["--version"])

    assert result.exit_code == 0
    assert result.stdout.strip() == __version__


def test_root_help_explains_workflow_policy_and_drill_down() -> None:
    result = CliRunner().invoke(app, ["--help"])

    assert result.exit_code == 0
    assert "Project -> Recipe -> Sample" in result.stdout
    assert "Run -> Job -> Attempt" in result.stdout
    assert "before the command" in result.stdout
    assert "guided" in result.stdout.lower()
    assert "atomic" in result.stdout.lower()
    assert "--no-input" in result.stdout
    assert "--output jsonl" in result.stdout
    assert "project --help" in result.stdout


def test_help_describes_high_risk_and_list_option_semantics() -> None:
    runner = CliRunner()
    expectations = {
        ("project", "create"): ("exactly one", "repeatable"),
        ("recipe", "create"): ("default", "customized", "repeatable", "schema"),
        ("run", "resume"): ("unfinished", "pending", "rerun-resolved", "repeatable"),
        ("run", "export"): ("repeatable", "COLUMN=NAME", "partial"),
        ("run", "resolve"): ("interactive", "run status"),
    }
    for command, fragments in expectations.items():
        result = runner.invoke(app, [*command, "--help"])
        assert result.exit_code == 0, (command, result.stderr)
        output = result.stdout.lower()
        assert all(fragment.lower() in output for fragment in fragments), command


def test_usage_errors_keep_typer_exit_status() -> None:
    runner = CliRunner()

    unknown = runner.invoke(app, ["unknown"])
    missing = runner.invoke(app, ["project", "show"])

    assert unknown.exit_code == 2
    assert "No such command" in unknown.stderr
    assert missing.exit_code == 2
    assert "Missing argument" in missing.stderr


def test_completion_uses_typer_dispatch(monkeypatch) -> None:
    monkeypatch.setenv("SHELL", "/bin/zsh")
    monkeypatch.setenv("_TYPER_COMPLETE_TEST_DISABLE_SHELL_DETECTION", "1")

    result = CliRunner().invoke(
        app,
        ["--show-completion", "zsh"],
        prog_name="genmaster",
    )

    assert result.exit_code == 0
    assert "compdef _genmaster_completion genmaster" in result.stdout


def test_typer_cancellation_is_not_reported_as_unexpected(monkeypatch) -> None:
    from genmaster.cli import app as cli_app

    monkeypatch.setattr(cli_app, "run_setup", lambda _context: (_ for _ in ()).throw(typer.Abort()))

    result = CliRunner().invoke(app, ["setup"])

    assert result.exit_code == 1
    assert "Unexpected error" not in result.stderr


def test_closed_stdin_jsonl_command_emits_one_terminal_record(tmp_path: Path) -> None:
    result = CliRunner().invoke(
        app,
        [
            "--workspace",
            str(tmp_path / "genmaster"),
            "--output",
            "jsonl",
            "project",
            "list",
        ],
        input="",
    )

    assert result.exit_code == 0
    records = [json.loads(line) for line in result.stdout.splitlines()]
    assert len(records) == 1
    assert records[0]["protocol"] == "genmaster/v3"
    assert records[0]["event"] == "result"
    assert records[0]["data"] == []


def test_guided_command_refuses_jsonl_without_prompting(tmp_path: Path) -> None:
    result = CliRunner().invoke(
        app,
        [
            "--workspace",
            str(tmp_path / "genmaster"),
            "--output",
            "jsonl",
            "setup",
        ],
        input="",
    )

    assert result.exit_code == 1
    record = json.loads(result.stdout)
    assert record["event"] == "error"
    assert record["data"]["code"] == "needs_terminal"


def test_run_resolve_refuses_noninteractive_modes_with_atomic_alternatives(
    tmp_path: Path,
) -> None:
    alternatives = ["status", "inspect", "resume", "accept", "skip", "export"]
    runner = CliRunner()

    for option in (["--no-input"], ["--output", "jsonl"]):
        result = runner.invoke(
            app,
            ["--workspace", str(tmp_path / "genmaster"), *option, "run", "resolve", "demo"],
            input="",
        )
        assert result.exit_code == 1
        output = result.stdout + result.stderr
        assert all(f"run {name}" in output for name in alternatives)


def test_guided_command_has_no_generic_completion_page(monkeypatch) -> None:
    from genmaster.cli import app as cli_app

    monkeypatch.setattr(cli_app, "run_setup", lambda _context: None)

    result = CliRunner().invoke(app, ["setup"])

    assert result.exit_code == 0
    assert result.stdout == ""


def test_cli_modules_import_only_allowed_package_layers() -> None:
    cli_root = Path(__file__).parents[2] / "src/genmaster/cli"
    forbidden = {
        "genmaster.project",
        "genmaster.runs",
        "genmaster.providers",
        "genmaster.csv_input",
        "genmaster.file_input",
        "genmaster.logs",
    }
    violations: list[str] = []
    for path in sorted(cli_root.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(tree):
            names: list[str] = []
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module]
            for name in names:
                if any(name == item or name.startswith(f"{item}.") for item in forbidden):
                    violations.append(f"{path.relative_to(cli_root)}: {name}")
    assert violations == []


def test_every_leaf_help_has_an_example() -> None:
    runner = CliRunner()
    for leaf in sorted(EXPECTED_LEAVES):
        result = runner.invoke(app, [*leaf.split(), "--help"])
        assert result.exit_code == 0, (leaf, result.stderr)
        assert "Examples" in result.stdout, leaf


def test_help_prints_every_option_name_and_example_line_whole_at_narrow_widths() -> None:
    """An agent composes commands from help it reads through a pipe, often 80 columns or none."""

    root = get_command(app)
    commands = {tuple(leaf.split()): root for leaf in EXPECTED_LEAVES}
    for path in commands:
        for name in path:
            commands[path] = commands[path].commands[name]  # type: ignore[attr-defined]
    commands[()] = root
    runner = CliRunner()
    problems: list[tuple[str, str, str]] = []
    for width in ("80", None):
        env = {"COLUMNS": width} if width else {}
        for path, command in commands.items():
            result = runner.invoke(app, [*path, "--help"], env=env)
            assert result.exit_code == 0, (path, result.stderr)
            where = (f"COLUMNS={width}", " ".join(path) or "genmaster")
            names = {
                opt
                for param in command.params
                for opt in [*param.opts, *param.secondary_opts]
                if opt.startswith("--")
            }
            for name in sorted(names):
                if not re.search(rf"{re.escape(name)}(?![\w-])", result.stdout):
                    problems.append((*where, f"cut option {name}"))
            printed = {line.strip() for line in result.stdout.splitlines()}
            for line in f"{command.help or ''}\n{command.epilog or ''}".splitlines():
                if line.strip().startswith("genmaster ") and line.strip() not in printed:
                    problems.append((*where, f"broken example {line.strip()}"))
    assert problems == [], "\n".join(" | ".join(problem) for problem in problems)


def test_project_create_help_names_the_generated_and_reserved_columns() -> None:
    result = CliRunner().invoke(app, ["project", "create", "--help"])

    assert result.exit_code == 0
    text = " ".join(result.stdout.split())
    assert "adds id first and attachment last" in text
    assert "--column id or --column attachment is refused" in text
    assert "only the generated id and attachment columns" in text


def test_one_shot_base_url_help_matches_recipe_create() -> None:
    wording = "Custom provider base URL where supported, including Gemini proxies."
    for command in (["run", "one-shot"], ["recipe", "create"]):
        result = CliRunner().invoke(app, [*command, "--help"])
        assert result.exit_code == 0
        text = " ".join(result.stdout.split())
        assert wording in text, command
        assert "for the openai-chat protocol" not in text, command


def test_retry_count_help_names_transport_and_eligible_reply_retries() -> None:
    for command in (["recipe", "create"], ["recipe", "update"], ["run", "one-shot"]):
        result = CliRunner().invoke(app, [*command, "--help"])
        assert result.exit_code == 0
        text = " ".join(result.stdout.split())
        assert "transport proves nothing was sent" in text, command
        assert "after 429" in text, command
        assert "503 with usable Retry-After" in text, command
        assert "after request failure" not in text and "request retry count" not in text, command


def test_export_save_override_help_describes_a_run_local_override() -> None:
    result = CliRunner().invoke(
        app, ["run", "export", "--help"], env={"COLUMNS": "200", "TERM": "dumb"}
    )

    assert result.exit_code == 0
    assert "project's defaults" not in result.stdout
    assert "later exports of this run" in " ".join(result.stdout.split())


def test_key_lookup_order_is_named_in_help_reference_and_guide() -> None:
    # Which variable: the recipe's --api-key-env, else the format default. Where its value
    # comes from: the project's .env first, then the process environment.
    result = CliRunner().invoke(app, ["project", "configure", "--help"])
    assert result.exit_code == 0, result.stderr
    help_text = " ".join(result.stdout.split())
    assert "saves the key in the project's .env" in help_text
    assert "then the process environment" in help_text
    root = Path(__file__).resolve().parents[2]
    reference = " ".join((root / "docs/cli-reference.md").read_text().split())
    assert "### API keys" in (root / "docs/cli-reference.md").read_text()
    for fragment in ("`--api-key-env`", "`GEMINI_API_KEY`", "`OPENAI_API_KEY`",
                     "the project's `.env` first, then the process environment"):
        assert fragment in reference, fragment
    guide = " ".join((root / "docs/guide.md").read_text().split())
    assert "the project's `.env` first, then the process environment" in guide
