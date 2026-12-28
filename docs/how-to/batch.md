# Use Gemini batch

At the end you have a response for each row, collected later from Google's asynchronous batch
service. Choose it when your recipe uses the `gemini` format, you have already tried the recipe on
a few rows, and you do not need the responses now. Once Google has the batch, you can close the
terminal. GenMaster does not estimate cost, so check Google's pricing for batch and normal
requests yourself.

It replaces step 5, [Run the rest](run.md): you submit a new run as one batch and collect it, then
[export the responses](export.md) as usual.

The examples were recorded with a local stand-in. They show what GenMaster sends and
records, and were not checked against Google.

> [!IMPORTANT]
> A batch always sends every row of a new run. Rows you tried earlier, in a sample run or
> with `--limit`, are sent and paid for again.

## Submit

Preview. This sends nothing:

```bash
genmaster run start review --recipe v2 --batch --dry-run
```

The preview's `Rows` line says `all 12, from source.csv` and `as one Gemini batch`. If that is what
you want, apply the ID it prints. The command returns once the batch is submitted:

```console
$ genmaster run apply --id b687c36f7c5152fc --yes
[...]
  The rows are with Google as one batch, and no response is saved yet.

▶ Run
  Rows            ○ pending 12
  State           submitted
  Name            v2-production-20261223-164440
  Batch           submitted
  Batch name      genmaster:v2-production-20261223-164440:cfc0c908524b4085962c6b8bdcfe867f
  Provider state  JobState.JOB_STATE_PENDING
  Submitted jobs  12
  Uncertain       no
[...]
→ Collect the batch
    genmaster run batch-collect review v2-production-20261223-164440 --wait
```

`Batch name` is what Google's console calls the batch. The command exits 1 when Google refuses the batch,
or when it is not known whether it arrived. It still prints the result, so read `State`. A row that
GenMaster cannot prepare, for example because an attached file is missing, becomes `failed_request`
and is left out of the batch. If no row can be prepared, the command fails and no batch is made. The
run still exists, so find it with `run list` and inspect the failures.

## Collect

Ask Google once whether the batch has finished:

```bash
genmaster run batch-collect review v2-production-20261223-164440
```

Or keep asking until it has:

```bash
genmaster run batch-collect review v2-production-20261223-164440 --wait
```

