# Output and export formats

What GenMaster prints for a program to read, the exit statuses, and the layout of exported
files. For a worked script, see [Run it from a script](../how-to/scripts.md).

## Output modes

Output is human readable by default, and is meant for a person. A script should use
`--output jsonl`, before the command. It implies `--no-input` and grants no permission.

```bash
genmaster --output jsonl run status PROJECT RUN
```

JSON records and human screens, including errors, go to stdout. Log lines during a run in
JSONL mode go to stderr, as do usage errors. Help, version, shell completion and usage
errors are plain text even with `--output jsonl`.

## The record

Each line is one JSON object:

```json
{"protocol":"genmaster/v3","command":"run.export","event":"error","data":{"code":"partial_export_required","message":"Partial export detected (pending=0, failed=1). Re-run with --allow-partial or confirm the partial export.","details":{"pending_jobs":0,"failed_jobs":1,"skipped_jobs":0,"required_jobs":3,"export_ready_jobs":2},"next_steps":["genmaster run export PROJECT RUN --allow-partial"]}}
```

`command` is the command name with dots, such as `run.start` or `project.create`. Within
one protocol version, fields are only added. A new version may remove or rename them.

| `event` | Meaning |
| --- | --- |
| `plan` | What is about to be sent, printed before sending or previewing. |
| `progress` | Something happened during a run or a batch wait. |
| `result` | The command finished. |
| `error` | The command failed. |

A command ends with exactly one `result` or `error`. A send prints `plan`, then `progress`
records, then the end record. A `--dry-run` prints `plan` and a `result` with
`"executed": false`. A declined prompt also has `"cancelled": true`.

## Progress records

Records from a run have `kind`, `run_name`, `run_type`, `total_jobs`, `completed_jobs`,
`job_id`, `job_status`, `failure_detail`, `operational_error`, `inflight_jobs`, `run_root`,
`log_path` and `observed_at`.

| `kind` | Meaning |
| --- | --- |
| `job_started` | A row is about to be sent. |
| `job_completed` | A row has an answer. |
| `job_failed` | A row failed. The command carries on. |
| `job_not_dispatched` | A row was left unsent because the run is stopping. |
| `retry_wait` | GenMaster is waiting before an automatic retry. |
| `failure_limit_reached` | Too many rows failed in a row, so no more are started. |
| `run_stopping` | A stop was requested. `completed_jobs` reads 0 in this record. |
| `run_cancelled` | The run was cancelled. |

`batch-collect --wait` prints progress records with `manifest`, `note`, `operational_error`
and `observed_at` instead.

## What to read after each command

| Command | Fields in `data` |
| --- | --- |
| `run start`, `run resume` | `run_name`, `run_state`, `job_counts`, `next_action`, `execution_stop` |
| `run start` also | `batch_state`, `batch_uncertain`, `batch`, `request_reused` |
| `run resume` also | `request_reused`, `executed`, `batch_action`, `empty_target_reason`, `operational_error` |
| `run one-shot` | The same fields under `data.run` |
| `sample run` | `runs`, each with `run_name` and `job_counts`, and `comparison_path` |
| `run status` | `summary.run_state`, `summary.job_counts`, `summary.next_action`, `export_status` |
| `run batch-collect` | As `run status`, plus `reconciliation` and, with `--wait`, `wait_result` |
| `run inspect` | With `--job`, each attempt's `possibly_billed`, `retry_safety`, `provider_report` and `provider_mismatches` |
| `run inspect --answers` | `row_count`, `answered_rows`, `tallies`, and `rows`, each with `job_id`, `status`, `source_row_data`, `answer`, `unusable_answer`, `earlier_answer` and `last_error` |
| `run accept`, `run skip` | `job_id`, `reason`, `run_state`, `next_action` |
| `run skip` also | `undo_command`, which brings the row back at no cost, or null |
| `project list` | `data` is an array of projects. `problem` says why one could not be read. |
| `run export` | `export_path`, `partial`, `job_counts`, `run_state`, `earlier_answer_job_ids`, `shortened_cells`, `cleaned_cells` |
| `run list` | `data` is an array of runs |

`run apply` returns the shape of the command whose preview it applies. A `plan` record from
a preview has `plan_id`, which is what `run apply --id` takes. `applied` is true when that preview has
been applied before.

Read the `plan` record before you approve it. It has `credential_configured` and
`credential_source`, which say whether a key was found and where, `request_fields`, and
`schema_warnings` in strict mode. A start or sample plan gives them for each entry of `recipes`. A
one-shot plan has them directly in `data`, and a resume plan has them there too, by recipe name. A
resume also has `possibly_billed_count`, `failure_reason_counts` and `replay_counts`. Every plan
has `unsendable_rows`, which lists each row that will fail before it is sent, with its `row`,
`recipe_name` and `reason`. With `--show-row`, the printed plan also has `shown_requests`, one for
each recipe that would send the row, with the whole `instructions`, `message`, `files` and `schema`.
The saved preview does not hold them.

