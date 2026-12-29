# 全部命令

这里按任务推进的顺序列出每一条命令，并链接到各自的完整说明页，查看参数、选项和用法示例。如果想按选项名称反查支持它的命令，请看[全部选项](options.md)。

所有会向外发送数据的命令在执行前都会先征得你确认；在提问出现前提前按下的按键不会自动充当确认。加上 `--dry-run` 只会生成并保存预览，不会发送任何请求。

<!-- commands -->

## 初始化 GenMaster

`genmaster setup` 通过交互式引导完成第 1 到第 3 步，并预览第 4 步。

| 命令 | 用途 | 发送数据 / 可能计费 | 修改文件 | 适合脚本 |
| --- | --- | --- | --- | --- |
| [`genmaster setup`](../commands/workspace.md#genmaster-setup) | 通过交互式引导创建项目、首份任务方案，并预览前 5 行。 | 否 | 是 | 否 |
| [`genmaster workspace`](../commands/workspace.md#genmaster-workspace) | 显示在当前目录下执行命令时会使用的工作区。 | 否 | 否 | 是 |
| [`genmaster skill`](../commands/workspace.md#genmaster-skill) | 安装、打印或移除给 Coding Agent 使用的操作规程（Skill）。 | 否 | 是 | 是 |

## 1. 准备数据

项目里保存着导入的数据副本。详见[准备数据](../how-to/data.md)。

| 命令 | 用途 | 发送数据 / 可能计费 | 修改文件 | 适合脚本 |
| --- | --- | --- | --- | --- |
| [`genmaster project create`](../commands/project.md#genmaster-project-create) | 创建项目，并保存一份独立的数据副本。 | 否 | 是 | 是 |
| [`genmaster project list`](../commands/project.md#genmaster-project-list) | 列出当前工作区中的所有项目。 | 否 | 否 | 是 |
| [`genmaster project show`](../commands/project.md#genmaster-project-show) | 显示项目的配置、任务方案与测试集。 | 否 | 否 | 是 |
| [`genmaster project update`](../commands/project.md#genmaster-project-update) | 修改项目的默认设置、导出设置或日志配置。 | 否 | 是 | 是 |
| [`genmaster project reset`](../commands/project.md#genmaster-project-reset) | 经你确认后，删除项目下的执行记录与对比记录。 | 否 | 是 | 是 |
| [`genmaster project remove`](../commands/project.md#genmaster-project-remove) | 经你确认后，删除整个项目。 | 否 | 是 | 是 |

## 2. 配置任务方案

任务方案保存了提示词、要发送的列、模型和参数。详见[配置任务方案](../how-to/recipe.md)。

| 命令 | 用途 | 发送数据 / 可能计费 | 修改文件 | 适合脚本 |
| --- | --- | --- | --- | --- |
| [`genmaster recipe create`](../commands/recipe.md#genmaster-recipe-create) | 保存一份新任务方案，包括提示词、要发送的列、模型和参数。 | 否 | 是 | 是 |
| [`genmaster recipe list`](../commands/recipe.md#genmaster-recipe-list) | 列出项目下的所有任务方案。 | 否 | 否 | 是 |
| [`genmaster recipe show`](../commands/recipe.md#genmaster-recipe-show) | 显示某份任务方案的配置与关联文件名。 | 否 | 否 | 是 |
| [`genmaster recipe update`](../commands/recipe.md#genmaster-recipe-update) | 修改已保存任务方案的参数或关联文件。 | 否 | 是 | 是 |
| [`genmaster recipe duplicate`](../commands/recipe.md#genmaster-recipe-duplicate) | 以新名称复制一份任务方案。 | 否 | 是 | 是 |
| [`genmaster recipe configure`](../commands/recipe.md#genmaster-recipe-configure) | 通过交互式提问创建或修改一份任务方案。 | 否 | 是 | 否 |

## 3. 接入模型

方案里写明了所选模型，此命令用来安全保存对应的 API Key。详见[接入模型](../how-to/provider.md)。

| 命令 | 用途 | 发送数据 / 可能计费 | 修改文件 | 适合脚本 |
| --- | --- | --- | --- | --- |
| [`genmaster project configure`](../commands/project.md#genmaster-project-configure) | 通过交互式提问修改一组项目配置。 | 否 | 是 | 否 |

## 4. 先小批测试

先生成预览、确认后再发送，并检查返回结果。详见[先小批测试](../how-to/try.md)。

| 命令 | 用途 | 发送数据 / 可能计费 | 修改文件 | 适合脚本 |
| --- | --- | --- | --- | --- |
| [`genmaster run start`](../commands/run.md#genmaster-run-start) | 发起一次新执行：用指定方案处理部分或全部数据行。 | 是 | 是 | 是 |
| [`genmaster run apply`](../commands/run.md#genmaster-run-apply) | 按已保存的预览原样确认执行。 | 是 | 是 | 是 |
| [`genmaster run inspect`](../commands/run.md#genmaster-run-inspect) | 查看某次执行记录的返回结果，或查看单行数据的所有调用记录。 | 否 | 否 | 是 |
| [`genmaster run label`](../commands/run.md#genmaster-run-label) | 给一次执行记录起个短标签，方便其他命令引用。 | 否 | 是 | 是 |
| [`genmaster run status`](../commands/run.md#genmaster-run-status) | 显示某次执行记录的状态，以及各状态下的子任务计数。 | 否 | 否 | 是 |
| [`genmaster run list`](../commands/run.md#genmaster-run-list) | 列出项目里的执行记录，显示当前状态与下一步建议。 | 否 | 否 | 是 |
| [`genmaster run one-shot`](../commands/run.md#genmaster-run-one-shot) | 一条命令从单个表格建好项目、任务方案并发起执行。 | 是 | 是 | 是 |

## 5. 完成其余数据

断点续跑剩余行、安全停止执行，以及处理失败的子任务。详见[完成其余数据](../how-to/run.md)与[处理失败行](../how-to/failures.md)。

| 命令 | 用途 | 发送数据 / 可能计费 | 修改文件 | 适合脚本 |
| --- | --- | --- | --- | --- |
| [`genmaster run resume`](../commands/run.md#genmaster-run-resume) | 在已有执行记录上断点续跑：提交待发送行、失败行或两者兼有。 | 是 | 是 | 是 |
| [`genmaster run stop`](../commands/run.md#genmaster-run-stop) | 停止另一个终端正在发送的执行，同时保留已收到的返回结果。 | 否 | 是 | 是 |
| [`genmaster run resolve`](../commands/run.md#genmaster-run-resolve) | 通过交互式提问，逐个处理待发送和失败的子任务。 | 仅在你选择重新提交某行并确认后发送 | 是 | 否 |
| [`genmaster run accept`](../commands/run.md#genmaster-run-accept) | 指定采纳某条调用记录作为该行的最终结果。 | 否 | 是 | 是 |
| [`genmaster run skip`](../commands/run.md#genmaster-run-skip) | 跳过某一行不再处理；导出时仍会保留该行，但不附带返回结果。 | 否 | 是 | 是 |
| [`genmaster run batch-collect`](../commands/run.md#genmaster-run-batch-collect) | 获取 Gemini Batch 的批量结果并保存到本地。 | 不发送数据行 | 是 | 是 |

## 6. 导出结果

把模型回复排在原始数据旁边。详见[导出结果](../how-to/export.md)。

| 命令 | 用途 | 发送数据 / 可能计费 | 修改文件 | 适合脚本 |
| --- | --- | --- | --- | --- |
| [`genmaster run export`](../commands/run.md#genmaster-run-export) | 把返回结果排在原始列旁边，导出为 Excel 工作簿、CSV 或 JSONL。 | 否 | 是 | 是 |

## 在测试集上对比方案

可选步骤，通常放在第 4 步和第 5 步之间。详见[对比方案](../how-to/compare.md)。

| 命令 | 用途 | 发送数据 / 可能计费 | 修改文件 | 适合脚本 |
| --- | --- | --- | --- | --- |
| [`genmaster sample-set create`](../commands/sample.md#genmaster-sample-set-create) | 挑选一组固定数据行保存为测试集，用于测试不同方案。 | 否 | 是 | 是 |
| [`genmaster sample-set list`](../commands/sample.md#genmaster-sample-set-list) | 列出项目下的所有测试集。 | 否 | 否 | 是 |
| [`genmaster sample-set show`](../commands/sample.md#genmaster-sample-set-show) | 显示测试集的行数与文件路径。 | 否 | 否 | 是 |
| [`genmaster sample run`](../commands/sample.md#genmaster-sample-run) | 在测试集上用一份或多份任务方案做对照实验。 | 是 | 是 | 是 |
| [`genmaster sample compare`](../commands/sample.md#genmaster-sample-compare) | 把已有的对照实验执行记录汇总成一份对比工作簿。 | 否 | 是 | 是 |

<!-- /commands -->
