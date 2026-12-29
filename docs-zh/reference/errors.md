# 报错与排查

按你遇到报错的阶段查找对应信息、原因和解决方法，也可以在页面内搜索报错中的几个关键词。`<name>`、`<project>`、`<run>` 等占位符代表你自己的命名；本身已经把原因说清楚的报错这里不再重复列出。

> [!IMPORTANT]
> 当发送数据的命令发生原因不明的失败时，不要立刻再执行一次。先执行 `genmaster run list <project>` 查看实际发送了多少；如果想确认已保存的预览到底有没有执行过，执行不带 `--yes` 的 `genmaster run apply --id <plan-id>`。如果它提问 `Apply this saved plan and send its data?`，回答 no，说明这份预览从未提交过。

命令执行失败时退出状态码为 1，发送 Gemini Batch 但未被接收时同样返回 1；选项写错或缺少参数时退出状态码为 2。单行处理失败不会导致执行命令本身报错退出，命令仍返回 0，具体错误原因可用 [`run inspect`](../commands/run.md#genmaster-run-inspect) 查看。

## 安装、初始化与项目 {#installing-setting-up-and-projects}

| 报错信息 | 原因 | 解决方法 |
| --- | --- | --- |
| `No such option: --workspace` | 全局选项写在了子命令后面。 | 把全局选项紧跟在 `genmaster` 后面。 |
| `Permission required. Re-run with --yes.` | 命令无法在当前环境向你提问，必须显式传入授权选项。 | 先确认它会做什么，再补上 `--yes`。 |
| `Permission required. Re-run with --force.` | 命令无法在当前环境向你提问，必须显式传入强制选项。 | 先确认它会做什么，再补上 `--force`。 |
| `This guided command requires input.` | 对交互式引导命令使用了 `--no-input` 或 `--output jsonl`。 | 去掉这两个选项，在终端里交互执行。 |
| `This prompt needs an interactive terminal.` | 当前输入不是交互式终端。 | 改在终端里运行，或改用命令行选项传参。 |
| `Storing a key needs the user's own terminal` | 录入 API Key 的提示无法在当前环境运行。 | 自己在终端里执行命令打印出的指令，或设置环境变量。见[接入模型](../how-to/provider.md)。 |
| `Project '<name>' does not exist in workspace <path>.` | 项目名称写错，或当前指向了别的工作区。 | 先执行 `genmaster workspace` 确认工作区，再执行 `genmaster project list`。 |
| `has duplicate headers` | 表格里有两列使用了相同的列名。 | 重命名其中一列。 |
| `Failed to read CSV file <path>: invalid UTF-8 encoding.` | CSV 文件不是 UTF-8 编码。 | 重新保存为 UTF-8 编码。 |
| `a quotation mark opens in row <n> and is never closed` | 第 `<n>` 行开头的双引号没有闭合，导致后面的行都被合并进同一个单元格。 | 补全闭合引号；如果引号本身是文本内容，写成两个双引号 `""`。 |
| `has text after a closing quotation mark` | 单元格只有部分内容加了引号。 | 用双引号包裹整个单元格，内部双引号写成 `""`。 |
| `GenMaster cannot read <name>.` | 文件扩展名不是 `.xlsx`、`.csv` 或 `.tsv`。 | 另存为 `.xlsx` 或 CSV。 |
| `There is no file or folder at <path>.` | 路径写错，或文件在别的目录。 | 检查路径是否正确。 |
| `has data in several sheets` | 工作簿里多个工作表都有数据，GenMaster 不会替你挑选。 | 加上 `--sheet` 指定其中一个工作表名称。 |
| `has no data in a sheet named '<name>'` | 工作表名称写错，或该表为空。 | 从报错列出的工作表名称中选一个正确的。 |
| `has values in column X but no heading for it` | 该工作表第 1 行对应列没有表头。 | 给这一列补上表头，或清空该列内容。 |
| `has nothing in row 1` | 表格数据没有从第 1 行开始。 | 把表头移到第 1 行。 |
| `has a formula in cell X and no saved result for it` | 生成该文件的软件没有缓存公式的计算结果。 | 用表格软件打开并重新保存一次文件。 |
| `is formatted as a date, and its number is not one Excel can show as a date` | 单元格设成了日期格式，但数值过大或小于零。 | 修正该单元格的数值或格式。 |
| `could not open <name> as an Excel file` | 文件加了密码、已损坏，或实际是其他格式误用了 `.xlsx` 后缀。 | 取消密码保护，或重新保存为 `.xlsx`。 |
| `Source CSV <path> row <n> is missing a value` | 该行单元格数量少于表头列数。 | 补齐这一行的列。 |
| `has extra values` | 该行单元格数量多于表头列数（报错以 `Source CSV` 开头）。 | 修正这一行的列数。 |
| `Source CSV <path> has no rows yet.` | 创建项目时没有包含任何数据行。 | 往项目下的 `inputs/source.csv` 添加数据行。 |
| `is not valid YAML at line <n>` | 手动编辑破坏了报错所指文件的 YAML 语法。 | 修正第 `<n>` 行。 |
| `has a setting GenMaster cannot use` | 手动编辑写入了不支持的配置值。 | 修正报错指出的配置项。 |
| `Unexpected error: [Errno 20] Not a directory` | `--workspace` 指向了一个文件而非目录。 | 传入目录路径。 |
| `Installing would replace a skill that differs from this version` | 已安装的 Skill 版本不同或被改动过。 | 添加 `--force` 前先阅读 [`genmaster skill`](../commands/workspace.md#genmaster-skill)。 |
| `Could not install the skill at` | GenMaster 对目标目录没有写入权限。 | 改用有写入权限的目录，或让 Agent 用 `genmaster skill --print` 读取 Skill。 |
| `A folder named <name> is already here, and this disk does not tell that name from` | 多数 Mac 文件系统不区分大小写，`GenMaster` 与 `genmaster` 会撞名。 | 用 `--workspace <path>` 指定另一个位置。 |
| `Too many levels of symbolic links`（Agent 打开 Skill 时） | GenMaster 0.2.0 安装时两个 skills 目录互为软链接。 | 重新执行一次 `genmaster skill --yes`。 |

## 任务方案 {#recipes}

| 报错信息 | 原因 | 解决方法 |
| --- | --- | --- |
| `Columns to send are missing from the source CSV` | 指定的列名在源 CSV 中不存在。 | 从报错列出的列名中选用正确名称。 |
| `'utf-8' codec can't decode` | 某个提示词文件不是 UTF-8 编码（报错未写明具体文件名）。 | 将提示词文件保存为 UTF-8 编码。 |
| `validation error for RecipeGenerationConfig` | 某个数值超出范围或必填项为空。 | 修正该行下方列出的配置项。 |
| `Unknown generation key(s)` | 手动编辑在 `generation` 下加入了不认识的键。 | 修正 `recipe.yaml`。 |
| `Unknown section(s)` | 手动编辑加入了不认识的分组。 | 修正 `recipe.yaml`。 |
| `moved to generation.extra_body` | 某个写在 `generation` 下的参数应当放在 `extra_body` 下。 | 把它移到 `generation.extra_body`。 |
| `api_format 'openai' was renamed to 'openai-responses'.` | 方案里用了旧的格式名称。 | 在 `recipe.yaml` 中改为 `openai-responses`，或按接口需求改为 `openai-chat`。 |
| `is refused for api_format` | 所选 API 格式不支持该配置项。 | 清空该配置项，或更换 API 格式。 |
| `Changing API format requires an explicit choice` | 原有的环境变量或接口地址可能属于旧格式。 | 切换格式时一并传入 `--api-key-env`，以及 `--base-url` 或 `--clear-base-url`。 |
| `generation.api_key_env is required` | 方案未指定 API Key 变量名，且接口地址不在本机。 | 加上 `--api-key-env <name>`。 |
| `Custom base_url must be an absolute HTTPS URL` | 非本机地址只允许使用 HTTPS，不能用明文 HTTP。 | 改用 HTTPS 地址。 |
| `must use HTTPS` | 非本机地址只允许使用 HTTPS。 | 改用 HTTPS 地址。 |
| `extra_body keys colliding with parameters` | 附加参数与 GenMaster 自己控制的参数重名。 | 删掉冲突的键。 |

切换 API 格式时，即使沿用同一个 API Key 环境变量名也必须显式传入：

```bash
genmaster recipe update <project> <recipe> --api-format <format> --model <model> \
  --api-key-env <env-var>
```

关于服务商配置项与附加参数，见[接入模型](../how-to/provider.md)和[配置项说明](settings.md)；Schema 相关报错见[获取结构化输出](../how-to/structured-answers.md)。

## 预览与确认执行 {#preview-and-apply}

出现以下报错时，没有任何数据被发出。

| 报错信息 | 原因 | 解决方法 |
| --- | --- | --- |
| `No recipes exist yet.` | 项目里还没有创建方案。 | 用 `genmaster recipe create` 或 `genmaster recipe configure` 创建一份。 |
| `Recipe '<name>' does not exist.` | 方案名称写错。 | 执行 `genmaster recipe list <project>` 查看现有方案。 |
| `Cannot start a run: <env-var> is not set` | 找不到该方案所需的 API Key。 | 在环境里设置该变量，或执行 `genmaster project configure <project> --section api-key`。 |
| `Cannot resume jobs: <env-var> is not set` | 找不到该方案所需的 API Key。 | 在环境里设置该变量，或执行 `genmaster project configure <project> --section api-key`。 |
| `Multiple sample sets exist; choose one explicitly.` | 项目有多个测试集且未设默认值。 | 加上 `--sample-set <name>`。 |
| `Sample set '<name>' no longer matches the project's data` | 创建测试集后项目数据被改过。 | 重新创建一个测试集。 |
| `Batch runs do not support --limit` | Gemini Batch 会发送全部行，不支持截取前 N 行。 | 去掉 `--limit`，或不使用 `--batch`。 |
| `Batch runs require the gemini API format` | 报错指出的方案不是 `gemini` 格式。 | 不使用 `--batch`。 |
| `Batch runs cannot carry media_resolution` | 该方案设置了 `media_resolution`，而 Gemini Batch 不支持它。 | 清空该设置，或不使用 `--batch`。 |
| `A batch runs one recipe` | 按行指定方案的列选择了多份不同方案。 | 不使用 `--batch`。 |
| `Batch runs cannot carry generation.extra_body` | Gemini Batch 不支持透传附加参数。 | 清空 `extra_body`，或不使用 `--batch`。 |
| `extra settings per row` | Gemini Batch 不支持按行指定附加参数。 | 移除该列设置，或不使用 `--batch`。 |
| `Saved plan '<plan-id>' is missing` | Plan ID 写错，或当前不在保存该预览的工作区。 | 重新生成预览，或传入正确的 `--workspace`。 |
| `Invalid plan ID` | Plan ID 不是由 0-9 和 a-f 组成的 16 位字符。 | 复制预览输出中 `--id` 后面的完整编号。 |
| `Previewed intent changed; preview again with --dry-run before spending.` | 生成预览后，数据、提示词、配置或执行状态发生了变化。 | 重新执行 `--dry-run` 生成并核对新预览。 |
| `intent changed` | 生成预览后，数据、提示词、配置或执行状态发生了变化。 | 重新执行 `--dry-run` 生成并核对新预览。 |
| `changed after planning` | 生成预览后，数据、提示词、配置或执行状态发生了变化。 | 重新执行 `--dry-run` 生成并核对新预览。 |
| `does not say which rows would not be sent` | 保存的预览文件已损坏。 | 重新执行 `--dry-run` 生成新预览。 |
| `changed while this was being applied` | 正在确认执行时，另一个进程或人同时修改了数据或方案。此时什么都没发出去。 | 重新执行 `--dry-run` 生成新预览。 |
| `changed while this preview was being made` | 正在生成预览时，另一个进程或人同时修改了数据或方案。 | 重新预览。 |
| `Saved preview uses`（旧格式名、结构或参数） | 该预览由较早版本生成，已不兼容。 | 重新预览。 |
| `Applied plan has missing run artifacts` | 这份预览已经确认执行过，但对应的执行目录后来丢失了。 | 再次发送前，先查明那次执行目录为何不见。 |
| `Plan '<plan-id>' never sent anything.` | GenMaster 0.2.0 在同一秒内启动了两次执行，只保留了其中一次。 | 重新预览。 |

## 发送数据期间 {#while-rows-are-being-sent}

这些报错记在具体的子任务上。后续处理办法见[处理失败行](../how-to/failures.md)，重试规则与计费判定见[状态与重试](statuses.md)。

| 报错信息 | 原因 | 解决方法 |
| --- | --- | --- |
| `Provider request failed during chat completion` | 服务商返回错误，具体内容见 `Provider message:` 之后。 | 根据该信息以及 `run inspect --job` 给出的建议处理。404 通常是模型名或接口地址有误。 |
| `Provider request failed during response creation` | 服务商返回错误，具体内容见 `Provider message:` 之后。 | 根据该信息以及 `run inspect --job` 给出的建议处理。404 通常是模型名或接口地址有误。 |
| `Error code: 401` | 使用 `gemini` 格式时服务商拒绝了请求，同行后半部分是服务商原文。 | 通常是 API Key 有误。 |
| `Error code: 403` | 使用 `gemini` 格式时服务商拒绝了请求。 | 通常是 API Key 或权限问题。 |
| `Error code: 404` | 使用 `gemini` 格式时服务商拒绝了请求。 | 通常是模型名称或接口地址有误。 |
| `Request timed out.` | 未在限定时间内收到回复，仍可能已计费。 | 检查接口地址；先预览断点续跑查看可能已计费计数。需要[延长等待时间](../how-to/failures.md#give-slow-rows-more-time)时可加 `--timeout-seconds`。 |
| `tried to pass this request on to` | 服务端尝试重定向或跳转到另一个上传地址，GenMaster 已拦截，未向跳转地址发送数据。 | 在方案里直接填写服务端实际响应的地址，然后[发起新执行](../how-to/provider.md#get-the-address-right)。 |
| `Connection error.` | 网络连接失败，未拿到可用回复。 | 检查接口地址；先预览断点续跑查看计费计数。 |
| `Connection refused` | 连接被拒绝，未拿到可用回复。 | 检查接口地址或本机服务是否已启动；先预览断点续跑查看计费计数。 |
| `timed out` | 未在限定时间内收到回复，仍可能已计费。 | 检查接口地址；先预览断点续跑查看计费计数。需要[延长等待时间](../how-to/failures.md#give-slow-rows-more-time)时可加 `--timeout-seconds`。 |
| `Attempt has dispatch evidence but no terminal report` | 请求发出后进程被强行终止，可能已计费。 | 预览断点续跑。详见[遇到崩溃或断电怎么办](../how-to/run.md#after-a-crash-or-a-power-cut)。 |
| `Stopped before an automatic retry.` | 你在自动重试等待期间停止了执行。 | 准备好后执行断点续跑。 |
| `Provider returned an unsupported result mode` | 模型返回的不是文本回复，例如返回了工具调用。 | 检查模型与附加参数配置。 |
| `no usable text` | 返回结果里没有可用文本。 | 检查模型与附加参数配置。 |
| `Attached source file is missing` | 该行单元格指向的附件文件在硬盘上不存在。 | 把文件放回原位后执行断点续跑。 |
| `The approved preview said that this row would not be sent` | 原本阻止该行发送的原因已消除（例如缺失的附件已放回），但你确认的那份预览排除了该行，因此本次未发送它。 | 重新预览一次断点续跑来发送它。 |
| `This row has nothing to send` | 方案只配置了附件列、没有文本列，而这一行的附件单元格为空。 | 跳过该行，或在新建项目里补齐该行文件。 |
| `Attachment path must be absolute` | 单元格里写了相对路径。 | 已有执行记录的数据行不可更改；请在新项目里修正 CSV，或跳过这一行。 |
| `named in this row does not exist in the project` | 按行指定方案的列填了不存在的方案名。 | 修正 CSV 后发起新执行，或跳过这一行。 |
| `Extra settings column '<name>' must hold a JSON object` | 该行附加参数单元格不是合法 JSON 对象，未发送请求。 | 修正 CSV 后发起新执行，或跳过这一行。 |
| `Structured output is not valid JSON.` | 收到了回复，但不是合法 JSON，此次调用已计费。 | 断点续跑、跳过该行，或调整方案后发起新执行。 |
| `failed schema validation` | 收到了回复，但不符合 Schema 要求，此次调用已计费。 | 断点续跑、跳过该行，或调整方案后发起新执行。 |
| `Kill switch fired  yes` | 连续 10 行失败，系统已停止启动新行。 | 继续发送前，先用 `run inspect --job` 查看最新报错。 |
| `Execution stopped after repeated failures` | 连续 10 行失败，系统已停止启动新行。 | 继续发送前，先用 `run inspect --job` 查看最新报错。 |

对于被服务商拒绝的请求，`run inspect --job` 会附带排查提示：遇到 401 或 403 时会提示 `Provider refused the key`；如果显示 `Provider rejected the request`，说明除了服务商返回的原始信息外，GenMaster 没有更多补充说明。

## 执行、停止与人工处理 {#running-stopping-and-deciding}

| 报错信息 | 原因 | 解决方法 |
| --- | --- | --- |
| `Local mutation lock is already in use` | 另一条命令正在操作这次执行记录。 | 等待它完成，或执行 `genmaster run stop <project> <run>`。切勿手动删除锁文件。 |
| `The run lock is held by` | 另一条命令正在操作这次执行记录。 | 等待它完成，或执行 `genmaster run stop <project> <run>`。切勿手动删除锁文件。 |
| `did not acknowledge the stop request` | 正在运行的进程没有在规定时间内响应停止信号。 | 到运行它的终端里按 Ctrl-C。 |
| `Run '<name>' does not exist in project` | 执行名称或标签写错。 | 执行 `genmaster run list <project>` 查看。 |
| `No production runs exist yet.` | 项目还没有正式执行记录（对照实验不计入）。 | 用 `genmaster run start <project> --dry-run` 预览一次。 |
| `Run label '<name>' matches multiple production runs` | 命令要求明确指向某一次执行记录。 | 改用完整的执行名称。 |
| `Multiple production runs exist` | 命令要求明确指向某一次执行记录。 | 改用完整的执行名称。 |
| `was never sent, so it has no response to show` | `run inspect --answers --job` 指定了尚未发送的行。 | 改为指定已发送的行；用 `run status` 查看其余行计数。 |
| `This run's data has no column named` | `run inspect` 的 `--source-column` 传了本次执行里没有的列名。 | 从报错列出的列名中选用。 |
| `is a sample run. Only run status and run inspect read sample runs` | 对照实验不能断点续跑、导出或修改。 | 用 `run inspect --answers` 查看结果，或查看[对比工作簿](../how-to/compare.md#read-the-workbook)。想重新发送请发起新的对照实验。 |
| `Run resolution requires an interactive human terminal.` | `run resolve` 需要交互式问答。 | 改用 `run inspect`、`run resume`、`run accept` 和 `run skip`。 |
| `Cannot select a request-failed attempt.` | 该次调用没有拿到可用回复，不能采纳。 | 断点续跑重新提交，或跳过该行。 |
| `Cannot select a cancelled attempt` | 已取消的调用不能采纳。 | 断点续跑重新提交，或跳过该行。 |
| `Cannot select a failed-validation attempt without an export payload.` | 无法解析出可导出内容的结构化输出失败记录不能采纳。 | 断点续跑、跳过，或修改方案。 |
| `Selecting a failed-validation attempt requires an override reason.` | 未填写采纳理由。 | 加上 `--reason`。 |
| `was frozen under parameter contract` | 这次执行由旧版本按不同的请求参数规则锁定快照，当前版本不再继续用它发送请求。 | 用方案发起一次新执行；旧执行仍可查看和导出。 |

## 导出、对比与 Batch {#exporting-comparing-and-batch}

| 报错信息 | 原因 | 解决方法 |
| --- | --- | --- |
| `Partial export detected` | 仍有待发送或失败的行。 | 先完成这些行，或按提示改用 `--allow-partial` 导出。 |
| `name both a source column and a generated column` | 模型返回的字段名与你的原始列名重名。 | 用 `--source-column` 或 `--generated-column` 排除其中之一；`--display-name` 不能解决此冲突。详见[导出结果](../how-to/export.md)。 |
| `Unknown source columns` | 命令行参数或之前保存的导出配置里包含了这次执行没有的原始列。 | 用 `--source-column` 重新传入正确列名。详见[保存导出列选择](../how-to/export.md#save-your-choice)。 |
| `Unknown generated columns` | 命令行参数或之前保存的导出配置里包含了这次执行没有的返回列。 | 用 `--generated-column` 重新传入正确列名。详见[保存导出列选择](../how-to/export.md#save-your-choice)。 |
| `Unknown column_order entries` | `--column-order` 里包含了这次导出中不存在的列名。 | 修正列名，或用 `--source-column` / `--generated-column` 把该列加回来。 |
| `JSONL export requires distinct output names` | 导出时有两个字段会映射到同一个 JSON 键名。 | 用 `--display-name` 区分列名。 |
| `Compare requires at least two sample runs.` | 传入的 `--run` 少于两个。 | 指定同一测试集下的至少两次对照实验。 |
| `must use the same` | 指定的几次对照实验来自不同的测试集或不同的源数据。 | 指定同一测试集下的对照实验。 |
| `has an active or uncertain batch` | Google 端可能还持有这批行。 | 执行 `genmaster run batch-collect <project> <run>`。 |
| `--abandon-batch requires a batch that failed to collect` | 当前 Batch 状态不允许放弃。 | 先执行取回操作，详见[使用 Gemini Batch](../how-to/batch.md)。 |

## 执行记录损坏 {#a-damaged-run}

| 报错信息 | 原因 | 解决方法 |
| --- | --- | --- |
| `Run assets changed after freeze.` | `frozen/` 目录下的锁定快照文件被手动修改过。 | 从备份恢复原文件，否则只能发起新执行。恢复前 `run batch-collect` 也会拒绝执行，Batch 仍留在 Google 端。 |
| `Malformed record in` | 记录文件在最后一行之前的内容损坏。 | 先备份整个执行目录；目前没有自动修复命令。 |
| `Invalid event sequence` | 记录文件在最后一行之前的内容损坏。 | 先备份整个执行目录；目前没有自动修复命令。 |
| `Missing published run.json` | 执行目录不完整。 | 保留现场；重新开始前先核对已发送内容。 |
| `Unconverted directory run` | 该执行记录由预发布版本写入。 | 当前版本无法读取。 |
