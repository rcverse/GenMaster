# Project and recipe settings

Every project has a `project.yaml`, and every recipe a `recipe.yaml`. This page lists each key,
its default and the command that changes it.

## project.yaml

It is at `genmaster/projects/PROJECT/project.yaml`. A new project's file:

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
clear a value, use `genmaster project configure PROJECT`, which `update` cannot do.

| Key | Meaning | Default | Option | To clear |
|---|---|---|---|---|
| `project.name` | project name | | set by `project create` | |
| `project.created_at` | when it was created | | none | |
| `project.source_file` | the data copy; leave as it is | `source.csv` | none | |
| `project.default_recipe` | recipe used when a command names none | empty | `--default-recipe` | `--section defaults` |
| `project.recipe_field` | column that [chooses each row's recipe](../how-to/per-row.md) | empty | `--recipe-field` | `--section defaults` |
| `project.default_sample_set` | sample set used when a sample run names none | empty | `--default-sample-set` | `--section defaults` |
| `export.source_columns` | your columns to export; empty means all | `[]` | `--source-column` | `--section export` |
| `export.generated_columns` | answer columns to export; empty means all | `[]` | `--generated-column` | `--section export` |
| `export.column_order` | order of columns; empty means yours, then the answer's | `[]` | `--column-order` | `--section export` |
| `export.display_names` | new headings, as `COLUMN=NAME` | `{}` | `--display-name` | edit the file |
| `logging.console_level` | `DEBUG`, `INFO`, `WARNING` or `ERROR` | `INFO` | `--console-level` | set another value |
| `logging.file_level` | level written to the run's log | `DEBUG` | `--file-level` | set another value |
| `logging.file_path` | log file, relative to the run folder | `run.log` | `--file-path` | set another value |

The list options and `--display-name` replace the whole saved value, so repeat every entry you
want to keep.

## recipe.yaml

It is at `genmaster/projects/PROJECT/recipes/NAME/recipe.yaml`, beside copies of the prompt and
schema files. This is the [tutorial](../tutorial.md) recipe:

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
| `recipe.name` | recipe name | | the `NAME` argument | |
| `recipe.created_at` | when it was created | | none | |
| `input.selected_fields` | columns sent as text | `[]` | `--field` | `--clear-fields` |
| `input.attachment_path_fields` | columns of file paths | `[]` | `--attachment-field` | `--clear-attachment-fields` |
| `input.provider_options_field` | column of per-row extras | empty | `--provider-options-field` | `--clear-provider-options-field` |
| `prompt.mode` | `default` or `customized` | required | `--prompt-mode` | |
| `prompt.system_prompt_file` | instructions | empty | `--prompt-instructions` | `--clear-prompt-instructions`, customised mode |
| `prompt.user_suffix_file` | text after each row, default mode | empty | `--prompt-user` | `--clear-prompt-user` |
| `prompt.prompt_file` | user template, customised mode | empty | `--prompt-user` | required in that mode |
| `schema.structured_output` | check answers against a schema | `false` | `--structured-output` | `--no-structured-output` |
| `schema.schema_mode` | `schema-in-request` or `schema-in-prompt` | `schema-in-request` | `--schema-mode` | |
| `schema.schema_file` | the schema | empty | `--schema` | `--no-structured-output` |
| `generation.api_format` | `gemini`, `openai-responses` or `openai-chat` | `gemini` | `--api-format` | |
| `generation.model` | model name | see below | `--model` | |
| `generation.base_url` | address of the service | the provider's own | `--base-url` | `--clear-base-url` |
| `generation.api_key_env` | variable holding the key | required | `--api-key-env` | |
| `generation.max_output_tokens` | longest answer, 1 or more | not sent | `--max-output-tokens` | `--clear-max-output-tokens` |
| `generation.thinking_level` | reasoning effort | not sent | `--thinking-level` | `--clear-thinking-level` |
| `generation.media_resolution` | detail for Gemini images, video, PDFs | not sent | `--media-resolution` | `--clear-media-resolution` |
| `generation.concurrency` | requests at a time, 1 or more | `5` | `--concurrency` | |
| `generation.retry_count` | [automatic retries](statuses.md), 0 or more | `3` | `--retry-count` | |
| `generation.strict_schema` | ask for strict schema enforcement | `false` | `--strict-schema` | `--no-strict-schema` |
| `generation.extra_body` | extra request fields | `{}` | `--extra-body`, `--extra-body-file` | `--extra-body '{}'` |

The default model applies to `gemini` only. It is the one `genmaster recipe create --help`
prints, at present `gemini-3.8-flash`. The other formats need `--model`. The level settings
accept any non-empty text, and `"none"` is sent as a value.

## Settings by API format

The request field each setting becomes. A refused setting stops the recipe being saved.
`concurrency` and `retry_count` are used by GenMaster and never sent.

| Setting | gemini | openai-responses | openai-chat |
|---|---|---|---|
| `max_output_tokens` | `generation_config.max_output_tokens` | `max_output_tokens` | `max_tokens` |
| `thinking_level` | `generation_config.thinking_level` | `reasoning.effort` | `reasoning_effort` |
| `media_resolution` | `resolution` on image, video and PDF parts | refused | refused |
| `strict_schema` | refused | `text.format.strict` | `response_format.json_schema.strict` |
| schema, in request | `response_format` | `text.format` | `response_format` |
| instructions | `system_instruction` | `instructions` | a `system` message |

The `gemini` and `openai-responses` formats also send `store: false`. It asks the provider not
to keep the request and is no guarantee. `openai-chat` and [Gemini batch](../how-to/batch.md)
send no `store` field. Gemini batch spells the thinking field
`thinking_config.thinking_level`, and does not send `media_resolution`.

## Extras that are refused

GenMaster checks extras when you save the recipe, and again for each row's [own
extras](../how-to/per-row.md). It refuses these:

| Refused | gemini | openai-responses | openai-chat |
|---|---|---|---|
| `extra_headers`, `extra_query`, `extra_body`, `timeout` | yes | yes | yes |
| `tools` | yes | yes | yes |
| `model` | yes | yes | yes |
| `input` | yes | yes | |
| `system_instruction` | yes | | |
| `instructions` | | yes | |
| `messages` | | | yes |
| `store` | yes | yes | |
| `stream`, unless `false` | yes | yes | yes |
| `background`, unless `false` | yes | yes | |
| `tool_choice`, `parallel_tool_calls`, `stream_options` | | yes | yes |
| `functions`, `function_call`, `modalities`, `audio` | | | yes |
| `n`, unless `1` | | | yes |
| `conversation`, `previous_response_id`, `prompt` | | yes | |
| `agent`, `agent_config`, `previous_interaction_id` | yes | | |
| `environment`, `cached_content`, `webhook_config` | yes | | |

For `gemini`, these are refused too: `response_mime_type`, any `response_modalities` other than
`["text"]`, and `tool_choice`, `image_config`, `speech_config` or `video_config` inside
`generation_config`.

Some extras are refused only in combination with a setting:

- A thinking field while `thinking_level` is set, or a length field while `max_output_tokens`
  is set.
- Both `max_tokens` and `max_completion_tokens`.
- A response format while the schema goes in the request. At other times only the plain JSON
  object mode is allowed, never a schema.
- In the OpenAI formats, `prompt_cache_options.prewarm` and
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
