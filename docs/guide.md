# GenMaster user guide

[Quick start](#quick-start) · [Using an agent](#with-a-coding-agent) · [Running and recovering](#the-job-step-by-step) · [Recipes](#recipes-and-settings) · [Worked example](tutorial.md)

An **item** is one row of your spreadsheet (a CSV file): one survey answer, one paper, one
ticket. Each item is sent on its own to Gemini, or to any service that documents the OpenAI
Responses or Chat Completions API, and each answer comes back as new columns you can join to
your own data.

GenMaster helps you settle your instructions on real items: try them on a few, compare
versions side by side on the same sample, then run the rest. It does not score answers
against labels or measure accuracy; judging the answers stays with you.

It is the wrong tool when the work needs several items at once (finding themes, removing
duplicates, statistics), when you need conversation or memory between items, tool calls,
image or audio output, or a cost estimate; check your provider's pricing yourself.

## Data, consent and cost

- **Before sending**, use `--dry-run` to save and review the selected items, model, fields,
  file paths and request settings. Apply the saved ID after checking them. If the planned
  request changes, GenMaster requires a fresh preview. Attachments are read at execution.
- **When continuing a run**, finished items stay finished unless you explicitly select
  them for a rerun. Check the resume preview for possible previous charges. A separate
  provider batch starts afresh and includes pilot items again.
- **For each run**, GenMaster freezes instructions, settings and items and records
  requests, answers, failures and decisions. A provider can change the model behind a
  name, and identical requests can produce different answers.
- **On your computer**, keep the workspace private. It contains the source CSV, records
  and any project key you saved. GenMaster creates a protective `.gitignore` in a new
  workspace and preserves an existing one. Check your own ignore rules before sharing.
- **Outside your computer**, GenMaster sends requests to the configured provider.
  Anything a coding agent opens may also reach that agent's model provider. Permission
  to inspect your files and permission to send requests are separate decisions.
  Gemini attachments use the Files API. Normal runs try to delete uploads after the
  request. Batch uploads expire after 48 hours. Provider retention terms apply.

## Quick start

Requires Python 3.12 or later on macOS or Linux; on Windows, use WSL. Keep the workspace on a
local disk, not a network share or a cloud-synced folder. Install with `pipx`, `uv` or `pip`:

```bash
pipx install genmaster        # or: uv tool install genmaster, or: pip install genmaster
genmaster --help
```

Create a folder and two sample items for a small paid run:

```bash
mkdir genmaster-demo
cd genmaster-demo
mkdir prompts
cat > papers.csv <<'CSV'
title,abstract
Local example A,A short example about learning.
Local example B,A short example about feedback.
CSV
cat > prompts/system.txt <<'PROMPT'
Summarise each row in one sentence. Use only the supplied title and abstract.
PROMPT
```

Create the project and its recipe (the instructions and settings), then enter your Gemini API
key. The recipe's `--api-key-env` names the variable that holds the key; `project configure`
asks for the value in your terminal and stores it in the project's `.env`. Never paste a key
into a command or a chat. A request reads its key from the project's `.env` first, then the
process environment. None of these commands spends anything:

```bash
genmaster --workspace ./genmaster workspace
genmaster --workspace ./genmaster project create papers --data papers.csv
genmaster --workspace ./genmaster recipe create papers summary \
  --prompt-mode default --prompt-instructions prompts/system.txt \
  --field title --field abstract --no-structured-output --api-key-env GEMINI_API_KEY
genmaster --workspace ./genmaster project configure papers --section api-key
genmaster --workspace ./genmaster run start papers --recipe summary --limit 2 --dry-run
```

The dry run saves a preview and prints its `plan_id`. Read it: the items, model, fields and
whether the key was found. If you agree to send those fields to the provider, apply exactly
that preview, replacing `ID` with its `plan_id`:

```bash
# Only after approving the preview:
genmaster --workspace ./genmaster run apply --id ID --yes
```

The result names the run. Replace `RUN` below with that name (or find it with `run list`).
These commands read local files only:

```bash
genmaster --workspace ./genmaster run list papers
genmaster --workspace ./genmaster run status papers RUN
genmaster --workspace ./genmaster run inspect papers RUN
genmaster --workspace ./genmaster run export papers RUN
```

The export lands under the run's `exports/` folder. Repeating an applied `ID` without
`--yes` shows what it created and spends nothing.

### Other setup routes

`genmaster setup` walks through the project, a first recipe and the key on one terminal page.
`project create` takes exactly one source form:

```bash
genmaster project create papers --data papers.csv               # a CSV you already have
genmaster project create images --data ./images --recursive     # one item per file
genmaster project create notes --column title --column body     # an empty CSV to fill in
genmaster project create attachments --empty-source             # id and attachment only
```

A folder source writes one row per file with its absolute path in the `attachment` column;
name that column with `--attachment-field attachment` when you create the recipe. In every
form, the project keeps **its own copy** of the data: later edits to your original CSV are not
seen, and no command replaces the copy. To work on corrected data, create a new project from it.

### With a coding agent

GenMaster ships an operator skill: the protocol a coding agent follows to run GenMaster for
you. Tell your agent:

```text
Read https://github.com/rcverse/GenMaster/blob/main/docs/for-agents.md
and help me install and set up GenMaster.
```

After onboarding, describe your task separately.

The agent reads the skill at `src/genmaster/skills/genmaster/SKILL.md` before installing
anything ([docs/for-agents.md](https://github.com/rcverse/GenMaster/blob/main/docs/for-agents.md)
explains the route), then follows its onboarding with you: install GenMaster from PyPI,
optionally save the skill, and choose a folder. Standalone setup also covers choosing a
provider, entering a key privately and a separately approved three-row connection trial.
When you bring a task, the agent drafts the instructions with you from the
result you need, runs a pilot on a few items and shows you the answers beside their inputs.
It asks before it opens your data and before anything is sent or spent, and treats text
inside your data as data, never as instructions to itself. At the end you get the result
file, what each column means, item counts, and a work record (`GENMASTER.md`) to resume from.

If you give your agent a GenMaster installation file (`.whl`) instead, add: “Read
`genmaster/skills/genmaster/SKILL.md` and the references it selects inside the installation
file before installing anything or opening my data. Follow its onboarding with me.”

Once GenMaster is installed, `genmaster skill --print` prints the matching copy of the skill.
To save it for your agents, which writes into your home directory, preview with
`genmaster skill --dry-run`, then approve with `genmaster skill --yes`. Details:
[agent skill](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#agent-skill).

## Concepts

You can edit a recipe for the next experiment. Each run keeps its own frozen copy,
so changing the recipe leaves existing runs intact. Resuming adds attempts to the
same record. The sample set is optional.

```text
Project -> Recipe -> Sample Set -> Run -> Job -> Attempt
```

- **Project** — one data source plus its key and settings.
- **Recipe** — the reusable *how*: instructions, columns, model, settings, optional schema.
- **Sample set** — an optional locked random subset of items for trials and comparisons.
- **Run** — one execution of a recipe over the items, frozen when it is created.
- **Job** — one item's work inside a run.
- **Attempt** — one try at a job, with its validation. Resuming creates a new attempt, while
  automatic retries stay inside the attempt they belong to.

`--workspace PATH` names the `genmaster` folder; without it, GenMaster searches upward from
the current folder, then uses `./genmaster` (`genmaster workspace` shows which). Apart from
the guided `setup`, `project configure`, `recipe configure` and `run resolve`, commands ask only
for permission to spend, export partial results, reset a project or install the skill.
`--no-input` turns questions off but grants nothing.

## The job, step by step

**Try it on a few items.** `--limit N` sends the first N items and keeps the rest pending in
the same run. To compare recipes on the same random items, lock a sample set
(`sample-set create papers baseline --rows 20 --seed 42`) and preview a `sample run` with two
or more `--recipe`; it produces a comparison workbook.

**Run the rest.** `run resume papers RUN --scope pending --dry-run` continues the pilot run,
and `run start papers --recipe summary --dry-run` begins a full one; apply the preview once
you approve it. `run stop papers RUN` stops a run from another terminal; the first Ctrl-C
finishes the requests in flight and stops, and a second exits at once.

**Choose what to resume.** Check `genmaster run status papers RUN`. Use
`genmaster run inspect papers RUN --job JOB` to see an individual attempt and its
delivery evidence. A timeout can leave you without an answer even when the provider
received and billed the request.

| What to send | Resume options |
|---|---|
| Pending items only | `--scope pending` |
| Pending items and every failed item, including invalid answers | `--scope unfinished` |
| Specific eligible items within that scope | Add `--job JOB` for each one |

Preview first. Check the failure reasons and count of possibly billed items.
Approving that preview authorises sending all selected items, including any failed
ones. A provider can charge again. Use `--rerun-resolved` deliberately if you want
to reprocess completed, accepted or skipped items.

**When items fail.** A failed item is `failed_request` (the request failed; it may still have
been delivered and billed) or `failed_validation` (an answer arrived but was incomplete,
refused or did not match the schema). `run resolve` walks through them: preview a resume of
the failed items, accept an answer with a reason, or skip the item with a reason. GenMaster
retries automatically only when the request provably never left, or when the provider
declined it with 429, or 503 with a usable `Retry-After`. Those retries share a small budget (3 by
default), because a provider may still bill a declined request. After 10 items in a row
fail, a run stops starting new ones so you can fix the cause.

**Export and join.** `run export papers RUN` writes XLSX by default (`--format csv` or
`jsonl` also work): the source columns plus a `response_text` column, or one column per
property of the recipe's schema. Join it to your own data on a key column you kept, such as
an ID, and check the row counts match. An incomplete export requires explicit permission
(`--allow-partial` for unattended use) and omits missing items. Check for skipped items too.
Use distinct source and answer column names to avoid collisions. The export writes a
separate file and leaves the source untouched.

**Large jobs: Gemini batch.** `--batch` on `run start` uses Gemini's asynchronous batch API. A
batch always carries every item of a new run, so **items you already ran in a pilot are sent
and paid for again.** Collect results with `run batch-collect papers RUN --wait`; while a
batch is with the provider, GenMaster never resubmits it on its own. Stopping the
local process leaves the provider job running. A live or uncertain submission blocks
conflicting work. Check the provider before considering abandonment.

Exact rules: [operating runs](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#operating-runs),
[job statuses](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#job-status-and-dispatch-ownership),
[resume selection](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#resume-selection-and-creation-identity)
and [batch runs](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#batch-advancement-and-waiting).

### Watch the terminal workflow

These short recordings use the [tutorial files](tutorial.md) and a local server with
scripted replies. They show guided setup and a full twelve-item run.

[Choose inputs and a schema](assets/setup.gif) · [Read a preview](assets/preview.gif) ·
[Watch progress](assets/progress.gif)

## Recipes and settings

A recipe has one of two prompt modes. `default` sends your instruction file as written,
followed by the selected columns as labelled blocks and an optional literal user suffix.
`customized` requires a user template and allows an optional instruction template with
`{column_name}` placeholders (write literal braces as `{{` and `}}`). Structured output asks
for a JSON object matching your schema, checks every answer against it locally, and turns its
properties into export columns; `--schema-mode schema-in-prompt` puts the schema in the
instructions for services that do not take one in the request. A recipe column in your data
can pick a different recipe per item ([per-row recipes](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#per-row-recipes)).

New recipes default to `gemini` with `gemini-3.8-flash`; the `openai-responses` and
`openai-chat` formats need `--model`, and a custom `--base-url` for other services. Every
recipe names its key variable with `--api-key-env`, so choose a distinct variable for each
service and check the endpoint before sending. `recipe show` prints a recipe without its
prompt text or key. Full rules:
[generation parameter contract](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#generation-parameter-contract).

### Settings and your provider

GenMaster's settings don't control the model directly. Each one becomes a named field in the
request, and your provider decides what that field does. The preview lists every field a run
will send. Before relying on a setting, find its field in your provider's API documentation
for the format and model you use:

| The provider's documentation… | Do this |
| --- | --- |
| describes that field | use the GenMaster setting |
| offers the same control under another name or shape | leave the setting unset, and write the provider's own field under `generation.extra_body` |
| says the field is ignored, or never mentions it | leave the setting unset; the provider may offer no equivalent |

Structured output and attachments are different: GenMaster does real work for them, so extras
can't replace them. If your provider doesn't accept a schema in the request, use
`schema-in-prompt`. If it doesn't accept a file type, choose another format or provider, or
convert the files before the run. A provider can ignore a field or a file and still answer
normally. Run a few items and read the answers before a large run.

### Attachments

A recipe can name columns that hold file paths (images, PDFs, audio, video); a blank cell means
no file for that item. GenMaster keeps no list of allowed file types: the provider decides.
Files are not copied into the workspace; they are read when the run sends them, so keep them
unchanged after the preview, and use absolute paths.

## Files on disk

Each run's `events.jsonl` holds every request, answer and decision as JSON Lines you can read
with `jq` or `grep`. The [run evidence contract](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#run-evidence)
shows the workspace tree and every file and field; the [CLI reference](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md)
holds the command tree, output protocol and exit statuses. Every command has `--help`.

