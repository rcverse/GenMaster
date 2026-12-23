# Export and join answers

An export is one file with your rows and their answers. Make it when a run has finished,
then join it back to your own data on an ID column. Exporting reads local files only, sends
nothing and costs nothing.

## Export a finished run

```console
$ genmaster run export review screening
◆ GenMaster · Export Result

▣ Export
  Project  review
  Run      v2-production-20261223-171209
  Path     ~/caffeine-review/genmaster/projects/review/runs/v2-production-2026122
           3-171209/exports/v2-production-20261223-171209-export-20261223-171214.xlsx
  Partial  no
  Rows     completed 12
  State    complete
```

`screening` is the run's label. You can also give the full run name. The file goes into the
run's `exports` folder, and you cannot choose another place. Each export makes a new file.

Choose the format with `--format`:

| Format | Use it when |
| --- | --- |
| `xlsx`, the default | A person will read or filter the answers in a spreadsheet. |
| `csv` | Another program needs a table, or an answer is very long. |
| `jsonl` | A program needs numbers, booleans, lists and objects to keep their types. |

The exact layout of each is in [Output and export formats](../reference/output.md#export-files).

## Choose and rename columns

By default you get every column of your data, then the answer. An answer is one
`response_text` column, or one column for each top-level property of your schema.

```bash
genmaster run export review screening --format csv --source-column id \
  --generated-column decision --generated-column reason \
  --display-name decision=screen_decision
```

That file starts like this, recorded with a local stand-in that gives scripted answers:

```text
id,screen_decision,reason
1,maybe,Scripted stand-in answer.
```

Repeat an option for each column. `--source-column` picks your columns and
`--generated-column` picks answer columns. `--column-order` sets the exact columns and
their order, so a column you leave out of it is dropped. `--display-name OLD=NEW` changes a
heading.

## Save your choice

These options apply to one export. `--save-override` remembers them for that run. To set
them for every run of a project, use [`project update`](../commands/project.md), which
takes the same four options.

Your options on the command win over the run's saved choice, which wins over the project's.
Renamed headings are combined. Two things can surprise you:

- A saved column order still applies when you later give only `--source-column` or
  `--generated-column`. It can hide a column you asked for, or fail with
  `Unknown column_order entries`. Give `--column-order` too.
- `project update` does not check column names. A misspelt one makes later exports fail
  with `Unknown source columns` or `Unknown generated columns`.

To clear saved project columns, run `genmaster project configure review --section export`.
A renamed heading can only be removed by editing `project.yaml`, and a run's saved choice
can be replaced but not removed.

## Export part of a run

If rows are pending or failed, the command says how many and asks whether to export the ones with
answers. Where it cannot ask, it refuses:

```console
$ genmaster run export review v2-production-20261223-171209
◆ GenMaster · Error

⚠ Partial export detected (pending=8, failed=0). Re-run with --allow-partial.
[...]
```

Add `--allow-partial` to export the rows that have answers without being asked. Rows without an
answer are left out entirely, with no placeholder and no status column.

[Skipped rows](failures.md) are always left out, and the export is not called partial.
After skipping one row of a finished run, the export reports:

```text
  Partial  no
  Rows     completed 11 · skipped 1
```

## Join on your ID and count

GenMaster adds no row number or key of its own. Keep a column with a unique ID in your
data, include it in the export, and join on it in your spreadsheet or program. The column
does not have to be sent to the model. Rows come out in the order of your data, with gaps
where rows are left out.

Check the join before you use it. This script compares the IDs in two CSV files:

```python
import csv, sys

def ids(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return [row["id"] for row in csv.DictReader(f)]

sent, got = ids(sys.argv[1]), ids(sys.argv[2])
print(len(sent), "rows sent,", len(got), "rows exported")
print("missing:", sorted(set(sent) - set(got)))
```

```console
$ python3 check_ids.py abstracts.csv answers.csv
12 rows sent, 11 rows exported
missing: ['12']
```

The values come from the copy of your data that the run holds, so later edits to your file
do not change the export.

## Limits to know

- An XLSX cell holds at most 32,767 characters and no control characters. GenMaster cuts longer
  text, removes those characters, and gives the number of cells it changed under `Excel limits`.
  Use `csv` or `jsonl` to keep the whole text.
- A spreadsheet may run a CSV cell that starts with `=`, `+`, `-` or `@` as a formula.
  GenMaster writes such text unchanged, whether it came from your data or from the model.
  XLSX stores it as plain text, so open that instead.
- The CSV is UTF-8 without a byte order mark. If accented letters look wrong, import it and
  choose UTF-8.
- If you rerun a finished row with `--rerun-resolved` and the new attempt fails, the export
  keeps the earlier answer and is not partial. The result lists those rows under `Earlier
  answers`, and so does `run status`. The file itself does not mark them.

## If the export is refused

- **A column is both yours and the answer's**, for example your data already has a
  `decision` column. Name the columns to keep with `--source-column` or
  `--generated-column`. To keep both, rename the property in the schema and start a new
  run.
- **A Gemini batch still holds the rows.** [Collect it](batch.md) first.
- **The run is a sample run.** Sample runs cannot be exported. Use the
  [comparison workbook](compare.md).
- **`Local mutation lock is already in use`.** The run is still sending. Wait for it to
  finish.

Every option is listed under [Run commands](../commands/run.md).
