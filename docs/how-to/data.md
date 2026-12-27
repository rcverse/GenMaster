# Bring your data

Step 1 of 6. At the end you have a project: a folder that holds its own copy of your data.
GenMaster works from an Excel or CSV file with a header row, and each item you want processed is one
row. You need GenMaster [installed](../install.md).

## Create a project from a CSV

Name the project and point it at your file. Nothing is sent.

```bash
genmaster project create review --data abstracts.csv
```

```console
◆ GenMaster · Project Created

◇ Project
  Project        review
  Workspace      ~/caffeine-review/genmaster/projects/review
  Source         ~/caffeine-review/genmaster/projects/review/inputs/source.csv
  Found          12 rows, 3 columns, separated by commas
  Scanned files  –
```

Check that `Found` gives the rows and columns you expect.

The project is inside your [workspace](../concepts.md#where-everything-lives), a folder called
`genmaster`. Check the first line of the copy, which holds your column names:

```bash
head -n 1 genmaster/projects/review/inputs/source.csv
```

You should see each column name, separated by commas. These are the names your
[recipe](recipe.md) will use. [`genmaster setup`](../commands/workspace.md#genmaster-setup) does
this step and the next two by asking six questions, and ends at a preview of the first five rows.

## Create a project from an Excel file

Name the `.xlsx` file in the same way:

```bash
genmaster project create review --data abstracts.xlsx --sheet Papers
```

`--sheet` is needed only when several sheets hold data. Without it, a terminal asks which one, and a script is
refused with their names. The first row of the sheet must hold the column names.

GenMaster takes the value of each cell, whatever the sheet shows:

| In the cell | In your project |
| --- | --- |
| Text | The same text. |
| A number | Its digits, without currency or percent signs: `0.5` for 50%. |
| A number with a format of zeros, such as `000` | With its leading zeros: `007`. |
| A date | `2026-12-26`, with the time when it has one: `2026-12-26 14:30:00`. |
| True or false | `TRUE` or `FALSE`. |
| A formula | Its result, as last saved. |
| Merged cells | The value in the first of them. The others are empty. |

A sheet that Excel hides can be used like any other, and the result says that it is hidden.

Rows and columns that Excel hides or filters out are included, and the result counts them under `Hidden in
Excel`. To leave rows out, delete them from a copy of the file. Empty rows and columns at the end are dropped.

## What your CSV must be

The file must be:

- named `.csv` or `.tsv`;
- saved as UTF-8. A byte order mark, as some spreadsheet programs add, is fine;
- separated by commas, semicolons or tabs;
- headed by a first row of column names, each different;
- even, with as many cells in every row as there are column names.

A cell may span several lines if it is quoted, and blank lines are skipped. A quotation mark that opens and
never closes is refused, because it would turn the rows after it into one cell. GenMaster uses the separator that
splits every row into the same number of columns, and a comma when several do. If none does, it reads the file
as comma separated: it either refuses an uneven row or finds one column.

## Start from a folder of files

To process one file per row, name a folder:

```bash
genmaster project create scans --data papers
```

GenMaster writes a CSV with two columns, `id` and `attachment`, sorted by file path. This folder
held `a.pdf`, `b.txt`, a hidden file and a subfolder. The paths are shortened here:

```console
$ cat genmaster/projects/scans/inputs/source.csv
id,attachment
0001,~/scans/papers/a.pdf
0002,~/scans/papers/b.txt
```

Subfolders are left out unless you add `--recursive`. Hidden files and folders, whose names start
with a dot, are always left out, and the command says how many files that was. To send one, list
it in a CSV of your own.

The files themselves are not copied. The CSV holds their full paths, so leave them where they
are. To send them, name the column in your recipe with `--attachment-field attachment`.

## Attach files to rows of a CSV

A CSV can have text columns and file columns side by side:

```csv
title,pdf,figure
One,/home/ana/papers/one.pdf,/home/ana/figures/one.png
Two,~/papers/two.pdf,
```

Name each file column when you [write the recipe](recipe.md), here
`--attachment-field pdf --attachment-field figure`.

- A cell holds one path, either absolute or starting with `~`. A relative path fails that row.
- A blank cell means this row has no file in that column. If the recipe sends no text columns
  either, a row with no file at all fails without being sent.
- Files are sent in the order you name the columns.
- GenMaster has no list of allowed file types or sizes. Your provider accepts or refuses a file.

The preview checks that each file is there, without opening it. Under `Will fail` it lists the rows
whose file is missing or whose path is relative. Such a row fails before anything is sent for it,
and the others are not affected. Files are read when a row is sent, so a file you change after the
preview is sent as it then is.

## Start with an empty project

If you have no file yet, let GenMaster write the header row:

```bash
genmaster project create notes --column title --column body
```

This writes `id,title,body,attachment` to `genmaster/projects/notes/inputs/source.csv`. The
names `id` and `attachment` are added for you, so you cannot give them to `--column`.
`--empty-source` writes `id,attachment` alone.

Open that file and add one line for each row, filling in `id` yourself. A run or a preview is
refused until there is at least one row.

## Columns worth keeping

Only the columns your recipe names are sent, along with any files. The others stay on your
computer and come back in the [export](export.md), so keep what you need to make sense of the
responses:

- **An ID.** It lets you join the responses to your other data. Make it unique.
- **A title or source**, so you can check a response without looking the row up.
- **Groups you will compare**, such as year or site.

Name columns with letters, digits and underscores, starting with a letter or underscore. A
[customised prompt](recipe.md#write-the-whole-prompt-yourself) cannot refer to any other kind of
name. The export adds the response as columns: `response_text`, or one for each part of [structured
output](structured-answers.md). A preview is refused when your data already has a column of that
name, unless the project's [saved export columns](export.md#save-your-choice) leave one of the two
out.

## Work with corrected data

A project keeps its own copy of your data in `inputs/source.csv`, which is always a comma separated CSV. Later
edits to your original file are not seen, and no command replaces the copy. To work on corrected data, create a new
project from it. That keeps each project's runs together with the data they used.

If you edit the project's copy by hand, keep every column a recipe uses. A preview is refused when
one is missing.

## When it goes wrong

- **The command names a duplicate header, bad encoding or a row with too few or too many cells.**
  Fix your file and run the command again.
- **`Found` says one column, and your file has more.** A row has more or fewer cells than the others, or the
  separator is something else. Correct the file and create a project under another name.
- **A formula has no saved result.** The file was made by a program that does not calculate. Open it in your
  spreadsheet program, save it, and run the command again.
- **The file ends in `.xls`, `.ods` or something else.** Save it as `.xlsx` or CSV.
- **The project already exists.** Choose another name.
- **A preview says the source has no rows yet.** Add rows to the project's `inputs/source.csv`.

Each message is listed in [Errors and
fixes](../reference/errors.md#installing-setting-up-and-projects). Every option is under
[`genmaster project create`](../commands/project.md#genmaster-project-create), and [`genmaster
project show`](../commands/project.md#genmaster-project-show) shows what a project holds.
