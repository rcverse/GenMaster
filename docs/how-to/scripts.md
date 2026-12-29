# Run it from a script

At the end you have a script that makes a project, previews, sends, checks and exports with nobody
at the keyboard. Use it for a scheduled task or in CI. It changes who approves at steps 4 and 5,
[Try a few rows](try.md) and [Run the rest](run.md): `--yes` in the script stands in for you.

Only [`setup`](../commands/workspace.md#genmaster-setup),
[`recipe configure`](../commands/recipe.md#genmaster-recipe-configure),
[`project configure`](../commands/project.md#genmaster-project-configure),
[`run resolve`](../commands/run.md#genmaster-run-resolve) and the `--watch` option of
[`run status`](../commands/run.md#genmaster-run-status) need a person at a terminal, and the last
column of [All commands](../reference/commands.md) shows which commands work in a script.

A [coding agent](agent.md) is different. It follows its own instructions and asks you to approve
each preview.

## A complete script

The script expects
`papers.csv`, with `id` and `title` columns, and `instructions.txt` beside it.

> [!IMPORTANT]
> `--yes` in a script approves the preview before anyone has read it. Try the recipe by
> hand first, and check what data the script will be given.

```bash title="screen.sh"
#!/usr/bin/env bash
# Needs jq, and OPENAI_API_KEY set in the environment.
set -euo pipefail

gm() { genmaster --workspace "$PWD/genmaster" --output jsonl "$@"; }

# Run one command and keep its records. On failure, show the error record and stop.
step() {
  local records=$1; shift
  gm "$@" >"$records" || { tail -n 1 "$records" >&2; exit 1; }
}

# 1. Create. Both refuse if the name is taken.
step project.jsonl project create papers --data papers.csv
# --base-url points at the local stand-in. Change it and --model for your provider.
step recipe.jsonl recipe create papers summary --prompt-mode default \
  --prompt-instructions instructions.txt --field title \
  --api-format openai-chat --model stub-model --api-key-env OPENAI_API_KEY \
  --base-url http://127.0.0.1:8855/v1

# 2. Preview. Nothing is sent.
step preview.jsonl run start papers --recipe summary --dry-run
plan=$(jq -r 'select(.event == "plan").data.plan_id' preview.jsonl)

# 3. Send exactly that preview. --yes is your permission to send and pay.
step apply.jsonl run apply --id "$plan" --yes
run=$(tail -n 1 apply.jsonl | jq -r .data.run_name)

# 4. Check the rows. A failed row does not make the command fail.
tail -n 1 apply.jsonl | jq -c '.data | {run_state, job_counts}'
if [ "$(tail -n 1 apply.jsonl | jq -r .data.run_state)" != complete ]; then
  echo "Not every row has a usable response. Look at run $run." >&2
  exit 1
fi

# 5. Export.
step export.jsonl run export papers "$run" --format csv
file=$(tail -n 1 export.jsonl | jq -r .data.export_path)
cat "$file"
```

With `papers.csv` holding three rows, and a local stand-in as the provider, this is what it
prints. Log lines go to stderr and are not shown.

```console
$ ./screen.sh
{"run_state":"complete","job_counts":{"completed":3}}
id,title,response_text,genmaster_status
P1,Tides,summary::role,completed
P2,Moss,summary::role,completed
P3,Lichen,summary::role,completed
```

`summary::role` is the stand-in's scripted response. When the stand-in rejects one row, the
script prints this and exits with status 1:

```console
$ ./screen.sh
{"run_state":"needs_resolution","job_counts":{"completed":2,"failed_request":1}}
[...]
Not every row has a usable response. Look at run summary-production-20261223-180140.
```

## Run it every night

The script above works once, because `project create` refuses a name that exists. A project also
never picks up later changes to your CSV. So give each night its own project. Name it by date and
use that name wherever the script says `papers`:

```bash
project="papers-$(date +%F)"
```

This also protects you. If the job starts twice on one day, the second start is refused before
anything is sent. Give each night's project only the rows you want sent, since every row in it is
sent and may be paid for.

`cron` starts jobs in your home folder with very few settings. At the top of the script, go to its
own folder and say where the programs are:

```bash
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
```

`command -v genmaster` and `command -v jq` print where yours are. The key has to reach the job too,
for example from a file that only you can read. See [Keys in CI](#keys-in-ci).

## Global options and permission

Global options go before the command, so `genmaster run list papers --output jsonl` is a usage
error. A script uses these:

- [`--workspace <path>`](../reference/options.md#-workspace) names the workspace, so the result does
  not depend on the current folder.
- [`--output jsonl`](../reference/options.md#-output) prints one JSON record per line. It also
  never prompts.
- [`--no-input`](../reference/options.md#-no-input) never prompts. You need it only with the
  default human output.

Neither `--output jsonl` nor `--no-input` grants permission. A command that needs a flag and does
not get it exits 1, and the error names the flag:

- [`--yes`](../reference/options.md#-yes) allows sending data and spending. It also allows
  installing the agent skill.
- [`--allow-partial`](../reference/options.md#-allow-partial) allows exporting a run that has
  pending or failed rows.
- [`--force`](../reference/options.md#-force) allows deleting with `project reset` or
  `project remove`, and replacing or removing an installed skill that differs from this version's.

## Read the results

Each line is one record. The last line is always a `result` or an `error`, and it is the one to
read. Commands that send data print a `plan` record first, then `progress` records. Log lines go
to stderr, so do not merge it into the records with `2>&1`. [Output and exit
statuses](../reference/output.md) lists the records and fields.

The exit status says whether the command ran. It does not say whether the rows succeeded. A
run with failed rows, or one stopped early by a signal, still exits 0. Sending a Gemini batch exits
1 when Google refused it or it may not have arrived. Check `run_state` and `job_counts`. To send
failed rows again, see [Deal with failed rows](failures.md). Each resend needs a new preview and
`--yes`.

## Repeat a command safely

| If the script repeats | What happens |
| --- | --- |
| `project create` | It refuses, because the name exists. |
| `recipe create` | It refuses, because the name exists. |
| `run start --dry-run` | It saves another preview with a new ID. Nothing is sent. |
| `run apply --id` | With the same ID, nothing is sent. You get the run that the first apply made. |
| `run start --yes` | Without a preview, all rows are sent and paid for again. |
| `run export` | It writes a new file. |

Use a saved preview rather than `--yes` on `run start`.

## Check whether a preview was applied

A script that lost its output, or was killed, checks the preview before it does anything else:

```bash
genmaster run apply --id <plan-id> --dry-run
```

This rechecks the preview and sends nothing. If it was applied, the output says `already applied;
applying it again sends nothing`, says how many rows were approved, and names the run. With `--output jsonl`, read `applied` in the
`plan` record: it is `true` or `false`.

To get the recorded result of an applied preview, run `run apply --id <plan-id>` without `--yes`. From a
script, a preview that was never applied then fails with `Permission required.` and sends nothing.
Neither form sends rows that are still waiting. For those, preview `run resume`.

Take the run's name from the result, not from the preview. Names are made from the time, so a run
started in the same second as another of its recipe gets `-2` added.

## Keys in CI

GenMaster reads the key from the environment variable named by `--api-key-env`. Set that
variable from your CI system's secret store. No option takes the key itself, so it stays
out of your script. A key saved in the project's `.env` file wins over the environment. See
[Connect a model](provider.md).

## When it goes wrong

- **The script stops at `project create`.** The name is taken. See [Run it every
  night](#run-it-every-night).
- **A command exits 1 and asks for a flag.** It needs your permission. Add the flag only if you
  mean it.
- **The command succeeds but rows failed.** Read `run_state` and `job_counts`, then see [Deal with
  failed rows](failures.md).

The exact entries are under [`run start`](../commands/run.md#genmaster-run-start),
[`run apply`](../commands/run.md#genmaster-run-apply),
[`run export`](../commands/run.md#genmaster-run-export) and
[Errors and fixes](../reference/errors.md).
