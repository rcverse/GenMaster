# Preview, run and resume

This page takes a recipe from a few trial rows to the whole file. It also covers stopping a run
safely and picking it up later. You need a project and a [recipe](recipe.md). If you have only a
CSV, start with [one command](#run-a-csv-without-making-a-project-first).

If you work with a coding agent, it runs these commands and you approve each preview. See
[Work with a coding agent](agent.md).

## Try a few rows

Preview the first four rows. This sends nothing.

```console
$ genmaster run start review --recipe v2 --limit 4 --dry-run
◆ GenMaster · Run Preview

▶ Run
  Sending  4 of 12 rows from source.csv (the first 4)
  Run      v2-production-20261223-141915 (new)

◉ Recipe · v2
  To        gemini · gemini-3.1-flash-lite · http://127.0.0.1:8797
  Key       ✓ GEMINI_API_KEY found in your environment
  Sends     fields title, abstract · no files
  Asking    instructions system_prompt.txt
  Answer    JSON, checked against the schema
  Settings  2 at a time · up to 3 retries
  Request   response_format=json (schema: schema.json), store=false
◆ GenMaster · Dry Run
  Dry run — nothing was executed.
Spending requires the user's approval of this plan. To run exactly this:
genmaster --workspace ~/caffeine-review/genmaster run apply --id 2130513bea4d4a9f
```

The address in this example is a local stand-in that gives scripted answers.

| Line | What to check |
|---|---|
| `Sending` | How many rows will be sent, out of how many. |
| `Will fail` | Rows that cannot be sent, and why, such as a missing file. Shown only when there are any. They cost nothing. |
| `Run` | The name the run will get. The final time stamp is set when you apply. |
| `To` | The API format, model and address that receive your data. |
| `Key` | Whether a key was found, and where. A missing key stops the apply. |
| `Sends` | The columns and attachment columns that leave your computer. |
| `Asking` | The prompt files. |
| `Answer` | Plain text, or JSON checked against your schema. |
| `Settings` | How many requests run at once, and the automatic retry limit. |
| `Request` | Settings that GenMaster adds to each request. |

The preview does not show a price.

## See one finished request

A preview names the columns and the prompt files. Add `--show-row` with a row number to read what the
provider would get for that row, with every word in place:

```console
$ genmaster run start review --recipe v2 --dry-run --show-row 2
[...]
▣ Request · row 0002 of 12, as v2 would send it
  Instructions
  │ Screen each study for a systematic review of caffeine and cognitive performance in
  │ adults.
  [...]

  Message  from title, abstract
  │ <TITLE>
  │ Coffee and a PhD: a seven-year self-study (n = 1)
  │ </TITLE>
  │
  │ <ABSTRACT>
  │ The author recorded daily coffee intake and pages written from first year to submission
  │ (n = 1). Productivity peaked at cup five and collapsed at cup six.
  │ </ABSTRACT>

  Answer must match  the schema, in the request
  │ decision: include | exclude | maybe
  │ reason: string

  Files  none
  Not sent  id = 2
```

It warns when a column the prompt uses is blank in that row. `--show-row` works on `run start`,
`run one-shot`, `run resume` and `sample run`. It prints your data on screen, and nothing of it is
saved with the preview.

## Apply the preview

Apply it with the ID that your preview printed. `--yes` is your approval to send the rows and
pay for the answers.

```bash
genmaster run apply --id 2130513bea4d4a9f --yes
```

> [!IMPORTANT]
> An ID works once, and running it again sends nothing. Adding `--yes` to `run start` itself has
> no such protection, so running that command twice pays twice.

If your CSV, recipe or instructions changed after the preview, GenMaster refuses the ID. Preview
again. Attached files are the exception. They are read when they are sent, so a file you change after
the preview is sent as changed.

While the run works, a progress panel counts succeeded, failed and queued rows. At the
end the result shows `completed 4 · pending 8`. All twelve rows belong to this run, and eight are
waiting.

## Label the run and check it

Run names are long. Give yours a label and use it wherever a command asks for a run.

```bash
genmaster run label review v2-production-20261223-141915 screening
genmaster run status review screening
```

`run status` reads local files. It shows the run's state, the count of rows by status, the
tokens your provider reported and the next action. To follow a run from a second terminal, add
`--watch`. It redraws every second until you press Ctrl-C, which leaves the run working. It is
for a person at a terminal, so a script should call `run status` without it.

While a run is sending, a row that is waiting for its answer is counted as `failed_request`.
Wait for the run to end before you judge the counts. Label a run when it is not sending.

## Run the rest

```bash
genmaster run resume review screening --scope pending --dry-run
genmaster run apply --id ID --yes
```

`--scope pending` selects only rows that were never sent. Without it, a resume also selects
failed rows, which can cost money again. See [Deal with failed rows](failures.md). Add
`--limit N` to send the next few.

A resume uses the recipe as it was copied into the run. To use an edited recipe, start a new run.

## Stop safely

Press **Ctrl-C once**. GenMaster sends nothing new, waits for the requests already sent and saves
their answers. The rest stay pending.

```console
⚠ Stopped: finishing 2 requests already sent; unsent rows stay pending.
```

From another terminal, `genmaster run stop review screening` does the same and returns when the
run has finished stopping. Closing the terminal or sending `SIGTERM` also stops this way. A run
started with `nohup` keeps going when its terminal closes.

Press **Ctrl-C twice** to quit at once. GenMaster does not wait, and you lose the answers that
were on their way. The provider may still do the work and charge for it. Those rows become
failed rows marked as possibly billed. If the run is already stopping, the next Ctrl-C quits at
once.

A sample run cannot be resumed, and `run stop` does not act on it. A [Gemini batch](batch.md)
keeps running at Google whatever you do locally.

## When ten rows fail in a row

A run stops sending after ten consecutive failed rows, which usually means a wrong key, model or
setting. Requests already sent finish, and the other rows stay pending.

The result then shows `Kill switch fired  yes` and the `Latest error`. Read that error. If the
recipe is wrong, correct it and start a new run. If the cause was outside the recipe, such as an
account limit, fix it and resume. The limit of ten is fixed. The command still exits with status
0, so a script must read the row counts.

## Run a CSV without making a project first

`run one-shot` takes the recipe settings and the CSV in one command. It creates a project, a
recipe and a run, so you can resume and export as usual.

```bash
genmaster run one-shot --data abstracts.csv --recipe-name screen --prompt-mode default \
  --prompt-instructions screen-v2.txt --field title --field abstract \
  --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY --limit 2 --dry-run
```

The key must be set in your shell, because there is no project to hold it yet. Apply the preview
as above. The result prints the new project's name, which you use in later commands. With
`--limit`, all rows are copied into the run and the rest stay pending, although this preview
counts only the rows it will send. Every option is listed under [Run
commands](../commands/run.md#genmaster-run-one-shot).

When the run is complete, [export the answers](export.md).
