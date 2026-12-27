# Deal with failed rows

A run finished with failures, or its state is `needs_resolution`. At the end of this page every
failed row is settled: it has a response you chose, or you have left it out on purpose. A coding
agent can do the looking for you, but the decisions that cost money stay yours. See [Work with a
coding agent](agent.md).

A response that passed its checks and is wrong is not a failure. For that, see [If the responses are
wrong](try.md#if-the-responses-are-wrong).

The examples come from a run over twelve abstracts against a local stand-in that was scripted to
fail four of them.

## Find out what failed

`genmaster run list review` names your runs and shows their state. Rows counted as `pending` were
never sent, unless they are or were in a [Gemini batch](batch.md): those stay pending until its responses
are saved, also when it ended without any, and Google may charge for them. If many are pending, the run may have stopped after [ten
failures in a row](run.md#when-ten-rows-fail-in-a-row).

```console
$ genmaster run inspect review screening
❯ GenMaster.  ▶ Run inspection

  ⚠ 8 rows have a response and 4 failed.
[...]
▶ Jobs needing attention
  • 0003: failed_request · Provider request failed during chat completion. API format:
    openai-chat. Model: stub-model. Base URL: http://127.0.0.1:8830/v1. Job: 0003.
    Provider message: Error code: 429 - Rate limit reached
[...]
  • 0007: failed_validation · Structured output failed schema validation: 'probably' is
    not one of ['include', 'exclude', 'maybe'] (path: decision)
[...]
```

`failed_request` means there is no usable response. `failed_validation` means a response arrived but
was cut off, refused or did not fit your schema. To see each attempt of one row, with whether it
was possibly billed, add `--job`:

```bash
genmaster run inspect review screening --job 0005
```

Add `--answers` too to see the whole row and what came back for it, including a response that failed
its check:

```bash
genmaster run inspect review screening --answers --job 0007
```

The second command prints your row, and with `--output jsonl` so does the first. To show only some of your
columns, name each with `--source-column`. An error or a response can still quote the others.

## Choose what to do

| Cause | What to do |
|---|---|
| Rate limit, server error or dropped connection | Wait, then resume. |
| No response in time | Resume, and [wait longer](#give-slow-rows-more-time) if the service is slow. |
| Wrong key, or no credit left | Fix the account or the key, then resume. |
| Missing attached file | Put the file back at the same path, then resume. |
| Wrong model, settings, schema or prompt | Correct the recipe and start a new run. |
| The model will not give a usable response for this row | Skip it and handle it yourself. |

A run keeps its own copy of the recipe, so editing the recipe does not change what a resume
sends.

> [!IMPORTANT]
> A new run sends every row again, including rows that already have responses, and you can pay for
> them again. To send only the failed rows with a corrected recipe, make a project from a CSV that
> holds only those rows.

## Send the failed rows again

Preview first. It sends nothing.

```console
$ genmaster run resume review screening --dry-run
❯ GenMaster.  ▶ Resume preview

  4 rows would be sent to 127.0.0.1:8830. Nothing new has been sent.

▤ Data
  Rows             4 unfinished rows
                   jobs 0003, 0005, 0007, 0010
[...]
▶ Run
  Name             screen-production-20261223-180133
  Possibly billed  2 of 4 rows may already have cost money
  Failure reasons  Invalid response: 2, Rate limited: 1, Rejected: 1
  Billing note     A declined-by-convention response has unverified billing; it is not
                   proof the request was free.
  Run so far       ✓ completed 8   ✗ failed_request 2   ✗ failed_validation 2
[...]
```

The default scope, `unfinished`, selects pending rows and failed rows that have no chosen response.
There is no scope for failed rows alone. If rows are also pending and you want to resend only the
failed ones, name each of them with `--job`, using the job IDs that `run inspect` lists:

```bash
genmaster run resume review screening --job 0003 --job 0005 --job 0007 --job 0010 --dry-run
```

Then apply the ID the preview prints:

```bash
genmaster run apply --id ID --yes
```

> [!IMPORTANT]
> Applying a resume sends every selected row and you can pay for each one again. `Possibly
> billed` counts the rows that may already have cost money. A row declined with 429, too
> many requests, is not counted, but GenMaster cannot prove it was free.

A row is possibly billed when the model sent something back, or when GenMaster cannot tell whether
the provider did the work. Timeouts, dropped connections and server errors are of this kind. Some
failures are repeated automatically before they reach you. See [Statuses and
retries](../reference/statuses.md#automatic-retries).

## Give slow rows more time

A row that ran out of time shows `Request timed out.`, and the resume preview counts it as
`Timed out`. A resume waits as long as the run's recipe says, 120 seconds unless you changed it. To
wait longer, say how many seconds:

```bash
genmaster run resume review screening --timeout-seconds 1200 --dry-run
```

The wait applies to this resume alone, and the run keeps its recipe. The preview shows it on the
`Settings` line. For later runs, [set it in the recipe](provider.md#wait-longer-for-slow-responses).

## Leave a row out

In the example, the stand-in returned `probably` for row 0007 again. Skip it, and say why:

```bash
genmaster run skip review screening 0007 \
  --reason "Response outside the three choices; screen by hand"
```

A skip happens at once, with no confirmation, and needs a reason. In the export the row stays, with
the status `skipped` and no response, so you can find the rows you must handle by hand.

If the row already has a response you can accept, `run accept` brings it back and costs nothing. The
skip prints that command. Otherwise you have to send the row again with `--job 0007
--rerun-resolved`. GenMaster 0.2.0 cannot open such a run, so upgrade every copy of
GenMaster you use on it. Later versions open it.

## Choose a different response

Each send of a row is kept as an attempt, and one attempt is the chosen response. `run accept`
changes the choice and sends nothing:

```bash
genmaster run accept review screening 0004 attempt_001 --reason "First response matches"
```

The same command brings back a row you skipped. You can accept:

- an earlier completed attempt, after a later one replaced it;
- a cut-off or refused response that has text, if the recipe has no schema.

With a schema, a response that failed the check can never be accepted. A request that got no
response cannot be accepted either.

## Send a completed row again

Resume leaves completed, accepted and skipped rows alone. Add `--rerun-resolved` to include them:

```bash
genmaster run resume review screening --job 0004 --rerun-resolved --dry-run
```

> [!IMPORTANT]
> Without `--job`, `--rerun-resolved` selects every completed, accepted and skipped row, even
> with `--scope pending`. Read the `Rows` line before you apply.

A successful new attempt becomes the chosen response. If it fails, the earlier response stays chosen
and is still exported. `run status` and the export list such rows under `Earlier responses`.

## Work through them one at a time

```bash
genmaster run resolve review screening
```

This guided command needs a person at a terminal. It groups rows into pending, request failures,
validation failures and alternate selections, then offers to inspect, resume, accept, skip or
leave each one. It asks before it acts, and the default answer is no. Skipped rows are not listed.

Sample runs cannot be resumed or resolved. Preview a new one, as [Compare
recipes](compare.md#when-it-goes-wrong) explains. For a batch that Google still holds, see
[Use Gemini batch](batch.md).

An export asks first while a row that is not skipped has no chosen response. A script has to add
`--allow-partial`. See [Export the responses](export.md).

## When it goes wrong

- **The same rows fail again.** Read the error with `run inspect --job`. If the cause is in the
  recipe, a resume cannot help, so start a new run.
- **The computer lost power or the process was killed.** See [After a crash or a power
  cut](run.md#after-a-crash-or-a-power-cut).
- **A message you do not recognise.** Look it up in [Errors and fixes](../reference/errors.md).

Every option is under [`run inspect`](../commands/run.md#genmaster-run-inspect),
[`run resume`](../commands/run.md#genmaster-run-resume),
[`run accept`](../commands/run.md#genmaster-run-accept),
[`run skip`](../commands/run.md#genmaster-run-skip) and
[`run resolve`](../commands/run.md#genmaster-run-resolve).
