# 第一次运行

用一个具体的小任务，亲手走完六个步骤，最后拿到一份整理好的 Excel 工作簿。假设你在做一项系统综述：「咖啡因能提升成年人的认知表现吗？」在逐篇精读全文之前，得先根据标题和摘要初筛一遍，决定哪些文献该纳入。我们把筛选规则写下来，先拿 4 篇摘要试试水、检查返回结果，满意后再把剩下的 8 篇一并跑完。

这 12 篇摘要是虚构的，但本页展示的命令输出全都是真实跑出来的——连的是按预设脚本回复的本地模拟服务，因此不代表任何真实模型的准确度。你连上真实模型后，拿到的回复会有所不同。

> [!IMPORTANT]
> 如果连上真实模型跟着走完全程，会把 12 篇标题和摘要发给你的服务商，并按服务商标准收取 12 次短请求的费用。前面创建项目和生成预览完全免费，不会往外发任何数据。

## 准备示例文件

开始前，请确认你已经[安装好 GenMaster（英文）](https://rcverse.github.io/GenMaster/docs/install/)，手头也有一个 Gemini API Key。新建一个空文件夹，把下面三个文件存进去，然后在终端里切到这个目录。注意别选在已有 `genmaster` 文件夹的目录或它的子目录里，否则 GenMaster 会复用那个工作区。在 GitHub 页面点击 **Download raw file** 即可下载原文件。

| 文件 | 作用 |
|---|---|
| [abstracts.csv](https://github.com/rcverse/GenMaster/blob/main/docs/assets/abstracts.csv) | 12 行数据，包含 `id`、`title` 和 `abstract` 三列。 |
| [screen-v2.txt](https://github.com/rcverse/GenMaster/blob/main/docs/assets/screen-v2.txt) | 提示词：交代要做什么判断，以及按什么标准筛。 |
| [schema.json](https://github.com/rcverse/GenMaster/blob/main/docs/assets/schema.json) | Schema（结构定义）：规定每条回复必须包含筛选结论和理由。 |

最值得细看的是提示词。下面是 `screen-v2.txt` 的全部内容：

```text title="screen-v2.txt"
Screen each study for a systematic review of caffeine and cognitive performance in adults.
Decide include, exclude or maybe, and give a reason of at most eight words.
Include only primary studies of human adults that compare caffeine with a control and measure a cognitive outcome.
Exclude animal studies, reviews, corrections, studies of one person, and studies whose outcome is not cognition.
Answer maybe when the abstract alone cannot settle it.
```

`schema.json` 把 `decision` 严格限定为 `include`、`exclude`、`maybe` 三个取值。如果模型冒出一句 `probably`，它会被直接拦在校验阶段，不会混进你最终的工作簿。

## 或者直接交给编程助手

如果你习惯[配合编程助手使用（英文）](https://rcverse.github.io/GenMaster/docs/how-to/agent/)，本页里的终端命令完全可以让它代劳。直接用大白话交代任务就行：

> 帮我用 screen-v2.txt 和 schema.json 筛选 abstracts.csv，导出工作簿时把原来的 id 列保留下来。咱们先试跑前 4 篇看看效果，再决定要不要继续跑剩下的。

助手在读你的数据前、往外发请求前，都会先停下来征得你的同意。至于判断结果准不准，还是得由你把关——确认跑完其余篇目之前，请先看下文「核对返回结果」一节。

## 1. 准备数据

先建一个项目，把数据复制一份存进去：

```bash
genmaster project create review --data abstracts.csv
```

GenMaster 会在你的文件旁边新建一个 `genmaster` 文件夹。这份数据副本，以及后面所有的配方和运行记录，都会存在这个文件夹里。

## 2. 编写配方

配方就是一份保存下来的任务配置：写清提示词、要发哪些列、用哪个模型、怎么跑。

```bash
genmaster recipe create review v2 --prompt-mode default \
  --prompt-instructions screen-v2.txt --field title --field abstract \
  --structured-output --schema schema.json --api-format gemini \
  --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY --concurrency 2
```

注意 `--field` 里没有列出 `id`，所以 `id` 这一列永远不会被发给模型；但它一直稳稳留在项目里，最后导出时会自动拼回原位。

## 3. 接入模型

配方里已经指定了模型，也用 `--api-key-env` 写明了读取哪个环境变量。如果你的终端环境里本来就配好了 `GEMINI_API_KEY`，这一步可以直接跳过。否则，把 Key 存进项目里：运行下面这条命令，选择 `Store key`，输入你的 Key（屏幕上不会回显），最后在 `Apply API key change?` 处**明确输入 `y` 并回车**——直接按回车默认是「否」，Key 不会保存。切记不要把 Key 写进命令行参数，也不要贴进聊天窗口。

```bash
genmaster project configure review --section api-key
```

## 4. 先试跑几行

先给前 4 行生成一份预览。这一步什么都不会发出去：

```console
$ genmaster run start review --recipe v2 --limit 4 --dry-run
◆ GenMaster · Run Preview

▶ Run
  Sending  4 of 12 rows from source.csv (the first 4)
  Run      v2-production-20261223-175940 (new)

◉ Recipe · v2
  To        gemini · gemini-3.1-flash-lite · http://127.0.0.1:8797
  Key       ✓ GEMINI_API_KEY found in your environment
  Sends     columns title, abstract · no files
  Prompt    system_prompt.txt
  Response  structured output, checked against the schema
  Settings  2 at a time · up to 3 retries
  Request   response_format=json (schema: schema.json), store=false
◆ GenMaster · Dry Run
  Dry run — nothing was executed.
Spending requires the user's approval of this plan. To run exactly this:
genmaster --workspace ~/caffeine-review/genmaster run apply --id 595409038cdc9f45
```

往下走之前，重点看这三行：`Sending` 是准备发送的行数；`To` 是接收数据的服务商和模型（这里连的是本地模拟服务）；`Sends` 是实际会离开你电脑的列。

核对无误后，执行这份预览。把下面的 ID 换成你自己终端里打印出来的计划 ID；加上 `--yes` 表示你同意发出这批数据并承担对应费用。

```bash
genmaster run apply --id 595409038cdc9f45 --yes
```

跑完之后，GenMaster 会汇总结果，并给出这次运行的名称：

```console
◆ GenMaster · Apply Result

▶ Run
  Rows   completed 4 · pending 8
  State  incomplete
  Run    v2-production-20261223-175940
[...]
→ Next steps
  Preview the rows not yet sent
    genmaster run resume review v2-production-20261223-175940 --dry-run
```

状态显示 `incomplete` 是正常的——全部 12 行都归在这次运行名下，还有 8 行待发送。系统生成的运行名有点长，先给它贴个短标签，后面敲命令省事得多：

```bash
genmaster run label review v2-production-20261223-175940 screening
```

### 核对返回结果

把每条结果和对应的摘要摆在一起读一遍：

```console
$ genmaster run inspect review screening --answers
[...]
# How the responses fall
  decision  include 2 · exclude 2

0001  include · Adult RCT with placebo.
      Caffeine and working memory: an RCT
      240 adults received 200 mg of caffeine or a placebo in a double-blind design. Caffein…

0002  exclude · A study of one person.
      Coffee and a PhD: a seven-year self-study (n = 1)
      The author recorded daily coffee intake and pages written from first year to submissi…

0003  exclude · Animal study.
      Espresso and maze performance in rats
      Rats given espresso-equivalent doses completed the maze 12% faster than controls. Two…

0004  include · Adult trial with placebo.
      Caffeine and reaction time (p = 0.051)
      18 adults completed a reaction-time task after caffeine or placebo. Caffeine shortene…

  8 rows have not been sent yet.
```

这里每篇摘要只截了一行预览；想看某一行完整的请求与回复，加上 `--job 0004` 就行。

第 4 篇很值得琢磨一下：这项实验以成年人为对象、对比了咖啡因和安慰剂、测的是反应时，完全符合纳入标准——标准里并没有对统计显著性设门槛。万一模型因为 `p = 0.051` 把它排除了，你就知道提示词里得补一句明确说明。

Schema 已经替你守住了格式底线，保证每条结论都落在三个允许取值里；但结论本身对不对，机器没法替你拍板，这部分始终得由你来把关。

如果试跑发现结果不理想，可以复制一份配方改好提示词，再拿这 4 篇重跑对比。具体做法见[结果不对怎么办（英文）](https://rcverse.github.io/GenMaster/docs/how-to/try/#if-the-responses-are-wrong)。

## 5. 跑完剩余数据

给还在等待的 8 行生成预览：

```console
$ genmaster run resume review screening --scope pending --dry-run
◆ GenMaster · Resume Preview

▶ Resume
  Sending          8 pending rows of v2-production-20261223-175940
                   jobs 0005–0012
  Possibly billed  0 of 8 rows may already have cost money
  Run so far       completed 4 · pending 8
[...]
```

这是一份新的预览，会拿到一个新的计划 ID。前面跑完的 4 篇不会重发。确认后执行：

```bash
genmaster run apply --id 3f2937f06bb57b5f --yes
```

## 6. 导出结果

```bash
genmaster run export review screening
```

```console
◆ GenMaster · Export Result

▣ Export
  Project  review
  Run      v2-production-20261223-175940
  Path     ~/caffeine-review/genmaster/projects/review/runs/v2-production-2026122
           3-175940/exports/v2-production-20261223-175940-export-20261223-175946.xlsx
  Partial  no
  Rows     completed 12
  State    complete
```

导出的工作簿里，你原本的三列后面紧跟着 `decision` 和 `reason`，一行对应一篇论文。可以和[参考导出结果](https://github.com/rcverse/GenMaster/blob/main/docs/assets/screening.xlsx)对照看看。

不妨翻到第 11 篇看一眼：那项实验里所有人喝的都是无咖啡因咖啡，模拟脚本给出的结论是 `maybe`。从格式上看它完全合法，但较真的综述作者八成会直接把它排除。在放心依赖整张结果表之前，抽样细读几条这样的边界案例，始终是机器替不了、必须由你把好的那一关。

这就是每一项任务的完整六步。准备好处理你自己的数据时，从[准备数据（英文）](https://rcverse.github.io/GenMaster/docs/how-to/data/)开始就行。
