# 使用 Gemini Batch

使用 Google 的异步批量接口后，你可以在任务结束时统一取回每一行的结果。当你的任务方案采用 `gemini` 格式、已经在少量行上试过效果且不需要立刻拿到回复时，适合用这种模式。Google 接收批次后，就可以关闭终端。GenMaster 不提供费用估算，请自行对比 Google 批量请求与普通请求的定价。

它会替代第 5 步[完成其余数据](run.md)：你新建一次执行，把整批数据作为一个 Batch 提交并在完成后采集结果，再像往常一样[导出结果](export.md)。

本页示例均由本地测试服务录制，只用来展示 GenMaster 的发送内容和记录格式，未针对 Google 线上服务实测。

> [!IMPORTANT]
> Batch 总是会把新执行里的全部行一次发出去。之前在对照实验或通过 `--limit` 试过的行，都会再次发送并重新计费。

## 提交批次 {#submit}

先预览，这一步不会发送任何数据：

```bash
genmaster run start review --recipe v2 --batch --dry-run
```

预览里的 `Rows` 行会显示 `all 12, from source.csv` 和 `as one Gemini batch`。确认无误后，用打印出的 Plan ID 确认执行。批次提交成功就会返回：

```console
$ genmaster run apply --id b687c36f7c5152fc --yes
[...]
  The rows are with Google as one batch, and no response is saved yet.

▶ Run
  Rows            ○ pending 12
  State           submitted
  Name            v2-production-20261223-164440
  Batch           submitted
  Batch name      genmaster:v2-production-20261223-164440:cfc0c908524b4085962c6b8bdcfe867f
  Provider state  JobState.JOB_STATE_PENDING
  Submitted jobs  12
  Uncertain       no
[...]
→ Collect the batch
    genmaster run batch-collect review v2-production-20261223-164440 --wait
```

`Batch name` 是该批次在 Google 控制台里的名称。如果 Google 拒绝该批次，或无法确认请求是否送达，命令会以退出码 1 返回，但仍会打印当前状态，请查看 `State`。如果某一行无法组装请求（例如附件文件缺失），它会标为 `failed_request` 且不会加入批次；若所有行都无法准备，命令直接失败且不会创建批次。此时执行记录已生成，可以用 `run list` 找到它并检查失败详情。

## 采集结果 {#collect}

向 Google 查询一次批次是否完成：

```bash
genmaster run batch-collect review v2-production-20261223-164440
```

或者持续轮询直到结束：

```bash
genmaster run batch-collect review v2-production-20261223-164440 --wait
```

