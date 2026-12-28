# GenMaster 文档

GenMaster 用 LLM 对数据里的每一行单独执行同一个任务，再把返回结果放回原数据旁边。常见场景包括文献初筛、问卷开放题编码、工单分类和文档信息提取。

> [!NOTE]
> 入门、工作原理和术语表已提供简体中文；标有「（英文）」的操作指南与参考手册正在翻译中，目前指向英文文档站。

## 六步完成一批任务

每批任务都按同样六个步骤推进，每步对应一条主命令，产出一个明确结果。

| 步骤 | 主命令 | 这一步会得到 |
| --- | --- | --- |
| [1. 准备数据（英文）](https://rcverse.github.io/GenMaster/docs/how-to/data/) | [`project create`](https://rcverse.github.io/GenMaster/docs/commands/project/#genmaster-project-create)（英文） | 项目目录，以及导入的数据副本。 |
| [2. 配置运行配方（英文）](https://rcverse.github.io/GenMaster/docs/how-to/recipe/) | [`recipe create`](https://rcverse.github.io/GenMaster/docs/commands/recipe/#genmaster-recipe-create)（英文） | 运行配方：Prompt、要发送的列、模型和参数。 |
| [3. 接入模型（英文）](https://rcverse.github.io/GenMaster/docs/how-to/provider/) | [`project configure`](https://rcverse.github.io/GenMaster/docs/commands/project/#genmaster-project-configure)（英文） | 配方可用的 API Key。 |
| [4. 先小批测试（英文）](https://rcverse.github.io/GenMaster/docs/how-to/try/) | [`run start --dry-run`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-start)，再 [`run apply`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-apply)（英文） | 一份包含少量结果的执行记录，方便先抽查质量。 |
| [5. 完成其余数据（英文）](https://rcverse.github.io/GenMaster/docs/how-to/run/) | [`run resume --dry-run`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-resume)，再 [`run apply`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-apply)（英文） | 断点续跑后的同一次执行记录，全部完成。 |
| [6. 导出结果（英文）](https://rcverse.github.io/GenMaster/docs/how-to/export/) | [`run export`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-export)（英文） | 带着模型回复的新表格。 |

每条命令前加上 `genmaster` 即可。[`genmaster setup`](https://rcverse.github.io/GenMaster/docs/commands/workspace/#genmaster-setup)（英文）通过 6 个问题自动完成第 1 到第 3 步，并预览第 4 步。`--dry-run` 生成预览，`run apply` 确认执行。

**未经你确认，什么都不会发出。** 在发送任何数据前，预览会列出将要发送的行、字段和目标服务商。预览不发请求，不产生费用。

**每一行都有完整记录。** 请求内容、返回结果和报错信息都以明文文件保存在你自己的硬盘里。

## 从这里开始

- 先[安装 GenMaster（英文）](https://rcverse.github.io/GenMaster/docs/install/)，再用你自己的 CSV 或 Excel 文件（或内联的 3 行示例）跟着[第一次使用](tutorial.md)走一遍：小批测试、抽查结果、完成其余行并导出。
- 如果你想用自然语言交代任务、让 Coding Agent 敲命令，见[配合 Coding Agent 使用（英文）](https://rcverse.github.io/GenMaster/docs/how-to/agent/)。六个步骤、本地文件和你的确认权完全一致。
- 了解项目、运行配方和执行记录如何组织，见[GenMaster 的工作原理](concepts.md)；了解发送范围、计费边界和限制，见[数据、费用与限制（英文）](https://rcverse.github.io/GenMaster/docs/data-and-cost/)。

## 速查手册

| 你想查 | 去这里 |
| --- | --- |
| 某条命令 | [全部命令（英文）](https://rcverse.github.io/GenMaster/docs/reference/commands/) |
| 某个选项，例如 `--limit` | [全部选项（英文）](https://rcverse.github.io/GenMaster/docs/reference/options/) |
| `recipe.yaml` 或 `project.yaml` 配置项 | [配置项说明（英文）](https://rcverse.github.io/GenMaster/docs/reference/settings/) |
| 某种状态，例如 `failed_validation` | [状态与重试（英文）](https://rcverse.github.io/GenMaster/docs/reference/statuses/) |
| 一条报错信息 | [报错与排查（英文）](https://rcverse.github.io/GenMaster/docs/reference/errors/) |
| `genmaster` 目录里的文件 | [文件与执行记录（英文）](https://rcverse.github.io/GenMaster/docs/reference/files/) |
| 退出状态码或 JSON 字段 | [输出与退出状态（英文）](https://rcverse.github.io/GenMaster/docs/reference/output/) |
| 不熟悉的术语 | [术语表](reference/glossary.md) |

也可以直接在右上角搜索框输入这些词。

## 给 Coding Agent

替用户操作 GenMaster 的 Agent 会先阅读附带的操作规程，执行 `genmaster skill --print` 可以查看原文；安装前的获取方式见[给 Coding Agent 的入口指南](for-agents.md)。本站文档面向人类读者，不能替代 Skill 本身。

每个页面在同路径下都有纯 Markdown 原文（例如 `concepts/` 对应 `concepts.md`），英文完整索引见 [llms.txt](https://rcverse.github.io/GenMaster/llms.txt)。

## 关于文档示例

需要你替换的参数均用尖括号占位符标出，例如 `<project>`、`<recipe>` 和 `<plan-id>`。终端输出块展示的是真实录制结果，来自一份包含 12 篇咖啡因与认知表现文献摘要的示例，连接的是按脚本回复的本地测试服务，因此部分地址显示为 `127.0.0.1`。示例回复不代表真实模型的准确率或速度；输出中的路径统一简写为 `~/caffeine-review`。
