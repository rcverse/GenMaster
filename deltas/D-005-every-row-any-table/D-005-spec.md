# D-005 — every row, any table
D-005-every-row-any-table · depth: normal · 2026-12-26 · source: `docs/dev/specs/improvement-backlog.md`, G1 to G3

A row can disappear from the finished file, an Excel or semicolon file cannot be brought in, and a clean run can
show a warning. Each one costs trust before anyone looks at an answer.

## The brief

**What you will get**
- The exported file has every row of the run, in your order. A row without a response keeps your columns, has empty
  response columns, and says why in a new last column, `genmaster_status`.
- The export ends by counting: "3 rows written: 2 with a response, 1 skipped".
- `--answered-only` gives the file as it is today: answered rows, no status column.
- `project create`, `run one-shot` and setup read `.xlsx` files. With several sheets, GenMaster asks which one; a
  script names it with `--sheet`.
- CSV files separated by semicolons or tabs are read correctly, and the screen says what was found: "50 rows, 4
  columns, separated by semicolons".
- A dated version of the model you asked for is no longer called a mismatch. A different model still is.
- A run gets the name its preview showed.
- Commands that GenMaster suggests have the real names filled in, with your `--workspace`, and work when pasted.
- `run list` says "No full runs yet. 2 sample runs." where it said "None found", and `run inspect` says "Can be sent"
  where it said "Contract permits dispatch". The home page stops saying that setup always asks for your model.

**What it will not do**
- An unfinished run is still refused without `--allow-partial`.
- Your own file is never changed. The project keeps a CSV copy, as today, so later edits to the Excel file are not seen.
- Projects, runs and saved previews made by 0.5.0 keep working. Responses in the file are unchanged.
- It does not read `.xls`, `.ods` or Google Sheets links, join sheets, or guess the text encoding of a CSV.
- The comparison workbook, what is sent, and what it costs stay as they are.

**How you will be shown that it works**
- Before and after, on made-up tables with a local stand-in: a run with a skipped, a failed and a waiting row, in all
  three formats.
- The same table as `.xlsx`, comma CSV and semicolon CSV, with `007`, dates and empty cells, giving identical requests.
- A clean run with a dated model name, showing no warning.
- Each suggested command, pasted and run.

**Your calls**
1. Is `genmaster_status` in every export, or only when a row has no response? — I recommend every export, so a script
   can rely on it. The other answer keeps finished files as they are, but the columns then depend on how the run went. **Ruled:** in every export.
2. Do failed and waiting rows get the same treatment as skipped ones, once you allow a partial export? — I recommend
   yes: rows out always equal rows in. The other answer keeps gaps in partial files. **Ruled:** yes, every row stays.
3. How should Excel dates arrive? — I recommend `2026-12-26`, whatever the cell shows, because `03/04` means two
   different days in two countries. The other answer copies the screen, and GenMaster cannot always reproduce it. **Ruled:** `2026-12-26`, whatever the cell shows.
4. Are rows that Excel hides or filters out included? — I recommend yes, with a line that counts them, so that nothing
   is lost silently. The other answer sends only what you can see. **Ruled:** included, and counted on the screen.
5. Does D-004 (Chinese) wait for this before its next milestone? — I recommend yes. Both change the same pages, and it
   is waiting for your review now. **Ruled:** yes, D-004 waits before its next milestone.

## The working contract

### Acceptance
1. An export has one record for each row of the run, in source order, in XLSX, CSV and JSONL. A row without a chosen
   response has its source columns and empty generated columns: blank in XLSX and CSV, null in JSONL.
2. `genmaster_status` is the last column and holds the job's status as `run status` counts it: `completed`, `skipped`,
   `failed_request`, `failed_validation`, `pending`. A response the user accepted after it failed its check is
   `accepted`. A row exported with a response from before a failed attempt keeps its response and shows its failed
   status.
3. The screen counts rows written and rows by status. JSON adds `rows_written` and `rows_without_response`. `partial`
   keeps its value and is described as "some rows that should have a response have none".
4. `--answered-only` writes only rows with a response and no status column. Without `--allow-partial`, an unfinished run
   is refused as before, with or without it.
5. `--column-order` on the command stays exact: the status column is there only when named. A saved order that does not
   name it gets it last. `--display-name` can rename it.
6. Data that already has a `genmaster_status` column, such as an export used for a second stage, keeps it, and the new
   one is `genmaster_status_2`. The screen says so.
7. `.xlsx` is accepted wherever `--data` takes a CSV, and in setup. One sheet is used without a question. With several,
   a terminal asks, and otherwise the command is refused with the sheet names and `--sheet`. Empty sheets are not offered.
8. A cell arrives as: text unchanged; a whole number without a decimal part; a number whose format is only zeros with its
   leading zeros; a date as `YYYY-MM-DD`, with the time when it has one; true and false as `TRUE` and `FALSE`; an empty
   cell as empty; a formula as its saved result. A formula with no saved result is refused, naming the cell. Trailing
   empty rows and columns are dropped. A column with values and no heading is refused, naming the column.
9. Hidden rows and columns are included and counted on the screen.
10. A `.csv` is read by comma, semicolon or tab: the one that splits every row into the same number of columns, more
    than one. Comma wins when several do. A file that none of them splits is one column, as today. The separator, rows
    and columns are shown by `project create`, the one-shot preview and setup, and are in the JSON of the first two;
    setup needs a person.
11. The project's copy is a comma CSV, and every later step reads it. A comma CSV is copied byte for byte, as today.
12. `.xls`, `.ods` and other files are refused with what to do: save as `.xlsx` or CSV.
13. The served model equals the one sent when it is the same name followed by a date or a three-digit version, or the
    name without `-latest` followed by one, with or without a `models/` prefix. A shorter number is another model:
    `claude-opus-5-6` is not `claude-opus-5`. `run inspect --job` still shows the served
    name. Anything else is a mismatch.
14. An applied preview creates its run under the name the preview showed; when that name is taken, a number is added and
    the result says the real name.
15. Every command in a remedy or next step that GenMaster prints while it knows the project, run, recipe or job has them
    filled in and carries the `--workspace` that was given.
16. The two program messages and the home page sentence read as the brief says.
17. The docs, reference, recorded output, home page and packaged skill match. The skill's hand-back counts rows by
    `genmaster_status`, and its intake accepts Excel and asks which sheet.

### Decisions
1. Excel and separators are converted once, when the data enters the project; every later step reads the same comma CSV.
   One reader stays the truth.
2. The status words are the job statuses users already meet, and `accepted`, the word `run inspect` and the docs use.
3. The reader for Excel is the library already installed for writing it, so no dependency is added.

### Touched seams
- Export and its result in `runs` and `app`; source reading, project creation, one-shot planning, setup; provider report
  comparison; run naming at apply; remedies in the CLI.
- Truth files: `PRODUCT.md` (inputs), `README.md`, `docs/how-to/data.md`, `export.md`, `failures.md`, `try.md`,
  `docs/commands/`, `docs/reference/`, `docs/tutorial.md`, the packaged skill, the home page and its recordings.
- Overlap: D-004 edits the home page, its build and the Chinese copies of several of these pages.

### Deferrals
- G4 to G11 — `docs/dev/specs/improvement-backlog.md`, each its own delta.
- `.xls`, `.ods` and other encodings — when a user asks.
Ledger: C4, A7 and the "status column" item of the operator backlog settled here; A5 (refreshing a project's data)
postponed; the rest not due.
