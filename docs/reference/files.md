# Files and run records

Everything GenMaster keeps is in the workspace folder, as files you can read. This page lists
them, says which you may edit and shows how to read what was sent and what came back.

## The workspace

This is the workspace of [Your first run](../tutorial.md) after its production run and two sample
runs, with some repeated files left out:

```text
genmaster/.gitignore
genmaster/plans/595409038cdc9f45.jsonl
[...]
genmaster/projects/review/.genmaster.lock
genmaster/projects/review/compare/20261223-175951/compare_manifest.json
genmaster/projects/review/compare/20261223-175951/comparison.xlsx
[...]
genmaster/projects/review/inputs/sample_sets/pilot/sample_set.yaml
genmaster/projects/review/inputs/sample_sets/pilot/subset.csv
genmaster/projects/review/inputs/source.csv
genmaster/projects/review/project.yaml
[...]
genmaster/projects/review/recipes/v2/recipe.yaml
genmaster/projects/review/recipes/v2/schema.json
genmaster/projects/review/recipes/v2/system_prompt.txt
[...]
genmaster/projects/review/runs/v2-production-20261223-175940/.genmaster.lock
genmaster/projects/review/runs/v2-production-20261223-175940/events.jsonl
[...]
genmaster/projects/review/runs/v2-production-20261223-175940/frozen/v2/prompts/system_prompt.txt
genmaster/projects/review/runs/v2-production-20261223-175940/frozen/v2/recipe.yaml
genmaster/projects/review/runs/v2-production-20261223-175940/frozen/v2/schema/schema.json
genmaster/projects/review/runs/v2-production-20261223-175940/jobs.jsonl
genmaster/projects/review/runs/v2-production-20261223-175940/run.json
genmaster/projects/review/runs/v2-production-20261223-175940/run.log
[...]
```

A project may also have `.env`, and a Gemini batch run has a `batch/` folder.

> [!IMPORTANT]
> The workspace holds your key, a full copy of your data and every response, all in plain text.
> A run keeps every column of each row, including columns that were not sent. Keep the
> workspace private.

## What you may edit

