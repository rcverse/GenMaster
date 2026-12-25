# D-004 — Simplified Chinese documentation and website
D-004-simplified-chinese · depth: deep · 2026-12-26 · source: the ask

Add a Simplified Chinese (`/zh/` and `/zh/docs/`) version of GenMaster's public website, documentation, and README so Chinese-speaking researchers and builders can read and use GenMaster in natural Chinese while keeping English commands, outputs, and agent skill contracts exact.

## The brief

**What you will get**
- A Simplified Chinese home page at `/GenMaster/zh/` and documentation site at `/GenMaster/zh/docs/`, linked via language switchers in both English and Chinese headers.
- A `README.zh-CN.md` linked from the top of `README.md`, and a Chinese agent-entry page (`docs-zh/for-agents.md`) pointing coding agents to the English packaged skill.
- Natural, warm, idiomatic Simplified Chinese prose (refined Style C: researcher- and non-programmer-friendly, free of stiff translationese) backed by a locked 35-term Chinese glossary.
- Working Chinese full-text search on `/zh/docs/` alongside CLI flag search, CJK-tuned typography and layout CSS, and bilingual CLI reference generation (`scripts/cli_reference.py` + `scripts/cli_reference.zh.toml`).
- Two milestones: **M1** delivers the build plumbing, CJK search & typography, glossary, `README.zh-CN.md`, `/zh/` home page, `for-agents.md`, 3 representative docs (`index.md`, `concepts.md`, `tutorial.md`), and `cli_reference.py` scaffolding for owner review; **M2** completes the remaining ~31 doc pages, full Chinese CLI reference tables, and CI parity checks.

**What it will not do**
- Will not translate maintainer/internal docs (`docs/dev/`, `AGENTS.md`, `PRODUCT.md`, `DESIGN.md`), the packaged agent skill (`src/genmaster/skills/`), or CLI runtime output.
- Will not alter English URLs (`/GenMaster/`, `/GenMaster/docs/`), English command recordings, or existing English tests.
- Will not merge into `main`, push `main`, or touch the active `D-003` checkout.

**How you will be shown that it works**
- Full trusted check (`pytest`, `ruff`, `pyright`, and dual-language `site/docs/build.py`) passing in the isolated `D-004` worktree.
- Local preview at `/GenMaster/zh/` and `/GenMaster/zh/docs/` verified in a real browser with screenshots, live language switching, and live Chinese + CLI-flag search tests.
- Review walkthrough listing exact pages, screenshots, and glossary/tone choices to confirm before M2 translates the remaining ~31 pages.

**Your calls**
1. Tone & voice — refined Style C (warm, natural, idiomatic Simplified Chinese without translationese, keeping CLI commands/flags/filenames/recorded outputs in English). **Ruled:** Style C, made even more natural.
2. Public-only scope (`docs-zh/`, `/zh/`, `README.zh-CN.md`, `docs-zh/for-agents.md`), leaving internal docs, packaged skill, and CLI output in English. **Ruled:** accepted.
3. Deep depth split into M1 (foundation, glossary, home page, README, 3 representative docs, review walkthrough) and M2 (remaining ~31 pages + full CLI reference + CI sync). **Ruled:** accepted; M1 brief approval delegated for overnight run.
4. Branch coordination while D-003 is in flight — isolated worktree `.worktrees/D-004` branched cleanly from `main` (`4a09a46`), leaving the `D-003` checkout untouched, with a post-D-003 rebase/sync noted for M2. **Ruled:** accepted.

## The working contract

### Acceptance
1. Building the website (`site/docs/build.py`) emits both English (`/`, `/docs/`) and Simplified Chinese (`/zh/`, `/zh/docs/`) cleanly with zero warnings, and all `site/build.py` assertions against `site/data/recorded.json` remain intact.
2. Both the home page and documentation headers include a working language switcher between English and 简体中文.
3. Chinese documentation renders with explicit CJK font stacks, non-clipping headings/margin notes (`html[lang="zh-CN"]`), and working Chinese + CLI-flag search in `/zh/docs/`.
4. M1 delivers the 35-term glossary (`docs-zh/reference/glossary.md`), `README.zh-CN.md` (linked from `README.md`), `/zh/` home page, `docs-zh/for-agents.md`, `docs-zh/index.md`, `docs-zh/concepts.md`, `docs-zh/tutorial.md`, and `cli_reference.py` i18n scaffolding (`scripts/cli_reference.zh.toml`) verified by tests.
5. M2 completes all remaining pages in `docs-zh/` to 1:1 parity with `docs/` (excluding `docs/dev/`), full Chinese CLI reference generation, and doc/CI parity tests, synced with D-003 once D-003 merges.

### Decisions
1. **Separate source folder `docs-zh/` with `zensical.zh.toml`:** Keeps `docs/dev/` and existing English doc-test globs untouched while letting Zensical build each locale cleanly with its own nav and `language = "zh"`.
2. **Locale-parameterised generators (`site/build.py`, `site/docs/pages.py`, `scripts/cli_reference.py`):** Avoids duplicating build/assertion logic across languages; English stays the default path and Chinese reads from dedicated locale files (`site/locale_zh.json`, `scripts/cli_reference.zh.toml`).
3. **Keep real CLI output in English:** Recorded commands, flags, config keys, statuses, and terminal transcripts remain exact English so every example matches what GenMaster actually prints and passes `site/build.py` and `test_doc_commands.py`.
4. **Natural Style-C Simplified Chinese:** Warm, direct, unhurried prose that reads as if originally written in Chinese rather than translated clause-by-clause; consistent terminology anchored to `docs-zh/reference/glossary.md`.

### Touched seams
- Website home page build & styling: `site/build.py`, `site/page.html`, `site/page.js`, `site/style.css`, `site/locale_zh.json`
- Documentation site build, post-processing & theme: `zensical.toml`, `zensical.zh.toml`, `site/docs/build.py`, `site/docs/pages.py`, `site/docs/theme/`
- Chinese documentation & README: `docs-zh/`, `README.zh-CN.md`, `README.md` (1-line language link)
- Reference generator & tests: `scripts/cli_reference.py`, `scripts/cli_reference.zh.toml`, `tests/docs/`
- Workflows (M2 / close): `.github/workflows/pages.yml`, `.github/workflows/ci.yml`

### Deferrals
- Remaining ~31 doc pages, full `cli_reference.zh.toml` coverage, and D-003 English copy sync — Milestone 2, after owner reviews M1 tone, glossary, typography, and search.
- Ongoing bilingual sync rule update in `AGENTS.md` — at D-004 close (M2), once the owner confirms same-delta vs release-time sync.
Ledger: website-follow-ups (Zensical version pin, Safari/Firefox testing) postponed / none due.
