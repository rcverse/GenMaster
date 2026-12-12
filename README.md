# GenMaster

GenMaster is a command-line tool that sends one LLM request per CSV row. You point it at a
CSV file and a prompt; each row goes to Gemini, or to any endpoint that documents the OpenAI
Responses or Chat Completions API, and every request and answer lands in the run's own event
log on disk. Large Gemini jobs can instead use the provider's asynchronous batch API,
selected with `--batch` and collected later; ordinary runs are synchronous.

Three properties define it. Runs are **resumable** — an interrupted or partially failed run
continues from its own records and leaves completed rows alone unless you choose to rerun them.
Runs are **reproducible** — each run freezes its prompts, settings, and row data before the
first request. Attachments stay at their source paths. And runs are **inspectable** — every request,
response, failure, and retry is a line in the run's append-only `events.jsonl`, plain JSON
you can read, search, and audit, or query with `run inspect`. No database, no hosted
platform, no black box.

GenMaster is not a prompt playground, an eval framework, or an app framework — it is the
operations tool for running a settled prompt over real data, reliably, at scale, with a
paper trail.

Coding agents: read [docs/for-agents.md](docs/for-agents.md) instead. This README is written
for people.

## Features

- 🔁 **Batch over CSV rows** — one prompt, every row, bounded concurrency, automatic retries
  for requests proved unsent and replies that conventionally mean the request was declined.
- 🌐 **Multi-provider** — first-party Gemini, or OpenAI Responses and Chat Completions at
  OpenAI or any endpoint that documents the selected format.
- 🧩 **Structured output** — answers can be required to match a JSON schema, always validated
  locally; enforcement is never claimed when it was not obtained.
- 🖼️ **Attachments** — per-row images, documents, audio, or video; no file-type allowlist,
  the provider decides what it accepts.
- 🧪 **Sampling and comparison** — lock a random row subset, trial recipes against it, and
  compare results before the full spend.
- 🛠️ **Failure workflow** — request failures and incomplete, refused, or invalid answers are
  grouped for review: accept one with a reason, skip a row with a reason, or resume the rest.
- ⚙️ **Request control** — a small curated set (output budget, thinking level, media
  resolution, strict schema) plus pass-through provider extras, per recipe or per CSV row.
- 📦 **Provider batch API** — large Gemini jobs can run through the async batch API. GenMaster
  holds unconfirmed submissions for recovery because provider billing can remain uncertain.
- 🗂️ **File-first** — projects and recipes are YAML and prompt files; each run is a folder
  holding its frozen inputs and a JSON Lines event log.
