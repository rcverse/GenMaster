# 编写任务方案

第 2 步（共 6 步）。完成这一步后，你会得到一份任务方案（简称 **方案**）：一份保存下来的配置，包含提示词、要发送的列、模型以及执行参数。开始前需要先有[项目](data.md)。创建方案不会发送任何数据。

## 编写提示词 {#write-the-prompt}

把针对每一行的处理要求写进一个文本文件里。模型每次只看一行数据，因此提示词要写清楚这行数据是什么、要如何处理、回复采用什么格式，以及单靠这一行无法判断时该怎么回答。[第一次使用](../tutorial.md)中用的是 [screen-v2.txt](https://rcverse.github.io/GenMaster/docs/assets/screen-v2.txt)：

```text title="screen-v2.txt"
Screen each study for a systematic review of caffeine and cognitive performance in adults.
Decide include, exclude or maybe, and give a reason of at most eight words.
Include only primary studies of human adults that compare caffeine with a control and measure a cognitive outcome.
Exclude animal studies, reviews, corrections, studies of one person, and studies whose outcome is not cognition.
Answer maybe when the abstract alone cannot settle it.
```

## 创建任务方案 {#create-the-recipe}

下面这份名为 `v2` 的方案会发送每行的标题和摘要，并要求模型按 [schema.json](https://rcverse.github.io/GenMaster/docs/assets/schema.json) 定义的格式返回结论和理由：

```bash
genmaster recipe create review v2 --prompt-mode default \
  --prompt-instructions screen-v2.txt --field title --field abstract \
  --structured-output --schema schema.json --api-format gemini \
  --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY --concurrency 2
```

```console
❯ GenMaster.  ◉ Recipe created

✓ Recipe v2 is saved in project review.

▤ Data
  Project                 review
  Columns to send         title, abstract

◉ Recipe
  Name                    v2
  Prompt mode             default
  Prompt file             system_prompt.txt
  Structured output       yes
  Schema                  schema.json
[...]
  Model                   gemini-3.1-flash-lite
[...]
  API key variable        GEMINI_API_KEY
[...]
  Not set                 attachment columns, extra settings column, user suffix, strict
                          schema, max output tokens, thinking level, media resolution,
                          extra settings
```

检查其中三行：`Columns to send` 是会离开本机的数据，`Model` 是接收数据的模型，`API key variable` 是存放密钥的环境变量名。

- 用 `--field` 指定要发送的列，模型会按你传入的顺序读取它们。没有列出的列不会发送。附件列则用 `--attachment-field` 指定。
- 服务商和模型归属在方案里。如何更换模型或保存密钥见[接入模型](provider.md)。
- 加上 `--structured-output` 和 `--schema` 会返回带命名字段的结构化结果，不加则返回纯文本。详见[获取结构化输出](structured-answers.md)。

## 模型实际收到的内容 {#what-the-model-receives}

在默认模式下，提示词会作为系统指令（system instruction）发送。每一行数据会拼成一条消息：每个列的值都用全大写列名标签包起来，末尾可再附带一份通过 `--prompt-user` 传入的可选补充说明文件。

在一条测试记录中，某份方案指定了相同的两列、一行提示词文件，以及补充说明 `Answer in one sentence.`。此时系统指令为：

```text
Read this study and say whether it is about caffeine.
```

用户消息为：

```text
<TITLE>
Caffeine and working memory: an RCT
</TITLE>

<ABSTRACT>
240 adults received 200 mg of caffeine or a placebo in a double-blind design. Caffeine improved n-back accuracy by 6%.
</ABSTRACT>

Answer in one sentence.
```

- 提示词和补充说明按原样发送（包含大括号等字符），仅去掉首尾的空格和换行。
- 单元格里的内容既不裁剪也不转义。
- 如果没有指定 `--field`，消息里就只有补充说明（甚至可以为空）。如果方案只指定了附件列而没有文本列，则会随每行的附件一起发送 `Analyze the attached file.`；此时若某一行没有任何附件，该行没有可发送内容，会直接失败而不会发出请求。

要在发送前查看某一行的完整请求文本，可以[配合 `--show-row` 生成预览](try.md#see-one-finished-request)。发送完成后，每行的完整文本也会记录在执行目录的 `events.jsonl` 中，位于每条 `prepared` 事件的 `system_instruction` 和 `request_text` 字段里。

## 自己编写完整提示词模板 {#write-the-whole-prompt-yourself}

如果默认按列名分段标签的格式不合用（例如需要把单元格的值嵌进一句话里），可以改用自定义模板模式。你在 `user.txt` 里写完整的用户提示词：

```text title="user.txt"
Study title: {title}

{abstract}
```

这里系统提示词是可选的，同样支持引用列名。下面是 `instr.txt`：

```text title="instr.txt"
You screen studies. Reply as {{"caffeine": true or false}} for "{title}".
```

```bash
genmaster recipe create review templated --prompt-mode customized \
  --prompt-instructions instr.txt --prompt-user user.txt \
  --field title --field abstract \
  --api-format gemini --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY
```

对于同一行数据，发送给模型的系统指令会变成 `You screen studies. Reply as {"caffeine": true or false} for "Caffeine and working memory: an RCT".`，用户消息则是按照你自己的版式填入标题和摘要后的文本。

- 用 `{column}` 引用列值，用 `{{` 和 `}}` 表示字面意义上的大括号。
- 花括号里用到的每一列都必须通过 `--field` 声明；反过来，声明了但两个模板文件里都没用到的列不会被发送。
- 花括号里只支持由字母、数字和下划线组成、且不以数字开头的列名；类似 `{title:>10}` 的格式化写法会被拒绝。
- 模板内容不会额外增删字符或裁剪空白，文件末尾的换行符也会一并发送。

## 安全修改任务方案 {#change-a-recipe-safely}

方案会自己保存提示词等文件的副本，因此直接编辑原 `screen-v2.txt` 不会影响已保存的方案。需要重新传入文件：

```bash
genmaster recipe update review v2 --prompt-instructions screen-v2.txt
```

未指定的选项会保持原样。注意 `--field` 和 `--attachment-field` 会整体替换原有列表，因此修改时要重复列出所有需要保留的列。

已经启动的执行记录会继续保留各自开始时的方案，断点续跑时沿用的也是当时那份方案。修改方案前保存的预览会失效并被拒绝执行，请重新生成预览。想用改过的新方案重新拿结果，需要发起一次新的执行，这会重新发送各行并按新请求计费。

## 并行保留两个版本 {#keep-two-versions-side-by-side}

如果想尝试不同的提示词写法又不丢失旧版本，可以先复制一份方案，再修改副本：

```bash
genmaster recipe duplicate review v2 v3
genmaster recipe update review v3 --prompt-instructions screen-v3.txt
```

接着可以在[同一批测试行上对比两份方案](compare.md)。如果项目尚未设置默认方案，不带 `--recipe` 发起执行时会选用最新创建的那一份，因此建议显式指定方案名，或[为项目设置默认方案](../commands/project.md#genmaster-project-update)。

## 查看已保存的配置 {#check-what-is-saved}

```bash
genmaster recipe show review v2
```

该命令会打印方案的所有配置项和关联的文件名，但不会打印提示词正文或 API Key。要查看提示词内容，直接打开 `genmaster/projects/review/recipes/v2/` 里的文件即可。`genmaster recipe list review` 可以列出项目下的所有方案。

你也可以用 `genmaster recipe configure review v2` 通过问答方式创建或编辑方案。如果配合 Coding Agent 使用，它可以[和你一起起草方案](agent.md)并展示给你确认。

## 遇到问题时 {#when-it-goes-wrong}

- **提示源 CSV 中缺少某列**：请使用报错信息中列出的准确列名。
- **方案已存在**：换一个名称，或使用 `recipe update` 修改现有方案。GenMaster 不提供删除方案的命令，因为历史执行记录会引用它。
- **自定义提示词模板被拒绝**：花括号中引用的列没有用 `--field` 声明，或字面意义上的大括号没有写成双括号 `{{` / `}}`。
- **某个配置项或附加参数被拒绝**：要么当前 API 格式不支持该设置，要么附加参数覆盖了由 GenMaster 控制或明确禁止的请求字段。详见[各 API 格式支持的参数](../reference/settings.md#settings-by-api-format)与[被拒绝的附加参数](../reference/settings.md#extra-settings-that-are-refused)。

全部报错说明见[报错与排查](../reference/errors.md#recipes)。完整选项见 [`genmaster recipe create`](../commands/recipe.md#genmaster-recipe-create) 和 [`genmaster recipe update`](../commands/recipe.md#genmaster-recipe-update)，`recipe.yaml` 各字段说明见[配置项说明](../reference/settings.md#recipeyaml)。
