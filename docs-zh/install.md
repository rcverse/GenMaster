# 安装 GenMaster

读完这一页，你就能在电脑上装好 GenMaster，并了解还需要准备什么。运行环境需要 macOS 或 Linux 上的 Python 3.12 及以上版本；在 Windows 上请使用 WSL。

如果你想让 Coding Agent 配合你完成安装和配置，可以从[配合 Coding Agent 使用](how-to/agent.md)开始。

## 安装 {#install}

使用 [uv](https://docs.astral.sh/uv/) 安装：

```bash
uv tool install genmaster
```

也可以用 `pipx install genmaster` 或 `pip install genmaster`。安装完成后验证一下版本：

```bash
genmaster --version
```

你还需要模型服务商的 API Key，或者直接用[本机运行的模型](how-to/local-models.md)（不需要 API Key）。文档中的示例以 Google Gemini 为例；如果要使用 OpenAI 或兼容相同 API 格式的服务，见[接入模型](how-to/provider.md)。

## 开始第一批任务 {#start-your-first-job}

有两种开始方式。

**想先熟悉完整流程**，可以跟着[第一次使用](tutorial.md)操作。它自带 12 篇简短摘要，先用快捷方式拿到前 5 条结果，再带你走一遍六个完整步骤。

**想直接用自己的数据开始**，请在存放 Excel 或 CSV 文件的目录里打开终端，回答 6 个问题：

```bash
genmaster setup
```

它会查找当前目录或上级目录中现有的 `genmaster` 文件夹并复用；如果找不到，就在当前目录新建一个。引导过程会依次询问你的数据文件、提示词、要发送的列、返回格式、模型以及 API Key，提示词也可以在终端里直接输入。在你确认汇总信息之前，它不会保存任何配置，也不会发送任何请求。最后，它会生成前 5 行的预览并打印发送命令，接下来可以按[查看返回结果](how-to/try.md#read-the-responses)继续操作。[命令参考](commands/workspace.md#genmaster-setup)列出了引导过程中的每一个问题。

## 升级 {#upgrade}

```bash
uv tool upgrade genmaster
```

升级不会改动现有的工作区。旧版本创建的执行记录始终可以查看和导出；但如果新版本修改了请求发送规则，GenMaster 会拒绝继续从旧执行记录里发送剩余行，并提示你发起一次新的执行。如果你保存过 Agent Skill，升级后请同步更新，确保两者版本一致，操作方法见[升级之后](commands/workspace.md#after-an-upgrade)。

## 卸载 {#remove}

如果你安装过 Skill，请先[将其移除](commands/workspace.md#remove-the-skill)，然后执行：

```bash
uv tool uninstall genmaster
```

这条命令只卸载程序本身，不会删除工作区。工作区就是一个普通文件夹，直接删掉它就会一并清除保存的数据副本、返回结果以及存放在里面的 API Key。
