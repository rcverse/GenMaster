# Your first run

Get your first five answers in a few minutes, then take the same job through all six steps and finish with a
workbook. Does caffeine improve cognitive performance in adults? Before reading any papers in full, you have to
decide which ones belong in the review. You write that decision down once, try it on a few abstracts, check the
responses, then run the rest.

The twelve abstracts are invented. The output on this page is real. It was recorded with a
local stand-in that gives scripted responses, so it says nothing about how well a real
model does. Your own responses will differ.

> [!IMPORTANT]
> Following along with a real model sends twelve titles and abstracts to your provider and
> costs whatever the provider charges for twelve short requests, and for five more if you try the
> [quick way](#the-quick-way) first. Setup, projects and previews are free and send nothing.
> [A model on your own computer](how-to/local-models.md) needs no key and costs nothing.

## Prepare the files

You need GenMaster [installed](install.md) and a Gemini API key, or [a model on your own
computer](how-to/local-models.md). Make a new folder, save these
three files in it, and open a terminal there. Choose a place with no `genmaster` folder in it or
in any folder above it, because GenMaster would use that one. On GitHub, use the button named
Download raw file.

| File | What it is |
|---|---|
| [abstracts.csv](assets/abstracts.csv) | Twelve rows with an `id`, a `title` and an `abstract`. |
| [screen-v2.txt](assets/screen-v2.txt) | The prompt: what to decide, and by which criteria. |
| [schema.json](assets/schema.json) | The shape of each response: a decision and a reason. |

The prompt is the part worth reading. Here is `screen-v2.txt` in full:

```text title="screen-v2.txt"
Screen each study for a systematic review of caffeine and cognitive performance in adults.
Decide include, exclude or maybe, and give a reason of at most eight words.
Include only primary studies of human adults that compare caffeine with a control and measure a cognitive outcome.
Exclude animal studies, reviews, corrections, studies of one person, and studies whose outcome is not cognition.
Answer maybe when the abstract alone cannot settle it.
```

The schema allows three decisions and nothing else, so a response such as "probably" fails the
check instead of reaching your workbook.

## Or give the task to a coding agent

If you [work with a coding agent](how-to/agent.md), it can do the terminal work on this page for
you. Give it the task in ordinary words:

> Help me screen abstracts.csv using screen-v2.txt and schema.json. Keep the IDs in the
> workbook. Let's try the first four papers together before deciding whether to continue.

The agent asks before it reads the data and before it sends anything. You still judge the
responses, so read [Check the responses](#check-the-responses) before you approve the rest.

## The quick way

Setup asks six questions and ends with a preview of the first five rows:

```bash
genmaster setup
```

| It asks | Answer |
|---|---|
| Where is your data? | `abstracts.csv` |
| Where is your prompt? | `Use a text file`, then `screen-v2.txt` |
| Which columns should the model read? | Tick `title` and `abstract` with the space bar, then press Enter |
| What should come back? | `Structured output`, then `schema.json` |
| Which model should answer? | `Google Gemini`, then Enter for the model it offers. Or `A model on this computer`, Enter for Ollama's address, then the model's name |
| What is your key? | Paste your key. It stays hidden, and is stored in this project only. Not asked for a model on your computer |

Each answer stays on the screen, and at the end setup shows what it chose for you. When you say yes it saves everything, shows the preview and ends
like this:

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

The last line is the command that sends them. Copy it from your own terminal. It asks once more before it sends.
When it has finished, it names the command that shows the responses:

```console
→ Next
  Read the responses
    genmaster run inspect abstracts default-production-20261227-063549 --answers
  Preview the rows not yet sent
    genmaster run resume abstracts default-production-20261227-063549 --dry-run
```

Read the five responses beside their abstracts, as in [Check the responses](#check-the-responses). The two commands
above and [`run export`](how-to/export.md) take you through the rest.

If you would rather give everything in one command, `run one-shot` makes the project, the recipe and the run
together. It reads the key from your shell:

```bash
genmaster run one-shot --data abstracts.csv --recipe-name screen --prompt-mode default \
  --prompt-instructions screen-v2.txt --field title --field abstract \
  --structured-output --schema schema.json --api-key-env GEMINI_API_KEY --limit 5 --dry-run
```

`--dry-run` shows the preview and prints the command that applies it.

## The six steps

The rest of this page does the same job one step at a time, with a command for each. This is the way to work when you
want to keep several recipes, compare them, or change one part without touching the others.

## 1. Bring your data

A project holds its own copy of your data.

```bash
genmaster project create review --data abstracts.csv
```

GenMaster makes a folder called `genmaster` beside your files. It holds that copy and everything
GenMaster does from here on.

## 2. Write a recipe

A recipe is your saved setup: the prompt, the columns to send, the model and how to run it.

```bash
genmaster recipe create review v2 --prompt-mode default \
  --prompt-instructions screen-v2.txt --field title --field abstract \
  --structured-output --schema schema.json --api-format gemini \
  --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY --concurrency 2
```

The `id` column is not listed with `--field`, so it is never sent. It stays in the project and
comes back in the export.

## 3. Connect a model

With a model on your own computer, use [its settings](how-to/local-models.md#set-up-genmaster-for-it) in step 2 and
skip this step.

The recipe names the model, and `--api-key-env` names the variable that holds your key. If
`GEMINI_API_KEY` is already set in your shell, carry on. Otherwise store it in the project. In the
command below, choose `Store key`, type the key, which stays hidden, and **answer yes to** `Apply
API key change?`. Pressing Enter there means no, and the key is not saved. Never put a key in a
command or paste it into a chat.

```bash
genmaster project configure review --section api-key
```

## 4. Try a few rows

Preview the first four rows. This sends nothing.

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
`Rows` says which rows they are. `Sends` is the columns that leave your computer. `To` is the service
and model that will receive them; here it is the local stand-in.

If that is what you want, apply the preview. Use the ID that your own preview printed.
`--yes` is your approval to send the data and pay for the responses.

```bash
genmaster run apply --id 595409038cdc9f45 --yes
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

The run is incomplete on purpose. All twelve rows belong to it, and eight are waiting. Run names
are long, so give yours a label and use that from here on:

```bash
genmaster run label review v2-production-20261223-175940 screening
```

### Check the responses

Read each response against its abstract:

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

Each abstract is cut to one line here. To read one in full with its response, add `--job 0004`.

Row 4 is the one to think about. The trial compares caffeine with a placebo in adults and
measures reaction time, so it meets the criteria. They say nothing about statistical
significance. Had the model excluded it for its p-value, the prompt would need a sentence
about that.

The schema has checked that every decision is one of the three allowed words. It cannot check
that the decision is right. That is your part.

Had a response been wrong, you would change the prompt in a copy of the recipe and try the
same four again. [If the responses are wrong](how-to/try.md#if-the-responses-are-wrong) shows how.

## 5. Run the rest

Preview the rows that are still waiting:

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

This is a new preview with a new ID. The first four papers are not sent again. Apply it:

```bash
genmaster run apply --id 3f2937f06bb57b5f --yes
```

## 6. Export the responses

```bash
genmaster run export review screening
```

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

The workbook has your three columns followed by `decision` and `reason`, one line per paper. The last
column, `genmaster_status`, says `completed` for each of them.
Compare it with [the recorded one](assets/screening.xlsx).

Now look at paper 11. Everyone in that trial drank decaf, and the scripted response is "maybe". It
is a valid response, and a strict reviewer would still exclude the paper. Reading a few responses
like this one, before you rely on the rest, is the part of the job that stays yours.

Those are the six steps of every job. To do the same with your own rows, start at [Bring your
data](how-to/data.md).
