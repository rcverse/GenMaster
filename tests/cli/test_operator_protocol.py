"""Document the terminal variants and preparation boundary operators actually receive."""

import re
from pathlib import Path

from genmaster.cli.jsonl import to_json_value
from genmaster.cli.results import DryRunResult, ExecutionCancelledResult

ROOT = Path(__file__).resolve().parents[2]


def _flat(relative: str) -> str:
    return re.sub(r"\s+", " ", (ROOT / relative).read_text())


def test_docs_describe_saved_previews_and_their_single_use():
    command = _flat("docs/commands/run.md")
    assert "An ID works once" in command
    assert "`--yes` without a saved preview has no protection against running twice" in command
    files = _flat("docs/reference/files.md")
    assert "`plans/<plan-id>.jsonl`" in files
    assert "`previewed`" in files and "`applied`" in files
    assert "`plan_id`" in _flat("docs/reference/output.md")


def test_output_reference_names_the_unexecuted_result_fields():
    text = _flat("docs/reference/output.md")
    for result in [DryRunResult(), ExecutionCancelledResult()]:
        for field, value in to_json_value(result).items():
            assert f'`"{field}": {str(value).lower()}`' in text


def test_batch_page_covers_rows_that_cannot_be_prepared():
    text = _flat("docs/how-to/batch.md")
    assert "becomes `failed_request` and is left out of the batch" in text
    assert "If no row can be prepared, the command fails and no batch is made" in text


def test_batch_page_uses_batch_collect_and_never_promises_a_resubmission():
    text = _flat("docs/how-to/batch.md")
    assert "run batch-collect" in text
    assert "run status --wait" not in text
    assert "run status PROJECT RUN --wait" not in text
    assert "48 hours" in text
    assert "GenMaster never submits it again on its own" in text
    assert "that does not prove none exists" in text


SKILL = ROOT / "src/genmaster/skills/genmaster"


def test_operator_protocol_requires_data_sending_consent():
    # Moved from docs/for-agents.md with the protocol itself (phase 10, slice 5).
    text = re.sub(r"\s+", " ", (SKILL / "SKILL.md").read_text())
    assert "row content and attachment bytes" in text
    assert "before the first spend" in text
    assert "confirms" in text


def test_docs_describe_watching_stopping_and_live_attachments():
    run_page = _flat("docs/how-to/run.md")
    for phrase in ["run apply --id", "run stop", "--watch", "Ctrl-C once", "Ctrl-C twice"]:
        assert phrase in run_page, phrase
    assert "attached files are read when they are sent" in _flat("docs/commands/run.md")
    assert "`observed_at`" in _flat("docs/reference/output.md")
    assert "--section api-key" in _flat("docs/how-to/provider.md")


def test_per_row_recipe_column_is_documented():
    page = _flat("docs/how-to/per-row.md")
    assert "project update mixed --default-recipe summary --recipe-field recipe" in page
    assert "[sample run](compare.md) ignores the column" in page
    assert "how-to/per-row.md" in _flat("docs/cli-reference.md")


def test_agent_protocol_links_contracts_and_retains_explicit_permissions():
    pointer = re.sub(r"\s+", " ", (ROOT / "docs/for-agents.md").read_text())
    for anchor in ["#saved-previews-and-plan-application", "#exit-status", "#operating-runs"]:
        assert anchor in pointer
    # The permission and credential rules moved with the protocol into the skill.
    core = re.sub(r"\s+", " ", (SKILL / "SKILL.md").read_text())
    for phrase in ["--rerun-resolved", "--abandon-batch",
                   "Never read, print, or transmit", "before the first spend"]:
        assert phrase.lower() in core.lower()
    recovery = re.sub(r"\s+", " ", (SKILL / "references/recovery.md").read_text())
    assert "--abandon-batch --dry-run" in recovery
    assert "approved application with `--yes`" in recovery
    assert "`operational_error`" in recovery
    assert "`possibly_billed_count`" in recovery
    assert "approved preview covers all selected rows" in recovery


def test_for_agents_points_to_the_packaged_skill():
    pointer = (ROOT / "docs/for-agents.md").read_text()
    flat = re.sub(r"\s+", " ", pointer)
    assert "genmaster skill --print" in flat
    assert "Ask before installing anything" in flat
    assert "cli-reference.md#agent-skill" in flat
    # The skill is read from the repository before anything is installed, and its
    # onboarding installs GenMaster.
    for heading in ["## 1. Check the fit",
                    "## 2. Reach the protocol before inspecting task data or installing",
                    "## 3. Follow its onboarding"]:
        assert heading in pointer
    assert "## 2. Install it" not in pointer
    skill_path = "src/genmaster/skills/genmaster/SKILL.md"
    assert skill_path in flat
    # Fit, the skill and hand-off only: the operating protocol stays in the skill.
    assert len(pointer.splitlines()) < 80
    readme = re.sub(r"\s+", " ", (ROOT / "README.md").read_text())
    assert "(#with-a-coding-agent)" in readme
    coding_agent = readme.split("### With a coding agent")[1].split("### From the terminal")[0]
    assert coding_agent.split("```text ")[1].split(" ```")[0] == (
        "Read https://github.com/rcverse/GenMaster/blob/main/docs/for-agents.md "
        "and help me install and set up GenMaster."
    )
    agent_page = _flat("docs/how-to/agent.md")
    assert skill_path in agent_page
    assert coding_agent.split("```text ")[1].split(" ```")[0] in agent_page
    agents = re.sub(r"\s+", " ", (ROOT / "AGENTS.md").read_text())
    assert "src/genmaster/skills/genmaster/" in agents
    llms = re.sub(r"\s+", " ", (ROOT / "llms.txt").read_text())
    assert "genmaster skill --print" in llms
    assert skill_path in llms and "onboarding" in llms


def test_for_agents_fit_check_names_the_skills_limits():
    # The packaged skill carries the limits for agents that never see the repository;
    # docs/for-agents.md needs them before install. Both must name the same ones.
    pointer = re.sub(r"\s+", " ", (ROOT / "docs/for-agents.md").read_text())
    intake = re.sub(r"\s+", " ", (SKILL / "references/intake.md").read_text())
    for limit in ["conversation or memory between rows", "tool calls", "streaming",
                  "image or audio output", "fallback between providers",
                  "cost estimate"]:
        assert limit in intake, limit
        assert limit in pointer, limit
    assert "Check batch support" in intake
    assert "provider batch except on Gemini" in pointer


def test_skill_command_contract_is_documented():
    page = _flat("docs/commands/workspace.md")
    index = _flat("docs/cli-reference.md")
    # The options themselves are generated from the CLI and checked in tests/docs.
    for phrase in ["~/.agents/skills/genmaster", "~/.claude/skills/genmaster", "`create`",
                   "`current`", "`would_replace`", "`force_required`", "`package_path`",
                   "refuses before writing anything"]:
        assert phrase in page, phrase
    assert "## Agent skill" in (ROOT / "docs/cli-reference.md").read_text()
    assert "genmaster skill --print" in index
    assert "genmaster skill --print" in _flat("docs/how-to/agent.md")
