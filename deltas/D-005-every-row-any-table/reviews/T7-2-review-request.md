# Review request — D-005, the repairs to the paid-request path

You took no part in this work. Read it as its harshest critic. You are in a scratch copy: run and change
anything here. Propose; do not edit the original.

**Commits:** `6c5466d..HEAD` on branch `D-005`. They repair what the first review found:
`deltas/D-005-every-row-any-table/reviews/delta-review-reply.md`. Read it, then `D-005-plan.md` (T7, T9, T10, T13 and T14), the
`settled` lines in `D-005-status.md`, contract items 7 to 14 in `D-005-spec.md`, and
`~/.claude/skills/harness-build/references/disciplines/quality-baseline.md`.

**Never call a real provider.** Use `tests/e2e/fake_provider.py` and `tests/e2e/fake_gemini.py` on 127.0.0.1
with a dummy key, and run `genmaster` with `env -u GEMINI_API_KEY -u OPENAI_API_KEY` and `--workspace PATH`.
The environment is ready: use `.venv/bin/genmaster`, `.venv/bin/python` and `.venv/bin/pytest -n 4 -q PATH`, in the
foreground, on the tests you need. Skip what ruff, pyright and the tests already block. Give paths relative to the
repository, with no home folder in them.

**What was run on the final code:** the whole suite in four parts → 2978 passed, 1 skipped; `uv run ruff check` and
`uv run pyright` → clean; the website build → no issues. No live provider was called.

A first attempt at this review stopped at a usage limit before it could reply. What its notes and its script showed is
repaired as T13 and T14. Its script tried a hard exit at 19 steps, and nothing was sent twice or lost. Keep an eye on
your own limit: write the reply once the main paths are covered.

## The question

**You audit paid requests and the data behind them. Do the repairs hold, and did they open another way to send
something other than what was approved, to send it twice, or to lose the record of it?**

Look at the one-shot first (`_previewed_table`, `_reserve_project`, `_refuse_other_than_approved`, `_materialize_one_shot` and
`_execute_one_shot` in `app/runs.py`), then `lookup_evidence` in `app/plans.py` and the sample names in `app/samples.py`,
then `table_input.py`. Try a crash at each step, a legitimate apply that is now refused, a preview saved by 0.5.0, and
an applied preview from 0.5.0 that is replayed here.

## Reply

Answer the question first, in a sentence. Then one entry for each finding: file and line, what is wrong, who
meets it, the command and its output where it can be run (label the rest "judgement"), and the smallest repair.
List anything else you saw beneath, shortly. Say plainly if there are no findings.
