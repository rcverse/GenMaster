# Review request — D-008, the whole delta

You read this work as a security auditor and took no part in it. Read the commits `3e32d87..202a486` on branch `D-008` in this scratch
copy (`git log -p 3e32d87..202a486`). `AGENTS.md` holds the repository's rules. You may run and change anything in this copy. Use only
the local stand-ins in `tests/e2e/` (`fake_provider.py`, `fake_gemini.py`, `fake_responses.py`); call no real provider. Run tests with
`.venv/bin/python -m pytest` from the original checkout if this copy has no environment, with `PYTHONPATH` set to this copy's `src`.

Show each finding with a command and its output where the code can be run. Label the rest as judgement. Name files by their path in the
repository, and leave this machine's paths out of quoted output. Propose repairs; do not commit. Skip what lint and types block.
Check correctness, safety and the honesty of the tests: would each test fail if the behaviour were wrong?

## Part 1 — the contract
Does the product do everything that the working contract below promises, and nothing that it does not? Does the working contract deliver
every line of the brief? Would the owner be surprised by anything here that the brief does not tell them? Are the changed pages true?

## Part 2 — the security auditor's question
Can a row, a file or a key still leave for an address that the user did not approve, or can a payment or a deletion still be approved by a
key pressed before its question was on the screen? Look at every request each SDK client can make, every state of a batch, every command
that builds a connector from a saved run, every question that pays or deletes, and what a refused request leaves in the run's records.
Say also whether anything that worked before is broken: retries, uploads, batches, proxies, a redirect within one address, input that is
not a terminal, and suspended or background jobs.

Answer the two parts apart. For each finding: must-fix or noted, the evidence, and the smallest repair.

## Evidence so far
`uv run python scripts/check.py` at 202a486: 3220 passed, 1 skipped; lint, types and website pass.

# D-008 — sends only what was approved, where it was approved
D-008-approved-sends · depth: normal · 2026-12-28 · source: the draft security advisory, and `docs/dev/specs/release-follow-ups.md`, "Before the next release"

The owner, on 2026-12-28: "Repair what the draft security advisory describes, and the early y, so that we can release." The advisory
has four points. Points 3 and 4 are on `main` since D-007. Points 1 and 2 and the early `y` are open, and hold the release.

**This folder stays out of git until the fixed version is released.** `deltas/` is public.

## The brief

**What you will get**
- Rows, files and keys go only to the address in the recipe. When the service there passes a request on to another address, nothing
  goes to that address. The row fails, and its message names both addresses and says what to change.
- `run batch-collect` first checks that the run's saved recipe is unchanged, and contacts the provider only after that. When the
  recipe was changed, it stops and sends nothing, and the batch stays as it was. Put the file back, and collecting works again.
- A `y` typed before a question about paying or deleting no longer answers it. The question waits for a key pressed after it is on
  the screen. This holds for every such question, the ones in `run resolve` included.
- The advisory's text is brought up to date, for you to publish with the release.

**What it will not do**
- It does not protect a run folder from a person who can write to it and who also recalculates the saved check value beside the
  recipe. That value finds a change; it is not a lock. The advisory will say so.
- Saved previews, runs and batches from 0.6.0 keep working. `--yes` and `--output jsonl` behave as today.
- Other questions, such as those in setup, still take keys typed ahead.
- It does not release or publish anything. The release is yours to start with `/release`, after the merge.

**How you will be shown that it works**
- Each fault failing on today's code and then repaired, against local stand-ins at no cost: a redirect in all three API formats, a
  Gemini file upload sent elsewhere, a changed recipe before a batch is collected, and an early `y` for a send and for a deletion.
- What must keep working: a normal send, upload and batch, and a preview saved by 0.6.0.
- One real upload to Gemini with your key before the merge: one row, one small file. It shows that Google's own upload links pass.
- Codex reads it as a security auditor before you accept it.

