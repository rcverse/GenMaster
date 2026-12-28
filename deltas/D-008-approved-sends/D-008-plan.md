# D-008 — plan
Records stay here, untracked, until the release; each task's evidence is in its commit on the local branch `D-008`.

## Tasks
- [x] T1 A request that leaves the recipe's address is refused before it is sent — serves 1, 2, 3, 4 · respects 1, 2, 5 · boundary:
  `providers/`, `errors.py`, the stand-ins, `tests/e2e/test_local_address.py`, the pages that say where data goes · check:
  `uv run pytest -q tests/e2e/test_local_address.py tests/providers` — red on a row, a file or a key that reaches the address a
  redirect or an upload link names, and on a redirect within the address that is refused
- [x] T2 Collecting a batch checks the saved recipe before its first request — serves 5, 6 · respects 3 · boundary: `runs/batch.py`,
  `app/runs.py`, the error text, batch tests and pages · check: `uv run pytest -q tests/runs/test_batch.py tests/e2e/test_batch_outcomes.py`
  — red on a request to an edited address in any state, a changed record, and a batch that cannot be collected after the file is restored
- [x] T3 A payment or deletion question drops the keys typed before it — serves 7, 8, 9 · respects 4 · boundary: `cli/page.py`,
  `cli/interaction.py`, `cli/colours.py`, `cli/guided/resolve.py`, terminal tests, pages · check: `uv run pytest -q tests/cli/test_questions.py
  tests/cli/test_colours.py tests/cli/test_guided_resolution.py` — red on an early `y` that sends or deletes, and on a later `y` that is lost
  - review: a security auditor — can a row, a file or a key still leave for an address the user did not approve, or a payment be approved by a key
    pressed before its question?
- [x] T4 One real Gemini upload, one row and one small file — serves 2 · check: the row completes, and each address the client contacted is
  printed · go-ahead given 2026-12-28
- [x] T5 What the review found — serves 1, 2, 4, 5, 7 · boundary: `providers/contract.py`, `providers/gemini.py`, `runs/batch.py`, `app/runs.py`,
  `cli/{colours,page,interaction}.py`, guided resolve and configure, their tests and pages · check: `uv run pytest -q tests/e2e/test_early_keys.py
  tests/e2e/test_local_address.py tests/e2e/test_batch_outcomes.py` — red on each finding
