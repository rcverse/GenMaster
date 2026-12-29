# `genmaster recipe`

A recipe is the saved setup for a run: the prompt, the columns to send, the model and how to run
it. These commands create, read, change and copy recipes. For the job in order, see [Write a
recipe](../how-to/recipe.md).

Each recipe is a folder, `projects/<project>/recipes/<name>/`, holding `recipe.yaml` and copies of its
prompt and schema files. No command on this page sends anything to a provider or reads your API
key.

No command removes a recipe, because runs refer to the recipe they came from. To replace one,
create another under a new name.

## `genmaster recipe create`

Saves a new recipe in a project: its prompt, columns, model and settings.

<!-- cli: genmaster recipe create -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | A recipe folder, with copies of your prompt and schema files. | Yes. |

```text
genmaster recipe create <project> <name> [OPTIONS]
```

```bash
genmaster recipe create <project> <recipe> --prompt-mode default \
  --prompt-instructions <prompt.txt> --field <column> \
  --structured-output --schema <schema.json> --api-format gemini \
  --model <model> --api-key-env GEMINI_API_KEY --concurrency 2
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project that owns the recipe. |
| `<name>` | New recipe name. |

| Prompt | What it does |
| --- | --- |
| `--prompt-mode <mode>` | How each request is built: default sends the prompt, then the row's columns and an optional suffix; customized sends a user prompt with {column} placeholders, and optionally a system prompt. One of `default`, `customized`. **Required.** |
| `--prompt-instructions <file>` | Prompt file. Required in default, where it is sent as written. In customized, the optional system prompt, with {column} placeholders. |
| `--prompt-user <file>` | Optional literal suffix in default; required complete user prompt in customized. |

| Data | What it does |
| --- | --- |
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

<!-- /cli -->

**Result.** A recipe folder. The files you name are copied into it as `system_prompt.txt`,
`user_suffix.txt`, `prompt.txt` and `schema.json`. Later edits to your originals are not seen.

Columns must exist in the project's data. An existing name is refused. The settings are checked
against the API format before anything is saved.

See also: [Write a recipe](../how-to/recipe.md), [Connect a model](../how-to/provider.md) for
formats, models and extra settings, [Get structured output](../how-to/structured-answers.md) for
the schema options, [Vary the recipe by row](../how-to/per-row.md) for
`--provider-options-field`, [Settings](../reference/settings.md) for the saved file.

## `genmaster recipe list`

Lists a project's recipes.

<!-- cli: genmaster recipe list -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Nothing. | Yes. |

```text
genmaster recipe list <project>
```

```bash
genmaster recipe list <project>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project whose recipes to list. |

<!-- /cli -->

**Result.** Each recipe's name, prompt mode, model and whether it asks for structured output.

