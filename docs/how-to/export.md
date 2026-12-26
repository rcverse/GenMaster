# Export the responses

Step 6 of 6. At the end you have one file with your rows and their responses, checked against your
data. You need a [run whose rows have been sent](run.md). Exporting reads local files only, sends
nothing and costs nothing.

## Export a finished run

```console
$ genmaster run export review screening
◆ GenMaster · Export Result

▣ Export
  Project  review
  Run      v2-production-20261223-175940
  Path     ~/caffeine-review/genmaster/projects/review/runs/v2-production-2026122
           3-175940/exports/v2-production-20261223-175940-export-20261223-175946.xlsx
  Partial  no
  Rows     completed 12
  State    complete
```

`screening` is the run's label. You can also give the full run name. The file goes into the run's
`exports` folder, and you cannot choose another place. Each export makes a new file.

Check two lines: `Partial` says whether rows were left out for want of a chosen response, and
`Rows` counts them by status. Then [join on your ID and count](#join-on-your-id-and-count).

## Choose the format

| Format | Use it when |
| --- | --- |
| `--format xlsx`, the default | A person will read or filter the responses in a spreadsheet. |
| `--format csv` | Another program needs a table, or a response is very long. |
| `--format jsonl` | A program needs numbers, booleans, lists and objects to keep their types. |

The exact layout of each is in [Output and exit statuses](../reference/output.md#export-files).

## Choose and rename columns

By default you get every column of your data, then the response. A response is one `response_text`
column, or one column for each top-level property of your schema.

`--source-column` picks your columns and `--generated-column` picks response columns. Repeat an
option for each column.

```bash
genmaster run export review screening --format csv --source-column id \
  --generated-column decision --generated-column reason \
  --display-name decision=screen_decision
```

That file starts like this, recorded with a local stand-in that gives scripted responses:

```text
id,screen_decision,reason
1,maybe,Scripted stand-in answer.
```

Each of the two options narrows its own side only. When no [choice is saved](#save-your-choice):

| You give | The file has |
|---|---|
| Neither | All your columns, then all response columns. |
| `--source-column id` only | `id`, then all response columns. |
| `--generated-column decision` only | All your columns, then `decision`. |

For responses only, with none of your columns, name the exact columns with `--column-order`:

```bash
genmaster run export review screening --format csv \
  --column-order decision --column-order reason
```

Keep your ID column too if you will join the file to your data.

`--column-order` sets the exact columns and their order, so a column you leave out of it is
dropped. `--display-name OLD=NEW` changes a heading. The column's own name can hold an equals sign.

## Save your choice

The column and heading options apply to one export. `--save-override` remembers them for that run.
To set them for every run of a project, use
[`project update`](../commands/project.md#genmaster-project-update), which takes the same four
options.

Your options on the command win over the run's saved choice, which wins over the project's. Renamed
headings are combined. Two things to know:

- A column order saved for the project says which columns come first. The others follow, and a name
  that is not there is ignored. To leave columns out of every export, save `--source-column` and
  `--generated-column` instead. An order you give to `run export` still sets the exact columns, and
  one saved with `--save-override` repeats them.
- `project update` does not check column names. A misspelt `--source-column` or
  `--generated-column` makes later exports fail with `Unknown source columns` or `Unknown generated
  columns`.

To clear a saved project choice, use the `--clear-` option for it:

```bash
genmaster project update review --clear-column-order
```

A run's saved choice can be replaced but not removed.

## Export part of a run

If rows are pending or failed, the command says how many and asks whether to export the ones with
responses. Where it cannot ask, it refuses:

```console
$ genmaster run export review v2-production-20261223-175940
◆ GenMaster · Error

⚠ Partial export detected (pending=8, failed=0). Re-run with --allow-partial.
[...]
```

Add `--allow-partial` to export the rows that have a chosen response without being asked. Rows
without a chosen response are left out entirely, with no placeholder and no status column.

[Skipped rows](failures.md#leave-a-row-out) are always left out, and the export is not called
partial. After skipping one row of a finished run, the export reports:

```text
  Partial  no
  Rows     completed 11 · skipped 1
```

## Join on your ID and count

GenMaster adds no row number or key of its own. Keep a column with a unique ID in your data,
include it in the export, and join on it in your spreadsheet or program. The column does not have
to be sent to the model. Rows come out in the order of your data, with gaps where rows are left
out.

Check the join before you use it. This script compares the IDs in two CSV files. Here `responses.csv`
is a copy of the exported CSV:

```python title="check_ids.py"
import csv, sys

def ids(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [row["id"] for row in csv.DictReader(f)]

sent, got = ids(sys.argv[1]), ids(sys.argv[2])
print(len(sent), "rows sent,", len(got), "rows exported")
print("missing:", sorted(set(sent) - set(got)))
```

```console
$ python3 check_ids.py abstracts.csv responses.csv
12 rows sent, 11 rows exported
missing: ['12']
```

The values come from the copy of your data that the run holds, so later edits to your file do not
change the export.

## Excel limits, CSV formulas and earlier responses

- An XLSX cell holds at most 32,767 characters and no control characters. GenMaster cuts longer
  text, removes those characters, and gives the number of cells it changed under `Excel limits`.
  Use `csv` or `jsonl` to keep the whole text.
- A spreadsheet may run a CSV cell as a formula when it starts with `=`, `+`, `-`, `@`, a tab or a
  carriage return. GenMaster writes such text unchanged, whether it came from your data or from the
  model, and gives the number of cells under `Spreadsheets`. A plain number such as `-5` is not
  counted. XLSX stores the text as text, so open that instead.
- The CSV is UTF-8 without a byte order mark. If accented letters look wrong, import it and choose
  UTF-8.
- If you rerun a finished row with `--rerun-resolved` and the new attempt fails, the export keeps
  the earlier response and is not partial. The result lists those rows under `Earlier responses`,
  and so does `run status`. The file itself does not mark them.

## When it goes wrong

- **A column is both yours and the response's**, for example your data already has a `decision`
  column. Name the columns to keep with `--source-column` or `--generated-column`. To keep both,
  rename the property in the schema and start a new run.
- **A Gemini batch still holds the rows.** [Collect it](batch.md) first.
- **The run is a sample run.** Sample runs cannot be exported. Read the responses with
  `run inspect --answers`, or in the [comparison workbook](compare.md) if you compared recipes.
- **`Local mutation lock is already in use`.** The run is still sending. Wait for it to finish.

Every option is under [`run export`](../commands/run.md#genmaster-run-export).
