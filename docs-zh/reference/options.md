# 全部选项

按字母顺序列出每条命令的所有选项，以及各自适用的命令。标明用于 `genmaster` 的属于全局选项，必须写在子命令前面，例如 `genmaster --output jsonl run list review`；其余选项写在子命令后面。

<!-- options -->

## `--abandon-batch`

用于 [`run resume`](../commands/run.md#genmaster-run-resume)：放弃 GenMaster 无法确认、查询或收集结果的 Gemini Batch，使这些行可以重新发送并重新计费。预览会显示你要确认的声明，实际发送需配合 `--yes`。如果此前未能确认提交是否成功，请先到 Google 控制台核对是否存在预览中同名的 Batch。

## `--agent`

写法：`--agent <agent>`。

用于 [`skill`](../commands/workspace.md#genmaster-skill)：仅安装给单个 Agent：`claude`（在 `~/.claude/skills` 写入独立副本）或 `agents`（`~/.agents/skills`）。省略时同时写入 `~/.agents/skills` 并在 `~/.claude/skills` 建立符号链接。配合 `--remove` 时指定要从哪个 Agent 移除。 可选值：`claude`, `agents`。

## `--allow-partial`

用于 [`run export`](../commands/run.md#genmaster-run-export)：在仍有待发送或失败行时继续导出；导出文件会在对应行标明状态。不加此选项时，终端会提示确认，脚本模式则直接拒绝。

## `--answered-only`

用于 [`run export`](../commands/run.md#genmaster-run-export)：只导出已有最终结果的行，且不输出 `genmaster_status` 列。

## `--answers`

用于 [`run inspect`](../commands/run.md#genmaster-run-inspect)：改为把返回结果排在原始数据旁边显示：默认展示前 20 行，配合 `--job` 可看单行完整内容。JSONL 格式会输出所有已发送的行。注意这会打印你的数据。

## `--api-format`

写法：`--api-format <format>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：指定或修改 GenMaster 发送请求的协议格式：`gemini`（Google Gemini API）、`openai-responses`（OpenAI Responses 格式）或 `openai-chat`（OpenAI Chat Completions 格式）。两种 OpenAI 格式均适用于 OpenAI 或任何声明兼容对应协议的接口地址；修改格式时需显式重新指定 `--model` 及已保存的接口路由配置。 可选值：`gemini`, `openai-responses`, `openai-chat`。 默认值：`gemini`。

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：指定或修改 GenMaster 发送请求的协议格式：`gemini`（Google Gemini API）、`openai-responses`（OpenAI Responses 格式）或 `openai-chat`（OpenAI Chat Completions 格式）。两种 OpenAI 格式均适用于 OpenAI 或任何声明兼容对应协议的接口地址；修改格式时需显式重新指定 `--model` 及已保存的接口路由配置。 可选值：`gemini`, `openai-responses`, `openai-chat`。

## `--api-key-env`

写法：`--api-key-env <env-var>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：存放 API Key 的环境变量名称，例如 `GEMINI_API_KEY`。请只填变量名，不要直接写密钥。除本机 `--base-url` 外均需提供；在 `recipe update` 中修改协议格式时必须显式传入，传空字符串可清除以改用本机接口地址。

## `--attachment-field`

写法：`--attachment-field <column>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：可重复指定，填写包含附件路径的 CSV 列名，留空单元格表示无附件；在 `recipe update` 中会替换已有附件列，清空请用 `--clear-attachment-fields`。

## `--base-url`

写法：`--base-url <url>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：在支持的协议下指定自定义服务商接口地址（包括 Gemini 代理地址）；在 `recipe update` 中可设置、保持或按新协议重新指定。

## `--batch`

用于 [`run start`](../commands/run.md#genmaster-run-start), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：使用 Gemini 异步 Batch API 提交所有行，之后用 `run batch-collect` 取回结果（在 `run one-shot` 中不能同时设置媒体清晰度）。若 Batch 被拒收或无法确认是否送达，命令以退出码 `1` 结束。

## `--clear-attachment-fields`

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：清空已保存的附件路径列；不能与 `--attachment-field` 同时使用。

## `--clear-base-url`

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：清除已保存的服务商接口地址。

## `--clear-column-order`

用于 [`project update`](../commands/project.md#genmaster-project-update)：清除已保存的导出列顺序。

## `--clear-default-recipe`

用于 [`project update`](../commands/project.md#genmaster-project-update)：清除默认任务方案。若项目配置了按行指定方案的列，必须同时清除它，因此需要先处理 `--clear-recipe-field`。

## `--clear-default-sample-set`

用于 [`project update`](../commands/project.md#genmaster-project-update)：清除默认测试集。

## `--clear-display-names`

用于 [`project update`](../commands/project.md#genmaster-project-update)：清除所有已保存的导出表头重命名。

## `--clear-fields`

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：清空要发送的数据列；不能与 `--field` 同时使用。

## `--clear-generated-columns`

用于 [`project update`](../commands/project.md#genmaster-project-update)：清除已保存的生成列筛选，恢复导出全部生成列。

## `--clear-max-output-tokens`

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：清除最大输出 token 限制。

## `--clear-media-resolution`

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：清除媒体附件清晰度设置。

## `--clear-prompt-instructions`

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：移除可选的自定义系统提示词；`default` 模式下必须保留提示词。

## `--clear-prompt-user`

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：移除可选的 `default` 模式用户提示词后缀。

## `--clear-provider-options-field`

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：清除按行读取附加参数的列；不能与 `--provider-options-field` 同时使用。

## `--clear-recipe-field`

用于 [`project update`](../commands/project.md#genmaster-project-update)：清除按行指定方案的列，使所有行统一使用同一份方案。

## `--clear-schema`

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：清除已保存的 Schema；不能与 `--schema` 同时使用。

## `--clear-source-columns`

用于 [`project update`](../commands/project.md#genmaster-project-update)：清除已保存的原始列筛选，恢复导出全部原始列。

## `--clear-thinking-level`

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：清除思考深度设置。

## `--column`

写法：`--column <column>`。

用于 [`project create`](../commands/project.md#genmaster-project-create)：可重复指定要建立的原始数据列名称。GenMaster 会自动在首列加入 `id`、末列加入 `attachment`，因此拒绝 `--column id` 和 `--column attachment`；数据来源模式只能选一种。

## `--column-order`

写法：`--column-order <column>`。

用于 [`project update`](../commands/project.md#genmaster-project-update), [`run export`](../commands/run.md#genmaster-run-export)：可重复指定导出列的排列顺序（在 `project update` 中会替换项目保存的默认顺序）。未列出的列会排在已指定列之后。

## `--concurrency`

写法：`--concurrency <n>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：最大并发请求数，必须大于等于 1。 默认值：`5`。

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：最大并发请求数，必须大于等于 1。

## `--console-level`

写法：`--console-level <level>`。

用于 [`project update`](../commands/project.md#genmaster-project-update)：打印到 stderr 的日志级别：`DEBUG`、`INFO`、`WARNING` 或 `ERROR`。交互式终端的进度界面会把这些日志留在执行日志文件里。

## `--data`

写法：`--data <path>`。

用于 [`project create`](../commands/project.md#genmaster-project-create)：指定作为数据源的 Excel（`.xlsx`）或 CSV 文件（`project create` 也支持传入文件夹；数据源模式只能选一种）。`run one-shot` 仍会按常规流程创建项目和执行记录。

用于 [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：指定作为数据源的 Excel（`.xlsx`）或 CSV 文件（`project create` 也支持传入文件夹；数据源模式只能选一种）。`run one-shot` 仍会按常规流程创建项目和执行记录。 **必填。**

## `--default-recipe`

写法：`--default-recipe <recipe>`。

用于 [`project update`](../commands/project.md#genmaster-project-update)：当执行命令省略 `--recipe` 时默认使用的任务方案。

## `--default-sample-set`

写法：`--default-sample-set <sample-set>`。

用于 [`project update`](../commands/project.md#genmaster-project-update)：当 `sample run` 省略 `--sample-set` 时默认使用的测试集。

## `--display-name`

写法：`--display-name <column=name>`。

用于 [`project update`](../commands/project.md#genmaster-project-update), [`run export`](../commands/run.md#genmaster-run-export)：可重复指定导出表头重命名，格式为 `COLUMN=NAME`（在 `project update` 中会追加到已保存的重命名列表）。

## `--dry-run`

用于 [`skill`](../commands/workspace.md#genmaster-skill), [`sample run`](../commands/sample.md#genmaster-sample-run), [`run apply`](../commands/run.md#genmaster-run-apply), [`run start`](../commands/run.md#genmaster-run-start), [`run one-shot`](../commands/run.md#genmaster-run-one-shot), [`run resume`](../commands/run.md#genmaster-run-resume)：只预览不真正执行或发送：`skill` 显示将安装/移除哪些文件及差异；`run apply` 重新核对已保存预览或查看它已执行的记录；其余发送命令只保存本地预览，不写入执行记录也不产生费用。

## `--empty-source`

用于 [`project create`](../commands/project.md#genmaster-project-create)：创建一个只有自动生成的 `id` 和 `attachment` 列的空数据源；数据源模式只能选一种。

## `--extra-body`

写法：`--extra-body <json>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：可重复传入 JSON 对象，向服务商原样透传附加参数；顶层键重复时拒绝。在 `recipe update` 中会替换原有附加参数，传 `{}` 可清空，省略则保留原值。

## `--extra-body-file`

写法：`--extra-body-file <path>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：可重复传入保存有 JSON 对象的本地文件，创建或更新时导入，并与 `--extra-body` 合并（不允许顶层键重复）。在 `recipe update` 中会替换原有附加参数，传 `{}` 可清空。

## `--field`

写法：`--field <column>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：可重复指定每行要发送的 CSV 列名，省略则不发送任何列；在 `recipe update` 中会替换已有列表，清空请用 `--clear-fields`。

## `--file-level`

写法：`--file-level <level>`。

用于 [`project update`](../commands/project.md#genmaster-project-update)：执行记录日志文件的级别：`DEBUG`、`INFO`、`WARNING` 或 `ERROR`。

## `--file-path`

写法：`--file-path <path>`。

用于 [`project update`](../commands/project.md#genmaster-project-update)：执行日志在执行记录工作区内的相对路径。

## `--force`

用于 [`skill`](../commands/workspace.md#genmaster-skill), [`project reset`](../commands/project.md#genmaster-project-reset), [`project remove`](../commands/project.md#genmaster-project-remove)：在 `skill` 中允许覆盖或移除与内置版本不同的已安装 Skill；在 `project reset` 和 `project remove` 中授予破坏性操作权限，配合 `--no-input` 时必填。

## `--format`

写法：`--format <format>`。

用于 [`run export`](../commands/run.md#genmaster-run-export)：导出文件格式；三种格式使用相同的行筛选与就绪校验规则。以公式符号开头的文本在 `xlsx` 中可安全打开，而 `csv` 会交由表格软件自行处理。 可选值：`xlsx`, `csv`, `jsonl`。 默认值：`xlsx`。

## `--generated-column`

写法：`--generated-column <column>`。

用于 [`project update`](../commands/project.md#genmaster-project-update), [`run export`](../commands/run.md#genmaster-run-export)：可重复指定导出时包含的生成列（在 `project update` 中会替换已保存的生成列列表）。

## `--id`

写法：`--id <id>`。

用于 [`run apply`](../commands/run.md#genmaster-run-apply)：当前工作区中已保存预览的 Plan ID。 **必填。**

## `--install-completion`

用于 [`genmaster`](../commands/workspace.md#global-options)：为当前 shell 安装命令自动补全。

## `--job`

写法：`--job <job>`。

用于 [`run inspect`](../commands/run.md#genmaster-run-inspect), [`run resume`](../commands/run.md#genmaster-run-resume)：在 `run inspect` 中指定查看单个子任务 ID；在 `run resume` 中可重复传入，将范围缩小到指定的子任务（仍受 `--scope` 约束）。

只想重新发送失败的子任务时，为每个子任务重复传入一次 `--job`。

## `--limit`

写法：`--limit <n>`。

用于 [`run start`](../commands/run.md#genmaster-run-start), [`run one-shot`](../commands/run.md#genmaster-run-one-shot), [`run resume`](../commands/run.md#genmaster-run-resume)：限制本次最多处理 N 个子任务（在 `run start` 与 `run one-shot` 中不能与 `--batch` 同用；`run one-shot` 会锁定全部数据行快照，其余行保持待发送）。

## `--max-output-tokens`

写法：`--max-output-tokens <n>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：在 `openai-chat` 中对应 `max_tokens`，在 `openai-responses` 和 `gemini` 中对应 `max_output_tokens`。若服务商使用其他字段名，请留空此项并改用 `generation.extra_body`。必须大于等于 1。

对应 `recipe.yaml` 里的 `generation.max_output_tokens` 配置项。

## `--media-resolution`

写法：`--media-resolution <level>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：设置 Gemini 图片、视频与 PDF 附件的清晰度（例如 `low`、`medium`、`high`、`ultra_high`）；省略时使用模型默认值。

## `--model`

写法：`--model <model>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：发给服务商的模型名称。在创建或 `run one-shot` 中，使用 `gemini` 格式时默认为 `gemini-3.8-flash`，其他格式下必填；在 `recipe update` 中修改协议格式时必须同时指定。

## `--no-input`

用于 [`genmaster`](../commands/workspace.md#global-options)：禁用交互式提问，但不会自动授予花钱发送或破坏性操作的权限。

## `--output`

写法：`--output <output>`。

用于 [`genmaster`](../commands/workspace.md#global-options)：命令输出格式：`human`（人类可读）或 `jsonl`。 可选值：`human`, `jsonl`。 默认值：`human`。

## `--percent`

写法：`--percent <percent>`。

用于 [`sample-set create`](../commands/sample.md#genmaster-sample-set-create)：按百分比随机抽取行（`0 < PERCENT <= 100`）；与 `--rows` 互斥。

## `--print`

用于 [`skill`](../commands/workspace.md#genmaster-skill)：在终端打印包含绝对引用路径的 Skill 全文，不执行安装。

## `--prompt-instructions`

写法：`--prompt-instructions <file>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：提示词文件路径。在 `default` 模式下必填且原样发送；在 `customized` 模式下为可选的系统提示词文件，支持 `{column}` 占位符。在 `recipe update` 中省略则保留原值。

## `--prompt-mode`

写法：`--prompt-mode <mode>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：请求的组装方式：`default` 按“提示词 + 选中列 + 可选后缀”发送；`customized` 发送带 `{column}` 占位符的用户提示词及可选的系统提示词。在 `recipe update` 中省略则保持不变。 可选值：`default`, `customized`。 **必填。**

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：请求的组装方式：`default` 按“提示词 + 选中列 + 可选后缀”发送；`customized` 发送带 `{column}` 占位符的用户提示词及可选的系统提示词。在 `recipe update` 中省略则保持不变。 可选值：`default`, `customized`。

## `--prompt-user`

写法：`--prompt-user <file>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：提示词文件路径。在 `default` 模式下作为可选的固定后缀附在末尾；在 `customized` 模式下为必填的完整用户提示词。在 `recipe update` 中省略则保留原值。

## `--provider-options-field`

写法：`--provider-options-field <column>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：指定 CSV 中存放每行附加参数（JSON 对象）的列名；三种协议的常规执行均支持，Gemini Batch 会拒绝。在 `recipe update` 中可用 `--clear-provider-options-field` 移除。

## `--reason`

写法：`--reason <text>`。

用于 [`run accept`](../commands/run.md#genmaster-run-accept), [`run skip`](../commands/run.md#genmaster-run-skip)：记录本次人工采纳或跳过该子任务的理由。 **必填。**

## `--recipe`

写法：`--recipe <name>`。

用于 [`sample run`](../commands/sample.md#genmaster-sample-run), [`run start`](../commands/run.md#genmaster-run-start)：要使用的任务方案（在 `sample run` 中可重复传入以对比多份方案）。省略时使用项目默认方案；若未设默认方案，则使用最新创建的方案。

## `--recipe-field`

写法：`--recipe-field <column>`。

用于 [`project update`](../commands/project.md#genmaster-project-update)：指定原始数据中用于按行选择任务方案的列名，非空单元格的值即为该行使用的方案名。

## `--recipe-name`

写法：`--recipe-name <name>`。

用于 [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：自动生成的任务方案名称。 **必填。**

## `--recursive`

用于 [`project create`](../commands/project.md#genmaster-project-create)：递归包含子目录中的文件；仅当 `--data` 指向文件夹时有效。

## `--remove`

用于 [`skill`](../commands/workspace.md#genmaster-skill)：删除已安装的 Skill：先展示待删除项，且仅删除由 GenMaster 安装的副本或符号链接。

## `--rerun-resolved`

用于 [`run resume`](../commands/run.md#genmaster-run-resume)：无论 `--scope` 如何设置，都将已完成、已采纳或已跳过的子任务一并纳入重新提交；可能再次计费，实际执行仍需 `--yes`。

它额外纳入的每一行都会重新发送，可能再次产生费用。

## `--retry-count`

写法：`--retry-count <n>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：当传输层确认请求未发出、收到 `429` 或收到带有效 `Retry-After` 的 `503` 时自动重试的额外次数；上述情形共用同一预算，必须大于等于 0。 默认值：`3`。

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：当传输层确认请求未发出、收到 `429` 或收到带有效 `Retry-After` 的 `503` 时自动重试的额外次数；上述情形共用同一预算，必须大于等于 0。

只对确认安全重试的错误生效；不会自动重试超时、内容错误或未通过 Schema 校验的回复。

## `--rows`

写法：`--rows <n>`。

用于 [`sample-set create`](../commands/sample.md#genmaster-sample-set-create)：精确抽取 N 行；与 `--percent` 互斥。

## `--run`

写法：`--run <name>`。

用于 [`sample compare`](../commands/sample.md#genmaster-sample-compare)：可重复传入对照实验的执行记录名称，指定要对比的执行记录。 **必填。**

## `--sample-set`

写法：`--sample-set <name>`。

用于 [`sample run`](../commands/sample.md#genmaster-sample-run)：要使用的测试集。省略时使用项目默认测试集，或项目中唯一的测试集。

## `--save-override`

用于 [`run export`](../commands/run.md#genmaster-run-export)：将本次导出使用的列选择保存下来，仅对当前执行记录之后的导出生效。

## `--schema`

写法：`--schema <path>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：用于结构化输出的 JSON Schema 文件路径。

## `--schema-mode`

写法：`--schema-mode <mode>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：Schema 的传递方式：随服务商请求参数发送（`schema-in-request`），或附在提示词末尾（`schema-in-prompt`）。`schema-in-prompt` 需要先开启结构化输出。在 `recipe update` 中省略则保留原值。 可选值：`schema-in-request`, `schema-in-prompt`。 默认值：`schema-in-request`。

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：Schema 的传递方式：随服务商请求参数发送（`schema-in-request`），或附在提示词末尾（`schema-in-prompt`）。`schema-in-prompt` 需要先开启结构化输出。在 `recipe update` 中省略则保留原值。 可选值：`schema-in-request`, `schema-in-prompt`。

## `--scope`

写法：`--scope <scope>`。

用于 [`run resume`](../commands/run.md#genmaster-run-resume)：选择待处理的子任务范围：`unfinished`（待发送及尚未有最终结果的失败行）或 `pending`（仅待发送行）。已完成的子任务需使用 `--rerun-resolved`。 可选值：`unfinished`, `pending`。 默认值：`unfinished`。

没有任何 `--scope` 取值会只选中失败行；要重新提交指定失败行，请用 `--job` 逐个指定。

## `--section`

写法：`--section <section>`。

用于 [`project configure`](../commands/project.md#genmaster-project-configure)：直接打开指定的配置分组：`defaults`、`export`、`logging` 或 `api-key`。

## `--seed`

写法：`--seed <n>`。

用于 [`sample-set create`](../commands/sample.md#genmaster-sample-set-create)：指定抽样随机种子，确保测试集抽样结果可复现。

## `--sheet`

写法：`--sheet <name>`。

用于 [`project create`](../commands/project.md#genmaster-project-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：指定使用 `.xlsx` 文件中的哪个工作表。当多个工作表包含数据时必须指定；终端会提示选择，脚本模式则直接拒绝。

## `--show-completion`

用于 [`genmaster`](../commands/workspace.md#global-options)：打印当前 shell 的自动补全脚本，方便手动复制或自定义安装。

## `--show-row`

写法：`--show-row <row>`。

用于 [`sample run`](../commands/sample.md#genmaster-sample-run), [`run start`](../commands/run.md#genmaster-run-start), [`run one-shot`](../commands/run.md#genmaster-run-one-shot), [`run resume`](../commands/run.md#genmaster-run-resume)：额外展示指定行号的完整请求内容，包括全部文本、附件和 Schema。这会打印你的数据，且不会写入保存的预览。

## `--source-column`

写法：`--source-column <column>`。

用于 [`project update`](../commands/project.md#genmaster-project-update), [`run inspect`](../commands/run.md#genmaster-run-inspect), [`run export`](../commands/run.md#genmaster-run-export)：指定包含的原始数据列，可重复传入。在 `project update` 中替换默认导出列；在 `run export` 中筛选导出列；在 `run inspect` 中配合 `--answers` 或 `--job` 筛选展示列（省略时展示全部列，但模型回复或报错仍可能引用其他列）。

## `--strict-schema`

写法：`--strict-schema` / `--no-strict-schema`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：开启或关闭向服务商请求严格 Schema 约束；仅在开启结构化输出时有效。 默认值：`--no-strict-schema`。

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：开启或关闭向服务商请求严格 Schema 约束；仅在开启结构化输出时有效。

## `--structured-output`

写法：`--structured-output` / `--no-structured-output`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：开启或关闭按 `--schema` 校验返回结果；开启时必须同时指定 `--schema`。 默认值：`--no-structured-output`。

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update)：开启或关闭按 `--schema` 校验返回结果；开启时必须同时指定 `--schema`。

## `--thinking-level`

写法：`--thinking-level <level>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：在 `openai-chat` 中对应 `reasoning_effort`，在 `openai-responses` 中对应 `reasoning.effort`，在 `gemini` 中对应 `thinking_level`。支持哪些取值以及是否生效取决于服务商和模型；省略则用模型默认设置，传入字面值 `none` 会作为参数值发送。

## `--timeout-minutes`

写法：`--timeout-minutes <minutes>`。

用于 [`run batch-collect`](../commands/run.md#genmaster-run-batch-collect)：限制 `--wait` 轮询的最长分钟数；超时后批处理任务仍保留在服务商侧，省略则持续等待直到结束。正在进行中的 SDK 调用使用其自身的传输超时。

## `--timeout-seconds`

写法：`--timeout-seconds <n>`。

用于 [`recipe create`](../commands/recipe.md#genmaster-recipe-create), [`run one-shot`](../commands/run.md#genmaster-run-one-shot)：每次请求等待返回结果的秒数（在方案配置中范围为 1 到 86400，较慢的服务档位可能需要 900 以上；不会发给服务商，也不用于 Gemini Batch）。在 `run resume` 中仅覆盖本次断点续跑的等待时间，不修改原方案配置。 默认值：`120`。

用于 [`recipe update`](../commands/recipe.md#genmaster-recipe-update), [`run resume`](../commands/run.md#genmaster-run-resume)：每次请求等待返回结果的秒数（在方案配置中范围为 1 到 86400，较慢的服务档位可能需要 900 以上；不会发给服务商，也不用于 Gemini Batch）。在 `run resume` 中仅覆盖本次断点续跑的等待时间，不修改原方案配置。

## `--version`

用于 [`genmaster`](../commands/workspace.md#global-options)：打印当前安装的 GenMaster 版本号并退出。

## `--wait`

用于 [`run batch-collect`](../commands/run.md#genmaster-run-batch-collect)：持续轮询直到 Gemini Batch 收集完成、结束或需要人工处理。仅在成功收集结果时以退出码 `0` 结束。

## `--watch`

用于 [`run status`](../commands/run.md#genmaster-run-status)：每秒刷新一次本地执行状态，直到按 Ctrl-C 退出；需要在交互式终端里使用。

## `--workspace`

写法：`--workspace <path>`。

用于 [`genmaster`](../commands/workspace.md#global-options)：指定 GenMaster 工作区目录，即存放 `projects` 子目录的文件夹。

## `--yes`

用于 [`skill`](../commands/workspace.md#genmaster-skill), [`sample run`](../commands/sample.md#genmaster-sample-run), [`run apply`](../commands/run.md#genmaster-run-apply), [`run start`](../commands/run.md#genmaster-run-start), [`run one-shot`](../commands/run.md#genmaster-run-one-shot), [`run resume`](../commands/run.md#genmaster-run-resume)：授予非交互模式下执行所需的确认权限：在 `skill` 中同意安装或移除；在 `run apply` 中确认执行已保存的预览并发送数据；在 `run start`、`run one-shot`、`run resume` 和 `sample run` 中同意向服务商发送请求并承担费用。

在会发送数据的命令上，它表示你同意发送并承担费用。没有绑定保存好的预览时，重复执行两次会付两次费。

<!-- /options -->
