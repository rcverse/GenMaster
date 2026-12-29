# 配置项说明

每个项目都有一份 `project.yaml`，每份任务方案都有一份 `recipe.yaml`。本页列出每个配置项、默认值以及修改它所对应的命令。

## project.yaml

文件位于 `genmaster/projects/<project>/project.yaml`。新建项目的默认内容如下：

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

除特别注明外，下表中的选项均属于 `genmaster project update`。如需清空已保存的值，向 `update` 传入最后一列对应的选项即可。

| 配置项 | 含义 | 默认值 | 设置选项 | 清空方式 |
|---|---|---|---|---|
| `project.name` | 项目名称 | | 创建时由 `project create` 指定 | |
| `project.created_at` | 创建时间 | | 无 | |
| `project.source_file` | 导入的数据副本，请勿随意改动 | `source.csv` | 无 | |
| `project.default_recipe` | 命令未指定方案时使用的默认方案 | 空 | `--default-recipe` | `--clear-default-recipe` |
| `project.recipe_field` | [按行指定方案](../how-to/per-row.md)的数据列 | 空 | `--recipe-field` | `--clear-recipe-field` |
| `project.default_sample_set` | `sample run` 未指定测试集时使用的默认测试集 | 空 | `--default-sample-set` | `--clear-default-sample-set` |
| `export.source_columns` | 导出时保留的原始数据列，留空表示全部导出 | `[]` | `--source-column` | `--clear-source-columns` |
| `export.generated_columns` | 导出时保留的模型返回列，留空表示全部导出 | `[]` | `--generated-column` | `--clear-generated-columns` |
| `export.column_order` | 排在最前面的列；其余列按先原始列后返回列的顺序紧随其后 | `[]` | `--column-order` | `--clear-column-order` |
| `export.display_names` | 导出表头重命名，格式为 `<column>=<name>` | `{}` | `--display-name` | `--clear-display-names` |
| `logging.console_level` | 终端日志级别：`DEBUG`、`INFO`、`WARNING` 或 `ERROR` | `INFO` | `--console-level` | 设为其他取值 |
| `logging.file_level` | 写入执行日志文件的日志级别 | `DEBUG` | `--file-level` | 设为其他取值 |
| `logging.file_path` | 日志文件路径，相对于执行目录 | `run.log` | `--file-path` | 设为其他取值 |

列表型选项会整体替换已保存的值，因此需要保留多个条目时请重复传入。`--display-name` 则会在已保存的表头重命名基础上追加或更新。

## recipe.yaml

文件位于 `genmaster/projects/<project>/recipes/<name>/recipe.yaml`，同目录下还会保存提示词和 Schema 文件的副本。下面展示[第一次使用](../tutorial.md)中的示例方案：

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

下表中的选项适用于 `genmaster recipe create` 和 `genmaster recipe update`，其中 `--clear-...` 选项仅用于 `update`。

