# Review request — D-003, the repairs of T12 and T13

You took no part in this work. Read it as its harshest critic. You are in a scratch copy: run and change
anything here. Propose; do not edit the original.

**Commits:** `e088414..HEAD` on branch `D-003`. They repair the findings in `reviews/delta-review-reply.md`,
which read `4a09a46..e088414`.

**Read whole first:** in `deltas/D-003-trustworthy-previews/`: `D-003-spec.md` (the owner's brief, then the
working contract; A2, A4, A7, A8, A11 and A13 are the items served), `D-003-status.md` (the `settled` lines),
the lines of T12, T13 and T14 in `D-003-plan.md`, and `reviews/delta-review-reply.md`. Then `AGENTS.md` from
"Product Truth" down, and `~/.claude/skills/harness-build/references/disciplines/quality-baseline.md` (the
correctness, safety and test-honesty floor; repo rules control style above it).

**Where the values travel:** `app/plans.py` (`held_back`, `recheck`, `preview_fields`, `approved_forecast`) →
`app/runs.py`, `app/samples.py` → `runs/execute.py`, `runs/batch.py` → `runs/requests.py`
(`build_provider_request`). For reading: `app/serialization.py`, `runs/models.py`
(`BatchManifest.without_request_content`), `cli/views.py`, and the skill's `SKILL.md`, `references/intake.md`,
`stages.md`, `recovery.md` and `send.md`.

**Never call a real provider.** Use `tests/e2e/fake_provider.py` and `tests/e2e/fake_gemini.py` on 127.0.0.1
with a dummy key, and run `genmaster` with `env -u GEMINI_API_KEY -u OPENAI_API_KEY` and `--workspace PATH`.
`tests/e2e/operator_cli.py` drives the CLI in a few lines. Tests: `uv run pytest -n 4 -q PATH`, in the
foreground. Skip what ruff, pyright and the tests already block. Give paths relative to the repository, with
no home folder in them. If you cannot finish everything, answer the question first and say what you left.

**What was run on this code:** the whole suite in five parts → 2802 passed, 1 skipped; `uv run ruff check`,
`uv run pyright` and the website build → clean. No live provider was called.

## The question

**You lead a study under an ethics agreement. Your research assistant is a coding agent that follows
`src/genmaster/skills/genmaster/` to the letter. After these repairs, can anything still reach the provider,
or the agent, that you did not agree to?**

- For the provider: attack the held-back rows in every route (start, one-shot, sample, resume, a batch at each
  stage, a saved and an interactive approval, a batch that was prepared and then continued). Look also for a
  legitimate row that is held back.
- For the agent: follow the skill's words as commands for each permission, the new tables included, through a
  pilot, a failure stop, a refused and an ended batch, recovery and hand-back. Look at what each prints.
- Do the new tests fail when the behaviour they name is broken?

## Reply

One entry for each finding: file and line, what is wrong, who meets it, the command and its output where it
can be run (label the rest "judgement"), and the smallest repair. Say which of the earlier review's findings
are repaired and which are not. List anything else you saw under its own heading. Say plainly if there are no
findings.
