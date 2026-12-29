# 完成其余数据

第 5 步（共 6 步）。完成这一步后，你选择发送的每一行都会拿到可用结果，或者被标为失败以便[进一步处理](failures.md)。开始前需要有已经[小批测试过](try.md)并检查过返回结果的执行记录。

## 发送待处理的行 {#send-the-waiting-rows}

先预览此前尚未发送的行。这里的 `screening` 是你给执行记录起的标签。这一步不会发出任何请求。

```console
$ genmaster run resume review screening --scope pending --dry-run
❯ GenMaster.  ▶ Resume preview

  8 rows would be sent to 127.0.0.1:8797. Nothing new has been sent.

▤ Data
  Rows             8 pending rows
                   jobs 0005–0012
[...]
▶ Run
  Name             v2-production-20261223-175940
  Possibly billed  0 of 8 rows may already have cost money
  Run so far       ✓ completed 4   ○ pending 8
→ Send exactly this
  Spending requires the user's approval of this plan.
    genmaster --workspace ~/caffeine-review/genmaster run apply --id 3f2937f06bb57b5f
```

像[小批测试预览时](try.md#preview)一样，核对 `Rows`、`Sends` 和 `To` 这几行。

> [!IMPORTANT]
> 下一条命令会把这些行发给你的服务商，服务商可能会按此计费。

```bash
genmaster run apply --id 3f2937f06bb57b5f --yes
```

发送过程中屏幕会实时计数。结束后进入最终状态：

```console
$ genmaster run apply --id 3f2937f06bb57b5f --yes
[...]
✓ All 12 rows have a response.

▶ Run
  Rows        ✓ completed 12
  State       complete
  Name        v2-production-20261223-175940
[...]
```

当状态变为 `complete` 时，即可[导出结果](export.md)。

## 分批发送 {#send-a-few-at-a-time}

加上 `--limit <n>` 可以只发送接下来的 `<n>` 个待处理行，其余行仍以待发送状态留在同一次执行记录中：

```bash
genmaster run resume review screening --scope pending --limit 4 --dry-run
```

`--scope pending` 只选中状态为 `pending`（待发送）的行，包括从未发出过的行，以及一次没有拿到结果就结束的 [Gemini Batch](batch.md) 中那些 Google 可能已经计费的行。如果不加这个选项，断点续跑还会一并选中失败的行，这可能会让你再次付费。详见[处理失败的行](failures.md)。

断点续跑使用的依然是启动那次执行时锁定快照保存的方案。要改用编辑后的方案，请发起一次新执行。

## 查看执行进度 {#watch-a-run}

`run status` 只读取本地文件，显示当前执行的状态、按状态统计的行数、服务商返回的 token 用量以及下一步建议。

```bash
genmaster run status review screening
```

想在另一个终端窗口里持续跟踪进度，可以加上 `--watch`。它会每秒刷新一次画面，直到你按 Ctrl-C 退出（这不会中断正在执行的任务）。`--watch` 是给人看终端用的，脚本中应去掉它直接调用 `run status`。

```bash
genmaster run status review screening --watch
```

发送进行期间，正在等待回复的行会统计为 `sending`。请在没有发送请求时再给执行记录打标签。

## 安全停止 {#stop-safely}

按**一次 Ctrl-C**：GenMaster 会停止发送新请求，等待已经发出的请求返回并保存它们的结果，其余行保持待发送状态。

```console
⚠ Stopped: finishing 2 requests already sent; unsent rows stay pending. Ctrl-C now quits
  without their responses.
```

在另一个终端里执行 `run stop` 效果相同，命令会在请求收尾停止后返回：

```bash
genmaster run stop review screening
```

关闭终端窗口或发送 `SIGTERM` 信号也会触发同样安全的停止流程。用 `nohup` 启动的任务则在关闭终端后仍会继续。

**连按两次 Ctrl-C** 会立即退出：GenMaster 不再等待，已经在路上的回复会丢失，但服务商仍可能继续处理并计费，这些行会变为标记着「可能已计费」的失败行。如果执行已经在停止收尾阶段，再按一次 Ctrl-C 也会立即退出。

`run stop` 同样可以停止对照实验，但对照实验不支持断点续跑。至于 [Gemini Batch](batch.md)，无论你在本地做什么，任务都会继续在 Google 端处理。

## 意外中断或断电后的恢复 {#after-a-crash-or-a-power-cut}

即使电脑断电或进程被强行终止，执行记录依然完整留在硬盘上，可以直接断点续跑，不需要先运行任何修复命令。

| 中断瞬间各行所处状态 | 恢复后的状态 |
| --- | --- |
| 已经保存回复 | 记为 `completed`；如果未通过校验则记为失败。除非失败，否则不会重发。 |
| 正在发往服务商的路上 | 记为 `failed_request`，并标为可能已计费。最多不超过你设置的并发数。 |
| 尚未发出 | 保持 `pending`（待发送）。 |

遗留的 `.genmaster.lock` 文件不会阻塞任何操作，因为进程结束时操作系统会自动释放文件锁，请勿手动删除它们。执行记录末尾如果有写了一半的行，GenMaster 也会[自动妥善处理](../reference/files.md#eventsjsonl)。

### 查看剩余状态 {#see-what-is-left}

下面示例来自一次共 12 行的执行记录：它在有 2 行处于发送途中时被强行终止。如果你之前没有给执行记录加标签，可以用 `genmaster run list review` 查出它的完整名称。

```console
$ genmaster run status review v2-production-20261223-183446
❯ GenMaster.  ▶ Run status

⚠ 6 rows have a response, 2 failed, and 4 have not been sent.
[...]
▶ Run
  Rows                  ✓ completed 6   ✗ failed_request 2   ○ pending 4
  State                 needs_resolution
[...]
  Local execution       no
[...]
```

`Local execution` 显示 `no`，表示当前没有进程在执行这个任务。只要存在没有最终结果的失败行，状态就会是 `needs_resolution`；如果只有待发送行，状态则是 `incomplete`。要查看某条被中断的行的具体情况以及是否可能已计费，可以通过它的子任务编号查看详情：

```bash
genmaster run inspect <project> <run> --job <job>
```

中断前用过的预览 Plan ID 已经失效，不会再发送任何数据，请重新生成预览。

### 只发送尚未发出的行 {#send-only-the-rows-that-never-left}

```console
$ genmaster run resume review v2-production-20261223-183446 --scope pending --dry-run
[...]
  Rows             4 pending rows
                   jobs 0009–0012
[...]
  Possibly billed  0 of 4 rows may already have cost money
[...]
```

这会跳过刚才正在发送途中的那 2 行，因为它们现在已经归为失败行。

### 连同中断的行一起发送 {#send-those-and-the-interrupted-rows}

不指定 `--scope` 时，默认会选中所有待发送行，以及所有没有最终结果的失败行（也包括中断前就已经失败的行）。

```console
$ genmaster run resume review v2-production-20261223-183446 --dry-run
[...]
  Rows             6 unfinished rows
                   jobs 0007–0012
[...]
  Possibly billed  2 of 6 rows may already have cost money
[...]
    genmaster --workspace ~/caffeine-review/genmaster run apply --id cbf4a659ec6c6c9e
```

> [!IMPORTANT]
> 发送途中被中断的行可能已经产生费用，重新提交可能导致二次计费。确认执行前请务必核对 `Possibly billed` 一行。

用你选中的那份预览给出的 Plan ID 确认执行：

```bash
genmaster run apply --id <plan-id> --yes
```

对照实验无法继续，请重新预览一次新的对照实验。Gemini Batch 中断后的情况见[关闭终端或按下 Ctrl-C 之后](batch.md#closing-the-terminal-or-pressing-ctrl-c)。

## 连续 10 行失败时 {#when-ten-rows-fail-in-a-row}

如果连续出现 10 行失败，执行会自动停止发送新行，这通常意味着密钥、模型名或参数设置有误。已经发出的请求仍会等待完成，其余行保持待发送状态。

此时结果会显示 `Kill switch fired  yes` 和 `Latest error`。请先查看这条错误信息：如果是方案配错了，修改后发起一次新执行；如果是外部原因（例如账号额度限制），解决后再断点续跑。连续 10 行的阈值是固定的。注意该命令仍会以状态码 0 退出，因此脚本必须检查实际的行状态计数。

## 遇到问题时 {#when-it-goes-wrong}

- **部分行失败了**：见[处理失败的行](failures.md)。
- **执行提前停止了**：见[连续 10 行失败时](#when-ten-rows-fail-in-a-row)。
- **确认执行被拒绝**：预览之后数据、任务方案或方案里的文件发生过变动。请重新生成预览。
- **提示 `was frozen under parameter contract`**：该执行记录已无法继续发送，请用当前方案发起一次新执行。见 [`run resume`](../commands/run.md#genmaster-run-resume)。
- **提示 `Local mutation lock is already in use`**：另一条命令正在操作这次执行记录。等它结束，或用 `run stop` 将它停下。

完整选项见 [`run resume`](../commands/run.md#genmaster-run-resume)、[`run apply`](../commands/run.md#genmaster-run-apply)、[`run status`](../commands/run.md#genmaster-run-status) 和 [`run stop`](../commands/run.md#genmaster-run-stop)。
