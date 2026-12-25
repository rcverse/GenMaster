# 术语表

本套文档中的核心词汇各有固定含义，不混用。下文提到的步骤编号，对应[一项任务的六个步骤](../index.md)。标有「（英文）」的链接目前指向英文文档，中文版正在整理中。

## 核心概念

| 术语 | 含义 |
|---|---|
| 工作区（Workspace） | 用来存放各个项目的 `genmaster` 文件夹。 |
| 项目（Project） | 一份导入后独立保存的数据副本，以及配套的配方、API Key 和历次运行记录。第 1 步用 [`project create`](https://rcverse.github.io/GenMaster/docs/commands/project/#genmaster-project-create)（英文）创建。 |
| 行（Row） | CSV 表格里的一条记录。你要模型逐一处理的每个对象，就是一行。对应第 1 步。 |
| 列（Column） | CSV 表格里带列名的字段。在第 2 步创建配方时，你会明确指定要把哪些列发给模型。 |
| 附件（Attachment） | 在数据行里写明文件路径、随该行一起发给模型的文件，比如 PDF 或图片。在第 1 步[准备数据](https://rcverse.github.io/GenMaster/docs/how-to/data/)（英文）时配置。 |
| 运行（Run） | 用某份配方在项目数据上发起的一次执行，内部冻结保存着当时的配方与数据副本。从第 4 步开始。 |
| 单行任务（Job） | 一次运行中对应某一行数据的处理单元，带有类似 `0004` 的编号。可用 [`run inspect --job`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-inspect)（英文）查看单行详情。 |

## 配方、模型与结构

| 术语 | 含义 |
|---|---|
| 配方（Recipe） | 一份保存下来的任务配置，包含提示词、要发送的列、所选模型和运行参数。在第 2 步用 [`recipe create`](https://rcverse.github.io/GenMaster/docs/commands/recipe/#genmaster-recipe-create)（英文）创建。 |
| 提示词（Prompt） | 写给模型的任务说明，告诉它该如何处理每一行数据，保存在配方里。在第 2 步编写；在自定义模板模式下，分为用户提示词（user prompt）和可选的系统提示词（system prompt）两部分。 |
| Schema（结构定义） | 一份 JSON Schema 格式的文件，用来约束结构化输出必须包含哪些字段、允许哪些取值。属于配方的一部分，在第 2 步指定。 |
| 结构化输出（Structured output） | 以 JSON 对象形式返回、并经 Schema 校验的结果。详见[获取结构化输出](https://rcverse.github.io/GenMaster/docs/how-to/structured-answers/)（英文）。 |
| 服务商（Provider） | 实际托管并运行大模型的公司或服务节点。在第 3 步接入。 |
| 接口地址（Endpoint） | 请求实际发往的网址（URL）。修改配方里的 base URL 就能切换接口地址。涉及第 2、3 步。 |
| API 格式（API format） | GenMaster 发送请求时遵循的接口协议，支持 `gemini`、`openai-responses` 和 `openai-chat`。属于配方配置，在第 2 步选定。详见[接入模型](https://rcverse.github.io/GenMaster/docs/how-to/provider/)（英文）。 |
| 附加参数（Extra settings） | GenMaster 原样透传给服务商的额外模型参数，既可以统一写在配方里，也可以从数据列按行读取。对应第 2 步，详见[接入模型](https://rcverse.github.io/GenMaster/docs/how-to/provider/#pass-extra-settings)（英文）。 |
| Gemini 批量任务（Gemini batch） | Google 提供的异步批量推理服务，适合请求量大、可以稍等结果返回的场景。属于第 4 步的可选执行方式，详见[使用 Gemini 批量任务](https://rcverse.github.io/GenMaster/docs/how-to/batch/)（英文）。 |

## 预览、确认与执行

| 术语 | 含义 |
|---|---|
| 预览（Preview） | 带 `--dry-run` 生成并保存的执行方案，只展示即将发送的内容，不会真正发请求，也不会产生费用。用于第 4、5 步。 |
| 计划 ID（Plan ID） | 保存预览时打印出的一串编号，供 `run apply --id` 调用执行。 |
| 确认（Approve） | 由你本人拍板，同意把一份预览真正发给服务商并承担相应费用。第 4、5 步在真正发出数据前都需要这一步。 |
| 执行（Apply） | 用 [`run apply --id ID`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-apply)（英文）实际执行一份已保存的预览。对应第 4、5 步。 |
| 冻结（Freeze） | 运行启动时，把当前配方和所有数据行原样复制并锁定到本次运行目录中，确保日后修改配方或项目数据不会影响这次运行。发生在第 4 步。 |
| 正式运行（Production run） | 面向项目数据发起的实际运行，用 `run start`（第 4、5 步）或 `run one-shot` 创建，用来区分样本试跑。它的运行名里带有 `production`。 |
| 继续运行（Resume） | 在已有运行的基础上，接着发送尚未完成或需要重跑的其余行。第 5 步用 [`run resume`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-resume)（英文）完成。 |
| 标签（Label） | 你用 [`run label`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-label)（英文）给某次运行起的简短别名，方便后续命令引用。 |

## 请求、状态与记录

| 术语 | 含义 |
|---|---|
| 请求（Request） | 为某一行数据实际发往模型的全部内容，包括提示词、该行选中的列以及附带文件。可用 [`--show-row`](https://rcverse.github.io/GenMaster/docs/how-to/try/#see-one-finished-request)（英文）查看完整请求。 |
| 返回结果（Response） | 模型针对某一行返回的内容。在第 4 步可以用 [`run inspect --answers`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-inspect)（英文）抽样审阅。 |
| 尝试（Attempt） | 对单行任务的一次实际发起记录，完整保存了请求、返回结果和校验结论，写入后永不覆盖。第 5 步重跑某一行时，会追加一条新的尝试记录。 |
| 自动重试（Automatic retry） | 发送过程中，GenMaster 在同一次尝试内部自行发起的重试。详见[状态与重试](https://rcverse.github.io/GenMaster/docs/reference/statuses/)（英文）。 |
| 待发送（Pending） | 尚未发出的行；或者已经提交给 [Gemini 批量任务](https://rcverse.github.io/GenMaster/docs/how-to/batch/)（英文）但结果尚未落盘的行（Google 可能已对其计费）。第 5 步负责继续跑完待发送的行。 |
| 可能已计费（Possibly billed） | 请求已经发出，或无法确认是否送达，因此服务商可能已经计费。详见 [`run inspect --job`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-inspect)（英文）。 |
| 选用结果（Chosen response） | 导出表格时 GenMaster 为某一行采纳的最终结果——取自最近一次成功的尝试，或你手动采纳的结果。没有选用结果的行不会出现在导出文件里。详见[尝试与重试](https://rcverse.github.io/GenMaster/docs/reference/statuses/#attempts-and-retries)（英文）。 |

## 样本对比与辅助工具

| 术语 | 含义 |
|---|---|
| 样本集（Sample set） | 用 [`sample-set create`](https://rcverse.github.io/GenMaster/docs/commands/sample/#genmaster-sample-set-create)（英文）固定挑出的一小批行，方便在完全相同的数据上测试和比较不同配方。 |
| 样本试跑（Sample run） | 用 [`sample run`](https://rcverse.github.io/GenMaster/docs/commands/sample/#genmaster-sample-run)（英文）在同一个样本集上同时跑一份或多份配方，专门用来横向对比效果；样本试跑不支持继续运行或常规导出。 |
| 技能（Skill） | 随 GenMaster 一同打包的编程助手操作技能，运行 [`genmaster skill --print`](https://rcverse.github.io/GenMaster/docs/commands/workspace/#genmaster-skill)（英文）即可打印全文。 |
| 本地模拟服务（Stand-in） | 一个跑在本机、按预设脚本返回固定结果的模拟服务器。文档里的终端输出和示例都是连着它真实录制出来的。 |
