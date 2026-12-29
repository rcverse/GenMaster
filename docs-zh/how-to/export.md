# 导出结果

第 6 步（共 6 步）。完成这一步后，你会得到一份把原始数据与模型返回结果对齐的导出文件，方便直接对照核验。开始前需要有已经[完成发送的执行记录](run.md)。导出只读取本地文件，不会发送任何请求，也不产生费用。

## 导出已完成的执行记录 {#export-a-finished-run}

```console
$ genmaster run export review screening
❯ GenMaster.  ▣ Export result

✓ 12 rows written, 12 of them with a response.

▤ Data
  Project     review
  Rows        12 rows written: 12 with a response

▶ Run
  Name        v2-production-20261223-175940
  State       complete
  Partial     no

▣ Files
  ~/caffeine-review/genmaster/projects/review/runs/v2-production-20261223-175940/exports/v2-production-20261223-175940-export-20261223-175946.xlsx
```

`screening` 是执行记录的标签，也可以直接传完整的执行名称。文件会写入该执行记录的 `exports` 目录中，不支持指定其他保存路径；每次导出都会生成一个新文件。

导出文件按你原始数据的顺序保留每一行。核对其中两行信息：`Rows` 统计写入的行数，并说明未拿到结果的原因；`Partial` 说明是否仍有本应有结果却缺少结果的行。导出后建议再[按 ID 关联并核对数量](#join-on-your-id-and-count)。

## 解读每行的状态 {#read-the-status-of-each-row}

最后一列 `genmaster_status` 说明每行结果来自哪里，或为什么没有结果：

| 状态 | 该行情况 |
| --- | --- |
| `completed` | 拿到了通过全部校验的结果。 |
| `accepted` | 原本被截断或拒答，但由你手动[采纳](failures.md#choose-a-different-response)的结果。 |
| `skipped` | 没有结果，因为你[跳过了这一行](failures.md#leave-a-row-out)。 |
| `failed_request`、`failed_validation` | 没有可用结果，或保留了[更早之前的结果](#excel-limits-csv-formulas-and-earlier-responses)。 |
| `pending` | 尚未发送，暂无结果。 |

没有结果的行依然会保留你的原始列，结果列留空。如果只想导出有结果的行，且不需要状态列：

```bash
genmaster run export review screening --answered-only
```

如果你的原始数据里原本就有一列叫 `genmaster_status`（例如把前一次导出的文件拿来做第二轮处理），原列会原样保留，新状态列会自动命名为 `genmaster_status_2`，导出输出也会提示这一点。

## 选择导出格式 {#choose-the-format}

| 格式 | 适用场景 |
| --- | --- |
| `--format xlsx`（默认） | 适合人在表格软件里直接阅读或筛选结果。 |
| `--format csv` | 适合交给其他程序读入表格，或单条回复很长时使用。 |
| `--format jsonl` | 适合程序保留数字、布尔值、列表和对象的原始数据类型。 |

每种格式的具体结构见[输出与退出状态](../reference/output.md#export-files)。

## 筛选与重命名列 {#choose-and-rename-columns}

默认情况下，导出文件先列出你原始数据的所有列，再接上返回结果（纯文本模式为 `response_text` 一列，启用 Schema 时为 Schema 顶层的每个字段各一列），最后是 `genmaster_status`。

用 `--source-column` 筛选原始列，用 `--generated-column` 筛选结果列，每保留一列重复传一次选项：

```bash
genmaster run export review screening --format csv --source-column id \
  --generated-column decision --generated-column reason \
  --display-name decision=screen_decision
```

下面是用本地测试服务（按预设脚本回复）录制的导出文件开头：

```text
id,screen_decision,reason,genmaster_status
1,maybe,Scripted stand-in answer.,completed
```

这两个选项各自只过滤自己那一侧的列。在尚未[保存导出列配置](#save-your-choice)时：

| 传入选项 | 导出包含的列 |
| --- | --- |
| 两者都不传 | 全部原始列，全部结果列，最后是状态列。 |
| 只传 `--source-column id` | `id`，全部结果列，最后是状态列。 |
| 只传 `--generated-column decision` | 全部原始列，`decision`，最后是状态列。 |

如果只想导出结果列、不包含任何原始列，用 `--column-order` 精确列出要保留的列：

```bash
genmaster run export review screening --format csv \
  --column-order decision --column-order reason
```

如果后续需要把结果关联回原始数据，记得把 ID 列也写进 `--column-order`。

`--column-order` 会严格规定最终出现的列及其顺序，未列出的列（包括 `genmaster_status`）都会被省去。`--display-name OLD=NEW` 用于重命名表头，原始列名本身允许包含等号。

## 保存导出列配置 {#save-your-choice}

上面这些选列和重命名选项默认只对当次导出有效。加上 `--save-override` 可以记住这次执行记录的导出设置；如果想对整个项目的所有执行记录统一生效，使用 [`project update`](../commands/project.md#genmaster-project-update)（支持同样的四个选项）。

生效优先级依次为：当次命令行传入的选项 > 执行记录保存的覆盖配置 > 项目保存的配置。重命名表头则会在各级之间合并生效。使用时注意两点：

- 保存在项目里的 `--column-order` 只决定哪些列排在最前面，其余列仍会跟在后面，不存在的列名会被忽略。如果要让每次导出都去掉某些列，请改用 `--source-column` 和 `--generated-column` 保存。而在 `run export` 里直接传入 `--column-order`（以及用 `--save-override` 保存）仍会严格只导出你列出的列；如果项目配置里没有写出 `genmaster_status`，它会自动排在所列顺序之后。
- `project update` 不会提前检查列名是否存在。如果把 `--source-column` 或 `--generated-column` 拼写错了，后续导出时会报 `Unknown source columns` 或 `Unknown generated columns` 错误。

要清除项目里保存的导出配置，使用对应的 `--clear-` 选项：

```bash
genmaster project update review --clear-column-order
```

执行记录上保存的覆盖配置可以被新的配置替换，但不能单独清除。

## 导出未完成的执行记录 {#export-part-of-a-run}

只要存在未跳过且没有可用结果的行，命令就会列出待发送或失败的行数，并询问是否继续导出；在非交互环境中则会直接拒绝：

```console
$ genmaster run export review v2-production-20261223-175940
❯ GenMaster.  ✗ Error

✗ Partial export detected (pending=8, failed=0). Re-run with --allow-partial.
[...]
```

加上 `--allow-partial` 即可不经询问直接导出。待发送和失败的行都会写入文件，带上各自的状态，结果列留空。

[跳过的行](failures.md#leave-a-row-out)也会写入文件，但不会让导出被判定为不完整（Partial）。完成其余行并跳过其中一行后，导出摘要如下：

```text
  Rows     12 rows written: 11 with a response, 1 skipped
[...]
  Partial  no
```

## 按 ID 关联并核对数量 {#join-on-your-id-and-count}

GenMaster 不会自己给数据新增行号或主键。请在原始数据里保留一列唯一 ID，并在导出时带上它，然后在表格软件或程序里按这列关联。这列不需要发给模型。

使用导出结果前，建议先核对一下关联数量。下面这段脚本对比两份 CSV 里的 ID（这里的 `responses.csv` 是加上 `--answered-only` 导出后的 CSV 副本）：

```python title="check_ids.py"
import csv, sys

def ids(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [row["id"] for row in csv.DictReader(f)]

sent, got = ids(sys.argv[1]), ids(sys.argv[2])
print(len(sent), "rows sent,", len(got), "rows exported")
print("missing:", sorted(set(sent) - set(got)))
```

```console
$ python3 check_ids.py abstracts.csv responses.csv
12 rows sent, 11 rows exported
missing: ['12']
```

导出文件里原始列的值来自本次执行启动时锁定快照保存的副本，因此之后修改原文件不会影响导出结果。

## Excel 限制、CSV 公式与历史结果 {#excel-limits-csv-formulas-and-earlier-responses}

- 单个 XLSX 单元格最多只能存 32,767 个字符，且不能包含控制字符。GenMaster 会截断超长文本、剔除控制字符，并在 `Excel limits` 下报告修改的单元格数量。需要保留完整文本时，请改用 `csv` 或 `jsonl` 格式。
- 在表格软件里打开 CSV 时，如果单元格内容以 `=`、`+`、`-`、`@`、制表符或回车开头，可能会被当成公式执行。无论是你的原始数据还是模型返回内容，GenMaster 都会原样写出，并在 `Spreadsheets` 下统计这类单元格数量（纯数字例如 `-5` 不计入）。XLSX 会直接以纯文本存储这些内容，可以直接用 XLSX 打开。
- 导出的 CSV 采用不带 BOM 的 UTF-8 编码。如果在表格软件里直接打开出现乱码，请使用「导入」并指定 UTF-8 编码。
- 如果你用 `--rerun-resolved` 重试了一行已完成的数据但新的调用失败了，导出仍会保留之前那次成功的返回结果，因此不算作不完整导出。导出摘要和 `run status` 都会在 `Earlier responses` 下列出这些行；文件里这行的状态列会显示新的失败状态，旁边保留着之前的返回结果。

## 遇到问题时 {#when-it-goes-wrong}

- **你的原始列和结果列重名**（例如原数据里本来就有一列叫 `decision`）：用 `--source-column` 或 `--generated-column` 指定要保留的一侧。如果两列都要保留，请修改 Schema 中的属性名并重新发起一次执行。
- **行还留在 Gemini Batch 任务里**：先[取回 Batch 结果](batch.md)。
- **这是一次对照实验**：对照实验不能用 `run export` 导出。请用 `run inspect --answers` 查看结果，如果是对比多份方案，可以查看[对比工作簿](compare.md)。
- **提示 `Local mutation lock is already in use`**：该执行记录仍在发送中，请等待它完成。

完整选项见 [`run export`](../commands/run.md#genmaster-run-export)。
