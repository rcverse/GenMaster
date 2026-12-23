# Run it from a script

Every GenMaster task can run without a terminal, for example in a scheduled task or in CI.
This page gives one complete script and the rules that keep it from sending more than you
meant. A [coding agent](agent.md) is different. It follows its own instructions and asks
you to approve each preview.

## A complete script

The script creates a project, previews, sends the rows, checks them and exports. It expects
`papers.csv`, with `id` and `title` columns, and `instructions.txt` beside it.

> [!IMPORTANT]
> `--yes` in a script approves the preview before anyone has read it. Try the recipe by
> hand first, and check what data the script will be given.

```bash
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
  echo "Not every row has an answer. Look at run $run." >&2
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
id,title,response_text
P1,Tides,summary::role
P2,Moss,summary::role
P3,Lichen,summary::role
```

`summary::role` is the stand-in's scripted answer. When the stand-in rejects one row, the
script prints this and exits with status 1:

```console
$ ./screen.sh
{"run_state":"needs_resolution","job_counts":{"completed":2,"failed_request":1}}
[...]
Not every row has an answer. Look at run summary-production-20261223-142906.
```

## Run it every night

The script above works once, because `project create` refuses a name that exists. A project also
never picks up later changes to your CSV. So give each night its own project. Name it by date and use
that name wherever the script says `papers`:

```bash
project="papers-$(date +%F)"
```

This also protects you. If the job starts twice on one day, the second start is refused before
anything is sent. Give each night's project only the rows you want sent, since every row in it is sent
and may be paid for.

`cron` starts jobs in your home folder with very few settings. At the top of the script, go to its own
folder and say where the programs are:

```bash
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
```

`command -v genmaster` and `command -v jq` print where yours are. The key has to reach the job too, for
example from a file that only you can read. See [Keys in CI](#keys-in-ci).

## Global options

Put these before the command. `genmaster run list papers --output jsonl` is a usage error.

| Option | What it does |
| --- | --- |
| `--workspace PATH` | Names the workspace, so the result does not depend on the current folder. |
| `--output jsonl` | Prints one JSON record per line. It also never prompts. |
| `--no-input` | Never prompts. You need it only with the default human output. |

## Permission flags

Neither `--output jsonl` nor `--no-input` grants permission. A command that needs a flag
and does not get it exits 1, and the error names the flag.

| Flag | What it allows |
| --- | --- |
| `--yes` | Sending data and spending. Also installing the agent skill. |
| `--allow-partial` | Exporting a run that has pending or failed rows. |
| `--force` | Deleting with `project reset` or `project remove`. Replacing an installed skill. |

## Read the results

Each line is one record. The last line is always a `result` or an `error`, and it is the one to
read. Commands that send data print a `plan` record first, then `progress` records. Log lines go
to stderr, so do not merge it into the records with `2>&1`. [Output and export
formats](../reference/output.md) lists the records and fields.

The exit status says whether the command ran. It does not say whether the rows succeeded. A
run with failed rows, or one stopped early by a signal, still exits 0. Check `run_state`
and `job_counts`. To send failed rows again, see [Deal with failed rows](failures.md). Each
resend needs a new preview and `--yes`.

## Repeat a command safely

| If the script repeats | What happens |
| --- | --- |
| `project create` or `recipe create` | It refuses, because the name exists. |
| `run start --dry-run` | It saves another preview with a new ID. Nothing is sent. |
| `run apply --id` with the same ID | Nothing is sent. You get the run that the first apply made. |
| `run start --yes`, without a preview | All rows are sent and paid for again. |
| `run export` | It writes a new file. |

So a script that lost its output can run `run apply --id ID` again, without `--yes`, to learn what
happened. If the ID was never applied, the command fails with `Permission required.` and sends
nothing. It never sends rows that are still waiting. For those, preview `run resume`. Use a saved
preview rather than `--yes` on `run start`.

Never start two runs of one recipe in the same second. Run names are made from the time, so
the second fails with `Run '...' already exists.` Start them one at a time. If it has
happened, make a new preview. Do not apply the failed ID again, because it reports the
other run as its own.

## Keys in CI

GenMaster reads the key from the environment variable named by `--api-key-env`. Set that
variable from your CI system's secret store. No option takes the key itself, so it stays
out of your script. A key saved in the project's `.env` file wins over the environment. See
[Connect a provider](provider.md).
