# `genmaster setup`、`workspace` 与 `skill`

工作区是存放各个项目的 `genmaster` 目录。这里介绍的命令负责通过交互式引导建立第一个项目、查看当前使用的是哪个工作区，以及为 Coding Agent 安装或打印操作规程（Skill）。按顺序操作可看[第一次使用](../tutorial.md)和[配合 Coding Agent 使用](../how-to/agent.md)。

全局选项适用于所有 GenMaster 命令。本页命令均不会向外发送数据，也不会产生费用。

## 全局选项 {#global-options}

用于为任意 GenMaster 命令指定工作区、输出格式与交互行为。

<!-- cli: genmaster -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 无。加上 `--install-completion` 时会写入 shell 自动补全文件。 | 是。 |

```text
genmaster [GLOBAL OPTIONS] <command>
```

```bash
genmaster --version
```

| 选项 | 作用 |
| --- | --- |
| `--version` | 打印当前安装的 GenMaster 版本号并退出。 |
| `--workspace <path>` | 指定 GenMaster 工作区目录，即存放 `projects` 子目录的文件夹。 |
| `--output <output>` | 命令输出格式：`human`（人类可读）或 `jsonl`。 可选值：`human`, `jsonl`。 默认值：`human`。 |
| `--no-input` | 禁用交互式提问，但不会自动授予花钱发送或破坏性操作的权限。 |
| `--install-completion` | 为当前 shell 安装命令自动补全。 |
| `--show-completion` | 打印当前 shell 的自动补全脚本，方便手动复制或自定义安装。 |

<!-- /cli -->

**结果。** 后面的子命令会按这些全局设置执行。全局选项必须放在子命令名称前面：

```bash
genmaster --workspace ~/study/genmaster run list review
```

如果放在子命令后面，命令会报错 `No such option` 并以状态码 2 退出。

`--output jsonl` 也会同时启用 `--no-input`。在这两种模式下，GenMaster 不会提出任何交互式问题；因此需要确认权限的命令如果没有传入对应选项（如 `--yes`），就会直接拒绝执行。

`--install-completion` 会在用户主目录写入补全脚本，并可能在 Shell 启动文件里追加一行加载语句。

另见：[在脚本中使用](../how-to/scripts.md)、[输出与退出状态](../reference/output.md)。

### 工作区是如何定位的 {#how-the-workspace-is-found}

工作区是存放所有项目的目录。GenMaster 按以下顺序确定工作区：

1. 如果传入了 `--workspace`，直接使用该路径（目录可以尚未创建）。
2. 否则先检查当前目录，再逐级向上查找父目录。只要某个目录本身名叫 `genmaster` 且里面有 `projects/`，或者它里面包含一个名为 `genmaster` 的子目录（即使为空），就选用该工作区。
3. 如果向上查到根目录都没有找到，就在当前目录下使用 `genmaster`；创建第一个项目时会自动建立该目录。

因为会逐级向上查找，在主目录下放一个 `~/genmaster` 目录即可服务于主目录内的各个子目录。在 macOS 上文件系统默认不区分大小写，因此名为 `GenMaster` 的源码仓库目录也会被匹配到。

## `genmaster setup`

通过依次提出 6 个问题，保存第一个项目及任务方案，并预览前 5 行数据。

<!-- cli: genmaster setup -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 确认后写入项目、方案、项目 `.env` 中的 API Key 以及保存好的预览。 | 否，需要在终端里交互回答问题。 |

```text
genmaster setup
```

```bash
genmaster setup
```

<!-- /cli -->

**结果。** 新建一个项目、一份名为 `default` 的任务方案（同时设为该项目默认方案）、你输入的 API Key（如果提供了），以及针对前 5 行（总行数不足 5 行时为全部行）的预览记录。最后会打印用于发送这几行的 `run apply` 命令。整个 `setup` 过程本身不发送任何数据。

