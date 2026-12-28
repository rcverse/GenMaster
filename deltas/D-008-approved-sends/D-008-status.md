# D-008 — log
D-008-approved-sends · opened 2026-12-28

- 2026-12-28 · opened in `.harness/staging/D-008/`, not in `deltas/`: it describes weaknesses with no released fix. It moves to `deltas/` once the release is out
- 2026-12-28 · reproduced on 3e32d87, against local stand-ins (`private/test_repro.py`, `private/test_early.py`): a redirect carried the row in three formats, and the key in Gemini's; an upload link carried the file; collecting a batch sent the key to an edited address, in three batch states; an early `y` sent two rows, and deleted a project
- 2026-12-28 · ruled: the brief — "others look good" → call 2: the work stays on this Mac until the release · open: call 1, asked "under what circumustances would it go to another address? are we inventing problems?"
- 2026-12-28 · ruled: call 1 — "yes" → point 1 is in; and one real Gemini upload before the merge, one row and one small file, with the owner's key · open: none. The owner also said "We also have no users yet", so whether the advisory is published at all is theirs to decide at the release
- 2026-12-28 · brief approved · next: harness-build · build: here
- 2026-12-28 · T1-T4 done: whole check at 202a486, 3220 passed; one real Gemini upload completed and every request went to generativelanguage.googleapis.com; four previews and a batch of the published 0.6.0 work
- 2026-12-28 · review: delta — Codex, gpt-6.2-sol — contract: 3 must-fix (an unreadable recipe gave another message; an address with non-ASCII letters was refused; batch rows and the advisory text missing from the contract), 1 noted; auditor: 4 must-fix (keys between the drop and the question; a background approval broke on return; another port at Google; the recipe read before it was checked), 2 noted; repaired in T5. Declined: a file swapped out and back between two checks, because who can do that can also change the check value
- 2026-12-28 · settled: the payment question of `run resolve` and the question about a project's key take a typed `y` and Enter, like every other approval, and stay on the screen — the list's one-key question could not be shown before the early keys were dropped
- 2026-12-28 · settled: when a file of a batch is refused at upload, the batch is not submitted and its rows stay pending, as for any other failed upload; the contract said `failed_request`, which holds for rows sent one by one
- 2026-12-28 · T5 done; whole check 3230 passed at 91b92c3; previews and a batch of 0.6.0 checked again; acceptance asked
- 2026-12-28 · ruled: acceptance — "yes, /release" → push D-008, open its pull request, merge into main once its checks pass; the release starts after it · open: none
- 2026-12-28 · acceptance: approved at 91b92c3
- 2026-12-28 · close: delta — ready to merge; the folder retires after the release
- 2026-12-28 · merged as pull request 9; released in 0.7.0, checked on PyPI. The folder enters git now that the repairs are out, with the four review replies of D-007 that waited for it