See also: [`recipe show`](#genmaster-recipe-show) for one recipe.

## `genmaster recipe show`

Shows one recipe's settings and file names.

<!-- cli: genmaster recipe show -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Nothing. | Yes. |

```text
genmaster recipe show <project> <name>
```

```bash
genmaster recipe show <project> <recipe>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project that owns the recipe. |
| `<name>` | Recipe name to inspect. |

<!-- /cli -->

**Result.** Every setting and the names of the recipe's files. It does not print the text of the
prompt or schema.

See also: [Try a few rows](../how-to/try.md#see-one-finished-request) to read the finished request
for a row, [Settings](../reference/settings.md).

## `genmaster recipe update`

Changes the settings or files of a saved recipe.

<!-- cli: genmaster recipe update -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | The recipe folder. Existing runs keep their copy. | Yes. |

```text
genmaster recipe update <project> <name> [OPTIONS]
```

```bash
genmaster recipe update <project> <recipe> --concurrency 2
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project that owns the recipe. |
| `<name>` | Recipe name to update. |

| Prompt | What it does |
| --- | --- |
| `--prompt-mode <mode>` | Change prompt assembly mode; omitted values stay unchanged. One of `default`, `customized`. |
| `--prompt-instructions <file>` | Replace the prompt, or the customized system prompt; omission preserves it. |
| `--prompt-user <file>` | Replace the default suffix or customized user prompt; omission preserves it. |
| `--clear-prompt-instructions` | Remove the optional customized system prompt; default mode requires its prompt. |
| `--clear-prompt-user` | Remove the optional default user suffix. |

| Data | What it does |
| --- | --- |
| `--field <column>` | Replace the columns to send, repeatable; use `--clear-fields` to clear them. |
| `--clear-fields` | Clear the columns to send; not with `--field`. |
| `--attachment-field <column>` | Replace attachment-path columns, repeatable; use `--clear-attachment-fields` to clear them. |
| `--clear-attachment-fields` | Clear attachment columns; cannot be combined with `--attachment-field`. |
| `--provider-options-field <column>` | Set the CSV column holding extra settings for each row; supported on normal runs of all three formats, refused by Gemini batch. Use `--clear-provider-options-field` to remove it. |
| `--clear-provider-options-field` | Clear the extra settings column; cannot be combined with `--provider-options-field`. |

| Response | What it does |
| --- | --- |
| `--structured-output` / `--no-structured-output` | Enable or disable structured output; `--schema` supplies its schema. |
| `--schema <path>` | Replace the structured-output JSON schema. |
| `--schema-mode <mode>` | Change schema delivery mode; omission preserves the saved value. One of `schema-in-request`, `schema-in-prompt`. |
| `--clear-schema` | Clear the saved schema; cannot be combined with `--schema`. |
| `--strict-schema` / `--no-strict-schema` | Enable or disable strict structured-schema requests. |

| Provider | What it does |
| --- | --- |
| `--api-format <format>` | Change request format: gemini (Google Gemini API), openai-responses (OpenAI Responses format), or openai-chat (OpenAI Chat Completions format). Both OpenAI formats work at OpenAI or any endpoint that documents the selected format. Choose a model and any saved routing overrides explicitly. One of `gemini`, `openai-responses`, `openai-chat`. |
| `--model <model>` | Change the model; required when changing API format. |
| `--base-url <url>` | Set or reaffirm a custom provider base URL; choose or clear it on format changes. |
| `--clear-base-url` | Clear the saved provider base URL. |
| `--api-key-env <env-var>` | Set or reaffirm the API-key variable. Format changes require an explicit value. An empty one clears it, for a base URL on this computer. |
| `--max-output-tokens <n>` | Sets max_tokens (openai-chat) or max_output_tokens (openai-responses, gemini). For another spelling, leave the curated setting unset and use generation.extra_body. Must be >= 1. |
| `--clear-max-output-tokens` | Clear the maximum-output-token limit. |
| `--thinking-level <level>` | Sets reasoning_effort (openai-chat), reasoning.effort (openai-responses) or thinking_level (gemini). Accepted values, and whether the field is used, depend on your provider and model; the literal 'none' is sent as a value. |
| `--clear-thinking-level` | Clear the reasoning level. |
| `--media-resolution <level>` | Set the Gemini image, video and PDF attachment resolution (e.g. low, medium, high, ultra_high). |
| `--clear-media-resolution` | Clear the media resolution. |
| `--extra-body <json>` | Repeatable JSON object of extra settings for your provider, passed on as written; duplicate top-level keys refuse. Replaces the saved extra settings; {} clears them; omission preserves them. |
| `--extra-body-file <path>` | Repeatable JSON-object file imported at authoring; combines with `--extra-body` without duplicate top-level keys. Replaces the saved extra settings; {} clears them. |

| Pace and retries | What it does |
| --- | --- |
| `--concurrency <n>` | Set simultaneous-request limit; must be >= 1. |
| `--retry-count <n>` | Additional automatic calls when transport proves nothing was sent, after 429, or after 503 with usable Retry-After; one shared budget across eligible causes. Must be >= 0. |
| `--timeout-seconds <n>` | How long GenMaster waits for each response, in seconds, from 1 to 86400. A slow service tier can need 900 or more. Never sent to the provider, and not used by Gemini batch. |

<!-- /cli -->

**Result.** The recipe folder holds the change. Existing runs keep the recipe they started with.

Options you leave out stay as they are. That includes `--structured-output` and `--strict-schema`:
leaving them out keeps the saved value. The result is checked as a new recipe would be. Repeatable
column options and extra settings replace what was saved. Setting and clearing the same thing in
one command is refused.

Some changes need a second option:

| Change | Also give |
|---|---|
| Switch prompt mode | The files the new mode requires. Old files are not reused. |
| Turn structured output on | `--schema` |
| Turn structured output off on a strict recipe | `--no-strict-schema` |
| Change API format | `--model` and `--api-key-env`; with a saved base URL, `--base-url` or `--clear-base-url` |

Turning structured output off with `--no-structured-output` removes the saved schema.

See also: [Write a recipe](../how-to/recipe.md), [`recipe duplicate`](#genmaster-recipe-duplicate)
to keep the old version.

## `genmaster recipe duplicate`

Copies a recipe's settings and files under a new name.

<!-- cli: genmaster recipe duplicate -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | A new recipe folder. | Yes. |

```text
genmaster recipe duplicate <project> <source> <target>
```

```bash
genmaster recipe duplicate <project> <source-recipe> <new-recipe>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project that owns the recipes. |
| `<source>` | Existing recipe name to copy. |
| `<target>` | New recipe name. |

<!-- /cli -->

**Result.** A new recipe folder. The source is unchanged.

The target must not exist. A source recipe that would no longer pass the checks is not copied.

See also: [`recipe update`](#genmaster-recipe-update), [Compare
recipes](../how-to/compare.md).

## `genmaster recipe configure`

Creates a recipe, or edits it if the name exists, by asking questions.

<!-- cli: genmaster recipe configure -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | The recipe folder, once you confirm. | No. It asks questions at a terminal. |

```text
genmaster recipe configure <project> <name>
```

```bash
genmaster recipe configure <project> <recipe>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project that owns the recipe. |
| `<name>` | Recipe name to create or edit. |

<!-- /cli -->

**Result.** The saved recipe. It needs a terminal, and it shows the result and asks before saving.

For a new recipe it asks, in this order:

1. `Prompt mode`: Default or Customized, then the prompt files.
2. `Choose the columns to send`: the space bar selects a column, or Tab in a list of more than ten.
   Select none to send only files.
3. `Which columns hold files to attach?`, selected the same way. If you chose nothing in either list,
   both are asked again.
4. `Extra settings column`.
5. `Customize generation settings?`, default no. Without it, the recipe uses the Gemini format and GenMaster's
   default model. With it, you choose the API format, the model, the address, the limits and the speed. A question
   the format has no use for is left out.
6. `Structured output?`. If yes, `Schema mode` and `Schema file`.
7. `API key environment variable`.
8. A review, then `Save this recipe?`

The file lists show files in the current folder. When editing, choose a section and then the
settings to change, using the space bar to tick each one. It cannot set extra settings. Use [`recipe
update`](#genmaster-recipe-update) with `--extra-body`.

See also: [Write a recipe](../how-to/recipe.md), [`setup`](workspace.md#genmaster-setup).
