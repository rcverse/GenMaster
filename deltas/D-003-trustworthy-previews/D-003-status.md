# D-003 — log
D-003-trustworthy-previews · opened 2026-12-26

Seed: `docs/dev/specs/preview-and-reading-scope.md`.

- 2026-12-26 · ruled: the known faults, rechecked on `main` at 0912a31 — "agree" → five join this delta: `--display-name` on a column whose name holds `=` changes nothing and reports success; `run stop` refuses a sample run that is sending; the partial-export refusal prints `PROJECT RUN` and drops `--workspace`; a skill install into a read-only home names no next step (`genmaster skill --print`); a folder named `GenMaster` is taken for a `genmaster` workspace on a Mac. Fixed by D-003's subject: preview counts, files and recipes, the batch refused for a recipe no row uses, a pilot's reading that returns unsent rows, and an ended batch that says "not sent yet" with 0 possibly billed. Let wait: a failing proxy that shows only "Connection error", until a user meets it; the clips of 0.2.0, until the next release; the `screening` label, until the home page's opening is worked on. Closed, no longer happens: two starts in one second. Still to write into `docs/dev/specs/`, where "Due now that D-002 has merged" then goes
- 2026-12-26 · stops: as AGENTS.md, except that the owner, asleep, asked for an autonomous build: the brief's approval is delegated for this delta, with the seed's recommendations standing for any question they leave unanswered. Acceptance, merging, pushing `main`, releasing, and paid or live provider calls stay the owner's
- 2026-12-26 · ruled: do recipe counts cover only the rows about to be sent — yes → brief, call 1
- 2026-12-26 · ruled: correct the JSON output's existing fields, with a line in the release notes — yes → brief, call 2
- 2026-12-26 · ruled: limit what an agent reads through skill text only — "no, fix it in the CLI": `run inspect --answers` leaves out rows never sent and counts them; a new option, approved, chooses the columns shown, its name to match the existing ones; the skill asks only for agreed rows and columns; the release notes say that fewer rows come back → brief, call 3; contract 7, 8, 11
- 2026-12-26 · ruled: leave an excluded row out of a prepared copy of the table, and name it at hand-back — yes → brief, call 4
- 2026-12-26 · brief approved · next: harness-build — delegated; calls 5 and 6 were decided for the owner, to be shown at acceptance
- 2026-12-26 · review: T1 to T5 — Codex gpt-6.2-sol, high — 7 must-fix, 1 noted → T11 repairs the seven, and the count of other rows' answers; the noted one, a refused batch whose data was already uploaded, goes to the docs in T10. The first try, at night, met the Codex usage limit and reviewed nothing
- 2026-12-26 · settled: a saved preview is refused if a file that was missing when it was made has appeared since — the preview said that row would stay behind → A13
- 2026-12-26 · settled: a preview is refused if the data or a recipe changes while it is being made, or while the question waits on the screen — the answer covers only what was shown → A13
- 2026-12-26 · settled: `run inspect --answers --job` no longer counts the other rows' answers in JSONL (`tallies` is empty) — reading one row must show one row → A7
- 2026-12-26 · settled: an applied preview, previewed again, repeats the rows, counts and files that were approved, where it showed 0 — `applied: true` says that nothing more is sent → A4
- 2026-12-26 · settled: no project is started inside a folder whose name differs from `genmaster` only in case, unless it already holds projects — without this, a command run beside the `GenMaster` folder would still write into it → A12
- 2026-12-26 · settled: under a permission for names, counts or some rows, the skill keeps an agent off plain `run inspect` and tells it to read only the last line of a send's output — an error there can quote a response → A11
- 2026-12-26 · review: delta — Codex gpt-6.2-sol, high — 17 findings: 16 must-fix, 1 noted (the release notes, for the next release) → T12, T13, T14. Pull request 5 is open; GitHub's checks passed on `e088414`, before these repairs
- 2026-12-26 · paused by the owner with T12 written and not yet verified by the whole suite; the plan's notes say what is left
- 2026-12-26 · resumed; T12 verified by the whole suite, its new tests red on the code before it
- 2026-12-26 · settled: a row that a preview said would not be sent stays behind even when its missing file has arrived; the other rows go, and a resume preview offers it again. This replaces the refusal of the whole preview settled above — one late file should not stop the rows that were approved → A13
- 2026-12-26 · settled: a file that exists but cannot be opened is listed under `Will fail` before the send — it would have failed anyway → A2
- 2026-12-26 · settled: the JSON output's batch record leaves out what was sent: request text, prompt, file names — a question about the batch is not a question about its rows → A7
- 2026-12-26 · settled: an applied preview shows how many rows were approved, and a damaged saved preview that does not say which rows stay is refused → A4, A13
- 2026-12-26 · settled: the skill asks for a yes of its own before an agent reads error text, or the file names and recipe values in a preview; without it, a script prints only the fields the skill names → A11
- 2026-12-26 · settled: a row excluded after a pilot goes into a prepared copy, in a new project, before any later run — a skip holds only for its own run → A11
- 2026-12-26 · review: T12-2 — Codex gpt-6.2-sol, high — stopped by OpenAI's own filter before it replied; its log shows 8 must-fix → T15, T16, and 2 for the owner below. Not run again: a fresh run is the owner's to ask for
- 2026-12-26 · settled: when the data or a recipe is saved at the very moment a run copies it, nothing is sent and no run is left behind — the approval covered the earlier version → A13
- 2026-12-26 · waits: ten rows in a row that a preview already listed under `Will fail` set off the stop after ten failures, so good rows after them are not sent; nothing is charged, and a resume sends them — the ten-failure rule is documented and older than this delta, and changing what counts is a product decision
- 2026-12-26 · waits: when a file is missing at the moment a saved preview is applied at the prompt, its row stays behind as the screen said, but previewing that applied ID later repeats the saved preview and does not list the row — `run status` counts it as failed; the repair would add to what a saved preview records
- 2026-12-26 · ruled: accept D-003, and each find as recommended — "accept" → merge pull request 5; the ten-failure stop and the replayed preview wait, in `docs/dev/specs/deferred-work.md`; the late review is not run again; the permission prompts are trimmed as a separate quick fix
- 2026-12-26 · acceptance: approved at eed6ccd
- 2026-12-26 · close: delta — ready to merge
