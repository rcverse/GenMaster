# `genmaster run`

A run is one execution of a recipe over the rows of a project. These commands start, read, continue
and export runs. For the job in order, see [Try a few rows](../how-to/try.md) and [Run the
rest](../how-to/run.md).

Where a command takes `<run>`, give the run's name or its label. A label shared by two runs is
refused.

A command exits with status 0 when it did what you asked, and with 1 when it was refused or could
not finish. A failed row does not change the exit status. [Exit
statuses](../reference/output.md#exit-statuses) has the exceptions.

## `genmaster run start`

Starts a new run: sends some or all of a project's rows through a recipe.

<!-- cli: genmaster run start -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| Yes, the rows it selects, after approval. With `--dry-run`, no. | Yes. | A run folder. With `--dry-run`, only a saved preview. | Yes. |

```text
genmaster run start <project> [OPTIONS]
```

```bash
genmaster run start <project> --recipe <recipe> --limit 4 --dry-run
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project whose source and recipe to run. |

| Option | What it does |
| --- | --- |
| `--recipe <name>` | Recipe to run. Without it, the project's default recipe, or the newest if no default is set. |
| `--limit <n>` | Bound this invocation to at most N jobs; not with `--batch`. |
| `--batch` | Use Gemini's asynchronous batch API for every row; collect results with run batch-collect. Exits 1 if the batch is refused or may not have arrived. |
| `--yes` | Grant permission to execute provider requests; required headlessly. |
| `--dry-run` | Save a local preview without writing run artifacts or spending. |
| `--show-row <row>` | Also show the finished request for one row, by its number: all the text, the files and the schema. It prints your data and is never saved in the preview. |

<!-- /cli -->

**Result.** A run named `<recipe>-production-<date>-<time>`, with the time in UTC. A run started in the
same second as another of its recipe gets `-2` at the end of its name. The run copies the rows and
the recipe, so later edits do not change it.

Without `--recipe`, it uses the project's default recipe, or the most recently created one.
`--limit <n>` sends the first `<n>` rows and keeps the rest pending in the same run.

> [!IMPORTANT]
> `--yes` without a saved preview has no protection against running twice. Preview with `--dry-run`
> and apply the ID instead.

See also: [Try a few rows](../how-to/try.md), [`run apply`](#genmaster-run-apply), [`run
resume`](#genmaster-run-resume), [Use Gemini batch](../how-to/batch.md) for `--batch`.

## `genmaster run apply`

Carries out the preview that a `--dry-run` saved, exactly as it was shown.

<!-- cli: genmaster run apply -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| Yes, the rows in the preview, after approval. With `--dry-run`, no. | Yes. | The run or attempts in the preview, and a record that it was applied. With `--dry-run`, nothing. | Yes. |

```text
genmaster run apply [OPTIONS]
```

```bash
genmaster run apply --id <plan-id> --yes
```

| Option | What it does |
| --- | --- |
| `--id <id>` | Saved preview ID in this workspace. **Required.** |
| `--yes` | Approve the saved intent and data transfer. |
| `--dry-run` | Check a saved preview again, or see what it already did. Sends and saves nothing. |

<!-- /cli -->

**Result.** The run, or the resumed rows, that the preview described. `<plan-id>` is what the preview
printed after `--id`. It can come from `run start`, `run one-shot`, `run resume` or `sample run`.
Use the same workspace.

On a terminal you can leave out `--yes` and answer the question, except for a preview that
abandons a batch. Elsewhere `--yes` is required, and
the line a preview prints there includes it.

GenMaster checks the data, recipe, prompt files, schema and chosen rows again, and refuses if they
changed. An ID works once. Applying it again, or previewing it with `--dry-run`, shows the run it
made and sends nothing. The contents of attached files are read when they are sent, so the preview
does not cover them.

See also: [Try a few rows](../how-to/try.md#approve), [Files and run
records](../reference/files.md) for where previews are kept.

## `genmaster run inspect`

Reads a run: which rows need attention, every attempt of one row, or the responses.

<!-- cli: genmaster run inspect -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Nothing. | Yes. |

```text
genmaster run inspect <project> <run> [OPTIONS]
```

```bash
genmaster run inspect <project> <run> --answers
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project containing the run. |
| `<run>` | Run name or unique label. |

| Option | What it does |
| --- | --- |
| `--job <job>` | Inspect one job id instead of the whole run. |
| `--answers` | Show responses beside their rows instead: the first 20, or one in full with `--job`. JSONL has every row that was sent. It prints your data. |
| `--source-column <column>` | Repeatable source column to show, with `--answers` or `--job`. Without it, every column is shown. A response or an error can still quote the others. |

<!-- /cli -->

**Result.** Without `--job`, the run and the rows that need attention. With `--job`, each attempt
of one row, including whether it was possibly billed.

With `--answers`, how often each value occurs, then a card for each of the first 20 rows that were
sent, with the start of each column the recipe uses. Rows that GenMaster never began to send for a
response are left out and counted below the cards. Add `--job` for one row and its response in full. A row without a chosen response shows
its status, and with `--job` the text that came back.

`--source-column` chooses which of your columns are shown, with `--answers` or `--job`. A response or an
error is shown as it is, so it can quote a column you did not name.

It reads production and sample runs.

See also: [Read the responses](../how-to/try.md#read-the-responses), [Deal with failed
rows](../how-to/failures.md).

## `genmaster run status`

Shows one run's state, without contacting your provider.

<!-- cli: genmaster run status -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Nothing. | Yes. |

```text
genmaster run status <project> <run> [OPTIONS]
```

```bash
genmaster run status <project> <run>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project containing the run. |
| `<run>` | Run name or unique label. |

| Option | What it does |
| --- | --- |
| `--watch` | Redraw local status every second until Ctrl-C; needs a terminal. |

<!-- /cli -->

**Result.** The run's state, the rows by status, whether a command is sending it and how much is
ready to export. It reads a sample run by its full name.

`--watch` redraws every second until Ctrl-C, even after the run ends. It is refused where there is
no terminal to draw on.

See also: [Statuses and retries](../reference/statuses.md) for what each state means.

## `genmaster run list`

Lists every run of a project except its sample runs.

<!-- cli: genmaster run list -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Nothing. | Yes. |

```text
genmaster run list <project>
```

```bash
genmaster run list <project>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project whose production runs to list. |

<!-- /cli -->

**Result.** For each run: its label, state, next action and the tokens your provider reported.

See also: [`run status`](#genmaster-run-status) for one run.

## `genmaster run label`

Gives a run a short name that you can use in other commands.

<!-- cli: genmaster run label -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | The label, into the run. | Yes. |

```text
genmaster run label <project> <run> <label>
```

```bash
genmaster run label <project> <run> <label>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project containing the run. |
| `<run>` | Run name to label. |
| `<label>` | Human-readable label; duplicates are allowed. |

<!-- /cli -->

**Result.** Spaces at either end are removed, an empty label clears it, and two runs can share one
label. Sample runs cannot be labelled. While the run is sending, the command waits ten seconds and
then fails.

## `genmaster run resume`

Sends more of an existing run, with the recipe that was copied into that run.

<!-- cli: genmaster run resume -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| Yes, the rows it selects, after approval. With `--dry-run`, no. | Yes. | New attempts, into the same run. With `--dry-run`, only a saved preview. | Yes. |

```text
genmaster run resume <project> <run> [OPTIONS]
```

```bash
genmaster run resume <project> <run> --scope pending --dry-run
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project containing the run. |
| `<run>` | Run name or unique label. |

| What to run | What it does |
| --- | --- |
| `--scope <scope>` | Select unresolved work: unfinished or pending. Resolved jobs require `--rerun-resolved`. One of `unfinished`, `pending`. Default: `unfinished`. |
| `--limit <n>` | Bound this invocation to at most N jobs. |
| `--job <job>` | Repeatable job id; narrows the selection to these jobs. `--scope` still applies. |
| `--rerun-resolved` | Also replay completed, accepted, or skipped jobs, whatever the scope; can bill again. Execution still requires `--yes`. |
| `--abandon-batch` | Give up a Gemini batch that GenMaster cannot confirm, find or collect, so that its rows can be sent and paid for again. The preview shows the statement you agree to, and sending needs `--yes`. If the submission was never confirmed, first check in Google's console that no batch has the name the preview shows. |

| Pace and retries | What it does |
| --- | --- |
| `--timeout-seconds <n>` | How long this resume waits for each response, in seconds; omit to wait as long as the run's recipe says. The run keeps its recipe. |

| Preview and permission | What it does |
| --- | --- |
| `--yes` | Grant permission to execute provider requests; required headlessly. |
| `--dry-run` | Save a local resume preview without writing attempts or spending. |
| `--show-row <row>` | Also show the finished request for one row, by its number: all the text, the files and the schema. It prints your data and is never saved in the preview. |

<!-- /cli -->

**Result.** New attempts in the same run. Without options it selects pending rows and failed rows.
[What a resume selects](../reference/statuses.md#what-a-resume-selects) says which rows each option
selects.

> [!IMPORTANT]
> Failed rows are selected by default and can cost money again. `--rerun-resolved` also adds
> completed, accepted and skipped rows.

A run made under older rules for model settings refuses to send. The message begins
`Run '<name>' was frozen under parameter contract` and gives the version. You can still inspect and
export it. To send rows, start a new run from the recipe.

See also: [Run the rest](../how-to/run.md), [Deal with failed rows](../how-to/failures.md).

## `genmaster run stop`

Stops a run that another terminal, or the background, is sending. It works like one Ctrl-C.

<!-- cli: genmaster run stop -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | A short-lived request to stop. The terminal that is sending saves the responses. | Yes. |

```text
genmaster run stop <project> <run>
```

```bash
genmaster run stop <project> <run>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project containing the run. |
| `<run>` | Run name or unique label. |

<!-- /cli -->

**Result.** It waits for the requests already sent, whose responses are saved. The other rows stay
pending. It prints `Stopped no` if nothing holds the run. When a sample run compares several recipes,
stopping the run that is sending ends them all. It does not cancel a Gemini batch at Google.

See also: [Stop safely](../how-to/run.md#stop-safely).

## `genmaster run resolve`

Guides you through a run's pending and failed rows, one question at a time.

<!-- cli: genmaster run resolve -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| Only if you choose to send a row again, after approval. | Only if you choose to send a row again. | Your choices, any new attempts and, if you ask, an export. | No. It asks questions at a terminal. |

```text
genmaster run resolve <project> [<run>]
```

```bash
genmaster run resolve <project> <run>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project containing the run to resolve. |
| `<run>` | Optional run name or unique label; omit to choose from production runs. Optional. |

<!-- /cli -->

**Result.** The rows you settled. It needs a person at a terminal. Without `<run>` it asks you to
choose one. While another command is sending the run, it says so and changes nothing.

See also: [Deal with failed rows](../how-to/failures.md).

## `genmaster run accept`

Makes one attempt the chosen response for a row.

<!-- cli: genmaster run accept -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Your choice and reason, into the run. | Yes. |

```text
genmaster run accept <project> <run> <job> <attempt> [OPTIONS]
```

```bash
genmaster run accept <project> <run> <job> <attempt> --reason "<why>"
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project containing the run. |
| `<run>` | Run name or unique label. |
| `<job>` | Job id whose attempt to select. |
| `<attempt>` | Immutable attempt id to select. |

| Option | What it does |
| --- | --- |
| `--reason <text>` | Operator reason recorded with the selection. **Required.** |

<!-- /cli -->

**Result.** The row counts as resolved and its chosen response is exported. A reason is required,
and you should write one that is not empty. `run inspect --job` shows the attempt IDs.

See also: [Choose a different response](../how-to/failures.md#choose-a-different-response) for which
attempts can be accepted.

## `genmaster run skip`

Leaves a row out of the run. The export keeps the row, without a response.

<!-- cli: genmaster run skip -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Your choice and reason, into the run. | Yes. |

```text
genmaster run skip <project> <run> <job> [OPTIONS]
```

```bash
genmaster run skip <project> <run> <job> --reason "<why>"
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project containing the run. |
| `<run>` | Run name or unique label. |
| `<job>` | Job id to skip. |

| Option | What it does |
| --- | --- |
| `--reason <text>` | Operator reason recorded for the skipped job. **Required.** |

<!-- /cli -->

**Result.** It acts at once, even on a completed row. Always give a reason that is not empty. If
the row has a response you can accept, the skip prints the `run accept` command that brings it back
at no cost.

See also: [Leave a row out](../how-to/failures.md#leave-a-row-out).

## `genmaster run export`

Writes the responses beside your source columns into a new file.

<!-- cli: genmaster run export -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | A new file in the run's `exports/` folder. With `--save-override`, also the column choices, into the run. | Yes. |

```text
genmaster run export <project> <run> [OPTIONS]
```

```bash
genmaster run export <project> <run>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project containing the run. |
| `<run>` | Run name or unique label. |

| Export | What it does |
| --- | --- |
| `--format <format>` | Export artifact format; selection and readiness rules are the same for all formats. Text that begins like a formula is safe to open in xlsx, and csv leaves it to the spreadsheet. One of `xlsx`, `csv`, `jsonl`. Default: `xlsx`. |
| `--allow-partial` | Export while rows are pending or failed; the file says so on each of them. Without it, a terminal asks and a script is refused. |
| `--answered-only` | Write only the rows that have a response, and no genmaster_status column. |
| `--source-column <column>` | Repeatable source column to include. |
| `--generated-column <column>` | Repeatable generated column to include. |
| `--column-order <column>` | Repeatable output column order. |
| `--display-name <column=name>` | Repeatable output header rename in COLUMN=NAME form. |
| `--save-override` | Save these selections for later exports of this run only. |

<!-- /cli -->

**Result.** The path of the new file, in the run's `exports/` folder, and how many rows it has with and
without a response. If a row that is not skipped has no response to use, it asks at a terminal whether to export. A script has to
add `--allow-partial`.

See also: [Export the responses](../how-to/export.md) for formats and columns.

## `genmaster run one-shot`

Takes an Excel or CSV file and recipe settings in one command, and makes a project, a recipe and a run from them.

<!-- cli: genmaster run one-shot -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| Yes, the rows it selects, after approval. With `--dry-run`, no. | Yes. | A project, a recipe and a run. With `--dry-run`, only a saved preview. | Yes. |

```text
genmaster run one-shot [OPTIONS]
```

```bash
genmaster run one-shot --data <file.csv> --recipe-name <recipe> --prompt-mode default \
  --prompt-instructions <prompt.txt> --field <column> \
  --api-key-env GEMINI_API_KEY --limit 2 --dry-run
```

| What to run | What it does |
| --- | --- |
| `--recipe-name <name>` | Name for the generated recipe. **Required.** |
| `--limit <n>` | Send the first N source rows; freeze all rows and leave the rest pending. Not with `--batch`. |
| `--batch` | Use Gemini's asynchronous batch API; requires no media resolution. Collect with run batch-collect. Exits 1 if the batch is refused or may not have arrived. |

| Prompt | What it does |
| --- | --- |
| `--prompt-mode <mode>` | How each request is built: default sends the prompt, then the row's columns and an optional suffix; customized sends a user prompt with {column} placeholders, and optionally a system prompt. One of `default`, `customized`. **Required.** |
| `--prompt-instructions <file>` | Prompt file. Required in default, where it is sent as written. In customized, the optional system prompt, with {column} placeholders. |
| `--prompt-user <file>` | Optional literal suffix in default; required complete user prompt in customized. |

| Data | What it does |
| --- | --- |
| `--data <file>` | Excel (.xlsx) or CSV file to run; normal project/run artifacts are still created. **Required.** |
| `--sheet <name>` | Which sheet of an .xlsx file to use. Needed when several hold data; a terminal asks and a script is refused. |
| `--field <column>` | Repeatable CSV column to send with each row; omit to send none. |
| `--attachment-field <column>` | Repeatable CSV column containing an attachment path; blank cells mean no attachment. |
| `--provider-options-field <column>` | CSV column whose cells hold a JSON object of extra settings for that row; supported on normal runs of all three formats. Gemini batch refuses it. |

| Response | What it does |
| --- | --- |
| `--structured-output` / `--no-structured-output` | Validate responses against `--schema`; schema is required when enabled. Default: `--no-structured-output`. |
| `--schema <path>` | JSON schema file for structured output. |
| `--schema-mode <mode>` | Send the schema in the provider request or append it to the prompt; schema-in-prompt requires structured output. One of `schema-in-request`, `schema-in-prompt`. Default: `schema-in-request`. |
| `--strict-schema` / `--no-strict-schema` | Request strict schema enforcement; only relevant to structured output. Default: `--no-strict-schema`. |

| Provider | What it does |
| --- | --- |
| `--api-format <format>` | Request format GenMaster sends: gemini (Google Gemini API), openai-responses (OpenAI Responses format), or openai-chat (OpenAI Chat Completions format). Both OpenAI formats work at OpenAI or any endpoint that documents the selected format. A provider whose documentation says to use the OpenAI SDK with its own base URL accepts one of the OpenAI formats; check which, and which fields it supports. One of `gemini`, `openai-responses`, `openai-chat`. Default: `gemini`. |
| `--model <model>` | Model name sent to the provider. Defaults to gemini-3.8-flash for gemini; required otherwise. |
| `--base-url <url>` | Custom provider base URL where supported, including Gemini proxies. |
| `--api-key-env <env-var>` | Name of the environment variable that holds your API key, such as GEMINI_API_KEY. Give the name, never the key itself. Required, except when `--base-url` is on this computer. |
| `--max-output-tokens <n>` | Sets max_tokens (openai-chat) or max_output_tokens (openai-responses, gemini). For another spelling, leave the curated setting unset and use generation.extra_body. Must be >= 1. |
| `--thinking-level <level>` | Sets reasoning_effort (openai-chat), reasoning.effort (openai-responses) or thinking_level (gemini). Accepted values, and whether the field is used, depend on your provider and model. Omit to use the model default; the literal 'none' is sent as a value, not treated as omission. |
| `--media-resolution <level>` | Resolution for Gemini image, video and PDF attachments (e.g. low, medium, high, ultra_high). Omit to use the model default. |
| `--extra-body <json>` | Repeatable JSON object of extra settings for your provider, passed on as written; duplicate top-level keys refuse. |
| `--extra-body-file <path>` | Repeatable JSON-object file imported at authoring; combines with `--extra-body` without duplicate top-level keys. |

| Pace and retries | What it does |
| --- | --- |
| `--concurrency <n>` | Maximum simultaneous requests; must be >= 1. Default: `5`. |
| `--retry-count <n>` | Additional automatic calls when transport proves nothing was sent, after 429, or after 503 with usable Retry-After; one shared budget across eligible causes. Must be >= 0. Default: `3`. |
| `--timeout-seconds <n>` | How long GenMaster waits for each response, in seconds, from 1 to 86400. A slow service tier can need 900 or more. Never sent to the provider, and not used by Gemini batch. Default: `120`. |

| Preview and permission | What it does |
| --- | --- |
| `--yes` | Grant permission to execute provider requests; required headlessly. |
| `--dry-run` | Save a local preview without writing run artifacts or spending. |
| `--show-row <row>` | Also show the finished request for one row, by its number: all the text, the files and the schema. It prints your data and is never saved in the preview. |

<!-- /cli -->

**Result.** A new project named `project-<date>-<time>`, a recipe and a run. The preview creates
none of them.

`--recipe-name` here differs from `--recipe` on `run start`. `--recipe` selects a recipe that
exists. `--recipe-name` names the recipe this command creates. The key named by `--api-key-env`
must be in your shell, because the project does not exist yet.

See also: [Start from a table in one command](../how-to/try.md#start-from-a-table-in-one-command).

## `genmaster run batch-collect`

Asks Google for the results of a Gemini batch run, and saves them in the run.

<!-- cli: genmaster run batch-collect -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No rows. It asks Google for the results and to delete the uploaded input files. | No, the batch was paid for when it was sent. | The responses and the state of the batch, into the run. | Yes. |

```text
genmaster run batch-collect <project> <run> [OPTIONS]
```

```bash
genmaster run batch-collect <project> <run> --wait
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project containing the run. |
| `<run>` | Run name or unique label. |

| Option | What it does |
| --- | --- |
| `--wait` | Poll until the batch is collected, ends or needs your attention. Exits 0 only when it was collected. |
| `--timeout-minutes <minutes>` | Bound `--wait` polling to this many minutes; timeout retains provider ownership. Omit for unbounded waiting. An in-flight SDK call uses its transport timeout. |

<!-- /cli -->

**Result.** With `--wait` it keeps asking until the batch ends or the time limit passes. It then
exits with 0 only when the results were collected.

See also: [Use Gemini batch](../how-to/batch.md) for the states of a batch and each exit status.
