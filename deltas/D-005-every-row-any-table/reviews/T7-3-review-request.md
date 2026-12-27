# Review request — D-005, how a run is made from what was approved

You took no part in this work. Read it as its harshest critic. You are in a scratch copy: run and change
anything here. Propose; do not edit the original.

**Commits:** `8368846..d119431` on branch `D-005`. The work to review is `bf5d3a7` (T15), which repairs what the second
review found: `deltas/D-005-every-row-any-table/reviews/T7-2-review-reply.md`. `d119431` changes test helpers alone. Read
the reply, then T15 in `D-005-plan.md`, the `settled` lines in `D-005-status.md`, contract items 8, 10, 11, 13 and 14 in
`D-005-spec.md`, and `~/.claude/skills/harness-build/references/disciplines/quality-baseline.md`, whole.

Finding 5 of that reply was not taken: a preview that 0.5.0 saved of a file with an open quotation mark sends the rows
it showed. The log says why.

**Never call a real provider.** Use `tests/e2e/fake_provider.py` and `tests/e2e/fake_gemini.py` on 127.0.0.1
with a dummy key, and run `genmaster` with `env -u GEMINI_API_KEY -u OPENAI_API_KEY` and `--workspace PATH`.
The environment is ready: use `.venv/bin/genmaster`, `.venv/bin/python` and `.venv/bin/pytest -n 4 -q PATH`, in the
foreground, on the tests you need, with `PATH="$PWD/.venv/bin:$PATH"`: the end-to-end tests refuse a `genmaster` from
another folder. Skip what ruff, pyright and the tests already block. Give paths relative to the
repository, with no home folder in them.

**What was run on `d119431`:** the whole suite → 2979 passed; `uv run ruff check` and `uv run pyright` → clean; the
website build → no issues. No live provider was called.

## The question

**You audit paid requests and the data behind them. Can a run now send something other than what was approved, send it
twice, or lose the record of it?**

The paths the approved content travels:

- one-shot: `plan_one_shot`, `_reserve_project`, `_materialize_one_shot` and `_execute_one_shot` in `app/runs.py`
- production and sample runs: the private copy and `still_approved` in `runs/service.py`, `app/plans.py`, `app/runs.py`
  and `app/samples.py`
- recovery and replay: `lookup_evidence` and `_recorded_root` in `app/plans.py`
- what a table becomes: `table_input.py`, and the bytes that `app/projects.py` writes

Try a hard exit at each step of making a run, two commands at once, an edit during each copy, a legitimate apply that is
refused, a preview saved by 0.5.0 (tag `v0.5.0`), and what a failure or a hard exit leaves behind on disk.

Keep an eye on your usage limit: write the reply once these paths are covered.

## Reply

Answer the question first, in a sentence. Then one entry for each finding: file and line, what is wrong, who
meets it, how likely it is in ordinary use, the command and its output where it can be run (label the rest "judgement"),
and the smallest repair. List anything else you saw beneath, shortly. Say plainly if there are no findings.
