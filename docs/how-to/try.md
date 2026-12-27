# Try a few rows

Step 4 of 6. At the end you have a run with a few responses that you have read, so you know whether
the recipe works before you pay for every row. You need a [project](data.md), a
[recipe](recipe.md) and a [key](provider.md).

## Preview

Choose how many rows to try with `--limit`. This sends nothing and costs nothing.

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

The address in this example is a local stand-in that gives scripted responses. A preview does not
show a price.

Without `--dry-run`, `run start` shows the same preview and then asks whether to send.

Read three lines before you go on:

- `Rows` is which rows would go.
- `Sends` is the columns that would leave your computer.
- `To` is the service and model that would receive them.

[What each line means](#what-each-line-of-a-preview-means) covers the others.

## Approve

> [!IMPORTANT]
> The next command sends the rows to your provider, which may charge you for them.

The preview ends with an ID. Use it to send exactly what you saw. In a script, the ID is `data.plan_id`, as [Run it from a script](scripts.md) shows. `--yes` is your approval, and
without it the command asks.

```bash
genmaster run apply --id 595409038cdc9f45 --yes
```

The screen counts the rows while they are sent. Then you get the result:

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

**The other rows wait in the same run.** All twelve belong to it and eight are pending, so
`incomplete` is what you want here.

An ID works once, and applying it again sends nothing. If the data, the recipe or its files
changed after the preview, GenMaster refuses the ID and you preview again. Attached files are the
exception. They are read when they are sent, so a file you change after the preview is sent as changed.
A row listed under `Will fail` stays behind even if its missing file has appeared since. It fails at no
cost, and [a resume](failures.md) offers it again.

## Give the run a label

The result names the run. Run names are long, so give yours a label and use that from here on.

```bash
genmaster run label review v2-production-20261223-175940 screening
```

## Read the responses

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

Read each response against its row. GenMaster can check that a response has the right shape. It
cannot check that the response is right. Each abstract is cut to one line here. Add `--job 0004` to
this command to see one row and its response in full. To show only some of your columns, name each with
`--source-column`.

If the responses are good, [run the rest](run.md).

## If the responses are wrong

A response can pass every check and still be wrong. Then the prompt needs to change. Save it
as a new file and put it in a copy of the recipe:

```bash
genmaster recipe duplicate review v2 v3
genmaster recipe update review v3 --prompt-instructions screen-v3.txt
```

Then try the same rows again. If they are good now, [run the rest](run.md) of the new run.

```bash
genmaster run start review --recipe v3 --limit 4 --dry-run
```

This makes a new run, so you pay for the four rows again. Do not resume the first run for this,
because a run keeps the prompt it began with. You can leave that run as it is. Its unsent
rows cost nothing.

[Compare recipes](compare.md) tests two versions side by side on the same rows.

## See one finished request

A preview names the columns and the prompt files. Add `--show-row` with a row number to read what
the provider would get for that row, with every word in place:

```console
$ genmaster run start review --recipe v2 --dry-run --show-row 2
[...]
▶ Request · row 0002 of 12, as v2 would send it
  Prompt
│ Screen each study for a systematic review of caffeine and cognitive performance in
│ adults.
  [...]

  Message · from title, abstract
│ <TITLE>
│ Coffee and a PhD: a seven-year self-study (n = 1)
│ </TITLE>
│
│ <ABSTRACT>
│ The author recorded daily coffee intake and pages written from first year to submission
│ (n = 1). Productivity peaked at cup five and collapsed at cup six.
│ </ABSTRACT>

  Response must match · the schema, in the request
│ decision: include | exclude | maybe
│ reason: string

  Files · none
  Not sent · id
[...]
```

`Not sent` names the columns that stay on your computer, without what is in them. The preview warns when
a column the prompt uses is blank in that row. It prints your data on screen, and nothing of it is saved
with the preview.

## Start from a table in one command

`run one-shot` takes the recipe settings and an Excel or CSV file together. It creates a project, a recipe and a
run, so you can resume and export as usual.

```bash
genmaster run one-shot --data abstracts.csv --recipe-name screen --prompt-mode default \
  --prompt-instructions screen-v2.txt --field title --field abstract \
  --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY --limit 2 --dry-run
```

The key must be set in your shell, because there is no project to hold it yet. Apply the preview
as above. The result prints the new project's name, which you use in later commands. With
`--limit`, all rows are copied into the run and the rest stay pending. The preview's `Rows` line
gives both numbers.

## What each line of a preview means

| Line | What to check |
|---|---|
| The first sentence | How many rows would be sent, out of how many, and where. If something stops the run, it says that first. |
| `Rows` | Which rows they are, and the table they come from. |
| `Will fail` | Rows that cannot be sent, and why, such as a missing file. Shown only when there are any. They cost nothing. |
| `Will not start` | A key that is missing for a recipe that only later rows use. Every recipe the table needs must have its key before anything is sent. |
| `Name` | The name the run will get. If another run has taken it by the time you apply, a number is added. |
| `To` | The API format, model and address that receive your data. |
| `Key` | Whether a key was found, and where. A missing key stops the apply. |
| `Sends` | The columns and attachment columns that leave your computer, and how many files the rows of this send have. |
| `Prompt` | The prompt files. |
| `Response` | Free text, or structured output checked against your schema. |
| `Settings` | How many requests run at once, and the automatic retry limit. |
| `Request` | Settings that GenMaster adds to each request. |

## When it goes wrong

- **The key line shows no key.** The apply would stop. [Connect a model](provider.md) shows how to
  save one.
- **Rows show `failed_request` or `failed_validation`.** The first means the request did not
  succeed. The second means a response came back and failed its checks. See [Deal with failed
  rows](failures.md).
- **The run stopped early.** Ten rows in a row failed. See [When ten rows fail in a
  row](run.md#when-ten-rows-fail-in-a-row).
- **You ran `run start --yes` twice.** `--yes` on `run start` skips the saved preview, so the
  second command made a second run and paid again. Preview first, and this cannot happen.

Every option is under [`genmaster run start`](../commands/run.md#genmaster-run-start),
[`genmaster run apply`](../commands/run.md#genmaster-run-apply) and
[`genmaster run inspect`](../commands/run.md#genmaster-run-inspect).
