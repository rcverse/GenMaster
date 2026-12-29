# `genmaster recipe`

任务方案（简称方案）是一次执行所需配置的完整集合：提示词、要发送的列、模型和执行参数。本页命令用于创建、查看、修改和复制方案。按流程操作请看[配置任务方案](../how-to/recipe.md)。

每份方案保存在 `projects/<project>/recipes/<name>/` 目录下，包含 `recipe.yaml` 以及提示词和 Schema 文件的副本。本页命令均不会向服务商发请求，也不会读取你的 API Key。

GenMaster 不提供删除方案的命令，因为历史执行记录会引用它所使用的方案；需要替换方案时，起一个新名称新建一份即可。

## `genmaster recipe create`

在项目中保存一份新的任务方案：提示词、发送列、模型和执行参数。

<!-- cli: genmaster recipe create -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 新建任务方案目录，并复制提示词与 Schema 文件。 | 是。 |

```text
genmaster recipe create <project> <name> [OPTIONS]
```

```bash
genmaster recipe create <project> <recipe> --prompt-mode default \
  --prompt-instructions <prompt.txt> --field <column> \
  --structured-output --schema <schema.json> --api-format gemini \
  --model <model> --api-key-env GEMINI_API_KEY --concurrency 2
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 所属项目名称。 |
| `<name>` | 新任务方案名称。 |

| 提示词 | 作用 |
| --- | --- |
| `--prompt-mode <mode>` | 请求的组装方式：`default` 按“提示词 + 选中列 + 可选后缀”发送；`customized` 发送带 `{column}` 占位符的用户提示词及可选的系统提示词。在 `recipe update` 中省略则保持不变。 可选值：`default`, `customized`。 **必填。** |
| `--prompt-instructions <file>` | 提示词文件路径。在 `default` 模式下必填且原样发送；在 `customized` 模式下为可选的系统提示词文件，支持 `{column}` 占位符。在 `recipe update` 中省略则保留原值。 |
| `--prompt-user <file>` | 提示词文件路径。在 `default` 模式下作为可选的固定后缀附在末尾；在 `customized` 模式下为必填的完整用户提示词。在 `recipe update` 中省略则保留原值。 |

| 数据与附件 | 作用 |
| --- | --- |
| `--field <column>` | 可重复指定每行要发送的 CSV 列名，省略则不发送任何列；在 `recipe update` 中会替换已有列表，清空请用 `--clear-fields`。 |
| `--attachment-field <column>` | 可重复指定，填写包含附件路径的 CSV 列名，留空单元格表示无附件；在 `recipe update` 中会替换已有附件列，清空请用 `--clear-attachment-fields`。 |
| `--provider-options-field <column>` | 指定 CSV 中存放每行附加参数（JSON 对象）的列名；三种协议的常规执行均支持，Gemini Batch 会拒绝。在 `recipe update` 中可用 `--clear-provider-options-field` 移除。 |

| 返回格式 | 作用 |
| --- | --- |
| `--structured-output` / `--no-structured-output` | 开启或关闭按 `--schema` 校验返回结果；开启时必须同时指定 `--schema`。 默认值：`--no-structured-output`。 |
| `--schema <path>` | 用于结构化输出的 JSON Schema 文件路径。 |
| `--schema-mode <mode>` | Schema 的传递方式：随服务商请求参数发送（`schema-in-request`），或附在提示词末尾（`schema-in-prompt`）。`schema-in-prompt` 需要先开启结构化输出。在 `recipe update` 中省略则保留原值。 可选值：`schema-in-request`, `schema-in-prompt`。 默认值：`schema-in-request`。 |
| `--strict-schema` / `--no-strict-schema` | 开启或关闭向服务商请求严格 Schema 约束；仅在开启结构化输出时有效。 默认值：`--no-strict-schema`。 |

| 服务商与模型 | 作用 |
| --- | --- |
| `--api-format <format>` | 指定或修改 GenMaster 发送请求的协议格式：`gemini`（Google Gemini API）、`openai-responses`（OpenAI Responses 格式）或 `openai-chat`（OpenAI Chat Completions 格式）。两种 OpenAI 格式均适用于 OpenAI 或任何声明兼容对应协议的接口地址；修改格式时需显式重新指定 `--model` 及已保存的接口路由配置。 可选值：`gemini`, `openai-responses`, `openai-chat`。 默认值：`gemini`。 |
| `--model <model>` | 发给服务商的模型名称。在创建或 `run one-shot` 中，使用 `gemini` 格式时默认为 `gemini-3.8-flash`，其他格式下必填；在 `recipe update` 中修改协议格式时必须同时指定。 |
| `--base-url <url>` | 在支持的协议下指定自定义服务商接口地址（包括 Gemini 代理地址）；在 `recipe update` 中可设置、保持或按新协议重新指定。 |
| `--api-key-env <env-var>` | 存放 API Key 的环境变量名称，例如 `GEMINI_API_KEY`。请只填变量名，不要直接写密钥。除本机 `--base-url` 外均需提供；在 `recipe update` 中修改协议格式时必须显式传入，传空字符串可清除以改用本机接口地址。 |
| `--max-output-tokens <n>` | 在 `openai-chat` 中对应 `max_tokens`，在 `openai-responses` 和 `gemini` 中对应 `max_output_tokens`。若服务商使用其他字段名，请留空此项并改用 `generation.extra_body`。必须大于等于 1。 |
| `--thinking-level <level>` | 在 `openai-chat` 中对应 `reasoning_effort`，在 `openai-responses` 中对应 `reasoning.effort`，在 `gemini` 中对应 `thinking_level`。支持哪些取值以及是否生效取决于服务商和模型；省略则用模型默认设置，传入字面值 `none` 会作为参数值发送。 |
| `--media-resolution <level>` | 设置 Gemini 图片、视频与 PDF 附件的清晰度（例如 `low`、`medium`、`high`、`ultra_high`）；省略时使用模型默认值。 |
| `--extra-body <json>` | 可重复传入 JSON 对象，向服务商原样透传附加参数；顶层键重复时拒绝。在 `recipe update` 中会替换原有附加参数，传 `{}` 可清空，省略则保留原值。 |
| `--extra-body-file <path>` | 可重复传入保存有 JSON 对象的本地文件，创建或更新时导入，并与 `--extra-body` 合并（不允许顶层键重复）。在 `recipe update` 中会替换原有附加参数，传 `{}` 可清空。 |

| 并发与重试 | 作用 |
| --- | --- |
| `--concurrency <n>` | 最大并发请求数，必须大于等于 1。 默认值：`5`。 |
| `--retry-count <n>` | 当传输层确认请求未发出、收到 `429` 或收到带有效 `Retry-After` 的 `503` 时自动重试的额外次数；上述情形共用同一预算，必须大于等于 0。 默认值：`3`。 |
| `--timeout-seconds <n>` | 每次请求等待返回结果的秒数（在方案配置中范围为 1 到 86400，较慢的服务档位可能需要 900 以上；不会发给服务商，也不用于 Gemini Batch）。在 `run resume` 中仅覆盖本次断点续跑的等待时间，不修改原方案配置。 默认值：`120`。 |

<!-- /cli -->

**结果。** 新建方案目录。你传入的提示词和 Schema 文件会被复制进去，分别保存为 `system_prompt.txt`、`user_suffix.txt`、`prompt.txt` 和 `schema.json`；之后修改原文件不会影响这份方案。

指定的列名必须存在于项目源数据中，方案名称也不能与现有方案重复。保存前 GenMaster 会按所选 API 格式校验各项设置。

另见：[配置任务方案](../how-to/recipe.md)、关于格式、模型和附加参数的[接入模型](../how-to/provider.md)、关于 Schema 选项的[获取结构化输出](../how-to/structured-answers.md)、关于 `--provider-options-field` 的[按行指定方案](../how-to/per-row.md)，以及[配置项说明](../reference/settings.md)。

## `genmaster recipe list`

列出项目下的所有任务方案。

<!-- cli: genmaster recipe list -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 无。 | 是。 |

```text
genmaster recipe list <project>
```

```bash
genmaster recipe list <project>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 要列出任务方案的项目名称。 |

