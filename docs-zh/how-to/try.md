# 先小批测试

第 4 步（共 6 步）。完成这一步后，你会得到一次包含少量返回结果的执行记录。在为全部行付费之前，先阅读这些结果，确认任务方案是否按预期工作。开始前需要先有[项目](data.md)、[任务方案](recipe.md)和 [API Key](provider.md)。

## 预览 {#preview}

用 `--limit` 指定要测试的行数。这一步不会发送任何数据，也不会产生费用。

```console
$ genmaster run start review --recipe v2 --limit 4 --dry-run
❯ GenMaster.  ▶ Run preview

  4 of 12 rows would be sent to 127.0.0.1:8797. Nothing has been sent.

▤ Data
  Rows        the first 4 of 12, from source.csv
  Sends       columns title, abstract · no files

◉ Recipe · v2
  Prompt      system_prompt.txt
  Response    structured output, checked against the schema

⇄ Model
  To          gemini · gemini-3.1-flash-lite · http://127.0.0.1:8797
  Key         ✓ GEMINI_API_KEY found in your environment
  Request     response_format=json (schema: schema.json), store=false

▶ Run
  Name        v2-production-20261223-175940 (new)
  Settings    2 at a time · up to 3 retries

→ Send exactly this
  Spending requires the user's approval of this plan.
    genmaster --workspace ~/caffeine-review/genmaster run apply --id 595409038cdc9f45
```

示例里的地址是按脚本回复的本地测试服务。预览不会显示预估费用。

如果不加 `--dry-run`，`run start` 会显示同样的预览，然后询问是否立即发送。

继续前先核对这三行：

- `Rows`：将要发送哪些行。
- `Sends`：哪些列会离开你的电脑。
- `To`：接收数据的服务商和模型。

