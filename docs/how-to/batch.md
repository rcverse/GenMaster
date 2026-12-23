# Use Gemini batch

A Gemini batch hands every row of a run to Google's asynchronous batch service in one
submission. You collect the answers later. Choose it when your recipe uses the `gemini`
format, you have already tried the recipe on a few rows, and you do not need the answers
now. Once Google has the batch, you can close the terminal. GenMaster does not estimate
cost, so check Google's pricing for batch and normal requests yourself.

The examples were recorded with a local stand-in. They show what GenMaster sends and
records, and were not checked against Google.

> [!IMPORTANT]
> A batch always sends every row of a new run. Rows you tried earlier, in a sample run or
> with `--limit`, are sent and paid for again.

## Submit

Preview, then apply the ID the preview prints:

```bash
genmaster run start review --recipe v2 --batch --dry-run
genmaster run apply --id 414487850d1cad09 --yes
```

The preview says `Sending 12 of 12 rows from source.csv` and `as one Gemini batch`. Its
`Settings` line shows concurrency and retries, which a batch does not use. The command
returns once the batch is submitted:

```console
$ genmaster run apply --id 414487850d1cad09 --yes
[...]
▶ Batch
  State           submitted
  Provider state  JobState.JOB_STATE_PENDING
  Submitted jobs  12
  Uncertain       no
  Last error      –

→ Next steps
  Collect the batch
    genmaster run batch-collect review v2-production-20261223-142552 --wait
```

Exit status is 0 even when the submission failed, so read `State`. A row that GenMaster
cannot prepare, for example because an attached file is missing, becomes `failed_request`
and is left out of the batch. If no row can be prepared, the command fails and no batch is made.
The run still exists, so find it with `run list` and inspect the failures.

## Collect

```bash
genmaster run batch-collect review v2-production-20261223-142552
genmaster run batch-collect review v2-production-20261223-142552 --wait
```

