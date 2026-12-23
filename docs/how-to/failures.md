# Deal with failed rows

A run finished with failures, or its state is `needs_resolution`. This page shows how to find the
cause and then send the row again, choose an answer or leave the row out. A coding agent can do
the looking for you, but the decisions that cost money stay yours. See [Work with a coding
agent](agent.md).

The examples come from a run over twelve abstracts against a local stand-in that was scripted to
fail four of them.

## Find out what failed

`genmaster run list review` names your runs and shows their state. Rows counted as `pending` were
never sent. If many are pending, the run may have stopped after [ten failures in a
row](run.md#when-ten-rows-fail-in-a-row).

```console
$ genmaster run inspect review screening
[...]
# Jobs
  completed          8
  failed_request     2
  failed_validation  2
[...]
⚠ Jobs needing attention
  • 0003: failed_request · Provider request failed during response creation. API format:
openai-responses. Model: stub-model. Base URL: http://127.0.0.1:8830/v1. Job: 0003. Provider
message: Error code: 429 - Rate limit reached
[...]
  • 0007: failed_validation · Structured output failed schema validation: 'probably' is not
one of ['include', 'exclude', 'maybe'] (path: decision)
```

`failed_request` means there is no usable answer. `failed_validation` means an answer arrived but
was cut off, refused or did not fit your schema. To see each attempt of one row, with whether it
was possibly billed, add `--job`:

```bash
genmaster run inspect review screening --job 0005
```

`inspect` does not print the answer itself. It is in the run's `events.jsonl`, in the
`response_received` record. With `jq` installed:

```console
$ jq -r 'select(.event=="response_received" and .job_id=="0007"
      and .attempt_id=="attempt_001") | .data.raw_response' \
    genmaster/projects/review/runs/screen-production-20261223-142512/events.jsonl
{"decision": "probably", "reason": "Cognition not measured."}
```

A request that got no answer has no such record.

## Choose what to do

| Cause | What to do |
|---|---|
| Rate limit, server error, timeout or dropped connection | Wait, then resume. |
| Wrong key, or no credit left | Fix the account or the key, then resume. |
| Missing attached file | Put the file back at the same path, then resume. |
| Wrong model, settings, schema or instructions | Correct the recipe and start a new run. |
| The model will not give a usable answer for this row | Skip it and handle it yourself. |

A run keeps its own copy of the recipe, so editing the recipe does not change what a resume
sends.

> [!IMPORTANT]
> A new run sends every row again, including rows that already have answers, and you can pay for
> them again. To send only the failed rows with a corrected recipe, make a project from a CSV that
> holds only those rows.

## Send the failed rows again

Preview first. It sends nothing.

```console
$ genmaster run resume review screening --dry-run
◆ GenMaster · Resume Preview

▶ Resume
  Sending          4 unfinished rows of screen-production-20261223-142512
                   jobs 0003, 0005, 0007, 0010
  Possibly billed  3 of 4 rows may already have cost money
  Failure reasons  Invalid answer: 2, Other: 1, Rate limited: 1
  Billing note     A declined-by-convention response has unverified billing; it is not proof
                   the request was free.
  Run so far       completed 8 · failed_request 2 · failed_validation 2
[...]
```

The default scope, `unfinished`, selects pending rows and failed rows that have no chosen answer.
To send only some of them, add `--job 0003 --job 0005`. Then apply the ID the preview prints:

```bash
genmaster run apply --id ID --yes
```

> [!IMPORTANT]
> Applying a resume sends every selected row and you can pay for each one again. `Possibly
> billed` counts the rows that may already have cost money. A row declined with 429 is not
> counted, but GenMaster cannot prove it was free.

A row is possibly billed when an answer came back, or when GenMaster cannot tell whether the
provider did the work. Timeouts, dropped connections and server errors are of this kind. Some
failures are repeated automatically before they reach you. See [Statuses and
retries](../reference/statuses.md#automatic-retries).

## Leave a row out

In the example, the stand-in answered `probably` for row 0007 again. Skip it, and say why:

```bash
genmaster run skip review screening 0007 \
  --reason "Answer outside the three choices; screen by hand"
```

A skip happens at once, with no confirmation, and needs a reason. A skipped row is left out of the
export, so note which rows you must handle by hand. To bring it back, you have to send it again
with `--job 0007 --rerun-resolved`.

## Choose a different answer

Each send of a row is kept as an attempt, and one attempt is the chosen answer. `run accept`
changes the choice and sends nothing:

```bash
genmaster run accept review screening 0004 attempt_001 --reason "First answer matches"
```

You can accept:

- an earlier completed attempt, after a later one replaced it;
- a cut-off or refused answer that has text, if the recipe has no schema.

With a schema, an answer that failed the check can never be accepted. A request that got no
answer cannot be accepted either.

## Send a completed row again

Resume leaves completed, accepted and skipped rows alone. Add `--rerun-resolved` to include them:

```bash
genmaster run resume review screening --job 0004 --rerun-resolved --dry-run
```

> [!IMPORTANT]
> Without `--job`, `--rerun-resolved` selects every completed, accepted and skipped row, even
> with `--scope pending`. Read the `Sending` line before you apply.

A successful new attempt becomes the chosen answer. If it fails, the earlier answer stays chosen
and is still exported. `run status` and the export list such rows under `Earlier answers`.

## Work through them one at a time

```bash
genmaster run resolve review screening
```

This guided command needs a person at a terminal. It groups rows into pending, request failures,
validation failures and alternate selections, then offers to inspect, resume, accept, skip or
leave each one. It asks before it acts, and the default answer is no. Skipped rows are not listed.

Sample runs cannot be resumed or resolved. Preview a new one, as [Compare recipes on a
sample](compare.md#if-something-goes-wrong) explains. For a batch that Google still holds, see
[Use Gemini batch](batch.md).

An export is refused while a row that is not skipped has no chosen answer. To export what you
have, add `--allow-partial`. See [Export and join answers](export.md).
