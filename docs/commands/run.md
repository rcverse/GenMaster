# Run commands

## genmaster run apply

<!-- cli: genmaster run apply -->

```text
genmaster run apply [OPTIONS]
```

| Option | Value | Default | What it does |
| --- | --- | --- | --- |
| `--id` | `PLAN_ID` | required | Saved preview ID in this workspace. |
| `--yes` |  |  | Approve the saved intent and data transfer. |
| `--dry-run` |  |  | Recheck without saving or consuming. |

<!-- /cli -->

## genmaster run start

<!-- cli: genmaster run start -->

```text
genmaster run start PROJECT [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project whose source and recipe to run. |

| Option | Value | What it does |
| --- | --- | --- |
| `--recipe` | `NAME` | Recipe to run; omit to use the project default. |
| `--limit` | `N` | Bound this invocation to at most N jobs; not with --batch. |
| `--batch` |  | Use Gemini's asynchronous batch API for every row; collect results with run batch-collect. |
| `--yes` |  | Grant permission to execute provider requests; required headlessly. |
| `--dry-run` |  | Save a local preview without writing run artifacts or spending. |

<!-- /cli -->

## genmaster run one-shot

<!-- cli: genmaster run one-shot -->

```text
genmaster run one-shot [OPTIONS]
```

| Option | Value | Default | What it does |
| --- | --- | --- | --- |
| `--data` | `CSV` | required | CSV source to run; normal project/run artifacts are still created. |
| `--recipe-name` | `NAME` | required | Name for the generated recipe. |
| `--prompt-mode` | `default` or `customized` | required | Prompt assembly: default uses instructions plus optional suffix; customized uses one template with {field} placeholders. |
| `--prompt-instructions` | `FILE` |  | Literal instructions required in default; optional instruction template in customized. |
| `--prompt-user` | `FILE` |  | Optional literal suffix in default; required complete user template in customized. |
| `--field` | `COLUMN` |  | Repeatable CSV field included in the generated prompt; omit for no selected fields. |
| `--attachment-field` | `COLUMN` |  | Repeatable CSV column containing an attachment path; blank cells mean no attachment. |
| `--provider-options-field` | `COLUMN` |  | CSV column whose cells hold a JSON object of per-row provider extras; supported on normal runs of all three formats. Gemini batch refuses it. |
| `--structured-output` / `--no-structured-output` |  | `--no-structured-output` | Validate responses against --schema; schema is required when enabled. |
| `--schema` | `PATH` |  | JSON schema file for structured output. |
| `--schema-mode` | `schema-in-request` or `schema-in-prompt` | `schema-in-request` | Send the schema in the provider request or append it to the prompt instructions; prompt mode requires structured output. |
| `--api-format` | `gemini` or `openai-responses` or `openai-chat` | `gemini` | Request format GenMaster sends: gemini (Google Gemini API), openai-responses (OpenAI Responses format), or openai-chat (OpenAI Chat Completions format). Both OpenAI formats work at OpenAI or any endpoint that documents the selected format. A provider whose documentation says to use the OpenAI SDK with its own base URL accepts one of the OpenAI formats; check which, and which fields it supports. |
| `--model` | `MODEL` |  | Model name sent to the provider. Defaults to gemini-3.8-flash for gemini; required otherwise. |
| `--base-url` | `URL` |  | Custom provider base URL where supported, including Gemini proxies. |
| `--api-key-env` | `ENV_VAR` |  | Environment variable that holds the provider API key; required, and the value is never printed or saved. |
| `--max-output-tokens` | `N` |  | Sets max_tokens (openai-chat) or max_output_tokens (openai-responses, gemini). For another spelling, leave the curated setting unset and use generation.extra_body. Must be >= 1. |
| `--thinking-level` | `LEVEL` |  | Sets reasoning_effort (openai-chat), reasoning.effort (openai-responses) or thinking_level (gemini). Accepted values, and whether the field is used, depend on your provider and model. Omit to use the model default; the literal 'none' is sent as a value, not treated as omission. |
| `--media-resolution` | `LEVEL` |  | Resolution for Gemini image, video and PDF attachments (e.g. low, medium, high, ultra_high). Omit to use the model default. |
| `--concurrency` | `N` | `5` | Maximum simultaneous requests; must be >= 1. |
| `--retry-count` | `N` | `3` | Additional automatic calls when transport proves nothing was sent, after 429, or after 503 with usable Retry-After; one shared budget across eligible causes. Must be >= 0. |
| `--extra-body` | `JSON` |  | Repeatable JSON object of provider extras; duplicate top-level keys refuse. On update, replaces saved extras; {} clears them; omission preserves them. |
| `--extra-body-file` | `PATH` |  | Repeatable JSON-object file imported at authoring; combines with --extra-body without duplicate top-level keys. Update replaces saved extras; {} clears them. |
| `--strict-schema` / `--no-strict-schema` |  | `--no-strict-schema` | Request strict schema enforcement; only relevant to structured output. |
| `--limit` | `N` |  | Send the first N source rows; freeze all rows and leave the rest pending. Not with --batch. |
| `--batch` |  |  | Use Gemini's asynchronous batch API; requires no media resolution. Collect with run batch-collect. |
| `--yes` |  |  | Grant permission to execute provider requests; required headlessly. |
| `--dry-run` |  |  | Save a local preview without writing run artifacts or spending. |

<!-- /cli -->

## genmaster run list

<!-- cli: genmaster run list -->

```text
genmaster run list PROJECT
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project whose production runs to list. |

