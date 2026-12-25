# GenMaster 文档

GenMaster 用大模型逐行处理你的数据——每行独立发起一次请求，再把返回结果整齐地放回原数据旁边。大家常用它来初筛文献、给问卷开放题编码、给工单分类，或是从成批文档里提取关键信息。

> [!NOTE]
> 核心入门、工作原理与术语文档已提供简体中文；标有「（英文）」的操作指南与参考手册正在整理翻译中，目前指向英文文档站。

## 一项任务的六个步骤

无论做什么任务，在 GenMaster 里都是这六个步骤，按顺序走完就行。每一步有一条主命令，跑完都会留下一份明确的结果。

| 步骤 | 主命令 | 完成后你手里多出什么 |
|---|---|---|
| [1. 准备数据（英文）](https://rcverse.github.io/GenMaster/docs/how-to/data/) | [`project create`](https://rcverse.github.io/GenMaster/docs/commands/project/#genmaster-project-create)（英文） | 一个项目：导入并妥善存好的数据副本。 |
| [2. 编写配方（英文）](https://rcverse.github.io/GenMaster/docs/how-to/recipe/) | [`recipe create`](https://rcverse.github.io/GenMaster/docs/commands/recipe/#genmaster-recipe-create)（英文） | 一份配方：提示词、要发送的列、模型和运行参数。 |
| [3. 接入模型（英文）](https://rcverse.github.io/GenMaster/docs/how-to/provider/) | [`project configure`](https://rcverse.github.io/GenMaster/docs/commands/project/#genmaster-project-configure)（英文） | 一个可供配方调用的 API Key。 |
| [4. 先试跑几行（英文）](https://rcverse.github.io/GenMaster/docs/how-to/try/) | [`run start --dry-run`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-start)，再 [`run apply`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-apply)（英文） | 一次已跑通几行的运行，让你先亲眼检查质量。 |
| [5. 跑完剩余数据（英文）](https://rcverse.github.io/GenMaster/docs/how-to/run/) | [`run resume --dry-run`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-resume)，再 [`run apply`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-apply)（英文） | 还是同一次运行，但所有行都已跑完。 |
| [6. 导出结果（英文）](https://rcverse.github.io/GenMaster/docs/how-to/export/) | [`run export`](https://rcverse.github.io/GenMaster/docs/commands/run/#genmaster-run-export)（英文） | 一份结果文件，模型回复紧挨着你的原始数据列。 |

每条命令前面加上 `genmaster` 即可运行。不想手敲前三步的话，直接跑 [`genmaster setup`](https://rcverse.github.io/GenMaster/docs/commands/workspace/#genmaster-setup)（英文），跟着提问回答就行。`--dry-run` 用来生成预览，确认后再用 `run apply` 真正发送。

**未经你确认，什么都不会发出去。** 任何会发送数据的命令，都可以先生成一份预览，把即将发送哪些行、哪些列，以及目标服务商摊开给你看。预览不发请求，也不产生费用。

**每一行发出去的数据都有迹可循。** 请求内容、模型回复以及任何报错，都会以普通文件形式留在你自己的硬盘里。

## 从这里开始

- 先[安装 GenMaster（英文）](https://rcverse.github.io/GenMaster/docs/install/)，再跟着走一遍[第一次运行](tutorial.md)：12 篇文献摘要，先试跑 4 篇检查效果，满意后跑完剩下的 8 篇并导出表格。
- 如果你更习惯用自然语言交代任务、让编程助手替你敲命令，可以看[配合编程助手使用（英文）](https://rcverse.github.io/GenMaster/docs/how-to/agent/)。六步流程、本地文件和你的确认权都一模一样。
- 想弄懂项目、配方、运行之间是怎么组织的，读[GenMaster 的工作原理](concepts.md)；想确认具体发送什么数据、哪些情况会计费、哪些事它做不了，读[数据、费用与边界（英文）](https://rcverse.github.io/GenMaster/docs/data-and-cost/)。

## 按需查阅

| 你手头遇到的是 | 去这里查 |
|---|---|
| 一条命令 | [全部命令（英文）](https://rcverse.github.io/GenMaster/docs/reference/commands/) |
| 一个选项，比如 `--limit` | [全部选项（英文）](https://rcverse.github.io/GenMaster/docs/reference/options/) |
| `recipe.yaml` 或 `project.yaml` 里的一行配置 | [配置项说明（英文）](https://rcverse.github.io/GenMaster/docs/reference/settings/) |
| 一种状态，比如 `failed_validation` | [状态与重试（英文）](https://rcverse.github.io/GenMaster/docs/reference/statuses/) |
| 一条报错信息 | [报错与排查（英文）](https://rcverse.github.io/GenMaster/docs/reference/errors/) |
| `genmaster` 目录里的某个文件 | [文件与运行记录（英文）](https://rcverse.github.io/GenMaster/docs/reference/files/) |
| 退出状态码或 JSON 输出字段 | [输出与退出状态（英文）](https://rcverse.github.io/GenMaster/docs/reference/output/) |
| 不熟悉的术语 | [术语表](reference/glossary.md) |

也可以直接在右上角搜索框里输入这些词。

## 给编程助手

替用户操作 GenMaster 的编程助手，动手前必须先读配套的操作技能。技能随程序一起发布，跑 `genmaster skill --print` 就能看到；安装前的获取方式见[给编程助手的入口指南](for-agents.md)。本站文档面向人类读者，不能替代操作技能本身。

本站每一页在同路径下都提供纯 Markdown 原文（例如 `concepts/` 对应 `concepts.md`），英文完整索引列在 [llms.txt](https://rcverse.github.io/GenMaster/llms.txt)。

## 关于文档里的示例

文档各页大多沿用同一个例子：给 12 篇虚构的文献摘要做初筛，判断它们是否属于「咖啡因与认知表现」系统综述的范围。页面里展示的命令和终端输出都是真实跑出来的——连的是按预设脚本回复的本地模拟服务，所以部分输出里会出现 `127.0.0.1`。这些回复不代表任何真实模型的准确度或速度；输出里的目录路径也统一简写成了 `~/caffeine-review`。