<!-- /cli -->

**结果。** 显示每份方案的名称、提示词模式、所选模型，以及是否启用结构化输出。

另见：查看单份方案详情的 [`recipe show`](#genmaster-recipe-show)。

## `genmaster recipe show`

显示某份任务方案的全部配置与关联文件名。

<!-- cli: genmaster recipe show -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 无。 | 是。 |

```text
genmaster recipe show <project> <name>
```

```bash
genmaster recipe show <project> <recipe>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 所属项目名称。 |
| `<name>` | 要查看的任务方案名称。 |

<!-- /cli -->

**结果。** 列出每项配置取值以及方案目录内保存的文件名；不会打印提示词或 Schema 的正文。

另见：查看某一行实际拼装出来的完整请求请看[检查单行完整请求](../how-to/try.md#see-one-finished-request)，以及[配置项说明](../reference/settings.md)。

## `genmaster recipe update`

修改已保存任务方案的配置或文件。

<!-- cli: genmaster recipe update -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 修改任务方案目录；已有的执行记录会继续保留各自锁定快照的副本。 | 是。 |

```text
genmaster recipe update <project> <name> [OPTIONS]
```

```bash
genmaster recipe update <project> <recipe> --concurrency 2
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 所属项目名称。 |
| `<name>` | 要修改的任务方案名称。 |

| 提示词 | 作用 |
| --- | --- |
| `--prompt-mode <mode>` | 请求的组装方式：`default` 按“提示词 + 选中列 + 可选后缀”发送；`customized` 发送带 `{column}` 占位符的用户提示词及可选的系统提示词。在 `recipe update` 中省略则保持不变。 可选值：`default`, `customized`。 |
| `--prompt-instructions <file>` | 提示词文件路径。在 `default` 模式下必填且原样发送；在 `customized` 模式下为可选的系统提示词文件，支持 `{column}` 占位符。在 `recipe update` 中省略则保留原值。 |
| `--prompt-user <file>` | 提示词文件路径。在 `default` 模式下作为可选的固定后缀附在末尾；在 `customized` 模式下为必填的完整用户提示词。在 `recipe update` 中省略则保留原值。 |
| `--clear-prompt-instructions` | 移除可选的自定义系统提示词；`default` 模式下必须保留提示词。 |
| `--clear-prompt-user` | 移除可选的 `default` 模式用户提示词后缀。 |

| 数据与附件 | 作用 |
| --- | --- |
| `--field <column>` | 可重复指定每行要发送的 CSV 列名，省略则不发送任何列；在 `recipe update` 中会替换已有列表，清空请用 `--clear-fields`。 |
| `--clear-fields` | 清空要发送的数据列；不能与 `--field` 同时使用。 |
| `--attachment-field <column>` | 可重复指定，填写包含附件路径的 CSV 列名，留空单元格表示无附件；在 `recipe update` 中会替换已有附件列，清空请用 `--clear-attachment-fields`。 |
| `--clear-attachment-fields` | 清空已保存的附件路径列；不能与 `--attachment-field` 同时使用。 |
| `--provider-options-field <column>` | 指定 CSV 中存放每行附加参数（JSON 对象）的列名；三种协议的常规执行均支持，Gemini Batch 会拒绝。在 `recipe update` 中可用 `--clear-provider-options-field` 移除。 |
| `--clear-provider-options-field` | 清除按行读取附加参数的列；不能与 `--provider-options-field` 同时使用。 |

| 返回格式 | 作用 |
| --- | --- |
| `--structured-output` / `--no-structured-output` | 开启或关闭按 `--schema` 校验返回结果；开启时必须同时指定 `--schema`。 |
| `--schema <path>` | 用于结构化输出的 JSON Schema 文件路径。 |
| `--schema-mode <mode>` | Schema 的传递方式：随服务商请求参数发送（`schema-in-request`），或附在提示词末尾（`schema-in-prompt`）。`schema-in-prompt` 需要先开启结构化输出。在 `recipe update` 中省略则保留原值。 可选值：`schema-in-request`, `schema-in-prompt`。 |
| `--clear-schema` | 清除已保存的 Schema；不能与 `--schema` 同时使用。 |
| `--strict-schema` / `--no-strict-schema` | 开启或关闭向服务商请求严格 Schema 约束；仅在开启结构化输出时有效。 |

| 服务商与模型 | 作用 |
| --- | --- |
| `--api-format <format>` | 指定或修改 GenMaster 发送请求的协议格式：`gemini`（Google Gemini API）、`openai-responses`（OpenAI Responses 格式）或 `openai-chat`（OpenAI Chat Completions 格式）。两种 OpenAI 格式均适用于 OpenAI 或任何声明兼容对应协议的接口地址；修改格式时需显式重新指定 `--model` 及已保存的接口路由配置。 可选值：`gemini`, `openai-responses`, `openai-chat`。 |
| `--model <model>` | 发给服务商的模型名称。在创建或 `run one-shot` 中，使用 `gemini` 格式时默认为 `gemini-3.8-flash`，其他格式下必填；在 `recipe update` 中修改协议格式时必须同时指定。 |
| `--base-url <url>` | 在支持的协议下指定自定义服务商接口地址（包括 Gemini 代理地址）；在 `recipe update` 中可设置、保持或按新协议重新指定。 |
| `--clear-base-url` | 清除已保存的服务商接口地址。 |
| `--api-key-env <env-var>` | 存放 API Key 的环境变量名称，例如 `GEMINI_API_KEY`。请只填变量名，不要直接写密钥。除本机 `--base-url` 外均需提供；在 `recipe update` 中修改协议格式时必须显式传入，传空字符串可清除以改用本机接口地址。 |
| `--max-output-tokens <n>` | 在 `openai-chat` 中对应 `max_tokens`，在 `openai-responses` 和 `gemini` 中对应 `max_output_tokens`。若服务商使用其他字段名，请留空此项并改用 `generation.extra_body`。必须大于等于 1。 |
| `--clear-max-output-tokens` | 清除最大输出 token 限制。 |
| `--thinking-level <level>` | 在 `openai-chat` 中对应 `reasoning_effort`，在 `openai-responses` 中对应 `reasoning.effort`，在 `gemini` 中对应 `thinking_level`。支持哪些取值以及是否生效取决于服务商和模型；省略则用模型默认设置，传入字面值 `none` 会作为参数值发送。 |
| `--clear-thinking-level` | 清除思考深度设置。 |
| `--media-resolution <level>` | 设置 Gemini 图片、视频与 PDF 附件的清晰度（例如 `low`、`medium`、`high`、`ultra_high`）；省略时使用模型默认值。 |
| `--clear-media-resolution` | 清除媒体附件清晰度设置。 |
| `--extra-body <json>` | 可重复传入 JSON 对象，向服务商原样透传附加参数；顶层键重复时拒绝。在 `recipe update` 中会替换原有附加参数，传 `{}` 可清空，省略则保留原值。 |
| `--extra-body-file <path>` | 可重复传入保存有 JSON 对象的本地文件，创建或更新时导入，并与 `--extra-body` 合并（不允许顶层键重复）。在 `recipe update` 中会替换原有附加参数，传 `{}` 可清空。 |

| 并发与重试 | 作用 |
| --- | --- |
| `--concurrency <n>` | 最大并发请求数，必须大于等于 1。 |
| `--retry-count <n>` | 当传输层确认请求未发出、收到 `429` 或收到带有效 `Retry-After` 的 `503` 时自动重试的额外次数；上述情形共用同一预算，必须大于等于 0。 |
| `--timeout-seconds <n>` | 每次请求等待返回结果的秒数（在方案配置中范围为 1 到 86400，较慢的服务档位可能需要 900 以上；不会发给服务商，也不用于 Gemini Batch）。在 `run resume` 中仅覆盖本次断点续跑的等待时间，不修改原方案配置。 |

<!-- /cli -->

**结果。** 把修改写回方案目录。此前已经发起的执行记录保留着锁定快照里的旧副本，不会受影响。

未在命令中传入的选项保持原样不变（包括 `--structured-output` 和 `--strict-schema`，不传即沿用原值）。修改后的整份方案会按新建方案同样的规则重新校验。可重复传入的列选项和附加参数会整体替换原配置；在同一条命令里对同一项同时设置和清空会被拒绝。

部分改动必须同时提供配套选项：

| 要做的修改 | 必须同时传入 |
|---|---|
| 切换提示词模式 | 新模式所需的提示词文件（不会自动沿用旧模式的文件） |
| 开启结构化输出 | `--schema` |
| 在启用严格模式的情况下关闭结构化输出 | `--no-strict-schema` |
| 切换 API 格式 | `--model` 和 `--api-key-env`；如果原方案保存过自定义接口地址，还需传入 `--base-url` 或 `--clear-base-url` |

传入 `--no-structured-output` 关闭结构化输出时，会一并移除已保存的 Schema 文件引用。

另见：[配置任务方案](../how-to/recipe.md)、保留旧版本的 [`recipe duplicate`](#genmaster-recipe-duplicate)。

## `genmaster recipe duplicate`

把一份任务方案的配置和文件复制为新名称。

<!-- cli: genmaster recipe duplicate -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 新建任务方案目录。 | 是。 |

```text
genmaster recipe duplicate <project> <source> <target>
```

```bash
genmaster recipe duplicate <project> <source-recipe> <new-recipe>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 所属项目名称。 |
| `<source>` | 要复制的原任务方案名称。 |
| `<target>` | 复制后的新任务方案名称。 |

<!-- /cli -->

**结果。** 新建一份方案目录，原方案保持不变。

目标名称不能已存在。如果源方案因为过时或手动改坏而无法通过当前校验，命令会拒绝复制。

另见：[`recipe update`](#genmaster-recipe-update)、[对比方案](../how-to/compare.md)。

## `genmaster recipe configure`

通过交互式问答新建或修改一份任务方案。

<!-- cli: genmaster recipe configure -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 确认后写入任务方案目录。 | 否，需要在终端里交互回答问题。 |

```text
genmaster recipe configure <project> <name>
```

```bash
genmaster recipe configure <project> <recipe>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 所属项目名称。 |
| `<name>` | 要创建或编辑的任务方案名称。 |

<!-- /cli -->

**结果。** 经你确认后保存方案。需要交互式终端，保存前会先汇总展示配置并询问确认。

新建方案时，交互步骤依次如下：

1. `Prompt mode`：选择 Default 或 Customized，随后选择提示词文件。
2. `Choose the columns to send`：用空格键勾选要发送的列（超过 10 列时按 Tab 键），也可以不选以只发送附件。
3. `Which columns hold files to attach?`：以同样方式勾选附件路径列。如果两项都没选任何列，会要求重新选择。
4. `Extra settings column`：可选，指定存放每行独立附加参数的列。
5. `Customize generation settings?`：默认选否（直接采用 `gemini` 格式和默认模型）。选是则会进一步设置 API 格式、模型、接口地址、长度与思考深度以及并发重试参数，当前格式不适用的问题会自动跳过。
6. `Structured output?`：选是则继续选择 `Schema mode` 和 Schema 文件。
7. `API key environment variable`：填写存放密钥的环境变量名。
8. 汇总审阅后确认 `Save this recipe?`。

文件选择列表会展示当前目录里的文件。编辑已有方案时，先选配置分组再勾选要改的项（用空格键勾选）。注意这个交互向导不能配置 `extra_body` 附加参数，请使用 [`recipe update`](#genmaster-recipe-update) 配合 `--extra-body`。

另见：[配置任务方案](../how-to/recipe.md)、[`setup`](workspace.md#genmaster-setup)。
