# Recipe commands

## genmaster recipe create

<!-- cli: genmaster recipe create -->

```text
genmaster recipe create PROJECT NAME [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project that owns the recipe. |
| `NAME` | New recipe name. |

| Option | Value | Default | What it does |
| --- | --- | --- | --- |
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

<!-- /cli -->

## genmaster recipe list

<!-- cli: genmaster recipe list -->

```text
genmaster recipe list PROJECT
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project whose recipes to list. |

<!-- /cli -->

## genmaster recipe show

<!-- cli: genmaster recipe show -->

```text
genmaster recipe show PROJECT NAME
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project that owns the recipe. |
| `NAME` | Recipe name to inspect. |

<!-- /cli -->

## genmaster recipe update

<!-- cli: genmaster recipe update -->

```text
genmaster recipe update PROJECT NAME [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project that owns the recipe. |
| `NAME` | Recipe name to update. |

| Option | Value | What it does |
| --- | --- | --- |
| `--prompt-mode` | `default` or `customized` | Change prompt assembly mode; omitted values stay unchanged. |
| `--prompt-instructions` | `FILE` | Replace instructions; omission preserves them in either mode. |
| `--prompt-user` | `FILE` | Replace the default suffix or customized user template; omission preserves it. |
| `--clear-prompt-instructions` |  | Remove optional customized instructions; default instructions are required. |
| `--clear-prompt-user` |  | Remove the optional default user suffix. |
| `--field` | `COLUMN` | Replace selected CSV fields, repeatable; use --clear-fields to clear them. |
| `--clear-fields` |  | Clear selected fields; cannot be combined with --field. |
| `--attachment-field` | `COLUMN` | Replace attachment-path columns, repeatable; use --clear-attachment-fields to clear them. |
| `--clear-attachment-fields` |  | Clear attachment columns; cannot be combined with --attachment-field. |
| `--provider-options-field` | `COLUMN` | Set the CSV column holding per-row provider extras; supported on normal runs of all three formats, refused by Gemini batch. Use --clear-provider-options-field to remove it. |
| `--clear-provider-options-field` |  | Clear the per-row provider options column; cannot be combined with --provider-options-field. |
| `--structured-output` / `--no-structured-output` |  | Enable or disable structured output; --schema supplies its schema. |
| `--schema` | `PATH` | Replace the structured-output JSON schema. |
| `--schema-mode` | `schema-in-request` or `schema-in-prompt` | Change schema delivery mode; omission preserves the saved value. |
| `--clear-schema` |  | Clear the saved schema; cannot be combined with --schema. |
| `--api-format` | `gemini` or `openai-responses` or `openai-chat` | Change request format: gemini (Google Gemini API), openai-responses (OpenAI Responses format), or openai-chat (OpenAI Chat Completions format). Both OpenAI formats work at OpenAI or any endpoint that documents the selected format. Choose a model and any saved routing overrides explicitly. |
| `--model` | `MODEL` | Change the model; required when changing API format. |
| `--base-url` | `URL` | Set or reaffirm a custom provider base URL; choose or clear it on format changes. |
| `--clear-base-url` |  | Clear the saved provider base URL. |
| `--api-key-env` | `ENV_VAR` | Set or reaffirm the API-key variable; a recipe always names one, so there is no clear. Format changes require an explicit value. |
| `--max-output-tokens` | `N` | Sets max_tokens (openai-chat) or max_output_tokens (openai-responses, gemini). For another spelling, leave the curated setting unset and use generation.extra_body. Must be >= 1. |
| `--clear-max-output-tokens` |  | Clear the maximum-output-token limit. |
| `--thinking-level` | `LEVEL` | Sets reasoning_effort (openai-chat), reasoning.effort (openai-responses) or thinking_level (gemini). Accepted values, and whether the field is used, depend on your provider and model; the literal 'none' is sent as a value. |
| `--clear-thinking-level` |  | Clear the reasoning level. |
| `--media-resolution` | `LEVEL` | Set the Gemini image, video and PDF attachment resolution (e.g. low, medium, high, ultra_high). |
| `--clear-media-resolution` |  | Clear the media resolution. |
| `--concurrency` | `N` | Set simultaneous-request limit; must be >= 1. |
| `--retry-count` | `N` | Additional automatic calls when transport proves nothing was sent, after 429, or after 503 with usable Retry-After; one shared budget across eligible causes. Must be >= 0. |
| `--extra-body` | `JSON` | Repeatable JSON object of provider extras; duplicate top-level keys refuse. On update, replaces saved extras; {} clears them; omission preserves them. |
| `--extra-body-file` | `PATH` | Repeatable JSON-object file imported at authoring; combines with --extra-body without duplicate top-level keys. Update replaces saved extras; {} clears them. |
| `--strict-schema` / `--no-strict-schema` |  | Enable or disable strict structured-schema requests. |

<!-- /cli -->

## genmaster recipe duplicate

<!-- cli: genmaster recipe duplicate -->

```text
genmaster recipe duplicate PROJECT SOURCE TARGET
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project that owns the recipes. |
| `SOURCE` | Existing recipe name to copy. |
| `TARGET` | New recipe name. |

<!-- /cli -->

## genmaster recipe configure

<!-- cli: genmaster recipe configure -->

```text
genmaster recipe configure PROJECT NAME
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project that owns the recipe. |
| `NAME` | Recipe name to create or edit. |

<!-- /cli -->
