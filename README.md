<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/rcverse/GenMaster/v0.3.0/docs/assets/banner-dark.png">
  <img alt="GenMaster: batch LLM jobs without writing another script. A spreadsheet of study titles, with a decision and a reason added to each row." src="https://raw.githubusercontent.com/rcverse/GenMaster/v0.3.0/docs/assets/banner-light.png">
</picture>

**English** · [简体中文](README.zh-CN.md)

# GenMaster

A Python command-line tool that runs one LLM task over every row of an Excel or CSV file, or every file in a folder.
You see what will be sent before you pay, and every row comes back with its answer or the reason it has none.

[![PyPI version](https://img.shields.io/pypi/v/genmaster)](https://pypi.org/project/genmaster/)
[![Python versions](https://img.shields.io/pypi/pyversions/genmaster)](https://pypi.org/project/genmaster/)
[![CI](https://github.com/rcverse/GenMaster/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/rcverse/GenMaster/actions/workflows/ci.yml)
[![Licence](https://img.shields.io/pypi/l/genmaster?label=licence)](https://github.com/rcverse/GenMaster/blob/main/LICENSE)

[Website](https://rcverse.github.io/GenMaster/) |
[Documentation](https://rcverse.github.io/GenMaster/docs/) |
[Your first run](https://rcverse.github.io/GenMaster/docs/tutorial/) |
[All commands](https://rcverse.github.io/GenMaster/docs/reference/commands/) |
[Set it up with your coding agent](#with-a-coding-agent)

It is for work such as screening papers, coding survey answers, sorting support tickets or pulling
facts out of PDFs: the same question, asked of hundreds or thousands of independent rows.

## Install

GenMaster needs Python 3.12 or later on macOS or Linux, or WSL on Windows. You bring an API key for
Gemini, OpenAI or a compatible service, or
[a model on your own computer](https://rcverse.github.io/GenMaster/docs/how-to/local-models/), which needs no key.

### From the terminal

```bash
uv tool install genmaster    # or: pipx install genmaster
genmaster setup              # six questions, then a preview of your first five rows
```

Setup asks for your table, your prompt, the columns to send, what should come back, the model and the key. It sends
nothing. It ends with the command that sends those five rows.

To give everything at once instead, use `run one-shot`. This previews five rows and prints the command that sends
them:

```bash
genmaster run one-shot --data abstracts.csv --recipe-name screen --prompt-mode default \
  --prompt-instructions prompt.txt --field title --field abstract \
  --api-key-env GEMINI_API_KEY --limit 5 --dry-run
```

### With a coding agent

GenMaster comes with a skill that teaches a coding agent to run it, and to ask you before it reads
your data or sends anything. Give your agent this:

```text
Read https://github.com/rcverse/GenMaster/blob/main/docs/for-agents.md
and help me install and set up GenMaster.
```

### Why not just ask your agent?

For ten rows, ask it. For hundreds, it has to read them all in one long chat, or write you another script. With
GenMaster every row gets the same prompt in a request of its own. You approve a preview before anything is sent, no
row goes missing, and a run that stops halfway carries on without sending finished rows again. Your agent can run
GenMaster for you, so you keep the conversation as well.

## Example, step by step

Setup saves a project and a recipe. You can also make them yourself, which is the way to work when you want several
recipes. Which of these twelve abstracts belong in a review of caffeine and cognitive performance? The recipe
names the prompt, the columns to send, the shape of the response and the model:

```bash
genmaster project create review --data abstracts.csv
genmaster recipe create review v2 --prompt-mode default \
  --prompt-instructions screen-v2.txt --field title --field abstract \
  --structured-output --schema schema.json --api-format gemini \
  --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY --concurrency 2
```

Preview the first four rows. Nothing is sent:

```console
$ genmaster run start review --recipe v2 --limit 4 --dry-run
❯ GenMaster.  ▶ Run preview

  4 of 12 rows would be sent to 127.0.0.1:8797. Nothing has been sent.

▤ Data
  Rows        the first 4 of 12, from source.csv
  Sends       columns title, abstract · no files

◉ Recipe · v2
  Prompt      system_prompt.txt
  Response    structured output, checked against the schema

⇄ Model
  To          gemini · gemini-3.1-flash-lite · http://127.0.0.1:8797
  Key         ✓ GEMINI_API_KEY found in your environment
  Request     response_format=json (schema: schema.json), store=false

▶ Run
  Name        v2-production-20261223-175940 (new)
  Settings    2 at a time · up to 3 retries

→ Send exactly this
  Spending requires the user's approval of this plan.
    genmaster --workspace ~/caffeine-review/genmaster run apply --id 595409038cdc9f45
```

Apply that preview, read the four responses, then send the other eight rows of the same run and
export:

```bash
genmaster run apply --id 595409038cdc9f45 --yes
genmaster run inspect review v2-production-20261223-175940 --answers
genmaster run resume review v2-production-20261223-175940 --scope pending --dry-run
genmaster run apply --id 3f2937f06bb57b5f --yes
genmaster run export review v2-production-20261223-175940
```

The workbook has your columns, followed by one for each property in the schema and one for the row's status.
These are four of its twelve rows, without the abstracts and the status:

| id | title | decision | reason |
|---|---|---|---|
| 1 | Caffeine and working memory: an RCT | include | Adult RCT with placebo. |
| 2 | Coffee and a PhD: a seven-year self-study (n = 1) | exclude | A study of one person. |
| 3 | Espresso and maze performance in rats | exclude | Animal study. |
| 11 | Thinking you had coffee | maybe | Nobody actually had caffeine. |

The abstracts are invented. The output is real, recorded against a local server that gives scripted
responses, so it says nothing about a model's accuracy. Follow
[Your first run](https://rcverse.github.io/GenMaster/docs/tutorial/) in the documentation with your
own CSV or Excel file.

## How it works

**A recipe is the saved setup.** It holds the prompt, the columns to send, the model and how to run
it, as plain files in your project. To try another wording or another model, make a second recipe and
[compare the two](https://rcverse.github.io/GenMaster/docs/how-to/compare/) on the same sample of rows,
side by side in one workbook.

**A preview comes before the spending.** `--dry-run` shows how many rows would go, which columns, to which
service and with which settings, and prints an ID. Applying the ID runs it. If the CSV, prompt or
settings have changed since, GenMaster refuses. Attached files are the exception, because they are read
when they are sent. Applying the same ID twice sends nothing twice.

**A run survives interruptions.** Requests go out several at a time. Finished rows stay finished if you
press Ctrl-C or lose power, and you can send the rest later. GenMaster repeats a request by itself only
when it never left your computer, or when the provider replied 429, or 503 with a time to try again.
Timeouts and other failures wait for
[your decision](https://rcverse.github.io/GenMaster/docs/how-to/failures/), because you may already
have paid for them.

**Everything is on disk.** Each run keeps frozen copies of the recipe and the CSV rows, and an append-only
`events.jsonl` with every request, response and decision. There is no database, account or server.

## What it supports

| Feature | Options |
|---|---|
| API formats | `gemini`, `openai-responses` and `openai-chat`, at Google, OpenAI or any service that documents one of these formats |
| Input | Excel (`.xlsx`), CSV, or a folder with one row for each file. Rows can attach PDFs, images, audio and other files your provider accepts |
| Responses | Free text, or JSON checked against your JSON Schema |
| Execution | Concurrent requests, or Google's asynchronous batch service |
| Export | Excel, CSV and JSON Lines |
| Automation | Every step without prompts, with JSON Lines output for scripts and agents |

## Limits

- Each request holds one row. GenMaster cannot find themes across rows, remove duplicates or compare
  one row with another.
- It checks the shape of a response, not whether the response is right. Read a sample yourself.
- It does not estimate cost. It records the tokens your provider reports.
- There is no conversation, tool use, image or audio output, or switching between providers.
- The workspace holds your data and the responses unencrypted. Keep it private.

[Data, cost and limits](https://rcverse.github.io/GenMaster/docs/data-and-cost/) says exactly what is
sent, what can be charged and what is repeated.

## Documentation

- Start with [Install](https://rcverse.github.io/GenMaster/docs/install/) and
  [Your first run](https://rcverse.github.io/GenMaster/docs/tutorial/).
- Follow the job step by step:
  [bring your data](https://rcverse.github.io/GenMaster/docs/how-to/data/),
  [write a recipe](https://rcverse.github.io/GenMaster/docs/how-to/recipe/),
  [connect a model](https://rcverse.github.io/GenMaster/docs/how-to/provider/),
  [try a few rows](https://rcverse.github.io/GenMaster/docs/how-to/try/),
  [run the rest](https://rcverse.github.io/GenMaster/docs/how-to/run/) and
  [export the responses](https://rcverse.github.io/GenMaster/docs/how-to/export/).
- Understand [how GenMaster works](https://rcverse.github.io/GenMaster/docs/concepts/).
- Look up [any command](https://rcverse.github.io/GenMaster/docs/reference/commands/),
  [any option](https://rcverse.github.io/GenMaster/docs/reference/options/),
  [a setting](https://rcverse.github.io/GenMaster/docs/reference/settings/),
  [a status](https://rcverse.github.io/GenMaster/docs/reference/statuses/),
  [a file](https://rcverse.github.io/GenMaster/docs/reference/files/) or
  [an error](https://rcverse.github.io/GenMaster/docs/reference/errors/).

## Development

GenMaster is in beta. From a checkout:

```bash
uv sync
uv run pytest
uv run ruff check
uv run pyright
```

The tests make no paid model calls. [AGENTS.md](https://github.com/rcverse/GenMaster/blob/main/AGENTS.md)
describes the architecture and the rules for changes. Report problems in
[Issues](https://github.com/rcverse/GenMaster/issues).

Released under the [MIT licence](https://github.com/rcverse/GenMaster/blob/main/LICENSE).
