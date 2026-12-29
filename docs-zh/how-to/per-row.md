# 按行切换任务方案或参数

使用这一功能后，同一次执行里的不同行可以走不同的处理方式，例如改用另一份提示词、换一个模型或调整部分参数。添加“方案列”可以为每一行整套切换任务方案；添加“附加参数列”则保留同一份方案，只微调某一行传给服务商的选项。如果只是数据内容本身有差异，直接把差异放进[方案发送的数据列](recipe.md)里即可。

这一步调整的是第 2 步[配置任务方案](recipe.md)，第 4 步和第 5 步保持不变。开始前需要准备好[项目](data.md)、[任务方案](recipe.md)和 [API Key](provider.md)。

## 为每一行指定任务方案 {#choose-the-recipe-for-each-row}

在 CSV 里加一列，填入对应的任务方案名，或者留空：

```csv
id,title,recipe
1,Caffeine and working memory,
2,Espresso and maze performance in rats,
3,A review of caffeine reviews,reviews
4,Decaf and the placebo effect,nosuch
5,Tea and attention,
```

[创建好各份方案](recipe.md)后，告诉项目读取哪一列。开启按行切换的同时，项目必须有一个默认方案：

```bash
genmaster project update mixed --default-recipe summary --recipe-field recipe
```

然后执行预览。预览不会发送任何请求，会分别统计每份方案覆盖的行数并列出各自配置：

```console
$ genmaster run start mixed --recipe summary --dry-run
❯ GenMaster.  ▶ Run preview

⚠ 4 requests would be sent to 127.0.0.1:8870, and 1 row would fail without being sent.
  Nothing has been sent.

▤ Data
  Rows        all 5, from source.csv
              recipe chosen per row by column recipe; blank cells use summary
              summary: 3 rows (0 named)
              nosuch: 1 row (1 named), no such recipe
              reviews: 1 row (1 named)
  Will fail   1 row, without being sent
              0004: the project has no recipe named nosuch
[...]
```

- 单元格留空时，该行使用本次执行的默认方案（即 `--recipe` 指定的方案，或项目的默认方案）。
- 填了不存在的方案名（提示 `no such recipe`）时依然可以生成预览；但如果确认执行，这行会直接标为失败，不会发给服务商。请先修正表格单元格或补建对应方案。
- 每一行会完整套用所选方案里的所有配置：提示词、发送列、模型、API Key 以及 Schema。用来填写方案名的这一列本身不会发给模型，除非某份方案在 `--field` 里也专门选了它。
- [对照实验](compare.md)会忽略方案列，以确保参与对比的各份方案看到完全相同的行。
- [Gemini Batch](batch.md) 要求整批使用同一份方案。如果解析后出现多份方案，或某行填了不存在的方案名，Batch 会直接拒绝。

如果想取消按行切换方案：

```bash
genmaster project update mixed --clear-recipe-field
```

在交互式终端里，也可以用 `genmaster project configure mixed --section defaults` 选中该列后选择 `Clear`。

## 为单行修改服务商参数 {#change-provider-settings-for-one-row}

在表格里加一列，每个单元格填写包含附加参数的 JSON 对象。在 CSV 格式里，需要用双引号包住整个单元格，并把里面的双引号写成两个双引号：

```csv
id,title,options
1,Caffeine and working memory,
2,Espresso and maze performance in rats,"{""temperature"": 0}"
```

在任务方案里指定这一列：

```bash
genmaster recipe update mixed summary --provider-options-field options
```

假如方案本身的 `--extra-body` 设为 `{"temperature": 0.2}`，发送第 1 行时 `temperature` 仍为 0.2，第 2 行则会改为 0。附加参数的详细用法见[接入模型](provider.md)。

- 单元格留空时，沿用方案原本的附加参数。
- 单元格里的字段会覆盖方案里的同名字段；如果是嵌套 JSON 对象，会整个对象替换，而不是逐字段合并。
- 附加参数不能覆盖方案通过专用选项设置的值（例如模型名或思考深度 `--thinking-level`）。
- 这一列不会加入提示词，除非你在 `--field` 里也指定了它。
- 只要方案配置了这一列，哪怕所有单元格都是空的，Gemini Batch 也会拒绝执行。

预览时会提示 `rows may add or replace fields from options`，但不会逐行展示或校验单元格里的 JSON 内容。

## 常见问题排查 {#when-it-goes-wrong}

- 如果某个单元格不是合法的 JSON 对象，或者试图覆盖方案禁止改动的字段，对应那一行会失败。
- 填写了不存在的方案名同样会使该行失败。

失败的那一行不会发出任何请求，其他行仍会正常执行。查看具体失败原因：

```bash
genmaster run inspect <project> <run> --job <job>
```

当附加参数列的单元格格式有误时，报错如下：

```text
Extra settings column 'options' must hold a JSON object. This row's cell is not valid
JSON (Expecting value at line 1 column 1). Correct the source cell and create a new run:
this run reads its frozen row, so it would fail the same way again.
```

因为每次执行都在本地锁定了数据快照，断点续跑无法读取之后修改过的单元格。你可以[跳过该行](failures.md)，或者修改源数据后重新发起一次新执行。

> [!IMPORTANT]
> 新建一次执行会把所有行重新发送一遍（包括已经有结果的行），并再次产生费用。正式确认第一份预览前，先检查单元格里的 JSON 是否合法。

相关选项的完整说明见 [`project update`](../commands/project.md#genmaster-project-update)、[`recipe update`](../commands/recipe.md#genmaster-recipe-update) 和 [`run start`](../commands/run.md#genmaster-run-start)。
