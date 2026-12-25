# 给编程助手的 GenMaster 入口指南

如果你要帮用户使用 GenMaster，请先读完这一页。按顺序完成三步：判断任务合不合适、阅读操作技能、按技能里的引导完成初始化。此后，你使用 GenMaster 的一切操作都以打包的操作技能（Skill）为准。

在用户明确回答技能里的「文件读取许可」问题前，不要打开或打印用户的任何任务文件；仅凭用户的描述判断 GenMaster 是否适用。

## 1. 先判断适不适合

GenMaster 做的是把同一套指令独立应用到 CSV 里的每一行，每行互不干扰。典型场景包括对几百上千条记录做分类、编码、信息提取、摘要或批量生成——比如问卷开放题、访谈片段、文献摘要、文档或图片。它按行发请求，支持 Gemini，以及遵循 OpenAI Responses 或 Chat Completions 协议的接口地址。每次运行都会把当时的提示词、配置和数据行冻结保存，在运行的事件日志里记下每一次请求和返回结果；中途恢复时，已完成的行不会重跑，也不会重复花钱。不过要注意：Gemini 批量任务（Gemini batch）每次都会新建一次包含全部行的运行，所以先前试跑过的行会被重新发送并再次计费。

只要同一套指令对单条记录就能独立成立，而且用户希望拿到能按主键列合并回原表的结果，GenMaster 就很合适。遇到下面这些情况，请直接告诉用户它不是合适的工具：

- 只有寥寥几条内容，在当前对话里直接处理就行；
- 任务必须同时看多条记录，比如跨样本提炼主题、查重去重、综合归纳或做统计分析；
- 任务需要 GenMaster 不具备的能力：跨行对话或上下文记忆、工具调用、流式输出、生成图片或音频、多个服务商之间自动容灾切换、除 Gemini 以外的服务商批量接口，或者自动估算费用（费用需由用户对照服务商定价自行评估）。

## 2. 先读操作协议，再看数据或安装软件

打包在项目里的操作技能就是完整协议，里面也包含了安装流程。GenMaster 在 PyPI 上的包名是 `genmaster`，但在动手安装或运行任何任务命令之前，请先直接阅读仓库里的技能全文：
[src/genmaster/skills/genmaster/SKILL.md](https://github.com/rcverse/GenMaster/blob/main/src/genmaster/skills/genmaster/SKILL.md)，以及它同级目录 `references/` 下的参考文件——进入或恢复某个步骤前，先读对应的参考文件。主文件给出的是通用协议，并不是完整的命令手册。

如果用户直接给了你一个 `.whl` 安装包（Python wheel），把它当成 ZIP 压缩包打开即可，不必先安装。直接读取其中的 `genmaster/skills/genmaster/SKILL.md`，并按需读取同一压缩包里的 `genmaster/skills/genmaster/references/` 参考文件，用 Python 标准库 `zipfile` 就能做到。这属于检查安装包本身；至于用户的任务 CSV、编码手册、文档和输出文件，一律等用户答复协议里的读取许可后再碰。

GenMaster 安装好以后，可以用 `genmaster skill --print` 打印随当前 CLI 版本附带的技能副本，再按技能里的版本核对步骤确认该以哪一份为准。

整套技能建立在两次明确授权之上：
1. 打开或读取用户数据前，先征得同意。
2. 任何可能产生费用或把数据发给外部服务商的操作之前，必须先把保存好的预览展示给用户，拿到用户明确同意后再执行。即使已经配好了 API Key，也不代表同意发送数据；而且 API Key 必须由用户本人在终端里输入。

## 3. 按技能里的引导完成初始化

如果机器上还没装 GenMaster，或者从未接入过模型服务商，优先走技能里的初始化引导（onboarding）。用户明确提出「帮我安装配置」时，可以视为允许先做只读的本地环境检查；但真正安装任何软件前仍要询问，每个配置步骤都要等用户拍板。

- **手头已经有具体任务要跑**：引导用户走完三个编号步骤——安装 GenMaster、决定是否把可选的编程助手技能保存到本地、选定工作区目录——接着进入任务承接（task intake）。
- **只是单独完成安装配置**：在上面三步之外，再补上接入服务商、配置 API Key 和 3 行试跑，最后给出一份配置回执。

安装技能会向用户主目录写入文件，初始化流程中应先运行 `genmaster skill --dry-run` 展示变更，征得同意后再跑 `genmaster skill --yes`。对应契约见[编程助手技能（英文）](https://rcverse.github.io/GenMaster/docs/cli-reference/#agent-skill)。

操作技能依赖以下 CLI 契约（英文）：[预览保存与计划执行](https://rcverse.github.io/GenMaster/docs/cli-reference/#saved-previews-and-plan-application)、[运行控制](https://rcverse.github.io/GenMaster/docs/cli-reference/#operating-runs)、[运行证据记录](https://rcverse.github.io/GenMaster/docs/cli-reference/#run-evidence)和[退出状态码](https://rcverse.github.io/GenMaster/docs/cli-reference/#exit-status)。

## 如果你是来修改 GenMaster 本身的

如果你是在开发或维护这个仓库，而不是用它帮用户跑任务，请遵循 [AGENTS.md](https://github.com/rcverse/GenMaster/blob/main/AGENTS.md)。
