# 处理失败的子任务

当一次执行以失败结束，或者状态显示为 `needs_resolution` 时，可以用本页的方法收尾。处理完后，每个失败的行都会有个明确着落：要么拥有你认可的最终结果，要么被你主动跳过。排查问题时可以让 Coding Agent 代劳，但涉及重新付费发送的决定始终由你拍板，详见[配合 Coding Agent 使用](agent.md)。

如果某条回复通过了格式校验但内容答错了，它不算技术意义上的失败。这类情况请看[回复不对时怎么办](try.md#if-the-responses-are-wrong)。

本页示例均来自一段对 12 篇摘要的执行记录，连接的本地测试服务按预设脚本故意让其中 4 行失败。

## 排查失败原因 {#find-out-what-failed}

`genmaster run list review` 会列出各次执行记录及状态。计数为 `pending`（待发送）的行从未发出过，除非它们正处于或曾处于 [Gemini Batch](batch.md) 中：在 Batch 模式下，直到结果保存到本地之前这些行都会保持 `pending`（就算批次结束却没拿到结果也是如此），而且 Google 可能已经对其计费。如果有大量行停在 `pending`，可能是因为[连续十行失败](run.md#when-ten-rows-fail-in-a-row)触发了自动停止。

```console
$ genmaster run inspect review screening
❯ GenMaster.  ▶ Run inspection

⚠ 8 rows have a response and 4 failed.
[...]
▶ Jobs needing attention
• 0003: failed_request · Provider request failed during chat completion. API format:
  openai-chat. Model: stub-model. Base URL: http://127.0.0.1:8830/v1. Job: 0003. Provider
  message: Error code: 429 - Rate limit reached
[...]
• 0007: failed_validation · Structured output failed schema validation: 'probably' is not
  one of ['include', 'exclude', 'maybe'] (path: decision)
[...]
```

`failed_request` 表示没有收到可用的回复。`failed_validation` 表示收到了回复，但内容被截断、被模型拒绝，或未通过 Schema 校验。想看某一行的历次调用记录以及是否可能已计费，加上 `--job`：

```bash
genmaster run inspect review screening --job 0005
```

再同时加上 `--answers`，可以查看这一行的完整原始数据和收到的全部回复（包括未通过校验的回复）：

```bash
genmaster run inspect review screening --answers --job 0007
```

第二条命令会打印你的原始数据行；在第一条命令上加 `--output jsonl` 也会输出原始数据。如果只想展示其中几列，用 `--source-column` 逐一指定列名；不过报错信息或模型回复里仍可能引用到其他列的内容。

## 选择处理方式 {#choose-what-to-do}

| 原因 | 处理方式 |
| --- | --- |
| 触发限流（Rate limit）、服务端错误或连接中断 | 稍等片刻后断点续跑。 |
| 超时未响应 | 断点续跑；如果服务本身较慢，[延长超时等待时间](#give-slow-rows-more-time)。 |
| API Key 填错或账户余额不足 | 修正账户或密钥后断点续跑。 |
| 附件文件缺失 | 把文件放回原路径后断点续跑。 |
| 模型、参数、Schema 或提示词写错了 | 修改任务方案，重新发起一次新执行。 |
| 模型对这一行始终给不出可用结果 | 跳过该行，改为人工处理。 |

每次执行都会保存一份自己的方案快照，因此直接修改方案不会改变断点续跑时发出的内容。

> [!IMPORTANT]
> 新建一次执行会把所有行全部再发一遍（包括已经有结果的行），并可能再次产生费用。如果只想用改好的方案重发失败的那几行，把这几行单独导出成一份新的 CSV，再新建一个项目即可。

## 重新提交失败的行 {#send-the-failed-rows-again}

先预览，这一步不会发送任何数据：

```console
$ genmaster run resume review screening --dry-run
❯ GenMaster.  ▶ Resume preview

  4 rows would be sent to 127.0.0.1:8830. Nothing new has been sent.

▤ Data
  Rows             4 unfinished rows
                   jobs 0003, 0005, 0007, 0010
[...]
▶ Run
  Name             screen-production-20261223-180133
  Possibly billed  2 of 4 rows may already have cost money
  Failure reasons  Invalid response: 2, Rate limited: 1, Rejected: 1
  Billing note     A declined-by-convention response has unverified billing; it is not
                   proof the request was free.
  Run so far       ✓ completed 8   ✗ failed_request 2   ✗ failed_validation 2
[...]
```

默认的范围 `unfinished` 会选中所有待发送的行，以及没有最终结果的失败行；GenMaster 没有单独只选失败行的范围选项。如果当时还有待发送的行，而你只想重发失败的那几行，用 `--job` 逐个填入 `run inspect` 列出的子任务编号：

```bash
genmaster run resume review screening --job 0003 --job 0005 --job 0007 --job 0010 --dry-run
```

核对后用预览打印的 Plan ID 确认执行：

```bash
genmaster run apply --id <plan-id> --yes
```

> [!IMPORTANT]
> 确认执行断点续跑后，选中的每一行都会再次发送，且可能再次计费。`Possibly billed` 统计的是此前可能已经花过钱的行数；因 `429`（请求过多）被拒的请求不计入此数，但 GenMaster 无法保证服务商一定没有对它计费。

只要模型返回过内容，或者 GenMaster 无法判断服务商是否实际处理了请求（例如超时、连接中断、服务端报错），这一行就会标为可能已计费。部分可明确判断安全重试的错误，GenMaster 会在转交给你处理前自动重试一次或多次，详见[状态与重试](../reference/statuses.md#automatic-retries)。

## 为耗时较长的行延长超时 {#give-slow-rows-more-time}

超时失败的行会显示 `Request timed out.`，在断点续跑预览里归为 `Timed out`。断点续跑默认沿用当前执行方案里的超时设置（未修改时为 120 秒）。想多等一会儿，可以通过参数指定秒数：

```bash
genmaster run resume review screening --timeout-seconds 1200 --dry-run
```

这个等待时间只对本次断点续跑生效，不会改写执行里的方案快照。预览的 `Settings` 行会反映这个新数值。如果要在后续新执行中长期生效，见[为慢响应延长超时](provider.md#wait-longer-for-slow-responses)。

## 跳过某一行 {#leave-a-row-out}

在示例里，本地测试服务对 `0007` 号子任务再次返回了 `probably`。这时可以跳过它，并写明理由：

```bash
genmaster run skip review screening 0007 \
  --reason "Response outside the three choices; screen by hand"
```

跳过命令没有二次确认，会立刻生效，且必须填写 `--reason`。导出表格里仍会保留这一行，状态标为 `skipped` 且回复为空，方便你事后挑出来人工处理。

如果这一行以前已经有过可以采纳的回复，`run accept` 可以免费恢复它，执行 `run skip` 时终端也会把对应的恢复命令打印出来；否则就需要用 `--job 0007 --rerun-resolved` 重新发送。注意：GenMaster 0.2.0 无法打开带有 `skipped` 记录的执行，如果用多台设备或不同版本协作，请全部升级到更新的版本。

## 采纳另一条返回结果 {#choose-a-different-response}

每一行的每次发送都会保存为一条调用记录，其中某一条会被选为最终结果。`run accept` 可以切换采纳哪一条，且不会发送任何请求：

```bash
genmaster run accept review screening 0004 attempt_001 --reason "First response matches"
```

同一条命令也可以恢复之前跳过的行。你可以采纳的内容包括：

- 之前已经成功的旧调用记录（例如后来重发后想换回旧结果）；
- 当方案**没有设置 Schema** 时，一条虽然被截断或被拒、但仍包含可用文本的回复。

如果方案配置了 Schema，未通过 Schema 校验的结果永远不能采纳；完全没有收到回复的请求也无法采纳。

## 重新发送已完成的行 {#send-a-completed-row-again}

常规断点续跑会跳过已完成、已采纳和已跳过的行。如果确实需要重发它们，加上 `--rerun-resolved`：

```bash
genmaster run resume review screening --job 0004 --rerun-resolved --dry-run
```

> [!IMPORTANT]
> 如果不带 `--job`，`--rerun-resolved` 会选中所有已完成、已采纳和已跳过的行，哪怕同时写了 `--scope pending` 也是如此。确认执行前务必仔细检查 `Rows` 这一行。

重新发送成功后，新结果会成为最终结果；如果重发失败，原来的结果依然保留并正常导出。`run status` 和导出结果里会把这类行单独列在 `Earlier responses` 下。

## 逐行交互式处理 {#work-through-them-one-at-a-time}

```bash
genmaster run resolve review screening
```

这条交互式命令需要你在终端前亲自操作。它会把问题行按待发送、请求失败、校验失败以及可选多条结果分成几组，依次让你选择查看详情、断点续跑、采纳、跳过或暂不处理。每一步动手前都会先问你确认，默认回答为否；已跳过的行不会重复列出。

对照实验不能断点续跑也不能交互式解决，只能按[对比任务方案](compare.md#when-it-goes-wrong)的做法重新预览发起一次。如果执行仍由 Google 的批次托管，见[使用 Gemini Batch](batch.md)。

只要还有未跳过且缺少最终结果的行，直接执行导出命令会先向你确认；在自动化脚本里导出这类执行时，必须显式加上 `--allow-partial`，详见[导出结果](export.md)。

## 常见问题排查 {#when-it-goes-wrong}

- **同一批行反复失败**：用 `run inspect --job` 查看详细报错。如果根源在任务方案配置本身，断点续跑也解决不了，请调整方案后新建一次执行。
- **电脑断电或进程被强行终止**：见[意外中断或断电后如何恢复](run.md#after-a-crash-or-a-power-cut)。
- **遇到不认识的报错信息**：在[报错与排查](../reference/errors.md)里检索对照。

各个命令的完整选项见 [`run inspect`](../commands/run.md#genmaster-run-inspect)、[`run resume`](../commands/run.md#genmaster-run-resume)、[`run accept`](../commands/run.md#genmaster-run-accept)、[`run skip`](../commands/run.md#genmaster-run-skip) 和 [`run resolve`](../commands/run.md#genmaster-run-resolve)。
