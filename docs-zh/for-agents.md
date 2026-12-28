# 给 Coding Agent 的 GenMaster 入口指南

替用户操作 GenMaster 时，请先读完这一页。按顺序做三件事：判断任务是否合适、阅读 Skill（操作规程）、按 Skill 里的引导完成初始化。此后的一切操作都以打包的 Skill 为准。

在用户明确答复 Skill 里的「文件读取许可」前，不要打开或打印用户的任何任务文件；只根据用户描述判断 GenMaster 是否适用。

## 1. 先判断是否合适

GenMaster 把同一套指令独立应用到表格的每一行，每行单独发一次请求。常见用途是在几百上千条记录（问卷回答、访谈片段、文献摘要、文档、图片）上做分类、编码、提取、摘要或生成，支持 Gemini 和遵循 OpenAI Responses 或 Chat Completions 格式的接口。每次执行都会锁定快照，保存当时的 Prompt、配置和数据行，把每次请求和返回结果记入事件日志；断点续跑时，已完成的子任务不会重发或重复计费。注意：Gemini Batch 每次都会新建一次包含全部行的执行记录，之前小批测试过的行会被重新发送并再次计费。

只要同一套指令对单条记录就能独立成立，且用户希望结果能按主键列合并回原表，就适合用 GenMaster。遇到下面这些情况，请直接告诉用户它不合适：

- 数据只有几条，在当前对话里直接处理就行；
- 任务需要同时看多条记录，例如提炼主题、去重、综合归纳或做统计；
- 任务需要 GenMaster 没有的功能：跨行对话或上下文记忆、工具调用、流式输出、图片或音频生成、服务商自动切换、除 Gemini 外的批量接口，或者费用估算（需用户自行核对服务商定价）。

## 2. 先读 Skill，再看数据或安装

打包的 Skill 就是完整操作规程，也涵盖安装流程。GenMaster 在 PyPI 上的包名是 `genmaster`，但在安装或执行任何任务命令之前，请先读取仓库里的 Skill 原文：
[src/genmaster/skills/genmaster/SKILL.md](https://github.com/rcverse/GenMaster/blob/main/src/genmaster/skills/genmaster/SKILL.md)，以及同级 `references/` 目录下的参考文件（进入或恢复某一步之前，先读对应文件）。主文件提供通用规程，并不是完整的命令手册。

如果用户提供的是 `.whl` 安装包（Python wheel），可以直接用标准库 `zipfile` 把它当 ZIP 打开，不必先安装，直接读取里面的 `genmaster/skills/genmaster/SKILL.md` 和需要的 `genmaster/skills/genmaster/references/` 文件。这属于检查安装包本身；用户的任务表格、编码手册、文档和输出文件仍须等用户同意读取后再打开。

安装完成后，`genmaster skill --print` 会打印当前 CLI 版本附带的 Skill 副本，按版本核对规则确认以哪一份为准。

整套 Skill 建立在两次明确授权之上：第一，打开用户数据前先征得同意；第二，发送任何数据或产生费用前，先让用户看到保存好的预览并明确同意。即使已经配好 API Key，也不代表同意发送数据；API Key 必须由用户本人在终端里输入。

## 3. 按 Skill 的引导完成初始化

如果机器上还没安装 GenMaster，或尚未接入服务商，先走 Skill 的初始化流程。用户明确要求安装配置时，可以先做只读的本地软件检查；但真正安装任何软件前仍要询问，每个配置步骤都要等用户决定。

对第一次使用 GenMaster、且手头已有表格的用户，Skill 提供了一条快捷路径：安装后逐一确认 6 个问题，最后停在前 5 行的预览上，由用户决定是否提交。任务需要更细设计时，则引导用户走完三个编号步骤：安装 GenMaster、决定是否保存可选的 Skill、选定工作区目录，然后进入任务承接。单独做初始化配置时，还会加上接入服务商、录入 API Key 和 3 行测试，最后给出配置回执。

安装 Skill 会写入用户主目录，初始化时应先执行 `genmaster skill --dry-run`，征得同意后再执行 `genmaster skill --yes`。对应契约见 [agent skill（英文）](https://rcverse.github.io/GenMaster/docs/cli-reference/#agent-skill)。

Skill 依赖以下 CLI 契约（英文）：[saved previews](https://rcverse.github.io/GenMaster/docs/cli-reference/#saved-previews-and-plan-application)、[operating runs](https://rcverse.github.io/GenMaster/docs/cli-reference/#operating-runs)、[run evidence](https://rcverse.github.io/GenMaster/docs/cli-reference/#run-evidence) 和 [exit status](https://rcverse.github.io/GenMaster/docs/cli-reference/#exit-status)。

## 修改 GenMaster 本身

如果你是在开发或维护这个仓库，而不是替用户完成任务，请遵循 [AGENTS.md](https://github.com/rcverse/GenMaster/blob/main/AGENTS.md)。
