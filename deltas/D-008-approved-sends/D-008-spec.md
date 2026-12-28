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
4. A row sent by itself ends as `failed_request`. A batch whose upload is refused is not submitted, and its rows stay pending. `run inspect --job` and the JSON error name both addresses and the remedy, without the key.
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
