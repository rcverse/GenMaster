# 状态与重试

本页说明子任务的状态、执行记录和 Gemini Batch 的状态、GenMaster 会自动重试哪些错误，以及断点续跑会选中哪些行。失败后的具体处理办法见[处理失败行](../how-to/failures.md)。

## 子任务状态 {#job-statuses}

一个子任务对应一次执行里的单行处理工作。`run status` 按状态统计子任务数量，`run inspect` 列出需要关注的行，`run inspect --job <job>` 查看单个子任务的详情。

| 状态 | 含义 |
|---|---|
| `pending` | 尚未发送，或属于结果尚未保存的 Gemini Batch。 |
| `sending` | 另一条命令已发出请求，正在等待回复。 |
| `completed` | 已收到回复，且通过了格式校验。 |
| `failed_request` | 未拿到可用回复。服务商仍可能已经处理并计费。 |
| `failed_validation` | 已收到回复，但内容被截断、遭模型拒绝，或未通过 Schema 校验。 |
| `skipped` | 人工将其跳过并附带了原因。 |

断点续跑在你确认前不会发出任何请求，所以下文说的「选中」指预览列表里会包含该行。改变选中范围的选项见[断点续跑的选中范围](#what-a-resume-selects)。

### `pending`

既没有保存下来的回复，也没有失败记录。通常意味着这行尚未发送，也包括命令在请求实际发出前被中断的行（这类尝试不产生费用）。属于 [Gemini Batch](#batch-states) 的行在结果保存下来之前也保持 `pending`，但 Google 可能已经对其计费。除非被 Batch 占用或已经选定了最终结果，否则无论哪种 `--scope`，断点续跑都会选中 `pending` 行。发送方式见[完成其余数据](../how-to/run.md)。

### `sending`

当前仍有命令在运行，已发出该行请求并正在等待回复，服务商可能按次计费。请等该命令自行结束；在此期间，`run status` 会显示执行状态为 `running`。如果该命令在保存回复前被强行终止，这行会变为 `failed_request` 并标记为可能已计费。

### `completed`

已收到回复且通过校验，可能已产生费用。除非额外传入 `--rerun-resolved`（这会重新发送并可能再次计费），否则断点续跑不会再选中它。导出方法见[导出结果](../how-to/export.md)。校验只检查返回格式是否合规，不判断答案内容是否正确。

### `failed_request`

没有拿到可用回复：请求失败、返回内容为空，或该行在发送前准备失败。是否可能已计费取决于具体原因，详见[请求结果与计费判定](#outcomes)。默认 `--scope` 的断点续跑会选中它（除非该行已经手动采纳了某个最终结果），而 `--scope pending` 不会选中它。请先排除故障再重新提交，具体见[处理失败行](../how-to/failures.md)。

### `failed_validation`

收到了服务商的回复，但内容被截断、遭拒绝或不符合 Schema，可能已产生费用。默认 `--scope` 的断点续跑会选中它（除非该行已经手动采纳了某个最终结果），`--scope pending` 不会选中它。可以先用 `run inspect --answers` 查看原始回复，再决定重新提交、跳过，还是修改方案后发起新执行。详见[处理失败行](../how-to/failures.md)。

### `skipped`

你通过 [`run skip`](../commands/run.md#genmaster-run-skip) 带着原因跳过了该行。导出时仍保留这一行，但回复列留空。跳过本身不发送请求，不过如果这行之前尝试发送过，旧的调用记录仍可能已经计费。除非传入 `--rerun-resolved`，否则断点续跑不会选中它。如果想找回它之前已有的一条回复，见 [`run accept`](../commands/run.md#genmaster-run-accept)。

## 执行状态 {#run-states}

`run status` 和 `run list` 会显示每次执行记录的当前状态和建议的下一步操作。

| 状态 | 含义 | 下一步操作 |
|---|---|---|
| `running` | 另一条命令正在发送这次执行中的行。 | `wait` |
| `complete` | 每个子任务都已是 completed、skipped，或者虽然失败但已手动采纳最终结果。 | `export`；如果所有子任务都已跳过则无 |
| `incomplete` | 还有待发送的子任务，且所有失败的子任务都已有最终结果。 | `resume` |
| `needs_resolution` | 至少有一个失败的子任务还没有最终结果。 | `resolve` |

手动采纳一条未通过校验的回复后，该子任务仍保留失败状态；已完成的行在重新提交后失败，也仍保留失败状态。但两者都有了最终结果，因此不会阻碍执行状态变为 `complete`。

对照实验只在正在发送时显示下一步操作。所有子任务都被跳过的执行没有任何下一步操作，因为既没有剩余行可发送，导出也没有任何回复；界面上会将其列在 `Not set` 下，JSON 输出中的 `next_action` 为 `null`。

### 下一步操作 {#next-actions}

| 操作 | 含义 |
|---|---|
| `wait` | 等待正在发送数据的命令结束。 |
| `export` | [导出结果](../how-to/export.md)。 |
| `resume` | 先用 [`run resume`](../commands/run.md#genmaster-run-resume) 预览剩余待发送的行。 |
| `resolve` | 用 [`run resolve`](../commands/run.md#genmaster-run-resolve) 或它提示的命令处理没有最终结果的失败行。 |
| `batch-collect` | 执行 [`run batch-collect`](../commands/run.md#genmaster-run-batch-collect)。 |

## Batch 状态 {#batch-states}

[Gemini Batch](../how-to/batch.md) 执行在结果取回前，其执行状态直接显示为 Batch 状态。结果取回后转为[执行状态](#run-states)，但有一处区别：如果还存在 `pending` 子任务，执行状态会显示为 `needs_resolution`。一旦 Batch 不再占用这些行，下一步操作就按子任务实际情况决定：若有未解决的失败行则为 `resolve`，否则若有待发送行则为 `resume`，全部已有结果则为 `export`。

当 Batch 处于 `preparing`、`prepared`、`submitting`、`submitted`、`submission_unknown`、`collecting` 或 `collection_failed` 状态时，这些行仍归 Batch 占用，此时不能执行 `accept`、`skip` 或 `export`，也禁止常规断点续跑（只能继续处于 `preparing` 或 `prepared` 状态的 Batch，或选择[放弃该 Batch](../how-to/batch.md#abandon-a-batch)）。

| Batch 状态 | 含义 | 下一步操作 |
|---|---|---|
| `preparing` | 正在准备请求行与上传文件，尚未提交给 Google。 | `resume` |
| `prepared` | 已准备就绪，尚未提交。 | `resume` |
| `submitting` | 正在创建 Batch 任务，Google 可能已接管。 | `batch-collect` |
| `submitted` | Google 已接收该 Batch。 | `batch-collect` |
| `submission_unknown` | 提交时未收到明确回执，Google 可能已接收。 | `batch-collect` |
| `collecting` | 正在下载并保存结果。 | `batch-collect` |
| `collection_failed` | Batch 已完成，但未能将所有回复保存到本地。 | `batch-collect` |
| `collected` | 结果已全部保存，之后执行记录显示常规执行状态。 | 视各行状态而定 |
| `submission_failed` | Batch 未被服务商接收。 | 视各行状态而定 |
| `failed` | Batch 结束，未返回结果。 | 视各行状态而定 |
| `cancelled` | Batch 已取消，未返回结果。 | 视各行状态而定 |
| `expired` | Batch 已过期，未返回结果。 | 视各行状态而定 |
| `abandoned` | 你已[放弃该 Batch](../how-to/batch.md#abandon-a-batch)。 | 视各行状态而定 |

即使之后又通过单独发送完成了全部行，执行记录本身仍可能保留 `expired` 这类 Batch 状态，因此判断进度时要结合子任务计数和 `next_action` 一起看。

## 请求结果与计费判定 {#outcomes}

下表对应默认自动重试上限为 3 次的同步请求。

| 发生的情况 | 发出请求次数 | 子任务状态 | 可能已计费 |
|---|---|---|---|
| 正常收到合规回复 | 1 | `completed` | 是 |
| 429（请求过多） | 最多 4 次 | `failed_request` | 否 |
| 503 且带有可用的 `Retry-After` | 最多 4 次 | `failed_request` | 是 |
| 503 但没有可用 `Retry-After` | 1 | `failed_request` | 是 |
| 500、502、504、408、409、425 | 1 | `failed_request` | 是 |
| 其他 4xx（如 400 或 401） | 1 | `failed_request` | 否 |
| 无法建立连接 | 最多尝试连接 4 次 | `failed_request` | 否 |
| 超出方案的 `timeout_seconds`（默认 120 秒）或连接断开 | 1 | `failed_request` | 是 |
| 返回空内容，或返回了工具调用 | 1 | `failed_request` | 是 |
| 返回了文本，但被截断或遭模型拒绝 | 1 | `failed_validation` | 是 |
| 返回内容不符合 Schema | 1 | `failed_validation` | 是 |
| 找不到附件文件，或该行本身配置有误 | 0 | `failed_request` | 否 |

**可能已计费**（`possibly_billed`）指服务商可能已经为这次调用收取了费用。4xx 响应记为「否」依据的是行业常见计费惯例，并不能绝对证明没有扣费。只要同一次调用记录里前面有哪次尝试结果不确定，整条调用记录都会保留「可能已计费」标记。对于失败、过期或取消的 Gemini Batch，其中没有生成逐行调用记录，断点续跑预览也会将它们计入可能已计费的行数。执行 `run inspect <project> <run> --job <job>` 可以查看每条调用记录的判定结果，具体依据见[文件与执行记录](files.md#evidence-for-possibly_billed)。

## 自动重试 {#automatic-retries}

GenMaster 只在以下三种情况下自动重发请求：

- 无法建立连接，确认请求根本没有发出去；
- 服务商返回 429；
- 服务商返回 503，且响应头带有可用的 `Retry-After`。

| 规则 | 说明 |
|---|---|
| 次数上限 | 由 `--retry-count` 控制，默认为 3，因此最多发 4 次请求；三种原因共用这同一个次数额度。 |
| 等待间隔 | 按 1、2、4 秒逐次翻倍，最长间隔 30 秒。 |
| `Retry-After` | 如果服务商要求等待的时间比当前间隔更长，则按 `Retry-After` 等待，不设上限。 |
| 遇到 429 时 | 即使当前行已经用完重试次数，所有后续请求在发出前也都会一起等待。 |
| 等待期间手动停止 | 正在等待自身重试的行会记为 `failed_request`；尚未发出的行保持 `pending`。 |

Gemini 附件上传失败不会自动重试；请求超时和 Schema 校验未通过也不会自动重试。

## 调用记录与重试 {#attempts-and-retries}

**调用记录**（Attempt）是对某个子任务的一次处理尝试，从 `attempt_001` 起依次编号，写入后绝不覆盖。自动重试全部归在同一次调用记录内。通过断点续跑再次选中该子任务时，会追加一条新的调用记录。如果新调用成功，它的结果会成为最终结果；如果新调用失败，此前已经采纳的最终结果仍然保留。

## 断点续跑的选中范围 {#what-a-resume-selects}

| 子任务当前情况 | `--scope unfinished`（默认） | `--scope pending` |
|---|---|---|
| `pending` | 选中 | 选中 |
| 失败，且没有最终结果 | 选中 | 不选中 |
| 失败，但已有最终结果 | 不选中 | 不选中 |
| `completed` 或 `skipped` | 不选中 | 不选中 |

如果你手动采纳过某次回复，或者更早的一条调用记录已经成功过，那么即便该子任务最近一次失败，它也算「已有最终结果」。没有自动重试过的错误（例如 400）同样会被默认选中。

**没有任何 `--scope` 取值会只选中失败行。** `unfinished` 会同时包含待发送行和失败行，`pending` 则只选待发送行。如果只想重新提交失败行、不动其他待发送行，请用 `--job` 逐个点名，可用 `run inspect` 查出它们的子任务编号：

```bash
genmaster run resume review screening --job 0003 --job 0005 --dry-run
```

| 选项 | 作用 |
|---|---|
| `--job <job>` | 将选中范围收窄到指定的子任务编号，仍受 `--scope` 约束，可重复传入。 |
| `--rerun-resolved` | 无论 `--scope` 为何，额外纳入已完成、已采纳和已跳过的子任务。 |
| `--limit <n>` | 从选中的子任务里最多取前 `<n>` 个。 |

断点续跑在你确认之前不会发送任何数据。

## 连续十次失败即停 {#the-ten-failure-stop}

如果连续 10 行都未能成功完成（任意类型的失败都计入），GenMaster 会停止启动新的行；一旦有 1 行成功完成，连续失败计数清零。已经发出去的请求会等它收尾，其余尚未发送的行保持 `pending`。这个 10 次上限不可更改；下次执行断点续跑时，计数会重新从零开始。
