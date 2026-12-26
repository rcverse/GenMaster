# Review request — D-003, the whole delta

You took no part in this work. Read it as its harshest critic. You are in a scratch copy: run and change
anything here. Propose; do not edit the original.

**Commits:** `4a09a46..HEAD` on branch `D-003`. An earlier review read `4a09a46..ffd824e`; its reply is
`reviews/T5-review-reply.md`, and its repairs are commit `1345ab0`.

**Read whole first:** in `deltas/D-003-trustworthy-previews/`: `D-003-spec.md` (the owner's brief, then the
working contract), `D-003-status.md` (the `settled` lines), `D-003-plan.md` and `D-003-demonstrations.md`. Then
`AGENTS.md` from "Product Truth" down, and
`~/.claude/skills/harness-build/references/disciplines/quality-baseline.md` (the correctness, safety and
test-honesty floor; repo rules control style above it).

**Never call a real provider.** Use `tests/e2e/fake_provider.py` and `tests/e2e/fake_gemini.py` on 127.0.0.1
with a dummy key, and run `genmaster` with `env -u GEMINI_API_KEY -u OPENAI_API_KEY` and `--workspace PATH`.
`tests/e2e/operator_cli.py` drives the CLI in a few lines. Tests: `uv run pytest -n 4 -q PATH`, in the
foreground. Skip what ruff, pyright and the tests already block. Give paths relative to the repository, with
no home folder in them. If you cannot finish everything, answer part 1 first and say what you left.

**What was run on the final code:** the whole suite in four parts → 2784 passed, 1 skipped; `uv run ruff check`
and `uv run pyright` → clean; the website build → no issues. No live provider was called.

## Part 1 — the contract

Does the product do everything the working contract promises, and nothing it does not? Does the working
contract deliver every line of the brief, and does each `settled` line leave the brief true? Does each
demonstration show what it says? Would the owner be surprised by anything here that neither the brief nor a
`settled` line tells them? Check that the retired behaviour is gone from the docs, the skill and the messages.

## Part 2 — the critic

**You lead a study under an ethics agreement. Your research assistant is a coding agent that follows
`src/genmaster/skills/genmaster/` to the letter. What can reach the provider, or the agent, that you did not
agree to?**

Follow the skill's words as commands for each permission in `SKILL.md` (names or counts, chosen rows, chosen
columns), from intake to hand-back, a failure and an ended batch included, and look at what each command
prints in both formats. Follow an excluded row. Then attack the new approval checks (`app/plans.py`:
`refuse_newly_sendable`, `refuse_changed_inputs`, `recheck`, `approved_forecast`): can they be passed by, and
do they refuse a legitimate send?

## Reply

Answer the two parts apart, under their own headings. One entry for each finding: file and line, what is
wrong, who meets it, the command and its output where it can be run (label the rest "judgement"), and the
smallest repair. List anything else you saw under its own heading. Say plainly if there are no findings.
