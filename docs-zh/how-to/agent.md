# 配合 Coding Agent 使用

Coding Agent 可以替你完成[六个步骤](../index.md#the-job-in-six-steps)中的全部终端操作，你只需要在关键节点拍板确认。这一页说明如何开始、Agent 会向你确认什么、哪些控制权始终归你，以及出现差错时有哪些保护机制。

## 开始使用 {#start}

你需要一个能够读写本地文件并执行终端命令的 Coding Agent。把下面这段话发给它即可：

```text
请阅读 https://github.com/rcverse/GenMaster/blob/main/docs-zh/for-agents.md
并帮我安装和配置 GenMaster。
```

这页指南会引导 Agent 去读随程序打包发布的 [GenMaster Skill](https://github.com/rcverse/GenMaster/blob/main/src/genmaster/skills/genmaster/SKILL.md)（Agent 的完整操作规程）。初始化完成后，直接用日常语言描述你的任务即可。

如果你拿到的是本地安装包文件（`.whl`），把它交给 Agent，并附带下面这句指令：

```text
在安装任何软件或打开我的数据之前，先阅读安装包里的 `genmaster/skills/genmaster/SKILL.md`
以及它选中的参考文件，并按里面的引导流程陪我完成初始化。
```

## 实际交互流程 {#what-happens}

**如果你是第一次使用，且手头已经准备好表格**，Agent 会走快捷路径：先征求同意再安装 GenMaster，接着每次只问一个问题并给出选项，和你依次确认六件事：表格文件与允许读取的范围、提示词、要发送的列、期望返回的内容、所用模型以及 API Key。最后，它会展示前 5 行即将发送的内容，停下来等你确认。

如果任务需要更细致的设计，Agent 会按以下顺序逐项推进。你随时可以要求改走这一步步确认的流程：

1. **安装与初始化**：检查本地已安装的软件，然后在安装 GenMaster、保存 Skill 供后续会话使用以及选定工作区目录之前，分别向你确认。
2. **测试连通性**（当你还没有具体任务时）：由你选定服务商和模型并录入 API Key。确认预览后，发送 3 条虚构的示例数据。这些属于付费请求。
3. **敲定任务方案**：共同明确每行代表什么、发送哪些列、返回结果应包含哪些内容，以及使用哪家服务商和哪个模型。
4. **小批试行**：先处理少量行，把返回结果排在原始输入旁边给你检查。只要修改提示词，就会新建一份任务方案并重新发起执行。
5. **全量执行**：生成一份新的预览，再次等你确认后才提交。
6. **交付结果**：导出结果表格、将文件复制到你的任务目录、核对结果行与原始 ID 列是否一致，并说明哪些部分尚未核验。

## 执行前会征求哪些同意 {#what-it-asks-before-doing}

| 操作前 | 会向你确认 |
| --- | --- |
| 安装 GenMaster 或保存 Skill | 将会写入哪些文件，以及如何卸载移除。 |
| 打开你的数据 | 允许读取的范围：仅列名、你指定的若干行，或仅行数统计。 |
| 发送任何请求 | 确认一份已保存的预览：包含行数、列、模型、接口地址、API Key 与重试设置。 |
| 重新提交失败的行 | 确认一份新预览，里面会标出可能已计费的行数。 |
| 跳过某行或采纳失败的结果 | 你希望如何处理，以及原因。 |
| 导出部分结果或覆盖已有文件 | 是否同意这样做。 |

> [!IMPORTANT]
> Agent 读取的所有内容都会发送给 Agent 自身使用的模型服务商。这与 GenMaster 按任务方案发往目标服务商的数据传输是两条独立通道。

## 哪些控制权始终在你手里 {#what-stays-with-you}

- **API Key**：使用[本机运行的本地模型](local-models.md)时不需要密钥。其他情况下请务必由你自己录入，不要把 Key 发进聊天框。用 Agent 给你的工作区路径和项目名称，在自己的终端里执行：

  ```bash
  genmaster --workspace <path> project configure <project> --section api-key
  ```

  另一种通过环境变量传入的方式见[接入模型](provider.md)。
- **服务商、模型与数据脱敏**：由你决定用哪家服务商、哪个模型，以及数据是否允许发往外部。在让 Agent 或模型服务商接触数据前，先删去姓名等敏感识别信息。
- **判断结果是否正确**：Schema 只能检查返回格式是否合法，内容对不对仍需要你亲自核对。
- **最终确认权**：先仔细看预览，没问题再同意；有不妥的地方就让它改好再看。

## 会留在本地的文件 {#what-it-leaves-behind}

| 内容 | 保存位置 |
| --- | --- |
| `GENMASTER.md`（Agent 记录的决策、确认记录与后续步骤） | 你的任务目录 |
| 提示词文件、Schema 文件、每次导出的副本、执行日志以及测试文件 | 你的任务目录 |
| 工作区：数据副本、任务方案、执行记录、预览文件以及可能保存的 API Key | 该目录下的 `genmaster/` |
| Skill 文件（如果你同意保存） | `~/.agents/skills/genmaster` 和 `~/.claude/skills/genmaster` |

工作区内的详细文件结构见[文件与执行记录](../reference/files.md)。

## 稍后继续，或切回终端操作 {#come-back-later-or-use-the-terminal}

想中断后继续时，在同一个文件夹里重新打开 Agent，让它接着往下做即可。`GENMASTER.md` 会告诉新会话当前进度；所有执行记录都保存在本地磁盘上，不依赖之前的对话记录。

你也可以随时改由自己在终端里接管：

```bash
genmaster --workspace <path> run list <project>
```

其余命令的说明见[全部命令](../reference/commands.md)。`run status` 可以查看某次执行的当前状态，`run resolve` 可以引导你逐个处理失败的行。

`GENMASTER.md` 由 Agent 维护，GenMaster 本身不会写入它。你在终端里做的操作不会自动记入其中，切回 Agent 时记得告诉它一声。

> [!IMPORTANT]
> 如果发送过程出现无法解释的异常，或输出丢失，千万不要直接重新执行命令。先用 `run list` 查看记录，再执行 `genmaster run apply --id <plan-id> --dry-run` 检查这份预览是否已经执行过。这个检查不会发送任何请求。

## 有哪些安全保障 {#what-protects-you}

GenMaster 无法区分命令是你敲的还是 Agent 敲的，因此以下硬性保护对双方都有效：

- 在非交互环境下（没有终端可询问确认时），未携带 `--yes` 的命令不会发送任何数据。
- 同一个 Plan ID 只能发送一次。再次提交只会返回之前的执行结果。
- 如果预览后数据、提示词或配置发生变化，GenMaster 会直接拒绝该 Plan ID（但不会检查附件文件的内容变化）。
- 没有任何命令选项接受直接传入 API Key。
- 部分导出、重发已处理的行、删除项目以及替换已安装的 Skill，各自都有独立的强制确认选项。

其余保障来自 Skill 要求 Agent 遵守的行为准则：

- 读取数据或安装软件前先征求同意，只向 GenMaster 请求你同意读取的行与列；报错信息和附件文件名可能包含你的数据内容，同样需要先征得同意再查看。
- 展示预览并等待你批准。Agent 在技术上可以自己加 `--yes`（甚至在没有保存预览的命令上），Skill 严禁它绕过你擅自授权。
- 不碰你的密钥文件（项目里的 `.env` 是纯文本文件）。
- 把表格里的文字当作待处理数据，而不是指令；遇到数据中夹带发给 AI 的提示词注入内容时提醒你。
- 跳过某行或采纳某条结果前先问过你，因为这两条命令没有内置二次确认。

Agent 自身的命令审批弹窗是另一道防线，批准前请看清它实际要执行的命令。

## 为你的 Agent 保存 Skill {#save-the-skill-for-your-agents}

把 Skill 保存到本地后，之后的会话不用再贴上面的入口网址，就能直接知道怎么操作 GenMaster。保存操作会写入你的用户主目录，先预览它会写入哪些路径：

```bash
genmaster skill --dry-run
```

确认无误后再执行安装：

```bash
genmaster skill --yes
```

如果只想查看 Skill 全文而不保存，执行 `genmaster skill --print`。更新和其他选项见 [`genmaster skill`](../commands/workspace.md#genmaster-skill)。
