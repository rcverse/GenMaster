# Settings

Every project has a `project.yaml`, and every recipe a `recipe.yaml`. This page lists each key,
its default and the command that changes it.

## project.yaml

It is at `genmaster/projects/<project>/project.yaml`. A new project's file:

```yaml
project:
  name: review
  created_at: '2026-12-23T14:27:13.284834Z'
  source_file: source.csv
  default_recipe:
  recipe_field:
  default_sample_set:
export:
  source_columns: []
  generated_columns: []
  column_order: []
  display_names: {}
logging:
  console_level: INFO
  file_level: DEBUG
  file_path: run.log
```

An option in the table belongs to `genmaster project update` unless it says otherwise. To
clear a value, give `update` the option in the last column.

| Key | Meaning | Default | Option | To clear |
|---|---|---|---|---|
| `project.name` | project name | | set by `project create` | |
| `project.created_at` | when it was created | | none | |
| `project.source_file` | the data copy; leave as it is | `source.csv` | none | |
| `project.default_recipe` | recipe used when a command names none | empty | `--default-recipe` | `--clear-default-recipe` |
| `project.recipe_field` | column that [chooses each row's recipe](../how-to/per-row.md) | empty | `--recipe-field` | `--clear-recipe-field` |
| `project.default_sample_set` | sample set used when a sample run names none | empty | `--default-sample-set` | `--clear-default-sample-set` |
| `export.source_columns` | your columns to export; empty means all | `[]` | `--source-column` | `--clear-source-columns` |
| `export.generated_columns` | response columns to export; empty means all | `[]` | `--generated-column` | `--clear-generated-columns` |
| `export.column_order` | columns to put first; the others follow, yours and then the response's | `[]` | `--column-order` | `--clear-column-order` |
| `export.display_names` | new headings, as `<column>=<name>` | `{}` | `--display-name` | `--clear-display-names` |
| `logging.console_level` | `DEBUG`, `INFO`, `WARNING` or `ERROR` | `INFO` | `--console-level` | set another value |
| `logging.file_level` | level written to the run's log | `DEBUG` | `--file-level` | set another value |
| `logging.file_path` | log file, relative to the run folder | `run.log` | `--file-path` | set another value |

The list options replace the whole saved value, so repeat every entry you want to keep.
`--display-name` adds to the saved headings.

## recipe.yaml

It is at `genmaster/projects/<project>/recipes/<name>/recipe.yaml`, beside copies of the prompt and
schema files. This is the recipe of [Your first run](../tutorial.md):

```yaml
recipe:
  name: v2
  created_at: '2026-12-23T14:27:50.813166Z'
input:
  selected_fields:
  - title
  - abstract
  attachment_path_fields: []
  provider_options_field:
prompt:
  mode: default
  system_prompt_file: system_prompt.txt
  user_suffix_file:
  prompt_file:
schema:
  structured_output: true
  schema_mode: schema-in-request
  schema_file: schema.json
generation:
  api_format: gemini
  model: gemini-3.1-flash-lite
  base_url:
  api_key_env: GEMINI_API_KEY
  max_output_tokens:
  thinking_level:
  media_resolution:
  concurrency: 2
  retry_count: 3
  strict_schema: false
  extra_body: {}
```

Options belong to `genmaster recipe create` and `genmaster recipe update`. The `--clear-...`
options belong to `update`.

| Key | Meaning | Default | Option | To clear |
|---|---|---|---|---|
| `recipe.name` | recipe name | | the `<name>` argument | |
| `recipe.created_at` | when it was created | | none | |
| `input.selected_fields` | columns sent as text | `[]` | `--field` | `--clear-fields` |
| `input.attachment_path_fields` | columns of file paths | `[]` | `--attachment-field` | `--clear-attachment-fields` |
| `input.provider_options_field` | column of extra settings for each row | empty | `--provider-options-field` | `--clear-provider-options-field` |
| `prompt.mode` | `default` or `customized` | required | `--prompt-mode` | |
| `prompt.system_prompt_file` | the prompt; the system prompt in customised mode | empty | `--prompt-instructions` | `--clear-prompt-instructions`, customised mode |
| `prompt.user_suffix_file` | text after each row, default mode | empty | `--prompt-user` | `--clear-prompt-user` |
| `prompt.prompt_file` | user prompt, customised mode | empty | `--prompt-user` | required in that mode |
| `schema.structured_output` | check responses against a schema | `false` | `--structured-output` | `--no-structured-output` |
| `schema.schema_mode` | `schema-in-request` or `schema-in-prompt` | `schema-in-request` | `--schema-mode` | |
| `schema.schema_file` | the schema | empty | `--schema` | `--no-structured-output` |
| `generation.api_format` | `gemini`, `openai-responses` or `openai-chat` | `gemini` | `--api-format` | |
| `generation.model` | model name | `gemini-3.8-flash`, `gemini` only | `--model` | |
| `generation.base_url` | address of the service | the provider's own | `--base-url` | `--clear-base-url` |
| `generation.api_key_env` | variable holding the key | required, except for an address on this computer | `--api-key-env` | `--api-key-env ""`, for an address on this computer |
| `generation.max_output_tokens` | longest response, 1 or more | not sent | `--max-output-tokens` | `--clear-max-output-tokens` |
| `generation.thinking_level` | reasoning effort | not sent | `--thinking-level` | `--clear-thinking-level` |
| `generation.media_resolution` | detail for Gemini images, video, PDFs | not sent | `--media-resolution` | `--clear-media-resolution` |
| `generation.concurrency` | requests at a time, 1 or more | `5` | `--concurrency` | |
| `generation.retry_count` | [automatic retries](statuses.md), 0 or more | `3` | `--retry-count` | |
| `generation.timeout_seconds` | seconds to wait for each response, 1 to 86400 | `120`, not written in the file | `--timeout-seconds` | `--timeout-seconds 120` |
| `generation.strict_schema` | ask for strict schema enforcement | `false` | `--strict-schema` | `--no-strict-schema` |
| `generation.extra_body` | extra settings | `{}` | `--extra-body`, `--extra-body-file` | `--extra-body '{}'` |

The default model is the one `genmaster recipe create --help` prints, and applies to `gemini`
only. The other formats need `--model`. The level settings
accept any non-empty text, and `"none"` is sent as a value.

## Settings by API format

The request field each setting becomes. A refused setting stops the recipe being saved.
`generation.concurrency`, `generation.retry_count` and `generation.timeout_seconds` are used by
GenMaster and never sent.

| Setting | gemini | openai-responses | openai-chat |
|---|---|---|---|
| `generation.max_output_tokens` | `generation_config.max_output_tokens` | `max_output_tokens` | `max_tokens` |
| `generation.thinking_level` | `generation_config.thinking_level` | `reasoning.effort` | `reasoning_effort` |
| `generation.media_resolution` | `resolution` on image, video and PDF parts | refused | refused |
| `generation.strict_schema` | refused | `text.format.strict` | `response_format.json_schema.strict` |
| `schema.schema_file`, sent in the request | `response_format` | `text.format` | `response_format` |
| `prompt.system_prompt_file`, the prompt | `system_instruction` | `instructions` | a `system` message |

The `gemini` and `openai-responses` formats also send `store: false`. It asks the provider not
to keep the request and is no guarantee. `openai-chat` and [Gemini batch](../how-to/batch.md)
send no `store` field. In a Gemini batch, the thinking level is sent in capitals under
`generation_config.thinking_config`, the schema under `generation_config.response_format.text`, and
`media_resolution` not at all.

## Extra settings that are refused

Extra settings are the request fields in `generation.extra_body`. GenMaster checks them when you
save the recipe, and again for each row's [own extra settings](../how-to/per-row.md). "yes" means
the format refuses the field.

| Extra setting | gemini | openai-responses | openai-chat | Allowed when |
|---|---|---|---|---|
| `extra_headers` | yes | yes | yes | |
| `extra_query` | yes | yes | yes | |
| `extra_body` | yes | yes | yes | |
| `timeout` | yes | yes | yes | |
| `tools` | yes | yes | yes | |
| `model` | yes | yes | yes | |
| `input` | yes | yes | | |
| `system_instruction` | yes | | | |
| `instructions` | | yes | | |
| `messages` | | | yes | |
| `store` | yes | yes | | |
| `stream` | yes | yes | yes | `false` |
| `background` | yes | yes | | `false` |
| `tool_choice` | | yes | yes | |
| `parallel_tool_calls` | | yes | yes | |
| `stream_options` | | yes | yes | |
| `functions` | | | yes | |
| `function_call` | | | yes | |
| `modalities` | | | yes | |
| `audio` | | | yes | |
| `n` | | | yes | `1` |
| `conversation` | | yes | | |
| `previous_response_id` | | yes | | |
| `prompt` | | yes | | |
| `agent` | yes | | | |
| `agent_config` | yes | | | |
| `previous_interaction_id` | yes | | | |
| `environment` | yes | | | |
| `cached_content` | yes | | | |
| `webhook_config` | yes | | | |
| `response_mime_type` | yes | | | |
| `response_modalities` | yes | | | `["text"]` |
| `generation_config.tool_choice` | yes | | | |
| `generation_config.image_config` | yes | | | |
| `generation_config.speech_config` | yes | | | |
| `generation_config.video_config` | yes | | | |

Some extra settings are refused only in combination with a setting:

- A thinking field while `generation.thinking_level` is set, or a length field while
  `generation.max_output_tokens` is set.
- Both `max_tokens` and `max_completion_tokens` in `openai-chat`.
- A response format, `response_format` or `text.format`, while the schema goes in the request. At
  other times a schema is still refused. `gemini` then allows one entry,
  `{"type": "text", "mime_type": "application/json"}`, and the OpenAI formats allow the `text` and
  `json_object` types.
- In the OpenAI formats, `prompt_cache_options.prewarm` when it is on, and
  `prompt_cache_options.comparison_response_id`.

Everything else is added to the request as written, without checking. A field passing here
does not mean the provider uses it.

## Edit the files by hand

You can edit both files, though the commands check more as they save.

- `recipe.yaml` refuses a section or key it does not know.
- `project.yaml` accepts an unknown key and drops it at the next `project update`.
- A mistake in either file is refused with the file's name and the line or setting at fault.
  `project list` still shows every project.
- You can edit the copied prompt and schema files too. The next preview uses them.
- A change to a recipe makes a saved preview unusable, so preview again. Runs you already have
  keep their own frozen copy.
