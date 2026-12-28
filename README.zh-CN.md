<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/rcverse/GenMaster/v0.3.0/docs/assets/banner-dark.png">
  <img alt="GenMaster：批量 LLM 任务，不用再写脚本。一张文献标题表，每行旁都添上了筛选结论和理由。" src="https://raw.githubusercontent.com/rcverse/GenMaster/v0.3.0/docs/assets/banner-light.png">
</picture>

[English](README.md) · **简体中文**

# GenMaster

GenMaster 是一个 Python 命令行工具，用来把同一个 LLM 任务批量应用到 Excel 或 CSV 表格的每一行，或者文件夹里的每个文件。发送前先看预览，确认后再扣费；每一行最后都会带着返回结果，或者没有结果的原因。

[![PyPI version](https://img.shields.io/pypi/v/genmaster)](https://pypi.org/project/genmaster/)
[![Python versions](https://img.shields.io/pypi/pyversions/genmaster)](https://pypi.org/project/genmaster/)
[![CI](https://github.com/rcverse/GenMaster/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/rcverse/GenMaster/actions/workflows/ci.yml)
[![Licence](https://img.shields.io/pypi/l/genmaster?label=licence)](https://github.com/rcverse/GenMaster/blob/main/LICENSE)

[中文首页](https://rcverse.github.io/GenMaster/zh/) |
[中文文档](https://rcverse.github.io/GenMaster/zh/docs/) |
[第一次使用](https://rcverse.github.io/GenMaster/zh/docs/tutorial/) |
[全部命令（英文）](https://rcverse.github.io/GenMaster/docs/reference/commands/) |
[交给 Coding Agent](#通过-coding-agent)

它适合几百上千条互不相关的记录、每条问同一个问题的任务：比如初筛文献、给问卷开放题编码、给工单分类，或者从一批 PDF 里提取字段。

## 安装

GenMaster 需要 Python 3.12 及以上版本，支持 macOS、Linux，以及 Windows 下的 WSL。自备 Gemini、OpenAI 或兼容接口的 API Key 即可；也可以用[本地模型（英文）](https://rcverse.github.io/GenMaster/docs/how-to/local-models/)，不需要 API Key。

### 在终端里使用

```bash
uv tool install genmaster    # 或使用：pipx install genmaster
genmaster setup              # 回答 6 个问题，生成前 5 行的预览
```

`setup` 会依次询问你的表格、Prompt、要发送的列、返回格式、所选模型和 API Key。它不会发送任何请求，最后会打印真正提交这 5 行的命令。

如果想用一条命令完成全部配置，可以用 `run one-shot`。下面命令先生成前 5 行的预览，并打印确认执行的命令：

```bash
genmaster run one-shot --data <file.csv> --recipe-name <recipe> --prompt-mode default \
  --prompt-instructions <prompt.txt> --field <column> \
  --api-key-env GEMINI_API_KEY --limit 5 --dry-run
```

### 通过 Coding Agent

GenMaster 自带一份给 Coding Agent 用的 Skill（操作规程），要求 Agent 在读你的数据或发请求之前先征得同意。把这段话直接发给你的 Agent 就行：

```text
请阅读 https://github.com/rcverse/GenMaster/blob/main/docs-zh/for-agents.md
并帮我安装和配置 GenMaster。
```

### 为什么不直接问 Agent？

只有十条数据，直接让 Agent 处理就行。有几百条时，它要么得在一个很长的对话里一次读完，要么就得再给你写一份临时脚本。用 GenMaster，每一行都用同一个 Prompt 单独发请求；发送前先看预览，不会漏行，中途停止后已完成的行也不会重复发送。你还可以让 Agent 替你操作 GenMaster，同时保留对话上下文。

## 分步示例

`setup` 会自动建好项目和运行配方（简称 **配方**）。如果需要维护多份配方，也可以分步创建。下面以「咖啡因与认知表现」综述的 12 篇文献摘要为例，先建项目，再建配方：

```bash
genmaster project create review --data abstracts.csv
genmaster recipe create review v2 --prompt-mode default \
  --prompt-instructions screen-v2.txt --field title --field abstract \
  --structured-output --schema schema.json --api-format gemini \
  --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY --concurrency 2
```

先预览前 4 行。这一步不会发送数据：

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

确认执行这份预览，抽查前 4 行的返回结果，然后继续提交剩下的 8 行并导出：

```bash
genmaster run apply --id 595409038cdc9f45 --yes
genmaster run inspect review v2-production-20261223-175940 --answers
genmaster run resume review v2-production-20261223-175940 --scope pending --dry-run
genmaster run apply --id 3f2937f06bb57b5f --yes
genmaster run export review v2-production-20261223-175940
```

导出的工作簿保留你的原始列，后面接上 Schema 里定义的字段和状态列。下面节选 12 行中的 4 行（省略摘要正文和状态列）：

| id | title | decision | reason |
| --- | --- | --- | --- |
| 1 | Caffeine and working memory: an RCT | include | Adult RCT with placebo. |
| 2 | Coffee and a PhD: a seven-year self-study (n = 1) | exclude | A study of one person. |
| 3 | Espresso and maze performance in rats | exclude | Animal study. |
| 11 | Thinking you had coffee | maybe | Nobody actually had caffeine. |

摘要是虚构的；终端输出是连接本地测试服务实际录制的，不代表任何真实模型的准确度。你可以直接用自己的 CSV 或 Excel 文件跟着[第一次使用](https://rcverse.github.io/GenMaster/zh/docs/tutorial/)走一遍。

## 工作机制

**运行配方就是保存下来的配置。** 它以普通文件存放在项目里，包含 Prompt、要发送的列、模型和参数。想换一种写法或模型时，新建第二份配方，在同一个测试集上[做对照实验（英文）](https://rcverse.github.io/GenMaster/docs/how-to/compare/)，并排导出对比表。

**先预览，确认后再扣费。** `--dry-run` 会列出要发送的行数、字段、目标服务和参数，并打印一个 Plan ID。提交这个 Plan ID 才会真正发送。如果中间改动了 CSV、Prompt 或配置，GenMaster 会直接拒绝；附件文件是例外，因为它们在实际发送时才读取。同一个 Plan ID 提交两次也不会重复发送。

**中断后也能断点续跑。** 请求按设定的并发数发出。按下 Ctrl-C 或断电后，已完成的子任务会保留下来，之后可以断点续跑其余行。GenMaster 只会在请求确实没有离开本机、服务商返回 `429`，或返回带重试间隔的 `503` 时自动重试。遇到超时或连接中断，不会自己重试，以免造成重复计费；这类子任务会标成 `possibly_billed`（可能已计费），你可以用 `run resume --dry-run` 查看计数、用 `run inspect --job <job>` 查看调用记录，再决定是否重新提交。详见[处理失败行（英文）](https://rcverse.github.io/GenMaster/docs/how-to/failures/)。

**一切都在本地硬盘里。** 每次执行都会锁定快照，保存当时的配方和 CSV 数据行，并把每次请求、返回结果和人工决定追加写进 `events.jsonl`。没有数据库、账号或中转服务器。

## 支持能力

| 能力 | 选项 |
| --- | --- |
| API 格式 | `gemini`、`openai-responses`、`openai-chat`，适用于 Google、OpenAI 以及文档声明兼容这些格式的服务 |
| 输入 | Excel（`.xlsx`）、CSV，或每文件一行的文件夹；每行也可附带 PDF、图片、音频等服务商支持的文件 |
| 返回格式 | 纯文本，或按 JSON Schema 校验的结构化 JSON |
| 执行方式 | 并发请求，或 Google 的 Gemini Batch 异步批量服务 |
| 导出格式 | Excel、CSV 和 JSONL |
| 自动化 | 所有步骤都支持无交互模式，并可输出 JSONL 供脚本和 Agent 解析 |

## 边界与限制

- 每次请求只包含一行数据。GenMaster 无法跨行归纳主题、去重，或把一行和另一行作比较。
- 它只校验返回结果的格式，不判断内容对错，请自行抽查。
- 它不估算费用，只记录服务商返回的 token 用量。
- 不支持多轮对话、工具调用、图片或音频生成，也不支持自动切换服务商。
- 工作区里的原始数据和返回结果是明文存储的，请注意保管目录权限。

具体发送哪些数据、哪些情况会计费、哪些情况会自动重试，见[数据、费用与限制（英文）](https://rcverse.github.io/GenMaster/docs/data-and-cost/)。

## 文档导航

- 从[安装（英文）](https://rcverse.github.io/GenMaster/docs/install/)和[第一次使用](https://rcverse.github.io/GenMaster/zh/docs/tutorial/)开始。
- 六步流程（英文）：[准备数据](https://rcverse.github.io/GenMaster/docs/how-to/data/)、[配置配方](https://rcverse.github.io/GenMaster/docs/how-to/recipe/)、[接入模型](https://rcverse.github.io/GenMaster/docs/how-to/provider/)、[小批测试](https://rcverse.github.io/GenMaster/docs/how-to/try/)、[完成其余数据](https://rcverse.github.io/GenMaster/docs/how-to/run/)、[导出结果](https://rcverse.github.io/GenMaster/docs/how-to/export/)。
- 理解[工作原理](https://rcverse.github.io/GenMaster/zh/docs/concepts/)，查阅[术语表](https://rcverse.github.io/GenMaster/zh/docs/reference/glossary/)。
- 速查手册（英文）：[全部命令](https://rcverse.github.io/GenMaster/docs/reference/commands/)、[全部选项](https://rcverse.github.io/GenMaster/docs/reference/options/)、[配置项](https://rcverse.github.io/GenMaster/docs/reference/settings/)、[状态与重试](https://rcverse.github.io/GenMaster/docs/reference/statuses/)、[文件结构](https://rcverse.github.io/GenMaster/docs/reference/files/)、[报错与排查](https://rcverse.github.io/GenMaster/docs/reference/errors/)。

## 本地开发

GenMaster 目前处于 beta 阶段。在仓库目录下：

```bash
uv sync
uv run pytest
uv run ruff check
uv run pyright
```

测试不会调用真实付费模型。架构和协作规则见 [AGENTS.md](https://github.com/rcverse/GenMaster/blob/main/AGENTS.md)。遇到问题请在 [Issues](https://github.com/rcverse/GenMaster/issues) 提交反馈。

本项目基于 [MIT 许可证](https://github.com/rcverse/GenMaster/blob/main/LICENSE) 开源。
