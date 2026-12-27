# Hand back: export, check the join, give provenance

This is 📦 Hand back. Read it when a stage's run is complete, or when the user wants what
exists now. Commands take the global options `--workspace PATH --output jsonl --no-input`,
left out here.

## Export, then copy out; the user's data stays untouched

```bash
genmaster run export PROJECT RUN --format csv
```

The export lands under the run's `exports/` folder, and the result names the exact path. XLSX
is the default; CSV or JSONL suit a further stage or a script. `run export --help` lists column
selection and renaming. An incomplete run refuses to export; exporting it as it is needs the
user's `--allow-partial`, and the hand-back then says plainly that it is partial.

The file has every row of the run in source order. Its last column, `genmaster_status`, says what
became of each: `completed`, `accepted` (the user took a response that had failed its check), `skipped`,
`failed_request`, `failed_validation` or `pending`. The result counts the rows in `rows_written`, all of
them by that column in `rows_by_status`, and those without a response in `rows_without_response` and
`without_response_by_status`. `status_column` gives the column's name, which
differs when the data already had one. `--answered-only` leaves out rows without a response and the status
column; use it when the next stage must take only answered rows.
The result also counts what the file does not show: `earlier_answer_job_ids` are rows whose last
attempt failed and whose response is from before it, and `shortened_cells` and `cleaned_cells` are
XLSX cells that lost text. Report any that are not zero, and export CSV when text was cut.
`formula_like_cells` counts CSV cells that begin like a formula, which a spreadsheet may run when
it opens the file. They can be headings, the user's own cells or the model's responses, and all are
written unchanged. Give an XLSX export to someone who will open the results in a spreadsheet.

Copy the export into the user's folder under a new name. Writing results back into their
source files, or overwriting anything of theirs, waits for their explicit approval.

## Check the join on the user's key

The results only help if they line up with the user's records. Compare the export with the
stage's source CSV on the key column. When rows were left out of a prepared copy, compare with the user's
own table, so those rows are counted too. Under counts-only permission, use a local check that
prints only counts; key values are cells and require permission to read. If the user needs
individual exceptions, offer a local exception file for them to inspect. Ask for permission
to read its values before opening it yourself. Check that:

- every key in the export is unique and belongs to the source;
- every source key is in the export, or was left out before the run with a reason;
- the counts by `genmaster_status` match `rows_by_status`, and each row without a response has its reason:
  skipped and why, failed, or not run.

Report the numbers, not just "joined": for example, "1,210 rows: 1,204 with results, 4 skipped at your
request, 2 failed validation". Describe reasons within the
agreed reading scope; identifying keys, filenames and row details follow that scope too.

## Show the Hand-back card with the result file

Open with the result file and how to use it. The card is the user's receipt: the file and
columns, row accounting, the agreed prompt and model/service/endpoint/date, what was checked,
limits and work still owed. Put these facts in the receipt; the work record holds the full
run and preview identities. Adapt this example to their task:

```text
**Your files are ready**

Your results are in <linked file in your folder>.
<Key column> matches your source rows. <Each output column and its meaning>.
<n> of <total> source rows have results. <Counts of missing, skipped or failed rows;
reasons and individual details within the agreed reading scope>.
<Each row left out before the run: its key and the reason; nothing was sent for it>.
I checked <unique keys, source membership and any permitted content checks>.
<Each flagged row holding text addressed to an AI: its key, the user's choice, and whether
its response was checked; read the unchecked ones before relying on them>.

These use <agreed prompt>, <model> at <service/endpoint>, run on <date>.
The frozen prompt and settings, run and approved previews are recorded in GENMASTER.md.
Please read a handful of responses against the source before relying on the rest.
Completing the requests does not establish that the responses are right.
<For results used in counts, comparisons or decisions: the spot-check does not measure
accuracy. Offer a check against human labels on a separate random set>.

<Other runs and each unused preview, what they supplied and whether anything is still owed>.
<An earlier paused run: its saved responses and unfinished rows, any possible charges,
and that continuing needs a fresh preview and approval>.

Does this give you what you need for this stage? If anything is missing, tell me and
we can work out what to fix.
```

Use only the work and limits that apply. When the results will be counted, compared or used
to make decisions, explain that a spot-check does not measure accuracy: high overall
agreement can hide a category the model mostly gets wrong. Measuring it takes agreement with
human labels on a random set of rows not used to tune the prompt. Offer to help plan that
check; GenMaster can run the recipe over those rows, and judging the agreement is the user's.

Account for the other runs and unused previews using `GENMASTER.md` and local status. Name
which supplied this file, which were superseded, and any still running, waiting for collection
or left with unfinished rows. An unused preview has sent nothing; a paused run may contain
paid work. Explain anything owed before calling the stage finished. Continuing needs a
fresh preview and approval; collecting an existing batch follows `recovery.md`.

Record the receipt as a dated outcome in `GENMASTER.md` and update Current to show whether
acceptance is owed. Keep full provenance in Files and runs: source, project, recipe, run,
model, endpoint, approved `plan_id`,
date, export path and checks. The frozen prompt, schema and settings in the run are the
reproducible source. **Fix** identifies a problem; further sending, overwriting or partial
export follows its own approval rules.

## Then mark the end of GenMaster's part

Close the stage by naming what comes next in the user's own terms, and that it is theirs:
"That's GenMaster's part of this stage done. Next is [what they said they will do with the
results], which is your analysis rather than a GenMaster step. I can help with it." Record in
`GENMASTER.md` that the stage is handed back and what, if anything, a later stage would
need. If another GenMaster stage follows, ask the user to invoke GenMaster again when its
input is ready; it starts again at 📋 Agree the task, with its own rows and its own approvals.

Done when the user has the result in their own folder, every source key is accounted for,
and they have received the receipt with column meanings, prompt, model, endpoint, date,
checks, limits and other work owed. Record it and obtain their acceptance of the stage.
