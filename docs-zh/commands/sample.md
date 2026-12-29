# `genmaster sample`

测试集（Sample set）是从项目数据里固定抽选出的一小批行；对照实验（Sample run）则是用这一批固定数据去执行一份或多份任务方案，用来对比不同提示词或模型的效果。`sample-set` 系列命令用来创建和查看测试集，`sample` 系列命令用来发起对照实验和生成对比工作簿。按流程操作请看[对比方案](../how-to/compare.md)。

本页命令中只有 `sample run` 会发送数据并可能产生费用，其余命令均只读写本地文件。

## `genmaster sample-set create`

从项目数据中固定抽选一批行，以指定名称保存为测试集。

<!-- cli: genmaster sample-set create -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 新建测试集文件，记录选中的行号与随机种子。 | 是。 |

```text
genmaster sample-set create <project> <name> [OPTIONS]
```

```bash
genmaster sample-set create <project> <sample-set> --rows 8
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 要从中抽样的数据所属项目名称。 |
| `<name>` | 新测试集名称。 |

| 选项 | 作用 |
| --- | --- |
| `--rows <n>` | 精确抽取 N 行；与 `--percent` 互斥。 |
| `--percent <percent>` | 按百分比随机抽取行（`0 < PERCENT <= 100`）；与 `--rows` 互斥。 |
| `--seed <n>` | 指定抽样随机种子，确保测试集抽样结果可复现。 |

<!-- /cli -->

**结果。** 在 `projects/<project>/inputs/sample_sets/<name>/` 目录下生成 `sample_set.yaml`（记录随机种子与选中行的位置）和 `subset.csv`（选中行的副本）。

`--rows` 和 `--percent` 必须且只能传入其中一个。百分比按向下取整计算且至少保留 1 行，例如 5 行的 50% 会选出 2 行。数据行是随机抽取的，保存时保持源数据中的原有先后顺序。

测试集一旦创建，不能通过命令修改或删除；如果想换一批行，请起个新名称重新创建。测试集绑定了创建那一刻的项目源数据，如果之后修改了 `inputs/source.csv`，`sample run` 会在预览阶段就拒绝使用旧测试集，需要重新创建。

另见：[对比方案](../how-to/compare.md)、[`sample run`](#genmaster-sample-run)。

## `genmaster sample-set list`

列出项目中的所有测试集。

<!-- cli: genmaster sample-set list -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 无。 | 是。 |

```text
genmaster sample-set list <project>
```

```bash
genmaster sample-set list <project>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 要列出测试集的项目名称。 |

<!-- /cli -->

**结果。** 打印每个测试集的名称、抽样方式以及包含的行数。

