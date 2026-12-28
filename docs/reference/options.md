# All options

Every option of every command, in alphabetical order, with the commands that take it. The options
listed under `genmaster` go before the command, as in `genmaster --output jsonl run list review`. The
others go after it.

<!-- options -->

## `--abandon-batch`

In [`run resume`](../commands/run.md#genmaster-run-resume): Give up a Gemini batch that GenMaster cannot confirm, find or collect, so that its rows can be sent and paid for again. The preview shows the statement you agree to, and sending needs `--yes`. If the submission was never confirmed, first check in Google's console that no batch has the name the preview shows.

## `--agent`

Form: `--agent <agent>`.

In [`skill`](../commands/workspace.md#genmaster-skill): Install for one agent only: claude (a real copy in ~/.claude/skills) or agents (~/.agents/skills). Omit for ~/.agents/skills plus a ~/.claude/skills symlink. With `--remove`, the one agent to remove it for. One of `claude`, `agents`.

## `--allow-partial`

In [`run export`](../commands/run.md#genmaster-run-export): Export while rows are pending or failed; the file says so on each of them. Without it, a terminal asks and a script is refused.

## `--answered-only`

In [`run export`](../commands/run.md#genmaster-run-export): Write only the rows that have a response, and no genmaster_status column.

## `--answers`

In [`run inspect`](../commands/run.md#genmaster-run-inspect): Show responses beside their rows instead: the first 20, or one in full with `--job`. JSONL has every row that was sent. It prints your data.

## `--api-format`

Form: `--api-format <format>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Request format GenMaster sends: gemini (Google Gemini API), openai-responses (OpenAI Responses format), or openai-chat (OpenAI Chat Completions format). Both OpenAI formats work at OpenAI or any endpoint that documents the selected format. A provider whose documentation says to use the OpenAI SDK with its own base URL accepts one of the OpenAI formats; check which, and which fields it supports. One of `gemini`, `openai-responses`, `openai-chat`. Default: `gemini`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Change request format: gemini (Google Gemini API), openai-responses (OpenAI Responses format), or openai-chat (OpenAI Chat Completions format). Both OpenAI formats work at OpenAI or any endpoint that documents the selected format. Choose a model and any saved routing overrides explicitly. One of `gemini`, `openai-responses`, `openai-chat`.

## `--api-key-env`

Form: `--api-key-env <env-var>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Name of the environment variable that holds your API key, such as GEMINI_API_KEY. Give the name, never the key itself. Required, except when `--base-url` is on this computer.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Set or reaffirm the API-key variable. Format changes require an explicit value. An empty one clears it, for a base URL on this computer.

## `--attachment-field`

Form: `--attachment-field <column>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Repeatable CSV column containing an attachment path; blank cells mean no attachment.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Replace attachment-path columns, repeatable; use `--clear-attachment-fields` to clear them.

## `--base-url`

Form: `--base-url <url>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Custom provider base URL where supported, including Gemini proxies.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Set or reaffirm a custom provider base URL; choose or clear it on format changes.

## `--batch`

In [`run start`](../commands/run.md#genmaster-run-start): Use Gemini's asynchronous batch API for every row; collect results with run batch-collect. Exits 1 if the batch is refused or may not have arrived.

In [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Use Gemini's asynchronous batch API; requires no media resolution. Collect with run batch-collect. Exits 1 if the batch is refused or may not have arrived.

## `--clear-attachment-fields`

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear attachment columns; cannot be combined with `--attachment-field`.

## `--clear-base-url`

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear the saved provider base URL.

## `--clear-column-order`

In [`project update`](../commands/project.md#genmaster-project-update): Clear the saved column order.

## `--clear-default-recipe`

In [`project update`](../commands/project.md#genmaster-project-update): Clear the default recipe. A recipe column needs one, so clear that too.

## `--clear-default-sample-set`

In [`project update`](../commands/project.md#genmaster-project-update): Clear the default sample set.

## `--clear-display-names`

In [`project update`](../commands/project.md#genmaster-project-update): Clear every saved export header rename.

## `--clear-fields`

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear the columns to send; not with `--field`.

## `--clear-generated-columns`

In [`project update`](../commands/project.md#genmaster-project-update): Clear the saved generated columns, so exports have them all.

## `--clear-max-output-tokens`

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear the maximum-output-token limit.

## `--clear-media-resolution`

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear the media resolution.

## `--clear-prompt-instructions`

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Remove the optional customized system prompt; default mode requires its prompt.

## `--clear-prompt-user`

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Remove the optional default user suffix.

## `--clear-provider-options-field`

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear the extra settings column; cannot be combined with `--provider-options-field`.

## `--clear-recipe-field`

In [`project update`](../commands/project.md#genmaster-project-update): Clear the recipe column, so every row uses one recipe.

## `--clear-schema`

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear the saved schema; cannot be combined with `--schema`.

## `--clear-source-columns`

In [`project update`](../commands/project.md#genmaster-project-update): Clear the saved source columns, so exports have them all.

## `--clear-thinking-level`

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Clear the reasoning level.

## `--column`

Form: `--column <column>`.

In [`project create`](../commands/project.md#genmaster-project-create): Repeatable named source column. GenMaster adds id first and attachment last, so `--column` id or `--column` attachment is refused; choose exactly one source mode.

## `--column-order`

Form: `--column-order <column>`.

In [`project update`](../commands/project.md#genmaster-project-update): Repeatable export column order; replaces the saved order. Columns it does not name follow the ones it does.

In [`run export`](../commands/run.md#genmaster-run-export): Repeatable output column order.

## `--concurrency`

Form: `--concurrency <n>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Maximum simultaneous requests; must be >= 1. Default: `5`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Set simultaneous-request limit; must be >= 1.

## `--console-level`

Form: `--console-level <level>`.

In [`project update`](../commands/project.md#genmaster-project-update): Level of log lines printed to stderr: DEBUG, INFO, WARNING, or ERROR. A human run's progress display leaves them to the run log.

## `--data`

Form: `--data <path>`.

In [`project create`](../commands/project.md#genmaster-project-create): Excel (.xlsx) or CSV file, or a directory, to use as the source; choose exactly one source mode.

In [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Excel (.xlsx) or CSV file to run; normal project/run artifacts are still created. **Required.**

## `--default-recipe`

Form: `--default-recipe <recipe>`.

In [`project update`](../commands/project.md#genmaster-project-update): Recipe used when a run omits `--recipe`.

## `--default-sample-set`

Form: `--default-sample-set <sample-set>`.

In [`project update`](../commands/project.md#genmaster-project-update): Sample set used when sample run omits `--sample-set`.

## `--display-name`

Form: `--display-name <column=name>`.

In [`project update`](../commands/project.md#genmaster-project-update): Repeatable export header rename in COLUMN=NAME form; adds to the saved names.

In [`run export`](../commands/run.md#genmaster-run-export): Repeatable output header rename in COLUMN=NAME form.

## `--dry-run`

In [`skill`](../commands/workspace.md#genmaster-skill): Show what would be installed or removed, and whether an installed copy differs.

In [`sample run`](../commands/sample.md#genmaster-sample-run), [`run start`](../commands/run.md#genmaster-run-start), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Save a local preview without writing run artifacts or spending.

In [`run apply`](../commands/run.md#genmaster-run-apply): Check a saved preview again, or see what it already did. Sends and saves nothing.

In [`run resume`](../commands/run.md#genmaster-run-resume): Save a local resume preview without writing attempts or spending.

## `--empty-source`

In [`project create`](../commands/project.md#genmaster-project-create): Create an empty source with only the generated id and attachment columns; choose one source mode.

## `--extra-body`

Form: `--extra-body <json>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Repeatable JSON object of extra settings for your provider, passed on as written; duplicate top-level keys refuse.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Repeatable JSON object of extra settings for your provider, passed on as written; duplicate top-level keys refuse. Replaces the saved extra settings; {} clears them; omission preserves them.

## `--extra-body-file`

Form: `--extra-body-file <path>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Repeatable JSON-object file imported at authoring; combines with `--extra-body` without duplicate top-level keys.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Repeatable JSON-object file imported at authoring; combines with `--extra-body` without duplicate top-level keys. Replaces the saved extra settings; {} clears them.

## `--field`

Form: `--field <column>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Repeatable CSV column to send with each row; omit to send none.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Replace the columns to send, repeatable; use `--clear-fields` to clear them.

## `--file-level`

Form: `--file-level <level>`.

In [`project update`](../commands/project.md#genmaster-project-update): Run-file log level: DEBUG, INFO, WARNING, or ERROR.

## `--file-path`

Form: `--file-path <path>`.

In [`project update`](../commands/project.md#genmaster-project-update): Relative run log path inside the run workspace.

## `--force`

In [`skill`](../commands/workspace.md#genmaster-skill): Grant permission to replace or remove an installed skill that differs.

In [`project reset`](../commands/project.md#genmaster-project-reset), [`project remove`](../commands/project.md#genmaster-project-remove): Grant destructive permission; required with `--no-input`.

## `--format`

Form: `--format <format>`.

In [`run export`](../commands/run.md#genmaster-run-export): Export artifact format; selection and readiness rules are the same for all formats. Text that begins like a formula is safe to open in xlsx, and csv leaves it to the spreadsheet. One of `xlsx`, `csv`, `jsonl`. Default: `xlsx`.

## `--generated-column`

Form: `--generated-column <column>`.

In [`project update`](../commands/project.md#genmaster-project-update): Repeatable export generated column; replaces the saved generated-column list.

In [`run export`](../commands/run.md#genmaster-run-export): Repeatable generated column to include.

## `--id`

Form: `--id <id>`.

In [`run apply`](../commands/run.md#genmaster-run-apply): Saved preview ID in this workspace. **Required.**

## `--install-completion`

In [`genmaster`](../commands/workspace.md#global-options): Install completion for the current shell.

## `--job`

Form: `--job <job>`.

In [`run inspect`](../commands/run.md#genmaster-run-inspect): Inspect one job id instead of the whole run.

In [`run resume`](../commands/run.md#genmaster-run-resume): Repeatable job id; narrows the selection to these jobs. `--scope` still applies.

To send only failed rows again, repeat it for each one. See [Deal with failed rows](../how-to/failures.md#send-the-failed-rows-again).

## `--limit`

Form: `--limit <n>`.

In [`run start`](../commands/run.md#genmaster-run-start): Bound this invocation to at most N jobs; not with `--batch`.

In [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Send the first N source rows; freeze all rows and leave the rest pending. Not with `--batch`.

In [`run resume`](../commands/run.md#genmaster-run-resume): Bound this invocation to at most N jobs.

## `--max-output-tokens`

Form: `--max-output-tokens <n>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Sets max_tokens (openai-chat) or max_output_tokens (openai-responses, gemini). For another spelling, leave the curated setting unset and use generation.extra_body. Must be >= 1.

The setting in `recipe.yaml` is `generation.max_output_tokens`. See [Settings by API format](settings.md#settings-by-api-format).

## `--media-resolution`

Form: `--media-resolution <level>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Resolution for Gemini image, video and PDF attachments (e.g. low, medium, high, ultra_high). Omit to use the model default.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Set the Gemini image, video and PDF attachment resolution (e.g. low, medium, high, ultra_high).

## `--model`

Form: `--model <model>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Model name sent to the provider. Defaults to gemini-3.8-flash for gemini; required otherwise.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Change the model; required when changing API format.

## `--no-input`

In [`genmaster`](../commands/workspace.md#global-options): Disable prompts without granting spend or destructive permission.

## `--output`

Form: `--output <output>`.

In [`genmaster`](../commands/workspace.md#global-options): Output format: human or jsonl. One of `human`, `jsonl`. Default: `human`.

## `--percent`

Form: `--percent <percent>`.

In [`sample-set create`](../commands/sample.md#genmaster-sample-set-create): Select PERCENT of rows (0 < PERCENT <= 100); mutually exclusive with `--rows`.

## `--print`

In [`skill`](../commands/workspace.md#genmaster-skill): Print the skill with absolute reference paths; installs nothing.

## `--prompt-instructions`

Form: `--prompt-instructions <file>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Prompt file. Required in default, where it is sent as written. In customized, the optional system prompt, with {column} placeholders.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Replace the prompt, or the customized system prompt; omission preserves it.

## `--prompt-mode`

Form: `--prompt-mode <mode>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): How each request is built: default sends the prompt, then the row's columns and an optional suffix; customized sends a user prompt with {column} placeholders, and optionally a system prompt. One of `default`, `customized`. **Required.**

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Change prompt assembly mode; omitted values stay unchanged. One of `default`, `customized`.

## `--prompt-user`

Form: `--prompt-user <file>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Optional literal suffix in default; required complete user prompt in customized.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Replace the default suffix or customized user prompt; omission preserves it.

## `--provider-options-field`

Form: `--provider-options-field <column>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): CSV column whose cells hold a JSON object of extra settings for that row; supported on normal runs of all three formats. Gemini batch refuses it.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Set the CSV column holding extra settings for each row; supported on normal runs of all three formats, refused by Gemini batch. Use `--clear-provider-options-field` to remove it.

## `--reason`

Form: `--reason <text>`.

In [`run accept`](../commands/run.md#genmaster-run-accept): Operator reason recorded with the selection. **Required.**

In [`run skip`](../commands/run.md#genmaster-run-skip): Operator reason recorded for the skipped job. **Required.**

## `--recipe`

Form: `--recipe <name>`.

In [`sample run`](../commands/sample.md#genmaster-sample-run): Recipe to run; repeat it to compare several. Without it, the project's default recipe, or the newest if no default is set.

In [`run start`](../commands/run.md#genmaster-run-start): Recipe to run. Without it, the project's default recipe, or the newest if no default is set.

## `--recipe-field`

Form: `--recipe-field <column>`.

In [`project update`](../commands/project.md#genmaster-project-update): Source column whose nonblank value selects a row's recipe.

## `--recipe-name`

Form: `--recipe-name <name>`.

In [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Name for the generated recipe. **Required.**

## `--recursive`

In [`project create`](../commands/project.md#genmaster-project-create): Include nested files; valid only when `--data` names a directory.

## `--remove`

In [`skill`](../commands/workspace.md#genmaster-skill): Delete the installed skill: only a copy or link that GenMaster installed, after showing what would go.

## `--rerun-resolved`

In [`run resume`](../commands/run.md#genmaster-run-resume): Also replay completed, accepted, or skipped jobs, whatever the scope; can bill again. Execution still requires `--yes`.

Every row it adds is sent and may be charged for again.

## `--retry-count`

Form: `--retry-count <n>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Additional automatic calls when transport proves nothing was sent, after 429, or after 503 with usable Retry-After; one shared budget across eligible causes. Must be >= 0. Default: `3`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Additional automatic calls when transport proves nothing was sent, after 429, or after 503 with usable Retry-After; one shared budget across eligible causes. Must be >= 0.

It does not repeat a timeout, or a response that is wrong or fails your schema. See [Automatic retries](statuses.md#automatic-retries).

## `--rows`

Form: `--rows <n>`.

In [`sample-set create`](../commands/sample.md#genmaster-sample-set-create): Select exactly N rows; mutually exclusive with `--percent`.

## `--run`

Form: `--run <name>`.

In [`sample compare`](../commands/sample.md#genmaster-sample-compare): Repeatable sample-run name; provide the runs to compare. **Required.**

## `--sample-set`

Form: `--sample-set <name>`.

In [`sample run`](../commands/sample.md#genmaster-sample-run): Sample set to use. Without it, the project's default, or its only sample set.

## `--save-override`

In [`run export`](../commands/run.md#genmaster-run-export): Save these selections for later exports of this run only.

## `--schema`

Form: `--schema <path>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): JSON schema file for structured output.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Replace the structured-output JSON schema.

## `--schema-mode`

Form: `--schema-mode <mode>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Send the schema in the provider request or append it to the prompt; schema-in-prompt requires structured output. One of `schema-in-request`, `schema-in-prompt`. Default: `schema-in-request`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Change schema delivery mode; omission preserves the saved value. One of `schema-in-request`, `schema-in-prompt`.

## `--scope`

Form: `--scope <scope>`.

In [`run resume`](../commands/run.md#genmaster-run-resume): Select unresolved work: unfinished or pending. Resolved jobs require `--rerun-resolved`. One of `unfinished`, `pending`. Default: `unfinished`.

No scope selects failed rows only. Name them with `--job`. See [What a resume selects](statuses.md#what-a-resume-selects).

## `--section`

Form: `--section <section>`.

In [`project configure`](../commands/project.md#genmaster-project-configure): Open defaults, export, logging, or api-key directly.

## `--seed`

Form: `--seed <n>`.

In [`sample-set create`](../commands/sample.md#genmaster-sample-set-create): Seed row selection for reproducible samples.

## `--sheet`

Form: `--sheet <name>`.

In [`project create`](../commands/project.md#genmaster-project-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Which sheet of an .xlsx file to use. Needed when several hold data; a terminal asks and a script is refused.

## `--show-completion`

In [`genmaster`](../commands/workspace.md#global-options): Show completion for the current shell, to copy it or customize the installation.

## `--show-row`

Form: `--show-row <row>`.

In [`sample run`](../commands/sample.md#genmaster-sample-run), [`run start`](../commands/run.md#genmaster-run-start), [`run one-shot`](../commands/run.md#genmaster-run-one-shot), [`run resume`](../commands/run.md#genmaster-run-resume): Also show the finished request for one row, by its number: all the text, the files and the schema. It prints your data and is never saved in the preview.

## `--source-column`

Form: `--source-column <column>`.

In [`project update`](../commands/project.md#genmaster-project-update): Repeatable export source column; replaces the saved source-column list.

In [`run inspect`](../commands/run.md#genmaster-run-inspect): Repeatable source column to show, with `--answers` or `--job`. Without it, every column is shown. A response or an error can still quote the others.

In [`run export`](../commands/run.md#genmaster-run-export): Repeatable source column to include.

## `--strict-schema`

Form: `--strict-schema` / `--no-strict-schema`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Request strict schema enforcement; only relevant to structured output. Default: `--no-strict-schema`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Enable or disable strict structured-schema requests.

## `--structured-output`

Form: `--structured-output` / `--no-structured-output`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Validate responses against `--schema`; schema is required when enabled. Default: `--no-structured-output`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Enable or disable structured output; `--schema` supplies its schema.

## `--thinking-level`

Form: `--thinking-level <level>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): Sets reasoning_effort (openai-chat), reasoning.effort (openai-responses) or thinking_level (gemini). Accepted values, and whether the field is used, depend on your provider and model. Omit to use the model default; the literal 'none' is sent as a value, not treated as omission.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): Sets reasoning_effort (openai-chat), reasoning.effort (openai-responses) or thinking_level (gemini). Accepted values, and whether the field is used, depend on your provider and model; the literal 'none' is sent as a value.

## `--timeout-minutes`

Form: `--timeout-minutes <minutes>`.

In [`run batch-collect`](../commands/run.md#genmaster-run-batch-collect): Bound `--wait` polling to this many minutes; timeout retains provider ownership. Omit for unbounded waiting. An in-flight SDK call uses its transport timeout.

## `--timeout-seconds`

Form: `--timeout-seconds <n>`.

In [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot): How long GenMaster waits for each response, in seconds, from 1 to 86400. A slow service tier can need 900 or more. Never sent to the provider, and not used by Gemini batch. Default: `120`.

In [`recipe update`](../commands/recipe.md#genmaster-recipe-update): How long GenMaster waits for each response, in seconds, from 1 to 86400. A slow service tier can need 900 or more. Never sent to the provider, and not used by Gemini batch.

In [`run resume`](../commands/run.md#genmaster-run-resume): How long this resume waits for each response, in seconds; omit to wait as long as the run's recipe says. The run keeps its recipe.

## `--version`

In [`genmaster`](../commands/workspace.md#global-options): Print the installed GenMaster version and exit.

## `--wait`

In [`run batch-collect`](../commands/run.md#genmaster-run-batch-collect): Poll until the batch is collected, ends or needs your attention. Exits 0 only when it was collected.

## `--watch`

In [`run status`](../commands/run.md#genmaster-run-status): Redraw local status every second until Ctrl-C; needs a terminal.

## `--workspace`

Form: `--workspace <path>`.

In [`genmaster`](../commands/workspace.md#global-options): GenMaster workspace directory. It contains the projects directory.

## `--yes`

In [`skill`](../commands/workspace.md#genmaster-skill): Grant permission to install or remove; required headlessly.

In [`sample run`](../commands/sample.md#genmaster-sample-run), [`run start`](../commands/run.md#genmaster-run-start), [`run one-shot`](../commands/run.md#genmaster-run-one-shot), [`run resume`](../commands/run.md#genmaster-run-resume): Grant permission to execute provider requests; required headlessly.

In [`run apply`](../commands/run.md#genmaster-run-apply): Approve the saved intent and data transfer.

On a command that sends rows, it is your approval to send them and pay. Without a saved preview, running the command twice pays twice. See [Try a few rows](../how-to/try.md#approve).

<!-- /options -->