**Your calls**
1. May a request that a service passes on to another address fail, with the reason, in place of going there? — I recommend yes. It is
   rare and is not mainly about attackers: a hostile service already has the row and the key. Two ordinary cases exist. A Gemini gateway
   can hand a file upload straight to Google, past itself (reported for the Bifrost gateway), and a service can redirect its bare address to
   `www` or to `https`. `docs/data-and-cost.md` says that requests go only to the provider named in the recipe. The cost: files through
   such a gateway stop working until the gateway is repaired or the recipe names Google. The other answer drops point 1 from
   the work and the advisory, and corrects that sentence in the docs. **Ruled:** yes, point 1 is in (2026-12-28).
2. Where does the work stay until the release? — I recommend this Mac alone: the branch goes to GitHub only when it is ready, and
   the pull request, its checks, the merge and the release follow in one sitting. The repair shows the weakness to anyone who reads it.
   The cost is that no other machine can carry on until then. The other answer is a private copy that GitHub makes for the
   advisory; it is a backup, but GitHub's checks do not run there. **Ruled:** as recommended ("others look good", 2026-12-28).

## The working contract

### Acceptance
1. In all three formats, a redirect to another scheme, host or port sends nothing there: no row and no file (307, 308), and no key
   (any redirect status).
   A redirect within the same address is still followed.
2. A Gemini upload link to another address receives no bytes. For a recipe at Google's own address, HTTPS hosts under
   `.googleapis.com` are the same service; a look-alike host is not.
3. The rule covers every request of a client: generation, upload, file and batch calls, download and cleanup.
4. The row ends as `failed_request`. `run inspect --job` and the JSON error name both addresses and the remedy, without the key.
5. `run batch-collect`, with and without `--wait`, checks the run's fingerprint and batch binding before its first request in every
   state that can contact the provider, cleanup of an ended batch included. On a mismatch: no request, no change to the batch's
   record, exit status 1, and a message that says nothing was sent, the batch is untouched, and the file must be restored.
6. After the file is restored, the same command collects the batch.
7. Keys that wait in the terminal when a payment or deletion question is shown are dropped, whether they came before the command, or
   while the preview was made. Enter alone still means no. A `y` pressed after the question still means yes.
8. It covers `page.confirm` (every `require_permission`, and the partial export) and the resume and replay questions in `run resolve`.
9. Input that is not a terminal, `--yes`, `--force` and `--no-input` behave as before.

### Decisions
1. The check sits in the HTTP client, as a hook that sees each request before it leaves, redirects included. One place covers calls
   that GenMaster does not make itself.
2. Redirects within the address stay on, because a gateway may use them for a path.
3. The batch check comes at the start of reconciliation, under the run's lock, so no state can be added that skips it.
4. Early keys are dropped by the question and not at the start of the command, because a preview can take a while.
5. The saved repair of 2026-12-27 is the base for point 1. Its parts on keys are on `main` already; the rest is adapted.

### Touched seams
- The provider clients and their error text; batch reconciliation; the CLI's permission question; guided resolution.
- Truth files: `docs/reference/errors.md`, `docs/data-and-cost.md`, `docs/how-to/provider.md`, `docs/how-to/batch.md`,
  `docs/reference/output.md` where they describe this; the packaged skill if an operating agent meets the messages;
  `docs/dev/specs/release-follow-ups.md`; `docs/dev/maintenance-concerns.md` for the two SDKs' HTTP clients.
- Overlap: D-004 is parked and translates pages; the pages above change under it. No code overlap.

### Deferrals
- Publishing the advisory, with the fixed version in it — right after the release, by the owner.
- Committing this folder and the review replies of D-007 — right after the release.
Ledger: "Settle the draft security advisory" and "A `y` typed before the approval question" settled here; the release notes and the
rest of `release-follow-ups.md` postponed to `/release`.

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
- [ ] T4 One real Gemini upload, one row and one small file — serves 2 · check: the row completes, and each address the client contacted is
  printed · go-ahead given 2026-12-28
