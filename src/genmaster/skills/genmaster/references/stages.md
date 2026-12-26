# Pilot and full run: preview, approval, apply, monitor

This is 🧪 Pilot and 🚀 Full run. Read it when a stage's rows, recipe and key are ready. All
commands below take the global options `--workspace PATH --output jsonl --no-input` before the
command; they are left out here for reading.

## 🧪 Pilot the first rows of the stage's own run

Agree task-specific acceptance criteria before sending: what a usable response must contain,
which semantic mistakes matter, and how the user will judge ambiguous or missing information.
Use those criteria to assess the pilot rather than declaring success from completed requests.

A pilot shows whether the prompt reads the user's data the way they mean. Run it as the first
rows of the stage's own run, so its results can be inspected, recovered and exported, and so
the full run continues the same run without sending completed pilot rows again:

```bash
genmaster run start PROJECT --recipe RECIPE --limit 20 --dry-run
genmaster run apply --id ID --yes
```

Between the two commands, show the preview as the Send card and get approval (below).

When starting directly from the user's file, `run one-shot` also supports a limited pilot. Discover its
recipe and extra settings inputs through installed help. Apply its saved preview after approval, then
use the returned project and run identities for inspection, export and pending-row continuation.

`--limit` takes the first rows in the source's order. If the CSV is sorted (by date,
participant, journal), ask the user whether those rows are representative; reordering the
table is their preparation. Twenty rows is a starting point; a code set with rare categories
needs enough rows that each appears.

When attachments matter, choose pilot rows whose correct responses depend on the attached files,
and where it suits the task include a field that quotes the file. Check those responses against the
source. If several rows fail with the same validation error, treat it as a mismatch between the
design and the provider, not bad luck: change the design rather than re-sending.

If the user wants to check the provider before any real data leaves, first send one made-up file
of each attached type, containing a short code the prompt doesn't mention, and check that the
response repeats it. This check still needs its own saved preview and approval.

Show actual outputs next to their inputs, with the commands `SKILL.md` gives for the user's reading
permission. `run inspect PROJECT RUN --answers` gives every row that was sent with its response, and
`unsent_rows` counts the others; `--job JOB` gives one row, and `--source-column COLUMN` only the columns
you name. When the user will review a local file instead, export the pilot's results:
`run export PROJECT RUN --format csv --allow-partial --answered-only`. The unfinished run needs their choice
to receive that partial export. Reading generated outputs is part of consent to look; a
names-only or counts-only route gives the file to the user to inspect themselves.
Show the pilot rows that failed too, with their counts from `run status` and, for a row you may read,
with the user's yes to errors, what `run inspect PROJECT RUN --job JOB` says, which takes `--source-column`
as well: a failure in the pilot often points at the prompt or schema. For structured output, read the extraction attempts to distinguish malformed or
ambiguous JSON from an object that failed schema validation. Read the provider evidence too:
`run status` totals reported token counters with their coverage, and `run inspect --job` shows
the served model, reported settings and any exact mismatch with the sent request. Treat a
mismatch or implausibly small input count as a design question for the user, not as an automatic
failure or proof that a file was ignored. If the user changes the prompt, schema or model, the
pilot run stays as it is: update the recipe and pilot again in a new run. When rows have been excluded,
the new run needs a prepared copy first (`intake.md`, Leave out a row the user excludes).

Flagged rows from intake that fall within the pilot get the same side-by-side view: show each
one's response next to its input, and ask the user whether the response followed the embedded
text instead of the agreed prompt.

### Diagnose the observed result before changing the design

Separate local validation failures from completed responses that fail the agreed semantic
criteria. Read the relevant evidence under the user's reading consent. Missing context
calls for revisiting the row contract; incorrect category choices call for checking criteria,
examples and prompt wording; invalid structure calls for checking the response contract and
provider eligibility. For truncation, explain the observed limit and ask how the user wants
to proceed. Budget overrides remain opt-in; do not increase one automatically.

Recommend a change only where it addresses the observed problem. Keep settings that the
evidence does not implicate. Generation adjustments need a task-specific reason and checked
support; model changes remain the user's choice. Explain what the next pilot would test,
show revised files for agreement, update the recipe and create a new run with a fresh preview
and sending approval. An existing run keeps its frozen design. A corrected design is a
proposal until its outputs are checked; a syntactically valid response can still be wrong.

To compare two or more prompt or user-chosen model variants on the same random rows, use a sample set
instead: one recipe per variant (`recipe duplicate`, then `recipe update`),
`sample-set create PROJECT pilot --rows 20 --seed 1`, and one
`sample run PROJECT --sample-set pilot --recipe RECIPE_A --recipe RECIPE_B --dry-run`. Its
result names a comparison workbook with every variant's responses. A sample run with a single
recipe produces no workbook; read its responses with `run inspect PROJECT RUN --answers`. Use
samples only to compare: `run status` and `run inspect` read
a sample run and `run stop` stops one that is sending, but no other `run` command acts on it, and its `next_action` is null once it
finishes. To retry a sample's failed rows, preview a new sample, which sends every row again
and needs the user's approval.