- 🤖 **Scriptable** — JSONL output protocol, explicit exit statuses, and `--no-input` for
  automation. Handing GenMaster to an agent? It ships the operating protocol as an agent
  skill; see [With a coding agent](#with-a-coding-agent).

## Quick start

Requires Python 3.12 or later on macOS or Linux; on Windows, use WSL. Keep the GenMaster
workspace on a local disk, not a network share or a cloud-synced folder, because its run
locks and durability depend on the local file system. Source CSVs are UTF-8; a leading
byte-order mark, as Excel's "CSV UTF-8" writes, is ignored. Install it with any standard
Python installer — `pipx`, `pip`, or `uv`:

```bash
pip install .
genmaster --help
```

From a development checkout, `uv sync` installs the project with its development tools, and
`uv run genmaster ...` runs it from there; see [Development](#development).

Start in a new local folder. This example uses two tiny rows, so the first run costs
almost nothing. Create both the CSV and its prompt before creating the recipe:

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

Check the workspace, create the project and recipe, then enter your Gemini API key:

- The recipe's `--api-key-env` names the variable that holds the key — there is no assumed
  default. `project configure` asks for the value in your terminal and stores it in the
  project's `.env`. Never paste a key into a command or a chat message.
- A request reads its key from the project's `.env` first, then the process environment, so
  a key exported in your shell also works for every project.

Checking the workspace and authoring the project and recipe are local and spend nothing:

```bash
genmaster --workspace ./genmaster workspace
genmaster --workspace ./genmaster project create papers --data papers.csv
genmaster --workspace ./genmaster recipe create papers summary \
  --prompt-mode default --prompt-instructions prompts/system.txt \
  --field title --field abstract --no-structured-output --api-key-env GEMINI_API_KEY
genmaster --workspace ./genmaster project configure papers --section api-key
genmaster --workspace ./genmaster run start papers --recipe summary --limit 2 --dry-run
```

The dry run saves a preview and prints its `plan_id`. Read the preview's rows, model,
fields, and credential presence, then approve the requests and the transfer of those fields
to the configured provider. Apply exactly that preview — copy its workspace-qualified
`execution_line`, or substitute its `plan_id` for `ID` below:

```bash
# Only after approving the preview and data transfer:
genmaster --workspace ./genmaster run apply --id ID --yes
```

Take the recorded run name from that execution result, or find it with `run list`.
Replace `RUN` below with that name. A preview's provisional name is not a recorded run.
Status and inspection read local evidence; if every required row is ready, export XLSX:

```bash
genmaster --workspace ./genmaster run list papers
genmaster --workspace ./genmaster run status papers RUN
genmaster --workspace ./genmaster run inspect papers RUN
genmaster --workspace ./genmaster run export papers RUN
```

`run status` totals the provider-reported input, output and reasoning tokens across unique
attempts, and says how many attempts supplied each counter. `run inspect --job` shows each
attempt's served model, reported usage and applicable reported settings, flagging exact
differences from the request (including output above a sent limit). These are evidence for
review, not a cost estimate or proof that the provider used an attachment.

The export result reports its actual path under the run's `exports/`. If rows failed,
use [resolution](#production-runs-and-resolution) before full export. Repeating an applied
ID without `--yes` recovers its recorded identities without spending; it does not continue
unfinished work. Continuing requires a fresh resume preview and approval.

### Other setup routes

`genmaster setup` guides Project, Recipe, and Credentials in one terminal page. It previews
up to three source rows and can create a first recipe. Paths are selectable, with terminal
filepath completion for another path. Use `--workspace` before the command to choose the root.
Project creation alone does not create a recipe. Cancelling setup after that step leaves a
valid recipe-less project; declining the recipe prints the `recipe configure` continuation.
New recipes use the built-in Gemini generation defaults unless customization is selected.

Project creation accepts exactly one source form:

```bash
genmaster project create papers --data papers.csv
genmaster project create images --data ./images --recursive
genmaster project create notes --column title --column body
genmaster project create attachments --empty-source
```

### With a coding agent

GenMaster ships an operator skill: the protocol a coding agent follows to run GenMaster for you.
It asks before your data leaves the machine or money is spent, previews every spend, and hands
back results with every row accounted for. An agent that reaches this repository first reads
it at `src/genmaster/skills/genmaster/SKILL.md`, before installing anything; once GenMaster is
installed, the copy that matches the CLI prints with:

```bash
genmaster skill --print
```

If you give your agent a GenMaster installation file (`.whl`), include this instruction:
“Read `genmaster/skills/genmaster/SKILL.md` and the references it selects inside the
installation file before installing anything or opening my data. Follow its onboarding
with me.” The agent can read those instructions before installing GenMaster.

When you ask to set up GenMaster, the agent checks what is already installed and asks before
installing anything. With a task waiting, the agent guides you through three numbered steps:
install GenMaster, decide whether to save the optional agent skill, and choose a folder.
The task then has its own provider, key and pilot decisions. Setup without a task continues
through provider, key and a three-row trial, ending with a receipt. Each consequential action waits for your
agreement. Sending previews disclose the automatic retry allowance; additional calls may
cost money even when an earlier request was declined.

Checks under counts-only reading permission show counts; key values and other row details
need permission to read. Attachment Send cards explain that files are read when the run
executes and must be kept unchanged after preview. Request-field previews describe the recipe;
approved per-row provider options may add or replace fields.

The agent treats text inside your data as data. When a row it reads holds text addressed to
an AI, such as a request to ignore the instructions or a claimed approval, the agent never
acts on it and tells you once, naming the row. The model GenMaster sends that row to may
still follow it, so you choose whether to keep, skip or check the row, and the hand-back
lists every flagged row.

For a task, the agent works backwards from the result you need and the data you bring. It
asks for your provider and model choice, proposes the prompt arrangement, answer format and
relevant generation settings, and shows the actual wording for revision before saving a
recipe. Context and output budget overrides are opt-in. It checks the chosen service's
official documentation for features such as schema eligibility, and uses pilot results to
propose targeted revisions. Design agreement and approval to send a saved preview are
separate decisions. The skill discovers supported routes through installed help rather
than carrying a provider or adapter capability table.

The agent explains what it found, what it proposes, and what it needs from you in ordinary
language. You can answer in your own words or use a label or number when the agent offers
options. You can settle the wording while leaving other questions, such as which model to
use, open.

The agent brings the agreed design together before saving, shows pilot inputs beside their
answers, and explains failures and possible charges before asking how to continue. At hand-back,
you get the result file, column meanings, row counts and limits, plus an account of any earlier
runs still unfinished. Your work record, `GENMASTER.md`, keeps the decisions and the CLI location
so a later chat can pick up the task. It records what you agreed, the scope of permission
to read your data, and which saved previews you approved. One Current section shows what is
owed next; dated decisions and outcomes preserve the history, with file and run locations
kept separately.

A distinct task uses a separate task folder and its own `GENMASTER.md`. The existing task
record stays intact; the distinct task starts with its own reading permission, design
agreement and sending approvals.

Installing the skill writes into your home directory, outside the workspace, so preview it
and then approve it:

```bash
genmaster skill --dry-run
genmaster skill --yes
```

By default this puts a copy at `~/.agents/skills/genmaster` and links
`~/.claude/skills/genmaster` to it; `--agent claude` or `--agent agents` installs for one agent
only. An installed copy that differs from this version is replaced only with `--force`.
Contract: [Agent skill](docs/cli-reference.md#agent-skill).

## Concepts

### The pieces

```text
Project -> Recipe -> Sample Set -> Run -> Job -> Attempt
```

- **Project** — one data source (a CSV, or a folder of files) plus its credentials and
  settings. Everything you do with that data lives here.
- **Recipe** — the reusable *how*: the prompt, which columns feed it, which model and
  settings to use, whether answers must match a JSON schema.
- **Sample set** — an optional locked random subset for trials and comparisons. A production
  Run can use the Project source directly, without a Sample Set.
- **Run** — one execution of a recipe over the data. A run freezes its own copy of the
  recipe, prompts, schema, and source; later edits never reach it.
- **Job** — one row's work inside a run.
- **Attempt** — one try at a job, recorded immutably: the exact request, the dispatch marker,
  the response, the validation outcome. An explicit resume creates a new attempt, while
  automatic retries stay inside the attempt they belong to.

### Workspace resolution

`--workspace PATH` names the `genmaster` directory, not its parent.

Without the option, GenMaster starts at the current directory and searches upward for the nearest
directory that:

- is named `genmaster` and contains `projects`; or
- contains a child directory named `genmaster`.

If no workspace exists, GenMaster uses `./genmaster`. Creation commands may create it. Read and
mutation commands report missing resources there. `genmaster workspace` prints the resolved
root, whether it exists on disk, and how many projects it holds — the cheapest way to confirm
you are in the workspace you meant before creating anything.

### Commands, previews and permissions

Guided commands (`setup`, `project configure`, `recipe configure`, `run resolve`) collect input
for one task and exit; they never open a persistent menu. Every other command is atomic: it
never asks for missing arguments, and it asks only for permission to spend, export partial
results, reset or remove a project, or install the agent skill. `--no-input` turns prompts off
but grants nothing.

Anything that spends goes through a saved preview:

1. Run the command with `--dry-run`. It checks everything it can without contacting a provider,
   saves the preview, and prints its `plan_id`. The preview names the rows, the model, each
   recipe's `prompt_mode` and the `selected_fields` it will send, and whether the provider
   credential is configured (`credential_configured`: presence only, never the value) and where
   it was found (`credential_source`: the project's `.env` or the environment). It also lists
   the exact request fields each recipe sends (`request_fields`): the tuning fields in the
   request format's own spelling with any extras flattened to their wire names, the schema
   shown as its filename, and the planned file part types with example filenames — the names
   to check in the provider's documentation before relying on a setting.
2. Read the preview, then approve both the requests and the transfer of those fields to the
   provider.
3. Apply exactly that preview with `run apply --id ID --yes`. GenMaster rechecks the intended
   work before the first request and refuses if anything has drifted.

Repeating an applied ID without `--yes` recovers what it created and spends nothing; it does
not continue unfinished work. Direct `--yes` on a spending command still works for scripts, but
it is unbound: repeating it can buy new work.

Execution, resolved replay, partial export, reset, and batch abandonment each need an explicit
choice. Approval of a saved resume preview also covers sending its selected failed rows again:

| Flag | Grants |
| --- | --- |
| `--yes` | execution |
| `--dry-run` | a saved preview only; nothing runs and nothing is spent |
| `--allow-partial` | exporting an incomplete result |
| `--force` | resetting or removing a project, or replacing an installed skill |
| `--rerun-resolved` | replaying completed, accepted, or skipped work |
| `--abandon-batch` | giving up paid batch results in order to spend again |

Status, inspection, guided resolution, accept, skip, export, and label read local files and
never contact a provider. `run batch-collect` is the command that refreshes a provider batch.

The [CLI reference](docs/cli-reference.md) holds the command tree, the
[saved-preview contract](docs/cli-reference.md#saved-previews-and-plan-application),
[operating runs](docs/cli-reference.md#operating-runs), the JSONL output protocol, and exit
statuses. Every command has a complete `--help` with examples. Storage conversion tools are documented in the [maintenance runbook](docs/maintenance.md).
The supported prompt configuration uses `default` or `customized`; historical prompt names
and approvals have no compatibility guarantee.

## Recipes

Prompt modes are:

- `default`: required `--prompt-instructions FILE`, optional literal suffix
  `--prompt-user FILE`, and an app-generated payload from selected fields;
- `customized`: required `--prompt-user FILE`, one complete user template with selected
  `{field_name}` placeholders, plus an optional instruction template supplied with
  `--prompt-instructions FILE`. Each template renders its own request role.

Default mode sends the instruction file literally, then selected fields as labelled blocks
in selection order and the optional literal suffix. With no selected fields, the user text
contains only the suffix, if supplied; attachment-only requests use "Analyze the attached file."
Both customised templates accept only selected `{field_name}` placeholders. Their sent
fields are the deduplicated union of fields used in instructions and user text; unused
selected fields stay out of both roles. Write literal braces
as `{{` and `}}`, for example `Return {{"code": 1}} for {title}`. Templates preserve their
whitespace. Positional fields, attribute/index access, conversions and format specifications
are refused during admission and previews; frozen templates are checked before dispatch.
Default instruction and suffix files require no brace escaping.

Recipe updates preserve an omitted prompt role. `--clear-prompt-user` removes the optional
default suffix. `--clear-prompt-instructions` removes optional customised instructions;
the customised user template and default instructions are required. Switching method requires the
destination’s files explicitly. Authoring accepts `default` and `customized`.

Production, sample, one-shot and resume previews show the instruction file, user template
or suffix, and fields sent in each role. One-shot previews name the supplied files; recipe
and frozen-run previews name the admitted copies. The guided recipe form asks for the
required role and then the optional one, offers keep/replace/clear for existing optional
files, and reviews the proposed roles before saving. Cancellation preserves saved assets.

Runs created under parameter contract 4 use this rendering contract. Older-contract runs
refuse additional dispatch; create a fresh run and approve its saved preview.

Structured output requires an explicit `"type": "object"` schema root and a JSON object
response, because exports use named schema properties as columns. Arrays and scalar values can
be nested inside those properties. An invalid root is refused before anything is spent.

Choose schema delivery with `--schema-mode schema-in-request` (the default) or
`--schema-mode schema-in-prompt` on recipe create/update and one-shot. Request mode sends the
schema in the format's schema field. Prompt mode appends a fixed instruction block containing
the frozen schema; previews disclose the block and schema filename. Prompt mode requires
structured output and refuses `strict_schema`. Both modes check every answer against the same
frozen schema and produce the same export columns. GenMaster parses the raw answer as received,
with bounded fallbacks for JSON wrapped in a fenced block or in prose; the
[schema delivery contract](docs/cli-reference.md#schema-delivery-modes) has the exact extraction
order. The raw answer and extraction steps stay in attempt evidence;
extraction never overrides an incomplete, refused or unsupported provider outcome.

On every normal-run format, structured prompt-mode recipes may also select the provider's
schema-free JSON-object mechanism through provider extras. Unstructured recipes may use those
extras too, returning ordinary text without local schema validation or schema-derived columns.
A schema supplied through extras is refused. Gemini normal runs accept extras; Gemini batch
refuses recipe extras and the per-row options column.

With `strict_schema` on either OpenAI format, the preview also reports `schema_warnings`:
sourced findings from OpenAI's strict-schema documentation, with their schema paths. These
warnings do not block authoring or dispatch, and the chosen endpoint and model remain the
authority on support and enforcement. Invalid JSON Schema and a non-object export root remain
hard errors; every answer is still validated locally against the frozen schema.

Recipe options cover prompt files, selected fields, ordered attachment columns, an optional
per-row provider options column, structured output, schema files and delivery mode, API format, model, base URL,
API-key environment variable, output tokens, thinking, media resolution, concurrency,
retries, and strict-schema requests.

Rows can differ in three ways. A `customized` template fills each row's own fields. A project
recipe column lets each row name its recipe, so one run can apply different prompts, schemas
or models to different rows. Blank cells use the run's recipe. A row that names a missing
recipe fails before sending and stays visible in `run resolve` and `run inspect --job`
([per-row recipes](docs/cli-reference.md#per-row-recipes)). A recipe's provider options
column passes per-row provider extras on normal runs of every API format
([per-row extras](docs/cli-reference.md#per-row-extras)).

New recipes and one-shot runs default to `gemini` with `gemini-3.8-flash`. The
`openai-responses` and `openai-chat` formats need an explicit `--model MODEL`, and so does
changing an existing recipe's format; a saved base URL then needs an explicit keep, change,
or clear, and a saved API-key variable an explicit keep or change (a recipe always names
one). Every recipe names the environment variable that holds its key with `--api-key-env`;
GenMaster assumes no per-format default, so a key meant for one service is never sent to
another through an ambient variable. Model names are sent verbatim; GenMaster does not check
model availability remotely. The retired `openai` and `openai-compatible` values are refused
with a remedy to use their new names.

Both OpenAI formats accept a custom base URL under the same HTTPS-or-literal-loopback rule.
Without one, the preview resolves and the run freezes `https://api.openai.com/v1` while the
authored recipe keeps the omission. Dispatch uses that frozen endpoint and ignores SDK
endpoint environment overrides.

`recipe show` prints the full saved configuration and asset file names. It never prints prompt
contents, schema contents, or credentials.

GenMaster coordinates prompt rendering, attachment inputs, structured output, and a small set
of curated generation controls. Each API format either handles a control or refuses it with a
remedy. Other provider settings belong under `generation.extra_body` where the format supports
extras. GenMaster guards conflicts with the parameters it owns; the endpoint decides what an
extension means and whether it is honored.

Import provider extras with repeatable `--extra-body JSON` and `--extra-body-file PATH` on
`recipe create`, `recipe update` or `run one-shot`. Each input supplies a JSON object; disjoint
top-level keys combine, and duplicate keys refuse even when values agree. Nested objects stay
intact. For example:

```bash
genmaster recipe update papers summary --extra-body '{"temperature": 0.2}' \
  --extra-body-file provider-settings.json
```

On update, supplied inputs replace the saved extras; a sole `--extra-body '{}'` clears them.
Omitting both flags preserves them. File contents are imported into the recipe or saved preview;
applying a preview uses those values even after the extras file changes or disappears.
Owned-field and shortcut conflicts still refuse; an extras input never clears a shortcut.
Every format refuses the SDK request-option names `extra_headers`, `extra_query`, `extra_body`
and `timeout`: GenMaster has no header, query or timeout route. Gemini batch refuses extras.

Runs freeze their configuration, prompts, schema, and source rows, so recipe edits never reach
an existing run. The [generation parameter contract](docs/cli-reference.md#generation-parameter-contract)
lists the format mappings, format-change rules, strict-schema rules, key ownership, and refused
response modes.

### Settings and your provider

GenMaster's settings don't control the model directly. Each one becomes a named field in the
request, and your provider decides what that field does. The preview lists every field a run will
send, and marks where row options may add or replace fields.

Before relying on a setting, find its field in your provider's API documentation for the format
and model you use:

| The provider's documentation… | Do this |
| --- | --- |
| describes that field | use the GenMaster setting |
| offers the same control under another name or shape | leave the setting unset, and write the provider's own field under `generation.extra_body` |
| says the field is ignored, or never mentions it | leave the setting unset; the provider may offer no equivalent |

Structured output and attachments are different: GenMaster does real work for them, so extras
can't replace them. If your provider doesn't accept a schema in the request, use
`schema-in-prompt`. If it doesn't accept a file type, choose another format or provider, or
convert the files before the run.

A provider can ignore a field or a file and still answer normally. Run a few rows and read the
answers before a large run.

## Attachments

A recipe can name one or more CSV columns containing file paths. A blank cell means no attachment
for that column on that row. GenMaster does not maintain a file-type allowlist. It reads the file,
guesses its MIME type, records a preparation-time content hash in the immutable attempt, and lets
the provider decide whether to accept it. The hash shows what GenMaster prepared, not the exact
bytes the provider received ([run evidence](docs/cli-reference.md#run-evidence)).

Attachments are not copied into the workspace. Store absolute paths in the CSV if the source may
move relative to the project.

## Samples

Sampling is optional. Use the Project source directly for production, or lock a Sample Set
when you want to compare recipes over the same rows. Preview a bounded sample, approve it,
and apply its printed ID:

```bash
genmaster sample-set create papers baseline --rows 2 --seed 42
genmaster sample run papers --sample-set baseline --recipe summary --dry-run
# After approval, replace ID with this sample preview's plan_id:
genmaster run apply --id ID --yes
```

For multiple recipes, repeat `--recipe` on the preview. A completed multi-recipe sample
reports its comparison workbook. You can also compare recorded sample runs with
`sample compare papers --run RUN_A --run RUN_B`, substituting their execution-result names.

Samples are for comparing, not for recovery. `run status` and `run inspect` read a sample run,
but the other `run` commands work only on production runs. If some sample rows fail, preview a
new sample; it sends its rows again, so it needs a new approval.

## Production runs and resolution

Start with a bounded preview. Applying it executes the same approved limit:

```bash
genmaster run start papers --recipe summary --limit 100 --dry-run
# After approval, use this preview's ID:
genmaster run apply --id ID --yes
```

Use the recorded `RUN` from execution for status, inspection, and guided resolution.
To continue unfinished work, save and approve a new resume preview:

```bash
genmaster run status papers RUN
genmaster run inspect papers RUN --job 0007
genmaster run resolve papers RUN
genmaster run resume papers RUN --scope unfinished --dry-run
# After reviewing the selected jobs, use this resume preview's ID:
genmaster run apply --id ID --yes
genmaster run export papers RUN
```

`--scope unfinished` selects pending and every failed job; `--scope pending` selects pending
jobs only. The resume preview shows how many selected rows may already have cost money and why
they last failed. Approving that preview approves the selected work. Replaying completed,
accepted, or skipped work needs `--rerun-resolved`, which grants no execution by itself
([resume selection](docs/cli-reference.md#resume-selection-and-creation-identity)).
For an intentional replay, review its counts and preview the resolved jobs:

```bash
genmaster run resume papers RUN --job 0007 --rerun-resolved --dry-run
# After approving this replay:
genmaster run apply --id ID --yes
```

`run resolve` walks one run's unfinished and failed jobs group by group: resume them, accept an
attempt with a reason, or skip a job with a reason. Full export needs every non-skipped job to
have an exportable answer; exporting less needs explicit permission. A failed job has one of
these statuses:

| Status | What happened | What you can do |
| --- | --- | --- |
| `failed_request` | The request failed or produced no usable result; delivery may be uncertain | Inspect its attempt evidence, then preview an `unfinished` resume; the preview reports possible charges |
| `failed_validation` | An answer arrived but failed validation, or was incomplete, truncated, or refused | Resume or skip it; for an unstructured recipe you can also accept its text with a reason |

`possibly_billed` is derived from the attempt's full history. A returned answer or uncertain
delivery sets it true. Confirmed-unsent generation sets it false. Ordinary 4xx declines,
including 429, use false by convention; an HTTP decline's billing is unverified. Only affirmative evidence
that generation was unsent supports saying no generation request was charged. An earlier
uncertain try keeps the row possibly billed even when its last try was declined or unsent.

Automatic retries apply only where transport proves nothing was sent (DNS failure, a refused
connection, a connect or pool timeout), or where the reply conventionally means the request was
declined: 429, and 503 with usable `Retry-After`. They share one bounded budget — `retry_count`
defaults to 3 additional calls inside one attempt — which limits the cost if a provider bills a
declined request anyway. HTTP receipt is not proof that a call was free. `run stop` interrupts a
wait and prevents further calls.
Exhausted eligible retries and other failed requests use `failed_request`; an uncertain dispatch
retains its `stage: dispatch` attempt evidence and its `possibly_billed` tag. All failed rows,
including historical failures marked non-retryable, are selected by `unfinished`; approval of
the resume preview is the send decision. The [job status contract](docs/cli-reference.md#job-status-and-dispatch-ownership)
has the full rules, including batch outcomes.

After 10 consecutive finished rows fail, synchronous execution stops starting rows and drains
in-flight work. A completed row resets the count. Unstarted rows stay `pending`; a later success
in flight leaves the stop latched. The result's `execution_stop` reports the trigger, failure count
and latest error. Read that error, correct the recipe if needed, and preview a resume; a changed
recipe needs a new run. A resume starts a fresh counter. Partial export still requires
`--allow-partial`.

## One-shot runs

One-shot mode creates normal Project, Recipe, Run, Job, and Attempt artifacts. Its credential
must already be in the process environment because the generated project does not yet exist.
Preview, approve, then apply the saved ID:

```bash
genmaster run one-shot --data papers.csv --recipe-name summary \
  --prompt-mode default --prompt-instructions prompts/system.txt \
  --field title --field abstract --no-structured-output \
  --api-key-env GEMINI_API_KEY --limit 2 --dry-run
# After approval, use this preview's ID:
genmaster run apply --id ID --yes
```

`--limit N` sends the first N rows in source order and freezes the whole CSV; the rest stay
`pending`. The preview shows the selected count and limit. After checking the pilot, preview
`run resume PROJECT RUN --scope pending --dry-run` using the returned identities to continue
that same run. `--batch` refuses `--limit`.

One-shot accepts the same recipe settings and extras inputs as `recipe create`.

Use the project and run identities from execution for later commands. `project configure`
can edit that generated project afterward.

## Batch runs

`--batch` uses Gemini's asynchronous provider batch API. It is optional and changes how
work executes; ordinary processing of CSV rows does not require it. A batch carries every row
of the run, so `--batch` refuses `--limit`; pilot with a bounded synchronous run first. Gemini
batch also refuses `generation.extra_body` and a per-row provider options column; normal
Gemini runs accept both under the usual ownership rules.
Preview before submission:

```bash
genmaster run start papers --recipe summary --batch --dry-run
# After approval, use this batch preview's ID:
genmaster run apply --id ID --yes
# Replace RUN with the submitted run's recorded name:
genmaster run status papers RUN
genmaster run batch-collect papers RUN --wait --timeout-minutes 30
```

Status reads local evidence and does not poll the provider. `batch-collect` refreshes and
collects paid work without submitting or generating anything. A wait that times out leaves the
batch with the provider; collect again later. While a batch owns jobs, synchronous execution,
retry, accept, skip, and export stay blocked, and an uncertain submission is never resubmitted
automatically. Giving up a batch to spend again needs `--abandon-batch` and its own approved
preview. Exit 0 does not prove the provider finished: read state, counts, uncertainty, and next
action together. The [batch contract](docs/cli-reference.md#batch-advancement-and-waiting) has
the states, waiting rules, and re-spend decisions.

## Files on disk

```text
genmaster/
  .gitignore                     # written once when the workspace is created
  plans/                         # saved previews and application records
  projects/
    papers/
      project.yaml
      .env
      inputs/
        source.csv
        sample_sets/
          baseline/
            sample_set.yaml
            subset.csv
      recipes/
        summary/
          recipe.yaml
          system_prompt.txt      # default mode
          prompt.txt             # customized mode instead
          user_suffix.txt        # optional in default mode
          schema.json            # when structured output is enabled
      compare/                   # sample comparison artifacts
      runs/
        RUN/
          run.json
          frozen/                # copied recipe configuration, prompts, schema
          jobs.jsonl             # frozen source rows
          events.jsonl           # immutable attempt and decision evidence
          run.log                # default log path
          batch/                 # when using provider batch execution
          exports/               # created on export
```

The workspace holds your provider key (each project's `.env`), copies of your data
(`inputs/`), and every request and answer (`runs/`, `compare/`, `plans/`). When it creates a
workspace, GenMaster writes a `.gitignore` that keeps those out of version control and leaves
recipes and project settings shareable; it never replaces a `.gitignore` you already have.
Before committing a workspace, check what your own ignore rules cover.

Runs are execution truth. `run.json` holds a run's manifest and approvals, `frozen/` and
`jobs.jsonl` hold what it froze, and `events.jsonl` is an append-only log with a line for every
preparation, dispatch, response, validation, and decision. `run status` and `run inspect` read
it for you; it is also plain JSON Lines for `jq` or `grep`. A run frozen under an older
parameter contract refuses further dispatch. Historical inspection, export, collection and
approval recovery have no compatibility guarantee. Attachments stay live files at their CSV
paths.

If a crash leaves a damaged final line in the log, status and inspection warn, and the next
locked command repairs it and keeps the cut bytes. Damage anywhere else refuses spending and
export. The [run evidence contract](docs/cli-reference.md#run-evidence) describes every artifact
and field; [repository maintenance](docs/maintenance.md) covers conversion and backups.

## Development

Changes follow the rules in [AGENTS.md](AGENTS.md). Run the default no-spend verification:

```bash
uv run pytest
uv run ruff check
uv run pyright
```

The live Gemini test requires `GENMASTER_LIVE_GEMINI=1` and a real API key. The default suite does
not run it or spend provider funds.
