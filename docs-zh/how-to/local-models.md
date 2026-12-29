# 使用本地模型

配置完成后，GenMaster 会把每行数据发给运行在你自己电脑上的模型，不需要 API Key，也不会产生费用。如果你想在不注册付费账号的情况下体验 GenMaster，或者对几行不想外传的数据做简单问答，这种方式很合适。本页以 [Ollama](https://ollama.com) 为例，实测环境为 2026 年 12 月 27 日发布的 Ollama 0.40.26 与 `qwen3.5:2b` 模型（16 GB 内存 Mac）。

## 获取本地模型 {#get-a-model}

1. 前往 [ollama.com/download](https://ollama.com/download) 下载安装并启动 Ollama。
2. 拉取一个模型，这个模型约占 2.7 GB 磁盘空间：

   ```bash
   ollama pull qwen3.5:2b
   ```

3. 确认本地模型列表里的完整名称，填入 GenMaster 时需要一字不差：

   ```bash
   ollama list
   ```

其他只要在本机地址上提供 Chat Completions 兼容接口的程序，配置方式也一样；目前实测验证过的是 Ollama。

## 在 GenMaster 中配置 {#set-up-genmaster-for-it}

在存放数据表格的目录里执行 [`genmaster setup`](../commands/workspace.md#genmaster-setup)。来到 `5. Which model?` 这一步时，选择 `A model on this computer`，直接按 Enter 接受 Ollama 的默认地址，再输入模型名称即可。整个过程不会询问 API Key。

如果想把已有方案改成使用本地模型，或者正在按[第一次使用](../tutorial.md)的第 2 步手动创建方案，对应参数如下：

```bash
genmaster recipe update review v2 --api-format openai-chat --model qwen3.5:2b \
  --base-url http://localhost:11434/v1 --api-key-env "" \
  --thinking-level none --concurrency 1
```

| 参数 | 作用 |
| --- | --- |
| `--base-url http://localhost:11434/v1` | Ollama 在本机的接口地址。 |
| `--api-key-env ""` | 清空方案里的密钥环境变量名，这样哪怕你的 shell 里设置了 Key，GenMaster 也不会发送。在 `recipe create` 和 `run one-shot` 里直接省略该选项即可。 |
| `--thinking-level none` | 关闭部分模型在输出正文前的思考过程。 |
| `--concurrency 1` | 每次只发一行。Ollama 通常一次只处理一个请求，多发也只是排队等待。 |

预览里会写明接口地址以及无需密钥。下面是连接 Ollama 实录的预览输出：

```console
$ genmaster setup
[...]
  5 of 12 rows would be sent to localhost:11434. Nothing has been sent.

▤ Data
  Rows        the first 5 of 12, from source.csv
  Sends       columns title, abstract · no files

◉ Recipe · default
  Prompt      system_prompt.txt
  Response    structured output, checked against the schema

⇄ Model
  To          openai-chat · qwen3.5:2b · http://localhost:11434/v1
  Key         none needed for an address on this computer
  Request     reasoning_effort=none, response_format=json_schema (schema: schema.json)
[...]
  Settings    1 at a time · up to 3 retries · thinking none

✓ Saved. Nothing has been sent.
[...]
```

## 小模型的适用范围 {#what-a-small-model-is-good-for}

小参数模型适合针对短文本回答明确的问题，例如判断某行是否满足一条规则，或者归入三四个明确类别之一；也很适合用来测试提示词格式、熟悉 GenMaster 流程。它不适合需要细致推敲的判断、长文档处理，或者你无法抽查核对的场景。

下面是用这台机器测试教程里那 12 篇摘要的实际表现（仅代表单次单模型体验，不代表通用能力评估）：

- 关闭思考后，12 行共耗时 12 秒，全部符合 Schema 要求。
- 其中 9 行模型都给出了 `maybe`，换成大一些的模型或人工判读能做出更明确的取舍。
- 另一轮 5 行测试中，有 1 行的 `reason` 返回了空字符串。小模型遵守输出格式的能力较弱，出现 `failed_validation` 或“格式合规但内容空洞”的概率更高。
- 开启思考后，5 行花了将近 6 分钟，其中有 2 行还没来得及写完答案就用尽了上下文长度。

因此使用本地小模型时，记得多抽查几条回复，并在提示词里把每个选项的判断标准写得更直白具体。

除非另外调整，Ollama 默认给模型分配 4,096 tokens 的上下文窗口，而原始数据行、提示词和模型回复加起来都必须装在里面。处理较长文本时，如果机器内存足够，可以用更大的上限启动 Ollama，例如 `OLLAMA_CONTEXT_LENGTH=8192`。

## 哪些内容仍可能离开本机 {#what-can-still-leave-your-computer}

GenMaster 只会把数据发往你在方案里填写的接口地址，不会发给别处；但它无法控制那个地址背后的程序如何处理这些数据。

- **Ollama 也能通过同一地址调用云端模型**（需要登录 Ollama 账号）。如果希望彻底禁用云端模型，把下面内容写入 `~/.ollama/server.json` 并重启 Ollama；启动日志里出现 `Ollama cloud disabled: true` 即表示已关闭。

  ```json
  {
    "disable_ollama_cloud": true
  }
  ```

- **Coding Agent 会把自身读到的内容发给 Agent 自己的模型服务商**，即使 GenMaster 的任务方案里配的是本地模型也不例外。如果数据不能离开电脑，只允许 Agent 查看列名和行数统计，返回结果留给你自己在本地打开查看。详见[配合 Coding Agent 使用](agent.md#what-it-asks-before-doing)。

## 常见问题排查 {#if-it-does-not-work}

| 现象 | 原因 | 解决方法 |
| --- | --- | --- |
| `Connection error.` | Ollama 尚未启动，或监听地址不同。 | 启动 Ollama 后重新提交失败的行；如果是地址填错，按下面方法更新方案。 |
| `Error code: 404 - model '...' not found` | 模型尚未下载，或名字拼写有误。 | 执行 `ollama list` 核对名称，再用 `ollama pull` 拉取；名字写错时更新方案。 |
| 出现 `404` 伴随 `Unknown path` 或 `page not found` | 接口地址末尾缺少 `/v1`。 | 按下面方法修正方案中的地址。 |
| 单行耗时好几分钟，或因 `length` 报错中止 | 模型在回答前开启了深度思考，或文本超出上下文上限。 | 设置 `--thinking-level none`，或调大 Ollama 的上下文长度。 |

每次执行都会锁定启动时使用的接口地址和模型，因此修正方案后必须新建一次执行。先修改方案，再重新预览：

```bash
genmaster recipe update <project> <recipe> --base-url http://localhost:11434/v1 --model <model>
genmaster run start <project> --recipe <recipe> --limit 5 --dry-run
```

如果方案本身没错、只是服务中途没连上，按[处理失败的子任务](failures.md)重新提交即可。
