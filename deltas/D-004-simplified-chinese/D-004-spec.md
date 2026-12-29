# D-004 — Simplified Chinese documentation and website (with English doc refinements first)
D-004-simplified-chinese · depth: deep · 2026-12-26 (amended 2026-12-28) · source: the ask

Refine the English documentation system first (clear `<placeholder>` syntax, an own-file "Your first run" tutorial, and GenMaster's dark terminal colour scheme for rendered output blocks), then build a natural, native-voiced Simplified Chinese (`/zh/` and `/zh/docs/`) version of GenMaster's public website, documentation, and README while keeping exact English commands, flags, outputs, and agent skill contracts.

## The brief

**What you will get**
- **Stage 1 — English documentation refinement (on current `main`):**
  - Clear `<placeholder>` syntax (`<project>`, `<recipe>`, `<run>`, `<id>`, `<model>`, `<path>`, `<column>`, `<job>`, etc.) across command usage forms, argument/option tables, and non-recorded examples, styled automatically by the documentation builder instead of a fixed 12-word list.
  - A rewritten "Your first run" tutorial (`docs/tutorial.md`) that starts directly with the reader's own CSV or Excel file through `genmaster setup`, plus a small optional 3-row inline CSV snippet to copy-paste — no downloading three invented files from GitHub. The caffeine dataset stays behind the scenes for the home page demo and automated screen checks.
  - Rendered terminal output blocks (`.printed`) in the documentation styled with GenMaster's dark terminal colour palette from `DESIGN.md` (Sky title bar and section headings, Daidai chevron and full stop, Teal commands, Leaf success, Sand warnings, Failure Red errors, light-grey labels, warm values), generated from plain GitHub-readable Markdown so both English and Chinese docs inherit it automatically.
- **Stage 2 — Simplified Chinese foundation & sample pages (refreshed M1):**
  - Natural, native tech-user Simplified Chinese copy (calibrated first with fuller examples guided by `Humanizer-zh`, with natural English code-switching for tech terms such as `LLM`, `Python`, `API`, and `Agent`) for the `/zh/` home page, `README.zh-CN.md`, glossary, `for-agents.md`, `index.md`, `concepts.md`, and `tutorial.md`, synced to `main` and Stage 1.
  - Working Chinese full-text search alongside CLI flag search, CJK-tuned typography and layout CSS, bilingual CLI reference scaffolding (`scripts/cli_reference.py` + `scripts/cli_reference.zh.toml`), and header language switchers between English and 简体中文.
- **Stage 3 — Full Simplified Chinese documentation & CI parity (M2):**
  - Remaining ~31 doc pages translated in the approved voice, full Chinese CLI reference tables, doc/CI parity checks, full trusted check, independent review, and browser visual QA.

**What it will not do**
- Will not alter English URLs (`/GenMaster/`, `/GenMaster/docs/`), CLI runtime behaviour, internal/maintainer docs (`docs/dev/`, `AGENTS.md`, `PRODUCT.md`), or the packaged agent skill (`src/genmaster/skills/`).
- Will not delete `docs/assets/*` or alter real recorded `console` output lines checked by `scripts/doc_screens.py`.
- Will not merge into `main` or push `main` without the owner's acceptance and go-ahead.

**How you will be shown that it works**
- **Stage 1 checkpoint (English first):** passing `tests/docs/`, `ruff`, `pyright`, and dual-language `site/docs/build.py`, plus live browser preview and screenshots of `/GenMaster/docs/`, `/GenMaster/docs/tutorial/`, `/GenMaster/docs/commands/run/`, `/GenMaster/docs/how-to/try/`, and `/GenMaster/docs/how-to/failures/` in light and dark mode.
- **Stage 2 checkpoint (Chinese voice & M1):** voicing examples reviewed against `Humanizer-zh` before rewriting M1, then live browser preview of `/GenMaster/zh/` and `/GenMaster/zh/docs/` with live Chinese + CLI-flag search tests and language switching.
- **Stage 3 acceptance (M2):** full trusted check (`pytest`, `ruff`, `pyright`, dual-language `site/docs/build.py`), Codex review, and live browser walkthrough of both locales.

**Your calls**
1. Tone & voice — originally refined Style C (2026-12-26). **Updated 2026-12-28:** M1 prose still felt rigid and not lively; target a natural native tech-user voice with natural English code-switching (`LLM`, `Python`, `API`, `Agent`, etc.). The owner's 3 sample rewrites are demonstrations only (not golden copy). Before rewriting Stage 2, consult `https://github.com/op7418/Humanizer-zh/blob/main/SKILL.md` and confirm tone with a fuller set of examples.
2. Public-only scope (`docs-zh/`, `/zh/`, `README.zh-CN.md`, `docs-zh/for-agents.md`), leaving internal docs, packaged skill, and CLI output in English. **Ruled:** accepted.
3. Sequencing with English doc refinements (2026-12-28) — **Ruled:** Option B (fold Stage 1 English refinements into `D-004`, executed step by step: English first, stop for review, then proceed to Chinese).
4. Stage 1 English refinements (2026-12-28) — **Ruled:** yes to all three: (a) `<placeholder>` syntax for user-defined variables, (b) own-file + optional 3-row inline CSV snippet in "Your first run", (c) dark terminal colour palette for rendered `.printed` blocks.
5. Branch coordination — isolated worktree `.worktrees/D-004` on branch `D-004`, now synced with `main` (`69c837e`, after `D-003`–`D-008`).

## The working contract

### Acceptance
1. **A1 (Placeholders):** `scripts/cli_reference.py`, generated `docs/commands/*.md` and `docs/reference/{commands,options}.md`, and hand-written prose/non-recorded `bash` blocks use clear `<placeholder>` tokens (`<project>`, `<recipe>`, `<run>`, `<id>`, `<model>`, `<path>`, etc.) without altering env vars, acronyms, or recorded `console` output; `site/docs/pages.py` styles arbitrary `<...>` tokens safely as `<span class="own">&lt;...&gt;</span>` in `.typed` and `.usage` blocks.
2. **A2 (Coloured terminal output):** `site/docs/pages.py` and `site/docs/theme/assets/docs.css` render GenMaster `.printed` terminal output blocks using the dark terminal palette from `DESIGN.md` & `src/genmaster/cli/colours.py` (`#bedefe` headings/bar, `#ee7800` Daidai chevron/full stop, `#ace5db` commands, `#bbe5b3` success, `#f4d797` warnings, `#ffcecf` errors, `#d9dad3` labels, `#ece8de` values), leaving non-GenMaster console output plain and preserving exact text when tags are stripped. `DESIGN.md` reflects this rule.
3. **A3 (First-run tutorial):** `docs/tutorial.md` starts directly with the reader's own CSV or Excel file through `genmaster setup`, includes an optional self-contained 3-row inline CSV snippet with zero downloads, preserves real recorded `console` output blocks clearly labelled as example output, and keeps `docs/assets/*` intact for `scripts/doc_screens.py`; `docs/index.md` and `README.md` match.
4. **A4 (Dual-language build & switchers):** `site/docs/build.py` emits both English (`/`, `/docs/`) and Simplified Chinese (`/zh/`, `/zh/docs/`) cleanly under `--strict` with zero warnings, all `site/build.py` assertions against `site/data/recorded.json` remain intact, and both home and docs headers link between English and 简体中文.
5. **A5 (CJK typography & search):** Chinese documentation renders with explicit CJK font stacks, non-clipping headings/margin notes (`html[lang="zh-CN"]`), and working Chinese + English CLI-flag search in `/zh/docs/`.
6. **A6 (Stage 2 refreshed M1):** After Stage 1 review and `Humanizer-zh`-informed voicing calibration with the owner, `docs-zh/reference/glossary.md`, `README.zh-CN.md`, `/zh/` home page (`site/locale_zh.json`), `docs-zh/for-agents.md`, `docs-zh/index.md`, `docs-zh/concepts.md`, `docs-zh/tutorial.md`, and `scripts/cli_reference.zh.toml` scaffolding reflect `main` + Stage 1 in the approved natural Chinese voice.
7. **A7 (Stage 3 M2):** All remaining pages in `docs-zh/` reach 1:1 parity with `docs/` (excluding `docs/dev/`), with full Chinese CLI reference generation and doc/CI parity tests.

### Decisions
1. **Separate source folder `docs-zh/` with `zensical.zh.toml`:** Keeps `docs/dev/` and existing English doc-test globs untouched while letting Zensical build each locale cleanly with its own nav and `language = "zh"`.
2. **Locale-parameterised generators (`site/build.py`, `site/docs/pages.py`, `scripts/cli_reference.py`):** Avoids duplicating build/assertion logic across languages; English stays default and Chinese reads from dedicated locale files (`site/locale_zh.json`, `scripts/cli_reference.zh.toml`).
3. **Keep real CLI output in English:** Recorded commands, flags, config keys, statuses, and terminal transcripts remain exact English so every example matches what GenMaster actually prints and passes `site/build.py`, `test_doc_commands.py`, and `test_doc_screens.py`.
4. **Angle-bracket `<placeholder>` tokens over bare ALL-CAPS:** Unmistakable as user-defined variables both on GitHub and on the docs site, distinct from environment variables (`GEMINI_API_KEY`) and acronyms (`CSV`, `JSON`).
5. **Build-time colourisation of `.printed` blocks:** Keeps Markdown source plain and GitHub-readable while giving docs readers the same colour hierarchy as GenMaster's real terminal screens; zero character drift.
6. **Own-file onboarding in `docs/tutorial.md`:** Eliminates three-file GitHub download friction while keeping the caffeine fixture behind the scenes for `scripts/doc_screens.py` and the home page demo.
7. **Natural native Chinese voice (Stage 2+):** Guided by `Humanizer-zh` principles and natural English code-switching for tech jargon; confirmed with examples before scaling up.

### Touched seams
- English documentation & generated CLI reference (Stage 1): `scripts/cli_reference.py`, `scripts/cli_reference.toml`, `docs/commands/*.md`, `docs/reference/*.md`, `docs/how-to/*.md`, `docs/concepts.md`, `docs/tutorial.md`, `docs/index.md`, `README.md`, `DESIGN.md`
- Documentation site build, post-processing & theme (Stages 1–2): `zensical.toml`, `zensical.zh.toml`, `site/docs/build.py`, `site/docs/pages.py`, `site/docs/theme/`
- Website home page build & styling (Stages 1–2): `site/build.py`, `site/page.html`, `site/page.js`, `site/style.css`, `site/locale_zh.json`
- Chinese documentation & README (Stages 2–3): `docs-zh/`, `README.zh-CN.md`, `README.md` (1-line language link)
- Doc tests (Stages 1–3): `tests/docs/`
- Workflows (Stage 3 / close): `.github/workflows/pages.yml`, `.github/workflows/ci.yml`

### Deferrals
- Stage 2 Chinese voice calibration (`Humanizer-zh` examples) and M1 rewrite — after Stage 1 English checkpoint approval.
- Remaining ~31 doc pages and full `cli_reference.zh.toml` coverage — Stage 3 (M2), after Stage 2 review.
- Ongoing bilingual sync rule update in `AGENTS.md` — at D-004 close (M2).
Ledger: website-follow-ups (Zensical version pin, Safari/Firefox testing) postponed / none due.