不加 `--wait` 时，GenMaster 只向 Google 查询一次；如果批次已完成，就保存返回结果。加上 `--wait` 后，它会每 30 秒查询一次，直到批次结束或需要你处理；遇到临时错误时会自动拉长等待间隔。如果提交状态处于[未知（`submission_unknown`）](#submission-unknown)，在连续 10 次查询都找不到该批次后会停止轮询。

```console
$ genmaster run batch-collect review v2-production-20261223-164440 --wait
❯ GenMaster.  ▶ Batch collection

  Asking for the batch until it ends. Ctrl-C stops the asking, and the batch goes on.
  Batch poll: submitted (JobState.JOB_STATE_PENDING)
  Batch poll: collected (JobState.JOB_STATE_SUCCEEDED)

✓ All 12 rows have a response.
[...]
  Batch                 collected
  Batch name
    genmaster:v2-production-20261223-164440:cfc0c908524b4085962c6b8bdcfe867f
  Batch wait            collected
[...]
```

加上 `--timeout-minutes 60` 可以在等待 1 小时后停止轮询。采集命令不会提交任何新数据，随时反复执行都安全；`run status` 则只读取你本地磁盘上的记录。

使用 `--wait` 时，只有成功采集到结果才会返回退出码 0。不加 `--wait` 时，只要批次尚未结束也返回 0；如果无法联系 Google、结果保存失败，或批次已结束却没有可用结果，则返回 1。

当状态变成 `collected` 后，就可以[导出结果](export.md)。部分行仍可能失败，例如回复被截断或未通过 Schema 校验，处理方式见[处理失败的子任务](failures.md)。对这些行做断点续跑时，会改为发送单独请求，不再另建批次。

## 关闭终端或按下 Ctrl-C {#closing-the-terminal-or-pressing-ctrl-c}

这些操作都不会取消批次。GenMaster 无法在 Google 侧取消批次，`run stop` 也做不到。只要 Google 已经接收了批次，就会继续处理并可能计费；要取消批次，请前往 Google 控制台操作。

| 中断时机 | 留下的状态 | 后续做法 |
| --- | --- | --- |
| 上传数据行或附件文件期间 | `preparing` 或 `prepared` | 尚未创建批次。先预览 `run resume`，确认执行即可继续提交。 |
| 正在向 Google 创建批次时 | `submitting` | 批次可能已经创建。执行 `batch-collect` 查询。 |
| 状态进入 `submitted` 之后（包括 `--wait` 期间） | `submitted` | 随时执行 `batch-collect` 即可。 |

在提交过程中按下 Ctrl-C 会打印当前残留状态，并以退出码 1 退出：

```console
$ genmaster run apply --id c355c775311b0097 --yes
[...]
✗ Stopped while the batch was being submitted. It may exist at the provider, carry on
  running and be billed; GenMaster cannot cancel it. Its name there is
  genmaster:v2-production-20261223-164515:bf33263475e54337bbeecc3a926fc014.

→ Collect the batch
    genmaster run batch-collect review v2-production-20261223-164515 --wait
```

在 `--wait` 期间按下 Ctrl-C 不会输出提示，直接以 130 退出。直接关闭终端则会静默结束进程。无论哪种情况，`run status` 都能查到当前所处的状态。

## 查看批次状态 {#read-the-state}

`run status` 和 `run batch-collect` 会在 `Batch` 一栏显示当前状态。只要状态仍为 `preparing`、`prepared`、`submitting`、`submitted`、`submission_unknown`、`collecting` 或 `collection_failed`，这批行就由批次占用。此时不能采纳、跳过或导出它们，加上 `--allow-partial` 也不行；除了继续完成 `preparing`/`prepared` 状态的批次，或[放弃该批次](#abandon-a-batch)之外，断点续跑也会被拒绝。所有状态的说明见[状态与重试](../reference/statuses.md#batch-states)。

## 常见问题排查 {#when-it-goes-wrong}

对照 `batch-collect` 或 `run status` 显示的状态查找处理方式：

- [`submission_failed`](#submission-failed)：Google 未接收该批次。
- [`submission_unknown`](#submission-unknown)：无法确定批次是否已创建。
- [`collection_failed`](#collection-failed)：结果文件未能保存成功。
- [`failed`、`cancelled` 或 `expired`](#failed-cancelled-or-expired)：批次已结束但没有结果。
- [`Batch note` 旁出现 `404`](#the-provider-no-longer-finds-the-batch)：Google 找不到该批次。

### 提交失败（submission_failed） {#submission-failed}

`submission_failed` 表示 Google 没有接收该批次。查看 `Last error` 解决原因后，预览一次断点续跑：

```bash
genmaster run resume <project> <run> --dry-run
```

```bash
genmaster run apply --id <plan-id> --yes
```

Google 没有为这批行生成任何结果，因此它们仍计为未发送。此前已上传的输入文件，GenMaster 会请求 Google 删除。确认这份预览后，GenMaster 会像普通执行一样逐行发送单独请求，预览里也会写明这一点。同一次执行记录里无法再提交第二个批次。

### 提交状态未知（submission_unknown） {#submission-unknown}

`submission_unknown` 表示创建批次的请求没有收到明确响应，批次可能存在也可能不存在。GenMaster 绝不会自行重发。请执行 `batch-collect`，它会按批次名称去查；如果恰好找到一个同名批次，状态会恢复为 `submitted`。

如果没找到，也不能证明它一定不存在。动手做其他操作之前，先去 Google 控制台按 `Batch name` 搜索确认（`run status` 和 `batch-collect` 都会打印这个名字）。

确认控制台里也没有这个批次后，才可以[放弃批次](#abandon-a-batch)。如果 GenMaster 查到多个同名批次，它无法替你挑选，也会拒绝放弃操作。

### 采集失败（collection_failed） {#collection-failed}

`collection_failed` 表示批次已经结束，但 GenMaster 没能把所有返回结果保存到本地。大多数情况是整个结果文件格式有误被拒收，一行未存；如果是中途出错（例如磁盘满了），已经保存的行会保留各自的状态。再次执行 `batch-collect`，它会先尝试从本地已有的文件接着保存，只有失败时才会重新下载。`Batch note` 会给出具体原因：

```console
$ genmaster run batch-collect review v2-production-20261223-164513
❯ GenMaster.  ▶ Batch collection

⚠ The batch's result file could not be used.
[...]
  Batch                 collection_failed
  Batch name
    genmaster:v2-production-20261223-164513:918492eebec341f4b24b8a647ee0838b
  Batch note            Batch result line 3 is blank.
[...]
```

下载到的文件会保存在执行目录下的 `batch/batch_results.jsonl`（除非它不是合法的 UTF-8 文本）。如果反复采集依然失败，可以选择放弃批次并重新付费发送。

### 批次失败、已取消或已过期 {#failed-cancelled-or-expired}

批次已经结束，但没有任何结果下载到本地。各行状态仍为 `pending`（待发送），但 Google 已经收到过这些请求，有可能已产生费用。`run inspect --answers` 会提示这一点，断点续跑的预览也会把它们计入 `Possibly billed`（可能已计费）。先去 Google 控制台核对账单，再按[提交失败](#submission-failed)里的步骤预览断点续跑，改用单独请求重新发送。

GenMaster 会把批次输入和附件文件上传到 Gemini Files API。当批次被拒绝时，它会立刻请求 Google 删除这些文件；其他情况下，则在 `run batch-collect` 确认批次结束后请求删除。因此即使批次失败或过期，也建议执行一次 `batch-collect` 触发清理。Google 会在 [48 小时](../data-and-cost.md#what-leaves-your-computer)后自动删除残留文件；但 Google 侧生成的结果文件，GenMaster 不会主动删除。

### 服务商找不到该批次 {#the-provider-no-longer-finds-the-batch}

`batch-collect` 在 `Batch note` 旁显示 `404`，状态停留在 `submitted`，且 `--wait` 以 `permanent_failure` 结束。先检查当前使用的是不是提交该批次时的同一个 API Key，再去 Google 控制台里找一找。如果控制台里还在，换回正确的 Key 重新采集；如果确实已经没了，可以[放弃批次](#abandon-a-batch)。

## 放弃批次 {#abandon-a-batch}

放弃批次会丢弃原有批次跟踪，并在同一条命令里把未完成的行改为单独请求重新发送。只有以下三种情况允许放弃：`collection_failed`、`submission_unknown` 且 `batch-collect` 未找到匹配批次，以及 `submitted` 且最近一次 `batch-collect` 收到 `404`。发送前 GenMaster 会再向服务商确认一次；如果发现批次其实还在，会拒绝放弃。

如果你只是想直接删掉整个项目，请改用 [`project reset` 或 `project remove`](../commands/project.md#genmaster-project-reset)。在上述三种情况下，删除项目不会被阻塞，也不会产生额外费用。

```bash
genmaster run resume <project> <run> --abandon-batch --dry-run
```

```bash
genmaster run apply --id <plan-id> --yes
```

预览里会写出批次名称以及你需要同意的声明，确认执行时必须显式加上 `--yes`。

> [!WARNING]
> 放弃批次并不会在 Google 侧取消任务。如果该批次其实还在执行或已经计费，你将为同一批行支付两次费用。

## Batch 模式不支持的情况 {#what-batch-refuses}

出现以下任一情况时，GenMaster 会在创建执行前直接拒绝：

- 使用 `openai-responses` 或 `openai-chat` 格式；
- 传入 `--limit`（包括在 `run one-shot` 中使用）；
- 任务方案里设置了 `media_resolution`、附加参数（`generation.extra_body`），或配置了[附加参数列](per-row.md)；
- [任务方案列](per-row.md)里实际用到了不止一份方案，或填了不存在的方案名。

附件和结构化输出都可以正常配合 Batch 使用。[对照实验](compare.md)不支持 Batch 模式。

完整选项说明见 [`run start`](../commands/run.md#genmaster-run-start)、[`run batch-collect`](../commands/run.md#genmaster-run-batch-collect) 和 [`run resume`](../commands/run.md#genmaster-run-resume)。