另见：查看单个测试集详情的 [`sample-set show`](#genmaster-sample-set-show)。

## `genmaster sample-set show`

查看某个测试集的规模及文件所在位置。

<!-- cli: genmaster sample-set show -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 无。 | 是。 |

```text
genmaster sample-set show <project> <name>
```

```bash
genmaster sample-set show <project> <sample-set>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 所属项目名称。 |
| `<name>` | 要查看的测试集名称。 |

<!-- /cli -->

**结果。** 显示测试集的行数和文件位置。想直接看选出了哪些行，可以打开 `subset.csv`，或者加上 `--output jsonl` 查看各行的位置索引与随机种子。

另见：[文件与执行记录](../reference/files.md)。

## `genmaster sample run`

将某个测试集的数据行依次交给一份或多份任务方案处理。

<!-- cli: genmaster sample run -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 是，经你确认后为每份方案发送测试集里的行；加上 `--dry-run` 时不发送。 | 是。 | 为每份方案新建一次执行记录，两份及以上时额外生成对比文件；加上 `--dry-run` 时只保存预览。 | 是。 |

```text
genmaster sample run <project> [OPTIONS]
```

```bash
genmaster sample run <project> --sample-set <sample-set> --recipe <recipe> --dry-run
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 要执行对照实验的项目名称。 |

| 选项 | 作用 |
| --- | --- |
| `--sample-set <name>` | 要使用的测试集。省略时使用项目默认测试集，或项目中唯一的测试集。 |
| `--recipe <name>` | 要使用的任务方案（在 `sample run` 中可重复传入以对比多份方案）。省略时使用项目默认方案；若未设默认方案，则使用最新创建的方案。 |
| `--yes` | 授予非交互模式下执行所需的确认权限：在 `skill` 中同意安装或移除；在 `run apply` 中确认执行已保存的预览并发送数据；在 `run start`、`run one-shot`、`run resume` 和 `sample run` 中同意向服务商发送请求并承担费用。 |
| `--dry-run` | 只预览不真正执行或发送：`skill` 显示将安装/移除哪些文件及差异；`run apply` 重新核对已保存预览或查看它已执行的记录；其余发送命令只保存本地预览，不写入执行记录也不产生费用。 |
| `--show-row <row>` | 额外展示指定行号的完整请求内容，包括全部文本、附件和 Schema。这会打印你的数据，且不会写入保存的预览。 |

<!-- /cli -->

**结果。** 为每份方案生成一次名为 `<recipe>-sample-<date>-<time>` 的对照实验，包含测试集中的全部行；如果同时传入两份及以上方案，还会一并生成一份对比工作簿。多份方案按顺序依次执行，开始发送第一条请求前会预先校验所有方案的 API Key。

当项目只有一个测试集时可以省略 `--sample-set`；有多个测试集时需显式指定，或通过 [`project update`](project.md#genmaster-project-update) 设置默认测试集。不传 `--recipe` 时，会使用项目的默认方案；没有设置默认方案时则选用最新创建的方案。

加上 `--dry-run` 只保存一份预览，之后用 [`run apply`](run.md#genmaster-run-apply) 确认执行。加上 `--yes` 会直接发送数据；两者都不加时，会在终端显示预览并等待你确认。

对照实验与正式执行有以下几处不同：

- 对照实验不支持断点续跑、常规导出或设置标签。你可以用完整名称传给 [`run status`](run.md#genmaster-run-status) 和 [`run inspect`](run.md#genmaster-run-inspect) 查看进度和结果，发送途中也可以用 [`run stop`](run.md#genmaster-run-stop) 停止。
- 如果项目设置了[按行指定方案](../how-to/per-row.md)的数据列，对照实验会忽略它。
- 对照实验不支持使用 [Gemini Batch](../how-to/batch.md)。

另见：[对比方案](../how-to/compare.md)、[`sample compare`](#genmaster-sample-compare)。

## `genmaster sample compare`

基于已经完成的多次对照实验，生成一份横向对比工作簿。

<!-- cli: genmaster sample compare -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 在 `compare/` 下新建目录，写入对比工作簿和参与对比的执行记录清单。 | 是。 |

```text
genmaster sample compare <project> [OPTIONS]
```

```bash
genmaster sample compare <project> --run <sample-run-1> \
  --run <sample-run-2>
```

| 参数 | 说明 |
| --- | --- |
| `<project>` | 包含这些对照实验执行记录的项目名称。 |

| 选项 | 作用 |
| --- | --- |
| `--run <name>` | 可重复传入对照实验的执行记录名称，指定要对比的执行记录。 **必填。** |

<!-- /cli -->

**结果。** 在 `projects/<project>/compare/` 下的新子目录里生成 `comparison.xlsx`（之前生成的对比工作簿都会保留）。

| 工作表 | 内容 |
|---|---|
| `Comparison` | 先列出所有原始列（表头为 `source:<column>`），接着并排列出每份方案的返回列（表头为 `<recipe>:<column>`）。 |
| 各方案独立工作表 | 以同样的格式单独展示某一份方案的结果。工作表标签页名称取自方案名，超长截断为 31 个字符，Excel 不允许的字符替换为 `-`；如果截断后重名，后面的工作表末尾会加数字序号（总长仍不超过 31）。 |

必须至少传入两次对照实验的完整名称，且它们必须属于同一个项目和同一个测试集。

每份方案对应的返回列即其 Schema 的顶层字段（未启用 Schema 时为 `response_text`）。如果某一行没有可用的最终结果，单元格会显示 `[FAILED_REQUEST]`、`[FAILED_VALIDATION]`、`[PENDING]` 或 `[SKIPPED]`。

另见：[对比方案](../how-to/compare.md)、[状态与重试](../reference/statuses.md)。
