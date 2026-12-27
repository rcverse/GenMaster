# Review request — D-006, get started alone

You took no part in this work. You are in a scratch copy: run and change anything here. Propose; do not edit the
original.

**Commits:** `5c0bcf3..HEAD` on branch `D-006`. Read `deltas/D-006-get-started-alone/D-006-spec.md` whole (the brief and the
working contract), `D-006-plan.md`, `D-006-status.md` with its `settled` lines, `D-006-demonstrations.md` and
`D-006-agent-conversations.md`, `AGENTS.md` from "Product Truth" on, and
`~/.claude/skills/harness-build/references/disciplines/quality-baseline.md`.

**Never call a real provider.** Use the stand-ins in `tests/e2e/` on 127.0.0.1 with dummy keys, and run `genmaster` with
`env -u GEMINI_API_KEY -u OPENAI_API_KEY -u GOOGLE_API_KEY` and `--workspace PATH`. The environment is ready: use
`.venv/bin/genmaster`, `.venv/bin/python` and `.venv/bin/pytest -n 4 -q PATH`, in the foreground, on the tests you need, not
the whole suite. Guided commands need a terminal: `tests/e2e/test_setup_walk.py` shows how to answer them. Skip what ruff,
pyright and the tests already block. Give paths relative to the repository, with no home folder in them. Finish in about
fifteen minutes.

**What was run on the final code:** the whole suite in parts → 3074 passed, 1 skipped; ruff and pyright → clean; website
build → no issues.

## Part one — the contract

Does the product do everything the working contract promises, and nothing it does not? Does the contract deliver every
line of the brief, and does each `settled` line leave the brief true? Does each demonstration show what it says? Would the
owner be surprised by anything here that neither the brief nor a `settled` line tells them?

## Part two — the critic

**You are a newcomer with a spreadsheet, a deadline and no patience, and you have never used a terminal tool that spends
money. Where does the new way in mislead you, lose your work, send something you did not mean to send, or leave you
stuck?**

Try `genmaster setup` with awkward tables and answers: names with spaces, quotes or other scripts, a workbook with several
sheets, one row, an empty prompt file, a prompt pasted with line breaks, an address typed wrongly, a folder with
subfolders, a second project of the same name, a very narrow terminal. Read the README's first screen, the tutorial,
`docs/how-to/local-models.md`, the home page's text in `site/page.html` and the skill's `references/first-task.md` as that
person would, and check each claim against the code.

## Reply

Answer the two parts apart. Then one entry for each finding: file and line, what is wrong, who meets it, the command and
its output where it can be run (label the rest "judgement"), and the smallest repair. List anything else you saw beneath,
shortly. Say plainly if a part has no findings.
