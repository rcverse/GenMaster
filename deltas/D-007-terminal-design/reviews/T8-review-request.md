# Review request: D-007, tasks 2 to 8

Read as someone who would be charged by mistake, and who reads the screen before saying yes.

**The one question: can any screen ask for approval with a fact missing or untrue, can a key typed early answer the wrong
question, or can row data pass for GenMaster's own words?**

Answer it first. Then list anything else you saw. Give the material below its own reading: this request does not say what
to expect.

## What to read

- Commits `ee7fb04..5ca14d0` on the branch `D-007`, in this checkout.
- `deltas/D-007-terminal-design/D-007-spec.md`: the owner's brief, then the working contract. The question rests on its
  acceptance items 1, 2, 3, 5, 6, 7, 8, 9, 11, 13, 14 and 15.
- `deltas/D-007-terminal-design/D-007-plan.md`: the task lines.
- `~/.claude/skills/harness-build/references/disciplines/quality-baseline.md` if you can read it: the floor for
  correctness, safety and honest tests. Rules in `AGENTS.md`, "Product Truth" and after, stand above it for style.

Take the paths in this order:

1. **What an approval shows.** `src/genmaster/cli/views.py` from `_plan_page` to `_shared`, `cli/commands/_shared.py`,
   `cli/commands/run.py`, `cli/commands/sample.py`. The old screens are in `git show main:src/genmaster/cli/views.py`
   (`_plan_groups`, `_recipe_group`): compare them fact by fact for a start, a one-shot, a resume, a sample, a batch, a
   batch that is given up, an applied preview, several recipes, a missing key and rows that cannot be sent.
2. **The sentences.** `views.py`, `_plan_said`, `_rows_said`, `_result_said`. Each must be true for every state in
   `docs/reference/statuses.md`.
3. **The question to the terminal.** `src/genmaster/cli/colours.py`, `background`. It reads where the user's keys arrive,
   and puts them back.
4. **Row data and provider text.** `src/genmaster/cli/page.py`: `printable`, `flat`, `_wrap`, `_fact`, `_passages`,
   `_card`, `from_home`; and every place in `views.py` and `cli/progress.py` that hands it text from outside.
5. **The monitor.** `src/genmaster/cli/progress.py`: its threads, and what a signal handler may do.
6. **The tests.** `tests/e2e/test_screens.py`, `tests/cli/test_page.py`, `test_colours.py`, `test_questions.py`,
   `test_progress.py`. Can each fail for the fault it names?

## How to answer

- Prove each finding by running it here, in this scratch copy, which you may change: give the command and its output.
  Label the rest as judgement. `uv run python scripts/check.py PATH...` runs tests; `tests/e2e/fake_provider.py` is the
  stand-in, and `tests/_terminal.py` is a pseudo-terminal. Send nothing to a real provider.
- Name files by their path in the repository, and leave this machine's paths out of what you quote.
- For each finding say what a person would see, and whether it must be repaired before more is built on it.
- The docs pages and `DESIGN.md` do not describe the new screens yet; that is the next task.
- Skip style that the linter covers.
