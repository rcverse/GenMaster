# CLI 参考

参考手册按查询对象分页组织。本页保留了旧版链接和提示信息指向的地址，并说明各项内容所在的页面。

## 命令总览 {#command-map}

全部命令及其选项、默认值与作用说明：

| 命令 | 页面 |
| --- | --- |
| `setup`、`workspace`、`skill` 与全局选项 | [`genmaster setup`、`workspace` 与 `skill`](commands/workspace.md) |
| `project create`、`list`、`show`、`update`、`configure`、`reset`、`remove` | [`genmaster project`](commands/project.md) |
| `recipe create`、`list`、`show`、`update`、`duplicate`、`configure` | [`genmaster recipe`](commands/recipe.md) |
| `sample-set create`、`list`、`show` 与 `sample run`、`compare` | [`genmaster sample`](commands/sample.md) |
| `run start`、`one-shot`、`apply`、`list`、`status`、`inspect`、`resume`、`stop`、`label`、`accept`、`skip`、`resolve`、`export`、`batch-collect` | [`genmaster run`](commands/run.md) |

[全部命令](reference/commands.md)将所有命令汇总在同一张表里。在终端执行 `genmaster COMMAND --help` 也会打印相同的选项说明。

### 为什么参数命名不同 {#why-the-names-differ}

`run start --recipe` 用于选择已经存在的任务方案；`run one-shot --recipe-name` 则用于指定它即将新建的方案名称。详见 [`run one-shot`](commands/run.md#genmaster-run-one-shot)。

## 原子命令与引导命令 {#atomic-and-guided-commands}

`setup`、`project configure`、`recipe configure` 和 `run resolve` 会通过问答交互，需要终端环境；其余所有命令都通过选项接收参数，因此适合在脚本或由 Agent 调用。详见[在脚本中调用](how-to/scripts.md)。

### 保存预览与确认执行 {#saved-previews-and-plan-application}

`--dry-run` 会保存一份预览，`run apply --id <plan-id>` 会按这份预览执行一次。详见[先小批测试](how-to/try.md)、[`run apply`](commands/run.md#genmaster-run-apply) 和[文件与执行记录](reference/files.md)。

### 操作执行记录 {#operating-runs}

查看进度、停止和断点续跑见[完成其余数据](how-to/run.md)，添加标签见[先小批测试](how-to/try.md)，导出结果见[导出结果](how-to/export.md)。

### API Key {#api-keys}

任务方案通过 `--api-key-env` 指定存放密钥的环境变量名。GenMaster 会先读取项目目录里的 `.env` 文件，找不到时再读取当前进程的环境变量。常用变量名包括 `GEMINI_API_KEY` 和 `OPENAI_API_KEY`。详见[接入模型](how-to/provider.md)。

### 对照实验 {#sample-runs}

见[对比方案](how-to/compare.md)与 [`genmaster sample`](commands/sample.md)。

## Agent Skill {#agent-skill}

`genmaster skill --print` 会打印给 Coding Agent 使用的操作规程，`genmaster skill` 则将其安装到本地。详见 [`genmaster skill`](commands/workspace.md#genmaster-skill) 与[配合 Coding Agent 使用](how-to/agent.md)。

## 执行证据与本地记录 {#run-evidence}

执行过程中写入硬盘的所有文件详见[文件与执行记录](reference/files.md)。

## 生成参数契约 {#generation-parameter-contract}

每种 API 格式支持哪些参数、各参数会映射为请求里的哪个字段，以及如何通过 `generation.extra_body` 传递附加参数，见[接入模型](how-to/provider.md)与[配置项说明](reference/settings.md)。

### 提示词编写 {#prompt-authoring}

见[编写任务方案](how-to/recipe.md)。

### 提示词渲染 {#prompt-rendering}

见[模型实际收到的内容](how-to/recipe.md#what-the-model-receives)。

### Schema 传递模式 {#schema-delivery-modes}

见[获取结构化输出](how-to/structured-answers.md)。

### 按行指定任务方案 {#per-row-recipes}

见[为每一行选择方案](how-to/per-row.md#choose-the-recipe-for-each-row)。

### 按行覆盖附加参数 {#per-row-extra-settings}

见[为单行修改服务商参数](how-to/per-row.md#change-provider-settings-for-one-row)。

## 子任务状态与调度归属 {#job-status-and-dispatch-ownership}

各类子任务状态、哪些错误会自动重试以及哪些情况计为可能已计费，见[状态与重试](reference/statuses.md)。

## 断点续跑范围选择与创建身份 {#resume-selection-and-creation-identity}

断点续跑各选项会选中哪些行，见[状态与重试](reference/statuses.md)；如何决定怎样处理这些行，见[处理失败的行](how-to/failures.md)。

## Batch 推进与等待 {#batch-advancement-and-waiting}

见[使用 Gemini Batch](how-to/batch.md)。

## 输出格式 {#output-formats}

JSON Lines 记录、错误码及导出文件的列布局，见[输出与退出状态](reference/output.md)。

## 退出状态 {#exit-status}

`0` 表示命令完成了指定任务（即使其中部分行失败）；`1` 表示命令执行失败；`2` 表示命令语法或参数有误。详见[输出与退出状态](reference/output.md#exit-statuses)。
