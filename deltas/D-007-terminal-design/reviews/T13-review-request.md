# Review request: D-007, the title bar and the questions (T11 to T13)

One question, then whatever else you saw. This request says what was run and what it showed, and not what to expect from you.

## What to read

- Commits `db44a5b..HEAD` on this branch. Earlier work had two reviews of its own.
- `deltas/D-007-terminal-design/`: `D-007-spec.md` (contract 1, 3, 4, 8, 10, 13, 15), `D-007-plan.md` (T11 to T13), the last lines of
  `D-007-status.md` (what the owner ruled and what was settled).
- `DESIGN.md`, "The terminal", and `AGENTS.md`, "Product Truth" and after.
- `~/.claude/skills/harness-build/references/disciplines/quality-baseline.md` if you can read it.

An answered question now leaves the screen, and `cli/page.py` prints its answer as a fact. Paths worth following:
`cli/interaction.py` (it reaches into InquirerPy and prompt_toolkit), `cli/guided/setup.py`, `configure.py`, `recipe.py`,
`resolve.py`, and `page.confirm`, which asks for approval to send.

## The question

Read as **someone who answers a guided flow in a hurry, at 80 or 50 columns, or in a window of 15 lines**: can an answer that was
refused or cancelled look accepted, can a fact, a warning or a cost be missed because the question went, or does the screen differ
from what is then saved or sent?

Try at least: setup to the end, with each kind of model and with a folder; setup stopped with Ctrl-C at each kind of question; a
refused file, schema, address and empty selection; a long list that has to scroll or be searched; long, wide and hostile names of
files and columns; `recipe configure` for a new and an existing recipe; `project configure` with an API key; `run resolve` on a row
that may already have cost money; `NO_COLOR` and `TERM=dumb`.

## What was run

- `uv run python scripts/check.py`: 3178 passed, 1 skipped; lint, types and website passed.
- `scripts/doc_screens.py`: every quoted line is one that GenMaster prints.
- `tests/cli/test_questions.py` and `test_page.py` went red on six planted faults: a title without an icon, a bar in piped output,
  answers in two columns, a bar with a hole, a question that stays, a refusal without its reason.

## How to answer

- Prove each finding by running it here, in this scratch copy, which you may change: give the command and its output. Label the
  rest as judgement. Send nothing to a real provider: `tests/e2e/fake_provider.py`, `fake_gemini.py` and `demo/server.py` are
  stand-ins, and `tests/_terminal.py` is a pseudo-terminal with `screen()`, which plays the cursor's moves.
- Name files by their path in the repository, and leave this machine's paths out of what you quote.
- For each finding say what a person would see, and whether it must be repaired before this merges.
- Put anything that also weakens the security of the released version under a last heading, "Private", by itself.
