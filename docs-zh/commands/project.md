# `genmaster project`

一个项目对应工作区 `projects/` 下的一个文件夹，用来集中保存数据副本、任务方案、API Key 和历次执行记录。这里的命令用于创建、查看、修改和删除项目。按流程操作请看[准备数据](../how-to/data.md)。

本页命令都不会向模型服务商发送数据。不过 `reset` 和 `remove` 会删除可能已付费换来的返回结果，请谨慎使用。

## `genmaster project create`

创建一个新项目，并保存一份独立的数据副本。

<!-- cli: genmaster project create -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 新建项目目录；若工作区缺少 `.gitignore`，同时创建该文件。 | 是。 |

```text
genmaster project create <name> [OPTIONS]
```

```bash
genmaster project create <project> --data <file.csv>
```

| 参数 | 说明 |
| --- | --- |
| `<name>` | 要创建的项目名称。 |

| 选项 | 作用 |
| --- | --- |
| `--data <path>` | 指定作为数据源的 Excel（`.xlsx`）或 CSV 文件（`project create` 也支持传入文件夹；数据源模式只能选一种）。`run one-shot` 仍会按常规流程创建项目和执行记录。 |
| `--column <column>` | 可重复指定要建立的原始数据列名称。GenMaster 会自动在首列加入 `id`、末列加入 `attachment`，因此拒绝 `--column id` 和 `--column attachment`；数据来源模式只能选一种。 |
| `--empty-source` | 创建一个只有自动生成的 `id` 和 `attachment` 列的空数据源；数据源模式只能选一种。 |
| `--recursive` | 递归包含子目录中的文件；仅当 `--data` 指向文件夹时有效。 |
| `--sheet <name>` | 指定使用 `.xlsx` 文件中的哪个工作表。当多个工作表包含数据时必须指定；终端会提示选择，脚本模式则直接拒绝。 |

<!-- /cli -->

**结果。** 在工作区中新建 `projects/<name>/` 目录，里面包含 `project.yaml` 和 `inputs/source.csv`。命令会打印读入的行数和列数，以及 CSV 分隔符或选中的 Excel 工作表名。创建项目时不会自动生成任务方案；只有当 `.xlsx` 文件里有多个含数据的工作表时，才会在终端询问选哪一个。

`--data`、`--column` 和 `--empty-source` 必须且只能选一种。项目名称只能是单个目录名，不能包含 `/` 或 `\`，也不能与已有项目重名。

在工作区创建第一个项目时，还会自动生成工作区根目录的 `.gitignore`，把 API Key、源数据、执行结果和保存的预览排除在版本控制之外；如果 `.gitignore` 已经存在则保持不动。

另见：[准备数据](../how-to/data.md)、[`recipe create`](recipe.md#genmaster-recipe-create)。

## `genmaster project list`

列出工作区里的所有项目。

<!-- cli: genmaster project list -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 无。 | 是。 |

```text
genmaster project list
```

```bash
genmaster project list
```

<!-- /cli -->

**结果。** 打印每个项目的名称、默认方案和所在目录。如果某个项目的 `project.yaml` 无法读取，仍会列出该项目并附上具体报错原因。

另见：查看单个项目详情的 [`project show`](#genmaster-project-show)、[`genmaster workspace`](workspace.md#genmaster-workspace)。

## `genmaster project show`

查看某个项目的配置、任务方案和测试集。

<!-- cli: genmaster project show -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 无。 | 是。 |

```text
genmaster project show <project>
```

```bash
genmaster project show <project>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 要查看的项目名称。 |

<!-- /cli -->

**结果。** 显示项目目录、默认方案、按行指定方案的列名、所有任务方案以及测试集列表。配合 `--output jsonl` 时，还会返回已保存的导出与日志配置，以及最多最近 5 次正式执行和最近 5 次对照实验。

