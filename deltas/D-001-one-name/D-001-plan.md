# D-001 — tasks

## Tasks

- [x] T1 the program says prompt, columns, response, recipe and extra settings in setup, `recipe
  configure`, every screen, `--help`, errors and remedies — serves A1, A2, A3, A4, A5, A6, A7 · respects
  Decisions 2–7 · boundary: `src/genmaster/` without `skills/`, the tests that read its words, the
  generated parts of `docs/commands/` and `docs/reference/`, `scripts/cli_reference.toml` · check: a
  sweep of the program's strings for the replaced names, plus the CLI and end-to-end tests — red on a
  screen that keeps an old name beside a new one, and on a remedy that stops firing for a reworded error
- [x] T2 what is saved, sent and printed for scripts is the same as in 0.3.0 — serves A12 · respects
  Decision 5 · boundary: none in the repo unless a difference is found · check: one scripted walk run by
  the starting program and by this one against the stand-in, comparing `recipe.yaml`, requests, JSONL
  field names and codes, export columns and run files, then this program opening, resuming and exporting
  the first one's workspace — red on a renamed JSONL field
- [x] T3 README, the docs, the glossary, `llms.txt`, `PRODUCT.md` and `DESIGN.md` use the names, and their
  recorded output is from the changed program — serves A10 · respects Decisions 1, 6 · boundary:
  `README.md`, `docs/` outside `docs/dev/`, `llms.txt`, `PRODUCT.md`, `DESIGN.md`, `zensical.toml`, the
  tests that read them · check: the sweep over those files, recorded blocks compared with the program's
  real output, the docs tests and the website build — red on a page quoting a label the program does not
  print, and on a broken link
- [x] T4 the home page and the recording scripts use the names — serves A11 · respects Decision 8 ·
  boundary: `site/`, `demo/` · check: re-record, build, and read the page in a browser at two widths;
  the sweep over the page's text — red on a page that disagrees with its recordings
- [x] T5 the agent's skill and cards use the names, and the held card redesign still applies — serves A8,
  A9 · respects Decision 4 · boundary: `src/genmaster/skills/`, `tests/test_skill_content.py`,
  `docs/dev/specs/skill-recipe-card.patch`, `docs/dev/specs/operator-experience-backlog.md` · check: the
  skill tests, the sweep over the skill, every row and rule of each card matched one to one with its
  0.3.0 version, `git apply --check` on the patch — red on a disclosure that went missing
  - review: a person about to pay — does any card disclose less, or ask for less approval, than it did?
- [x] T6 repair what the review found: accepted responses counted apart, prompt parts and their columns
  named in a shown request, one row per prompt file, `Columns to send`, and the docs and skill lines
  that went wrong — serves A2, A3, A4, A6, A7, A9, A10 · respects Decision 5 · boundary: the human
  views, `prompts.py`, option help, `docs/`, `send.md`, their tests, `site/data/` · check: new tests for
  the accepted response and the shown request, and every message the error index lists found in the
  program — red on each fault the review showed
- [x] T7 repair what the second review found: the accepted mark follows the attempt the user chose, a
  shown request carries its own prompt parts, and the docs say "chosen" where accepted responses count
  — serves A3, A4, A7, A10, A12 · respects Decision 5 · boundary: the human views, the facts the app
  hands them, one export message, `docs/`, `demo/tapes/` · check: new tests for three orders of
  accepting and rerunning, and for a recipe folder copied by hand, each also holding the JSON field
  names — red on both faults
