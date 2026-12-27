# Review request: D-007, one edge for all words (T14)

One question, then whatever else you saw. This request says what was run and what it showed, and not what to expect from you.

## What to read

- Commits `faf44e7..HEAD` on this branch. Earlier work had three reviews of its own.
- `deltas/D-007-terminal-design/`: `D-007-spec.md` (contract 1, 3, 4, 10, 13, 15), `D-007-plan.md` (T14), the last lines of
  `D-007-status.md`.
- `DESIGN.md`, "The terminal", and `AGENTS.md`, "Product Truth" and after.

Marks (icons, `?`, `›`, ✓, ⚠, ✗, bullets, the bar `│` of a quotation) moved to column 0, and all words start at column 2. Code:
`src/genmaster/cli/page.py`, `interaction.py`, `progress.py`, `guided/`.

## The question

Read as **someone who answers a guided flow in a hurry, at 80 or 50 columns**: with every mark in the margin, can text from outside
(a cell, a response, a provider's message, a file's or a column's name, a folder in the workspace's path) pass for GenMaster's own
words, or can a heading, a question, an answer and a warning be taken for one another?

Try at least: a preview, a result, `run inspect` with `--answers` and for one row, and the running view, each with hostile and very
long text; setup, `recipe configure`, `project configure` and `run resolve`; output to a pipe; a window of 40 columns.

## What was run

- `uv run python scripts/check.py`: tests, lint, types and website passed.
- `scripts/doc_screens.py`: every quoted line is one that GenMaster prints.
- Four planted faults turned the tests red: a sentence at another column, answers in a column of their own, choices one step in, a
  bar wider than its list.

## How to answer

- Prove each finding by running it here, in this scratch copy, which you may change: give the command and its output. Label the
  rest as judgement. Send nothing to a real provider: `tests/e2e/fake_provider.py`, `fake_gemini.py` and `demo/server.py` are
  stand-ins, and `tests/_terminal.py` is a pseudo-terminal with `screen()`, which plays the cursor's moves.
- Name files by their path in the repository, and leave this machine's paths out of what you quote.
- For each finding say what a person would see, and whether it must be repaired before this merges.
- Put anything that also weakens the security of the released version under a last heading, "Private", by itself.
