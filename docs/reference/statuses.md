# Statuses and retries

This page defines the status of a job, the state of a run or a Gemini batch, what GenMaster
repeats by itself and which rows a resume selects. For what to do about a failure, see [Deal with
failed rows](../how-to/failures.md).

## Job statuses

A job is one row's work inside a run. `run status` counts the jobs by status. `run inspect`
lists the ones that need attention, and `run inspect --job <job>` shows one.

| Status | Meaning |
|---|---|
| `pending` | Not sent, or part of a Gemini batch whose responses are not saved yet. |
| `sending` | Another command has sent it and is waiting for the response. |
| `completed` | A response arrived and passed its checks. |
| `failed_request` | No usable response. The provider may still have done the work. |
| `failed_validation` | A response arrived but was cut off, refused or failed the schema. |
| `skipped` | A person left it out, with a reason. |

A resume sends nothing until you approve it, so "selected" below means that the preview lists the
row. [What a resume selects](#what-a-resume-selects) has the options that change the choice.

### `pending`

No response is saved and none has failed. Usually the row has not been sent. This includes a row
whose command was interrupted before the request left. Such a try cost nothing. The rows of a
[Gemini batch](#batch-states) also stay `pending` until its responses are saved, and Google may
charge for them. A resume selects a pending row with either scope, unless a batch holds it or it
already has a chosen response. To send it, see [Run the rest](../how-to/run.md).

### `sending`

A command that is still running has sent the row and is waiting for the response. The provider may
charge for it. Leave it until that command ends. Meanwhile `run status` shows the run as `running`.
If the command is killed before the response is saved, the row becomes `failed_request` and is possibly
billed.

### `completed`

A response arrived and passed its checks. It may have cost money. A resume does not select it
unless you add `--rerun-resolved`, and then you can pay again. To get the response out, see [Export
the responses](../how-to/export.md). The checks cover the shape of a response, and not whether it is
right.

### `failed_request`

There is no usable response: the request did not succeed, the response was empty, or the row could
not be prepared. It may or may not have cost money, as [Outcomes](#outcomes) shows for each cause.
A resume with the default scope selects it, unless it has a chosen response. `--scope pending`
leaves it out. Fix the cause, then send it again: see [Deal with failed
rows](../how-to/failures.md).

### `failed_validation`

A response arrived, but it was cut off, refused or did not fit your schema. It may have cost money.
A resume with the default scope selects it, unless it has a chosen response. `--scope pending`
leaves it out. Read the response with `run inspect --answers`. Then send the row
again, skip it, or correct the recipe and start a new run: see
[Deal with failed rows](../how-to/failures.md).

### `skipped`

A person left the row out with [`run skip`](../commands/run.md#genmaster-run-skip), and gave a
reason. The export keeps the row, without a response. Skipping sends nothing, though an earlier attempt at the row
may have cost money. A resume does not select it unless you add `--rerun-resolved`. To bring back
a response it already has, see [`run accept`](../commands/run.md#genmaster-run-accept).

## Run states

`run status` and `run list` show a state and a next action for each run.

| State | Meaning | Next action |
|---|---|---|
| `running` | Another command is sending rows of this run. | `wait` |
| `complete` | Every job is completed, skipped, or failed with a chosen response. | `export`, or none when every job is skipped |
| `incomplete` | Some jobs are pending, and every failed job has a chosen response. | `resume` |
| `needs_resolution` | At least one failed job has no chosen response. | `resolve` |

After you accept a failed response, the job keeps its failed status, and so does a completed job
whose rerun failed. Both have a chosen response, so neither keeps the run from being `complete`.

A sample run has a next action only while it is running. A run with every job skipped has none,
because there is nothing to send and an export would hold no response. The screen then names it under
`Not set`, and `next_action` is null.

### Next actions

| Next action | What to do |
|---|---|
| `wait` | Let the command that is sending finish. |
| `export` | [Export the responses](../how-to/export.md). |
| `resume` | Preview [`run resume`](../commands/run.md#genmaster-run-resume) to send the pending rows. |
| `resolve` | Deal with the failed rows that have no chosen response, with [`run resolve`](../commands/run.md#genmaster-run-resolve) or the commands it guides. |
| `batch-collect` | Run [`run batch-collect`](../commands/run.md#genmaster-run-batch-collect). |

## Batch states

A [Gemini batch](../how-to/batch.md) run shows its batch state as the run state until the results
are collected. A collected run shows the states under [Run states](#run-states), except that
pending jobs make it `needs_resolution`. Once a batch no longer holds the rows, the next action
follows the rows: `resolve` when a failed one has no chosen response, otherwise `resume` while some
are pending, and `export` when they all have responses.

While a batch is `preparing`, `prepared`, `submitting`, `submitted`, `submission_unknown`,
`collecting` or `collection_failed`, it holds the run's rows. You cannot accept, skip or
export them. A resume is refused too, except to continue a `preparing` or `prepared` batch or to
[give a batch up](../how-to/batch.md#abandon-a-batch).

| Batch state | Meaning | Next action |
|---|---|---|
| `preparing` | Rows and files are being made ready. Nothing is submitted. | `resume` |
| `prepared` | Ready, but not submitted. | `resume` |
| `submitting` | The batch is being created. Google may hold the work. | `batch-collect` |
| `submitted` | Google has the batch. | `batch-collect` |
| `submission_unknown` | No clear response to the submission. Google may hold the work. | `batch-collect` |
| `collecting` | The results are being saved. | `batch-collect` |
| `collection_failed` | The batch finished, but its responses could not all be saved. | `batch-collect` |
| `collected` | The responses are saved. The run then shows its run state. | follows the rows |
| `submission_failed` | No batch was accepted. | follows the rows |
| `failed` | The batch ended without results. | follows the rows |
| `cancelled` | The batch was cancelled, with no results. | follows the rows |
| `expired` | The batch expired, with no results. | follows the rows |
| `abandoned` | You [gave the batch up](../how-to/batch.md#abandon-a-batch). | follows the rows |

A run can keep a state such as `expired` after its rows have been sent separately, so read the job
counts and the next action too.

## Outcomes

This table shows a synchronous request with the default retry limit of three.

| What happened | Requests sent | Status | Possibly billed |
|---|---|---|---|
| Good response | 1 | `completed` | yes |
| 429, too many requests | up to 4 | `failed_request` | no |
| 503 with a usable `Retry-After` | up to 4 | `failed_request` | yes |
| 503 without it | 1 | `failed_request` | yes |
| 500, 502, 504, 408, 409, 425 | 1 | `failed_request` | yes |
| Other 4xx, such as 400 or 401 | 1 | `failed_request` | no |
| Could not connect | up to 4 attempts to connect | `failed_request` | no |
| No response within the recipe's `timeout_seconds`, 120 by default, or connection dropped | 1 | `failed_request` | yes |
| Empty response, or a tool call | 1 | `failed_request` | yes |
| Cut-off or refused response with text | 1 | `failed_validation` | yes |
| Response does not fit the schema | 1 | `failed_validation` | yes |
| Missing attached file or other fault in the row | 0 | `failed_request` | no |

**Possibly billed** (`possibly_billed`) means the provider may have charged. "No" for a 4xx response
follows the usual billing convention and does not prove the request was free. If any earlier try in
the attempt was uncertain, the attempt stays possibly billed. A row of a Gemini batch that failed, expired
or was cancelled has no attempt, and a resume preview counts it as possibly billed. `run inspect <project> <run> --job <job>`
shows it for each attempt, and [Files and run records](files.md#evidence-for-possibly_billed) says
what it is worked out from.

## Automatic retries

GenMaster repeats a request in three cases only:

- it could not connect, so nothing was sent;
- the provider replied 429;
- the provider replied 503 with a usable `Retry-After`.

| Rule | Value |
|---|---|
| Limit | `--retry-count`, default 3, so at most 4 requests. One budget for all three causes. |
| Delay | 1, 2, 4 seconds and so on, doubling up to 30. |
| `Retry-After` | If longer than the delay, GenMaster waits that long. There is no upper limit. |
| 429 | Every row waits before its next request, even after this row has no retries left. |
| Stop during a wait | A row waiting for its own retry becomes `failed_request`. A row not yet sent stays `pending`. |

A failed upload of a Gemini attachment is not repeated. Nor is a timeout or a validation failure.

## Attempts and retries

An **attempt** is one try at a job, numbered `attempt_001` and upwards. It is never overwritten.
Automatic retries stay inside one attempt. A resume that selects the job adds a new attempt. When
a new attempt succeeds it becomes the chosen response. When it fails, an earlier chosen response
stays chosen.

## What a resume selects

| Job | `--scope unfinished` (default) | `--scope pending` |
|---|---|---|
| `pending` | selected | selected |
| Failed, with no chosen response | selected | not selected |
| Failed, with a chosen response | not selected | not selected |
| `completed` or `skipped` | not selected | not selected |

A failed job has a chosen response when you accepted one, or when an earlier attempt succeeded.
Failures that are not retried automatically, such as a 400 response, are still selected.

**No scope selects failed rows only.** `unfinished` takes pending and failed rows together, and
`pending` takes no failed rows. To send failed rows alone while others are still pending, name each
one with `--job`. `run inspect` lists their job IDs.

```bash
genmaster run resume review screening --job 0003 --job 0005 --dry-run
```

| Option | Effect |
|---|---|
| `--job <job>` | Narrows the choice to these jobs. The scope still applies. Repeatable. |
| `--rerun-resolved` | Adds completed, accepted and skipped jobs, whatever the scope. |
| `--limit <n>` | Takes the first `<n>` of the selected jobs. |

A resume sends nothing until you approve it.

## The ten-failure stop

A run stops starting new rows after ten rows in a row finish without completing. Failures of any
kind count, and a completed row resets the count. Requests already sent finish, and the remaining
rows stay `pending`. The limit cannot be changed. A resume starts a new count.