Without `--wait`, GenMaster asks Google once, and saves the answers if the batch has
finished. With `--wait`, it asks every 30 seconds until the batch ends or something needs your
attention. It waits longer between attempts after a passing error. If the submission is
[unknown](#submission-unknown) and no batch has been found, `--wait` keeps asking for ever, so leave it
out or add `--timeout-minutes`.

```console
$ genmaster run batch-collect review v2-production-20261223-142552 --wait
Batch poll: submitted (JobState.JOB_STATE_RUNNING)
Batch poll: collected (JobState.JOB_STATE_SUCCEEDED)
[...]
▶ Batch wait
  Outcome  collected
  Note     –
```

Add `--timeout-minutes 60` to stop waiting after an hour. Collecting never submits
anything, so you can run it as often as you like. The screen says that status does not poll
the provider, but `batch-collect` does ask Google. `run status` reads only your own disk.

Exit status is 0 even when nothing was collected, for example after a timeout, a failed collection, a
missing key or an error from Google. A script must read `batch_state` and `wait_result.outcome`.

Once the state is `collected`, [export the answers](export.md). Some rows can still have failed,
for instance when an answer was cut off or did not match the schema. [Deal with failed
rows](failures.md) covers them. Resuming them sends separate requests, not another batch.

## Closing the terminal or pressing Ctrl-C

None of these cancels a batch. GenMaster cannot cancel one at Google at all, and `run stop`
does not either. A batch that Google has accepted carries on and may be billed. To cancel
it, use Google's console.

| When you interrupt | State left behind | What to do |
| --- | --- | --- |
| While rows or files are uploading | `preparing` or `prepared` | No batch exists yet. Preview `run resume` and apply it to continue the submission. |
| While the batch is being created | `submitting` | The batch may exist. Run `batch-collect`. |
| After `submitted`, including during `--wait` | `submitted` | Run `batch-collect` whenever you like. |

Ctrl-C during submission prints `Run cancelled by user.` without saying that a batch may be
live. Ctrl-C during `--wait` prints nothing and exits with status 130. Closing the terminal
ends the process with no message. In all cases, `run status` shows the state you are in.

## Read the state

`run status` and `run batch-collect` show the state under `Batch`. While it is `preparing`,
`prepared`, `submitting`, `submitted`, `submission_unknown`, `collecting` or
`collection_failed`, the batch holds the run's rows. GenMaster then refuses to resume,
accept, skip or export them, and `--allow-partial` does not change that. See
[Statuses and retries](../reference/statuses.md) for every state.

## Recover from a bad ending

### Submission failed

`submission_failed` means no batch was accepted. Read `Last error` and fix the cause. Then
preview a resume. The next steps on screen mention failed rows even though none may have
failed.

```bash
genmaster run resume review RUN --dry-run
genmaster run apply --id ID --yes
```

This sends the rows as separate requests, as a normal run does. The preview does not say so. There
is no way to submit a second batch in the same run.

### Submission unknown

`submission_unknown` means the request to create the batch got no clear reply. The batch
may or may not exist. GenMaster never submits it again on its own. Run `batch-collect`. It
looks for the batch by its name, and if it finds exactly one, the state returns to
`submitted`.

If it finds none, that does not prove none exists. Look in Google's console for the name
before you do anything else. Human output does not print the name, so ask for it like this:

```bash
genmaster --output jsonl run status review RUN |
  jq -r .data.reconciliation.manifest.display_name
```

If there is no such batch, you may [abandon it](#abandon-a-batch). If GenMaster finds more
than one batch with that name, it cannot choose and abandoning is refused.

### Collection failed

`collection_failed` means the batch finished, but GenMaster rejected the result file as a
whole and saved no answers. Run `batch-collect` again, which downloads the file again. The
reason appears only with `--wait` or `--output jsonl`:

```console
$ genmaster run batch-collect review v2-production-20261223-142640 --wait
[...]
▶ Batch wait
  Outcome  terminal_failure
  Note     Batch result line 3 is blank.
```

The downloaded file is kept as `batch/batch_results.jsonl` in the run folder, unless it was
not valid text. If collecting keeps failing, you can abandon the batch and pay again.

### Failed, cancelled or expired

The batch has ended and no results are downloaded. The rows stay `pending`. Preview a
resume, as under [Submission failed](#submission-failed), to send them as separate requests. The
preview may say `Possibly billed 0` of your rows. That reflects GenMaster's records, not
Google's bill, so check the console.

GenMaster uploads the batch input and any attached files to the Gemini Files API. Google
states that uploaded files expire after 48 hours. GenMaster tries to delete the uploads
when the batch ends. It does not delete Google's result file.

### The provider no longer finds the batch

`batch-collect` shows a `404` under `Note`, the state stays `submitted`, and `--wait` ends
with `permanent_failure`. Check that you are using the key that submitted the batch, and
look for it in Google's console. If it is there, collect again with the right key. If it is gone,
you may [abandon it](#abandon-a-batch).

## Abandon a batch

Abandoning gives up on the batch and sends the unfinished rows again, as separate requests, in the
same command. It is allowed in three cases: `collection_failed`, `submission_unknown` after
`batch-collect` has found no matching batch, and `submitted` when the latest `batch-collect` got a
`404` for it. GenMaster asks the provider again before it sends anything, and refuses if the batch
is there after all.

To delete the project instead, use [`project reset` or `project
remove`](../commands/project.md#genmaster-project-reset). In these three cases they are allowed, and
cost nothing.

```bash
genmaster run resume review RUN --abandon-batch --dry-run
genmaster run apply --id ID --yes
```

The preview shows the statement you are agreeing to. Applying it always needs `--yes`.

> [!WARNING]
> Abandoning does not cancel anything at Google. If the batch exists, or its results were
> already billed, you pay for the same rows twice.

## What batch refuses

GenMaster refuses these before it creates a run:

- the `openai-responses` and `openai-chat` formats;
- `--limit`, also with `run one-shot`;
- a recipe with `media_resolution`, with provider extras (`generation.extra_body`) or with
  a [per-row options column](per-row.md);
- a [recipe column](per-row.md) that picks more than one recipe.

Attachments and structured answers work. A [sample run](compare.md) cannot use batch.
