# 文件与执行记录

GenMaster 保存的所有内容都以可读文件存放在工作区目录里。本页列出这些文件、说明哪些可以编辑，以及如何直接读取发出去的请求和收到的回复。

## 工作区目录结构 {#the-workspace}

下面是[第一次使用](../tutorial.md)在完成一次正式执行和两次对照实验后的工作区目录（部分重复文件已省略）：

```text
genmaster/.gitignore
genmaster/plans/595409038cdc9f45.jsonl
[...]
genmaster/projects/review/.genmaster.lock
genmaster/projects/review/compare/20261223-175951/compare_manifest.json
genmaster/projects/review/compare/20261223-175951/comparison.xlsx
[...]
genmaster/projects/review/inputs/sample_sets/pilot/sample_set.yaml
genmaster/projects/review/inputs/sample_sets/pilot/subset.csv
genmaster/projects/review/inputs/source.csv
genmaster/projects/review/project.yaml
[...]
genmaster/projects/review/recipes/v2/recipe.yaml
genmaster/projects/review/recipes/v2/schema.json
genmaster/projects/review/recipes/v2/system_prompt.txt
[...]
genmaster/projects/review/runs/v2-production-20261223-175940/.genmaster.lock
genmaster/projects/review/runs/v2-production-20261223-175940/events.jsonl
[...]
genmaster/projects/review/runs/v2-production-20261223-175940/frozen/v2/prompts/system_prompt.txt
genmaster/projects/review/runs/v2-production-20261223-175940/frozen/v2/recipe.yaml
genmaster/projects/review/runs/v2-production-20261223-175940/frozen/v2/schema/schema.json
genmaster/projects/review/runs/v2-production-20261223-175940/jobs.jsonl
genmaster/projects/review/runs/v2-production-20261223-175940/run.json
genmaster/projects/review/runs/v2-production-20261223-175940/run.log
[...]
```

项目目录下还可能有 `.env` 文件；使用 Gemini Batch 的执行目录里会多出一个 `batch/` 文件夹。

> [!IMPORTANT]
> 工作区里以明文保存着你的 API Key、完整数据副本和全部返回结果，每次执行也会保留每行的所有列（包括未发送的列）。请注意保管工作区目录，不要公开泄露。

## 哪些文件可以编辑 {#what-you-may-edit}

