# 术语表

这份文档里的核心词各有固定含义，全文统一使用。下文提到的步骤编号对应[六步完成一批任务](../index.md)。标有「（英文）」的链接目前指向英文文档，中文版会在后续补充。

## 核心概念

| 术语 | 含义 |
| --- | --- |
| 工作区（Workspace） | 存放各个项目的 `genmaster` 目录。 |
| 项目（Project） | 一份导入后独立保存的数据副本，连同方案、API Key 和历次执行记录。第 1 步用 [`project create`](https://rcverse.github.io/GenMaster/docs/commands/project/#genmaster-project-create)（英文）创建。 |
| 行（Row） | 表格里的一条记录。你要模型逐条处理的对象，就是一行。对应第 1 步。 |
| 列（Column） | 表格里带列名的字段。在第 2 步配置方案时，你会指定要把哪些列发给模型。 |
| 附件（Attachment） | 在行里写明文件路径、随该行一起发给模型的文件，例如 PDF 或图片。在第 1 步[准备数据](https://rcverse.github.io/GenMaster/docs/how-to/data/)（英文）时配置。 |
| 执行 / 执行记录（Run） | 用一份任务方案在项目数据上发起的一次执行，内部锁定快照保存着当时的方案与数据。从第 4 步开始。 |
| 子任务（Job） | 一次执行里对应单行数据的处理单元，带类似 `0004` 的编号。可用 [`run inspect --job`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-inspect)（英文）查看详情。 |

## 任务方案、模型与结构

| 术语 | 含义 |
| --- | --- |
| 任务方案（Recipe） | 保存下来的任务配置，包含提示词、要发送的列、所选模型和运行参数（简称 **方案**）。第 2 步用 [`recipe create`](https://rcverse.github.io/GenMaster/docs/commands/recipe/#genmaster-recipe-create)（英文）创建。 |
| 提示词（Prompt） | 写给模型的指令，说明如何处理每一行数据，保存在方案里。第 2 步编写；在自定义模板模式下，分为用户提示词（user prompt）和可选的系统提示词（system prompt）两部分。 |
| Schema（Schema） | 一份定义输出字段和格式的标准 JSON Schema 规则文件，约束结构化输出必须包含哪些字段和取值范围。属于方案的一部分，在第 2 步指定。 |
| 结构化输出（Structured output） | 按 JSON 对象返回、并通过 Schema 校验的结果。详见[获取结构化输出](https://rcverse.github.io/GenMaster/docs/how-to/structured-answers/)（英文）。 |
| 服务商（Provider） | 托管并运行模型的公司或服务。第 3 步接入。 |
| 接口地址（Endpoint） | 请求发往的 URL。修改方案里的 base URL 即可切换。涉及第 2、3 步。 |
| API 格式（API format） | 发送请求遵循的协议：`gemini`、`openai-responses` 或 `openai-chat`。方案配置项，第 2 步选定。详见[接入模型](https://rcverse.github.io/GenMaster/docs/how-to/provider/)（英文）。 |
| 附加参数（Extra settings） | GenMaster 原样透传给服务商的参数，可写在方案里，也可从数据列按行读取。对应第 2 步，详见[接入模型](https://rcverse.github.io/GenMaster/docs/how-to/provider/#pass-extra-settings)（英文）。 |
| Gemini Batch（Gemini batch） | Google 提供的异步批量 API，适合可以等待结果的大批量请求。第 4 步的可选方式，详见[使用 Gemini Batch](https://rcverse.github.io/GenMaster/docs/how-to/batch/)（英文）。 |

## 预览、确认与执行

| 术语 | 含义 |
| --- | --- |
| 预览（Preview） | 加 `--dry-run` 生成并保存的计划，只展示将要发送的内容，不发请求也不产生费用。用于第 4、5 步。 |
| Plan ID（Plan ID） | 保存预览时打印的编号，供 `run apply --id <plan-id>` 调用。 |
| 确认（Approve） | 由你拍板，同意把一份预览发给服务商并承担相应费用。第 4、5 步在发送数据前都需要这一步。 |
| 确认执行（Apply） | 用 [`run apply --id <plan-id>`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-apply)（英文）提交一份已保存的预览。对应第 4、5 步。 |
| 锁定快照（Freeze） | 执行启动时，把当前方案和所有数据行复制并锁定到本次执行目录中，确保之后修改方案或项目数据不会影响这次执行记录。发生在第 4 步。 |
| 正式执行（Production run） | 针对项目数据发起的实际执行，由 `run start`（第 4、5 步）或 `run one-shot` 创建，用来区分对照实验。名称里带有 `production`。 |
| 断点续跑（Resume） | 在已有执行记录的基础上，接着提交尚未完成或需要重新提交的行。第 5 步用 [`run resume`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-resume)（英文）。 |
| 标签（Label） | 用 [`run label`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-label)（英文）给某次执行记录起的短别名，方便后续命令引用。 |

## 请求、状态与记录

| 术语 | 含义 |
| --- | --- |
| 请求（Request） | 为某一行实际发给模型的全部内容，包括提示词、选中的列和附件。可用 [`--show-row`](https://rcverse.github.io/GenMaster/docs/how-to/try/#see-one-finished-request)（英文）查看完整内容。 |
| 返回结果（Response） | 模型针对某一行返回的内容。第 4 步可用 [`run inspect --answers`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-inspect)（英文）抽查。 |
| 调用记录（Attempt） | 对某个子任务的一次实际请求记录，完整保存请求、返回结果和校验结论，写入后不会覆盖。第 5 步重新提交某行时，会追加一条新的调用记录。 |
| 自动重试（Automatic retry） | 发送过程中，GenMaster 在同一次调用记录内自行发起的重试。详见[状态与重试](https://rcverse.github.io/GenMaster/docs/reference/statuses/)（英文）。 |
| 待发送（Pending） | 尚未发送的行；或已提交给 [Gemini Batch](https://rcverse.github.io/GenMaster/docs/how-to/batch/)（英文）但结果尚未落盘的行（Google 可能已对其计费）。第 5 步负责继续处理待发送的行。 |
| 可能已计费（Possibly billed） | 请求已发出，或无法确认是否送达，因此服务商可能已按次计费。可用 `run resume --dry-run` 查看计数，或用 [`run inspect --job`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-inspect)（英文）查看单行的调用记录。 |
| 最终结果（Chosen response） | 导出时 GenMaster 为某一行采纳的结果：取自最近一次成功的调用记录，或你手动采纳的结果。没有最终结果的行仍会保留在导出文件里，并带上[状态](https://rcverse.github.io/GenMaster/docs/how-to/export/#read-the-status-of-each-row)（英文）。详见[调用记录与重试](https://rcverse.github.io/GenMaster/docs/reference/statuses/#attempts-and-retries)（英文）。 |

## 对比实验与工具

| 术语 | 含义 |
| --- | --- |
| 测试集（Sample set） | 用 [`sample-set create`](https://rcverse.github.io/GenMaster/docs/commands/sample/#genmaster-sample-set-create)（英文）固定选出的一小批行，用于在相同数据上测试和比较不同方案。 |
| 对照实验（Sample run） | 用 [`sample run`](https://rcverse.github.io/GenMaster/docs/commands/sample/#genmaster-sample-run)（英文）在同一个测试集上执行一份或多份方案，用来横向对比效果；不支持断点续跑或常规导出。 |
| Skill（Skill） | 随 GenMaster 打包的 Coding Agent 操作规程，执行 [`genmaster skill --print`](https://rcverse.github.io/GenMaster/docs/commands/workspace/#genmaster-skill)（英文）即可打印全文。 |
| 本地测试服务（Stand-in） | 在本机按预设脚本返回固定结果的模拟服务器。文档里的终端输出均连接它实际录制。 |
