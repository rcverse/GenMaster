# D-005 — log
D-005-every-row-any-table · opened 2026-12-26

- 2026-12-26 · ruled: is "general-purpose, with functions that come from research needs" the identity — "yes" → `PRODUCT.md`, Users
- 2026-12-26 · ruled: do skipped rows stay in the exported file — "agree", reversing the 25 December ruling in D-002 that dropped it as a new feature → the brief, contract 1
- 2026-12-26 · ruled: the brief's five calls — "approve all", each as recommended → the calls in the brief; contract 1 to 4, 8 and 9 already say so; D-004 waits for this delta before its next milestone
- 2026-12-26 · brief approved · next: harness-build
- 2026-12-27 · ruled: how the unattended run works — "85%limit, others, yes / chatgpt review to be using gpt-6.3-astra at high" → the reviewer for this delta is Codex, `gpt-6.3-astra`, high effort; pushing the branch and opening its pull request are allowed, merging is not; a model name counts as the same with a date or a three-digit version after it, and not with a shorter number → contract 13, T4
- 2026-12-27 · settled: a skipped row that already had a response is exported without it, with the status `skipped` — the person took the row out, and the file left that response out before too
- 2026-12-27 · settled: a row whose accepted response is from before a later failed attempt shows the failed status — the same rule as for any earlier response, and the one `run status` uses
- 2026-12-27 · settled: a `.tsv` file is read too, the same way as a CSV separated by tabs — it is the usual name for one, and the owner's ask was for tab files
- 2026-12-27 · settled: from Excel, a number keeps 15 digits, as Excel does, and loses its currency or percent sign (`0.5` for 50%); a time is `14:30:00`, a length of time is hours, minutes and seconds (`30:05:00`); a date at midnight has no time; an error cell arrives as its text, `#N/A` — the value and not the look, as for dates
- 2026-12-27 · settled: from Excel, an empty column without a heading is left out wherever it stands, an empty row between others stays, and a merged cell gives its value to the first cell only — the page about data says so
- 2026-12-27 · settled: a hidden sheet with data is offered like any other — nothing hidden is used or left out silently
- 2026-12-27 · settled: one CSV cell can hold more than 131,072 characters; 0.5.0 stopped with an unexpected error — a fault found on the way, and one cell can hold a whole paper
- 2026-12-27 · settled: on the screen, a suggested command stands on a line of its own that GenMaster never breaks — at 80 columns a command with `--workspace` was split in two and failed when pasted
- 2026-12-27 · settled: `run inspect --job` also suggests what to do for a row whose response failed its check: send it again, accept it where that is allowed, or skip it. The error stored with the row says the same without commands, because it is written before the names are known and is kept for good
- 2026-12-27 · review: delta — Codex, gpt-6.3-astra, high — contract: 9 must-fix, 1 noted; critic: 11 must-fix, none noted; every finding is taken in, as T9 to T12
- 2026-12-27 · settled: a CSV with a quotation mark that never closes is refused, also a comma CSV that 0.5.0 took — it would turn the rows after it into one cell, and one row's text would be sent with another's
- 2026-12-27 · settled: from Excel, a time keeps its thousandths of a second when it has them, and a length of time below zero is `-00:30:00`
- 2026-12-27 · settled: a preview of `run one-shot` saved by 0.5.0 is applied with the rows it showed, also where this version would read the file's separator differently; every other preview is refused when its table is read differently
- 2026-12-27 · settled: `--column-order` on the command still sets the exact columns, so it is the one way to an export without `genmaster_status` besides `--answered-only` — it does what it says, and contract 5 has it so
- 2026-12-27 · settled: when an export is refused because rows are missing a response, the suggested command keeps the format, the columns and the headings that were asked for — without them it could write columns that were left out on purpose
- 2026-12-27 · settled: a heading renamed to `genmaster_status` keeps the name, and the status column becomes `genmaster_status_2`
- 2026-12-27 · settled: for a failed row that kept an earlier response, `run inspect --job` offers only a resume with `--rerun-resolved` — an ordinary resume selects no row
- 2026-12-27 · review: T7-2 — Codex, gpt-6.3-astra, high; a first attempt stopped at the owner's ChatGPT limit, and what its notes showed became T13 and T14 — 9 must-fix, taken in as T15; 1 noted (5): a preview that 0.5.0 made of a file with an open quotation mark still sends the rows it showed, because the brief promises that those previews keep working
- 2026-12-27 · settled: a preview saved by 0.5.0 keeps its rows also when its file has a quotation mark that never closes — it sends exactly the rows that were shown and approved, and a fresh preview of that file is refused
- 2026-12-27 · waits: the repairs of the late review (T15) have not been read by a second reviewer — the owner allowed one full review and one more, and both are used
- 2026-12-27 · ruled: does the second reviewer read the repairs of the late review (T15) — "yes", a third Codex review, gpt-6.3-astra, high, limited to `bf5d3a7` → review T7-3 in the plan
- 2026-12-27 · review: T7-3 — Codex, gpt-6.3-astra, high — 10 must-fix, taken in as T16 to T18: no approved preview was sent twice; a file that changes for one reading, a linked recipe and a replaced run could still send what was not approved
