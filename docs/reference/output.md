# Output and exit statuses

What GenMaster prints for a program to read, the number each command exits with, and the layout
of exported files. For a worked script, see [Run it from a script](../how-to/scripts.md).

## Exit statuses

A row that fails does not change the exit status. Read the rows with
[`run status`](../commands/run.md#genmaster-run-status).

| Status and command | Meaning |
| --- | --- |
| `0` from any command | The command did its job. Rows may still have failed. |
| `0` after `--dry-run` | The preview was made. Nothing was sent. |
| `0` after answering no at a prompt | Nothing was done. |
| `0` after the first Ctrl-C or `SIGTERM` during a send | The run stopped. Rows may be left. |
| `0` after `run batch-collect` | It did its job, or the batch has not ended yet. |
| `0` after `run batch-collect --wait` | Only when `wait_result.outcome` is `collected`. |
| `1` from any command | The command failed. |
| `1` after Ctrl-C at a prompt | The command was cancelled. |
| `1` after a second Ctrl-C during a send | The command was cancelled at once. |
| `1` after sending a Gemini batch | The batch was refused, or it is not known whether it arrived. See below. |
| `1` after `run batch-collect` | The responses could not be had. The causes are below. |
| `2` from any command | The command line was wrong, such as an unknown option or a missing argument. |
| `130` after `run batch-collect --wait` | You pressed Ctrl-C while it was waiting. |

`run start`, `run one-shot`, `run resume` and `run apply` exit 1 when they send a Gemini batch that
was not accepted. They still print the `result` record. A `run_state` of `submission_failed` means
that no batch exists. `submission_unknown` means that one may exist, so
[collect](../commands/run.md#genmaster-run-batch-collect) before you send anything again.

`run batch-collect` exits 1 when the provider could not be asked, when the results could not be
saved, or when the batch ended without results, including one that failed to submit. With
`--wait`, it exits 1 for every `wait_result.outcome` except `collected`, a timeout included. It
still prints its `result` record.

No exit status is proof that rows succeeded.

## Output modes

Output is human readable by default, and is meant for a person. A script should use
`--output jsonl`, before the command. It implies `--no-input` and grants no permission.

```bash
genmaster --output jsonl run status <project> <run>
```

Human screens may change between versions. They use colours that suit a dark or a light background, which GenMaster asks the
terminal for. Where it cannot ask, as on many Linux systems, they are the terminal's own basic colours.
Set `NO_COLOR` to have none. A pipe never gets any.

JSON records and human screens, including errors, go to stdout. Log lines during a run in
JSONL mode go to stderr, as do usage errors. Help, version, shell completion and usage
errors are plain text even with `--output jsonl`.

## The record

Each line is one JSON object:

```json
{"protocol":"genmaster/v3","command":"run.export","event":"error","data":{"code":"partial_export_required","message":"Partial export detected (pending=0, failed=1). Re-run with --allow-partial.","details":{"project":"review","run":"summary-production-20261226-143644","pending_jobs":0,"failed_jobs":1,"skipped_jobs":0,"required_jobs":3,"export_ready_jobs":2},"next_steps":["genmaster --workspace /home/ana/study/genmaster run export review summary-production-20261226-143644 --allow-partial"]}}
```

| Field | Meaning |
| --- | --- |
| `protocol` | `genmaster/v3`. Within one version, fields are only added. A new version may remove or rename them. |
| `command` | The command name with dots, such as `run.start` or `project.create`. |
| `event` | Which kind of record this is. |
| `data` | The record's content. An array for `project list` and `run list`. |

## Events

| `event` | Meaning |
| --- | --- |
| `plan` | What is about to be sent, printed before sending or previewing. |
| `progress` | Something happened during a run or a batch wait. |
| `result` | The command finished. |
| `error` | The command failed. |

A command ends with exactly one `result` or `error`. A send prints `plan`, then `progress`
records, then the end record. A `--dry-run` prints `plan` and a `result` with
`"executed": false`. A declined prompt also has `"cancelled": true`.

## Progress record kinds

| `kind` | Meaning |
| --- | --- |
| `job_started` | A row is about to be sent. |
| `job_completed` | A row has a usable response. |
| `job_failed` | A row failed. The command carries on. |
| `job_not_dispatched` | A row was left unsent because the run is stopping. |
| `retry_wait` | GenMaster is waiting before an automatic retry. |
| `failure_limit_reached` | Too many rows failed in a row, so no more are started. |
| `run_stopping` | A stop was requested. `completed_jobs` reads 0 in this record. |
| `run_cancelled` | The run was cancelled. |

## Fields in progress records

Records from a run have these fields.

| Field | Meaning |
| --- | --- |
| `kind` | What happened. |
| `run_name` | The run. |
| `run_type` | `production`, `one-shot`, `resume` or `sample`. |
| `total_jobs` | How many rows this command set out to send. |
| `completed_jobs` | How many of the rows this command set out to send have finished. |
| `job_id` | The row, or null when the record is about the whole run. |
| `job_status` | The row's status. |
| `failure_detail` | Why a row failed, or why GenMaster is waiting. |
| `operational_error` | What is known about a provider failure. [See below](#operational_error). |
| `inflight_jobs` | How many requests are still out. |
| `run_root` | The run's folder. |
| `log_path` | The run's log file. |
| `observed_at` | When the record was made. |

`run batch-collect --wait` prints progress records with these fields instead.

| Field | Meaning |
| --- | --- |
| `manifest` | The batch as GenMaster has it saved, with its `state`. What was sent is left out: each request's `request_text` and `system_instruction` are null, its `file_parts` is empty, and so is each upload's `source_path`. |
| `note` | What the latest check found, in words. |
| `operational_error` | What is known about a failed check. |
| `observed_at` | When the check was made. |

## Fields in plan records

Read the `plan` record before you approve it. `run start`, `run resume`, `run one-shot` and
`sample run` print one, and so does `run apply`, in the shape of the command whose preview it
applies.

Counts, recipes, files and request fields describe the rows of this send. `row_count` is the exception in a
`run start` plan: it is the whole table. When the preview has been applied, `applied` is true, the plan
repeats what was approved, and nothing more is sent.

Where a recipe's fields sit depends on the command. A `run start` or `sample run` plan gives them
for each entry of `data.recipes`. A one-shot plan has them directly in `data`. A resume plan has
them in `data` too, by recipe name.

| Field | In which plan | Meaning |
| --- | --- | --- |
| `plan_id` | A preview | The ID that [`run apply --id`](../commands/run.md#genmaster-run-apply) takes. |
| `applied` | Every plan | True when the preview has been applied before. |
| `recipes` | `run start`, `sample run` | One entry for each recipe that rows of this send use. |
| `recipe_breakdown` | `run start` | Rows of this send for each recipe, when a column chooses the recipe. |
| `invocation_job_count` | `run start` | How many rows this send covers, out of `row_count`. |
| `target_job_ids` | `run resume` | The rows this send covers. |
| `attachment_forecast` | `run start` and `sample run`, each entry of `recipes`. `run one-shot` | How many files the rows of this send have, and the first three names. A resume plan has `attachment_forecasts`, by recipe. |
| `credential_configured` | Every plan | Whether the recipe has the key it names, or needs none. |
| `credential_source` | Every plan | Where the key was found: `project` or `environment`. `not_needed` when the recipe names no key, for an address on this computer. Null when the key is missing. |
| `request_fields` | Every plan | The exact fields the request will have. |
| `schema_warnings` | Every plan | Findings about the schema in strict mode. |
| `unsendable_rows` | Every plan | Each row that will fail before it is sent, with `row`, `recipe_name` and `reason`. When you apply a saved preview, the rows it listed are here too, with `when this was previewed` in the reason. |
| `missing_keys_outside_send` | `run start`, `run resume` | Recipes that only other rows use and whose key was not found, with the variable. Applying is refused until it is set. |
| `shown_requests` | With `--show-row` | One for each recipe that would send the row, with `instructions`, `message`, `files`, `schema`, the columns used in `source_row_data`, and the names of the others in `columns_not_sent`. The saved preview does not hold them. |
| `possibly_billed_count` | `run resume` | How many of the rows to be sent may already have been billed, rows of an ended Gemini batch included. |
| `failure_reason_counts` | `run resume` | How many of the rows to be sent failed before, for each reason. |
| `replay_counts` | `run resume` | Counts of the rows that would be sent again. |
| `timeout_seconds` | `run resume` | The wait given with `--timeout-seconds`, or null to wait as the run's recipe says. |

## Fields in result records

The second column gives the command, and where the field sits when it is not directly in `data`.
The result of `run one-shot` holds every field of `run start` under `data.run`. The result of
`run apply` has the shape of the command whose preview it applied.

| Field | In which command's result | Meaning |
| --- | --- | --- |
| `run_name` | Run commands. `data.summary` in `run status` and `run batch-collect`, `data.run` in `one-shot`, `data.runs` in `sample run` | The run's full name. |
| `label` | Each entry of `run list`. `data.summary` in `run status` | The run's label, or null. |
| `selected_row_count` | Each entry of `run list`. `data.summary` in `run status` | How many rows belong to the run. |
| `liveness` | Each entry of `run list`. `data.summary` in `run status` | Whether a command is sending the run at this moment: `running`, with its `pid`, `started_at` and `command`. |
| `approval` | Each entry of `run list`. `data.summary` in `run status` | The preview or command that approved the run, with its `plan_id`. |
| `provider_report_summary` | Each entry of `run list`. `data.summary` in `run status` | Tokens the provider reported, and for how many attempts. |
| `run_state` | `run start`, `resume`, `accept`, `skip`, `export`, each entry of `run list`. `data.summary` in `run status` and `run batch-collect`, `data.run` in `run one-shot` | `complete`, `incomplete`, `needs_resolution`, `running` or a batch state. |
| `job_counts` | `run start`, `run resume`, `run export`, each entry of `run list`. `data.summary` in `run status` and `run batch-collect`, `data.run` in `run one-shot`, each entry of `data.runs` in `sample run`, `data.inspection` in `run inspect` without `--job` | Rows by status. Lists only statuses that have rows. |
| `next_action` | `run start`, `resume`, `accept`, `skip`, `export`, each entry of `run list`. `data.summary` in `run status` and `run batch-collect`, `data.run` in `run one-shot` | What to do with the run [next](statuses.md#next-actions). Null when there is nothing to do, as for a finished sample run or a run with every row skipped. |
| `execution_stop` | `run start`, `resume`, and each entry of `sample run` | Why the command stopped sending rows early. |
| `batch_state` | `run start`, each entry of `run list`. `data.summary` in `run status` and `run batch-collect`, `data.run` in `run one-shot`, `data.inspection` in `run inspect` without `--job` | The state of the run's Gemini batch. |
| `batch_uncertain` | `run start` | Whether it is unknown that the batch was submitted. |
| `batch` | `run start` | Details of the Gemini batch, such as its state, name and last error. Null for an ordinary run. |
| `request_reused` | `run start`, `run resume`, `sample run` | The request had already been carried out, so its work was reused. |
| `executed` | `run resume`, a dry run, a declined send | Whether anything was carried out. |
| `cancelled` | A declined prompt | You answered no. |
| `batch_action` | `run resume` | What the resume did about a batch. |
| `empty_target_reason` | `run resume` | Why there was nothing to send. |
| `operational_error` | `run resume` | What is known about a provider or batch failure. |
| `runs` | `sample run` | One entry for each sample run. |
| `comparison_path` | `sample run` | The comparison workbook. |
| `workbook_path` | `sample compare` | The comparison workbook. |
| `summary` | `run status`, `run batch-collect` | The run's state and counts. |
| `export_status` | `run status`, `run batch-collect` | How ready the run is to export. |
| `reconciliation` | `run status`, `run batch-collect`, `run inspect` | What checking a batch found. `reconciled` is true when at least one check succeeded. It does not mean the batch finished. |
| `wait_result` | `run batch-collect --wait` | How the wait ended, in `outcome`. |
| `possibly_billed` | `run inspect --job`, each entry of `data.inspection.attempts` | The attempt may have been billed. |
| `retry_safety` | `run inspect --job`, each attempt | Whether sending again is safe: `retryable`, `requires_approval`, `not_retryable` or `unavailable`. The field of the same name in [`operational_error`](#operational_error) has other values. |
| `provider_report` | `run inspect --job`, each attempt | What the provider said about the call, such as the model and token use. |
| `provider_mismatches` | `run inspect --job`, each attempt | Where the provider's report differs from what was asked, such as another model. |
| `row_count` | `run inspect --answers` | Rows in the run. |
| `answered_rows` | `run inspect --answers` | Rows with a chosen response, accepted ones included. |
| `unsent_rows` | `run inspect --answers` | Rows that GenMaster never began to send for a response, which `rows` leaves out. `unsent_statuses` counts them by status. Rows of a refused batch count here, although their data [was uploaded](../how-to/batch.md#submission-failed). |
| `tallies` | `run inspect --answers` | For a response column with few values, how often each occurs in the whole run. Empty with `--job`. |
| `rows` | `run inspect --answers` | The rows that were sent. Each has `job_id`, `recipe_name`, `status`, `source_row_data`, `sent`, `answer`, `unusable_answer`, `earlier_answer` and `last_error`. |
| `job_id` | `run inspect --answers` (each row), `run accept`, `run skip` | The row's job number. |
| `status` | `run inspect --answers`, each row | The job's status. |
| `recipe_name` | `run inspect --answers`, each row | The recipe the row used. |
| `source_row_data` | `run inspect --answers`, each row. `run inspect --job`, in `data.inspection` | The row of your data. With `--source-column`, only the columns you name. |
| `sent` | `run inspect --answers`, each row | The columns the row's recipe sends, with their text. A file column gives the name of the file. With `--source-column`, only the columns you name. |
| `answer` | `run inspect --answers`, each row | The chosen response, or null. |
| `unusable_answer` | `run inspect --answers`, each row | Text that came back but cannot be used as it is. |
| `earlier_answer` | `run inspect --answers`, each row | True when the latest attempt failed and this response is from before it. |
| `last_error` | `run inspect --answers`, each row | The row's latest error. |
| `reason` | `run accept`, `run skip` | The reason you gave. |
| `undo_command` | `run skip` | Brings the row back at no cost, or null. |
| `export_path` | `run export` | The file that was written. |
| `partial` | `run export` | Some rows that should have a response have none. A skipped row does not count. |
| `rows_written` | `run export` | How many rows the file has. |
| `rows_without_response` | `run export` | How many of them have no response. |
| `without_response_by_status` | `run export` | Those rows, counted by status. |
| `rows_by_status` | `run export` | Every row in the file, counted by the status it shows. |
| `status_column` | `run export` | What the status column is called in the file, before any `--display-name`. Null when the file has none. |
| `earlier_answer_job_ids` | `run export` | Rows exported with the response from before a failed attempt. |
| `shortened_cells` | `run export`, `sample run`, `sample compare` | XLSX cells cut to Excel's length limit. |
| `cleaned_cells` | `run export`, `sample run`, `sample compare` | XLSX cells with control characters removed. |
| `formula_like_cells` | `run export` | CSV cells that begin like a formula, which a spreadsheet may run. They are written unchanged. |
| `table` | `project create`, the `run one-shot` preview | What was found in the file: `rows`, `columns`, `separator` (`comma`, `semicolon`, `tab` or null), `sheet`, `sheet_is_hidden`, the `hidden_rows` and `hidden_columns` it includes, and `digest`, one value for the headings and rows as they were read. Null for another kind of source. |
| `skill_differences` | `workspace` | Installed copies of the skill that differ from this version. Each has `path`, `installed_version`, `version` and `check_command`. |
| `problem` | `project list`, each entry | Why that project could not be read. |

`wait_result.outcome` is `collected`, `terminal_failure`, `timeout`, `unresolved`,
`permanent_failure` or `no_batch`. `unresolved` means that waiting longer cannot help: read `note`
and the batch state.

A run that went through a batch can keep a state such as `expired` after its rows have been sent,
so read `job_counts` and `next_action` too. [Statuses and retries](statuses.md) explains each
value.

`possibly_billed` is worked out from the attempt's evidence, which the run keeps in
[`events.jsonl`](files.md#eventsjsonl). On screen,
[`run inspect --job`](../commands/run.md#genmaster-run-inspect) shows it as `Possibly billed`.

## Fields in error records

| Field | Meaning |
| --- | --- |
| `code` | A fixed word for the kind of error. |
| `message` | The error in words. See [Errors and fixes](errors.md). |
| `details` | Facts about this error, such as row counts. |
| `next_steps` | Commands or actions to try. A command repeats the `--workspace` you gave. A word in capitals, such as `TEXT`, is for you to fill in. |
| `error_context` | `category`, `why` and `next_steps`, when GenMaster knows the message. |
| `operational_error` | What is known about a provider or batch failure. |

## Error codes

| `code` | When |
| --- | --- |
| `invalid_request` | The request is not allowed, or permission is missing. |
| `missing_key` | No key is set for a recipe. |
| `needs_terminal` | A guided command was run without a terminal. `run resolve` gives `invalid_request` instead. |
| `partial_export_required` | Rows are pending or failed and `--allow-partial` was not given. |
| `sheet_required` | Several sheets of the `.xlsx` file hold data and `--sheet` was not given. `details.sheets` has their names, and `details.hidden_sheets` those that Excel hides. |
| `active_or_uncertain_batch` | A Gemini batch holds the rows. |
| `ambiguous_run` | A label matches several runs. |
| `provider_failure` | A call to the provider failed the whole command. |
| `project_not_found` | No project has that name. |
| `project_already_exists` | A project already has that name. |
| `recipe_not_found` | No recipe has that name. |
| `recipe_already_exists` | A recipe already has that name. |
| `run_not_found` | No run has that name or label. |
| `sample_set_not_found` | No sample set has that name. |
| `sample_set_already_exists` | A sample set already has that name. |
| `interrupted` | A second Ctrl-C ended a run, or Ctrl-C stopped a batch submission. |
| `unexpected_error` | Something GenMaster did not plan for. |

A failed row is not an error record. It is a `job_failed` progress record and a count in
the result.

## operational_error

Provider, batch and contract failures can carry this object, in error records, `job_failed`
records, job inspection and batch results. It reports what is known. It grants no
permission.

| Field | Meaning |
| --- | --- |
| `kind` | `provider_failure`, `batch_ownership`, `contract_version` or `collection_failure`. |
| `provider_subtype` | `transient`, `retryable_response`, `ambiguous`, `upload`, `permanent`, `response`, `configuration`, `unexpected` or null. |
| `dispatch_certainty` | `not_sent`, `unknown`, `response_received` or `unavailable`. |
| `retry_safety` | `resend_safe`, `bounded_retry`, `requires_approval`, `requires_authorization`, `not_retryable` or `unavailable`. |
| `project` | The project it happened to, or null. |
| `run` | The run, or null. |
| `job` | The job, or null. |
| `attempt` | The attempt, or null. |
| `job_ids` | Always an empty list at present. |
| `required_permission` | `--abandon-batch --yes` when abandoning is the way on. Otherwise null. |
| `operation` | What GenMaster was doing, when known. |
| `batch_state` | The batch's state, when known. |
| `provider_error_type` | The provider's error class, when available. |
| `provider_status_code` | The HTTP status, when available. |
| `provider_retry_after` | The delay the provider asked for, when available. |

`response_received` means the provider replied. It does not mean the response was finished or
billed. `resend_safe` means there is evidence that no generation request was made.
`bounded_retry` marks a response that GenMaster retries a limited number of times, which may
still be billed.

## Export files

`run export` writes `<run>-export-<date>-<time>.<ext>` in the run's `exports` folder, with the time
in UTC. It never overwrites a file, and only your user account can read it. It has one row
for each row of the run, in the order of your data. It holds the chosen columns of your data and
of the response, then `genmaster_status`. It has no ID or error column of its own. With
`--answered-only` it has the rows with a response and no status column.

`genmaster_status` is the [row status](statuses.md#job-statuses) that `run status` counts, or `accepted` for a
response you accepted after it failed its check. When your data or the response already has a column of that
name, the new one is `genmaster_status_2`.

With no schema, the response column is `response_text`. With a schema, there is one column for each
top-level property. A run with several recipes has every recipe's columns, the default recipe's
first. A row leaves the other recipes' columns empty. To choose columns, and for which rows are
without a response and what can be lost, see [Export the responses](../how-to/export.md).

| | XLSX | CSV | JSONL |
| --- | --- | --- | --- |
| Shape | One sheet, `Results` | One heading line, comma separated | One object per line, keyed by heading |
| Your data | Text cells | Text | Strings |
| Numbers | Number cells | Digits | Numbers |
| True and false | Boolean cells | `True`, `False` | `true`, `false` |
| Null | Empty cell | Empty | `null` |
| Lists and objects | JSON text, keys sorted | JSON text, keys sorted | JSON, order as received |
| Property missing from a response | Empty cell | Empty | `""` |
| Row without a response | Empty cells | Empty | `null` |

XLSX headings are bold, and your columns and the response columns have different fill
colours. The first row is frozen, a filter is set and text wraps. No cell is stored as a
formula. CSV is UTF-8 without a byte order mark, with CRLF line ends. JSONL is UTF-8 and
has no `protocol` record around each line. It refuses two columns with the same heading.
