# All options

Every option of every command, in alphabetical order, with the commands that take it. The options
listed under `genmaster` go before the command, as in `genmaster --output jsonl run list review`. The
others go after it.

<!-- options -->

## `--abandon-batch`

Form: `--abandon-batch`.

In [`run resume`](../commands/run.md#genmaster-run-resume): Abandon and authorize re-spend with `--yes`. For submission_unknown, attest in the provider console that no live batch has this display name. For collection_failed, attest that provider work succeeded and you abandon its results and pay again.

## `--agent`

Form: `--agent AGENT`.

In [`skill`](../commands/workspace.md#genmaster-skill): Install for one agent only: claude (a real copy in ~/.claude/skills) or agents (~/.agents/skills). Omit for ~/.agents/skills plus a ~/.claude/skills symlink. One of `claude`, `agents`.

## `--allow-partial`

Form: `--allow-partial`.

In [`run export`](../commands/run.md#genmaster-run-export): Export while rows are pending or failed, leaving them out. Without it, a terminal asks and a script is refused.

## `--answers`

Form: `--answers`.

In [`run inspect`](../commands/run.md#genmaster-run-inspect): Show answers beside their rows instead: the first 20, or one in full with `--job`. JSONL has every row. It prints your data.

## `--api-format`

Form: `--api-format FORMAT`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Request format GenMaster sends: gemini (Google Gemini API), openai-responses (OpenAI Responses format), or openai-chat (OpenAI Chat Completions format). Both OpenAI formats work at OpenAI or any endpoint that documents the selected format. A provider whose documentation says to use the OpenAI SDK with its own base URL accepts one of the OpenAI formats; check which, and which fields it supports. One of `gemini`, `openai-responses`, `openai-chat`. Default: `gemini`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Change request format: gemini (Google Gemini API), openai-responses (OpenAI Responses format), or openai-chat (OpenAI Chat Completions format). Both OpenAI formats work at OpenAI or any endpoint that documents the selected format. Choose a model and any saved routing overrides explicitly. One of `gemini`, `openai-responses`, `openai-chat`.

## `--api-key-env`

Form: `--api-key-env ENV_VAR`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Environment variable that holds the provider API key; required, and the value is never printed or saved.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Set or reaffirm the API-key variable; a recipe always names one, so there is no clear. Format changes require an explicit value.

## `--attachment-field`

Form: `--attachment-field COLUMN`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Repeatable CSV column containing an attachment path; blank cells mean no attachment.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Replace attachment-path columns, repeatable; use `--clear-attachment-fields` to clear them.

## `--base-url`

Form: `--base-url URL`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Custom provider base URL where supported, including Gemini proxies.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Set or reaffirm a custom provider base URL; choose or clear it on format changes.

## `--batch`

Form: `--batch`.

In [`run start`](../commands/run.md#genmaster-run-start): Use Gemini's asynchronous batch API for every row; collect results with run batch-collect.

In [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Use Gemini's asynchronous batch API; requires no media resolution. Collect with run batch-collect.

## `--clear-attachment-fields`

Form: `--clear-attachment-fields`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear attachment columns; cannot be combined with `--attachment-field`.

## `--clear-base-url`

Form: `--clear-base-url`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear the saved provider base URL.

## `--clear-fields`

Form: `--clear-fields`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear selected fields; cannot be combined with `--field`.

## `--clear-max-output-tokens`

Form: `--clear-max-output-tokens`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear the maximum-output-token limit.

## `--clear-media-resolution`

Form: `--clear-media-resolution`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear the media resolution.

## `--clear-prompt-instructions`

Form: `--clear-prompt-instructions`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Remove optional customized instructions; default instructions are required.

## `--clear-prompt-user`

Form: `--clear-prompt-user`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Remove the optional default user suffix.

## `--clear-provider-options-field`

Form: `--clear-provider-options-field`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear the per-row provider options column; cannot be combined with `--provider-options-field`.

## `--clear-schema`

Form: `--clear-schema`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear the saved schema; cannot be combined with `--schema`.

## `--clear-thinking-level`

Form: `--clear-thinking-level`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear the reasoning level.

## `--column`

Form: `--column COLUMN`.

In [`project create`](../commands/project.md#genmaster-project-create): Repeatable named source column. GenMaster adds id first and attachment last, so `--column` id or `--column` attachment is refused; choose exactly one source mode.

## `--column-order`

Form: `--column-order COLUMN`.

In [`project update`](../commands/project.md#genmaster-project-update): Repeatable export column order; replaces the saved order.

In [`run export`](../commands/run.md#genmaster-run-export): Repeatable output column order.

## `--concurrency`

Form: `--concurrency N`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Maximum simultaneous requests; must be >= 1. Default: `5`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Set simultaneous-request limit; must be >= 1.

## `--console-level`

Form: `--console-level LEVEL`.

In [`project update`](../commands/project.md#genmaster-project-update): Level of log lines printed to stderr: DEBUG, INFO, WARNING, or ERROR. A human run's progress display leaves them to the run log.

## `--data`

Form: `--data PATH`.

In [`project create`](../commands/project.md#genmaster-project-create): Existing CSV file or directory source; choose exactly one source mode.

In [`run one-shot`](../commands/run.md#genmaster-run-one-shot): CSV source to run; normal project/run artifacts are still created. **Required.**

## `--default-recipe`

Form: `--default-recipe RECIPE`.

In [`project update`](../commands/project.md#genmaster-project-update): Recipe used when a run omits `--recipe`.

## `--default-sample-set`

Form: `--default-sample-set SAMPLE_SET`.

In [`project update`](../commands/project.md#genmaster-project-update): Sample set used when sample run omits `--sample-set`.

## `--display-name`

Form: `--display-name COLUMN=NAME`.

In [`project update`](../commands/project.md#genmaster-project-update): Repeatable export header rename in COLUMN=NAME form.

In [`run export`](../commands/run.md#genmaster-run-export): Repeatable output header rename in COLUMN=NAME form.

## `--dry-run`

Form: `--dry-run`.

In [`skill`](../commands/workspace.md#genmaster-skill): Show what would be installed without writing anything.

In [`sample run`](../commands/sample.md#genmaster-sample-run), [`run start`](../commands/run.md#genmaster-run-start), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Save a local preview without writing run artifacts or spending.

In [`run apply`](../commands/run.md#genmaster-run-apply): Recheck without saving or consuming.

In [`run resume`](../commands/run.md#genmaster-run-resume): Save a local resume preview without writing attempts or spending.

## `--empty-source`

Form: `--empty-source`.

In [`project create`](../commands/project.md#genmaster-project-create): Create an empty source with only the generated id and attachment columns; choose one source mode.

## `--extra-body`

Form: `--extra-body JSON`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Repeatable JSON object of provider extras; duplicate top-level keys refuse. On update, replaces saved extras; {} clears them; omission preserves them.

## `--extra-body-file`

Form: `--extra-body-file PATH`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Repeatable JSON-object file imported at authoring; combines with `--extra-body` without duplicate top-level keys. Update replaces saved extras; {} clears them.

## `--field`

Form: `--field COLUMN`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Repeatable CSV field included in the generated prompt; omit for no selected fields.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Replace selected CSV fields, repeatable; use `--clear-fields` to clear them.

## `--file-level`

Form: `--file-level LEVEL`.

In [`project update`](../commands/project.md#genmaster-project-update): Run-file log level: DEBUG, INFO, WARNING, or ERROR.

## `--file-path`

Form: `--file-path PATH`.

In [`project update`](../commands/project.md#genmaster-project-update): Relative run log path inside the run workspace.

## `--force`

Form: `--force`.

In [`skill`](../commands/workspace.md#genmaster-skill): Grant permission to replace an installed skill that differs.

In [`project reset`](../commands/project.md#genmaster-project-reset), [`project remove`](../commands/project.md#genmaster-project-remove): Grant destructive permission; required with `--no-input`.

## `--format`

Form: `--format FORMAT`.

In [`run export`](../commands/run.md#genmaster-run-export): Export artifact format; selection and readiness rules are the same for all formats. One of `xlsx`, `csv`, `jsonl`. Default: `xlsx`.

## `--generated-column`

Form: `--generated-column COLUMN`.

In [`project update`](../commands/project.md#genmaster-project-update): Repeatable export generated column; replaces the saved generated-column list.

In [`run export`](../commands/run.md#genmaster-run-export): Repeatable generated column to include.

## `--id`

Form: `--id ID`.

In [`run apply`](../commands/run.md#genmaster-run-apply): Saved preview ID in this workspace. **Required.**

## `--install-completion`

Form: `--install-completion`.

In [`genmaster`](../commands/workspace.md#global-options): Install completion for the current shell.

## `--job`

Form: `--job JOB`.

In [`run inspect`](../commands/run.md#genmaster-run-inspect): Inspect one job id instead of the whole run.

In [`run resume`](../commands/run.md#genmaster-run-resume): Repeatable job id; narrows the selection to these jobs. `--scope` still applies.

## `--limit`

Form: `--limit N`.

In [`run start`](../commands/run.md#genmaster-run-start): Bound this invocation to at most N jobs; not with `--batch`.

In [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Send the first N source rows; freeze all rows and leave the rest pending. Not with `--batch`.

In [`run resume`](../commands/run.md#genmaster-run-resume): Bound this invocation to at most N jobs.

## `--max-output-tokens`

Form: `--max-output-tokens N`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Sets max_tokens (openai-chat) or max_output_tokens (openai-responses, gemini). For another spelling, leave the curated setting unset and use generation.extra_body. Must be >= 1.

## `--media-resolution`

Form: `--media-resolution LEVEL`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Resolution for Gemini image, video and PDF attachments (e.g. low, medium, high, ultra_high). Omit to use the model default.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Set the Gemini image, video and PDF attachment resolution (e.g. low, medium, high, ultra_high).

## `--model`

Form: `--model MODEL`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Model name sent to the provider. Defaults to gemini-3.8-flash for gemini; required otherwise.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Change the model; required when changing API format.

## `--no-input`

Form: `--no-input`.

In [`genmaster`](../commands/workspace.md#global-options): Disable prompts without granting spend or destructive permission.

## `--output`

Form: `--output OUTPUT`.

In [`genmaster`](../commands/workspace.md#global-options): Output format: human or jsonl. One of `human`, `jsonl`. Default: `human`.

## `--percent`

Form: `--percent PERCENT`.

In [`sample-set create`](../commands/sample.md#genmaster-sample-set-create): Select PERCENT of rows (0 < PERCENT <= 100); mutually exclusive with `--rows`.

## `--print`

Form: `--print`.

In [`skill`](../commands/workspace.md#genmaster-skill): Print the skill with absolute reference paths; installs nothing.

## `--prompt-instructions`

Form: `--prompt-instructions FILE`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Literal instructions required in default; optional instruction template in customized.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Replace instructions; omission preserves them in either mode.

## `--prompt-mode`

Form: `--prompt-mode MODE`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Prompt assembly: default uses instructions plus optional suffix; customized uses a user template, and optionally an instruction template, with {field} placeholders. One of `default`, `customized`. **Required.**

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Change prompt assembly mode; omitted values stay unchanged. One of `default`, `customized`.

## `--prompt-user`

Form: `--prompt-user FILE`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Optional literal suffix in default; required complete user template in customized.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Replace the default suffix or customized user template; omission preserves it.

## `--provider-options-field`

Form: `--provider-options-field COLUMN`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): CSV column whose cells hold a JSON object of per-row provider extras; supported on normal runs of all three formats. Gemini batch refuses it.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Set the CSV column holding per-row provider extras; supported on normal runs of all three formats, refused by Gemini batch. Use `--clear-provider-options-field` to remove it.

## `--reason`

Form: `--reason TEXT`.

In [`run accept`](../commands/run.md#genmaster-run-accept): Operator reason recorded with the selection. **Required.**

In [`run skip`](../commands/run.md#genmaster-run-skip): Operator reason recorded for the skipped job. **Required.**

## `--recipe`

Form: `--recipe NAME`.

In [`sample run`](../commands/sample.md#genmaster-sample-run): Repeatable recipe to run; omit to use the project's recipe selection.

In [`run start`](../commands/run.md#genmaster-run-start): Recipe to run; omit to use the project default.

## `--recipe-field`

Form: `--recipe-field COLUMN`.

In [`project update`](../commands/project.md#genmaster-project-update): Source column whose nonblank value selects a row's recipe.

## `--recipe-name`

Form: `--recipe-name NAME`.

In [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Name for the generated recipe. **Required.**

## `--recursive`

Form: `--recursive`.

In [`project create`](../commands/project.md#genmaster-project-create): Include nested files; valid only when `--data` names a directory.

## `--rerun-resolved`

Form: `--rerun-resolved`.

In [`run resume`](../commands/run.md#genmaster-run-resume): Also replay completed, accepted, or skipped jobs, whatever the scope; can bill again. Execution still requires `--yes`.

## `--retry-count`

Form: `--retry-count N`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Additional automatic calls when transport proves nothing was sent, after 429, or after 503 with usable Retry-After; one shared budget across eligible causes. Must be >= 0. Default: `3`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Additional automatic calls when transport proves nothing was sent, after 429, or after 503 with usable Retry-After; one shared budget across eligible causes. Must be >= 0.

## `--rows`

Form: `--rows N`.

In [`sample-set create`](../commands/sample.md#genmaster-sample-set-create): Select exactly N rows; mutually exclusive with `--percent`.

## `--run`

Form: `--run NAME`.

In [`sample compare`](../commands/sample.md#genmaster-sample-compare): Repeatable sample-run name; provide the runs to compare. **Required.**

## `--sample-set`

Form: `--sample-set NAME`.

In [`sample run`](../commands/sample.md#genmaster-sample-run): Sample set to use; omit to use the project's default or resolved selection.

## `--save-override`

Form: `--save-override`.

In [`run export`](../commands/run.md#genmaster-run-export): Save these selections for later exports of this run only.

## `--schema`

Form: `--schema PATH`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): JSON schema file for structured output.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Replace the structured-output JSON schema.

## `--schema-mode`

Form: `--schema-mode MODE`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Send the schema in the provider request or append it to the prompt instructions; prompt mode requires structured output. One of `schema-in-request`, `schema-in-prompt`. Default: `schema-in-request`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Change schema delivery mode; omission preserves the saved value. One of `schema-in-request`, `schema-in-prompt`.

## `--scope`

Form: `--scope SCOPE`.

In [`run resume`](../commands/run.md#genmaster-run-resume): Select unresolved work: unfinished or pending. Resolved jobs require `--rerun-resolved`. One of `unfinished`, `pending`. Default: `unfinished`.

## `--section`

Form: `--section SECTION`.

In [`project configure`](../commands/project.md#genmaster-project-configure): Open defaults, export, logging, or api-key directly.

## `--seed`

Form: `--seed N`.

In [`sample-set create`](../commands/sample.md#genmaster-sample-set-create): Seed row selection for reproducible samples.

## `--show-completion`

Form: `--show-completion`.

In [`genmaster`](../commands/workspace.md#global-options): Show completion for the current shell, to copy it or customize the installation.

## `--show-row`

Form: `--show-row ROW`.

In [`sample run`](../commands/sample.md#genmaster-sample-run), [`run start`](../commands/run.md#genmaster-run-start), [`run one-shot`](../commands/run.md#genmaster-run-one-shot), [`run resume`](../commands/run.md#genmaster-run-resume): Also show the finished request for one row, by its number: all the text, the files and the schema. It prints your data and is never saved in the preview.

## `--source-column`

Form: `--source-column COLUMN`.

In [`project update`](../commands/project.md#genmaster-project-update): Repeatable export source column; replaces the saved source-column list.

In [`run export`](../commands/run.md#genmaster-run-export): Repeatable source column to include.

## `--strict-schema`

Form: `--strict-schema` / `--no-strict-schema`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Request strict schema enforcement; only relevant to structured output. Default: `--no-strict-schema`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Enable or disable strict structured-schema requests. Default: `--no-strict-schema`.

## `--structured-output`

Form: `--structured-output` / `--no-structured-output`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Validate responses against `--schema`; schema is required when enabled. Default: `--no-structured-output`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Enable or disable structured output; `--schema` supplies its schema. Default: `--no-structured-output`.

## `--thinking-level`

Form: `--thinking-level LEVEL`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Sets reasoning_effort (openai-chat), reasoning.effort (openai-responses) or thinking_level (gemini). Accepted values, and whether the field is used, depend on your provider and model. Omit to use the model default; the literal 'none' is sent as a value, not treated as omission.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Sets reasoning_effort (openai-chat), reasoning.effort (openai-responses) or thinking_level (gemini). Accepted values, and whether the field is used, depend on your provider and model; the literal 'none' is sent as a value.

## `--timeout-minutes`

Form: `--timeout-minutes MINUTES`.

In [`run batch-collect`](../commands/run.md#genmaster-run-batch-collect): Bound `--wait` polling to this many minutes; timeout retains provider ownership. Omit for unbounded waiting. An in-flight SDK call uses its transport timeout.

## `--version`

Form: `--version`.

In [`genmaster`](../commands/workspace.md#global-options): Print the installed GenMaster version and exit.

## `--wait`

Form: `--wait`.

In [`run batch-collect`](../commands/run.md#genmaster-run-batch-collect): Poll until the batch is collected, ends or needs your attention. Exits 0 only when it was collected.

## `--watch`

Form: `--watch`.

In [`run status`](../commands/run.md#genmaster-run-status): Redraw local status every second until Ctrl-C; needs a terminal.

## `--workspace`

Form: `--workspace PATH`.

In [`genmaster`](../commands/workspace.md#global-options): GenMaster workspace directory. It contains the projects directory.

## `--yes`

Form: `--yes`.

In [`skill`](../commands/workspace.md#genmaster-skill): Grant permission to install; required headlessly.

In [`sample run`](../commands/sample.md#genmaster-sample-run), [`run start`](../commands/run.md#genmaster-run-start), [`run one-shot`](../commands/run.md#genmaster-run-one-shot), [`run resume`](../commands/run.md#genmaster-run-resume): Grant permission to execute provider requests; required headlessly.

In [`run apply`](../commands/run.md#genmaster-run-apply): Approve the saved intent and data transfer.

<!-- /options -->