## Show the Results card after the pilot

Relate the responses to the agreed criteria and recommend
whether to continue or revise. When the response contract has a closed set of allowed values,
count any responses outside the set before showing the card. With names-only or counts-only
reading consent, give the
user the local export to inspect themselves; ask before reading more. For example:

```text
**Check the responses**

The pilot returned <n> usable responses out of <n> rows; <n> failed, for <reason>.

| Row | Input | Response |
|---|---|---|
| <source key> | <permitted source text or attachment excerpt> | <actual response or failure> |

<What meets the agreed criteria, and any observed problem>.
I recommend <continuing / a specific revision> because <what these results show>.
This pilot checks these examples; it does not establish accuracy across the table.

Do these responses look right to you, or would you change something before we continue?
If you're happy with them, I'll prepare a preview for the remaining rows for you to review.
```

Ask for this decision when there is a usable pilot to judge. Unresolved failures follow
`recovery.md`. Accepting the pilot agrees that the recipe is ready. Sending the remaining
rows still needs its own Send card and approval.

Done when the user has read the pilot's outputs and said the recipe is ready for the full run.

## 🚀 Continue the same run for the rest of the stage

Completed pilot rows are never selected again. A failed row may already have cost money, so
read `run status`, and the failed attempts whose errors you may read, before showing a resume preview. The preview
reports the selected rows' possible charges and last failure reasons; the user's approval
chooses whether to send them again:

```bash
genmaster run resume PROJECT RUN --scope pending --dry-run
genmaster run resume PROJECT RUN --scope unfinished --dry-run
```

- `pending` selects rows whose status is `pending`, including attempts interrupted before the
  generation request was sent.
- `unfinished` adds every `failed_request` and `failed_validation` row, including historical
  failures marked non-retryable. Selecting a failure does not imply an automatic retry.
- The resume approval covers all selected failed rows, including rows whose delivery may be
  uncertain. Show its `possibly_billed_count` and `failure_reason_counts` in the Send card.

With no failed pilot rows, the two scopes select the same rows.

For the supported batch route, the full run is instead a new run, `run start PROJECT --recipe RECIPE
--batch --dry-run`, and the pilot's rows are sent and paid for again inside it; say so. A batch
always carries every row: `--batch` refuses `--limit`, and a row skipped in the pilot goes too, so an
excluded row needs the prepared copy first. A new run's `run_name` in a preview is
provisional; no run exists until it is applied.

Show the preview as the Send card, get approval, apply and monitor, as below.

## Get approval for each preview

Read `send.md`, show the preview as the Send card and ask whether to send it. The approval
covers the requests and sending those columns to that endpoint, together, for this preview
only. Record the approval and the `plan_id` in `GENMASTER.md`'s Decisions and outcomes,
then update Current for the approved action.

## Apply, in the background when it is long

```bash
genmaster run apply --id ID --yes
```

Your tool calls may have a time limit that a large run outlasts. For anything beyond a few
minutes, launch through the host's background facility, or with `nohup` and a log file, and
record the launch line and log path in `GENMASTER.md`'s Files and runs:

```bash
nohup genmaster --workspace PATH --output jsonl --no-input run apply --id ID --yes > stage1-apply.jsonl 2>&1 &
```

Take the run's name from the execution result (or `run list PROJECT`), not from the preview.
Estimate duration from the pilot's elapsed time scaled to the row count, and say it is rough.

## Monitor without touching the provider

`run status PROJECT RUN` reads local state: run state, counts by job status, next action. It can also
quote why a batch was refused, so `SKILL.md`'s table for errors covers it, and every send.
While the run is executing it shows `run_state: running` and `next_action: wait`, and a row
waiting for its response counts as `sending`. If the process that sent it dies, the row reads as
`failed_request` with `possibly_billed: true`.
`run inspect PROJECT RUN --job JOB` shows the attempt's dispatch evidence, for a row whose response and
error you may read. To stop a synchronous
run, `run stop PROJECT RUN` drains in-flight requests and waits for the run to release its lock;
finished rows are kept.

Automatic retries share the recipe's budget across eligible causes and stay in one attempt.
Their waits report a reason and can exceed a minute when the provider supplies a minimum delay;
manual stop prevents further retry calls. A provider response can still be billed. A failure-limit
result stops starting rows after ten consecutive failures; read its count, and its latest error when you
may read every row's errors, and follow `recovery.md` before buying more work.

A batch run is owned by the provider after submission. Collect it with
`run batch-collect PROJECT RUN --wait --timeout-minutes 30`, choosing a wait suited to the run.
A `timeout` outcome means the batch is still the provider's, not that it failed; collect again
later.

Done when the run is complete — go to `handback.md` — or it needs a decision: go to
`recovery.md`.
