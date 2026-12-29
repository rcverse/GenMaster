# 获取结构化输出

配置结构化输出后，每一行都会返回字段名称完全一致的结果，例如固定包含“结论”和“理由”。每条回复都是符合你所定义 Schema（JSON Schema 规范文件）的 JSON 对象；GenMaster 会在你本机上逐条校验，并在导出时把每个字段展开成单独一列。需要排序、计数或筛选结果而不是通读纯文本时，用这个功能最合适。

它会调整第 2 步[配置任务方案](recipe.md)以及第 6 步[导出结果](export.md)输出的列。开始前需要准备好[项目](data.md)和[提示词文件](recipe.md)。

## 编写 Schema 并启用 {#write-the-schema-and-turn-it-on}

Schema 是保存在 `.json` 文件里的标准 [JSON Schema](https://json-schema.org/)。下面是[第一次使用](../tutorial.md)中用到的 [schema.json](https://rcverse.github.io/GenMaster/docs/assets/schema.json)：

```json title="schema.json"
{
  "type": "object",
  "properties": {
    "decision": {"type": "string", "enum": ["include", "exclude", "maybe"]},
    "reason": {"type": "string"}
  },
  "required": ["decision", "reason"],
  "additionalProperties": false
}
```

新建方案或更新已有方案时传入即可（`recipe update` 使用完全相同的两个选项）：

```bash
genmaster recipe create review v2 --prompt-mode default \
  --prompt-instructions screen-v2.txt --field title --field abstract \
  --structured-output --schema schema.json --api-key-env GEMINI_API_KEY
```

接着按[先小批测试](try.md)预览几行。这一步不会发送任何数据：

```bash
genmaster run start review --recipe v2 --limit 4 --dry-run
```

预览里的 `Response` 行会显示 `structured output, checked against the schema`。确认执行后，对照原始行检查返回结果。

方案会单独保存一份 Schema 副本，因此修改原文件后需要重新传入给方案。传入 `--no-structured-output` 可以关闭校验并移除这份副本。

## GenMaster 支持的 Schema 规则 {#what-genmaster-accepts}

- 文件内容必须是合法的 JSON 和有效的 JSON Schema。
- 顶层必须是 `"type": "object"`。如果要返回列表或单个值，请把它包在具名属性里。
- 属性内部允许嵌套列表和对象。
- 所有引用定义都必须放在同一个文件里：`$ref` 只能指向文件内部定义（例如 `#/$defs/author`），GenMaster 绝不会去读取外部文件或网络地址。

保存方案时以及每次生成预览时，GenMaster 都会检查这些规则。

## 选择 Schema 传给模型的方式 {#choose-how-the-schema-reaches-the-model}

默认情况下，Schema 会放在服务商请求体专门的参数字段里发出，对应选项为 `--schema-mode schema-in-request`。

部分 OpenAI 兼容服务商不提供该字段，或会忽略它。遇到这种情况时改用 `--schema-mode schema-in-prompt`。此时 GenMaster 不会在请求参数里传 Schema，而是把下面这段话追加到系统提示词末尾（系统提示词里原本放的是 `--prompt-instructions` 文件的文本；在未指定该文件的自定义模板方案里，这段话就是全部系统提示词）：

```text
Respond with only a JSON object that matches this JSON Schema:
<your schema as compact JSON>
```

预览里会显示 `schema appended to the prompt`，返回的校验方式完全不变。不过由于仅靠提示词文字约束模型不如接口原生支持可靠，格式失败率通常会高一些。

## 校验规则 {#what-is-checked}

GenMaster 会直接把回复按 JSON 解析；如果失败，会依次尝试提取回复里唯一的代码块（fenced code block），以及从第一个 `{` 到最后一个 `}` 之间的文本。它不会去修补残缺的 JSON。最终解析出的结果必须是符合 Schema 的 JSON 对象。

- 除非 Schema 里写了 `"additionalProperties": false`，否则额外多出的字段也能通过校验。
- `format` **不会**被校验。例如标注了 `"format": "email"` 的字段，任意字符串都会通过。
- 未列在 `required` 里的字段可以缺失。
- 就算格式完全合法，内容判断仍可能出错，务必抽查原始数据与返回结果。

## 严格模式（Strict mode） {#strict-mode}

开启 `--strict-schema` 后，GenMaster 会要求 OpenAI 格式的服务商严格按 Schema 约束模型输出。该选项默认关闭，且必须配合 `schema-in-request` 使用；`gemini` 格式不支持此选项。服务商决定实际强制约束的范围，但无论服务商是否严格执行，GenMaster 都会在本地逐条校验。

如果 Schema 里包含非必填字段 `note`，且未设置 `additionalProperties`，连接本地测试服务预览时会出现如下警告：

```console
$ genmaster run start review --recipe strict --limit 3 --dry-run
[...]
  Schema warnings  OpenAI Structured Outputs, schema path $: strict mode requires
                   additionalProperties: false on every object. Source:
                   https://developers.openai.com/api/docs/guides/structured-outputs. This
                   is a preview warning; check the chosen endpoint and model because
                   support and enforcement are provider decisions., OpenAI Structured
                   Outputs, schema path $: strict mode requires every property in
                   required; missing: note. Source:
                   https://developers.openai.com/api/docs/guides/structured-outputs. This
                   is a preview warning; check the chosen endpoint and model because
                   support and enforcement are provider decisions.
[...]
```

这些警告不会阻止预览或执行。按提示修改 Schema，或者加上 `--no-strict-schema` 关闭严格模式即可。

## 字段如何变为导出列 {#how-properties-become-columns}

Schema 顶层的每个属性都会按定义顺序成为导出表格里的一列。列表或嵌套对象会转为 JSON 字符串写入单元格。缺失的可选属性留空，Schema 未定义的额外字段不会生成列。

Schema 顶层属性不能与你的原始数据列重名（例如 `title`），否则导出表格无法同时容纳两列。遇到重名时预览会被直接拒绝，不会发出任何请求。只需修改 Schema 里的属性名即可；如果确实不需要导出某几列原始数据，改用 `--source-column` 只保留需要的原始列：

```bash
genmaster project update review --source-column id --source-column abstract
```

## 常见问题排查 {#when-it-goes-wrong}

如果因为属性名与原始数据列冲突而被拒绝预览，见[字段如何变为导出列](#how-properties-become-columns)。

### 返回结果未通过校验 {#a-response-fails-the-check}

未通过校验的行会标为 `failed_validation`。原始返回文本仍会保存在执行记录中，不会写入导出文件，GenMaster 也不会擅自重发这一行（服务商可能仍已对该请求计费）。因长度限制被截断的回复同样会校验失败。执行 `genmaster run inspect <project> <run>` 可查看具体原因：

```console
• 0007: failed_validation · Structured output failed schema validation: 'probably' is not
  one of ['include', 'exclude', 'maybe'] (path: decision)
```

- 未通过校验的结构化输出无法手动采纳。重新提交或跳过该行的方法见[处理失败的子任务](failures.md)。
- 在已有执行上断点续跑时，始终沿用当时锁定的 Schema。如果需要修改 Schema，更新方案后重新发起一次新执行（先用 `--limit` 试几行）。

相关选项的完整说明见 [`recipe create`](../commands/recipe.md#genmaster-recipe-create)、[`recipe update`](../commands/recipe.md#genmaster-recipe-update) 和 [`project update`](../commands/project.md#genmaster-project-update)。
