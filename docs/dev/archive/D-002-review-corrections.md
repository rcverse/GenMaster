# D-002 review-corrections — closed 2026-12-25
normal · opened 2026-12-25
full record: tag `archive/D-002` — the log at
`git show archive/D-002:deltas/D-002-review-corrections/D-002-status.md`, each task's evidence in its
commit, `git log archive/D-002`

**Delivered.** The docs, the agent's skill and the home page say what GenMaster does, wherever two outside
reviews of 0.3.0 showed otherwise. GenMaster names `resolve` only when a failed row waits for a person. A
response saved just before a crash is used and is not paid for twice, a refused batch leaves no upload
behind, a comparison always gives a workbook with names Excel accepts, and guided setup works for a folder of
files. urllib3 and Pygments were updated in the lock file.

**How it went.** It began as text corrections. The next action was corrected in the program because agents act
on it. After the first review the owner folded in four known faults, and two home page wordings, instead of
opening a delta for them. The first review, by Codex, had six must-fix findings, among them a resolver that
called a row on its way a failure. The second, over T10 to T16, had three: an unreadable response that hid the
others after a crash, a late recovery that undid a skip, and an interrupted deletion that was never finished.

**Where the results live.** Next actions and states: `docs/reference/statuses.md`. After a crash:
`docs/how-to/run.md`, with the checks in `src/genmaster/runs/outcomes.py`. Uploaded files:
`docs/data-and-cost.md`. Every review point and its result:
`git show archive/D-002:deltas/D-002-review-corrections/D-002-findings.md`; the runs before and after:
`before-and-after.md` beside it.

**Left out.** Preview counts, what an agent reads, and the Send card's text:
`docs/dev/specs/preview-and-reading-scope.md` (D-003). The home page's opening:
`docs/dev/specs/website-follow-ups.md`. Not tried: a live Google batch, a workbook in Excel itself, and the
changed skill with a live agent (`docs/dev/specs/release-follow-ups.md`).