`job_counts` lists only statuses that have rows. `run_state` is `complete`, `incomplete`,
`needs_resolution`, `running` or a batch state. A run that went through a batch can keep a
state such as `expired` after its rows have been sent, so read `job_counts` and
`next_action` too. [Statuses and retries](statuses.md) explains each value.

`wait_result.outcome` is `collected`, `terminal_failure`, `timeout`, `unresolved`,
`permanent_failure` or `no_batch`. `unresolved` means that waiting longer cannot help: read `note`
and the batch state. `reconciliation.reconciled` is true when at least one
check of the batch succeeded during the command. It does not mean the batch finished.

## Errors

An `error` record has `code` and `message`. It may have `details`, `next_steps`,
`error_context` (`category`, `why`, `next_steps`) and `operational_error`. A step in
`next_steps` can contain the words `PROJECT` and `RUN` for you to fill in.

| `code` | When |
| --- | --- |
| `invalid_request` | The request is not allowed, or permission is missing. |
| `missing_key` | No key is set for a recipe. |
| `needs_terminal` | A guided command was run without a terminal. `run resolve` gives `invalid_request` instead. |
| `partial_export_required` | Rows are pending or failed and `--allow-partial` was not given. |
| `active_or_uncertain_batch` | A Gemini batch holds the rows. |
| `ambiguous_run` | A label matches several runs. |
| `provider_failure` | A call to the provider failed the whole command. |
| `project_not_found`, `project_already_exists` | Project name. |
| `recipe_not_found`, `recipe_already_exists` | Recipe name. |
| `run_not_found` | Run name or label. |
| `sample_set_not_found`, `sample_set_already_exists` | Sample set name. |
| `interrupted` | A second Ctrl-C ended a run, or Ctrl-C stopped a batch submission. |
| `unexpected_error` | Something GenMaster did not plan for. |

A failed row is not an error record. It is a `job_failed` progress record and a count in
the result. [Errors and fixes](errors.md) covers the messages.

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
| `project`, `run`, `job`, `attempt`, `job_ids` | What it happened to. Unknown ones are null. |
| `required_permission` | `--abandon-batch --yes` when abandoning is the way on. Otherwise null. |
| `operation`, `batch_state` | What GenMaster was doing, when known. |
| `provider_error_type`, `provider_status_code`, `provider_retry_after` | The provider's error class, HTTP status and requested delay, when available. |

`response_received` means the provider replied. It does not mean the answer was finished or
billed. `resend_safe` means there is evidence that no generation request was made.
`bounded_retry` marks a reply that GenMaster retries a limited number of times, which may
still be billed.

## Exit statuses

| Status | Meaning |
| --- | --- |
| `0` | The command did its job. Rows may still have failed. |
| `1` | The command failed, or was cancelled by a second Ctrl-C or at a prompt. |
| `1` | `run batch-collect` could not get the answers. See below. |
| `2` | The command line was wrong, such as an unknown option or a missing argument. |
| `130` | Ctrl-C during `run batch-collect --wait`. |

Status `0` also covers a dry run, a run stopped by the first Ctrl-C or `SIGTERM`, a batch
that failed to submit, and answering no at a prompt. It is never proof that rows succeeded.

`run batch-collect --wait` exits 0 only when `wait_result.outcome` is `collected`. Without
`--wait`, it also exits 0 when the batch has not ended. In every other case it exits 1, and it
still prints its `result` record.

## Export files

`run export` writes `RUN-export-DATE-TIME.EXT` in the run's `exports` folder, with the time
in UTC. It never overwrites a file, and only your user account can read it. It has one row
per exported row, in the order of your data. It holds the chosen columns of your data and
of the answer, and no ID, status or error column of its own.

With no schema, the answer column is `response_text`. With a schema, there is one column for each
top-level property. A run with several recipes has every recipe's columns, the default recipe's
first. A row leaves the other recipes' columns empty. To choose columns, and for which rows are
left out and what can be lost, see [Export and join answers](../how-to/export.md).

| | XLSX | CSV | JSONL |
| --- | --- | --- | --- |
| Shape | One sheet, `Results` | One heading line, comma separated | One object per line, keyed by heading |
| Your data | Text cells | Text | Strings |
| Numbers | Number cells | Digits | Numbers |
| True and false | Boolean cells | `True`, `False` | `true`, `false` |
| Null | Empty cell | Empty | `null` |
| Lists and objects | JSON text, keys sorted | JSON text, keys sorted | JSON, order as answered |
| Property missing from an answer | Empty cell | Empty | `""` |

XLSX headings are bold, and your columns and the answer columns have different fill
colours. The first row is frozen, a filter is set and text wraps. No cell is stored as a
formula. CSV is UTF-8 without a byte order mark, with CRLF line ends. JSONL is UTF-8 and
has no `protocol` record around each line. It refuses two columns with the same heading.
