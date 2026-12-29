# 在脚本中调用 GenMaster

看完这页，你可以写出一条无人值守的完整脚本：自动创建项目、预览、发送、检查状态并导出结果，适合放进定时任务或 CI 流水线。这会改变第 4 步[先小批测试](try.md)和第 5 步[完成其余数据](run.md)中的确认主体：脚本里的 `--yes` 就代表你的最终确认。

只有 [`setup`](../commands/workspace.md#genmaster-setup)、[`recipe configure`](../commands/recipe.md#genmaster-recipe-configure)、[`project configure`](../commands/project.md#genmaster-project-configure)、[`run resolve`](../commands/run.md#genmaster-run-resolve) 以及 [`run status`](../commands/run.md#genmaster-run-status) 的 `--watch` 模式需要有人守在终端前操作。[全部命令](../reference/commands.md)的最后一列标注了哪些命令适合放进脚本。

配合 [Coding Agent](agent.md) 时则是另一回事：Agent 会遵循自己的操作规程，每次预览后依然会停下来等你确认。

## 完整脚本示例 {#a-complete-script}

下面脚本假设当前目录下有 `papers.csv`（包含 `id` 和 `title` 列）以及 `instructions.txt`。

> [!IMPORTANT]
> 脚本里的 `--yes` 会在无人阅读预览的情况下直接批准发送。上线前先手动小批测试好任务方案，并确认输入给脚本的数据范围无误。

```bash title="screen.sh"
#!/usr/bin/env bash
# 需要安装 jq，并在环境变量中设置 OPENAI_API_KEY。
set -euo pipefail

gm() { genmaster --workspace "$PWD/genmaster" --output jsonl "$@"; }

# 执行单条命令并保留日志；失败时把最后一条错误记录打印到 stderr 并退出。
step() {
  local records=$1; shift
  gm "$@" >"$records" || { tail -n 1 "$records" >&2; exit 1; }
}

# 1. 创建项目与方案；若名称已存在则直接报错退出。
step project.jsonl project create papers --data papers.csv
# --base-url 指向本地测试服务；接入实际服务商时请一并修改它和 --model。
step recipe.jsonl recipe create papers summary --prompt-mode default \
  --prompt-instructions instructions.txt --field title \
  --api-format openai-chat --model stub-model --api-key-env OPENAI_API_KEY \
  --base-url http://127.0.0.1:8855/v1

# 2. 生成预览，此时不会发送任何数据。
step preview.jsonl run start papers --recipe summary --dry-run
plan=$(jq -r 'select(.event == "plan").data.plan_id' preview.jsonl)

# 3. 严格按预览提交；--yes 代表授权发送并承担费用。
step apply.jsonl run apply --id "$plan" --yes
run=$(tail -n 1 apply.jsonl | jq -r .data.run_name)

# 4. 检查各行结果；单行失败不会让命令本身返回非零退出码。
tail -n 1 apply.jsonl | jq -c '.data | {run_state, job_counts}'
if [ "$(tail -n 1 apply.jsonl | jq -r .data.run_state)" != complete ]; then
  echo "Not every row has a usable response. Look at run $run." >&2
  exit 1
fi

# 5. 导出结果。
step export.jsonl run export papers "$run" --format csv
file=$(tail -n 1 export.jsonl | jq -r .data.export_path)
cat "$file"
```

当 `papers.csv` 有 3 行数据、连接本地测试服务时，脚本输出如下（日志行输出到 stderr，未显示在内）：

```console
$ ./screen.sh
{"run_state":"complete","job_counts":{"completed":3}}
id,title,response_text,genmaster_status
P1,Tides,summary::role,completed
P2,Moss,summary::role,completed
P3,Lichen,summary::role,completed
```

`summary::role` 是本地测试服务的预设返回值。当测试服务拒绝其中一行时，脚本会输出以下信息并以退出码 1 退出：

```console
$ ./screen.sh
{"run_state":"needs_resolution","job_counts":{"completed":2,"failed_request":1}}
[...]
Not every row has a usable response. Look at run summary-production-20261223-180140.
```

## 定时每日执行 {#run-it-every-night}

上面脚本只能成功执行一次，因为 `project create` 会拒绝重名项目，而且项目一旦创建也不会读取原 CSV 之后的修改。如果要在每日定时任务里使用，给每天起一个带日期的项目名，并把脚本里的 `papers` 全部替换成这个变量：

```bash
project="papers-$(date +%F)"
```

这还能起到防重保护：如果同一天内不小心触发了两次，第二次在发送任何数据前就会被直接拒绝。请确保每天导入项目的数据里只包含当天要发送的行，因为项目里的每一行都会发出并可能计费。

`cron` 默认从你的用户主目录启动任务，且环境变量极少。在脚本开头先切换回脚本所在目录，并补全可执行文件搜索路径：

```bash
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
```

不确定 `genmaster` 和 `jq` 的安装位置时，执行 `command -v genmaster` 和 `command -v jq` 查看。API Key 也必须能被任务读到，例如存放在只有你本人可读的配置文件里，另见[在 CI 中传入 API Key](#keys-in-ci)。

## 全局选项与授权标记 {#global-options-and-permission}

全局选项必须写在子命令前面；`genmaster run list papers --output jsonl` 这类写法会报用法错误。脚本里常用的全局选项与授权标记有：

- [`--workspace <path>`](../reference/options.md#--workspace)：显式指定工作区路径，不依赖当前所在目录。
- [`--output jsonl`](../reference/options.md#--output)：每行输出一条 JSON 记录，且绝不会停下来等待交互输入。
- [`--no-input`](../reference/options.md#--no-input)：禁止交互提示，通常只在使用默认人类可读输出时才需要加上。

无论是 `--output jsonl` 还是 `--no-input` 都不代表同意执行敏感操作。缺少必需的授权标记时，命令会以退出码 1 报错并点明所需选项：

- [`--yes`](../reference/options.md#--yes)：授权发送数据并承担费用，也用于授权安装 Agent Skill。
- [`--allow-partial`](../reference/options.md#--allow-partial)：允许导出仍包含待发送或失败行的执行结果。
- [`--force`](../reference/options.md#--force)：授权用 `project reset` 或 `project remove` 删除数据，以及替换或移除与当前版本不一致的已安装 Skill。

## 解析输出结果 {#read-the-results}

`jsonl` 输出中每行是一条记录，最后一行必定是 `result` 或 `error`，解析结果以最后一行数据为准。发送数据的命令会先打印一条 `plan` 记录，随后打印若干 `progress` 记录。运行日志走 stderr，不要用 `2>&1` 把它们混进结构化输出里。所有记录类型与字段见[输出与退出状态](../reference/output.md)。

命令的退出码只表示命令本身是否执行完成，不代表里面的每一行都成功了。就算部分行失败，或者被信号提前终止，常规执行命令依然会返回 0（只有发送 Gemini Batch 时，若 Google 拒收或无法确认是否送达，会返回 1）。因此脚本必须检查 `run_state` 和 `job_counts`。需要重发失败行时，见[处理失败的子任务](failures.md)；每次重发同样需要重新预览并传入 `--yes`。

## 安全地重复执行命令 {#repeat-a-command-safely}

| 重复执行的命令 | 结果 |
| --- | --- |
| `project create` | 因名称已存在而拒绝。 |
| `recipe create` | 因名称已存在而拒绝。 |
| `run start --dry-run` | 生成一份新 ID 的预览并保存，不发任何请求。 |
| `run apply --id` | 传入同一个 Plan ID 时不会重发，直接返回第一次提交生成的执行结果。 |
| `run start --yes` | 没有绑定预览 ID，每次调用都会把全部行重新发送并重新计费。 |
| `run export` | 生成一份新的导出文件。 |

因此脚本里务必先用 `--dry-run` 保存预览，再用 `run apply --id`，不要直接把 `--yes` 加在 `run start` 上。

## 检查预览是否已确认执行 {#check-whether-a-preview-was-applied}

如果脚本半路丢了输出或被杀掉，动手前先检查对应预览的状态：

```bash
genmaster run apply --id <plan-id> --dry-run
```

它会重新校验预览但不发请求。如果这份预览已经提交过，输出会提示 `already applied; applying it again sends nothing`，并写出批准的行数与对应的执行记录名。在 `--output jsonl` 下，直接读取 `plan` 记录里的 `applied` 字段（`true` 或 `false`）即可。

如果想取回一份已确认预览的执行结果，直接执行 `run apply --id <plan-id>`（不带 `--yes`）。在脚本里，如果该预览其实还没确认过，不带 `--yes` 的调用会以 `Permission required.` 失败，什么也不会发。这两种写法都不会继续发送尚未完成的行；要续发剩余行，需另外预览 `run resume`。

另外，执行记录的名称请从 `run apply` 的返回结果里取，不要从预览里取：记录名精确到秒，如果同一秒内同方案起了两次执行，后者末尾会多出 `-2`。

## 在 CI 中传入 API Key {#keys-in-ci}

GenMaster 从 `--api-key-env` 指定的环境变量里读取 API Key。在 CI 系统中从密钥库注入该环境变量即可；命令行本身没有任何选项接受明文密钥，不会留在脚本代码里。如果项目 `.env` 文件里已经存了同名 Key，它会优先于环境变量生效，详见[接入模型](provider.md)。

## 常见问题排查 {#when-it-goes-wrong}

- **脚本在 `project create` 停住**：项目名已被占用，参考[定时每日执行](#run-it-every-night)按日期命名。
- **命令返回 1 并提示缺少某个标记**：该操作需要明确授权，确认符合预期后再补上对应选项。
- **命令返回 0 但部分行失败**：读取 `run_state` 和 `job_counts`，按[处理失败的子任务](failures.md)处理。

相关命令的完整参数见 [`run start`](../commands/run.md#genmaster-run-start)、[`run apply`](../commands/run.md#genmaster-run-apply)、[`run export`](../commands/run.md#genmaster-run-export) 以及[报错与排查](../reference/errors.md)。
