# Statuses and retries

This page defines the status of a job, the state of a run, what GenMaster repeats by itself and
which rows a resume selects. For what to do about a failure, see [Deal with failed
rows](../how-to/failures.md).

## Job statuses

A job is one row's work inside a run.

| Status | Meaning |
|---|---|
| `sending` | Another command has sent it and is waiting for the answer. |
| `pending` | Not sent. Includes a job interrupted before its request left. |
| `completed` | An answer arrived and passed its checks. |
| `failed_request` | No usable answer. The provider may still have done the work. |
| `failed_validation` | An answer arrived but was cut off, refused or failed the schema. |
| `skipped` | A person left it out, with a reason. |

If the command that sent a `sending` job is killed, the job becomes `failed_request`.

## Run states

`run status` and `run list` show a state and a next action.

| State | Meaning | Next action |
|---|---|---|
| `running` | Another command is sending rows of this run. | `wait` |
| `complete` | Every job is completed, skipped, or failed with a usable chosen answer. | `export` |
| `incomplete` | No failures, but some jobs are pending. | `resume` |
| `needs_resolution` | At least one failed job has no usable answer. | `resolve` |

`resolve` refers to [`run resolve`](../commands/run.md#genmaster-run-resolve) or the commands it
guides. After you accept a failed answer, the job keeps its failed status, and so does a completed
job whose rerun failed. Both have a chosen answer, so neither keeps the run from being `complete`.

A sample run has a next action only while it is running.

### Batch runs

A [Gemini batch](../how-to/batch.md) run shows its batch state as the run state until the results
are collected. A collected run shows the states above, except that pending jobs make it
`needs_resolution`.

| Batch state | Meaning | Next action |
|---|---|---|
| `preparing`, `prepared` | Not yet submitted. | `resume` |
| `submitting`, `submitted`, `submission_unknown` | Google may hold the work. | `batch-collect` |
| `collecting`, `collection_failed` | Results are not yet saved. | `batch-collect` |
| `submission_failed`, `failed`, `cancelled`, `expired`, `abandoned` | The batch is over. | `resolve` or `export` |

## Outcomes

This table shows a synchronous request with the default retry limit of three.

| What happened | Requests sent | Status | Possibly billed |
|---|---|---|---|
| Good answer | 1 | `completed` | yes |
| 429, too many requests | up to 4 | `failed_request` | no |
| 503 with a usable `Retry-After` | up to 4 | `failed_request` | yes |
| 503 without it | 1 | `failed_request` | yes |
| 500, 502, 504, 408, 409, 425 | 1 | `failed_request` | yes |
| Other 4xx, such as 400 or 401 | 1 | `failed_request` | no |
| Could not connect | up to 4 attempts to connect | `failed_request` | no |
| No reply within 120 seconds, or connection dropped | 1 | `failed_request` | yes |
| Empty answer, or a tool call | 1 | `failed_request` | yes |
| Cut-off or refused answer with text | 1 | `failed_validation` | yes |
| Answer does not fit the schema | 1 | `failed_validation` | yes |
| Missing attached file or other fault in the row | 0 | `failed_request` | no |

"Possibly billed" means the provider may have charged. "No" for a 4xx reply follows the usual
billing convention and does not prove the request was free. If any earlier try in the attempt
was uncertain, the attempt stays possibly billed.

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
a new attempt succeeds it becomes the chosen answer. When it fails, an earlier chosen answer
stays chosen.

## What a resume selects

| Job | `--scope unfinished` (default) | `--scope pending` |
|---|---|---|
| `pending` | selected | selected |
| Failed, with no chosen answer | selected | not selected |
| Failed, with a chosen answer | not selected | not selected |
| `completed` or `skipped` | not selected | not selected |

A failed job has a chosen answer when you accepted one, or when an earlier attempt succeeded.
Failures that are not retried automatically, such as a 400 reply, are still selected.

| Option | Effect |
|---|---|
| `--job ID` | Narrows the choice to these jobs. The scope still applies. Repeatable. |
| `--rerun-resolved` | Adds completed, accepted and skipped jobs, whatever the scope. |
| `--limit N` | Takes the first N of the selected jobs. |

A resume sends nothing until you approve it.

## The ten-failure stop

A run stops starting new rows after ten rows in a row finish without completing. Failures of any
kind count, and a completed row resets the count. Requests already sent finish, and the remaining
rows stay `pending`. The limit cannot be changed. A resume starts a new count.
