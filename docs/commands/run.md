# Run commands

A run is one execution of a recipe over the rows of a project. For the everyday job, see [Preview,
run and resume](../how-to/run.md). For failures, see [Deal with failed
rows](../how-to/failures.md).

Only `run apply`, `run start`, `run one-shot`, `run resume` and `run resolve` can send data for new
answers, and each needs approval. `run batch-collect` contacts Google to fetch results. The other
commands work on local files.

Where a command takes `RUN`, give the run's name or its label. A label shared by two runs is
refused.

## genmaster run apply

<!-- cli: genmaster run apply -->

```text
genmaster run apply [OPTIONS]
```

| Option | What it does |
| --- | --- |
| `--id ID` | Saved preview ID in this workspace. **Required.** |
| `--yes` | Approve the saved intent and data transfer. |
| `--dry-run` | Recheck without saving or consuming. |

<!-- /cli -->

Runs the preview saved by `--dry-run` on `run start`, `run one-shot`, `run resume` or
`sample run`. Use the same workspace. On a terminal you can leave out `--yes` and answer the
question. Elsewhere `--yes` is required, and the line a preview prints there includes it.

GenMaster checks the data, recipe, prompt files, schema and chosen rows again, and refuses if they
changed. An ID works once. Applying it again, or previewing it with `--dry-run`, shows the run it
made and sends nothing. The contents of attached files are read when they are sent, so the preview
does not cover them.

## genmaster run start

<!-- cli: genmaster run start -->

```text
genmaster run start PROJECT [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project whose source and recipe to run. |

| Option | What it does |
| --- | --- |
| `--recipe NAME` | Recipe to run; omit to use the project default. |
| `--limit N` | Bound this invocation to at most N jobs; not with `--batch`. |
| `--batch` | Use Gemini's asynchronous batch API for every row; collect results with run batch-collect. |
| `--yes` | Grant permission to execute provider requests; required headlessly. |
| `--dry-run` | Save a local preview without writing run artifacts or spending. |
| `--show-row ROW` | Also show the finished request for one row, by its number: all the text, the files and the schema. It prints your data and is never saved in the preview. |

<!-- /cli -->

Creates a run named `RECIPE-production-DATE-TIME`, with the time in UTC. Without `--recipe`, it
uses the project's default recipe, or the most recently created one. `--limit N` sends the first N
rows and keeps the rest pending in the same run.

A run copies the rows and the recipe, so later edits do not change it. `--yes` without a saved
preview has no protection against running twice. A run started in the same second as another of its
recipe gets `-2` at the end of its name.

## genmaster run one-shot

<!-- cli: genmaster run one-shot -->

```text
genmaster run one-shot [OPTIONS]
```

| Option | What it does |
| --- | --- |
| `--data CSV` | CSV source to run; normal project/run artifacts are still created. **Required.** |
| `--recipe-name NAME` | Name for the generated recipe. **Required.** |
| `--prompt-mode MODE` | Prompt assembly: default uses instructions plus optional suffix; customized uses a user template, and optionally an instruction template, with {field} placeholders. One of `default`, `customized`. **Required.** |
| `--prompt-instructions FILE` | Literal instructions required in default; optional instruction template in customized. |
| `--prompt-user FILE` | Optional literal suffix in default; required complete user template in customized. |
| `--field COLUMN` | Repeatable CSV field included in the generated prompt; omit for no selected fields. |
| `--attachment-field COLUMN` | Repeatable CSV column containing an attachment path; blank cells mean no attachment. |
| `--provider-options-field COLUMN` | CSV column whose cells hold a JSON object of per-row provider extras; supported on normal runs of all three formats. Gemini batch refuses it. |
| `--structured-output` / `--no-structured-output` | Validate responses against `--schema`; schema is required when enabled. Default: `--no-structured-output`. |
| `--schema PATH` | JSON schema file for structured output. |
| `--schema-mode MODE` | Send the schema in the provider request or append it to the prompt instructions; prompt mode requires structured output. One of `schema-in-request`, `schema-in-prompt`. Default: `schema-in-request`. |
| `--api-format FORMAT` | Request format GenMaster sends: gemini (Google Gemini API), openai-responses (OpenAI Responses format), or openai-chat (OpenAI Chat Completions format). Both OpenAI formats work at OpenAI or any endpoint that documents the selected format. A provider whose documentation says to use the OpenAI SDK with its own base URL accepts one of the OpenAI formats; check which, and which fields it supports. One of `gemini`, `openai-responses`, `openai-chat`. Default: `gemini`. |
| `--model MODEL` | Model name sent to the provider. Defaults to gemini-3.8-flash for gemini; required otherwise. |
| `--base-url URL` | Custom provider base URL where supported, including Gemini proxies. |
| `--api-key-env ENV_VAR` | Environment variable that holds the provider API key; required, and the value is never printed or saved. |
| `--max-output-tokens N` | Sets max_tokens (openai-chat) or max_output_tokens (openai-responses, gemini). For another spelling, leave the curated setting unset and use generation.extra_body. Must be >= 1. |
| `--thinking-level LEVEL` | Sets reasoning_effort (openai-chat), reasoning.effort (openai-responses) or thinking_level (gemini). Accepted values, and whether the field is used, depend on your provider and model. Omit to use the model default; the literal 'none' is sent as a value, not treated as omission. |
| `--media-resolution LEVEL` | Resolution for Gemini image, video and PDF attachments (e.g. low, medium, high, ultra_high). Omit to use the model default. |
| `--concurrency N` | Maximum simultaneous requests; must be >= 1. Default: `5`. |
| `--retry-count N` | Additional automatic calls when transport proves nothing was sent, after 429, or after 503 with usable Retry-After; one shared budget across eligible causes. Must be >= 0. Default: `3`. |
| `--extra-body JSON` | Repeatable JSON object of provider extras; duplicate top-level keys refuse. On update, replaces saved extras; {} clears them; omission preserves them. |
| `--extra-body-file PATH` | Repeatable JSON-object file imported at authoring; combines with `--extra-body` without duplicate top-level keys. Update replaces saved extras; {} clears them. |
| `--strict-schema` / `--no-strict-schema` | Request strict schema enforcement; only relevant to structured output. Default: `--no-strict-schema`. |
| `--limit N` | Send the first N source rows; freeze all rows and leave the rest pending. Not with `--batch`. |
| `--batch` | Use Gemini's asynchronous batch API; requires no media resolution. Collect with run batch-collect. |
| `--yes` | Grant permission to execute provider requests; required headlessly. |
| `--dry-run` | Save a local preview without writing run artifacts or spending. |
| `--show-row ROW` | Also show the finished request for one row, by its number: all the text, the files and the schema. It prints your data and is never saved in the preview. |

<!-- /cli -->

Takes a CSV and recipe settings in one command. It creates a new project named
`project-DATE-TIME`, a recipe and a run. The preview creates nothing.

`--recipe-name` here differs from `--recipe` on `run start`. `--recipe` selects a recipe that
exists. `--recipe-name` names the recipe this command creates. The key named by `--api-key-env`
must be in your shell, because the project does not exist yet.

## genmaster run list

<!-- cli: genmaster run list -->

```text
genmaster run list PROJECT
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project whose production runs to list. |

