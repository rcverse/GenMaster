# Review request — D-002, review corrections

You took no part in this work. Read it as its harshest critic. You are in a scratch copy: run and change
anything here. Propose; do not edit the original.

**Commits:** `300e337..c2ef1d0` on branch `D-002` (`git diff 300e337..c2ef1d0`). `300e337` holds the 0.4.0
program. **Read whole first:** `deltas/D-002-review-corrections/D-002-spec.md` (the owner's brief, then
the working contract), `D-002-status.md` (its `settled` line), `D-002-plan.md` (the tasks and their
checks), `D-002-findings.md` (every review point and its result), `before-and-after.md` (what the owner
will be shown), `AGENTS.md` from "Product Truth" down, and
`~/.claude/skills/harness-build/references/disciplines/quality-baseline.md` (the correctness, safety and
test-honesty floor; repo rules control style above it).

**Never call a real provider.** Use `tests/e2e/fake_provider.py` and `tests/e2e/fake_gemini.py` on
127.0.0.1 with a dummy key, and run `genmaster` with `env -u GEMINI_API_KEY -u OPENAI_API_KEY` and
`--workspace PATH`. `tests/e2e/operator_cli.py` drives the CLI in a few lines. Tests:
`uv run pytest -n 4 -q PATH`. Skip what ruff, pyright and the tests already block.

**What was run on the shipping tree (c2ef1d0):** `uv run pytest -n auto --dist worksteal -q` → 2672
passed, 1 skipped; `uv run ruff check`, `uv run pyright` and the website build → clean. No live agent was
run on the skill, and no live batch was sent.

## Part 1 — the contract

1. Does the product do everything the working contract promises (Acceptance 1–10), and nothing it does
   not?
2. Does the working contract deliver every line of the brief? Does the `settled` line, which extends the
   next-action rule to batch runs, leave every line of the brief true?
3. Does `before-and-after.md` show what it says?
4. Would the owner be surprised by anything here that neither the brief nor the `settled` line tells them?

## Part 2 — the critic

**A coding agent running GenMaster for a user, holding only the skill, the CLI's output and the docs:**
following exactly what these say after this work, where would I send data or spend money wrongly, lose a
response, name a next step that is wrong for the run in front of me, or get stuck? Try `next_action`
against runs the tests do not cover: mixed failures, skips, accepted responses, replays that failed,
stopped runs, batches in every state. Then look for a corrected sentence that is still untrue, or that
now disagrees with another page, the skill or `--help`.

## Reply

Two parts under their own headings, never merged or ranked together. For each finding: file and line,
what is wrong, who meets it, the command and its output where it can be run (label the rest
"judgement"), and the smallest repair. Say plainly if a part has no findings.
