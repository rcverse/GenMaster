# D-004 M1 — Foundation, glossary, home page, and sample docs
D-004-simplified-chinese · governed by: D-004-spec.md · milestone: M1 · 2026-12-26

Milestone 1 delivers the full bilingual build infrastructure, CJK typography and search verification, the locked 35-term Chinese glossary, the `/zh/` home page, `README.zh-CN.md`, and 3 representative documentation pages so the owner can review tone, terminology, typography, and search before Milestone 2 translates the remaining ~31 pages.

## M1 Deliverables

1. **Dual-language Zensical & site build:** `zensical.zh.toml` + `site/docs/build.py` building both English (`/`, `/docs/`) and Simplified Chinese (`/zh/`, `/zh/docs/`) cleanly under `--strict`, with language switchers in both home and docs headers.
2. **CJK search verification & fix:** Verified Chinese full-text search alongside English CLI flag/command search in `/zh/docs/`.
3. **CJK typography & layout:** Explicit CJK font stacks and `html[lang="zh-CN"]` overrides in `site/style.css` and `site/docs/theme/assets/docs.css` so headings, prose, tables, and margin notes render cleanly without clipping.
4. **Localised `/zh/` home page:** Refactored `site/build.py`, `site/page.html`, and `site/page.js` reading natural Style-C Chinese copy from `site/locale_zh.json`, with all `site/data/recorded.json` assertions intact.
5. **Representative Chinese docs & README:** `docs-zh/reference/glossary.md` (35 terms), `README.zh-CN.md` (linked from `README.md`), `docs-zh/for-agents.md`, `docs-zh/index.md`, `docs-zh/concepts.md`, and `docs-zh/tutorial.md`.
6. **Bilingual CLI reference scaffolding:** Locale support in `scripts/cli_reference.py` with `scripts/cli_reference.zh.toml` scaffolding and doc tests covering Chinese pages and scaffolding.
7. **Visual & automated verification:** Passing `pytest`, `ruff`, `pyright`, and `site/docs/build.py`, plus live browser verification and screenshots of `/GenMaster/zh/` and `/GenMaster/zh/docs/`.
