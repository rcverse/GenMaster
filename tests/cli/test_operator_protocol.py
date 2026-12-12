"""Document the terminal variants and preparation boundary operators actually receive."""

import re
from pathlib import Path

import pytest

from genmaster.cli.jsonl import to_json_value
from genmaster.cli.results import DryRunResult, ExecutionCancelledResult

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("document", ["docs/cli-reference.md"])
def test_phase9_docs_describe_saved_apply_inspection_and_cleanup(document):
    text = re.sub(r"\s+", " ", (ROOT / document).read_text())
    assert (
        "Plans, dry runs, and inspect use local artifacts only, without provider clients or writes."
        not in text
    )
    for phrase in [
        "run apply --id",
        "plans/ID.jsonl",
        "plan_id",
        "run.apply",
        "--yes",
        "dispatch_contract_current",
        "attempt retry",
        "pre-publication",
        "forced termination",
        "consumption evidence",
    ]:
        assert phrase in text


@pytest.mark.parametrize("document", ["docs/cli-reference.md"])
def test_protocol_docs_distinguish_cli_terminal_variants(document):
    text = re.sub(r"\s+", " ", (ROOT / document).read_text())
    for result in [DryRunResult(), ExecutionCancelledResult()]:
        for field, value in to_json_value(result).items():
            assert f"data.{field}={str(value).lower()}" in text
    assert "run-result records" in text
    assert "preceding `plan` record" in text


@pytest.mark.parametrize("document", ["docs/cli-reference.md"])
def test_protocol_docs_distinguish_all_row_preparation_failure(document):
    text = re.sub(r"\s+", " ", (ROOT / document).read_text()).lower()
    assert "all rows" in text
    assert "no batch state" in text
    assert "failed_request" in text


@pytest.mark.parametrize("document", ["docs/cli-reference.md"])
def test_phase7_docs_use_batch_collect_for_retrieval(document):
    text = re.sub(r"\s+", " ", (ROOT / document).read_text())
    assert "run batch-collect" in text
    assert "run status --wait" not in text
    assert "run status PROJECT RUN --wait" not in text
    assert "48 hours" in text
    assert "submission ID" in text


SKILL = ROOT / "src/genmaster/skills/genmaster"


def test_operator_protocol_requires_data_sending_consent():
    # Moved from docs/for-agents.md with the protocol itself (phase 10, slice 5).
    text = re.sub(r"\s+", " ", (SKILL / "SKILL.md").read_text())
    assert "row content and attachment bytes" in text
    assert "before the first spend" in text
    assert "confirms" in text


@pytest.mark.parametrize("document", ["docs/cli-reference.md"])
def test_phase7_adjudication_documents_legacy_adoption_and_reconciliation(document):
    text = re.sub(r"\s+", " ", (ROOT / document).read_text())
    assert "Legacy" in text
    assert "8038f5a" in text
    assert "SDK create retries are disabled" in text
    assert "at least one reconciliation pass completed successfully" in text
    assert "not proof of a provider network read" in text


@pytest.mark.parametrize("document", ["docs/cli-reference.md"])
def test_phase8_docs_describe_confirmation_operating_and_export_contract(document):
    text = re.sub(r"\s+", " ", (ROOT / document).read_text())
    for phrase in [
        "run apply --id",
        "run stop",
        "--watch",
        "--section api-key",
        "observed_at",
        "first Ctrl-C",
        "second Ctrl-C",
        "plans/ID.jsonl",
        "csv",
        "jsonl",
    ]:
        assert phrase in text
    assert "attachment bytes remain live" in text.lower()
    assert "Routes are `plan`, `yes`, and `interactive`" in text


@pytest.mark.parametrize("document", ["docs/cli-reference.md"])
def test_stop_docs_describe_a_request_that_needs_no_process_inspection(document):
    text = re.sub(r"\s+", " ", (ROOT / document).read_text())
    assert "needs neither process inspection nor permission to signal" in text
    assert "A request names one owner" in text
    assert "liveness does not depend on it" in text
    # The signal-based caveat no longer describes how stop works.
    assert "between the final check and the signal" not in text


def test_conversion_instructions_have_one_canonical_home():
    maintenance = (ROOT / "docs/maintenance.md").read_text()
    for phrase in ["legacy-9.6/", "legacy-9.7/", "d811865", "run-local", "binding",
                   "Stop all GenMaster commands", "--apply", "nothing to do"]:
        assert phrase in maintenance
    for document in ["README.md", "docs/cli-reference.md", "docs/for-agents.md"]:
        text = (ROOT / document).read_text()
        assert "maintenance.md" in text
        assert "scripts/legacy_conversion.py" not in text


def test_per_row_recipe_column_is_documented():
    readme = re.sub(r"\s+", " ", (ROOT / "README.md").read_text())
    reference = re.sub(r"\s+", " ", (ROOT / "docs/cli-reference.md").read_text())
    assert "docs/cli-reference.md#per-row-recipes" in readme
    assert "### Per-row recipes" in reference
    assert "project update papers --default-recipe summary --recipe-field recipe" in reference
    assert "Sample runs ignore the column" in reference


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
    assert "[docs/for-agents.md](docs/for-agents.md)" in readme
    coding_agent = readme[readme.index("### With a coding agent"):readme.index("## Concepts")]
    assert skill_path in coding_agent and "onboarding" in coding_agent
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
    reference = re.sub(r"\s+", " ", (ROOT / "docs/cli-reference.md").read_text())
    readme = re.sub(r"\s+", " ", (ROOT / "README.md").read_text())
    assert "genmaster skill [--print] [--agent claude|agents] [--force] [--dry-run] [--yes]" in (
        reference
    )
    assert "## Agent skill" in reference
    for phrase in ["~/.agents/skills/genmaster", "~/.claude/skills/genmaster", "`create`",
                   "`current`", "`would_replace`", "`force_required`", "`package_path`",
                   "before any write"]:
        assert phrase in reference, phrase
    assert "genmaster skill --print" in readme
    assert "docs/cli-reference.md#agent-skill" in readme
