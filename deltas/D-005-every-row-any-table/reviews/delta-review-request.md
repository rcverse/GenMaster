# Review request — D-005, the whole delta

You took no part in this work. Read it as its harshest critic. You are in a scratch copy: run and change
anything here. Propose; do not edit the original.

**Commits:** `dceade2..HEAD` on branch `D-005`.

**Read whole first:** in `deltas/D-005-every-row-any-table/`: `D-005-spec.md` (the owner's brief, then the
working contract), `D-005-status.md` (the `ruled` and `settled` lines), `D-005-plan.md` and
`D-005-demonstrations.md`. Then `AGENTS.md` from "Product Truth" down, and
`~/.claude/skills/harness-build/references/disciplines/quality-baseline.md` (the correctness, safety and
test-honesty floor; repo rules control style above it).

**Never call a real provider.** Use `tests/e2e/fake_provider.py` and `tests/e2e/fake_gemini.py` on 127.0.0.1
with a dummy key, and run `genmaster` with `env -u GEMINI_API_KEY -u OPENAI_API_KEY` and `--workspace PATH`.
`tests/e2e/operator_cli.py` drives the CLI in a few lines. The environment is ready: use `.venv/bin/genmaster`,
`.venv/bin/python` and `.venv/bin/pytest -n 4 -q PATH`, in the foreground, on the tests you need. If this sandbox
refuses a local socket, say so and call the functions directly. Skip what ruff, pyright and the tests already
block. Give paths relative to the repository, with no home folder in them. If you cannot finish everything,
answer part 1 first and say what you left.

**What was run on the final code:** the whole suite in four parts → 2922 passed, 1 skipped; `uv run ruff check`
and `uv run pyright` → clean; the website build → no issues. No live provider was called.

## Part 1 — the contract

Does the product do everything the working contract promises, and nothing it does not? Does the working
contract deliver every line of the brief, and does each `settled` line leave the brief true? Does each
demonstration show what it says? Would the owner be surprised by anything here that neither the brief nor a
`settled` line tells them? Check the pages under `docs/`, the skill under `src/genmaster/skills/genmaster/` and
the messages against what the commands do.

## Part 2 — the critic

**You audit paid requests and the data behind them. Can applying a preview send twice, lose the record that it was
sent, or send something other than what the preview showed — because of how its run is named, or because of how a
table was read?**

Attack `free_run_name`, `previewed`, `_free_project_root` and the order in which a name is settled, recorded and
published (`app/runs.py`, `app/samples.py`, `app/plans.py`, `runs/service.py`), with two previews of one second,
two applies at once, a crash between the record and the run, a one-shot, a sample with several recipes, a Gemini
batch, and a preview saved by 0.5.0. Then attack `table_input.py` with files people really have: from Excel,
LibreOffice, Google Sheets, pandas and R. Where does a value change, vanish or move to another column without a
word?

## Reply

Answer the two parts apart, under their own headings. One entry for each finding: file and line, what is
wrong, who meets it, the command and its output where it can be run (label the rest "judgement"), and the
smallest repair. List anything else you saw under its own heading. Say plainly if there are no findings.