| File | What it holds | Edit it? | If you change or delete it |
| --- | --- | --- | --- |
| `.gitignore` | Rules that keep keys, data, runs and previews out of Git. Written once, never replaced. | Yes | Removing a rule can commit your key or data. |
| `plans/<plan-id>.jsonl` | One saved preview, and whether it was applied. | No | A deleted preview cannot be applied or looked up by its ID. |
| `project.yaml` | The project's [settings](settings.md#projectyaml). | Yes | Unknown keys are dropped at the next update. After a syntax error, commands on that project are refused, and `project list` shows the problem beside its name. |
| `.env` | Keys, one `<name>=<value>` per line. | Yes | A removed key has to be set again. |
| `inputs/source.csv` | The project's copy of your data. | With care | Read the notes under this table. |
| `sample_set.yaml` | The seed, the chosen row positions and a fingerprint of the data. | No | The set chooses other rows or cannot be read. |
| `subset.csv` | A copy of the chosen rows, for you to read. | No | Sample runs take rows from `source.csv`, so an edit here changes nothing. |
| `recipe.yaml` | One recipe's [settings](settings.md#recipeyaml), in `recipes/<name>/`. | Yes | Later runs use the change. An unknown key is refused. |
| `recipes/<name>/` | The recipe's prompt files and schema, beside `recipe.yaml`. | Yes | Later runs use the change. |
| `run.json` | The run's name, type, recipe, data fingerprint and first approval. | No | The run can no longer be read. |
| `jobs.jsonl` | One line for each row the run froze, with every column. | No | The run can no longer be read or resumed. |
| `events.jsonl` | Every request, response and decision. | No | Responses are lost, or the run is refused. |
| `events.jsonl.torn-<date>-<time>` | A kept copy of a [damaged last line](#damaged-or-incomplete-last-lines). | No need | Only the copy is lost. |
| `frozen/` | The recipe, prompts and schema the run used. | No | `status`, `inspect`, `export` and `resume` refuse the run. |
| `run.log` | A readable log, in local time. `logging.file_path` can rename it. | No need | Only the log is lost. |
| `batch_input.jsonl` | The requests of a [Gemini batch](../how-to/batch.md), in `batch/`, with your row data. | No | A batch that is not yet submitted may not be able to continue. |
| `batch_results.jsonl` | The result file downloaded from Google, in `batch/`. | No | You lose the copy of what Google returned. |
| `exports/` | The files made by [export](../how-to/export.md), named `<run>-export-<date>-<time>`. | Yes | Nothing else depends on them. Export again. |
| `comparison.xlsx` | A [comparison](../how-to/compare.md) workbook, in `compare/<date>-<time>/`. | Yes | Nothing else depends on it. |
| `compare_manifest.json` | The record of one comparison, beside its workbook. | No need | Only the record is lost. |
| `.genmaster.lock` | Stops two commands writing at once. | No | Read the note under this table. |
| `.genmaster.stop` | A request from `run stop`. It exists while the stop is waiting. | No | The stop request is lost. |
| `GENMASTER.md` | A coding agent's [own record](../how-to/agent.md), in your task folder. GenMaster does not write it. | With care | The next agent session loses what was agreed. |

`.genmaster.lock` stays in a workspace, project or run
folder after the command ends. The file alone blocks
nothing, because the operating system releases the lock when the process exits, even after a crash.
Never delete it to get past a lock error: the error means another command is still running.

Changing `source.csv` affects later runs only, since each run has its own rows. It also has
these effects:

- Sample sets made from the old data are refused.
- Previews of new runs saved before the change are refused.
- A preview is refused when a recipe names a column you renamed or removed. Keep the column names
  your recipes use.

You edit this file to add rows to a project made with `--column` or `--empty-source`.

`run.json` is written when the run is made and never changed. Labels, later approvals and anything
else that happens to the run go to `events.jsonl`, so the `label`, `execution_mode` and
`execution_stop` in `run.json` can be out of date. Ask [`run
status`](../commands/run.md#genmaster-run-status) for the current state.

## Saved previews

A preview made with `--dry-run` is one file in `plans/`, named by its ID. Its first line is a
`previewed` record with the command, its arguments, a fingerprint of what would be sent and the
preview itself. Applying it adds an `applied` record with the time and the run folders. That
record is why an ID sends only once. See [Try a few rows](../how-to/try.md#approve).

## events.jsonl

The file is the truth about a run. GenMaster works out each row's state from it, and only adds
lines. Each line is one JSON object with these keys:

| Key | What it is |
| --- | --- |
| `format` | Format number of the record, `1`. |
| `seq` | Line number in the log, from 1 with no gaps. |
| `event` | The type, listed below. |
| `recorded_at` | Time in UTC. |
| `run_name`, `job_id`, `attempt_id` | What the event belongs to. `null` where it is the whole run. |
| `key` | Extra identifier for some records, otherwise `null`. |
| `origin` | `runtime`, or `converted` for a run converted from an older layout. |
| `data` | Fields for that type. |

| `event` | Written when | Fields in `data` |
| --- | --- | --- |
| `execution_started` | The first execution begins. | `at`, `execution_fingerprint` |
| `execution_finished` | An execution reaches its end. Absent if it was killed. | `execution_stop` |
| `attempt_allocated` | An attempt is opened. | none |
| `prepared` | The request is built, before it is sent. | `system_instruction`, `request_text`, `file_parts`, `model`, `parameters`, `extra_body` and more |
| `dispatched` | Just before each call to the provider. | `ordinal`; `retry` from the second call on |
| `response_received` | A response arrives, before it is checked. | `raw_response`, `provider_outcome`, `provider_report` |
| `finished` | The attempt ends. If the process was killed after `response_received`, a later command checks the response and writes this. | `report`, `parsed_output`, `extraction` |
| `recovered` | An interrupted attempt with no saved response is closed by a later command. | `report` |
| `accepted` | You accept an attempt. | `reason` |
| `skipped` | You skip a row. | `reason` |
| `approval_recorded` | A later approval is recorded. | `approval` |
| `label_changed` | You label the run. | `label` |
| `export_settings_changed` | Export columns are saved. | `source_columns`, `generated_columns`, `column_order`, `display_names` |
| `tail_truncated` | A damaged last line was cut. | `backup`, `bytes` |
| `execution_mode_changed` | A run changes between batch and ordinary sending. | `execution_mode` |
| `batch_request_prepared`, `batch_upload_recorded`, `batch_uploads_selected`, `batch_collection_bound`, `batch_state_changed` | Steps of a [Gemini batch](../how-to/batch.md). | Batch details |
| `batch_abandoned`, `batch_cleanup_recorded` | Found in older runs only. GenMaster reads them and does not write them. | Batch details |
| `converted_job_state`, `storage_converted` | An older run was converted. | Conversion details |

Each `dispatched` line is one call to the provider. Count these, not rows or attempts, when you
want to know how many requests were made. A Gemini batch has no `dispatched` lines.

### Evidence for `possibly_billed`

`possibly_billed` says that the provider may have charged for an attempt. `run inspect <project> <run>
--job <job>` shows it for each attempt of one row:

```bash
genmaster run inspect review screening --job 0005
```

It is worked out from the lines of `events.jsonl`, so this file holds the evidence. From the run
folder, read the `dispatched`, `response_received`, `finished` and `recovered` lines of the
attempt:

```bash
jq -c 'select(.job_id=="0005") | {attempt_id, event, data}' events.jsonl
```

An attempt is possibly billed when the model sent something back, or when the request was dispatched
and has no clear result, as after a crash, a timeout or a server error. A request that was never sent
is not, and nor is one the provider declined with a 4xx response other than 408, 409 or 425.
[Statuses and retries](statuses.md#outcomes) lists each case.

### One row from start to finish

These are the lines for job `0004` of the tutorial run. The `prepared` line, which holds the
whole request, is left out here:

```json
{"format": 1, "seq": 14, "event": "attempt_allocated", "recorded_at": "2026-12-23T17:59:41.319976Z", "run_name": "v2-production-20261223-175940", "job_id": "0004", "attempt_id": "attempt_001", "key": null, "origin": "runtime", "data": {}}
[...]
{"format": 1, "seq": 17, "event": "dispatched", "recorded_at": "2026-12-23T17:59:41.331527Z", "run_name": "v2-production-20261223-175940", "job_id": "0004", "attempt_id": "attempt_001", "key": null, "origin": "runtime", "data": {"ordinal": 1}}
{"format": 1, "seq": 20, "event": "response_received", "recorded_at": "2026-12-23T17:59:41.553653Z", "run_name": "v2-production-20261223-175940", "job_id": "0004", "attempt_id": "attempt_001", "key": null, "origin": "runtime", "data": {"raw_response": "{\"decision\": \"include\", \"reason\": \"Adult trial with placebo.\"}", "provider_outcome": {"kind": "completed", "status": "completed", "detail": null, "response_id": "demo-v2-4"}, "provider_report": {"served_model": "gemini-3.1-flash-lite", "usage": {"input_tokens": 198, "output_tokens": 15, "reasoning_tokens": 0}}}}
{"format": 1, "seq": 21, "event": "finished", "recorded_at": "2026-12-23T17:59:41.556661Z", "run_name": "v2-production-20261223-175940", "job_id": "0004", "attempt_id": "attempt_001", "key": null, "origin": "runtime", "data": {"report": {"ok": true, "structured_output": true}, "parsed_output": {"decision": "include", "reason": "Adult trial with placebo."}, "extraction": {"step": "direct", "attempts": [{"step": "direct", "error": null}]}}}
```

The gaps in `seq` are other rows being handled at the same time.

The `prepared` record shows what GenMaster intended to send. It does not prove that the
provider received or accepted it. Attached files are recorded by path, type and a hash taken
when the request was prepared, not by their contents.

## Read a request and a response

Run these with [`jq`](https://jqlang.org) from the run folder. The path of the run folder is in
`data.summary.run_path` when you run `genmaster --output jsonl run status <project> <run>`, and is
printed at the end of each run.

In a run made by `run start` or `run one-shot`, job `0012` is the twelfth row of the project's
data, not counting the header. In a sample run it is the twelfth row of the sample. To find a row
by an ID of your own, look in `jobs.jsonl`:

```console
$ jq -r 'select(.source_row_data.id=="12") | .job_id' jobs.jsonl
0012
```

The message sent for one row. In customised mode this is the user prompt, with the row's values
filled in:

```console
$ jq -r 'select(.event=="prepared" and .job_id=="0004") | .data.request_text' events.jsonl
<TITLE>
Caffeine and reaction time (p = 0.051)
</TITLE>

<ABSTRACT>
18 adults completed a reaction-time task after caffeine or placebo. Caffeine shortened responses (p = 0.051), a result we describe as approaching significance.
</ABSTRACT>
```

Use `.data.system_instruction` for the prompt, or for the system prompt in customised mode. The response exactly as it came back:

```console
$ jq -r 'select(.event=="response_received" and .job_id=="0004") | .data.raw_response' events.jsonl
{"decision": "include", "reason": "Adult trial with placebo."}
```

Every error in the run, one line each:

```bash
jq -r 'select(.event=="finished" and .data.report.ok==false)
  | "\(.job_id) \(.data.report.error)"' events.jsonl
```

A row with several attempts prints once for each. Add `.attempt_id` to tell them apart.
[`run inspect --job`](../commands/run.md#genmaster-run-inspect) summarises the attempts, and with
`--answers` prints the row and its response.

## Damaged or incomplete last lines

A crash or a full disk can leave the last line of `events.jsonl` half written. GenMaster treats
a line as recorded only once it is complete on disk. Reading commands ignore a broken last line
and report `evidence_warning` in their JSONL output. The next command that changes the run cuts
the line, keeps its bytes as `events.jsonl.torn-<date>-<time>` and records `tail_truncated`. You do
not need to do anything.

Damage anywhere else in `events.jsonl`, or in `jobs.jsonl`, stops reading, spending and
export. GenMaster does not guess. Keep a copy of the run folder before you touch it, and see
[Errors and fixes](errors.md#a-damaged-run) for the one repair that is documented.
