# D-004 — Plan
D-004-simplified-chinese · governed by: D-004-spec.md · 2026-12-28

Three stages in order: **Stage 1** refines the English documentation system first and stops for owner review; **Stage 2** calibrates natural Chinese voicing (informed by `Humanizer-zh` with examples) and rewrites M1; **Stage 3** translates the remaining ~31 pages with full CLI reference and CI parity.

## Stage 1 — English documentation refinement

## Tasks

- [x] T1 Adopt clear `<placeholder>` syntax across `scripts/cli_reference.py`, `scripts/cli_reference.toml`, generated `docs/commands/*.md` and `docs/reference/{commands,options}.md`, hand-written `docs/`/`README.md` prose & non-recorded `bash` blocks, and `site/docs/pages.py` + `site/docs/theme/assets/docs.css` — serves A1 · respects Decision 3, Decision 4 · boundary: `scripts/cli_reference.py`, `scripts/cli_reference.toml`, `docs/`, `README.md`, `site/docs/pages.py`, `site/docs/theme/assets/docs.css`, `tests/docs/` · check: `uv run pytest tests/docs/ -q && uv run ruff check && uv run pyright && uv run --locked --group docs python site/docs/build.py` — red on hardcoded `PUT_YOUR_OWN` missing `<plan-id>`/`<row>` and `cli_reference.py` emitting bare uppercase args/options (TDD)
- [x] T2 Render `.printed` terminal output blocks in docs using GenMaster's dark terminal colour scheme from `DESIGN.md` & `src/genmaster/cli/colours.py` — serves A2 · respects Decision 3, Decision 5 · boundary: `site/docs/pages.py`, `site/docs/theme/assets/docs.css`, `DESIGN.md`, `tests/docs/` · check: `uv run pytest tests/docs/ -q && uv run ruff check && uv run pyright && uv run --locked --group docs python site/docs/build.py` — red on uncolourised `.printed` output missing `.t-bar`/`.t-daidai`/`.t-head`/`.t-ok`/`.t-warn`/`.t-fail`/`.t-label`/`.t-cmd` or losing characters (TDD)
- [x] T3 Rewrite `docs/tutorial.md` ("Your first run") for the reader's own CSV or Excel file with `genmaster setup` plus an optional 3-row inline CSV snippet (no GitHub downloads), preserving recorded example output and `docs/assets/*` for `scripts/doc_screens.py`; align `docs/index.md` and `README.md` — serves A3 · respects Decision 3, Decision 6 · boundary: `docs/tutorial.md`, `docs/index.md`, `README.md` · check: `uv run pytest tests/docs/ -q && uv run ruff check && uv run pyright && uv run --locked --group docs python site/docs/build.py` (document read against own-file flow, zero download prompts, `test_doc_screens.py` passing)
- [x] T4 Build and visually verify Stage 1 English docs in a real browser (`/GenMaster/docs/`, `/tutorial/`, `/commands/run/`, `/how-to/try/`, `/how-to/failures/`, light + dark mode, 0 console errors, 0 404s, screenshots) — serves A1, A2, A3, A4 · boundary: `deltas/D-004-simplified-chinese/` · check: `uv run --locked --group docs python site/docs/build.py` plus live browser inspection and screenshots

poke: Stage 1 English review checkpoint — inspect `<placeholder>` styling, rewritten "Your first run" (own file + optional 3-row inline snippet), and dark-palette `.printed` terminal output (including `❯ GenMaster.` title bar) before Stage 2 Chinese work begins.

## Stage 2 — Chinese voice calibration & refreshed M1 (sketch — starts after Stage 1 review)
- Read `https://github.com/op7418/Humanizer-zh/blob/main/SKILL.md` and present a fuller set of natural Chinese voicing examples (including glossary choices like `recipe`, `job`, and CJK–Latin spacing) for owner confirmation.
- Rewrite `site/locale_zh.json`, `README.zh-CN.md`, `docs-zh/reference/glossary.md`, `docs-zh/{for-agents,index,concepts,tutorial}.md`, and `scripts/cli_reference.zh.toml` scaffolding to match `main` + Stage 1 in the confirmed voice; verify CJK typography/search and stop for Stage 2 review.

## Stage 3 — Full Simplified Chinese documentation & CI parity (sketch — starts after Stage 2 review)
- Translate remaining ~31 doc pages and complete `scripts/cli_reference.zh.toml`.
- Add CI parity checks, run full trusted check, independent Codex review, and browser visual QA; accept and merge.