Without `--wait`, GenMaster asks Google once, and saves the responses if the batch has
finished. With `--wait`, it asks every 30 seconds until the batch ends or something needs your
attention. It waits longer between attempts after a passing error. If the submission is
[unknown](#submission-unknown), it stops after ten checks that find no batch.

```console
$ genmaster run batch-collect review v2-production-20261223-164440 --wait
❯ GenMaster.  ▶ Batch collection

  Asking for the batch until it ends. Ctrl-C stops the asking, and the batch goes on.
  Batch poll: submitted (JobState.JOB_STATE_PENDING)
  Batch poll: collected (JobState.JOB_STATE_SUCCEEDED)

✓ All 12 rows have a response.
[...]
  Batch                 collected
  Batch name
    genmaster:v2-production-20261223-164440:cfc0c908524b4085962c6b8bdcfe867f
  Batch wait            collected
[...]
```

Add `--timeout-minutes 60` to stop waiting after an hour. Collecting never submits
anything, so you can run it as often as you like. `run status` reads only your own disk.

With `--wait`, exit status is 0 only when the responses were collected. Without it, exit status is
also 0 when the batch has not ended yet. It is 1 when Google could not be asked, when the results
could not be saved, and when the batch ended without results.

Once the state is `collected`, [export the responses](export.md). Some rows can still have failed,
for instance when a response was cut off or did not match the schema. [Deal with failed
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

Ctrl-C during submission says what it left behind, and exits with status 1:

```console
$ genmaster run apply --id c355c775311b0097 --yes
[...]
✗ Stopped while the batch was being submitted. It may exist at the provider, carry on
  running and be billed; GenMaster cannot cancel it. Its name there is
  genmaster:v2-production-20261223-164515:bf33263475e54337bbeecc3a926fc014.

→ Collect the batch
    genmaster run batch-collect review v2-production-20261223-164515 --wait
```

Ctrl-C during `--wait` prints nothing and exits with status 130. Closing the terminal
ends the process with no message. In all cases, `run status` shows the state you are in.

## Read the state

`run status` and `run batch-collect` show the state beside `Batch`. While it is `preparing`,
`prepared`, `submitting`, `submitted`, `submission_unknown`, `collecting` or
`collection_failed`, the batch holds the run's rows. You cannot accept, skip or export them, and
`--allow-partial` does not change that. A resume is refused too, except to continue a `preparing` or
`prepared` batch or to [give a batch up](#abandon-a-batch). See [Statuses and
retries](../reference/statuses.md#batch-states) for every state.

## When it goes wrong

Find the state that `batch-collect` or `run status` shows:

- [`submission_failed`](#submission-failed): no batch was accepted.
- [`submission_unknown`](#submission-unknown): the batch may or may not exist.
- [`collection_failed`](#collection-failed): the result file was rejected.
- [`failed`, `cancelled` or `expired`](#failed-cancelled-or-expired): the batch ended without
  results.
- [A `404` beside `Batch note`](#the-provider-no-longer-finds-the-batch): Google no longer finds it.

### Submission failed

`submission_failed` means no batch was accepted. Read `Last error` and fix the cause. Then
preview a resume:

```bash
genmaster run resume <project> <run> --dry-run
```

```bash
genmaster run apply --id <plan-id> --yes
```

Google generated nothing for them, so they count as not sent. The data was already uploaded by then, and
GenMaster asks Google to delete it. Applying the preview sends the rows as separate requests, as a normal
run does, and the preview says so.
There is no way to submit a second batch in the same run.

### Submission unknown

`submission_unknown` means the request to create the batch got no clear response. The batch
may or may not exist. GenMaster never submits it again on its own. Run `batch-collect`. It
looks for the batch by its name, and if it finds exactly one, the state returns to
`submitted`.

If it finds none, that does not prove none exists. Look in Google's console for the name before
you do anything else. `run status` and `batch-collect` print it beside `Batch name`.

If there is no such batch, you may [abandon it](#abandon-a-batch). If GenMaster finds more
than one batch with that name, it cannot choose and abandoning is refused.

### Collection failed

`collection_failed` means the batch finished, but GenMaster could not save all its responses. Usually
it rejected the result file as a whole and saved none. If it stopped partway, for example because the
disk was full, the rows it saved keep the status they got. Run `batch-collect` again. It saves the rest
from the file it already has, and downloads the file again only if that fails. `Batch note` gives the reason:

```console
$ genmaster run batch-collect review v2-production-20261223-164513
❯ GenMaster.  ▶ Batch collection

⚠ The batch's result file could not be used.
[...]
  Batch                 collection_failed
  Batch name
    genmaster:v2-production-20261223-164513:918492eebec341f4b24b8a647ee0838b
  Batch note            Batch result line 3 is blank.
[...]
```

The downloaded file is kept as `batch/batch_results.jsonl` in the run folder, unless it was
not valid UTF-8 text. If collecting keeps failing, you can abandon the batch and pay again.

### Failed, cancelled or expired

The batch has ended and no results are downloaded. The rows stay `pending`, but Google received them and
may have charged for them. `run inspect --answers` says so, and a resume preview counts them as `Possibly
billed`. Check the bill in Google's console. Then preview a resume, as under [Submission
failed](#submission-failed), to send them as separate requests.

GenMaster uploads the batch input and any attached files to the Gemini Files API. It asks Google to
delete them at once when the batch is refused, and otherwise when `run batch-collect` finds that the
batch has ended. So run it once for a batch that failed or expired too. Google deletes whatever is left
after [48 hours](../data-and-cost.md#what-leaves-your-computer). GenMaster does not delete Google's
result file.

### The provider no longer finds the batch

`batch-collect` shows a `404` beside `Batch note`, the state stays `submitted`, and `--wait` ends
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
remove`](../commands/project.md#genmaster-project-reset). In these three cases they are allowed,
and cost nothing.

```bash
genmaster run resume <project> <run> --abandon-batch --dry-run
```

```bash
genmaster run apply --id <plan-id> --yes
```

The preview shows the batch's name and the statement you are agreeing to. Applying it always needs
`--yes`.

> [!WARNING]
> Abandoning does not cancel anything at Google. If the batch exists, or its results were
> already billed, you pay for the same rows twice.

## What batch refuses

GenMaster refuses these before it creates a run:

- the `openai-responses` and `openai-chat` formats;
- `--limit`, also with `run one-shot`;
- a recipe with `media_resolution`, with extra settings (`generation.extra_body`) or with
  an [extra settings column](per-row.md);
- a [recipe column](per-row.md) that picks more than one recipe, or names one that does not exist.

Attachments and structured output work. A [sample run](compare.md) cannot use batch.

The exact options are under [`run start`](../commands/run.md#genmaster-run-start),
[`run batch-collect`](../commands/run.md#genmaster-run-batch-collect) and
[`run resume`](../commands/run.md#genmaster-run-resume).
