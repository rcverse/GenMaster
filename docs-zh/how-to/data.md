# 准备数据

第 1 步（共 6 步）。完成这一步后，你会得到一个项目：一个保存你数据独立副本的文件夹。GenMaster 从带表头行的 Excel 或 CSV 文件读取数据，每一行代表一条需要处理的记录。开始前需先[安装 GenMaster](../install.md)。

## 从 CSV 文件创建项目 {#create-a-project-from-a-csv}

为项目命名并指定你的文件。这一步不会发送任何数据。

```bash
genmaster project create review --data abstracts.csv
```

```console
❯ GenMaster.  ▤ Project created

✓ Project review is ready.

  Project     review
  Found       12 rows, 3 columns, separated by commas
  Folder      ~/caffeine-review/genmaster/projects/review
  Source      ~/caffeine-review/genmaster/projects/review/inputs/source.csv
```

检查 `Found` 一行的行数和列数是否符合预期。

项目存放在你的[工作区](../concepts.md#文件保存在哪里)（一个名为 `genmaster` 的文件夹）里。查看数据副本的第一行，确认列名：

```bash
head -n 1 genmaster/projects/review/inputs/source.csv
```

你应该能看到以逗号分隔的各个列名。编写[任务方案](recipe.md)时会用到这些列名。[`genmaster setup`](../commands/workspace.md#genmaster-setup) 可以通过回答 6 个问题一次性完成这一步和接下来的两步，最后停在前 5 行的预览上。

## 从 Excel 文件创建项目 {#create-a-project-from-an-excel-file}

指定 `.xlsx` 文件的方式完全相同：

```bash
genmaster project create review --data abstracts.xlsx --sheet Papers
```

只有当工作簿里有多个包含数据的工作表时才需要 `--sheet`。如果不指定，在终端里会提示你选择；在脚本中则会报错并列出所有工作表名称。所选工作表的第一行必须是列名。

无论表格在 Excel 里显示成什么样式，GenMaster 读取的都是单元格里的实际值：

| 单元格内容 | 导入项目后的值 |
| --- | --- |
| 文本 | 与原文本一致。 |
| 数值 | 纯数字，不含货币符号或百分号：50% 会读作 `0.5`。 |
| 带前导零格式的数值（例如 `000`） | 保留前导零：`007`。 |
| 日期 | `2026-12-26`；如果带有时间，则为 `2026-12-26 14:30:00`。 |
| 布尔值（True / False） | `TRUE` 或 `FALSE`。 |
| 公式 | 上次保存时计算出的结果。 |
| 合并单元格 | 仅第一个单元格保留原值，其余为空。 |

Excel 中隐藏的工作表也可以像普通工作表一样使用，输出信息会标注它处于隐藏状态。

Excel 中被隐藏或筛选掉的行与列同样会被导入，并在输出结果的 `Hidden in Excel` 中统计数量。如果想排除某些行，请先在文件副本中删掉它们。末尾的空行和空列会自动舍弃。

## CSV 文件格式要求 {#what-your-csv-must-be}

文件必须满足以下条件：

- 扩展名为 `.csv` 或 `.tsv`；
- 使用 UTF-8 编码保存（部分表格软件添加的 BOM 字节序标记不影响读取）；
- 使用逗号、分号或制表符分隔；
- 第一行为列名，且各列名互不重复；
- 行列对齐，每一行的单元格数量都与表头列数一致。

带引号的单元格可以跨越多行，空行会自动跳过。如果引号只有开头没有闭合，文件会被拒绝读取，因为这会导致后面的所有行被合并进同一个单元格。GenMaster 会选用能把每一行拆成相同列数的分隔符；如果有多种分隔符都满足条件，则优先用逗号。如果没有任何分隔符能做到列数一致，它会按逗号分隔来读取：此时要么因行列不齐报错，要么整表只识别出 1 列。

## 从文件夹里的文件开始 {#start-from-a-folder-of-files}

如果要让模型按每个文件对应一行的方式处理，直接指定文件夹即可：

```bash
genmaster project create scans --data papers
```

GenMaster 会生成一张包含 `id` 和 `attachment` 两列的 CSV，并按文件路径排序。下面示例里的文件夹原本包含 `a.pdf`、`b.txt`、一个隐藏文件和一个子文件夹（路径已作简写）：

```console
$ cat genmaster/projects/scans/inputs/source.csv
id,attachment
0001,~/scans/papers/a.pdf
0002,~/scans/papers/b.txt
```

除非加上 `--recursive`，否则子文件夹不会被包含在内。名称以点号开头的隐藏文件和隐藏文件夹一律跳过，命令输出会说明跳过的数量。如果确实需要发送隐藏文件，请自行将它写入 CSV 表格。

文件本身不会被复制。CSV 里保存的是完整路径，因此请把文件留在原位不动。发送时，在任务方案中用 `--attachment-field attachment` 指定这一列即可。

## 为 CSV 表格的每一行附带文件 {#attach-files-to-rows-of-a-csv}

一张 CSV 表格可以同时包含文本列和文件路径列：

```csv
title,pdf,figure
One,/home/ana/papers/one.pdf,/home/ana/figures/one.png
Two,~/papers/two.pdf,
```

编写[任务方案](recipe.md)时指定每一个文件列，在这里就是 `--attachment-field pdf --attachment-field figure`。

- 每个单元格只能放一个路径，且必须是绝对路径或以 `~` 开头；相对路径会导致该行失败。
- 空白单元格表示这一行在该列没有附件。如果方案也没有指定任何文本列，完全没有附件的行会直接失败，不会发出请求。
- 文件按你指定列名的先后顺序发送。
- GenMaster 本身不限制允许的文件类型或大小，由你使用的服务商决定是否接受该文件。

生成预览时会检查每个文件是否存在，但不会打开读取内容。如果某行缺少文件或使用了相对路径，它会出现在 `Will fail` 下面；这类行会在发送前直接失败，不影响其他行。文件会在实际发送该行时才读取，所以预览之后修改文件，发出的是修改后的内容。

## 从空项目开始 {#start-with-an-empty-project}

如果手头还没有表格文件，可以让 GenMaster 先帮你写好表头：

```bash
genmaster project create notes --column title --column body
```

这会在 `genmaster/projects/notes/inputs/source.csv` 中写入 `id,title,body,attachment`。`id` 和 `attachment` 会自动添加，因此不能再通过 `--column` 传入这两个名字。加上 `--empty-source` 则只写入 `id,attachment`。

打开该文件并逐行填入数据，自行填写 `id`。在至少填入 1 行数据之前，发起执行或预览都会被拒绝。

## 值得保留的列 {#columns-worth-keeping}

只有你在方案中指定发送的列以及附件会被发给模型。其余列都会留在本地，并在[导出结果](export.md)时写回表格，因此建议保留便于核对和后续处理的列：

- **ID 列**：方便将结果关联回你的其他数据，请确保唯一。
- **标题或来源列**：检查返回结果时不用再回头翻找原始行。
- **用于对比的分组列**：例如年份或研究地点。

列名只能使用字母、数字和下划线，且必须以字母或下划线开头；[自定义提示词模板](recipe.md#write-the-whole-prompt-yourself)无法引用其他格式的列名。导出时会新增结果列：`response_text`，或在启用[结构化输出](structured-answers.md)时为每个字段各建一列。如果原数据里已经存在同名的列，预览会被拒绝，除非项目[保存的导出列设置](export.md#save-your-choice)中排除了冲突的一方。

## 使用修正后的数据 {#work-with-corrected-data}

项目会在 `inputs/source.csv` 中保存一份自己的数据副本（始终为逗号分隔的 CSV）。之后修改你的原始文件不会同步到项目里，也没有命令可以替换这份副本。如果要用修正后的数据重新处理，请用它创建一个新项目。这样每次执行记录都能始终对应当时使用的数据。

如果你手动编辑了项目里的副本文件，请务必保留任务方案用到的所有列；只要缺少其中任何一列，预览就会被拒绝。

## 遇到问题时 {#when-it-goes-wrong}

- **命令提示列名重复、编码有误，或某行单元格过多或过少**：修正原文件后重新执行命令。
- **`Found` 显示只有 1 列，但你的文件明明有多列**：可能是某行的单元格数量与其他行不一致，或者文件使用了其他分隔符。修正文件后换一个项目名重新创建。
- **公式没有保存计算结果**：该文件由不计算公式值的程序生成。在表格软件中打开它，保存后再重新执行命令。
- **文件扩展名是 `.xls`、`.ods` 或其他格式**：请另存为 `.xlsx` 或 CSV。
- **提示项目已存在**：换一个项目名称。
- **预览提示数据源里还没有任何行**：向项目的 `inputs/source.csv` 中添加数据行。

每条报错的具体说明见[报错与排查](../reference/errors.md#installing-setting-up-and-projects)。所有选项说明见 [`genmaster project create`](../commands/project.md#genmaster-project-create)；查看项目当前包含的内容可使用 [`genmaster project show`](../commands/project.md#genmaster-project-show)。