| 配置项 | 含义 | 默认值 | 设置选项 | 清空方式 |
|---|---|---|---|---|
| `recipe.name` | 任务方案名称 | | `<name>` 参数 | |
| `recipe.created_at` | 创建时间 | | 无 | |
| `input.selected_fields` | 作为文本发送的数据列 | `[]` | `--field` | `--clear-fields` |
| `input.attachment_path_fields` | 存放附件路径的数据列 | `[]` | `--attachment-field` | `--clear-attachment-fields` |
| `input.provider_options_field` | 存放每行独立附加参数的数据列 | 空 | `--provider-options-field` | `--clear-provider-options-field` |
| `prompt.mode` | `default` 或 `customized` | 必填 | `--prompt-mode` | |
| `prompt.system_prompt_file` | 默认模式下的提示词；自定义模板模式下的系统提示词 | 空 | `--prompt-instructions` | `--clear-prompt-instructions`（仅自定义模板模式） |
| `prompt.user_suffix_file` | 默认模式下追加在每行数据后的后缀文本 | 空 | `--prompt-user` | `--clear-prompt-user` |
| `prompt.prompt_file` | 自定义模板模式下的用户提示词 | 空 | `--prompt-user` | 该模式下必填 |
| `schema.structured_output` | 是否按 Schema 校验返回结果 | `false` | `--structured-output` | `--no-structured-output` |
| `schema.schema_mode` | `schema-in-request` 或 `schema-in-prompt` | `schema-in-request` | `--schema-mode` | |
| `schema.schema_file` | Schema 文件（定义输出字段和格式的标准 JSON Schema 规则） | 空 | `--schema` | `--no-structured-output` |
| `generation.api_format` | `gemini`、`openai-responses` 或 `openai-chat` | `gemini` | `--api-format` | |
| `generation.model` | 模型名称 | 仅 `gemini` 默认为 `gemini-3.8-flash` | `--model` | |
| `generation.base_url` | 服务接口地址 | 服务商默认地址 | `--base-url` | `--clear-base-url` |
| `generation.api_key_env` | 存放 API Key 的环境变量名 | 必填，本机地址除外 | `--api-key-env` | `--api-key-env ""`（仅限本机地址） |
| `generation.max_output_tokens` | 最大输出长度，最小为 1 | 不发送 | `--max-output-tokens` | `--clear-max-output-tokens` |
| `generation.thinking_level` | 思考深度 | 不发送 | `--thinking-level` | `--clear-thinking-level` |
| `generation.media_resolution` | Gemini 图片、视频和 PDF 附件的清晰度 | 不发送 | `--media-resolution` | `--clear-media-resolution` |
| `generation.concurrency` | 同时发送的最大请求数，最小为 1 | `5` | `--concurrency` | |
| `generation.retry_count` | [自动重试](statuses.md)次数，最小为 0 | `3` | `--retry-count` | |
| `generation.timeout_seconds` | 等待单次响应的秒数，范围 1 到 86400 | `120`（默认不写入文件） | `--timeout-seconds` | `--timeout-seconds 120` |
| `generation.strict_schema` | 是否请求严格 Schema 校验 | `false` | `--strict-schema` | `--no-strict-schema` |
| `generation.extra_body` | 透传给服务商的附加参数 | `{}` | `--extra-body`、`--extra-body-file` | `--extra-body '{}'` |

默认模型即 `genmaster recipe create --help` 打印的型号，且仅适用于 `gemini` 格式；其他格式必须显式传入 `--model`。各类级别配置项接受任意非空文本，传入 `"none"` 时也会作为字面值发给服务商，而不会当作未设置处理。

## 按 API 格式映射的请求字段 {#settings-by-api-format}

下表列出各配置项最终会转换成请求里的哪个字段。如果某项配置被当前格式拒绝，方案将无法保存。`generation.concurrency`、`generation.retry_count` 和 `generation.timeout_seconds` 只由 GenMaster 本身控制，从不发给服务商。

| 配置项 | gemini | openai-responses | openai-chat |
|---|---|---|---|
| `generation.max_output_tokens` | `generation_config.max_output_tokens` | `max_output_tokens` | `max_tokens` |
| `generation.thinking_level` | `generation_config.thinking_level` | `reasoning.effort` | `reasoning_effort` |
| `generation.media_resolution` | 图片、视频和 PDF 片段上的 `resolution` | 拒绝 | 拒绝 |
| `generation.strict_schema` | 拒绝 | `text.format.strict` | `response_format.json_schema.strict` |
| `schema.schema_file`（随请求发送时） | `response_format` | `text.format` | `response_format` |
| `prompt.system_prompt_file`（提示词） | `system_instruction` | `instructions` | 一条 `system` 消息 |

