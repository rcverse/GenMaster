# Your first run

Get your first five answers in a few minutes using your own CSV or Excel (`.xlsx`) file, then take the
same job through all six steps and finish with a workbook. You write your instructions once, try them
on a few rows, read the responses beside your data, and run the rest only when they look right.

> [!IMPORTANT]
> Running against a hosted model sends the rows you select to your provider and costs whatever the
> provider charges for those requests. Setup, projects and previews are free and send nothing.
> [A model on your own computer](how-to/local-models.md) needs no key and costs nothing.

The terminal output blocks on this page are real example output, recorded from a 12-row sample
review against a local stand-in server that gives scripted responses. Your own names, IDs, counts
and responses will differ.

## Start with your own file

You need GenMaster [installed](install.md) and a Gemini API key, an OpenAI-compatible key, or
[a model on your own computer](how-to/local-models.md). Put your CSV or Excel file in a new folder
and open a terminal there. Choose a place with no `genmaster` folder in it or in any folder above
it, because GenMaster would use that one.

Make sure your table has a header row with unique column names, and keep an ID column so you can
join the responses back to your other data later.

### No file handy?

If you just want to try the workflow without touching real data, paste this to create a tiny
3-row table and a two-line prompt in the current folder:

```bash
cat <<'EOF' > sample.csv
id,title,text
1,Working memory and caffeine,"240 adults received 200 mg of caffeine or a placebo in a double-blind trial."
2,Coffee self-study,"The author recorded daily coffee intake and pages written over seven years (n = 1)."
3,Caffeine in rats,"Rats given espresso-equivalent doses completed a maze 12% faster than controls."
EOF

cat <<'EOF' > prompt.txt
Classify each row for a review of caffeine and cognitive performance in adults.
Reply with include, exclude or maybe, and give a short reason.
EOF
```

## Or give the task to a coding agent

If you [work with a coding agent](how-to/agent.md), it can run the terminal steps on this page for
you. Give it the task in ordinary words:

> Help me process `<file.csv>` using `<prompt.txt>` (and `<schema.json>` if you have one). Keep
> the IDs in the workbook. Let's try the first few rows together before deciding whether to
> continue.