另见：列出全部正式执行的 [`run list`](run.md#genmaster-run-list)、[配置项说明](../reference/settings.md)。

## `genmaster project update`

修改项目的默认项、导出设置或日志设置。

<!-- cli: genmaster project update -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 修改项目的 `project.yaml`。 | 是。 |

```text
genmaster project update <project> [OPTIONS]
```

```bash
genmaster project update <project> --default-recipe <recipe>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 要修改的项目名称。 |

| 项目默认项 | 作用 |
| --- | --- |
| `--default-recipe <recipe>` | 当执行命令省略 `--recipe` 时默认使用的任务方案。 |
| `--clear-default-recipe` | 清除默认任务方案。若项目配置了按行指定方案的列，必须同时清除它，因此需要先处理 `--clear-recipe-field`。 |
| `--default-sample-set <sample-set>` | 当 `sample run` 省略 `--sample-set` 时默认使用的测试集。 |
| `--clear-default-sample-set` | 清除默认测试集。 |
| `--recipe-field <column>` | 指定原始数据中用于按行选择任务方案的列名，非空单元格的值即为该行使用的方案名。 |
| `--clear-recipe-field` | 清除按行指定方案的列，使所有行统一使用同一份方案。 |

| 导出设置 | 作用 |
| --- | --- |
| `--source-column <column>` | 指定包含的原始数据列，可重复传入。在 `project update` 中替换默认导出列；在 `run export` 中筛选导出列；在 `run inspect` 中配合 `--answers` 或 `--job` 筛选展示列（省略时展示全部列，但模型回复或报错仍可能引用其他列）。 |
| `--clear-source-columns` | 清除已保存的原始列筛选，恢复导出全部原始列。 |
| `--generated-column <column>` | 可重复指定导出时包含的生成列（在 `project update` 中会替换已保存的生成列列表）。 |
| `--clear-generated-columns` | 清除已保存的生成列筛选，恢复导出全部生成列。 |
| `--column-order <column>` | 可重复指定导出列的排列顺序（在 `project update` 中会替换项目保存的默认顺序）。未列出的列会排在已指定列之后。 |
| `--clear-column-order` | 清除已保存的导出列顺序。 |
| `--display-name <column=name>` | 可重复指定导出表头重命名，格式为 `COLUMN=NAME`（在 `project update` 中会追加到已保存的重命名列表）。 |
| `--clear-display-names` | 清除所有已保存的导出表头重命名。 |

| 日志 | 作用 |
| --- | --- |
| `--console-level <level>` | 打印到 stderr 的日志级别：`DEBUG`、`INFO`、`WARNING` 或 `ERROR`。交互式终端的进度界面会把这些日志留在执行日志文件里。 |
| `--file-level <level>` | 执行记录日志文件的级别：`DEBUG`、`INFO`、`WARNING` 或 `ERROR`。 |
| `--file-path <path>` | 执行日志在执行记录工作区内的相对路径。 |

<!-- /cli -->

**结果。** 把更新后的配置写回项目的 `project.yaml`。

命令中未传入的选项会保持原样。可重复传入的列表选项会整体替换原列表；唯一的例外是 `--display-name`，它会在已保存的表头重命名基础上追加或覆盖同名列。`--clear-...` 选项用于清空对应配置，不能与同项的设置选项同时传入。日志设置始终需要保留有效值，因此没有清空选项，直接传入新值覆盖即可。

指定的默认方案或默认测试集必须已经存在。`--recipe-field` 必须指向源数据里实际存在的列名，且项目必须有默认方案（可以在同一条命令里一并设置）。导出相关选项在保存时不校验列名是否存在。

另见：关于 `--recipe-field` 的[按行指定方案](../how-to/per-row.md)、关于导出选项效果的[导出结果](../how-to/export.md)、关于日志配置的[配置项说明](../reference/settings.md)。

## `genmaster project reset`

删除项目下的所有执行记录和对比记录，包括里面保存的全部返回结果。

<!-- cli: genmaster project reset -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 删除 `runs/` 与 `compare/` 目录及其中保存的所有返回结果。 | 是。 |

```text
genmaster project reset <project> [OPTIONS]
```

```bash
genmaster project reset <project>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 要清空执行记录与对比记录的项目名称。 |

| 选项 | 作用 |
| --- | --- |
| `--force` | 在 `skill` 中允许覆盖或移除与内置版本不同的已安装 Skill；在 `project reset` 和 `project remove` 中授予破坏性操作权限，配合 `--no-input` 时必填。 |

<!-- /cli -->

**结果。** 清空项目里的 `runs/` 和 `compare/` 目录，其中的回复和导出文件一并删除；源数据、测试集、任务方案、项目配置和 API Key 保留不变。

在交互式终端里会先询问确认；在脚本或非交互模式下必须传入 `--force`。

> [!WARNING]
> `reset` 会删除所有已返回的模型回复以及计费与发送证据记录。需要保留的导出文件请先另行复制备份。

如果该项目仍有正在发送中的执行，或仍有尚未取回的 Gemini Batch，即使加上 `--force` 也会拒绝删除（可以[放弃的 Batch](../how-to/batch.md#abandon-a-batch) 不会阻止重置）。报错信息会指出是哪次执行及应先执行什么命令：[安全停止执行](../how-to/run.md#stop-safely)或[取回 Batch](../how-to/batch.md)。

另见：[`project remove`](#genmaster-project-remove)、[`run export`](run.md#genmaster-run-export)。

## `genmaster project remove`

删除整个项目，连同数据副本、任务方案、API Key 和执行记录一起移除。

<!-- cli: genmaster project remove -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 删除整个项目目录，包括数据副本、任务方案、API Key 与全部返回结果。 | 是。 |

```text
genmaster project remove <project> [OPTIONS]
```

```bash
genmaster project remove <project>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 要彻底删除的项目名称（连同其所有文件）。 |

| 选项 | 作用 |
| --- | --- |
| `--force` | 在 `skill` 中允许覆盖或移除与内置版本不同的已安装 Skill；在 `project reset` 和 `project remove` 中授予破坏性操作权限，配合 `--no-input` 时必填。 |

<!-- /cli -->

**结果。** 整个项目目录被删除，包含 `.env` 中的 API Key、数据副本、所有方案和执行记录。工作区 `plans/` 目录下之前保存的预览文件不会被删除。

在交互式终端里会先询问确认；在脚本或非交互模式下必须传入 `--force`。

> [!WARNING]
> `remove` 会删除所有已返回的模型回复以及计费与发送证据记录。需要保留的导出文件请先另行复制备份。

如果该项目仍有正在发送中的执行，或仍有尚未取回的 Gemini Batch，即使加上 `--force` 也会拒绝删除（可以[放弃的 Batch](../how-to/batch.md#abandon-a-batch) 不会阻止删除）。报错信息会指出是哪次执行及应先执行什么命令：[安全停止执行](../how-to/run.md#stop-safely)或[取回 Batch](../how-to/batch.md)。

另见：保留数据与方案的 [`project reset`](#genmaster-project-reset)。

## `genmaster project configure`

通过交互式问答修改项目的某一组设置，或录入 / 移除项目保存的 API Key。

<!-- cli: genmaster project configure -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 修改项目的 `project.yaml`，或在配置 API Key 时写入项目 `.env`。 | 否，需要在终端里交互回答问题。 |

```text
genmaster project configure <project> [OPTIONS]
```

```bash
genmaster project configure <project>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 要配置的项目名称。 |

| 选项 | 作用 |
| --- | --- |
| `--section <section>` | 直接打开指定的配置分组：`defaults`、`export`、`logging` 或 `api-key`。 |

<!-- /cli -->

**结果。** 将修改写入 `project.yaml`，或将 API Key 写入项目目录下的 `.env`。该命令必须在交互式终端中运行。

如果不传入 `--section`，命令会先让你选择要修改哪个分组：

| 分组 | 可配置内容 |
|---|---|
| `defaults` | 默认方案、默认测试集和按行指定方案的数据列。 |
| `export` | 导出时保留哪些列、列顺序以及表头重命名。 |
| `logging` | 终端与文件日志级别，以及执行日志文件名。 |
| `api-key` | 在项目的 `.env` 文件中保存或删除 API Key。 |

勾选要更改的配置项时，用空格键选中。选择 `api-key` 分组前需要先有至少一份任务方案，因为环境变量名称是由方案指定的。

另见：[接入模型](../how-to/provider.md)、[`project update`](#genmaster-project-update)。