`gemini` 和 `openai-responses` 格式还会额外发送 `store: false`，请求服务商不要保留该请求内容，但这并不构成绝对保证。`openai-chat` 和 [Gemini Batch](../how-to/batch.md) 不发送 `store` 字段。在 Gemini Batch 中，思考深度会以大写形式放在 `generation_config.thinking_config` 下，Schema 放在 `generation_config.response_format.text` 下，且不发送 `media_resolution`。

## 被拒绝的附加参数 {#extra-settings-that-are-refused}

附加参数指写在 `generation.extra_body` 里的请求字段。GenMaster 会在保存方案时校验这些字段，也会在执行前逐行校验[各行自己的附加参数](../how-to/per-row.md)。表格中写「是」表示该格式拒绝此字段。

| 附加参数 | gemini | openai-responses | openai-chat | 允许的取值 |
|---|---|---|---|---|
| `extra_headers` | 是 | 是 | 是 | |
| `extra_query` | 是 | 是 | 是 | |
| `extra_body` | 是 | 是 | 是 | |
| `timeout` | 是 | 是 | 是 | |
| `tools` | 是 | 是 | 是 | |
| `model` | 是 | 是 | 是 | |
| `input` | 是 | 是 | | |
| `system_instruction` | 是 | | | |
| `instructions` | | 是 | | |
| `messages` | | | 是 | |
| `store` | 是 | 是 | | |
| `stream` | 是 | 是 | 是 | `false` |
| `background` | 是 | 是 | | `false` |
| `tool_choice` | | 是 | 是 | |
| `parallel_tool_calls` | | 是 | 是 | |
| `stream_options` | | 是 | 是 | |
| `functions` | | | 是 | |
| `function_call` | | | 是 | |
| `modalities` | | | 是 | |
| `audio` | | | 是 | |
| `n` | | | 是 | `1` |
| `conversation` | | 是 | | |
| `previous_response_id` | | 是 | | |
| `prompt` | | 是 | | |
| `agent` | 是 | | | |
| `agent_config` | 是 | | | |
| `previous_interaction_id` | 是 | | | |
| `environment` | 是 | | | |
| `cached_content` | 是 | | | |
| `webhook_config` | 是 | | | |
| `response_mime_type` | 是 | | | |
| `response_modalities` | 是 | | | `["text"]` |
| `generation_config.tool_choice` | 是 | | | |
| `generation_config.image_config` | 是 | | | |
| `generation_config.speech_config` | 是 | | | |
| `generation_config.video_config` | 是 | | | |

部分附加参数仅在与其他配置冲突时才会被拒绝：

- 已设置 `generation.thinking_level` 时不能再传思考深度字段，已设置 `generation.max_output_tokens` 时不能再传输出长度字段。
- 在 `openai-chat` 中不能同时传 `max_tokens` 和 `max_completion_tokens`。
- 通过请求发送 Schema 时，不能再传 `response_format` 或 `text.format`。其他情况下也不能传入 Schema 定义：`gemini` 只允许 `{"type": "text", "mime_type": "application/json"}`，两种 OpenAI 格式只允许 `text` 和 `json_object` 类型。
- 在两种 OpenAI 格式中，拒绝开启 `prompt_cache_options.prewarm`，也拒绝 `prompt_cache_options.comparison_response_id`。

除此之外的其余字段都会按原样加入请求，不做校验。这里放行并不代表服务商一定支持或使用该字段。

## 手动编辑配置文件 {#edit-the-files-by-hand}

这两份 YAML 文件都可以手动修改，不过通过命令保存时会做更完整的检查：

- `recipe.yaml` 会拒绝不认识的分组或配置键。
- `project.yaml` 会忽略未知的配置键，并在下次执行 `project update` 时清除它们。
- 任一文件有语法或取值错误时，报错会指出文件名及出错的行号或配置项；`project list` 仍会显示所有项目。
- 方案目录里复制过来的提示词和 Schema 文件也可以直接修改，下一次预览就会读取更新后的内容。
- 修改方案后，之前保存的预览会失效，需要重新预览。已经启动的执行记录保留着锁定快照，不会受到影响。
