# Recovery: anything other than a clean, complete result

This is a detour inside 🧪 Pilot or 🚀 Full run. Read it when a run is partial, failed,
uncertain, interrupted, locked or warned. Commands take the global options
`--workspace PATH --output jsonl --no-input`, left out here. Every spend below goes through a
preview, the user's approval and `run apply --id ID --yes`, as in `SKILL.md`.

The rule under all of it: a request that may have reached the provider may already be paid
for. Never let a retry decide that. Show the user the evidence and let them choose.

## Start from the run's own evidence

`run status PROJECT RUN` gives the run state, counts by job status and the next action;
`run inspect PROJECT RUN --job JOB` gives one job's attempts, response, errors and possible charges; add
`--source-column COLUMN` for each column the user agreed to. Neither contacts the provider. Report what
they say, grouped by failure reason, before proposing anything.

Every "read" and "inspect" below keeps to the reading permission in `SKILL.md`, where an error takes its
own yes. Without it, work from the counts by status and the `failure_reason_counts` of a resume preview,
and give the user the command that shows the errors, so they can tell you what kind of problem it is.

Before offering a resume, read the gate's failure reasons. When the same rejection or validation
error repeats across rows, it is a design problem: agree the correction and use a new recipe and
a new run. Re-sending repeats paid requests. Tell the user the gate's possibly-billed count in
plain words.

An error or a failed job may carry `operational_error`. Its `dispatch_certainty` says whether
the request reached the provider, and its `retry_safety` describes retry policy; neither
determines whether a request was billed. Use `possibly_billed` for that disclosure. Report a
missing field as unavailable rather than inferring it from the message.

## Show the Problem card before asking how to continue

First explain which responses were kept, what
failed and what that means for the result and possible charges. Then recommend an action
supported by that evidence. A rejection without an identified correction supports fixing
the design, skipping with a reason or pausing; an unchanged retry needs an explanation of
what it might achieve. Uncertain delivery needs the possible repeat charge disclosed.

Adapt this example and its choices to the actual state:

```text
**Resolve <a failed row / n failed rows / the paused run>**

<n> rows have usable responses saved. <Failed keys and reasons>; <n> rows remain unsent.
<What delivery evidence says about possible charges>.
I recommend <action> because <the evidence and its effect on your result>.

Would you rather try to recover <key>, leave it blank, or pause?
- I can leave it without a usable response and record <reason> in the result.
- I can show which rows a retry would send and which may already have cost money.
  I'd wait for you to approve that preview before sending anything.
- We can pause here and keep the usable responses already saved.
```

Offer choices the state permits. Accepting, skipping, changing the design and abandoning a
batch are separate decisions. A live batch follows the batch route below; a design change
returns to intake; a retry reaches `send.md` for its Send card. The Problem card ends at the
user's recovery decision; sending any retry follows that preview's separate approval.

## Repeated failures stop the execution

An `execution_stop` result names a failure-limit trigger, the consecutive failure count and
the latest error, which can be any row's. Ten consecutive finished failures stop further rows; in-flight
rows finish and unstarted rows stay pending. Learn the cause before offering a resume. If the design caused
it, agree the correction and use a new recipe/run; repeating a frozen design repeats its cost.
A resume starts a fresh counter and needs its own preview and approval.

Eligible response retries have a bounded call budget, even when the provider may bill them.
`operational_error.retry_safety: bounded_retry` means retry policy, not evidence of zero charge.
Read the attempts and their dispatch/retry evidence before proposing further spend.

## Each job status has its own way forward

| Status | Meaning | Way forward |
|---|---|---|
| `pending` | not attempted, or an interrupted attempt that never reached the provider | preview `run resume PROJECT RUN --scope unfinished --dry-run` |
| `sending` | another command is waiting for its response | leave it; read status again later |
| `failed_request` | the request failed or produced no usable result; its delivery may be uncertain | inspect the attempts, then preview `run resume PROJECT RUN --scope unfinished --dry-run`; the preview shows possible charges and last failure reasons |
| `failed_validation` | a response came back but did not pass validation, or was cut short or refused | resume; for unstructured output, accept its text with `run accept PROJECT RUN JOB ATTEMPT --reason TEXT`; for structured output, resume, skip, or correct the recipe in a new run |
| `skipped` | resolved without output, with a reason | nothing, unless the user wants it back: `run accept` with a response it already has costs nothing; otherwise it is replayed |

`unfinished` selects pending and every failed row, including a historical failure marked
non-retryable. `pending` selects pending rows only. The approved preview covers all selected
rows, including failed rows being sent again; selection does not imply an automatic retry. `--job` narrows
the selection, repeated IDs count once, and `--limit` applies after de-duplication.

`possibly_billed_count` counts selected rows once each from their full attempt history. It includes
a row after a later unsent or declined try if an earlier try may have reached the provider.
`failure_reason_counts` describes each selected failed row's latest failure, with categories
`rejected`, `rate_limited`, `timed_out`, `invalid_answer` and `other`; pending rows are excluded.
A resume waits as long as the run's recipe says, so `timed_out` rows get no more time than before.
When the service needs longer, propose `run resume --timeout-seconds N`, which applies to that
resume alone, and raise the recipe's own `--timeout-seconds` for later runs.