<!-- /cli -->

Shows every run of the project except sample runs, with its label, state, next action and the
tokens your provider reported.

## genmaster run status

<!-- cli: genmaster run status -->

```text
genmaster run status PROJECT RUN [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the run. |
| `RUN` | Run name or unique label. |

| Option | What it does |
| --- | --- |
| `--watch` | Redraw local status every second until Ctrl-C; needs a terminal. |

<!-- /cli -->

Shows the run's state, the rows by status, whether a command is sending it and how much is ready to
export. It contacts no provider. [Statuses and retries](../reference/statuses.md) defines the
states. It reads a sample run by its full name.

`--watch` redraws every second until Ctrl-C, even after the run ends. It is refused where there is
no terminal to draw on.

## genmaster run batch-collect

<!-- cli: genmaster run batch-collect -->

```text
genmaster run batch-collect PROJECT RUN [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the run. |
| `RUN` | Run name or unique label. |

| Option | What it does |
| --- | --- |
| `--wait` | Poll until the batch is collected, ends or needs your attention. Exits 0 only when it was collected. |
| `--timeout-minutes MINUTES` | Bound `--wait` polling to this many minutes; timeout retains provider ownership. Omit for unbounded waiting. An in-flight SDK call uses its transport timeout. |

<!-- /cli -->

Asks Google for the results of a [Gemini batch](../how-to/batch.md) run and saves them. With
`--wait` it keeps asking until the batch ends or the time limit passes. See that page for the
states and exit status.

## genmaster run inspect

<!-- cli: genmaster run inspect -->

```text
genmaster run inspect PROJECT RUN [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the run. |
| `RUN` | Run name or unique label. |

| Option | What it does |
| --- | --- |
| `--job JOB` | Inspect one job id instead of the whole run. |
| `--answers` | Show answers beside their rows instead: the first 20, or one in full with `--job`. JSONL has every row. It prints your data. |

<!-- /cli -->

Without `--job`, shows the run and lists the rows that need attention. With `--job`, shows each
attempt of one row, including whether it was possibly billed. It changes nothing.

`--answers` shows answers instead: how often each value occurs, then a card for each of the first 20
rows that were sent, with the start of each column the recipe uses. Add `--job` for one row and its
answer in full. A row without a usable answer shows its status, and with `--job` the text that came
back. It reads production and sample runs, sends nothing and costs nothing.

## genmaster run resume

<!-- cli: genmaster run resume -->

```text
genmaster run resume PROJECT RUN [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the run. |
| `RUN` | Run name or unique label. |

| Option | What it does |
| --- | --- |
| `--scope SCOPE` | Select unresolved work: unfinished or pending. Resolved jobs require `--rerun-resolved`. One of `unfinished`, `pending`. Default: `unfinished`. |
| `--limit N` | Bound this invocation to at most N jobs. |
| `--job JOB` | Repeatable job id; narrows the selection to these jobs. `--scope` still applies. |
| `--rerun-resolved` | Also replay completed, accepted, or skipped jobs, whatever the scope; can bill again. Execution still requires `--yes`. |
| `--abandon-batch` | Abandon and authorize re-spend with `--yes`. For submission_unknown, attest in the provider console that no live batch has this display name. For collection_failed, attest that provider work succeeded and you abandon its results and pay again. |
| `--yes` | Grant permission to execute provider requests; required headlessly. |
| `--dry-run` | Save a local resume preview without writing attempts or spending. |
| `--show-row ROW` | Also show the finished request for one row, by its number: all the text, the files and the schema. It prints your data and is never saved in the preview. |

<!-- /cli -->

Sends more of an existing run, with the recipe copied into that run. [Statuses and
retries](../reference/statuses.md#what-a-resume-selects) says which rows each option selects.

> [!IMPORTANT]
> Failed rows are selected by default and can cost money again. `--rerun-resolved` also adds
> completed, accepted and skipped rows.

A run made under older rules for model settings refuses to send. The message names the parameter
contract version and begins `was frozen under parameter contract`. You can still inspect and export
it. To send rows, start a new run from the recipe.

## genmaster run accept

<!-- cli: genmaster run accept -->

```text
genmaster run accept PROJECT RUN JOB ATTEMPT [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the run. |
| `RUN` | Run name or unique label. |
| `JOB` | Job id whose attempt to select. |
| `ATTEMPT` | Immutable attempt id to select. |

| Option | What it does |
| --- | --- |
| `--reason TEXT` | Operator reason recorded with the selection. **Required.** |

<!-- /cli -->

Makes one attempt the chosen answer for a job. It sends nothing. A reason is required, and you
should write one that is not empty. [Deal with failed
rows](../how-to/failures.md#choose-a-different-answer) says which attempts can be accepted.

## genmaster run skip

<!-- cli: genmaster run skip -->

```text
genmaster run skip PROJECT RUN JOB [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the run. |
| `RUN` | Run name or unique label. |
| `JOB` | Job id to skip. |

| Option | What it does |
| --- | --- |
| `--reason TEXT` | Operator reason recorded for the skipped job. **Required.** |

<!-- /cli -->

Leaves a job out of the run and its export. It acts at once, even on a completed job. Always give
a reason that is not empty. If the job has an answer you can accept, the skip prints the `run
accept` command that brings it back at no cost. See [Deal with failed
rows](../how-to/failures.md#leave-a-row-out).

## genmaster run export

<!-- cli: genmaster run export -->

```text
genmaster run export PROJECT RUN [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the run. |
| `RUN` | Run name or unique label. |

| Option | What it does |
| --- | --- |
| `--format FORMAT` | Export artifact format; selection and readiness rules are the same for all formats. One of `xlsx`, `csv`, `jsonl`. Default: `xlsx`. |
| `--allow-partial` | Export while rows are pending or failed, leaving them out. Without it, a terminal asks and a script is refused. |
| `--source-column COLUMN` | Repeatable source column to include. |
| `--generated-column COLUMN` | Repeatable generated column to include. |
| `--column-order COLUMN` | Repeatable output column order. |
| `--display-name COLUMN=NAME` | Repeatable output header rename in COLUMN=NAME form. |
| `--save-override` | Save these selections for later exports of this run only. |

<!-- /cli -->

Writes the answers beside your source columns into a new file under the run's `exports/` folder.
If some rows have no answer, it asks at a terminal whether to export the ones that do. A script has
to add `--allow-partial`.
[Export and join answers](../how-to/export.md) covers formats and columns.

## genmaster run label

<!-- cli: genmaster run label -->

```text
genmaster run label PROJECT RUN LABEL
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the run. |
| `RUN` | Run name to label. |
| `LABEL` | Human-readable label; duplicates are allowed. |

<!-- /cli -->

Gives a run a short name you can use in other commands. Spaces at either end are removed, an empty
label clears it, and two runs can share one label. Sample runs cannot be labelled. While the run is
sending, the command waits ten seconds and then fails.

## genmaster run stop

<!-- cli: genmaster run stop -->

```text
genmaster run stop PROJECT RUN
```

| Argument | What it is |
| --- | --- |
| `PROJECT` |  |
| `RUN` |  |

<!-- /cli -->

Asks the command that is sending a run, in another terminal or in the background, to stop. It works
like one Ctrl-C and waits for the requests already sent. It prints `Stopped no` if nothing holds
the run. It acts on production runs only and does not cancel a Gemini batch at Google.

## genmaster run resolve

<!-- cli: genmaster run resolve -->

```text
genmaster run resolve PROJECT [RUN]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the run to resolve. |
| `RUN` | Optional run name or unique label; omit to choose from production runs. Optional. |

<!-- /cli -->

A guided way to work through pending and failed rows. It needs a person at a terminal. Without
`RUN` it asks you to choose one.