请在存放数据文件的目录中运行它。如果传入了 `--no-input`、`--output jsonl` 或当前没有交互式终端，命令会失败；在非交互场景下，请改用 [`run one-shot`](run.md#genmaster-run-one-shot)，或分别执行 [`project create`](project.md#genmaster-project-create) 与 [`recipe create`](recipe.md#genmaster-recipe-create)。

| 提问 | 回答方式 | 追问情形 |
| --- | --- | --- |
| 1. Where is your data? | 选择当前目录或指定路径的 Excel / CSV 文件，或选择一个文件夹（每个文件作为一行）。 | 有多个有数据的工作表时询问选哪个；文件夹内包含子目录时询问是否递归纳入。 |
| 2. Where is your prompt? | 说明模型如何处理每一行：直接输入、粘贴，或选用文本文件。 | |
| 3. Which columns should the model read? | 至少勾选一列，只有选中的列会发送给模型。 | 输入为文件夹时不问此题，每个文件整体发送。 |
| 4. What should come back? | 选纯文本（Free text），或选结构化输出（按 JSON Schema 文件定义的列返回）。 | 选结构化输出时询问 Schema 文件路径。 |
| 5. Which model should answer? | 选择 Google Gemini、OpenAI、本机运行的模型，或其他兼容 OpenAI 格式的服务。 | 询问模型名称；选本机或第三方服务时询问接口地址、API 格式与密钥变量名；地址不含路径时询问是否补全 `/v1`。 |
| 6. What is your key? | 隐藏输入 API Key，也可留空稍后再配。 | 当前 Shell 已有对应环境变量，或使用本机模型时跳过此题。 |

每个回答确认后都会以分组形式留在屏幕上（例如 Data 或 Model）。不合法的输入会在当前问题处直接提示原因并要求重填。如果 Excel 文件里有隐藏行或隐藏列，`setup` 会在第 1 题后提醒你它们同样会被读入。

接着 `setup` 会展示它自动为你选定的默认值：

| 配置项 | `setup` 的默认取值 |
| --- | --- |
| 项目名称 | 取自你的文件或文件夹名；若已有同名项目，则在后面追加数字编号。 |
| 任务方案 | `default` |
| 并发数 | 5 路并发；本机模型则设为 1。 |
| 思考深度 | 本机模型默认关闭（因为小模型每行先长篇思考会耗时数分钟）；其他服务由模型自行决定。 |
| 自动重试 | 最多 3 次，仅限[安全重试的情形](../reference/statuses.md)。 |
| 单行超时 | 最长等待 120 秒。 |

最后询问 `Save this setup?` 时才会一次性写入文件。在此之前随时按 Ctrl-C 中止都不会留下任何更改。

`setup` 把更进阶的选项留给专用命令：如需自定义模板、随文本附带附件列、调整并发与超时等全部参数，请用 [`recipe configure`](recipe.md#genmaster-recipe-configure)；如需创建空表格或自定义表头列，请用 [`project create`](project.md#genmaster-project-create)。

另见：[第一次使用](../tutorial.md)、[配置任务方案](../how-to/recipe.md)、[获取结构化输出](../how-to/structured-answers.md)、[接入模型](../how-to/provider.md)。

## `genmaster skill`

安装或打印 Skill（供 Coding Agent 遵循的操作规程）。

<!-- cli: genmaster skill -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 将 Skill 写入 Agent 的 skills 目录；加上 `--remove` 时从该目录删除；加上 `--print` 或 `--dry-run` 时无写入。 | 是。 |

```text
genmaster skill [OPTIONS]
```

```bash
genmaster skill
```

| 选项 | 作用 |
| --- | --- |
| `--agent <agent>` | 仅安装给单个 Agent：`claude`（在 `~/.claude/skills` 写入独立副本）或 `agents`（`~/.agents/skills`）。省略时同时写入 `~/.agents/skills` 并在 `~/.claude/skills` 建立符号链接。配合 `--remove` 时指定要从哪个 Agent 移除。 可选值：`claude`, `agents`。 |
| `--print` | 在终端打印包含绝对引用路径的 Skill 全文，不执行安装。 |
| `--remove` | 删除已安装的 Skill：先展示待删除项，且仅删除由 GenMaster 安装的副本或符号链接。 |
| `--force` | 在 `skill` 中允许覆盖或移除与内置版本不同的已安装 Skill；在 `project reset` 和 `project remove` 中授予破坏性操作权限，配合 `--no-input` 时必填。 |
| `--dry-run` | 只预览不真正执行或发送：`skill` 显示将安装/移除哪些文件及差异；`run apply` 重新核对已保存预览或查看它已执行的记录；其余发送命令只保存本地预览，不写入执行记录也不产生费用。 |
| `--yes` | 授予非交互模式下执行所需的确认权限：在 `skill` 中同意安装或移除；在 `run apply` 中确认执行已保存的预览并发送数据；在 `run start`、`run one-shot`、`run resume` 和 `sample run` 中同意向服务商发送请求并承担费用。 |

<!-- /cli -->

**结果。** 不带 `--print` 和 `--remove` 时，写入位置如下：

| 命令 | 写入内容 |
| --- | --- |
| `genmaster skill` | 在 `~/.agents/skills/genmaster` 写入真实副本，并在 `~/.claude/skills/genmaster` 创建指向它的软链接。 |
| `genmaster skill --agent agents` | 仅在 `~/.agents/skills/genmaster` 写入副本。 |
| `genmaster skill --agent claude` | 仅在 `~/.claude/skills/genmaster` 写入真实副本。 |

如果这两个 `skills` 目录本身已有软链接指向彼此，两处实际是同一个目录。此时直接运行 `genmaster skill` 只写入一份副本，并在目标列表里把第二处标为 `same folder`。

执行时会先列出每个目标位置的状态：

| 状态 | 含义 |
| --- | --- |
| `create` | 目标位置为空，或只有一个指向自身的失效链接。 |
| `current` | 已安装的副本与当前版本逐文件一致，或软链接指向正确位置。 |
| `would_replace` | 其他所有情况：版本不一致、里面有改动或额外文件（例如 `.DS_Store`）、需要建软链接的位置却是个目录，或者指向了相对路径。 |

加上 `--dry-run` 只列出上述状态后即结束。只要存在 `would_replace` 目标，不加 `--force` 就会在写入前拒绝操作。安装还必须经过你的确认：在终端里回答确认，或传入 `--yes`（`--force` 不能代替 `--yes`）。如果所有目标都已是 `current`，命令不会提问也不会改动文件。

`--print` 会把 `SKILL.md` 全文输出到屏幕，并把其中指向参考文件的链接改写为已安装包内的绝对路径。该选项不能与其他选项混用，只读取并打印本地内容。

配合 `--output jsonl` 时，`plan` 记录会列出 `targets`（含 `path`、`kind`、`link_to`、`state`），以及 `source`、`version`、`force_required` 和 `same_folder`（两处共用同一目录时提供信息，否则为 `null`）。如果存在版本不同的副本，`installed_version` 会给出它的版本号，否则为 `null`。最终 `result` 记录中每个目标的 `outcome` 为 `installed` 或 `current`；`--print` 则返回 `text` 和 `package_path`。

另见：[配合 Coding Agent 使用](../how-to/agent.md)。

### 升级之后 {#after-an-upgrade}

已安装的 Skill 内带有版本号，因此升级 GenMaster 后旧副本会与新版本不一致，[`genmaster workspace`](#genmaster-workspace) 也会提示这一点。按当初安装时的 `--agent` 参数检查状态：

```bash
genmaster skill --dry-run
```

检查输出类似下面这样（路径已简写，省略部分显示旧副本版本号与当前 GenMaster 版本号）：

```console
$ genmaster skill --dry-run
❯ GenMaster.  ▣ Skill

  The skill would be installed in 1 place. Nothing has been changed.
[...]
▣ Files
  would_replace copy  ~/.agents/skills/genmaster
[...]
  current symlink     ~/.claude/skills/genmaster
  points to           ~/.agents/skills/genmaster
```

> [!WARNING]
> `--force` 会直接删除旧目标且不留备份，你在里面手动修改或新增的文件都会丢失。

确认无误后替换：

```bash
genmaster skill --force --yes
```

### 移除 Skill {#remove-the-skill}

先预览会被删除的文件：

```bash
genmaster skill --remove --dry-run
```

确认后执行移除：

```bash
genmaster skill --remove --yes
```

GenMaster 只会删除由它安装出来的副本或软链接；其他无关文件或目录会标为 `keep` 并保留。如果副本内容与当前版本不一致（例如较早版本或含有你的修改），同样需要加上 `--force` 才能删除。传入 `--agent` 时只删除对应 Agent 的副本及指向它的软链接。卸载 GenMaster 前建议先移除 Skill。

配合 `--output jsonl` 时，各目标的 `state` 为 `remove`、`remove_changed` 或 `keep`，`outcome` 为 `removed` 或 `kept`。

## `genmaster workspace`

显示在当前目录执行命令时会使用哪个工作区。

<!-- cli: genmaster workspace -->

| 发送数据 | 可能产生费用 | 写入内容 | 适合脚本调用 |
| --- | --- | --- | --- |
| 否。 | 否。 | 无。 | 是。 |

```text
genmaster workspace
```

```bash
genmaster workspace
```

<!-- /cli -->

**结果。** 输出工作区路径和包含的项目数量；如果当前目录向上找不到工作区，会提示尚未创建工作区。如果检测到通过 GenMaster 安装的 Skill 与当前 CLI 版本不一致，还会额外显示一行 `Skill` 提示及检查命令。该命令不会新建目录，即使没有工作区也以状态码 0 退出。

```console
$ genmaster workspace
❯ GenMaster.  ▣ Workspace

  The workspace holds 1 project.

  Projects    1
  Folder      ~/caffeine-review/genmaster
```

配合 `--output jsonl` 时输出 `workspace_root`、`exists`、`project_count` 和 `skill_differences`。

另见：[工作区是如何定位的](#how-the-workspace-is-found)、[文件与执行记录](../reference/files.md)。
