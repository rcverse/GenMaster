# D-005 every-row-any-table — closed 2026-12-27
normal · opened 2026-12-26
full record: tag `archive/D-005` — the log at
`git show archive/D-005:deltas/D-005-every-row-any-table/D-005-status.md`, each task's evidence in its
commit, `git log archive/D-005`

**Delivered.** An exported file has every row of its run, with `genmaster_status` last and a count on the screen.
Excel files and CSV files separated by semicolons or tabs can be brought in. A dated version of the model asked for
is no mismatch, a run gets the name its preview showed, and suggested commands work when pasted. Beyond the brief,
a run is made from a private copy that is compared with the approval.

**How it went.** The owner approved all five calls as recommended, and the build ran unattended overnight. Codex
reviewed it three times: the whole delta (20 must-fix), the repairs of the paid-request path (9), and the repairs of
those (10). The later findings were rare: most needed a file or a run to change at one exact moment. Two older faults
were repaired on the way: an edit during the making of a run could reach the provider, and a failed `project create`
could delete a paid run. No outside reviewer has read the last repairs, T16 to T18; the owner accepted them knowing
that.

**Where the results live.** Exports: `docs/how-to/export.md` and
`docs/dev/decisions/2026-12-26-every-row-in-every-export.md`. Bringing data in: `docs/how-to/data.md`, with the code
in `table_input.py`. How a run is made from what was approved: `runs/service.py` and `tests/e2e/test_approved_rows.py`.
The runs beside 0.5.0, with their script: `D-005-demonstrations.md` and `demonstrate.py` in the folder at the tag.

**Left out.** Other file kinds, and refreshing a project's data: `docs/dev/specs/deferred-work.md`. G4 to G11:
`docs/dev/specs/improvement-backlog.md`. What the release notes must say, and the checks with a live provider and with
files from Excel itself: `docs/dev/specs/release-follow-ups.md`.
