# 输出与退出状态

本页说明供脚本解析的 JSONL 输出格式、每条命令的退出状态码，以及导出文件的具体布局。完整脚本示例见[在脚本中使用](../how-to/scripts.md)。

## 退出状态 {#exit-statuses}

个别行处理失败不会改变命令本身的退出状态码；要检查每行状态，请使用 [`run status`](../commands/run.md#genmaster-run-status)。

| 状态码与触发命令 | 含义 |
| --- | --- |
| 任意命令返回 `0` | 命令完成了自身职责；其中仍可能有失败的数据行。 |
| `--dry-run` 返回 `0` | 预览已生成，未发送任何请求。 |
| 在交互确认时回答 no 返回 `0` | 未执行任何操作。 |
| 发送途中首次按 Ctrl-C 或收到 `SIGTERM` 返回 `0` | 已安全停止执行；可能还有待发送的行。 |
| `run batch-collect` 返回 `0` | 已取回结果，或 Batch 尚未结束。 |
| `run batch-collect --wait` 返回 `0` | 仅当 `wait_result.outcome` 为 `collected` 时返回 0。 |
| 任意命令返回 `1` | 命令执行失败。 |
| 在交互提示时按 Ctrl-C 返回 `1` | 命令被取消。 |
| 发送途中第二次按 Ctrl-C 返回 `1` | 命令被立即强行中止。 |
| 提交 Gemini Batch 返回 `1` | Batch 被拒绝，或无法确认是否已经提交成功，详见下文。 |
| `run batch-collect` 返回 `1` | 未能取回结果，原因详见下文。 |
| 任意命令返回 `2` | 命令行参数有误，例如传入未知选项或缺少必填参数。 |
| `run batch-collect --wait` 返回 `130` | 你在等待轮询期间按下了 Ctrl-C。 |

`run start`、`run one-shot`、`run resume` 和 `run apply` 提交 Gemini Batch 但未被服务商接收时，会以状态码 1 退出，不过依然会打印 `result` 记录。`run_state` 为 `submission_failed` 表示服务端没有建立 Batch；若为 `submission_unknown`，则服务端可能已经建立了 Batch，再次发送前请先执行[取回 Batch](../commands/run.md#genmaster-run-batch-collect)。

`run batch-collect` 在以下情况以状态码 1 退出：无法查询服务商、结果无法保存到本地，或 Batch 结束时没有任何结果（包括提交阶段就失败的 Batch）。加上 `--wait` 时，除了 `collected` 以外的所有 `wait_result.outcome`（包括等待超时）都会以 1 退出，但同样会打印 `result` 记录。

命令退出状态码为 0 并不能证明所有数据行都处理成功。

## 输出格式 {#output-modes}

默认输出面向人类阅读。编写脚本或自动化流程时，请在子命令前加上 `--output jsonl`。该选项会自动开启 `--no-input`，但不会授予任何发送或删除权限。

```bash
genmaster --output jsonl run status <project> <run>
```

人类可读的终端界面在不同版本间可能调整。终端着色会自动探测当前终端是深色还是浅色背景；如果终端不支持探测（许多 Linux 环境如此），则使用终端基础配色。设置环境变量 `NO_COLOR` 可禁用颜色，通过管道重定向输出时也会自动关闭颜色。

在 JSONL 模式下，JSON 记录和人类界面（包括报错）均输出到 stdout；执行过程中的日志行和使用方法报错输出到 stderr。即使指定了 `--output jsonl`，帮助信息、版本号、Shell 补全以及命令行用法错误依然以纯文本输出。

## 单行 JSON 记录结构 {#the-record}

每行是一个完整的 JSON 对象：

```json
{"protocol":"genmaster/v3","command":"run.export","event":"error","data":{"code":"partial_export_required","message":"Partial export detected (pending=0, failed=1). Re-run with --allow-partial.","details":{"project":"review","run":"summary-production-20261226-143644","pending_jobs":0,"failed_jobs":1,"skipped_jobs":0,"required_jobs":3,"export_ready_jobs":2},"next_steps":["genmaster --workspace /home/ana/study/genmaster run export review summary-production-20261226-143644 --allow-partial"]}}
```

| 字段 | 含义 |
| --- | --- |
| `protocol` | `genmaster/v3`。在同一主版本内只会新增字段，不会删改；变更或移除会升级协议版本号。 |
| `command` | 用点号分隔的命令名，例如 `run.start` 或 `project.create`。 |
| `event` | 记录类型，见下表。 |
| `data` | 记录正文。`project list` 和 `run list` 的 `data` 为数组。 |

## 事件类型 {#events}

| `event` | 含义 |
| --- | --- |
| `plan` | 即将发送的内容摘要，在发送前或生成预览时输出。 |
| `progress` | 执行过程中或等待 Batch 期间产生的进度更新。 |
| `result` | 命令正常结束。 |
| `error` | 命令执行失败。 |

每条命令最终只输出一条 `result` 或 `error`。发送数据的命令会依次打印 `plan`、若干条 `progress`，最后打印结束记录。`--dry-run` 只打印 `plan` 以及一条 `"executed": false` 的 `result`；被你在交互提示中拒绝的命令还会带 `"cancelled": true`。

## 进度记录的 `kind` 取值 {#progress-record-kinds}

| `kind` | 含义 |
| --- | --- |
| `job_started` | 即将发送某一行。 |
| `job_completed` | 某一行已拿到合规回复。 |
| `job_failed` | 某一行处理失败，命令继续处理其余行。 |
| `job_not_dispatched` | 由于执行正在停止，该行未发出。 |
| `retry_wait` | GenMaster 正在等待自动重试的间隔时间。 |
| `failure_limit_reached` | 连续过多行失败，停止启动新行。 |
| `run_stopping` | 已收到停止请求。该记录中的 `completed_jobs` 固定为 0。 |
| `run_cancelled` | 执行已被强制取消。 |

## 进度记录字段 {#fields-in-progress-records}

普通执行中的 `progress` 记录包含以下字段：

| 字段 | 含义 |
| --- | --- |
| `kind` | 发生了什么事件。 |
| `run_name` | 执行名称。 |
| `run_type` | `production`、`one-shot`、`resume` 或 `sample`。 |
| `total_jobs` | 本条命令计划发送的总行数。 |
| `completed_jobs` | 计划发送的行中已完成的行数。 |
| `job_id` | 子任务编号；涉及整次执行时为 `null`。 |
| `job_status` | 该子任务当前状态。 |
| `failure_detail` | 失败原因，或等待重试的原因。 |
| `operational_error` | 服务商失败的已知诊断信息，[见下文](#operational_error)。 |
| `inflight_jobs` | 当前仍在等待回复的请求数。 |
| `run_root` | 执行目录路径。 |
| `log_path` | 执行日志文件路径。 |
| `observed_at` | 该记录生成的时间。 |

`run batch-collect --wait` 输出的 `progress` 记录则包含以下字段：

| 字段 | 含义 |
| --- | --- |
| `manifest` | GenMaster 保存的 Batch 清单及其 `state`。其中省略了发送出去的内容：每条请求的 `request_text` 和 `system_instruction` 为 `null`，`file_parts` 为空，各上传条目的 `source_path` 也为空。 |
| `note` | 对最新一次轮询结果的文字说明。 |
| `operational_error` | 查询失败时的已知诊断信息。 |
| `observed_at` | 执行本次检查的时间。 |

## 预览（`plan`）记录字段 {#fields-in-plan-records}

确认执行前请仔细检查 `plan` 记录。`run start`、`run resume`、`run one-shot` 和 `sample run` 都会打印它；`run apply` 也会按对应原命令的格式打印一份 `plan` 记录。

其中的计数、方案、文件和请求字段描述的都是**本次将要发送的行**。唯一的例外是 `run start` 里的 `row_count`，它统计整张源数据表。如果预览之前已经确认执行过，`applied` 为 `true`，`plan` 会重述当初确认的内容，且不再发送任何请求。

方案相关字段的位置因命令而异：`run start` 和 `sample run` 放在 `data.recipes` 的每一项里；`run one-shot` 直接放在 `data` 下；`run resume` 也放在 `data` 下，按方案名称索引。

| 字段 | 出现在哪类 `plan` | 含义 |
| --- | --- | --- |
| `plan_id` | 预览 | 供 [`run apply --id`](../commands/run.md#genmaster-run-apply) 使用的 Plan ID。 |
| `applied` | 所有 | 为 `true` 表示该预览之前已经执行过。 |
| `recipes` | `run start`、`sample run` | 本次发送涉及的每份方案各占一项。 |
| `recipe_breakdown` | `run start` | 按行指定方案时，各方案对应的本次待发送行数。 |
| `invocation_job_count` | `run start` | 本次发送涵盖的行数（总行数为 `row_count`）。 |
| `target_job_ids` | `run resume` | 本次将发送的子任务编号列表。 |
| `attachment_forecast` | `run start` 与 `sample run`（在 `recipes` 各条目中）、`run one-shot` | 本次发送包含的附件总数及前三个文件名。`run resume` 中字段名为 `attachment_forecasts`，按方案索引。 |
| `credential_configured` | 所有 | 方案所需的 API Key 是否已就绪（或无需 Key）。 |
| `credential_source` | 所有 | Key 来源：`project` 或 `environment`；本机地址无需 Key 时为 `not_needed`；缺失时为 `null`。 |
| `request_fields` | 所有 | 实际发往服务商的请求参数结构。 |
| `schema_warnings` | 所有 | 严格模式下关于 Schema 的提示。 |
| `unsendable_rows` | 所有 | 发送前就会失败的行，含 `row`、`recipe_name` 和 `reason`。执行已保存的预览时，当初预览里列出的行也会保留在此（`reason` 中会带有 `when this was previewed`）。 |
| `missing_keys_outside_send` | `run start`、`run resume` | 仅由其他未选中行使用、但同样缺少 Key 的方案及变量名。这些 Key 补齐前禁止执行。 |
| `shown_requests` | 传入 `--show-row` 时 | 该行在各对应方案下的完整请求，含 `instructions`、`message`、`files`、`schema`、`source_row_data`（本次用到的列）和 `columns_not_sent`（未发送的列名）。保存的预览文件里不存这些内容。 |
| `possibly_billed_count` | `run resume` | 本次将发送的行里有多少行之前可能已经计费（含已结束的 Gemini Batch）。 |
| `failure_reason_counts` | `run resume` | 本次将发送的行按先前失败原因统计的数量。 |
| `replay_counts` | `run resume` | 将被重新发送的各类行计数。 |
| `timeout_seconds` | `run resume` | `--timeout-seconds` 指定的秒数，未指定时为 `null`（沿用方案配置）。 |

## 结果（`result`）记录字段 {#fields-in-result-records}

第 2 列说明该字段出现在哪条命令的 `result` 中；如果不直接位于 `data` 下，也标明了所在子字段。`run one-shot` 的 `result` 把 `run start` 的全部字段放在 `data.run` 下；`run apply` 的 `result` 结构与其所执行的原命令一致。

| 字段 | 所在命令与路径 | 含义 |
| --- | --- | --- |
| `run_name` | 各 `run` 命令；`run status` 和 `run batch-collect` 的 `data.summary`；`one-shot` 的 `data.run`；`sample run` 的 `data.runs` | 执行记录的完整名称。 |
| `label` | `run list` 的每一项；`run status` 的 `data.summary` | 执行标签，无标签时为 `null`。 |
| `selected_row_count` | `run list` 的每一项；`run status` 的 `data.summary` | 属于本次执行的行数。 |
| `liveness` | `run list` 的每一项；`run status` 的 `data.summary` | 当前是否有命令正在发送这次执行：`running`，以及 `pid`、`started_at` 和 `command`。 |
| `approval` | `run list` 的每一项；`run status` 的 `data.summary` | 批准本次执行的预览或命令信息，含 `plan_id`。 |
| `provider_report_summary` | `run list` 的每一项；`run status` 的 `data.summary` | 服务商返回的 token 统计及对应的调用记录数。 |
| `run_state` | `run start`、`resume`、`accept`、`skip`、`export`、`run list` 的每一项；`run status` 与 `run batch-collect` 的 `data.summary`；`run one-shot` 的 `data.run` | `complete`、`incomplete`、`needs_resolution`、`running` 或某种 Batch 状态。 |
| `job_counts` | `run start`、`run resume`、`run export`、`run list` 的每一项；`run status` 与 `run batch-collect` 的 `data.summary`；`run one-shot` 的 `data.run`；`sample run` 的 `data.runs` 各条目；不带 `--job` 的 `run inspect` 的 `data.inspection` | 按状态统计的子任务数，只列出计数大于 0 的状态。 |
| `next_action` | `run start`、`resume`、`accept`、`skip`、`export`、`run list` 的每一项；`run status` 与 `run batch-collect` 的 `data.summary`；`run one-shot` 的 `data.run` | 建议的[下一步操作](statuses.md#next-actions)；无需进一步操作时为 `null`（如已结束的对照实验或全部行被跳过）。 |
| `execution_stop` | `run start`、`resume` 及 `sample run` 的 `data.runs` 各条目 | 命令提前停止发送的原因。 |
| `batch_state` | `run start`、`run list` 的每一项；`run status` 与 `run batch-collect` 的 `data.summary`；`run one-shot` 的 `data.run`；不带 `--job` 的 `run inspect` 的 `data.inspection` | Gemini Batch 的状态。 |
| `batch_uncertain` | `run start` | 是否无法确认 Batch 已成功提交。 |
| `batch` | `run start` | Gemini Batch 详情（状态、名称、最近一次报错等）；普通执行为 `null`。 |
| `request_reused` | `run start`、`run resume`、`sample run` | 该请求之前已执行过，直接复用了既有结果。 |
| `executed` | `run resume`、`--dry-run`、被拒绝的发送命令 | 本次是否实际执行了发送。 |
| `cancelled` | 在提示时回答否 | 你拒绝了确认提示。 |
| `batch_action` | `run resume` | 本次断点续跑对 Batch 执行的动作。 |
| `empty_target_reason` | `run resume` | 没有行可发送的原因。 |
| `operational_error` | `run resume` | 服务商或 Batch 失败的已知诊断信息。 |
| `runs` | `sample run` | 各对照实验的结果列表。 |
| `comparison_path` | `sample run` | 对比工作簿路径。 |
| `workbook_path` | `sample compare` | 对比工作簿路径。 |
| `summary` | `run status`、`run batch-collect` | 执行状态与子任务计数汇总。 |
| `export_status` | `run status`、`run batch-collect` | 导出就绪情况。 |
| `reconciliation` | `run status`、`run batch-collect`、`run inspect` | 查询 Batch 状态的结果。至少有一次查询成功时 `reconciled` 为 `true`（不代表 Batch 已结束）。 |
| `wait_result` | `run batch-collect --wait` | `outcome` 字段表示等待结束的原因。 |
| `possibly_billed` | `run inspect --job` 中 `data.inspection.attempts` 的每一项 | 该条调用记录是否可能已计费。 |
| `retry_safety` | `run inspect --job` 中每条调用记录 | 重发安全性：`retryable`、`requires_approval`、`not_retryable` 或 `unavailable`（注意 [`operational_error`](#operational_error) 中的同名字段取值不同）。 |
| `provider_report` | `run inspect --job` 中每条调用记录 | 服务商返回的调用信息，如实际服务的模型名和 token 用量。 |
| `provider_mismatches` | `run inspect --job` 中每条调用记录 | 服务商返回信息与请求设定不一致之处，例如实际响应的模型不同。 |
| `row_count` | `run inspect --answers` | 本次执行的总行数。 |
| `answered_rows` | `run inspect --answers` | 已有最终结果（含手动采纳）的行数。 |
| `unsent_rows` | `run inspect --answers` | GenMaster 从未开始发送以获取回复的行数（`rows` 列表不包含它们），`unsent_statuses` 按状态统计它们。被拒 Batch 里的行也算在这里，尽管其请求数据[曾上传过](../how-to/batch.md#submission-failed)。 |
| `tallies` | `run inspect --answers` | 取值种类较少的返回字段在整个执行中的分布统计；传入 `--job` 时为空。 |
| `rows` | `run inspect --answers` | 已发送过的行，每项包含 `job_id`、`recipe_name`、`status`、`source_row_data`、`sent`、`answer`、`unusable_answer`、`earlier_answer` 和 `last_error`。 |
| `job_id` | `run inspect --answers` 的每一行、`run accept`、`run skip` | 该行的子任务编号。 |
| `status` | `run inspect --answers` 的每一行 | 该子任务的状态。 |
| `recipe_name` | `run inspect --answers` 的每一行 | 该行使用的方案名称。 |
| `source_row_data` | `run inspect --answers` 的每一行；`run inspect --job` 的 `data.inspection` | 你的原始数据行。使用 `--source-column` 时只包含指定的列。 |
| `sent` | `run inspect --answers` 的每一行 | 该行所用方案发送的文本列内容；附件列显示文件名。使用 `--source-column` 时只包含指定的列。 |
| `answer` | `run inspect --answers` 的每一行 | 最终结果，没有则为 `null`。 |
| `unusable_answer` | `run inspect --answers` 的每一行 | 返回过但未能通过校验的文本。 |
| `earlier_answer` | `run inspect --answers` 的每一行 | 若最近一次调用失败、而当前展示的是更早一次调用的成功结果，则为 `true`。 |
| `last_error` | `run inspect --answers` 的每一行 | 该行最近一次报错信息。 |
| `reason` | `run accept`、`run skip` | 你填写的原因。 |
| `undo_command` | `run skip` | 免费恢复该行先前结果的命令，没有则为 `null`。 |
| `export_path` | `run export` | 写出的导出文件路径。 |
| `partial` | `run export` | 是否存在应有回复但尚无回复的行（已跳过的行不计入）。 |
| `rows_written` | `run export` | 写入导出文件的行数。 |
| `rows_without_response` | `run export` | 导出文件里没有回复的行数。 |
| `without_response_by_status` | `run export` | 这些无回复行按状态的分布。 |
| `rows_by_status` | `run export` | 导出文件里所有行按显示状态的分布。 |
| `status_column` | `run export` | 状态列在导出文件里的原列名（应用 `--display-name` 前）；没有状态列时为 `null`。 |
| `earlier_answer_job_ids` | `run export` | 导出时采用了旧调用记录结果的子任务编号（尽管最近一次调用失败）。 |
| `shortened_cells` | `run export`、`sample run`、`sample compare` | XLSX 中因超出 Excel 单格长度限制而被截断的单元格。 |
| `cleaned_cells` | `run export`、`sample run`、`sample compare` | XLSX 中清理了控制字符的单元格。 |
| `formula_like_cells` | `run export` | CSV 中以类似公式字符开头的单元格（可能被表格软件当作公式执行）；GenMaster 按原文写出。 |
| `table` | `project create`、`run one-shot` 预览 | 读入表格的摘要：`rows`、`columns`、`separator`（`comma`、`semicolon`、`tab` 或 `null`）、`sheet`、`sheet_is_hidden`、包含的 `hidden_rows` 和 `hidden_columns`，以及表头与行数据的整体摘要 `digest`。非表格来源时为 `null`。 |
| `skill_differences` | `workspace` | 与当前版本不一致的已安装 Skill 副本，每项含 `path`、`installed_version`、`version` 和 `check_command`。 |
| `problem` | `project list` 的每一项 | 该项目无法读取的原因。 |

`wait_result.outcome` 的取值为 `collected`、`terminal_failure`、`timeout`、`unresolved`、`permanent_failure` 或 `no_batch`。其中 `unresolved` 表示继续等待也不会有进展，具体看 `note` 和 `batch_state`。

使用过 Gemini Batch 的执行记录，即便后来通过普通方式完成了所有行，其 `run_state` 仍可能保留 `expired` 等 Batch 状态，因此请结合 `job_counts` 和 `next_action` 一起判断。各状态说明见[状态与重试](statuses.md)。

`possibly_billed` 根据执行记录里保存的证据推算，原始事件记录在 [`events.jsonl`](files.md#eventsjsonl) 中。在人类可读屏幕上，[`run inspect --job`](../commands/run.md#genmaster-run-inspect) 会将其显示为 `Possibly billed`。

## 错误（`error`）记录字段 {#fields-in-error-records}

| 字段 | 含义 |
| --- | --- |
| `code` | 固定的错误类型码。 |
| `message` | 文字报错信息，详见[报错与排查](errors.md)。 |
| `details` | 与该错误相关的具体数据，例如行计数。 |
| `next_steps` | 建议执行的后续命令或操作。命令会沿用你传入的 `--workspace`；全大写词（如 `TEXT`）需要你自行替换。 |
| `error_context` | 当 GenMaster 识别出该错误时，包含 `category`、`why` 和 `next_steps`。 |
| `operational_error` | 服务商或 Batch 失败的已知诊断信息。 |

## 错误码 {#error-codes}

| `code` | 触发场景 |
| --- | --- |
| `invalid_request` | 请求不合法，或缺少执行权限。 |
| `missing_key` | 方案缺少所需 API Key。 |
| `needs_terminal` | 在没有终端的情况下执行了交互式引导命令（`run resolve` 在此情况下返回 `invalid_request`）。 |
| `partial_export_required` | 仍有待发送或失败的行，且未传入 `--allow-partial`。 |
| `sheet_required` | `.xlsx` 文件里有多个工作表含数据，且未传入 `--sheet`。`details.sheets` 列出全部工作表名，`details.hidden_sheets` 列出隐藏的工作表。 |
| `active_or_uncertain_batch` | 行正处于未结束或状态不明的 Gemini Batch 中。 |
| `ambiguous_run` | 指定的标签同时匹配了多个执行记录。 |
| `provider_failure` | 调用服务商失败并导致整条命令中止。 |
| `project_not_found` | 找不到指定名称的项目。 |
| `project_already_exists` | 同名项目已存在。 |
| `recipe_not_found` | 找不到指定名称的任务方案。 |
| `recipe_already_exists` | 同名任务方案已存在。 |
| `run_not_found` | 找不到指定名称或标签的执行记录。 |
| `sample_set_not_found` | 找不到指定名称的测试集。 |
| `sample_set_already_exists` | 同名测试集已存在。 |
| `interrupted` | 发送途中第二次按 Ctrl-C 中止了执行，或按 Ctrl-C 打断了 Batch 提交。 |
| `unexpected_error` | GenMaster 未预料到的内部错误。 |

单行处理失败不会产生 `error` 记录，而是输出 `job_failed` 进度记录并在最终 `result` 里计入失败统计。

## operational_error

服务商、Batch 或参数契约相关的失败会在 `error` 记录、`job_failed` 进度记录、`run inspect` 以及 Batch 结果里附带这个对象，用来汇报当前已知情况，本身不代表任何授权。

| 字段 | 含义 |
| --- | --- |
| `kind` | `provider_failure`、`batch_ownership`、`contract_version` 或 `collection_failure`。 |
| `provider_subtype` | `transient`、`retryable_response`、`ambiguous`、`upload`、`permanent`、`response`、`configuration`、`unexpected` 或 `null`。 |
| `dispatch_certainty` | `not_sent`、`unknown`、`response_received` 或 `unavailable`。 |
| `retry_safety` | `resend_safe`、`bounded_retry`、`requires_approval`、`requires_authorization`、`not_retryable` 或 `unavailable`。 |
| `project` | 涉及的项目名称，或 `null`。 |
| `run` | 涉及的执行名称，或 `null`。 |
| `job` | 涉及的子任务编号，或 `null`。 |
| `attempt` | 涉及的调用记录编号，或 `null`。 |
| `job_ids` | 当前始终为空数组。 |
| `required_permission` | 需要放弃 Batch 才能继续时为 `--abandon-batch --yes`，其余情况为 `null`。 |
| `operation` | 发生错误时 GenMaster 正在执行的操作（已知时提供）。 |
| `batch_state` | Batch 当时的状态（已知时提供）。 |
| `provider_error_type` | 服务商返回的错误类型名（可用时提供）。 |
| `provider_status_code` | 服务商返回的 HTTP 状态码（可用时提供）。 |
| `provider_retry_after` | 服务商要求等待的秒数（可用时提供）。 |

`response_received` 只表示收到了服务商的回复，不代表回复完整或是否已计费。`resend_safe` 表示有证据证明没有真正发出生成请求。`bounded_retry` 表示 GenMaster 会按次数上限自动重试的响应，但这些重试仍可能计费。

## 导出文件 {#export-files}

`run export` 会在执行目录的 `exports/` 文件夹下写出 `<run>-export-<date>-<time>.<ext>`（文件名为 UTC 时间）。它从不覆盖既有文件，且文件权限设为仅当前用户可读。导出的行顺序与原始数据一致，依次包含你选定的原始列、模型返回列，最后是 `genmaster_status` 列（不额外生成内部 ID 或错误列）。传入 `--answered-only` 时，只导出有最终结果的行且不带状态列。

`genmaster_status` 列的值对应 `run status` 统计的[子任务状态](statuses.md#job-statuses)；如果是未通过校验但被你手动采纳的回复，该列显示为 `accepted`。若你的原始数据或返回字段里原本就有名为 `genmaster_status` 的列，状态列会自动命名为 `genmaster_status_2`。

未启用 Schema 时，模型返回列名为 `response_text`；启用 Schema 时，每个顶层属性各占一列。一次执行里如果使用了多份方案，导出文件会包含所有方案的返回列（默认方案的列排在前面），每行中其他方案特有的列留空。如何筛选列、哪些行不会带回复以及各格式会舍弃哪些信息，详见[导出结果](../how-to/export.md)。

| | XLSX | CSV | JSONL |
| --- | --- | --- | --- |
| 文件结构 | 单个工作表 `Results` | 首行为表头，逗号分隔 | 每行一个 JSON 对象，键名即导出列名 |
| 文本数据 | 文本单元格 | 文本 | 字符串 |
| 数字 | 数值单元格 | 数字字符 | 数字 |
| 布尔值 | 布尔单元格 | `True`、`False` | `true`、`false` |
| 空值（Null） | 空单元格 | 空 | `null` |
| 数组与对象 | JSON 文本（键已排序） | JSON 文本（键已排序） | JSON（保持接收时的键顺序） |
| 回复中缺少某属性 | 空单元格 | 空 | `""` |
| 整行无回复 | 空单元格 | 空 | `null` |

XLSX 格式会把表头加粗，并为原始列和返回列分别填充不同底色，同时冻结首行、开启筛选并设置自动换行；任何单元格都不会存成 Excel 公式。CSV 使用不带 BOM 的 UTF-8 编码和 CRLF 换行符。JSONL 使用 UTF-8 编码，每行直接是导出的数据对象，外层不包裹 `protocol` 记录，且不允许两个列重名。
