"""Bilingual (EN + ZH) website, documentation build, glossary and CLI reference scaffolding."""

import importlib.util
import json
import re
import subprocess
import sys
import tomllib
from collections import Counter
from pathlib import Path
from typing import Any
from urllib.parse import urljoin

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load_module(name: str, path: Path) -> Any:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _assert_same_shape(en: Any, zh: Any, trail: str = "") -> None:
    assert type(en) is type(zh), f"type mismatch at {trail}: {type(en)} vs {type(zh)}"
    if isinstance(en, dict):
        assert set(en.keys()) == set(zh.keys()), f"key mismatch at {trail}: {set(en) ^ set(zh)}"
        for key in en:
            _assert_same_shape(en[key], zh[key], f"{trail}.{key}" if trail else key)
    elif isinstance(en, list):
        assert len(en) == len(zh), f"length mismatch at {trail}: {len(en)} vs {len(zh)}"
        for i, (left, right) in enumerate(zip(en, zh, strict=True)):
            _assert_same_shape(left, right, f"{trail}[{i}]")
    elif isinstance(en, str):
        assert zh.strip(), f"empty translation at {trail}"


def test_locale_zh_matches_en_schema_and_renders() -> None:
    site_build = _load_module("site_build", ROOT / "site/build.py")
    zh_locale = json.loads((ROOT / "site/locale_zh.json").read_text(encoding="utf-8"))
    _assert_same_shape(site_build.EN_LOCALE, zh_locale)
    html = site_build.build_page(
        zh_locale,
        asset_prefix="../",
        lang_switch_href="../",
        lang_switch_lang="en",
        for_agents_href="https://github.com/rcverse/GenMaster/blob/main/docs-zh/for-agents.md",
    )
    assert '<html lang="zh-CN">' in html
    assert "../fonts/archivo-latin.woff2" in html
    assert "../favicon.svg" in html
    assert "{{" not in html


def test_cli_reference_zh_renders_sample_commands() -> None:
    reference = _load_module("cli_reference_i18n", ROOT / "scripts/cli_reference.py")
    zh_facts = reference.load_facts("zh")
    cmds = reference.commands()
    for name in ("genmaster setup", "genmaster run start", "genmaster run apply"):
        rendered = reference.block(name, cmds[name], lang="zh", facts=zh_facts)
        assert "| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |" in rendered
        assert f"```text\n{name}" in rendered
        if name != "genmaster setup":
            assert "| 作用 |" in rendered
            if name == "genmaster run start":
                assert "| 参数 | 说明 |" in rendered
    rendered_page = reference.render(
        "<!-- cli: genmaster run start -->\n<!-- /cli -->", lang="zh", facts=zh_facts
    )
    assert "发起一次新运行" not in rendered_page  # block shows facts table, not summary column
    assert "| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |" in rendered_page
    listing = reference.command_list(lang="zh", facts=zh_facts)
    assert "## 初始化 GenMaster" in listing
    assert "`genmaster run start`" in listing


def test_zh_glossary_covers_all_english_terms() -> None:
    en_text = (ROOT / "docs/reference/glossary.md").read_text(encoding="utf-8")
    zh_text = (ROOT / "docs-zh/reference/glossary.md").read_text(encoding="utf-8")
    en_terms = [
        m[1].strip()
        for m in re.finditer(r"^\| ([^|]+?) \| [^|]+ \|$", en_text, re.MULTILINE)
        if m[1].strip() not in ("Word", "---") and not set(m[1].strip()) <= {"-"}
    ]
    assert len(en_terms) == 35
    zh_term_cells = [
        m[1].strip().lower()
        for m in re.finditer(r"^\| ([^|]+?) \| [^|]+ \|$", zh_text, re.MULTILINE)
        if m[1].strip() not in ("术语", "---") and not set(m[1].strip()) <= {"-"}
    ]
    missing = [
        term for term in en_terms if not any(term.lower() in cell for cell in zh_term_cells)
    ]
    assert not missing, f"English glossary terms missing from docs-zh: {missing}"


def test_zensical_configs_wire_cjk_search_and_alternates() -> None:
    en_cfg = tomllib.loads((ROOT / "zensical.toml").read_text(encoding="utf-8"))["project"]
    zh_cfg = tomllib.loads((ROOT / "zensical.zh.toml").read_text(encoding="utf-8"))["project"]
    assert zh_cfg["docs_dir"] == "docs-zh"
    assert zh_cfg["site_dir"] == "site/public/zh/docs"
    assert zh_cfg["strict"] is True
    assert zh_cfg["theme"]["language"] == "zh"
    assert zh_cfg["markdown_extensions"]["toc"]["slugify"]["object"] == "pymdownx.slugs.slugify"
    for cfg in (en_cfg, zh_cfg):
        links = {a["lang"]: a["link"] for a in cfg["extra"]["alternate"]}
        assert links == {"en": "/GenMaster/docs/", "zh-Hans": "/GenMaster/zh/docs/"}


