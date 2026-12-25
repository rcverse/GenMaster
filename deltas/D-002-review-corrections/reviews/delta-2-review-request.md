# Closing review request — D-002, tasks T10 to T16

You took no part in this work. Read it as its harshest critic. You are in a scratch copy: run and change
anything here. Propose; do not edit the original.

**Commits:** `4a65785..ccf8b8e` on branch `D-002` (`git diff 4a65785..ccf8b8e`). T10 is `15746b3`, T11
`bebc19c`, T12 `9ebd51c`, T13 `0b7d226`, T14 `6b40712`, T15 `488a734`, T16 `62fb246`. An earlier review
read everything up to `c2ef1d0` (`reviews/delta-review-reply.md`); no one outside has read T10 to T16. The
range also holds `0c30ca6` and `bbc9c11` (planning notes and working rules), T17 (two home page wordings the
owner approved) and T18 (a test tool): they are context, not the subject.

**Read whole first:** in `deltas/D-002-review-corrections/`: `D-002-spec.md` (the owner's brief, then the
working contract), `D-002-status.md` (its `settled` and `ruled` lines), `D-002-plan.md` (tasks T10 to T16
and their checks) and `before-and-after.md` (what the owner will be shown). Then `AGENTS.md` from "Product
Truth" down, and `~/.claude/skills/harness-build/references/disciplines/quality-baseline.md` (the
correctness, safety and test-honesty floor; repo rules control style above it).

**Never call a real provider.** Use `tests/e2e/fake_provider.py` and `tests/e2e/fake_gemini.py` on 127.0.0.1
with a dummy key, and run `genmaster` with `env -u GEMINI_API_KEY -u OPENAI_API_KEY` and `--workspace PATH`.
`tests/e2e/operator_cli.py` drives the CLI in a few lines; `tests/e2e/test_saved_response.py` kills the real
program at a chosen event. Tests: `uv run pytest -n 4 -q PATH`, in the foreground. Skip what ruff, pyright and
the tests already block. Give paths in the reply relative to the repository, with no home folder in them.

**What was run on `ccf8b8e`:** `uv run pytest` in two halves → 362 passed (`tests/e2e`); 2332 passed, 1
skipped (the rest); `uv run ruff check`, `uv run pyright` and the website build → clean. No live provider was
called.

## Part 1 — the contract

1. Does the product do everything the working contract promises in Acceptance 2, 7 and 11 to 14, and nothing
   it does not?
2. Does each `settled` line leave every line of the brief true?
3. Does `before-and-after.md` show what it says about the four faults?
4. Would the owner be surprised by anything in T10 to T16 that neither the brief nor a `settled` line tells
   them?

## Part 2 — the critic

**A person who pays for each request: can a response already paid for be lost, passed off as good when it
failed its checks, or be sent again without asking?**

The path a response travels: `runs/execute.py` (`_run_single_job`, `finalize_attempt`), `runs/outcomes.py`,
`runs/state.py` (`fold_events`, `judge_saved_responses`, `recover_incomplete_attempts`), `runs/storage.py`
(`_uncached_snapshot`), then the readers (`runs/export.py`, `runs/compare.py`, `runs/inspect.py`,
`app/runs.py`, `app/resolution.py`) and the resume preview and its apply. For batches: `runs/batch.py`.

## Reply

Two parts under their own headings, never merged or ranked together. For each finding: file and line, what is
wrong, who meets it, the command and its output where it can be run (label the rest "judgement"), and the
smallest repair. Say plainly if a part has no findings.
