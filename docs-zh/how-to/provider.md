# 接入模型

第 3 步（共 6 步）。完成这一步后，你的方案里会明确指定使用的服务商和模型，GenMaster 也能找到对应的 API Key。选择模型和保存密钥都不会发送数据；可选的[先用 3 行测试](#try-three-rows-first)才会发送数据，而且需要你先确认。

要先写好[任务方案](recipe.md)，是因为方案里记录了存放密钥的环境变量名，保存密钥的命令会从方案中读取这个变量名。

## 选择模型并保存 API Key {#choose-the-model-and-save-the-key}

除非另有指定，方案默认使用 Google Gemini 及其默认模型。要换用其他 Gemini 模型，更新方案即可：

```bash
genmaster recipe update <project> <recipe> --model <model>
```

要接入其他服务商，见[选择 API 格式](#choose-an-api-format)。如果使用运行在自己电脑上的本地模型（无需密钥），见[使用本地模型](local-models.md)。选好后保存密钥（该命令需要在交互式终端里运行）：

```bash
genmaster project configure review --section api-key
```

选择 `Store key`，输入密钥（输入过程隐藏），并在 `Apply API key change?` 提示时回答 yes；直接按 Enter 默认是否，不会保存。如果方案指定的变量（例如 `GEMINI_API_KEY`）已经在你的 shell 环境变量中导出，可以跳过这一步。如果项目里不同方案使用了不同的密钥变量名，命令会先询问要配置哪一份方案。

之后可以通过预览确认是否找到了密钥。下面这段来自本地测试服务的真实录制输出显示，它在 shell 环境里找到了密钥：

```console
$ genmaster run start review --recipe v2 --limit 4 --dry-run
[...]
  To          gemini · gemini-3.1-flash-lite · http://127.0.0.1:8797
  Key         ✓ GEMINI_API_KEY found in your environment
[...]
```

检查 `To` 这一行是否是你预期的服务和模型（示例中的地址是本地测试服务）。找到密钥并不代表密钥有效，真正验证密钥要等到[先小批测试](try.md)。

## 选择 API 格式 {#choose-an-api-format}

`--api-format` 指定 GenMaster 发送请求的协议格式。请按目标服务商文档中的说明选择，GenMaster 不会自动探测。

| 格式 | 适用服务 | 默认接口地址 | `--model` |
| --- | --- | --- | --- |
| `gemini` | Google Gemini | Google 官方地址 | 可选 |
| `openai-responses` | OpenAI，或提供 Responses API 的服务 | OpenAI 官方地址 | 必填 |
| `openai-chat` | OpenAI，或提供 Chat Completions API 的服务 | OpenAI 官方地址 | 必填 |

如果不确定第三方服务该选哪种，通常选 `openai-chat`，这是支持最广泛的格式。[Gemini Batch](batch.md) 仅支持 `gemini` 格式。

## 关于密钥 {#keys}

每份方案通过 `--api-key-env` 指定一个环境变量名。GenMaster 会先在项目的 `.env` 文件中查找它，找不到再去读取你的 shell 环境。没有任何命令行选项直接接收密钥本身。项目目录中保存的 `.env` 是明文文件。如果方案指向的是本机地址，可以不配置密钥变量，此时无论 shell 里有什么环境变量，GenMaster 都不会发送任何密钥。

请为不同的服务商使用不同的变量名。如果一份方案把地址指向另一家服务商，却仍填着 `OPENAI_API_KEY`，GenMaster 就会把你的 OpenAI 密钥发给那家服务商。

## 接入 OpenAI 兼容服务 {#connect-an-openai-compatible-service}

1. 在该服务商的文档中查明接口基础 URL、模型名称，以及它提供的是 Chat Completions 还是 Responses API。
2. 为它的密钥起一个环境变量名，例如 `EXAMPLE_API_KEY`。
3. 创建对应方案：

   ```bash
   genmaster recipe create review other --prompt-mode default \
     --prompt-instructions screen-v2.txt --field title --field abstract \
     --api-format openai-chat --model <model> \
     --base-url https://api.example.com/v1 --api-key-env EXAMPLE_API_KEY
   ```

4. 保存密钥。命令询问针对哪份方案时选择 `other`，密钥就会存为 `EXAMPLE_API_KEY`：

   ```bash
   genmaster project configure review --section api-key
   ```

5. [先用 3 行测试](#try-three-rows-first)。

修改已保存方案的 API 格式时，[需要一并指定其他相关选项](../commands/recipe.md#genmaster-recipe-update)。

## 填写正确的接口地址 {#get-the-address-right}

接口地址必须以 `https` 开头。只有指向你本机的地址才允许使用明文 `http`，避免密钥和数据在网络上明文传输。

- GenMaster 只读取方案中配置的接口地址，会忽略 `OPENAI_BASE_URL`、`GOOGLE_GEMINI_BASE_URL` 以及 Vertex AI 相关环境变量。系统的代理设置仍然生效，但指向本机的地址除外。
- 使用 OpenAI 格式时，请把服务商文档里给出的路径前缀一并填上（通常是 `/v1`），GenMaster 会在它后面拼接 `/chat/completions` 或 `/responses`。
- 使用 `gemini` 格式时，不要带 `/v1beta`，GenMaster 会自动拼接。
- 请填写服务实际响应的地址。GenMaster 不会跟随跨协议、跨域名或跨端口的重定向（例如从 `http` 跳转到 `https` 或跳转到 `www`）。
- 只有当 Gemini 中转网关自己接收文件上传时，才能通过它发送附件。部分网关会返回 Google 自己的上传链接，这会导致带附件的行失败。
- 地址中不能带有查询参数（例如 `?api-version=1`）。

## 参数设置与服务商行为 {#settings-and-your-provider}

GenMaster 里的模型参数并不直接控制模型，而是各自转成请求中的对应字段，具体如何生效由服务商决定。预览里的 `Request` 一行会列出这些字段。下面先为方案 `other` 设置输出上限并预览（连接本地测试服务的录制输出）：

```console
$ genmaster recipe update review other --max-output-tokens 500
[...]
$ genmaster run start review --recipe other --limit 3 --dry-run
[...]
  To          openai-chat · stub-model · http://127.0.0.1:8870/v1
[...]
  Request     max_tokens=500
[...]
  Settings    5 at a time · up to 3 retries · max output tokens 500
[...]
```

依赖某个参数前，请先查阅服务商文档确认对应字段。各格式对应的字段名见[各 API 格式支持的参数](../reference/settings.md#settings-by-api-format)。

| 服务商文档的说明 | 建议做法 |
| --- | --- |
| 说明支持该字段 | 直接使用 GenMaster 的对应选项 |
| 用其他字段名或格式提供相同控制 | 留空 GenMaster 的选项，通过附加参数传入服务商自己的字段 |
| 明确说明忽略该字段，或未提及 | 留空该选项，服务商可能没有对应功能 |

服务商可能会静默忽略某个字段或附件文件并照常返回结果。如果接口不支持在请求里传 Schema，改用 [schema-in-prompt](structured-answers.md)。如果服务商不支持某种附件文件格式，请先转换文件格式或更换服务商。

- `--thinking-level` 会按你输入的值原样发送，不同模型接受的取值不同。不设置则使用模型默认行为。
- `--max-output-tokens` 限制返回内容的长度。如果回复被截断，该行会判定失败，但服务商仍可能照常计费。
- `--media-resolution` 仅在使用 `gemini` 格式发送图片、视频和 PDF 时生效。

[`recipe update`](../commands/recipe.md#genmaster-recipe-update) 为以上每个选项都提供了对应的 `--clear-` 清除选项。

## 为慢速响应设置更长的等待时间 {#wait-longer-for-slow-responses}

GenMaster 默认每条请求最多等待 120 秒。部分服务商响应较慢，尤其是低价档位：例如 Google 为 Gemini 的 `flex` 档位设定的目标是 1 到 15 分钟。超时后 GenMaster 会把该行判为失败，但服务商仍可能扣费。使用这类服务前，请先调大等待时间：

```bash
genmaster recipe update review v2 --timeout-seconds 1200
```

只要不是默认的 120 秒，预览的 `Settings` 一行就会显示等待时长。这是 GenMaster 本地的超时设置，不会发给服务商。上传文件和 Gemini Batch 不使用该超时设置。如果已有行因超时失败，见[处理失败的行](failures.md#give-slow-rows-more-time)。

## 传递附加参数 {#pass-extra-settings}

服务商支持的其他参数（例如 temperature）可以通过附加参数传入，即随每次请求原样合并发送的一个 JSON 对象：

```bash
genmaster recipe update review other --extra-body '{"temperature": 0.2}'
```

`--extra-body-file` 可从文件读取该 JSON 对象。每次更新会整体替换原有的附加参数，传入 `'{}'` 即可清空。GenMaster 不会校验服务商如何处理这些参数，并会[拒绝部分受保护字段](../reference/settings.md#extra-settings-that-are-refused)。例如某家 Chat 服务要求传 `max_completion_tokens` 而拒绝 `max_tokens`，那就不要设置 `--max-output-tokens`，改用附加参数来传。

## 先用 3 行测试 {#try-three-rows-first}

```bash
genmaster run start review --recipe other --limit 3 --dry-run
```

检查 `To`、`Key`、`Sends` 和 `Request` 这几行，核对无误后用预览给出的 Plan ID 确认执行。这 3 行会实际发出并可能产生费用。接着查看返回结果：

```bash
genmaster run inspect <project> <run> --answers
```

再查看其中一条请求的完整详情：

```bash
genmaster run inspect <project> <run> --job 0001
```

这里会用服务商返回的原始错误信息显示最后一次报错（如果有的话）。如果服务商返回了实际响应的模型名称和 token 用量，也会一并列出。如果出现不匹配提示（mismatch），说明实际返回的模型与请求的不一致。不过像请求 `gpt-4o` 时返回带日期的版本 `gpt-4o-2024-08-06`，或者名称末尾带 `-001` 的具体版本，都不算不匹配。确认结果符合预期后，即可[完成其余数据](run.md)。

## 遇到问题时 {#when-it-goes-wrong}

- **预览的 `Key` 一行显示没有找到密钥**：方案指定的变量名既不在项目的 `.env` 文件里，也不在你的 shell 环境中。用 `genmaster recipe show review v2` 核对变量名，再保存密钥。
- **提示 `Create a recipe before storing its API key.`**：请先完成[第 2 步](recipe.md)。
- **提示 `Storing a key needs the user's own terminal`**：命令无法在当前非交互环境里向你询问（例如由 Agent 发起时）。请在你自己的终端中执行该命令，或在 shell 里导出对应环境变量。
- **所有行都报 401、403 或 404**：401 或 403 通常是密钥问题，404 通常是模型名或接口地址有误。详见[发送过程中的报错](../reference/errors.md#while-rows-are-being-sent)。

完整选项见 [`genmaster project configure`](../commands/project.md#genmaster-project-configure) 和 [`genmaster recipe update`](../commands/recipe.md#genmaster-recipe-update)。
