# Review request — D-001, one name for each idea

You took no part in this work. Read it as its harshest critic. You are in a scratch copy: run and change
anything here. Propose; do not edit the original.

**Commits:** `1d538d4..824b8d7` on branch `D-001` (`git diff 1d538d4..HEAD`). `1d538d4` holds the 0.3.0
program. **Read whole first:** `deltas/D-001-one-name/D-001-spec.md` (the owner's brief, then the working
contract), `D-001-plan.md` (the tasks and their checks), `before-and-after.md` (what the owner will be
shown), `AGENTS.md` from "Product Truth" down, and
`~/.claude/skills/harness-build/references/disciplines/quality-baseline.md` (the
correctness, safety and test-honesty floor; repo rules control style above it). There are no `settled`
lines.

**Never call a real provider.** Use `tests/e2e/fake_provider.py` on 127.0.0.1 with a dummy key, and run
`genmaster` with `env -u GEMINI_API_KEY -u OPENAI_API_KEY` and `--workspace PATH`. Tests:
`uv run pytest -n 4 -q PATH`. Skip what ruff, pyright and the tests already block.

**What was run on the shipping tree (4cd7092):** `uv run pytest` → 2658 passed, 1 skipped; `ruff check`,
`pyright` and the website build → clean. One scripted walk of 47 commands by the starting program and by
this one against a stand-in → the same recipe files, 18 requests, JSONL names, types and codes for 24
commands, files on disk, CSV exports and run events. This program resumed and exported a workspace made
by the starting one. Home page recorded again, built, and read in Chrome at 1280 and 390 pixels. No live
agent was run on the skill.

## Part 1 — the contract

1. Does the product do everything the working contract promises (Acceptance 1–12), and nothing it does
   not?
2. Does the working contract deliver every line of the brief?
3. Does `before-and-after.md` show what it says?
4. Would the owner be surprised by anything here that the brief does not tell them?

## Part 2 — the critics

- **A person about to pay:** does any card in `src/genmaster/skills/genmaster/` disclose less, or ask for
  less approval, than at `1d538d4`? Does any reworded rule now permit something it forbade?
- **A newcomer reading only the docs:** where does a replaced name survive, a new name mean two things, a
  sentence stop being true, or a docs page quote a label the program does not print? Look hard at
  "response" where a rejected or missing one was meant, and at error messages and remedies that no test
  reads.
- **A script writer:** does any machine-readable output, saved file or exit status differ from
  `1d538d4`?

## Reply

Two parts under their own headings, never merged or ranked together. For each finding: file and line,
what is wrong, who meets it, the command and its output where it can be run (label the rest
"judgement"), and the smallest repair. Say plainly if a part has no findings.