其余各行的含义见下文[预览各行字段说明](#what-each-line-of-a-preview-means)。

## 确认执行 {#approve}

> [!IMPORTANT]
> 下一条命令会把这些行发给你的服务商，服务商可能会按此计费。

预览末尾会打印一个 Plan ID，用它来准确提交刚才预览的内容。在脚本中可以通过 `data.plan_id` 获取该 ID，见[在脚本中使用](scripts.md)。`--yes` 表示你确认发送；不加 `--yes` 则会先弹出确认提示。

```bash
genmaster run apply --id 595409038cdc9f45 --yes
```

发送过程中屏幕会实时计数，完成后输出本次结果：

```console
✓ 4 rows have a response and 8 have not been sent.

▶ Run
  Rows        ✓ completed 4   ○ pending 8
  State       incomplete
  Name        v2-production-20261223-175940
[...]
→ Next
  Read the responses
    genmaster run inspect review v2-production-20261223-175940 --answers
  Preview the rows not yet sent
    genmaster run resume review v2-production-20261223-175940 --dry-run
```

**其余行会留在同一次执行记录里等待。** 全部 12 行都属于这次执行，其中 8 行处于待发送状态，因此这里状态显示为 `incomplete` 是正常的。

一个 Plan ID 只能提交一次，再次提交不会发出任何请求。如果预览之后数据、任务方案或方案里的文件发生过变动，GenMaster 会拒绝该 Plan ID，需要重新生成预览。唯一的例外是每行引用的附件文件：它们在实际发送时才读取，因此预览之后修改附件，发送出去的是修改后的内容。在预览时列在 `Will fail` 下的行，即使后来补上了缺失的文件也会留下来；它们会直接失败而不产生费用，之后通过[断点续跑](failures.md)可以重新提交。

## 给执行记录起个标签 {#give-the-run-a-label}

执行结果会打印这次执行记录的名称。完整名称比较长，可以给它加一个短标签，后面的命令直接用标签引用：

```bash
genmaster run label review v2-production-20261223-175940 screening
```

## 检查返回结果 {#read-the-responses}

```console
$ genmaster run inspect review screening --answers
❯ GenMaster.  ▶ Responses

✓ 4 of 12 rows have a usable response.
  Run v2-production-20261223-175940.
  8 rows have not been sent yet.

▤ How the responses fall
  decision    include 2 · exclude 2

  0001  include · Adult RCT with placebo.
        Caffeine and working memory: an RCT
        240 adults received 200 mg of caffeine or a placebo in a double-blind design. Caf…

  0002  exclude · A study of one person.
        Coffee and a PhD: a seven-year self-study (n = 1)
        The author recorded daily coffee intake and pages written from first year to subm…

  0003  exclude · Animal study.
        Espresso and maze performance in rats
        Rats given espresso-equivalent doses completed the maze 12% faster than controls.…

  0004  include · Adult trial with placebo.
        Caffeine and reaction time (p = 0.051)
        18 adults completed a reaction-time task after caffeine or placebo. Caffeine shor…
```

对照原始数据逐条检查返回结果。GenMaster 能校验回复的格式是否合法，但无法判断结论在业务上是否正确。这里每条摘要被截断为一行；加上 `--job 0004` 可以查看那一行的完整原文和回复。只想显示部分原始列时，用 `--source-column` 逐一指定。

如果结果符合要求，就可以[完成其余数据](run.md)。

## 回复不对时怎么办 {#if-the-responses-are-wrong}

一条回复可能通过了所有格式校验，但内容依然不符合你的判断。这时候需要修改提示词：将新提示词另存为一个文件，然后更新到复制出的新方案里：

```bash
genmaster recipe duplicate review v2 v3
genmaster recipe update review v3 --prompt-instructions screen-v3.txt
```

再用同样的几行重新测试；确认效果满意后，继续[完成新执行记录的其余行](run.md)。

```bash
genmaster run start review --recipe v3 --limit 4 --dry-run
```

这会创建一次新的执行记录，因此这 4 行会重新发送并再次计费。不要用第一次执行记录来断点续跑，因为每次执行都会锁定快照保存它启动时的提示词。第一次的执行记录放着不管即可，里面尚未发送的行不会产生任何费用。

如果想把两版方案放在同一批行上并排对比，见[对比不同方案](compare.md)。

## 查看单条完整请求 {#see-one-finished-request}

普通预览只显示列名和提示词文件名。加上 `--show-row` 和行号，可以查看这一行拼装完毕后实际会发给服务商的完整内容：

```console
$ genmaster run start review --recipe v2 --dry-run --show-row 2
[...]
▶ Request · row 0002 of 12, as v2 would send it
  Prompt
│ Screen each study for a systematic review of caffeine and cognitive performance in
│ adults.
  [...]

  Message · from title, abstract
│ <TITLE>
│ Coffee and a PhD: a seven-year self-study (n = 1)
│ </TITLE>
│
│ <ABSTRACT>
│ The author recorded daily coffee intake and pages written from first year to submission
│ (n = 1). Productivity peaked at cup five and collapsed at cup six.
│ </ABSTRACT>

  Response must match · the schema, in the request
│ decision: include | exclude | maybe
│ reason: string

  Files · none
  Not sent · id
[...]
```

`Not sent` 列出留在本地、不会发出的列名（不显示具体内容）。如果提示词用到的某一列在该行为空，预览会给出警告。该选项只在屏幕上打印你的数据，不会把数据内容写进预览文件。

## 用一条命令从表格直接开始 {#start-from-a-table-in-one-command}

`run one-shot` 可以一次性传入方案配置和 Excel 或 CSV 文件。它会自动创建项目、任务方案和执行记录，后续照常支持断点续跑和导出。

```bash
genmaster run one-shot --data abstracts.csv --recipe-name screen --prompt-mode default \
  --prompt-instructions screen-v2.txt --field title --field abstract \
  --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY --limit 2 --dry-run
```

此时由于还没有项目用来保存密钥，环境变量必须先在 shell 里设好。之后像上面一样用 Plan ID 确认执行即可。结果会打印新创建的项目名称，供后续命令使用。加上 `--limit` 时，所有行都会写入本次执行记录，其余行保持待发送状态；预览里的 `Rows` 一行会同时显示这两个数字。

## 预览各行字段说明 {#what-each-line-of-a-preview-means}

| 字段 | 核对内容 |
| --- | --- |
| 首行提示句 | 本次将发送多少行（总计多少行）以及发往哪里。如果有阻断执行的问题，会优先显示在这里。 |
| `Rows` | 具体发送哪些行，以及它们来自哪张表。 |
| `Will fail` | 无法发送的行及其原因（例如缺少附件）。仅在存在这类行时显示，这些行不会产生费用。 |
| `Will not start` | 即使只有后续行才会用到的方案缺少密钥也会显示。表格涉及的每一份方案都必须配有密钥，否则不会开始。 |
| `Name` | 这次执行记录将使用的名称。如果到确认执行时已有同名记录，会自动加上序号后缀。 |
| `To` | 接收你数据的 API 格式、模型和接口地址。 |
| `Key` | 是否找到了密钥，以及从哪里读取。缺少密钥会阻止确认执行。 |
| `Sends` | 会离开本机的文本列和附件列，以及本次发送包含的文件总数。 |
| `Prompt` | 使用的提示词文件。 |
| `Response` | 纯文本，或按你的 Schema 校验的结构化输出。 |
| `Settings` | 并发请求数和自动重试次数上限。 |
| `Request` | GenMaster 附加到每条请求里的参数。 |

## 遇到问题时 {#when-it-goes-wrong}

- **`Key` 一行显示没有找到密钥**：确认执行会被拒绝。见[接入模型](provider.md)保存密钥。
- **部分行显示 `failed_request` 或 `failed_validation`**：前者表示请求未能成功完成，后者表示收到了回复但未通过校验。详见[处理失败的行](failures.md)。
- **执行提前停止**：连续 10 行都失败了。见[连续 10 行失败时](run.md#when-ten-rows-fail-in-a-row)。
- **连续执行了两次 `run start --yes`**：`run start` 加上 `--yes` 会跳过保存预览这一步，因此第二次命令会新建一次执行并重新计费。先 `--dry-run` 预览再确认，就能避免这个问题。

完整选项见 [`genmaster run start`](../commands/run.md#genmaster-run-start)、[`genmaster run apply`](../commands/run.md#genmaster-run-apply) 和 [`genmaster run inspect`](../commands/run.md#genmaster-run-inspect)。