def test_bilingual_site_and_docs_build_cleanly() -> None:
    if importlib.util.find_spec("zensical") is None:
        pytest.skip("zensical is only installed with --group docs")
    run = subprocess.run(
        [sys.executable, str(ROOT / "site/docs/build.py")],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 0, run.stdout + run.stderr
    assert "warning" not in (run.stdout + run.stderr).lower()

    public = ROOT / "site/public"
    for rel in (
        "index.html",
        "zh/index.html",
        "docs/index.html",
        "zh/docs/index.html",
        "zh/docs/search.json",
        "zh/docs/reference/glossary/index.html",
    ):
        assert (public / rel).is_file(), f"missing built file: {rel}"

    zh_search = json.loads((public / "zh/docs/search.json").read_text(encoding="utf-8"))
    assert zh_search["config"]["lang"] == ["zh"]
    assert "、" in zh_search["config"]["separator"]
    assert any(
        item["location"].startswith("reference/glossary/#") for item in zh_search["items"]
    )

    for css_rel in ("docs/assets/docs.css", "zh/docs/assets/docs.css"):
        css_text = (public / css_rel).read_text(encoding="utf-8")
        base = "https://rcverse.github.io/GenMaster/" + css_rel
        urls = re.findall(r"url\(([^)]+\.woff2)\)", css_text)
        assert urls, f"no font URLs found in {css_rel}"
        for raw in urls:
            resolved = urljoin(base, raw.strip("'\"")).removeprefix(
                "https://rcverse.github.io/GenMaster/"
            )
            assert (public / resolved).is_file(), f"broken font URL {raw} in {css_rel}"


def test_docs_zh_matches_docs_page_parity() -> None:
    en_pages = {
        p.relative_to(ROOT / "docs")
        for p in (ROOT / "docs").rglob("*.md")
        if "dev" not in p.parts
    }
    zh_pages = {p.relative_to(ROOT / "docs-zh") for p in (ROOT / "docs-zh").rglob("*.md")}
    assert en_pages == zh_pages, (
        f"missing={sorted(en_pages - zh_pages)}, extra={sorted(zh_pages - en_pages)}"
    )


def test_cli_reference_zh_complete_and_in_sync() -> None:
    reference = _load_module("cli_reference_zh_parity", ROOT / "scripts/cli_reference.py")
    zh_facts = reference.load_facts("zh")
    expected_cmds = set(reference.commands().keys())
    listed = [f"genmaster {name}" for step in zh_facts["steps"] for name in step["commands"]]
    assert Counter([*listed, "genmaster"]) == Counter(expected_cmds)
    known_short = {name.removeprefix("genmaster ") for name in expected_cmds}
    assert set(zh_facts["commands"]) == known_short
    assert Counter(reference.documented(lang="zh")) == Counter(expected_cmds)
    stale = [
        page.name
        for page in reference.pages(lang="zh")
        if reference.render(page.read_text(encoding="utf-8"), lang="zh", facts=zh_facts)
        != page.read_text(encoding="utf-8")
    ]
    assert not stale, f"stale Chinese CLI reference pages: {stale}"


def test_no_leftover_english_placeholder_links_in_zh() -> None:
    targets = [
        *sorted((ROOT / "docs-zh").rglob("*.md")),
        ROOT / "site/locale_zh.json",
        ROOT / "scripts/cli_reference.zh.toml",
        ROOT / "README.zh-CN.md",
    ]
    hits = [
        f"{p.relative_to(ROOT)}:{i}"
        for p in targets
        for i, line in enumerate(p.read_text(encoding="utf-8").splitlines(), 1)
        if "（英文）" in line
    ]
    assert not hits, f"leftover （英文） links: {hits}"


def test_zh_index_pages_preserve_linked_english_anchors() -> None:
    reference_anchors = {
        "agent-skill",
        "batch-advancement-and-waiting",
        "exit-status",
        "generation-parameter-contract",
        "job-status-and-dispatch-ownership",
        "operating-runs",
        "per-row-recipes",
        "resume-selection-and-creation-identity",
        "run-evidence",
        "saved-previews-and-plan-application",
    }
    guide_anchors = {"quick-start", "the-job-step-by-step", "settings-and-your-provider"}
    for page_name, expected in (
        ("cli-reference.md", reference_anchors),
        ("guide.md", guide_anchors),
    ):
        text = (ROOT / "docs-zh" / page_name).read_text(encoding="utf-8")
        found = set(re.findall(r"\{#([a-z0-9-]+)\}", text))
        missing = expected - found
        assert not missing, f"missing anchors in docs-zh/{page_name}: {sorted(missing)}"


def test_zh_step_nav_matches_steps_group_label() -> None:
    pages_mod = _load_module("site_docs_pages", ROOT / "site/docs/pages.py")
    zh_cfg = tomllib.loads((ROOT / "zensical.zh.toml").read_text(encoding="utf-8"))["project"]
    label = pages_mod.LOCALE_LABELS["zh"]["steps_group"]
    groups = {k: v for entry in zh_cfg["nav"] for k, v in entry.items()}
    assert label in groups, f"missing nav group {label!r} in zensical.zh.toml"
    step_files = [next(iter(item.values())) for item in groups[label]]
    assert step_files == [
        "how-to/data.md",
        "how-to/recipe.md",
        "how-to/provider.md",
        "how-to/try.md",
        "how-to/run.md",
        "how-to/export.md",
    ]