The agent asks before it reads your data and before it sends anything. You still judge the
responses, so read [Check the responses](#check-the-responses) before you approve the rest.

## The quick way

Setup asks six questions and ends with a preview of the first five rows:

```bash
genmaster setup
```

| It asks | Answer |
|---|---|
| Where is your data? | Your CSV or `.xlsx` file (for example `sample.csv`) |
| Where is your prompt? | `Use a text file`, then your prompt file (for example `prompt.txt`), or type it inline |
| Which columns should the model read? | Tick the columns to send with the space bar, then press Enter |
| What should come back? | `Free text`, or `Structured output` with your JSON Schema file |
| Which model should answer? | `Google Gemini`, then Enter for the model it offers. Or `A model on this computer`, Enter for Ollama's address, then the model's name |
| What is your key? | Paste your key. It stays hidden, and is stored in this project only. Not asked for a model on your computer |

Each answer stays on the screen, and at the end setup shows what it chose for you. When you say yes
it saves everything, shows the preview and ends like this (example output from a 12-row sample):

```console
$ genmaster setup
[...]
▤ Data
  Rows        the first 5 of 12, from source.csv
[...]
✓ Saved. Nothing has been sent.

→ Send these 5 rows
  To send these 5 rows to Google Gemini, run this. Your provider may charge for them.
[...]
```

The last line is the command that sends them. Copy it from your own terminal. It asks once more
before it sends. When it has finished, it names the command that shows the responses:

```console
→ Next
  Read the responses
    genmaster run inspect abstracts default-production-20261227-063549 --answers
  Preview the rows not yet sent
    genmaster run resume abstracts default-production-20261227-063549 --dry-run
```

Read the five responses beside your original columns, as in
[Check the responses](#check-the-responses). The two commands above and
[`run export`](how-to/export.md) take you through the rest.

If you would rather pass everything in one command, `run one-shot` makes the project, the recipe and
the run together. It reads the key from your shell:

```bash
genmaster run one-shot --data <file.csv> --recipe-name <recipe> --prompt-mode default \
  --prompt-instructions <prompt.txt> --field <column> \
  --structured-output --schema <schema.json> --api-key-env GEMINI_API_KEY --limit 5 --dry-run
```

Repeat `--field <column>` for each column you want to send, or omit `--structured-output --schema
<schema.json>` for free-text responses. `--dry-run` shows the preview and prints the command that
applies it.

## The six steps

The rest of this page does the same job one step at a time, with a command for each. This is the way
to work when you want to keep several recipes, compare them, or change one part without touching the
others.

## 1. Bring your data

A project holds its own copy of your data.

```bash
genmaster project create <project> --data <file.csv>
```

GenMaster makes a folder called `genmaster` beside your files. It holds that copy and everything
GenMaster does from here on.

## 2. Write a recipe

A recipe is your saved setup: the prompt, the columns to send, the model and how to run it.

```bash
genmaster recipe create <project> <recipe> --prompt-mode default \
  --prompt-instructions <prompt.txt> --field <column> \
  --structured-output --schema <schema.json> --api-format gemini \
  --model <model> --api-key-env GEMINI_API_KEY --concurrency 2
```

Any column you leave out of `--field` (such as an `id` column) is never sent. It stays in the
project and comes back in the export. For plain text instead of JSON, drop `--structured-output`
and `--schema <schema.json>`.

## 3. Connect a model

With a model on your own computer, use [its settings](how-to/local-models.md#set-up-genmaster-for-it)
in step 2 and skip this step.

The recipe names the model, and `--api-key-env` names the variable that holds your key. If
`GEMINI_API_KEY` is already set in your shell, carry on. Otherwise store it in the project. In the
command below, choose `Store key`, type the key, which stays hidden, and **answer yes to** `Apply
API key change?`. Pressing Enter there means no, and the key is not saved. Never put a key in a
command or paste it into a chat.

```bash
genmaster project configure <project> --section api-key
```

## 4. Try a few rows

Preview the first four rows. This sends nothing. Here is example output recorded against a local
stand-in:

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

The sentence at the top says how many rows would go, and where. Check three lines before you go on.
`Rows` says which rows they are. `Sends` is the columns that leave your computer. `To` is the
service and model that will receive them; in the recorded example above, it is the local stand-in.

If that is what you want, apply the preview using the ID that your own preview printed. `--yes` is
your approval to send the data and pay for the responses:

```bash
genmaster run apply --id <plan-id> --yes
```

When it finishes, GenMaster reports what happened and names the run:

```console
✓ 4 rows have a response and 8 have not been sent.

▶ Run
  Rows        ✓ completed 4   ○ pending 8
  State       incomplete
  Name        v2-production-20261223-175940
[...]
→ Next
  Read the responses
    genmaster run inspect review v2-production-20261223-175940 --answers
  Preview the rows not yet sent
    genmaster run resume review v2-production-20261223-175940 --dry-run
```

The run is incomplete on purpose. All rows belong to it, and the rest are waiting. Run names are
long, so give yours a label and use that from here on:

```bash
genmaster run label <project> <run> <label>
```

### Check the responses

Read each response against its row:

```console
$ genmaster run inspect review screening --answers
❯ GenMaster.  ▶ Responses

✓ 4 of 12 rows have a usable response.
  Run v2-production-20261223-175940.
  8 rows have not been sent yet.

▤ How the responses fall
  decision    include 2 · exclude 2

  0001  include · Adult RCT with placebo.
        Caffeine and working memory: an RCT
        240 adults received 200 mg of caffeine or a placebo in a double-blind design. Caf…

  0002  exclude · A study of one person.
        Coffee and a PhD: a seven-year self-study (n = 1)
        The author recorded daily coffee intake and pages written from first year to subm…

  0003  exclude · Animal study.
        Espresso and maze performance in rats
        Rats given espresso-equivalent doses completed the maze 12% faster than controls.…

  0004  include · Adult trial with placebo.
        Caffeine and reaction time (p = 0.051)
        18 adults completed a reaction-time task after caffeine or placebo. Caffeine shor…
```

Long text is cut to one line here. To read one row in full with its response, add `--job <job>`
(for example `--job 0004`).

In that example, row 4 is the one to think about: the trial compares caffeine with a placebo in
adults and measures reaction time, so it meets criteria that say nothing about statistical
significance. Had the model excluded it for its p-value, the prompt would need a sentence about
that.

A schema can check that every response matches the shape you asked for. It cannot check that the
response is right. That is your part. If a response looks wrong, adjust your prompt in a copy of the
recipe and try the same rows again. [If the responses are
wrong](how-to/try.md#if-the-responses-are-wrong) shows how.

## 5. Run the rest

Preview the rows that are still waiting:

```bash
genmaster run resume <project> <run> --scope pending --dry-run
```

Example output:

```console
$ genmaster run resume review screening --scope pending --dry-run
❯ GenMaster.  ▶ Resume preview

  8 rows would be sent to 127.0.0.1:8797. Nothing new has been sent.

▤ Data
  Rows             8 pending rows
                   jobs 0005–0012
[...]
▶ Run
  Name             v2-production-20261223-175940
  Possibly billed  0 of 8 rows may already have cost money
  Run so far       ✓ completed 4   ○ pending 8
[...]
```

This is a new preview with a new ID. The rows that already finished are not sent again. Apply it:

```bash
genmaster run apply --id <plan-id> --yes
```

## 6. Export the responses

```bash
genmaster run export <project> <run>
```

Example output:

```console
❯ GenMaster.  ▣ Export result

✓ 12 rows written, 12 of them with a response.

▤ Data
  Project     review
  Rows        12 rows written: 12 with a response

▶ Run
  Name        v2-production-20261223-175940
  State       complete
  Partial     no

▣ Files
  ~/caffeine-review/genmaster/projects/review/runs/v2-production-20261223-175940/exports/v2-production-20261223-175940-export-20261223-175946.xlsx
```

The workbook has your original columns followed by `response_text` (or one column for each property
in your schema). The last column, `genmaster_status`, says `completed` for every finished row.

Open the file and spot-check a few rows you did not inspect earlier — a valid response can still
be a judgement call you disagree with, and checking a sample before you rely on the rest is the
part of the job that stays yours.

Those are the six steps of every job. For more detail on preparing tables, Excel files or folders of
files, see [Bring your data](how-to/data.md).
