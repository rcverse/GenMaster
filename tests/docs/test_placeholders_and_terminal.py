"""Tests for angle-bracket placeholders and dark-palette terminal rendering in docs."""

import importlib.util
import re
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]


def _load(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_pages_highlights_arbitrary_angle_bracket_placeholders_escaped() -> None:
    pages = _load("site_pages_t1", ROOT / "site/docs/pages.py")
    labels = pages.LOCALE_LABELS["en"]

    typed_html = (
        '<div class="language-bash"><pre>'
        "genmaster run start &lt;project&gt; --recipe &lt;recipe&gt; --limit &lt;n&gt; "
        "--show-row=&lt;row&gt; --id &lt;plan-id&gt;\n"
        "</pre></div>"
    )
    rendered = pages._window(pages.BLOCK.search(typed_html), labels)
    assert '<span class="own">&lt;project&gt;</span>' in rendered
    assert '<span class="own">&lt;recipe&gt;</span>' in rendered
    assert '<span class="own">&lt;n&gt;</span>' in rendered
    assert '<span class="own">&lt;row&gt;</span>' in rendered
    assert '<span class="own">&lt;plan-id&gt;</span>' in rendered
    # Never leak raw unescaped angle-bracket tags into the DOM
    assert "<project>" not in rendered
    assert "<plan-id>" not in rendered

    # Paths containing <placeholder> get the placeholder highlighted cleanly too
    path_html = (
        '<div class="language-bash"><pre>'
        "head -n 1 genmaster/projects/&lt;project&gt;/inputs/source.csv\n"
        "</pre></div>"
    )
    path_rendered = pages._window(pages.BLOCK.search(path_html), labels)
    assert '<span class="own">&lt;project&gt;</span>' in path_rendered

    # Usage form block renders literal words bold and <placeholder> as .own
    usage_html = (
        '<div class="language-text"><pre>'
        "genmaster run start &lt;project&gt; [&lt;run&gt;] [OPTIONS]\n"
        "</pre></div>"
    )
    usage_rendered = pages._window(pages.BLOCK.search(usage_html), labels)
    assert '<pre class="usage">' in usage_rendered
    assert "<b>genmaster</b>" in usage_rendered
    assert "<b>run</b>" in usage_rendered
    assert "<b>start</b>" in usage_rendered
    assert '<span class="own">&lt;project&gt;</span>' in usage_rendered
    assert '<span class="own">&lt;run&gt;</span>' in usage_rendered

    global_usage_html = (
        '<div class="language-text"><pre>'
        "genmaster [GLOBAL OPTIONS] &lt;command&gt;\n"
        "</pre></div>"
    )
    global_rendered = pages._window(pages.BLOCK.search(global_usage_html), labels)
    assert '<pre class="usage">' in global_rendered
    assert '<span class="own">&lt;command&gt;</span>' in global_rendered


def test_cli_reference_emits_angle_bracket_placeholders() -> None:
    reference = _load("cli_ref_t1", ROOT / "scripts/cli_reference.py")
    cmds = reference.commands()

    root_block = reference.block("genmaster", cmds["genmaster"])
    assert "```text\ngenmaster [GLOBAL OPTIONS] <command>\n```" in root_block
    assert "`--workspace <path>`" in root_block

    start_block = reference.block("genmaster run start", cmds["genmaster run start"])
    assert "```text\ngenmaster run start <project> [OPTIONS]\n```" in start_block
    assert "| `<project>` |" in start_block
    assert "| `--recipe <name>` |" in start_block
    assert "| `--limit <n>` |" in start_block
    assert "| `--show-row <row>` |" in start_block

    # Check ZH mode shares the exact same <placeholder> syntax
    zh_facts = reference.load_facts("zh")
    zh_start = reference.block(
        "genmaster run start", cmds["genmaster run start"], lang="zh", facts=zh_facts
    )
    assert "```text\ngenmaster run start <project> [OPTIONS]\n```" in zh_start
    assert "| `<project>` |" in zh_start
    assert "| `--recipe <name>` |" in zh_start

    # Examples in cli_reference.toml should not leave bare ALL-CAPS placeholders
    bare_pat = (
        r"(?<![A-Z_])\b(PROJECT|RECIPE|RUN|ID|JOB|ATTEMPT|MODEL|PATH|NAME|FORMAT|COLUMN|ROW)\b"
    )
    for name, facts in reference.FACTS["commands"].items():
        example = facts["example"]
        bare = re.findall(bare_pat, example)
        assert not bare, f"bare placeholder {bare} left in {name}: {example}"
