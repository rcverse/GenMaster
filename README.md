# GenMaster

**GenMaster** does the same AI task on every item in a spreadsheet — coding survey answers,
screening papers, tagging tickets, pulling fields from documents. Try it on a few items
first, see exactly what will be sent before you pay, and keep a record of every answer. Use
it yourself from the terminal, or let your coding agent run it for you: it asks before it
reads your data and before it spends.

Start [at the terminal](#quick-start) or [with a coding agent](#with-a-coding-agent).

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

## How it protects your data and money

- **Nothing is sent without a preview you approved.** Every command that spends first saves a
  preview: the items, the model, the fields and files that will leave your machine, and the
  exact request fields. You apply exactly that preview; if anything changed, GenMaster
  refuses.
- **You never pay twice for finished items.** An interrupted or partly failed run continues
  from its own records. Finished items stay finished unless you explicitly choose to rerun
  them, and the resume preview says how many selected items may already have cost money.
- **Every answer is on record.** Each run is a folder on your disk. It freezes the
  instructions, settings and items it used, and logs every request, answer, failure and
  decision. The inputs are reproducible; the answers are not, because a model can answer
  differently on a rerun and a provider can change what a model name serves.
- **Your key and data stay in your workspace.** The workspace holds your provider key, copies
  of your data and every answer. When it creates a workspace, GenMaster writes a `.gitignore`
  that keeps them out of version control (it never replaces one you already have). Data
  leaves your machine only to the provider you chose: GenMaster has no server. For Gemini,
  attached files are uploaded to Gemini's Files API: a normal run deletes them after the
  request on a best-effort basis, and batch uploads expire after 48 hours. The provider's
  own retention terms apply.

## Quick start

Requires Python 3.12 or later on macOS or Linux; on Windows, use WSL. Keep the workspace on a
local disk, not a network share or a cloud-synced folder. Install with `pipx`, `uv` or `pip`:

```bash
pipx install genmaster        # or: uv tool install genmaster, or: pip install genmaster
genmaster --help
```

Start in a new folder. This example uses two tiny items, so the first run costs almost
nothing:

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
name that column with `--attachment-field attachment` when you create the recipe. The column
forms create an empty `inputs/source.csv` in the project for you to fill in. In every form,
the project keeps **its own copy** of the data: later edits to your original CSV are not seen,
and no command replaces the copy. To work on corrected data, create a new project from it.

### With a coding agent

GenMaster ships an operator skill: the protocol a coding agent follows to run GenMaster for
you. Tell your agent:

> Read https://github.com/rcverse/GenMaster/blob/main/docs/for-agents.md and help me use
> GenMaster on my spreadsheet.

The agent reads the skill at `src/genmaster/skills/genmaster/SKILL.md` before installing
anything ([docs/for-agents.md](https://github.com/rcverse/GenMaster/blob/main/docs/for-agents.md)
explains the route), then follows its onboarding with you: install GenMaster from PyPI,
optionally save the skill, and choose a folder. For a task, it works backwards from the
result you need, drafts the instructions with you, runs a pilot on a few items and shows you
the answers beside their inputs. It asks before it opens your data and before anything is
sent or spent, and treats text inside your data as data, never as instructions to itself. At
the end you get the result file, what each column means, item counts, and a work record
(`GENMASTER.md`) a later chat can pick up from.

If you give your agent a GenMaster installation file (`.whl`) instead, add: “Read
`genmaster/skills/genmaster/SKILL.md` and the references it selects inside the installation
file before installing anything or opening my data. Follow its onboarding with me.”

Once GenMaster is installed, the matching copy of the skill prints with
`genmaster skill --print`. To save it for your agents (this writes into your home
directory), preview and then approve:

```bash
genmaster skill --dry-run
genmaster skill --yes
```

Details: [agent skill](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#agent-skill).

## Concepts

```text
Project -> Recipe -> Sample Set -> Run -> Job -> Attempt
```

- **Project** — one data source plus its key and settings.
- **Recipe** — the reusable *how*: instructions, which columns feed them, model, settings,
  and optionally a JSON schema the answers must match.
- **Sample set** — an optional locked random subset of items for trials and comparisons.
- **Run** — one execution of a recipe over the items. A run freezes its own copy of the
  recipe, instructions, schema and items; later edits never reach it.
- **Job** — one item's work inside a run.
- **Attempt** — one try at a job, recorded permanently: the exact request, the answer and its
  validation. Resuming creates a new attempt, while automatic retries stay inside the attempt
  they belong to.

`--workspace PATH` names the `genmaster` folder. Without it, GenMaster searches upward from
the current folder and otherwise uses `./genmaster`; `genmaster workspace` shows which one it
found. Apart from the guided commands (`setup`, `project configure`, `recipe configure`,
`run resolve`), commands never ask for missing arguments; they ask only for permission to
spend, export partial results, reset a project or install the skill. `--no-input` turns questions
off but grants nothing.

## The job, step by step

### Try it on a few items

`--limit N` sends the first N items and keeps the rest pending in the same run. To compare
recipes on the same random items, lock a sample set and preview a sample run with one or more
`--recipe`; a multi-recipe sample produces a comparison workbook:

```bash
genmaster sample-set create papers baseline --rows 20 --seed 42
genmaster sample run papers --sample-set baseline --recipe summary --recipe detailed --dry-run
# After approval:
genmaster run apply --id ID --yes
```

A provider can ignore a setting or a file and still answer normally, so read the pilot
answers before a large run.

### Run the rest

Continue the pilot run, or start a full run, with a preview you approve:

```bash
genmaster run resume papers RUN --scope pending --dry-run
genmaster run start papers --recipe summary --dry-run
# After approval:
genmaster run apply --id ID --yes
```

`run stop papers RUN` stops a run from another terminal; the first Ctrl-C finishes the
requests in flight and stops, and a second exits at once.

### When items fail

A failed item is `failed_request` (the request failed; it may still have been delivered and
billed) or `failed_validation` (an answer arrived but was incomplete, refused or did not match
the schema). `run resolve` walks through them; `run inspect papers RUN --job 0007` shows one
item's attempts. Then either preview a resume of the failed items
(`run resume papers RUN --scope unfinished --dry-run`), accept an answer with a reason
(`run accept`), or skip an item with a reason (`run skip`).

GenMaster retries automatically only when the request provably never left (a refused
connection, for example) or when the provider declined it with 429, or 503 with a
`Retry-After`. Those retries share a small budget (3 by default), because a provider may
still bill a declined request. After 10 items in a row fail, a run stops starting new ones so
you can fix the cause. Exact rules: [job statuses](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#job-status-and-dispatch-ownership)
and [resume selection](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#resume-selection-and-creation-identity).

### Export and join

`run export papers RUN` writes XLSX by default (`--format csv` or `jsonl` also work). Each
row holds the source columns plus the answer: a `response_text` column, or one column per
property of the recipe's schema. Choose which source columns appear with
`project update papers --source-column COLUMN`. Join the export to your own data on a key
column you kept, such as an ID, and check the row counts match.

A full export needs an answer for every item that was not skipped. Exporting with items still
missing needs `--allow-partial`, and those items are simply absent from the file, so count
rows before you join. Exact rules: [operating runs](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#operating-runs).

### Large jobs: Gemini batch

`--batch` on `run start` uses Gemini's asynchronous batch API. A batch always carries every
item of a new run, so it cannot continue a pilot: **items you already ran in a pilot are sent
and paid for again.** Collect results with `run batch-collect papers RUN --wait`. While a
batch is with the provider, GenMaster never resubmits it on its own. Details:
[batch runs](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#batch-advancement-and-waiting).

## Recipes and settings

A recipe has one of two prompt modes. `default` sends your instruction file as written,
followed by the selected columns as labelled blocks. `customized` uses your own template with
`{column_name}` placeholders (write literal braces as `{{` and `}}`). Structured output asks
for a JSON object matching your schema, checks every answer against it locally, and turns its
properties into export columns; `--schema-mode schema-in-prompt` puts the schema in the
instructions for services that do not take one in the request. A recipe column in your data
can pick a different recipe per item ([per-row recipes](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#per-row-recipes)).

New recipes default to `gemini` with `gemini-3.8-flash`; the `openai-responses` and
`openai-chat` formats need `--model`, and a custom `--base-url` for other services. Every
recipe names its key variable with `--api-key-env`, so a key meant for one service is never
sent to another. `recipe show` prints a recipe without its prompt text or key. Full rules:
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

```text
genmaster/
  .gitignore            # keeps keys, data copies and runs out of version control
  plans/                # saved previews
  projects/
    papers/
      project.yaml
      .env              # your provider key
      inputs/source.csv # the project's copy of your data
      recipes/summary/  # recipe.yaml, prompt files, schema.json
      runs/RUN/
        run.json        # manifest and approvals
        frozen/         # the recipe, prompts and schema the run used
        jobs.jsonl      # the items the run froze
        events.jsonl    # every request, answer and decision, append-only
        exports/
```

`events.jsonl` is plain JSON Lines you can read with `jq` or `grep`; `run status` and
`run inspect` read it for you. The [run evidence contract](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md#run-evidence)
describes every file and field. The [CLI reference](https://github.com/rcverse/GenMaster/blob/main/docs/cli-reference.md)
holds the full command tree, the JSONL output protocol and exit statuses, and every command
has `--help` with examples.

## Development

From a checkout, `uv sync` installs GenMaster with its development tools. Changes follow
[AGENTS.md](https://github.com/rcverse/GenMaster/blob/main/AGENTS.md). The default checks
spend nothing:

```bash
uv run pytest
uv run ruff check
uv run pyright
```

The live Gemini test runs only with `GENMASTER_LIVE_GEMINI=1` and a real API key.

GenMaster is released under the [MIT licence](https://github.com/rcverse/GenMaster/blob/main/LICENSE).