| 文件 | 存放内容 | 可否编辑 | 修改或删除的后果 |
| --- | --- | --- | --- |
| `.gitignore` | 防止把 API Key、数据、执行记录和预览提交到 Git 的忽略规则；只在首次创建时写入，不会覆盖。 | 可以 | 删掉规则可能导致你的密钥或数据被提交到版本库。 |
| `plans/<plan-id>.jsonl` | 单份已保存的预览，以及它是否已确认执行。 | 不要 | 删除后无法再用该 Plan ID 确认执行或查询状态。 |
| `project.yaml` | 项目的[配置项](settings.md#projectyaml)。 | 可以 | 未知键会在下次更新时被丢弃；如果有语法错误，针对该项目的命令会被拒绝，`project list` 会在项目旁显示报错。 |
| `.env` | API Key，每行一条 `<name>=<value>`。 | 可以 | 删掉的密钥需要重新设置。 |
| `inputs/source.csv` | 项目保存的源数据副本。 | 谨慎编辑 | 见表格下方的说明。 |
| `sample_set.yaml` | 随机种子、选中的行号位置以及源数据指纹。 | 不要 | 可能导致测试集选中其他行或无法读取。 |
| `subset.csv` | 选出的测试集行副本，仅供人眼查阅。 | 不要 | 对照实验实际从 `source.csv` 读取行，修改此文件不起作用。 |
| `recipe.yaml` | `recipes/<name>/` 下某份方案的[配置项](settings.md#recipeyaml)。 | 可以 | 影响之后发起的执行；未知键会被拒绝。 |
| `recipes/<name>/` | 与 `recipe.yaml` 同目录的提示词和 Schema 文件副本。 | 可以 | 影响之后发起的执行。 |
| `run.json` | 执行名称、类型、方案、数据指纹以及首次确认信息。 | 不要 | 执行记录将无法读取。 |
| `jobs.jsonl` | 本次执行锁定快照下来的每一行数据（含所有列），每行一条记录。 | 不要 | 执行记录将无法读取或断点续跑。 |
| `events.jsonl` | 每一次请求、返回结果和人工决定。 | 不要 | 丢失返回结果，或导致执行记录被拒绝读取。 |
| `events.jsonl.torn-<date>-<time>` | 清理[末尾损坏行](#damaged-or-incomplete-last-lines)时留下的备份。 | 无需编辑 | 只会失去这份损坏字节的备份。 |
| `frozen/` | 这次执行实际使用的方案、提示词和 Schema 锁定快照。 | 不要 | `status`、`inspect`、`export` 和 `resume` 都会拒绝读取这次执行。 |
| `run.log` | 按本地时间记录的可读日志，可通过 `logging.file_path` 改名。 | 无需编辑 | 只会丢失日志。 |
| `batch_input.jsonl` | `batch/` 下保存的 [Gemini Batch](../how-to/batch.md) 请求文件，含你的行数据。 | 不要 | 尚未提交的 Batch 可能无法继续。 |
| `batch_results.jsonl` | `batch/` 下从 Google 下载回来的原始结果文件。 | 不要 | 会丢失 Google 返回结果的原始副本。 |
| `exports/` | [导出命令](../how-to/export.md)生成的结果文件，命名为 `<run>-export-<date>-<time>`。 | 可以 | 没有其他文件依赖它，随时可以重新导出。 |
| `comparison.xlsx` | 位于 `compare/<date>-<time>/` 下的[对比工作簿](../how-to/compare.md)。 | 可以 | 没有其他文件依赖它。 |
| `compare_manifest.json` | 对比工作簿旁边的元数据记录。 | 无需编辑 | 只会丢失这次对比的记录清单。 |
| `.genmaster.lock` | 防止两个命令同时写入同一目录的锁文件。 | 不要 | 见表格下方的说明。 |
| `.genmaster.stop` | `run stop` 写下的停止信号文件，仅在等待停止期间存在。 | 不要 | 正在运行的命令收不到停止请求。 |
| `GENMASTER.md` | 放在任务目录里的 Coding Agent [工作备忘](../how-to/agent.md)，GenMaster 程序本身不会写它。 | 谨慎编辑 | 下一次 Agent 会话会丢失之前约定的事项。 |

命令结束后，工作区、项目或执行目录里的 `.genmaster.lock` 文件仍会留在原地。这个文件本身不会阻塞任何命令，因为进程退出（哪怕崩溃）时操作系统会自动释放文件锁。遇到锁定报错时**切勿删除 `.genmaster.lock`**，那说明确实有另一条命令还在运行。

修改 `source.csv` 只影响之后发起的执行，因为每次执行都有自己锁定快照的行。同时它还会带来以下影响：

- 基于旧数据创建的测试集会被拒绝使用。
- 修改前生成的未执行预览会失效并被拒绝。
- 如果方案里引用了被你重命名或删掉的列名，预览也会被拒绝，请保留方案正在使用的列名。

如果是用 `--column` 或 `--empty-source` 创建的项目，就是通过编辑 `inputs/source.csv` 来添加数据行。

`run.json` 在创建执行记录时写入一次，之后不再修改。标签、后续确认以及执行过程中发生的所有变化都追加写入 `events.jsonl`，因此 `run.json` 里的 `label`、`execution_mode` 和 `execution_stop` 可能不是最新值。请以 [`run status`](../commands/run.md#genmaster-run-status) 报告的当前状态为准。

## 已保存的预览 {#saved-previews}

加 `--dry-run` 生成的预览会在 `plans/` 目录下存成一个以 Plan ID 命名的文件。第一行是 `previewed` 记录，包含命令、参数、待发送内容的指纹以及预览内容本身；确认执行后会追加一行 `applied` 记录，写明执行时间和生成的执行目录。正因为有这行记录，同一个 Plan ID 才不会发送两次。详见[先小批测试](../how-to/try.md#approve)。

## events.jsonl

这个文件是一次执行记录的事实来源。GenMaster 只向它末尾追加内容，并据此推算每一行的当前状态。每行是一个 JSON 对象，包含以下键：

| 字段 | 含义 |
| --- | --- |
| `format` | 记录格式版本号，当前为 `1`。 |
| `seq` | 日志内的顺序号，从 1 开始连续递增。 |
| `event` | 事件类型，见下表。 |
| `recorded_at` | UTC 时间戳。 |
| `run_name`、`job_id`、`attempt_id` | 所属的执行、子任务和调用记录；涉及整次执行时后两者为 `null`。 |
| `key` | 某些记录的附加标识，其余时候为 `null`。 |
| `origin` | `runtime`，或从旧目录结构转换而来的 `converted`。 |
| `data` | 该事件类型的具体内容。 |

| `event` | 写入时机 | `data` 中的字段 |
| --- | --- | --- |
| `execution_started` | 本轮发送开始时。 | `at`、`execution_fingerprint` |
| `execution_finished` | 本轮发送正常结束时；若进程被强行终止则缺失。 | `execution_stop` |
| `attempt_allocated` | 新建一条调用记录时。 | 空 |
| `prepared` | 请求拼装完成、即将发送前。 | `system_instruction`、`request_text`、`file_parts`、`model`、`parameters`、`extra_body` 等 |
| `dispatched` | 每次实际向服务商发起调用前。 | `ordinal`；从第 2 次调用起附带 `retry` |
| `response_received` | 收到服务商回复、尚未校验前。 | `raw_response`、`provider_outcome`、`provider_report` |
| `finished` | 调用记录结束时。如果进程在 `response_received` 后崩溃，后续命令会补做校验并写入本事件。 | `report`、`parsed_output`、`extraction` |
| `recovered` | 进程中断且未保存回复时，由后续命令代为收尾关闭。 | `report` |
| `accepted` | 人工采纳一条调用记录时。 | `reason` |
| `skipped` | 人工跳过一行时。 | `reason` |
| `approval_recorded` | 记录后续批次确认时。 | `approval` |
| `label_changed` | 为执行设置或清空标签时。 | `label` |
| `export_settings_changed` | 保存导出列设置时。 | `source_columns`、`generated_columns`、`column_order`、`display_names` |
| `tail_truncated` | 截断末尾损坏行时。 | `backup`、`bytes` |
| `execution_mode_changed` | 在 Batch 与普通发送模式之间切换时。 | `execution_mode` |
| `batch_request_prepared`、`batch_upload_recorded`、`batch_uploads_selected`、`batch_collection_bound`、`batch_state_changed` | [Gemini Batch](../how-to/batch.md) 的各个阶段。 | Batch 详情 |
| `batch_abandoned`、`batch_cleanup_recorded` | 仅见于旧版执行记录，当前版本只读不写。 | Batch 详情 |
| `converted_job_state`、`storage_converted` | 从旧目录格式转换而来。 | 转换详情 |

每一行 `dispatched` 代表向服务商发起了一次真实请求。统计实际发出了多少次请求时，请统计 `dispatched`，不要只数行数或调用记录数（Gemini Batch 不会写入 `dispatched` 事件）。

### `possibly_billed` 的判定依据 {#evidence-for-possibly_billed}

`possibly_billed` 表示服务商可能已经为该次调用记录收取了费用。执行 `run inspect <project> <run> --job <job>` 可以查看某一行的每条调用记录是否标记为可能已计费：

```bash
genmaster run inspect review screening --job 0005
```

该标记完全根据 `events.jsonl` 中的事件推算。进入执行目录后，可以查看某条子任务的 `dispatched`、`response_received`、`finished` 和 `recovered` 事件：

```bash
jq -c 'select(.job_id=="0005") | {attempt_id, event, data}' events.jsonl
```

只要模型发回了任何响应内容，或者请求已发出但没有明确结果（例如遇到崩溃、超时或服务端错误），该次调用记录就会标记为可能已计费。请求从未发出的情况不计费；服务商以 4xx 状态拒绝且状态码不是 408、409 或 425 的，也不计入可能已计费。每种情形的完整对照表见[状态与重试](statuses.md#outcomes)。

### 单行从头到尾的记录示例 {#one-row-from-start-to-finish}

下面摘录了入门示例里子任务 `0004` 的事件记录（省略了包含完整请求内容的 `prepared` 行）：

```json
{"format": 1, "seq": 14, "event": "attempt_allocated", "recorded_at": "2026-12-23T17:59:41.319976Z", "run_name": "v2-production-20261223-175940", "job_id": "0004", "attempt_id": "attempt_001", "key": null, "origin": "runtime", "data": {}}
[...]
{"format": 1, "seq": 17, "event": "dispatched", "recorded_at": "2026-12-23T17:59:41.331527Z", "run_name": "v2-production-20261223-175940", "job_id": "0004", "attempt_id": "attempt_001", "key": null, "origin": "runtime", "data": {"ordinal": 1}}
{"format": 1, "seq": 20, "event": "response_received", "recorded_at": "2026-12-23T17:59:41.553653Z", "run_name": "v2-production-20261223-175940", "job_id": "0004", "attempt_id": "attempt_001", "key": null, "origin": "runtime", "data": {"raw_response": "{\"decision\": \"include\", \"reason\": \"Adult trial with placebo.\"}", "provider_outcome": {"kind": "completed", "status": "completed", "detail": null, "response_id": "demo-v2-4"}, "provider_report": {"served_model": "gemini-3.1-flash-lite", "usage": {"input_tokens": 198, "output_tokens": 15, "reasoning_tokens": 0}}}}
{"format": 1, "seq": 21, "event": "finished", "recorded_at": "2026-12-23T17:59:41.556661Z", "run_name": "v2-production-20261223-175940", "job_id": "0004", "attempt_id": "attempt_001", "key": null, "origin": "runtime", "data": {"report": {"ok": true, "structured_output": true}, "parsed_output": {"decision": "include", "reason": "Adult trial with placebo."}, "extraction": {"step": "direct", "attempts": [{"step": "direct", "error": null}]}}}
```

其中 `seq` 之间的空号是因为并发处理着其他行。

`prepared` 事件记录了 GenMaster 准备发送的内容，本身不证明服务商已经收到或接收该请求。附件在记录里只保存路径、文件类型和生成请求时计算的哈希值，不把附件正文写进日志。

## 读取请求与返回结果 {#read-a-request-and-a-response}

在执行目录下运行以下 [`jq`](https://jqlang.org) 命令即可查看详情。执行目录路径会在每次执行结束时打印，也可以从 `genmaster --output jsonl run status <project> <run>` 输出的 `data.summary.run_path` 里获取。

对于 `run start` 或 `run one-shot` 创建的执行，子任务 `0012` 对应项目源数据不含表头的第 12 行；对于对照实验，它对应测试集里的第 12 行。想按自己的 ID 列查找子任务编号，可以查询 `jobs.jsonl`：

```console
$ jq -r 'select(.source_row_data.id=="12") | .job_id' jobs.jsonl
0012
```

查看为某一行拼装出来的请求消息（自定义模板模式下，这就是填入行数据后的用户提示词）：

```console
$ jq -r 'select(.event=="prepared" and .job_id=="0004") | .data.request_text' events.jsonl
<TITLE>
Caffeine and reaction time (p = 0.051)
</TITLE>

<ABSTRACT>
18 adults completed a reaction-time task after caffeine or placebo. Caffeine shortened responses (p = 0.051), a result we describe as approaching significance.
</ABSTRACT>
```

提示词（或自定义模板模式下的系统提示词）保存在 `.data.system_instruction`。查看服务商返回的原文：

```console
$ jq -r 'select(.event=="response_received" and .job_id=="0004") | .data.raw_response' events.jsonl
{"decision": "include", "reason": "Adult trial with placebo."}
```

按行列出这次执行中的所有错误：

```bash
jq -r 'select(.event=="finished" and .data.report.ok==false)
  | "\(.job_id) \(.data.report.error)"' events.jsonl
```

同一行如果有多次调用，会打印多行，可以加上 `.attempt_id` 加以区分。如果不想手写 `jq`，[`run inspect --job`](../commands/run.md#genmaster-run-inspect) 会整理汇总每条调用记录，加上 `--answers` 则会把原始行与回复一起打印出来。

## 末尾行损坏或不完整 {#damaged-or-incomplete-last-lines}

程序崩溃或磁盘空间耗尽时，`events.jsonl` 的最后一行可能只写了一半。GenMaster 只把完整写入磁盘的行视作有效记录：只读命令会忽略末尾半行，并在 JSONL 输出里附带 `evidence_warning`；下一条修改该执行记录的命令会自动把半行截除，将原字节保留为 `events.jsonl.torn-<date>-<time>`，并在日志中记一条 `tail_truncated`，无需人工干预。

如果损坏发生在 `events.jsonl` 的其他位置或 `jobs.jsonl` 中，所有读取、发送和导出命令都会拒绝执行，GenMaster 不会自行猜测修复。动手排查前请先备份整个执行目录，相关情况见[报错与排查](errors.md#a-damaged-run)。
