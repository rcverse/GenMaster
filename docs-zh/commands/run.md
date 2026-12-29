# `genmaster run`

一次执行（Run）指把某份任务方案应用到项目数据行上的一次完整过程。本页命令用于发起、查看、断点续跑和导出执行记录。按流程操作请看[先小批测试](../how-to/try.md)与[完成其余数据](../how-to/run.md)。

凡是接收 `<run>` 参数的命令，都可以传入完整的执行名称，或传入你设置的标签。如果多个执行记录共用了同一个标签，命令会拒绝执行并提示改用完整名称。

命令按你的要求完成操作后以状态码 0 退出；如果被拒绝或未能完成，则以状态码 1 退出。单行数据失败不会改变命令本身的退出状态码，例外情况见[退出状态](../reference/output.md#exit-statuses)。

## `genmaster run start`

发起一次新执行：用指定任务方案发送项目里的部分或全部行。

<!-- cli: genmaster run start -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 是，经你确认后发送所选行；加上 `--dry-run` 时不发送。 | 是。 | 新建执行目录；加上 `--dry-run` 时只保存预览。 | 是。 |

```text
genmaster run start <project> [OPTIONS]
```

```bash
genmaster run start <project> --recipe <recipe> --limit 4 --dry-run
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 要执行的数据和方案所属项目名称。 |

| 选项 | 作用 |
| --- | --- |
| `--recipe <name>` | 要使用的任务方案（在 `sample run` 中可重复传入以对比多份方案）。省略时使用项目默认方案；若未设默认方案，则使用最新创建的方案。 |
| `--limit <n>` | 限制本次最多处理 N 个子任务（在 `run start` 与 `run one-shot` 中不能与 `--batch` 同用；`run one-shot` 会锁定全部数据行快照，其余行保持待发送）。 |
| `--batch` | 使用 Gemini 异步 Batch API 提交所有行，之后用 `run batch-collect` 取回结果（在 `run one-shot` 中不能同时设置媒体清晰度）。若 Batch 被拒收或无法确认是否送达，命令以退出码 `1` 结束。 |
| `--yes` | 授予非交互模式下执行所需的确认权限：在 `skill` 中同意安装或移除；在 `run apply` 中确认执行已保存的预览并发送数据；在 `run start`、`run one-shot`、`run resume` 和 `sample run` 中同意向服务商发送请求并承担费用。 |
| `--dry-run` | 只预览不真正执行或发送：`skill` 显示将安装/移除哪些文件及差异；`run apply` 重新核对已保存预览或查看它已执行的记录；其余发送命令只保存本地预览，不写入执行记录也不产生费用。 |
| `--show-row <row>` | 额外展示指定行号的完整请求内容，包括全部文本、附件和 Schema。这会打印你的数据，且不会写入保存的预览。 |

<!-- /cli -->

**结果。** 新建名为 `<recipe>-production-<date>-<time>`（UTC 时间）的执行记录。如果同一秒内针对同一方案又发起了另一次执行，名称末尾会加上 `-2`。执行启动时会锁定快照复制当前数据行和任务方案，因此之后修改方案或源数据不会影响这次执行。

不传入 `--recipe` 时，使用项目的默认方案；如果没有设置默认方案，则选用最新创建的方案。传入 `--limit <n>` 只发送前 `<n>` 行，其余行在同一执行记录里保持待发送（`pending`）。

> [!IMPORTANT]
> 不经过预览直接加 `--yes` 提交，没有任何防止重复提交的保护，同一命令执行两次就会付两次费。建议先用 `--dry-run` 生成预览，再用 Plan ID 确认执行。

另见：[先小批测试](../how-to/try.md)、[`run apply`](#genmaster-run-apply)、[`run resume`](#genmaster-run-resume)，以及关于 `--batch` 的[使用 Gemini Batch](../how-to/batch.md)。

## `genmaster run apply`

按 `--dry-run` 保存好的预览内容原样确认执行。

<!-- cli: genmaster run apply -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 是，经你确认后发送预览里列出的行；加上 `--dry-run` 时不发送。 | 是。 | 写入执行记录或新的调用记录，并标记该预览已执行；加上 `--dry-run` 时无写入。 | 是。 |

```text
genmaster run apply [OPTIONS]
```

```bash
genmaster run apply --id <plan-id> --yes
```

| 选项 | 作用 |
| --- | --- |
| `--id <id>` | 当前工作区中已保存预览的 Plan ID。 **必填。** |
| `--yes` | 授予非交互模式下执行所需的确认权限：在 `skill` 中同意安装或移除；在 `run apply` 中确认执行已保存的预览并发送数据；在 `run start`、`run one-shot`、`run resume` 和 `sample run` 中同意向服务商发送请求并承担费用。 |
| `--dry-run` | 只预览不真正执行或发送：`skill` 显示将安装/移除哪些文件及差异；`run apply` 重新核对已保存预览或查看它已执行的记录；其余发送命令只保存本地预览，不写入执行记录也不产生费用。 |

<!-- /cli -->

**结果。** 执行预览中所描述的新建执行或断点续跑。`<plan-id>` 来自生成预览时在 `--id` 后面打印出的编号，它可能来自 `run start`、`run one-shot`、`run resume` 或 `sample run`。请确保在同一个工作区下执行。

在交互式终端中可以不加 `--yes`，由终端向你询问确认（唯独用于放弃 Batch 的预览例外，必须显式确认）。在非交互环境里必须传入 `--yes`，预览打印出的建议命令也会自动带上它。

确认执行前，GenMaster 会再次核对数据、任务方案、提示词文件、Schema 以及选中的行；只要其中有任何变动，就会拒绝执行。每个 Plan ID 只能成功提交一次；再次提交同一 ID，或者对它加 `--dry-run`，只会显示它已经创建好的执行记录，不会重复发送。附件文件内容是在实际发送时读取的，因此预览阶段不校验附件内容本身。

另见：[确认执行预览](../how-to/try.md#approve)，以及存放预览文件的位置见[文件与执行记录](../reference/files.md)。

## `genmaster run inspect`

查看一次执行记录：哪些行需要关注、某一行的全部调用记录，或并排查看返回结果。

<!-- cli: genmaster run inspect -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 无。 | 是。 |

```text
genmaster run inspect <project> <run> [OPTIONS]
```

```bash
genmaster run inspect <project> <run> --answers
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 包含该执行记录的项目名称。 |
| `<run>` | 执行记录名称或唯一标签。 |

| 选项 | 作用 |
| --- | --- |
| `--job <job>` | 在 `run inspect` 中指定查看单个子任务 ID；在 `run resume` 中可重复传入，将范围缩小到指定的子任务（仍受 `--scope` 约束）。 |
| `--answers` | 改为把返回结果排在原始数据旁边显示：默认展示前 20 行，配合 `--job` 可看单行完整内容。JSONL 格式会输出所有已发送的行。注意这会打印你的数据。 |
| `--source-column <column>` | 指定包含的原始数据列，可重复传入。在 `project update` 中替换默认导出列；在 `run export` 中筛选导出列；在 `run inspect` 中配合 `--answers` 或 `--job` 筛选展示列（省略时展示全部列，但模型回复或报错仍可能引用其他列）。 |

<!-- /cli -->

**结果。** 不带 `--job` 时，显示执行概况和需要关注的行；传入 `--job` 时，显示单个子任务的每一条调用记录，包括是否标记为可能已计费。

传入 `--answers` 时，会先统计返回字段里取值分布较集中的项，再逐张卡片展示前 20 条已发送行的摘要（列出方案选用的各列开头内容）；尚未开始发送的行不会作为卡片显示，只在卡片下方给出计数。同时传入 `--job` 则展示这一行的完整源数据列和完整回复；没有最终结果的行会显示其状态，并在传入 `--job` 时一并打印曾返回过的原始文本。

`--source-column` 可用来指定只显示 `--answers` 或 `--job` 中的哪几个原始数据列。模型回复与报错原文保持原样输出，因此其中仍可能引用你未列出的列内容。

该命令同时支持查看正式执行和对照实验。

另见：[检查返回结果](../how-to/try.md#read-the-responses)、[处理失败行](../how-to/failures.md)。

## `genmaster run status`

查看某次执行记录的当前状态，不联系模型服务商。

<!-- cli: genmaster run status -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 无。 | 是。 |

```text
genmaster run status <project> <run> [OPTIONS]
```

```bash
genmaster run status <project> <run>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 包含该执行记录的项目名称。 |
| `<run>` | 执行记录名称或唯一标签。 |

| 选项 | 作用 |
| --- | --- |
| `--watch` | 每秒刷新一次本地执行状态，直到按 Ctrl-C 退出；需要在交互式终端里使用。 |

<!-- /cli -->

**结果。** 显示执行状态、各子任务状态计数、当前是否仍有命令正在发送，以及是否已可导出。传入完整执行名称时也可查看对照实验。

加上 `--watch` 会每秒刷新一次本地状态，直到你按 Ctrl-C 为止（即使执行已经结束也会继续刷新，直至退出）。如果没有交互式终端，该选项会被拒绝。

另见：各状态含义见[状态与重试](../reference/statuses.md)。

## `genmaster run list`

列出项目下的所有正式执行记录（不包含对照实验）。

<!-- cli: genmaster run list -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 无。 | 是。 |

```text
genmaster run list <project>
```

```bash
genmaster run list <project>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 要列出正式执行记录的项目名称。 |

<!-- /cli -->

**结果。** 展示每次执行记录的名称、标签、状态、建议的下一步操作，以及服务商回报的 token 用量。

另见：查看单次执行详情的 [`run status`](#genmaster-run-status)。

## `genmaster run label`

为一次执行记录设置短标签，方便在后续命令中直接引用。

<!-- cli: genmaster run label -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 将标签写入该次执行记录。 | 是。 |

```text
genmaster run label <project> <run> <label>
```

```bash
genmaster run label <project> <run> <label>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 包含该执行记录的项目名称。 |
| `<run>` | 要添加标签的执行记录名称。 |
| `<label>` | 人类可读的标签名；允许重复。 |

<!-- /cli -->

**结果。** 标签首尾的空白字符会被去掉；传入空字符串会清除标签；不同执行记录允许使用相同的标签。对照实验不支持设置标签。如果当前正好有命令在发送这次执行，该命令会等待最多 10 秒，超时仍未结束则会失败。

## `genmaster run resume`

在已有执行记录的基础上继续发送剩余或失败的行，沿用当时锁定快照保存的任务方案。

<!-- cli: genmaster run resume -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 是，经你确认后发送所选行；加上 `--dry-run` 时不发送。 | 是。 | 在原执行记录里追加新的调用记录；加上 `--dry-run` 时只保存预览。 | 是。 |

```text
genmaster run resume <project> <run> [OPTIONS]
```

```bash
genmaster run resume <project> <run> --scope pending --dry-run
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 包含该执行记录的项目名称。 |
| `<run>` | 执行记录名称或唯一标签。 |

| 执行范围 | 作用 |
| --- | --- |
| `--scope <scope>` | 选择待处理的子任务范围：`unfinished`（待发送及尚未有最终结果的失败行）或 `pending`（仅待发送行）。已完成的子任务需使用 `--rerun-resolved`。 可选值：`unfinished`, `pending`。 默认值：`unfinished`。 |
| `--limit <n>` | 限制本次最多处理 N 个子任务（在 `run start` 与 `run one-shot` 中不能与 `--batch` 同用；`run one-shot` 会锁定全部数据行快照，其余行保持待发送）。 |
| `--job <job>` | 在 `run inspect` 中指定查看单个子任务 ID；在 `run resume` 中可重复传入，将范围缩小到指定的子任务（仍受 `--scope` 约束）。 |
| `--rerun-resolved` | 无论 `--scope` 如何设置，都将已完成、已采纳或已跳过的子任务一并纳入重新提交；可能再次计费，实际执行仍需 `--yes`。 |
| `--abandon-batch` | 放弃 GenMaster 无法确认、查询或收集结果的 Gemini Batch，使这些行可以重新发送并重新计费。预览会显示你要确认的声明，实际发送需配合 `--yes`。如果此前未能确认提交是否成功，请先到 Google 控制台核对是否存在预览中同名的 Batch。 |

| 并发与重试 | 作用 |
| --- | --- |
| `--timeout-seconds <n>` | 每次请求等待返回结果的秒数（在方案配置中范围为 1 到 86400，较慢的服务档位可能需要 900 以上；不会发给服务商，也不用于 Gemini Batch）。在 `run resume` 中仅覆盖本次断点续跑的等待时间，不修改原方案配置。 |

| 预览与确认 | 作用 |
| --- | --- |
| `--yes` | 授予非交互模式下执行所需的确认权限：在 `skill` 中同意安装或移除；在 `run apply` 中确认执行已保存的预览并发送数据；在 `run start`、`run one-shot`、`run resume` 和 `sample run` 中同意向服务商发送请求并承担费用。 |
| `--dry-run` | 只预览不真正执行或发送：`skill` 显示将安装/移除哪些文件及差异；`run apply` 重新核对已保存预览或查看它已执行的记录；其余发送命令只保存本地预览，不写入执行记录也不产生费用。 |
| `--show-row <row>` | 额外展示指定行号的完整请求内容，包括全部文本、附件和 Schema。这会打印你的数据，且不会写入保存的预览。 |

<!-- /cli -->

**结果。** 向同一次执行记录追加新的调用记录。不传额外筛选参数时，默认选中待发送行与尚未解决的失败行；各个选项的具体选中规则见[断点续跑的选中范围](../reference/statuses.md#what-a-resume-selects)。

> [!IMPORTANT]
> 默认范围会包含失败行，因此可能再次产生费用。传入 `--rerun-resolved` 还会把已完成、已采纳和已跳过的行也纳入重发。

如果该执行记录是在旧版请求参数契约下锁定快照的，断点续跑会拒绝继续发送，报错以 `Run '<name>' was frozen under parameter contract` 开头并写明契约版本号。你仍然可以查看和导出那次执行；如需继续发送，请基于现有任务方案发起一次新执行。

另见：[完成其余数据](../how-to/run.md)、[处理失败行](../how-to/failures.md)。

## `genmaster run stop`

安全停止另一个终端或后台进程正在发送的执行，效果等同于按一次 Ctrl-C。

<!-- cli: genmaster run stop -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 写入一个临时的停止信号文件，由正在发送的终端负责保存已返回的结果。 | 是。 |

```text
genmaster run stop <project> <run>
```

```bash
genmaster run stop <project> <run>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 包含该执行记录的项目名称。 |
| `<run>` | 执行记录名称或唯一标签。 |

<!-- /cli -->

**结果。** 发出停止信号后等待已经发出去的请求返回并保存结果，其余尚未发送的行保持待发送（`pending`）。如果当前没有进程在操作这次执行，会打印 `Stopped no`。当一次对照实验同时对比多份方案时，停止正在发送的那次执行会一并终止其余尚未开始的方案。该命令不会取消已经提交到 Google 端的 Gemini Batch。

另见：[安全停止执行](../how-to/run.md#stop-safely)。

## `genmaster run resolve`

通过逐个提问的交互式引导，帮助你处理一次执行里剩下的待发送行与失败行。

<!-- cli: genmaster run resolve -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 仅在你选择重新提交某行并确认后发送。 | 仅在你选择重新提交某行时产生费用。 | 写入你的处理选择、新的调用记录，以及按需生成的导出文件。 | 否，需要在终端里交互回答问题。 |

```text
genmaster run resolve <project> [<run>]
```

```bash
genmaster run resolve <project> <run>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 包含待处理执行记录的项目名称。 |
| `<run>` | 执行记录名称或唯一标签；省略时从正式执行记录中选择。（可选） |

<!-- /cli -->

**结果。** 记录你对各行的处理决定，并在你确认时触发新调用或导出。必须在交互式终端里运行；如果不传 `<run>`，会先列出正式执行让你挑选。如果有另一条命令正在发送这次执行，它会直接提示并退出，不做任何修改。

另见：[处理失败行](../how-to/failures.md)。

## `genmaster run accept`

将某个子任务的某一条调用记录设为该行的最终结果。

<!-- cli: genmaster run accept -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 将你的选择和理由写入该次执行记录。 | 是。 |

```text
genmaster run accept <project> <run> <job> <attempt> [OPTIONS]
```

```bash
genmaster run accept <project> <run> <job> <attempt> --reason "<why>"
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 包含该执行记录的项目名称。 |
| `<run>` | 执行记录名称或唯一标签。 |
| `<job>` | 要指定调用记录的子任务 ID。 |
| `<attempt>` | 要采纳的不可变调用记录 ID。 |

| 选项 | 作用 |
| --- | --- |
| `--reason <text>` | 记录本次人工采纳或跳过该子任务的理由。 **必填。** |

<!-- /cli -->

**结果。** 该行变为已解决状态，导出时会采用这条调用记录的结果。`--reason` 为必填项，请填写非空理由。各条调用记录的编号可通过 `run inspect --job` 查看。

另见：哪些调用记录可以被采纳见[选择其他回复](../how-to/failures.md#choose-a-different-response)。

## `genmaster run skip`

将该行从本次执行中排除。导出时仍保留这一行，但回复列留空。

<!-- cli: genmaster run skip -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 将你的选择和理由写入该次执行记录。 | 是。 |

```text
genmaster run skip <project> <run> <job> [OPTIONS]
```

```bash
genmaster run skip <project> <run> <job> --reason "<why>"
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 包含该执行记录的项目名称。 |
| `<run>` | 执行记录名称或唯一标签。 |
| `<job>` | 要跳过的子任务 ID。 |

| 选项 | 作用 |
| --- | --- |
| `--reason <text>` | 记录本次人工采纳或跳过该子任务的理由。 **必填。** |

<!-- /cli -->

**结果。** 立即生效，即使该行原本已经处于 `completed` 状态也会被跳过。请务必填写非空的 `--reason`。如果这行此前已经有一条可采纳的回复，命令输出会附带一条可免费恢复该结果的 `run accept` 命令。

另见：[跳过个别行](../how-to/failures.md#leave-a-row-out)。

## `genmaster run export`

把模型回复与你的原始数据列并排导出到新文件。

<!-- cli: genmaster run export -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 在执行记录的 `exports/` 目录中生成新文件；加上 `--save-override` 时还会保存本次列选择。 | 是。 |

```text
genmaster run export <project> <run> [OPTIONS]
```

```bash
genmaster run export <project> <run>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 包含该执行记录的项目名称。 |
| `<run>` | 执行记录名称或唯一标签。 |

| 导出设置 | 作用 |
| --- | --- |
| `--format <format>` | 导出文件格式；三种格式使用相同的行筛选与就绪校验规则。以公式符号开头的文本在 `xlsx` 中可安全打开，而 `csv` 会交由表格软件自行处理。 可选值：`xlsx`, `csv`, `jsonl`。 默认值：`xlsx`。 |
| `--allow-partial` | 在仍有待发送或失败行时继续导出；导出文件会在对应行标明状态。不加此选项时，终端会提示确认，脚本模式则直接拒绝。 |
| `--answered-only` | 只导出已有最终结果的行，且不输出 `genmaster_status` 列。 |
| `--source-column <column>` | 指定包含的原始数据列，可重复传入。在 `project update` 中替换默认导出列；在 `run export` 中筛选导出列；在 `run inspect` 中配合 `--answers` 或 `--job` 筛选展示列（省略时展示全部列，但模型回复或报错仍可能引用其他列）。 |
| `--generated-column <column>` | 可重复指定导出时包含的生成列（在 `project update` 中会替换已保存的生成列列表）。 |
| `--column-order <column>` | 可重复指定导出列的排列顺序（在 `project update` 中会替换项目保存的默认顺序）。未列出的列会排在已指定列之后。 |
| `--display-name <column=name>` | 可重复指定导出表头重命名，格式为 `COLUMN=NAME`（在 `project update` 中会追加到已保存的重命名列表）。 |
| `--save-override` | 将本次导出使用的列选择保存下来，仅对当前执行记录之后的导出生效。 |

<!-- /cli -->

**结果。** 打印新文件在 `exports/` 目录下的完整路径，以及写入的总行数和其中带回复的行数。如果存在未被跳过但还没有最终结果的行，交互式终端会询问是否仍要导出；在脚本里必须显式传入 `--allow-partial`。

另见：关于格式与列筛选选项的[导出结果](../how-to/export.md)。

## `genmaster run one-shot`

在一条命令里接收 Excel / CSV 文件与方案配置，自动新建项目、任务方案并发起执行。

<!-- cli: genmaster run one-shot -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 是，经你确认后发送所选行；加上 `--dry-run` 时不发送。 | 是。 | 新建项目、方案和执行记录；加上 `--dry-run` 时只保存预览。 | 是。 |

```text
genmaster run one-shot [OPTIONS]
```

```bash
genmaster run one-shot --data <file.csv> --recipe-name <recipe> --prompt-mode default \
  --prompt-instructions <prompt.txt> --field <column> \
  --api-key-env GEMINI_API_KEY --limit 2 --dry-run
```

| 执行范围 | 作用 |
| --- | --- |
| `--recipe-name <name>` | 自动生成的任务方案名称。 **必填。** |
| `--limit <n>` | 限制本次最多处理 N 个子任务（在 `run start` 与 `run one-shot` 中不能与 `--batch` 同用；`run one-shot` 会锁定全部数据行快照，其余行保持待发送）。 |
| `--batch` | 使用 Gemini 异步 Batch API 提交所有行，之后用 `run batch-collect` 取回结果（在 `run one-shot` 中不能同时设置媒体清晰度）。若 Batch 被拒收或无法确认是否送达，命令以退出码 `1` 结束。 |

| 提示词 | 作用 |
| --- | --- |
| `--prompt-mode <mode>` | 请求的组装方式：`default` 按“提示词 + 选中列 + 可选后缀”发送；`customized` 发送带 `{column}` 占位符的用户提示词及可选的系统提示词。在 `recipe update` 中省略则保持不变。 可选值：`default`, `customized`。 **必填。** |
| `--prompt-instructions <file>` | 提示词文件路径。在 `default` 模式下必填且原样发送；在 `customized` 模式下为可选的系统提示词文件，支持 `{column}` 占位符。在 `recipe update` 中省略则保留原值。 |
| `--prompt-user <file>` | 提示词文件路径。在 `default` 模式下作为可选的固定后缀附在末尾；在 `customized` 模式下为必填的完整用户提示词。在 `recipe update` 中省略则保留原值。 |

| 数据与附件 | 作用 |
| --- | --- |
| `--data <file>` | 指定作为数据源的 Excel（`.xlsx`）或 CSV 文件（`project create` 也支持传入文件夹；数据源模式只能选一种）。`run one-shot` 仍会按常规流程创建项目和执行记录。 **必填。** |
| `--sheet <name>` | 指定使用 `.xlsx` 文件中的哪个工作表。当多个工作表包含数据时必须指定；终端会提示选择，脚本模式则直接拒绝。 |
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

| 预览与确认 | 作用 |
| --- | --- |
| `--yes` | 授予非交互模式下执行所需的确认权限：在 `skill` 中同意安装或移除；在 `run apply` 中确认执行已保存的预览并发送数据；在 `run start`、`run one-shot`、`run resume` 和 `sample run` 中同意向服务商发送请求并承担费用。 |
| `--dry-run` | 只预览不真正执行或发送：`skill` 显示将安装/移除哪些文件及差异；`run apply` 重新核对已保存预览或查看它已执行的记录；其余发送命令只保存本地预览，不写入执行记录也不产生费用。 |
| `--show-row <row>` | 额外展示指定行号的完整请求内容，包括全部文本、附件和 Schema。这会打印你的数据，且不会写入保存的预览。 |

<!-- /cli -->

**结果。** 创建一个名为 `project-<date>-<time>` 的新项目、一份任务方案和一次执行记录；加上 `--dry-run` 时，在确认执行前不会真正创建上述目录。

这里的 `--recipe-name` 与 `run start` 的 `--recipe` 不同：`--recipe` 用于挑选项目里已经存在的方案，而 `--recipe-name` 是为这条命令即将新建的方案命名。由于执行这条命令时项目尚未建立，无法预先从项目 `.env` 读取密钥，因此 `--api-key-env` 指定的环境变量必须已经设置在当前 Shell 中。

另见：[一条命令从表格直接开始](../how-to/try.md#start-from-a-table-in-one-command)。

## `genmaster run batch-collect`

向 Google 查询并取回一次 Gemini Batch 执行的结果，保存到本地执行目录。

<!-- cli: genmaster run batch-collect -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 不发送数据行，而是向 Google 请求批量结果并删除已上传的输入文件。 | 否，批量任务已在提交时计费。 | 将返回结果和 Batch 状态写入该次执行记录。 | 是。 |

```text
genmaster run batch-collect <project> <run> [OPTIONS]
```

```bash
genmaster run batch-collect <project> <run> --wait
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 包含该执行记录的项目名称。 |
| `<run>` | 执行记录名称或唯一标签。 |

| 选项 | 作用 |
| --- | --- |
| `--wait` | 持续轮询直到 Gemini Batch 收集完成、结束或需要人工处理。仅在成功收集结果时以退出码 `0` 结束。 |
| `--timeout-minutes <minutes>` | 限制 `--wait` 轮询的最长分钟数；超时后批处理任务仍保留在服务商侧，省略则持续等待直到结束。正在进行中的 SDK 调用使用其自身的传输超时。 |

<!-- /cli -->

**结果。** 传入 `--wait` 时会持续轮询，直到 Batch 结束、需要人工介入或达到 `--timeout-minutes` 上限。加上 `--wait` 时，只有当结果成功取回本地，命令才以状态码 0 退出。

另见：Batch 的各类状态与退出码含义见[使用 Gemini Batch](../how-to/batch.md)。