<!-- /cli -->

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
| `--watch` | Observe local status until you quit; human terminal only. |

<!-- /cli -->

## genmaster run batch-collect

<!-- cli: genmaster run batch-collect -->

```text
genmaster run batch-collect PROJECT RUN [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the run. |
| `RUN` | Run name or unique label. |

| Option | Value | What it does |
| --- | --- | --- |
| `--wait` |  | Poll a submitted Gemini batch until it reconciles or reaches a terminal state. |
| `--timeout-minutes` | `TIMEOUT_MINUTES` | Bound --wait polling to this many minutes; timeout retains provider ownership. Omit for unbounded waiting. An in-flight SDK call uses its transport timeout. |

<!-- /cli -->

## genmaster run inspect

<!-- cli: genmaster run inspect -->

```text
genmaster run inspect PROJECT RUN [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the run. |
| `RUN` | Run name or unique label. |

| Option | Value | What it does |
| --- | --- | --- |
| `--job` | `JOB` | Inspect one job id instead of the whole run. |

<!-- /cli -->

## genmaster run resume

<!-- cli: genmaster run resume -->

```text
genmaster run resume PROJECT RUN [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the run. |
| `RUN` | Run name or unique label. |

| Option | Value | Default | What it does |
| --- | --- | --- | --- |
| `--scope` | `unfinished` or `pending` | `unfinished` | Select unresolved work: unfinished or pending. Resolved jobs require --rerun-resolved. |
| `--limit` | `N` |  | Bound this invocation to at most N jobs. |
| `--job` | `JOB` |  | Repeatable job id to target instead of the scope. |
| `--rerun-resolved` |  |  | Replay completed, accepted, or skipped jobs intentionally; can bill again. Execution still requires --yes. |
| `--abandon-batch` |  |  | Abandon and authorize re-spend with --yes. For submission_unknown, attest in the provider console that no live batch has this display name. For collection_failed, attest that provider work succeeded and you abandon its results and pay again. |
| `--yes` |  |  | Grant permission to execute provider requests; required headlessly. |
| `--dry-run` |  |  | Save a local resume preview without writing attempts or spending. |

<!-- /cli -->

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

| Option | Value | Default | What it does |
| --- | --- | --- | --- |
| `--reason` | `TEXT` | required | Operator reason recorded with the selection. |

<!-- /cli -->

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

| Option | Value | Default | What it does |
| --- | --- | --- | --- |
| `--reason` | `TEXT` | required | Operator reason recorded for the skipped job. |

<!-- /cli -->

## genmaster run export

<!-- cli: genmaster run export -->

```text
genmaster run export PROJECT RUN [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the run. |
| `RUN` | Run name or unique label. |

| Option | Value | Default | What it does |
| --- | --- | --- | --- |
| `--format` | `FORMAT` | `ExportFormat.XLSX` | Export artifact format; selection and readiness rules are the same for all formats. |
| `--allow-partial` |  |  | Grant permission to export while required jobs are incomplete or failed. |
| `--source-column` | `COLUMN` |  | Repeatable source column to include. |
| `--generated-column` | `COLUMN` |  | Repeatable generated column to include. |
| `--column-order` | `COLUMN` |  | Repeatable output column order. |
| `--display-name` | `COLUMN=NAME` |  | Repeatable output header rename in COLUMN=NAME form. |
| `--save-override` |  |  | Save these selections for later exports of this run only. |

<!-- /cli -->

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

## genmaster run stop

<!-- cli: genmaster run stop -->

```text
genmaster run stop PROJECT RUN
```

| Argument |
| --- |
| `PROJECT` |
| `RUN` |

<!-- /cli -->

## genmaster run resolve

<!-- cli: genmaster run resolve -->

```text
genmaster run resolve PROJECT [RUN]
```

| Argument | Needed | What it is |
| --- | --- | --- |
| `PROJECT` |  | Project containing the run to resolve. |
| `RUN` | optional | Optional run name or unique label; omit to choose from production runs. |

<!-- /cli -->
