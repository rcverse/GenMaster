# Review request: D-007 as a whole

Two parts, answered apart, each under its own heading. This request says what was run and what it showed, and not what to
expect from you.

## What to read

- Commits `ee7fb04..43c2cfe` on the branch `D-007`, in this checkout.
- `deltas/D-007-terminal-design/`: `D-007-spec.md` (the owner's brief, then the working contract), `D-007-status.md` (the
  `ruled`, `settled` and `waits` lines), `D-007-plan.md`.
- `DESIGN.md`, "The terminal", and `AGENTS.md`, "Product Truth" and after.
- `~/.claude/skills/harness-build/references/disciplines/quality-baseline.md` if you can read it.

An earlier review covered tasks 2 to 8. Its repairs are in `9b7e204`; read them as new work.

## Part 1: the contract

Does the product do everything the working contract promises, and nothing it does not? Does the working contract deliver every
line of the brief, and does each `settled` line leave the brief true? Does each demonstration below show what it says? Would the
owner be surprised by anything here that neither the brief nor a `settled` line tells them?

Read in this order: the brief and the contract; `src/genmaster/cli/page.py`, `colours.py`, `views.py`; `present.py`,
`progress.py`, `interaction.py`, `help.py`, `guided/`, `commands/`; the tests; `docs/`, `README.md`, `site/`.

The demonstrations, each run on this code:

| The brief's promise | How it was shown | What it showed |
|---|---|---|
| The whole check | `uv run python scripts/check.py` | 3161 passed, 1 skipped; lint, types, website passed |
| JSON output and exit statuses stay the same | 48 commands before the delta and on this code, compared with times and IDs evened out | No difference |
| Each colour can be read | WCAG contrast of each colour, `tests/cli/test_colours.py` | On `#5e5f66` 4.51 to 4.56, where it was 1.38 to 2.33; on white 5.14 to 10.28; on cream 4.53 to 9.06; the same floor in 256 colours |
| Main screens before and after | Eight screens at 80 and 50 columns, on `#5e5f66` and on white, as pictures | One title, one sentence, facts in order, paths from `~` |
| A run with retries | Six waits in a real pseudo-terminal, before and after | Before: a broken copy for each notice. After: one frame |
| Nothing cut off or out of line at 80 and 50 | `tests/e2e/test_screens.py` over every command | Passed, and it notices seven kinds of broken screen |
| The docs and the home page show the new screens | `scripts/doc_screens.py`; `site/record.py` and `site/build.py` | Every quoted line is printed; the page's assertions hold |
| Setup and a run in the owner's terminal | `deltas/D-007-terminal-design/try.py.txt`, driven once through a pseudo-terminal | It ends with the responses. The owner's own look is still to come |

## Part 2: the critic

Read as **someone who has used GenMaster for months, in an 80-column terminal and in a script or two, and updates to this version**.

The one question: **what that I relied on did I lose, and where will the new screens make me do the wrong thing?**

Compare with `main` by running both (`git worktree add ../old main`). Take the common jobs: setup, a preview, a run that partly
fails, resolving it, a batch, an export, a comparison, `run status --watch`, and the same with output sent to a file, with
`NO_COLOR`, and in a window of 40 columns.

## How to answer

- Prove each finding by running it here, in this scratch copy, which you may change: give the command and its output. Label the
  rest as judgement. Send nothing to a real provider: `tests/e2e/fake_provider.py`, `fake_gemini.py` and `demo/server.py` are
  stand-ins, and `tests/_terminal.py` is a pseudo-terminal.
- Name files by their path in the repository, and leave this machine's paths out of what you quote.
- For each finding say what a person would see, and whether it must be repaired before this merges.
- Put anything that also weakens the security of the released version under a last heading, "Private", by itself.
