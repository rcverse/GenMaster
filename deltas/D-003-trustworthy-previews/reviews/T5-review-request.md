# Review request — D-003, tasks T1 to T5

You took no part in this work. Read it as its harshest critic. You are in a scratch copy: run and change
anything here. Propose; do not edit the original.

**Commits:** `4a09a46..ffd824e` on branch `D-003` (`git diff 4a09a46..ffd824e`). T1 is `92a5772`, T2
`aefa003`, T4 and T5 `ffd824e`. **T3 is not built yet**: batches judged by the recipe their rows use. The
packaged skill and the pages in `docs/` still describe the old behaviour, except the generated option lists;
they are changed after this review and are not its subject.

**Read whole first:** in `deltas/D-003-trustworthy-previews/`: `D-003-spec.md` (the owner's brief, then the
working contract) and `D-003-plan.md`. Then `docs/dev/specs/preview-and-reading-scope.md` (the faults as
found), `AGENTS.md` from "Product Truth" down, and
`~/.claude/skills/harness-build/references/disciplines/quality-baseline.md` (the correctness, safety and
test-honesty floor; repo rules control style above it).

**Never call a real provider.** Use `tests/e2e/fake_provider.py` and `tests/e2e/fake_gemini.py` on 127.0.0.1
with a dummy key, and run `genmaster` with `env -u GEMINI_API_KEY -u OPENAI_API_KEY` and `--workspace PATH`.
`tests/e2e/operator_cli.py` drives the CLI in a few lines; `tests/e2e/test_preview_scope.py` and
`test_reading_scope.py` show how. Tests: `uv run pytest -n 4 -q PATH`, in the foreground. Skip what ruff,
pyright and the tests already block. Give paths in the reply relative to the repository, with no home folder
in them.

**What was run on `ffd824e`:** the whole suite in four parts → 2742 passed, 1 skipped; `uv run ruff check`
and `uv run pyright` → clean. No live provider was called.

## The question

**You audit data protection, and you also pay the bill. Can an approval send something its preview did not
say, or a reading command print a row or a column that its options leave out?**

Follow the rows. For previews: `app/request_preview.py` (`RowsToSend`), then `app/runs.py`
(`_plan_existing_project_run`, `plan_one_shot`, `plan_resume_run_jobs`, the `_replayed_*` plans,
`_covered_rows`), `app/samples.py` and `cli/views.py`, against what `runs/execute.py` and `runs/batch.py`
then send. For reading: `app/answers.py`, `inspect_run` in `app/runs.py`, `app/shown_request.py`,
`runs/models.py` (`was_sent`, `jobs_a_batch_may_have_sent`) and the screens, in both output formats and on
their error paths.

Then ask whether anything that protected the whole run is weaker: column, schema and key checks for recipes
that only later rows use; the binding of a saved preview; replay; batch ownership; the count of rows that may
already have cost money. Last, ask whether the tests could pass with the behaviour broken.

## Reply

Answer the question first. Then one entry for each finding: file and line, what is wrong, who meets it, the
command and its output where it can be run (label the rest "judgement"), and the smallest repair. List
anything else you saw under its own heading. Say plainly if there are no findings.
