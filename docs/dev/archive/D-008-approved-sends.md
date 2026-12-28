# D-008 approved-sends — closed 2026-12-28
normal · opened 2026-12-28
full record: tag `archive/D-008` — the log at
`git show archive/D-008:deltas/D-008-approved-sends/D-008-status.md`, each task's evidence in its
commit, `git log archive/D-008`

**Delivered.** Rows, files and keys go only to the address in the recipe. Collecting a batch checks the saved recipe before it
contacts the provider. A key pressed before a question about paying or deleting does not answer it. Released in 0.7.0.

**How it went.** The owner asked whether the first point was an invented problem. It had been described as an attack, and the real
cases are ordinary: a gateway that hands uploads to Google, and a service that redirects. The brief was changed to say so, and
kept the repair. The work stayed on one computer until it could be released, and so did this record. The early key turned out to
reach `run resolve` and the project's key as well. Codex found seven faults, all repaired but one part: a file swapped out and back
between two checks. It has not read the repairs.

**Where the results live.** The rule on addresses: `docs/dev/decisions/2026-12-28-requests-stay-at-the-recipes-address.md`, and what to
check at an SDK upgrade: `docs/dev/maintenance-concerns.md`. Tests: `tests/e2e/test_local_address.py`, `tests/e2e/test_early_keys.py` and
`tests/e2e/test_batch_outcomes.py`. In the folder at the tag: `old_previews.py.txt`, which applies the last release's previews and
batch with a new version, `live_upload.py.txt`, and the review replies of D-007.

**Left out.** Nothing. The owner closed the draft security advisory without publishing it, because GenMaster had no users yet.
