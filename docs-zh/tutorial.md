# 第一次使用

拿你自己的 CSV 或 Excel（`.xlsx`）文件，几分钟就能拿到前 5 行结果，然后按六个步骤完成整批任务并导出工作簿。你只需要写一次 Prompt：先提交一小部分做测试，检查返回结果，满意后再完成其余行。

> [!IMPORTANT]
> 连接托管模型时，GenMaster 会把选中的行发给服务商，并按服务商定价计费。初始化、创建项目和预览都是免费的，不会发出请求。[本地模型（英文）](https://rcverse.github.io/GenMaster/docs/how-to/local-models/)不需要 API Key，也不会产生费用。

本页里的终端输出块是真实录制结果，来自一份包含 12 行数据的示例项目，连接的是按预设脚本回复的本地测试服务。你实际看到的名称、ID、数量和回复会有所不同。

## 从你自己的文件开始

开始前确认已[安装 GenMaster（英文）](https://rcverse.github.io/GenMaster/docs/install/)，并准备好 Gemini API Key、OpenAI 兼容接口的 API Key，或[本地模型（英文）](https://rcverse.github.io/GenMaster/docs/how-to/local-models/)。把 CSV 或 Excel 文件放进一个新文件夹，在终端里切换到这个目录。确保当前目录和上级目录里没有现成的 `genmaster` 文件夹，否则 GenMaster 会复用它。

表格第一行需要是不重复的列名，最好保留一列 ID，方便之后把结果关联回其他数据。

### 手头暂时没有文件？

如果只想先体验流程、不想动真实数据，直接粘贴下面命令，在当前目录生成一个 3 行示例表格和一份简短 Prompt（不需要下载文件）：

```bash
cat <<'EOF' > sample.csv
id,title,text
1,Working memory and caffeine,"240 adults received 200 mg of caffeine or a placebo in a double-blind trial."
2,Coffee self-study,"The author recorded daily coffee intake and pages written over seven years (n = 1)."
3,Caffeine in rats,"Rats given espresso-equivalent doses completed a maze 12% faster than controls."
EOF

cat <<'EOF' > prompt.txt
Classify each row for a review of caffeine and cognitive performance in adults.
Reply with include, exclude or maybe, and give a short reason.
EOF
```

## 或者交给 Coding Agent

如果[配合 Coding Agent 使用（英文）](https://rcverse.github.io/GenMaster/docs/how-to/agent/)，可以让它替你执行本页的终端命令。直接这样说就行：

> 帮我用 `<prompt.txt>`（如果有的话再带上 `<schema.json>`）处理 `<file.csv>`，导出时保留 ID 列。咱们先测试前几行，确认效果后再决定要不要继续。

Agent 会在读数据前和发请求前停下来等你确认。判断结果是否正确依然需要你来把关，批准其余行之前请先看下文「[检查返回结果](#检查返回结果)」。

## 快捷方式

`genmaster setup` 会问 6 个问题，最后生成前 5 行的预览：

```bash
genmaster setup
```

| 提问 | 回答 |
| --- | --- |
| Where is your data? | 你的 CSV 或 `.xlsx` 文件（例如 `sample.csv`） |
| Where is your prompt? | 选 `Use a text file` 后填入 Prompt 文件（例如 `prompt.txt`），或直接输入 |
| Which columns should the model read? | 用空格勾选要发送的列，再按 Enter |
| What should come back? | `Free text`，或 `Structured output` 并指定 JSON Schema 文件 |
| Which model should answer? | `Google Gemini` 后按 Enter 接受默认模型；或选 `A model on this computer`，接受 Ollama 地址后输入模型名 |
| What is your key? | 粘贴 API Key（隐藏输入，只存在当前项目中）。本地模型不问这一题 |

每题回答完都会留在屏幕上，最后汇总你的选择。确认后 GenMaster 会保存配置并显示预览，结尾类似这样（12 行示例的真实输出）：

```console
$ genmaster setup
[...]
▤ Data
  Rows        the first 5 of 12, from source.csv
[...]
✓ Saved. Nothing has been sent.

→ Send these 5 rows
  To send these 5 rows to Google Gemini, run this. Your provider may charge for them.
[...]
```

最后一行就是提交这 5 行的命令，直接从你自己的终端复制即可，执行前还会再确认一次。完成后，它会打印查看结果的命令：

```console
→ Next
  Read the responses
    genmaster run inspect abstracts default-production-20261227-063549 --answers
  Preview the rows not yet sent
    genmaster run resume abstracts default-production-20261227-063549 --dry-run
```

对照原数据检查这 5 条结果（方法见下文[检查返回结果](#检查返回结果)）。上面两条命令和 [`run export`（英文）](https://rcverse.github.io/GenMaster/docs/how-to/export/)就能带你完成其余步骤。

如果想用一条命令建好项目、运行配方并生成预览，可以用 `run one-shot`（它从环境变量读取 API Key）：

```bash
genmaster run one-shot --data <file.csv> --recipe-name <recipe> --prompt-mode default \
  --prompt-instructions <prompt.txt> --field <column> \
  --structured-output --schema <schema.json> --api-key-env GEMINI_API_KEY --limit 5 --dry-run
```

需要发送多列时重复 `--field <column>`；只需要纯文本时去掉 `--structured-output --schema <schema.json>`。`--dry-run` 会保存预览并打印确认执行的命令。

## 六个步骤

下面用六条命令逐步完成同样的事。需要维护多份运行配方（简称 **配方**）、做对照实验，或只调整其中一个环节时，用这种方式最合适。

## 1. 准备数据

项目会保存一份自己的数据副本：

```bash
genmaster project create <project> --data <file.csv>
```

GenMaster 会在当前目录创建 `genmaster` 文件夹，存放数据副本和后续所有记录。

## 2. 配置运行配方

运行配方保存了 Prompt、要发送的列、模型和执行参数：

```bash
genmaster recipe create <project> <recipe> --prompt-mode default \
  --prompt-instructions <prompt.txt> --field <column> \
  --structured-output --schema <schema.json> --api-format gemini \
  --model <model> --api-key-env GEMINI_API_KEY --concurrency 2
```

没有传给 `--field` 的列（例如 `id`）不会被发送，但会留在项目里，并在导出时写回表格。只需要纯文本时，去掉 `--structured-output` 和 `--schema <schema.json>`。

## 3. 接入模型

如果使用本地模型，在第 2 步按[本地模型设置（英文）](https://rcverse.github.io/GenMaster/docs/how-to/local-models/#set-up-genmaster-for-it)填写并跳过本步。

配方里写明了模型，以及存放 API Key 的环境变量名 `--api-key-env`。如果 shell 里已经导出 `GEMINI_API_KEY`，直接下一步；否则用下面命令把它存进项目。操作时选择 `Store key`，隐藏输入 Key，然后**对 `Apply API key change?` 回答 yes**（直接按 Enter 等于否，不会保存）。不要把 API Key 写进命令或粘贴到聊天记录里。

```bash
genmaster project configure <project> --section api-key
```

## 4. 先小批测试

先预览前 4 行。这一步不会发送任何数据（下面展示连接本地测试服务的示例输出）：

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

第一句说明即将发送几行、发往哪里。继续前检查三行：`Rows` 是要发送的行，`Sends` 是会离开本机的列，`To` 是接收的服务和模型（示例里是本地测试服务）。

核对无误后，用预览打印的 Plan ID 确认执行。`--yes` 表示你同意发送数据并承担费用：

```bash
genmaster run apply --id <plan-id> --yes
```

完成后会打印结果和这次执行记录的名称：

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

此时状态是 `incomplete`，这是正常的：所有行都属于这次执行，其余行还在等待。执行名比较长，可以给它加个短标签，后续命令直接用标签引用：

```bash
genmaster run label <project> <run> <label>
```

### 检查返回结果

对照原始行检查每条回复：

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

长文本在这里只显示一行。想看某一行的完整内容和回复，加上 `--job <job>`（例如 `--job 0004`）。

在这个示例里，第 4 行最值得注意：这项试验符合成人、对照、认知指标的标准，标准里并没有限制统计学显著性。如果模型因为 p 值把它排除了，就说明 Prompt 需要补充这方面的说明。

Schema 只能校验回复格式符合要求，无法判断结论对不对，这一步需要你来确认。如果发现回复有误，在配方副本里修改 Prompt，再用同样的几行测试。详见[回复不对时怎么办（英文）](https://rcverse.github.io/GenMaster/docs/how-to/try/#if-the-responses-are-wrong)。

## 5. 完成其余数据

预览剩余的待发送行：

```bash
genmaster run resume <project> <run> --scope pending --dry-run
```

示例输出：

```console
$ genmaster run resume review screening --scope pending --dry-run
❯ GenMaster.  ▶ Resume preview

  8 rows would be sent to 127.0.0.1:8797. Nothing new has been sent.

▤ Data
  Rows             8 pending rows
                   jobs 0005–0012
[...]
▶ Run
  Name             v2-production-20261223-175940
  Possibly billed  0 of 8 rows may already have cost money
  Run so far       ✓ completed 4   ○ pending 8
[...]
```

这是一份新的预览，带新的 Plan ID，已经完成的子任务不会重发。确认执行：

```bash
genmaster run apply --id <plan-id> --yes
```

## 6. 导出结果

```bash
genmaster run export <project> <run>
```

示例输出：

```console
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

导出的工作簿包含你的原始列，后面接上 `response_text`（或 Schema 里的每个字段）。最后一列 `genmaster_status` 会标记每行的状态，完成的行显示 `completed`。

打开文件再抽查几条前面没看过的行。格式合法的回复仍可能和你的判断标准不一致，在正式采用整批结果前做抽查是关键一步。

以上就是完整的六个步骤。关于整理表格、Excel 文件或文件夹输入的更多细节，见[准备数据（英文）](https://rcverse.github.io/GenMaster/docs/how-to/data/)。