`possibly_billed: false` for an ordinary 4xx decline, including 429, reflects the convention that
the provider declined the generation request; billing is unverified. Only affirmative evidence
that generation was unsent supports a no-generation-charge claim. A returned response or uncertain
delivery sets `possibly_billed: true`. An older converted status named `dispatch_unknown`
projects as `failed_request`; its attempt evidence still shows `stage: dispatch` and possible
billing where delivery is uncertain.

A row whose data is bad — an unreadable attachment, a missing field — fails that row only. A
problem with the run's configuration stops the run before any spend. If the remedy changes
the agreed design, return to intake's design agreement, then fix the recipe and start a new
run with a fresh preview and sending approval. A failure does not authorise a model or budget
change.

Repeating completed, accepted or skipped work needs the user's `--rerun-resolved`, after they
have seen the preview's `replay_counts`. This decision stays separate from ordinary failed-row
resume. Batch abandonment remains a separate attestation and uses `--abandon-batch`.
If a resume selects nothing, report its `empty_target_reason` instead of calling it a success.

## A batch belongs to the provider until it is collected

While a batch owns jobs, synchronous resume, accept, skip and export are blocked. Refresh
first with `run batch-collect PROJECT RUN`; it contacts the provider, collects paid work and
never submits. Then follow the state:

| Batch state | Way forward |
|---|---|
| `preparing`, `prepared` | preview `run resume PROJECT RUN --dry-run` to continue preparation and submission |
| `submitting`, `submission_unknown` | collect to reconcile the submission; zero matches prove nothing, so never resubmit on your own |
| `submitted`, `collecting` | collect again later, or wait: `run batch-collect PROJECT RUN --wait --timeout-minutes 30` |
| `submitted`, and collecting reports 404 | the provider does not find the batch. Have the user check the key and their provider console before anything else |
| `collection_failed` | collect again to recover the paid results; some may already be saved, so read the counts |
| `collected` | results are local; check `run status` and continue with recovery or hand-back |
| `submission_failed` | no batch was accepted, so nothing was generated, but its data was already uploaded; GenMaster asks for its deletion. Inspect the failure, then preview ordinary resume |
| `failed`, `cancelled`, `expired` | the provider ended the batch; the rows are local again. Inspect the recorded error, then preview a resume and show the user how it would run before asking. Its possible charges count the rows that got no response, because the provider received them and may have charged; have the user check their provider console |
| `abandoned` | the user gave up this batch's results; its rows continue as ordinary jobs |

Abandoning a batch gives up paid or possibly live work so it can be bought again. It is
offered only for an unmatched uncertain submission (after the user has checked their provider
console for a live batch with this run's name), for a batch the provider answers 404 for (after
the same check), or for a collection failure (after the user accepts losing the paid results). The user's attestation goes through a preview,
`run resume PROJECT RUN --abandon-batch --dry-run`, and its approved application with `--yes`.
Propose it only after collection has been tried.

`timeout` from a wait means the provider still owns the batch, not that it failed. `unresolved`
means waiting longer cannot help: read the note, then follow the table.

After a batch ends in any state other than `collected`, `run_state` keeps reporting that
batch state even when resumed rows later complete. Read the job counts and `next_action`
with it: a run showing `failed` or `abandoned` with every row completed and `next_action:
export` is ready to hand back.

## Lost output, interrupted processes and missing files

- **Output lost after applying** (a closed terminal, a timed-out tool call): repeat
  `run apply --id ID` without `--yes`. It reports what that plan created and never spends.
  A refusal for want of `--yes` means the preview was never applied and nothing was sent, so ask the
  user before you apply it.
- **A process killed mid-run:** a row whose response was saved is checked from it and needs no new
  request: it reads `completed`, `failed_validation` with the reason, or `failed_request` when the
  response holds no text. A row that was sent and has no
  saved response projects as `failed_request` with uncertain delivery evidence; an attempt with no
  dispatch remains `pending`. Check `run status`, inspect the attempt, then preview an `unfinished`
  resume.
- **An unused preview** can still be applied after approval; GenMaster rechecks it first. An
  applied one only recovers.
- **A missing run or plan:** GenMaster refuses to replace it. Inspect what survives, tell the
  user, and get a fresh approval before creating anything new.

## Wait out a lock, report a warning, start an old run afresh

- **A lock error** means another GenMaster command holds the run — often a background run you
  launched. Check `GENMASTER.md` and `run status`; wait, or stop it with `run stop PROJECT RUN`.
  Never delete lock files, and never reissue a spend command to get past one.
- **`evidence_warning` in status or inspection** means the last line of the run's event log
  is incomplete, usually from a crash mid-write. Reads leave it out; the next command that
  locks the run keeps a copy of the cut bytes and repairs the log. Tell the user; damage
  anywhere else in the log refuses work and needs their attention.
- **A run frozen under an older contract** refuses new requests. The fix is a new run from
  a current recipe, never an edit to the old run.

Done when every job is completed, accepted or skipped with a reason, or the user has chosen to
stop with a partial result — then hand back.
