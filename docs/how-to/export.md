# Export the responses

Step 6 of 6. At the end you have one file with your rows and their responses, checked against your
data. You need a [run whose rows have been sent](run.md). Exporting reads local files only, sends
nothing and costs nothing.

## Export a finished run

```console
$ genmaster run export review screening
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

`screening` is the run's label. You can also give the full run name. The file goes into the run's
`exports` folder, and you cannot choose another place. Each export makes a new file.

The file has every row of the run, in the order of your data. Check two lines: `Rows` counts the rows
written, and says why any of them has no response. `Partial` says whether some rows that should have a
response have none. Then [join on your ID and count](#join-on-your-id-and-count).

## Read the status of each row

The last column, `genmaster_status`, says where each response came from, or why there is none:

| Status | The row has |
| --- | --- |
| `completed` | A response that passed its checks. |
| `accepted` | A response that was cut off or refused, and that you [accepted](failures.md#choose-a-different-response). |
| `skipped` | No response, because you [left it out](failures.md#leave-a-row-out). |
| `failed_request`, `failed_validation` | No response you can use, or [an earlier one](#excel-limits-csv-formulas-and-earlier-responses). |
| `pending` | No response yet. |

A row without a response keeps your columns, and its response columns are empty. For a file of answered
rows alone, without the status column:

```bash
genmaster run export review screening --answered-only
```

If your data already has a column called `genmaster_status`, such as an export you use for a second stage, it
stays as it is. The new column is then `genmaster_status_2`, and the result says so.

## Choose the format

| Format | Use it when |
| --- | --- |
| `--format xlsx`, the default | A person will read or filter the responses in a spreadsheet. |
| `--format csv` | Another program needs a table, or a response is very long. |
| `--format jsonl` | A program needs numbers, booleans, lists and objects to keep their types. |

The exact layout of each is in [Output and exit statuses](../reference/output.md#export-files).

## Choose and rename columns

By default you get every column of your data, then the response. A response is one `response_text`
column, or one column for each top-level property of your schema. `genmaster_status` comes last.

`--source-column` picks your columns and `--generated-column` picks response columns. Repeat an
option for each column.

```bash
genmaster run export review screening --format csv --source-column id \
  --generated-column decision --generated-column reason \
  --display-name decision=screen_decision
```

That file starts like this, recorded with a local stand-in that gives scripted responses:

```text
id,screen_decision,reason,genmaster_status
1,maybe,Scripted stand-in answer.,completed
```

Each of the two options narrows its own side only. When no [choice is saved](#save-your-choice):

| You give | The file has |
|---|---|
| Neither | All your columns, all response columns, then the status. |
| `--source-column id` only | `id`, all response columns, then the status. |
| `--generated-column decision` only | All your columns, `decision`, then the status. |

For responses only, with none of your columns, name the exact columns with `--column-order`:

```bash
genmaster run export review screening --format csv \
  --column-order decision --column-order reason
```

Keep your ID column too if you will join the file to your data.

`--column-order` sets the exact columns and their order, so a column you leave out of it is
dropped, `genmaster_status` too. `--display-name OLD=NEW` changes a heading. The column's own name can
hold an equals sign.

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
  one saved with `--save-override` repeats them. `genmaster_status` follows a saved order that does not
  name it.
- `project update` does not check column names. A misspelt `--source-column` or
  `--generated-column` makes later exports fail with `Unknown source columns` or `Unknown generated
  columns`.

To clear a saved project choice, use the `--clear-` option for it:

```bash
genmaster project update review --clear-column-order
```

A run's saved choice can be replaced but not removed.

## Export part of a run

If a row that is not skipped has no response to use, the command says how many rows are pending or failed and
asks whether to export. Where it cannot ask, it refuses:

```console
$ genmaster run export review v2-production-20261223-175940
❯ GenMaster.  ✗ Error

✗ Partial export detected (pending=8, failed=0). Re-run with --allow-partial.
[...]
```

Add `--allow-partial` to export without being asked. The pending and failed rows are in the file, with
their status and no response.

[Skipped rows](failures.md#leave-a-row-out) are in the file too, and do not make the export partial. After
skipping one row of a finished run, the export reports:

```text
  Rows     12 rows written: 11 with a response, 1 skipped
[...]
  Partial  no
```

## Join on your ID and count

GenMaster adds no row number or key of its own. Keep a column with a unique ID in your data,
include it in the export, and join on it in your spreadsheet or program. The column does not have
to be sent to the model.

Check the join before you use it. This script compares the IDs in two CSV files. Here `responses.csv`
is a copy of a CSV exported with `--answered-only`:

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
  and so does `run status`. In the file they show the failed status beside the response.

## When it goes wrong

- **A column is both yours and the response's**, for example your data already has a `decision`
  column. Name the columns to keep with `--source-column` or `--generated-column`. To keep both,
  rename the property in the schema and start a new run.
- **A Gemini batch still holds the rows.** [Collect it](batch.md) first.
- **The run is a sample run.** Sample runs cannot be exported. Read the responses with
  `run inspect --answers`, or in the [comparison workbook](compare.md) if you compared recipes.
- **`Local mutation lock is already in use`.** The run is still sending. Wait for it to finish.

Every option is under [`run export`](../commands/run.md#genmaster-run-export).
