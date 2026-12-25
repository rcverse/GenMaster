<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/rcverse/GenMaster/v0.3.0/docs/assets/banner-dark.png">
  <img alt="GenMaster：不用再写脚本，批量跑大模型任务。一张文献标题表，每行旁都添上了筛选结论和理由。" src="https://raw.githubusercontent.com/rcverse/GenMaster/v0.3.0/docs/assets/banner-light.png">
</picture>

[English](README.md) · **简体中文**

# GenMaster

一个 Python 命令行工具，用同一套大模型指令批量处理 CSV 里的每一行，或整个文件夹里的每个文件。花钱前先看预览，返回结果自动校验，每一次请求和回复都清清楚楚留在你自己的硬盘里。

[![PyPI version](https://img.shields.io/pypi/v/genmaster)](https://pypi.org/project/genmaster/)
[![Python versions](https://img.shields.io/pypi/pyversions/genmaster)](https://pypi.org/project/genmaster/)
[![CI](https://github.com/rcverse/GenMaster/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/rcverse/GenMaster/actions/workflows/ci.yml)
[![Licence](https://img.shields.io/pypi/l/genmaster?label=licence)](https://github.com/rcverse/GenMaster/blob/main/LICENSE)

[中文首页](https://rcverse.github.io/GenMaster/zh/) |
[中文文档](https://rcverse.github.io/GenMaster/zh/docs/) |
[第一次运行](https://rcverse.github.io/GenMaster/zh/docs/tutorial/) |
[全部命令（英文）](https://rcverse.github.io/GenMaster/docs/reference/commands/) |
[通过编程助手配置](#通过编程助手)

只要是「针对几百上千条互不相关的记录，逐条问同一个问题」的活，都适合交给它——比如文献初筛、问卷开放题编码、工单分类，或是从一堆 PDF 里逐份提取信息。

## 安装

GenMaster 需要 Python 3.12 及以上版本，支持 macOS、Linux，以及 Windows 下的 WSL。你只需自备一个 Gemini、OpenAI 或兼容接口的 API Key。

### 在终端里使用

```bash
uv tool install genmaster    # 或者用：pipx install genmaster
genmaster setup              # 交互式引导你填好数据、提示词、要发送的列和 Key，全程不发任何请求
```

### 通过编程助手

GenMaster 自带一份面向编程助手的「技能（Skill）」，教它按规矩跑完整个流程，而且在读取你的数据或往外发任何请求之前，都必须先征得你同意。把下面这段话直接发给你的编程助手就行：

```text
请阅读 https://github.com/rcverse/GenMaster/blob/main/docs-zh/for-agents.md
并帮我安装和配置 GenMaster。
```

## 快速示例

假设你正在做「咖啡因与认知表现」的系统综述，手头有 12 篇文献摘要，想筛出符合条件的文章。先新建一个项目，再创建一份配方，写清楚提示词、要发送哪些列、返回格式以及所选模型：

```bash
genmaster project create review --data abstracts.csv
genmaster recipe create review v2 --prompt-mode default \
  --prompt-instructions screen-v2.txt --field title --field abstract \
  --structured-output --schema schema.json --api-format gemini \
  --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY --concurrency 2
```

先预览前 4 行。这一步不会发任何请求，也不花钱：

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
[...]
genmaster --workspace ~/caffeine-review/genmaster run apply --id 595409038cdc9f45
```

确认无误后执行这份预览，抽查前 4 篇的返回结果，满意了再继续跑完剩下的 8 行并导出表格：

```bash
genmaster run apply --id 595409038cdc9f45 --yes
genmaster run inspect review v2-production-20261223-175940 --answers
genmaster run resume review v2-production-20261223-175940 --scope pending --dry-run
genmaster run apply --id 3f2937f06bb57b5f --yes
genmaster run export review v2-production-20261223-175940
```

导出的工作簿保留了你原本的数据列，后面紧跟着 Schema 里定义的各个字段。下面节选了 12 行中的 4 行（省略了摘要正文）：

| id | title | decision | reason |
|---|---|---|---|
| 1 | Caffeine and working memory: an RCT | include | Adult RCT with placebo. |
| 2 | Coffee and a PhD: a seven-year self-study (n = 1) | exclude | A study of one person. |
| 3 | Espresso and maze performance in rats | exclude | Animal study. |
| 11 | Thinking you had coffee | maybe | Nobody actually had caffeine. |

这 12 篇摘要是虚构的，但命令输出是真实跑出来的——连的是按预设脚本回复的本地模拟服务，所以不代表任何真实模型的准确度。文档里的[第一次运行](https://rcverse.github.io/GenMaster/zh/docs/tutorial/)提供了完整示例文件和每一步说明。

## 它是怎么工作的

**把配置存成配方。** 提示词、要发哪些列、用哪个模型、怎么跑，全以普通文件保存在项目目录里。想换一种写法或换个模型，只需另存一份配方，在同一个样本集上把两份配方[并排对比](https://rcverse.github.io/GenMaster/docs/how-to/compare/)（英文），结果直接落在同一张工作簿里。

**先预览，再花钱。** 加上 `--dry-run`，GenMaster 会列出这次要发多少行、发哪几列、发往哪个服务商、用什么参数，并给出一个计划 ID。只有执行这个 ID，请求才会真正发出。如果中途 CSV、提示词或配置变了，GenMaster 会直接拒绝执行（附件文件除外，因为附件是在发送时实时读取的）。同一个计划 ID 跑两遍，也绝不会重复发送。

**不怕中途打断。** 请求按你设定的并发数发出；哪怕中途按了 Ctrl-C 或突然断电，跑完的行照样稳稳记着，回头接着跑剩下的就行。只有确定请求根本没离开本机，或是服务商返回了 `429`、带重试时间的 `503` 时，GenMaster 才会自动重试。遇到超时等拿不准是否已经扣费的失败，它会停下来等[你做决定](https://rcverse.github.io/GenMaster/docs/how-to/failures/)（英文）。

**所有东西都在本地硬盘上。** 每次运行都会把当时的配方和数据行冻结一份副本，并把每一次请求、返回和决策按时间追加写入 `events.jsonl`。没有数据库，不用注册账号，也不经过任何中转服务器。

## 支持的能力

| 能力 | 支持范围 |
|---|---|
| API 格式 | `gemini`、`openai-responses` 和 `openai-chat`，支持 Google、OpenAI 以及任何遵循这些协议的服务商 |
| 输入方式 | CSV 表格，或整个文件夹（一个文件对应一行）；每行都可附带 PDF、图片、音频等服务商支持的附件 |
| 返回格式 | 纯文本，或按你提供的 JSON Schema 校验的结构化输出 |
| 执行方式 | 本地并发请求，或 Google 的异步批量任务（Gemini batch） |
| 导出格式 | Excel（`.xlsx`）、CSV 和 JSON Lines |
| 自动化支持 | 全流程支持无交互参数，输出 JSON Lines，方便脚本和编程助手直接调用 |

## 能力边界

- 每次请求只看一行数据。GenMaster 不能跨行归纳主题、去重，也没法把两行放一起比较。
- Schema 只校验返回格式合不合规，不管内容对不对——抽样检查质量这件事始终要人来把关。
- 不估算费用，只如实记录服务商返回的 token 用量。
- 不支持多轮对话、工具调用、图片或音频生成，也不支持不同服务商之间自动切换兜底。
- 工作区里的数据和返回结果均以明文保存，请妥善保管本地目录，注意隐私。

关于具体发出什么数据、哪些情况会计费以及重试边界，详见[数据、费用与边界（英文）](https://rcverse.github.io/GenMaster/docs/data-and-cost/)。

## 文档导航

- 新手起步：[安装指南（英文）](https://rcverse.github.io/GenMaster/docs/install/)，然后跟着跑一遍[第一次运行](https://rcverse.github.io/GenMaster/zh/docs/tutorial/)。
- 按六步走完一项任务：[准备数据（英文）](https://rcverse.github.io/GenMaster/docs/how-to/data/)、[编写配方（英文）](https://rcverse.github.io/GenMaster/docs/how-to/recipe/)、[接入模型（英文）](https://rcverse.github.io/GenMaster/docs/how-to/provider/)、[先试跑几行（英文）](https://rcverse.github.io/GenMaster/docs/how-to/try/)、[跑完剩余数据（英文）](https://rcverse.github.io/GenMaster/docs/how-to/run/)、[导出结果（英文）](https://rcverse.github.io/GenMaster/docs/how-to/export/)。
- 了解设计逻辑：[GenMaster 的工作原理](https://rcverse.github.io/GenMaster/zh/docs/concepts/)，以及[术语表](https://rcverse.github.io/GenMaster/zh/docs/reference/glossary/)。
- 随用随查（英文）：[全部命令](https://rcverse.github.io/GenMaster/docs/reference/commands/)、[全部选项](https://rcverse.github.io/GenMaster/docs/reference/options/)、[配置项](https://rcverse.github.io/GenMaster/docs/reference/settings/)、[状态与重试](https://rcverse.github.io/GenMaster/docs/reference/statuses/)、[文件与运行记录](https://rcverse.github.io/GenMaster/docs/reference/files/)、[报错与排查](https://rcverse.github.io/GenMaster/docs/reference/errors/)。

## 参与开发

GenMaster 目前处于 Beta 阶段。拉取仓库后可在本地运行检查：

```bash
uv sync
uv run pytest
uv run ruff check
uv run pyright
```

测试套件不会发起任何付费模型调用。代码架构与变更规范见 [AGENTS.md](https://github.com/rcverse/GenMaster/blob/main/AGENTS.md)，遇到问题欢迎在 [Issues](https://github.com/rcverse/GenMaster/issues) 反馈。

本项目基于 [MIT 许可证](https://github.com/rcverse/GenMaster/blob/main/LICENSE)开源。
