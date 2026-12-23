# Prepare data and files

GenMaster works from a CSV with a header row, and each item you want processed is one row. This
page gets your data into a project, whether you start with a CSV, a folder of files or nothing
yet. Read it before `genmaster project create`.

## Start from a CSV

```bash
genmaster project create review --data abstracts.csv
```

The file must be:

- named `.csv`;
- saved as UTF-8. A byte order mark, as some spreadsheet programs add, is fine;
- separated by commas;
- headed by a first row of column names, each different;
- even, with as many cells in every row as there are column names.

A cell may span several lines if it is quoted, and blank lines are skipped. GenMaster refuses a
file that breaks the header or cell-count rules. It does not notice the wrong separator: a file
separated by semicolons is read as one long column. Check the column names when you create your
first recipe.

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
0001,~/scans/papers/.DS_Store
0002,~/scans/papers/a.pdf
0003,~/scans/papers/b.txt
```

Subfolders are left out unless you add `--recursive`.

> [!IMPORTANT]
> Hidden files become rows too, including `.DS_Store` on macOS and any `.env` in the folder.
> A recipe that attaches the `attachment` column sends them to your provider. Before you run,
> open `inputs/source.csv` and delete the lines you do not want sent, or make the project from
> a folder that holds only the files you mean to process.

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
- A blank cell means this row has no file in that column.
- Files are sent in the order you name the columns.
- GenMaster has no list of allowed file types or sizes. Your provider accepts or refuses a file.

Files are read when a row is sent, not when you preview. The preview lists file names without
opening them, so a wrong path passes it. A file you change after the preview is sent as it then
is, and a missing file fails its row before anything is sent for that row.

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

## Work with corrected data

A project keeps its own copy of your CSV in `inputs/source.csv`. Later edits to your original
file are not seen, and no command replaces the copy. To work on corrected data, create a new
project from it. That keeps each project's runs together with the data they used.

> [!IMPORTANT]
> Keep every column name a recipe uses. If an attachment column is renamed or removed from the
> project's copy, rows can be sent without their files and still be marked completed. Check the
> `Sends` line of each preview.

## Columns worth keeping

Only the columns your recipe names are sent, along with any files. The others stay on your
computer and come back in the [export](export.md), so keep what you need to make sense of the
answers:

- **An ID.** It lets you join the answers to your other data. Make it unique.
- **A title or source**, so you can check an answer without looking the row up.
- **Groups you will compare**, such as year or site.

Name columns with letters, digits and underscores, starting with a letter or underscore. A
[customised prompt](recipe.md#write-your-own-template) cannot refer to any other kind of name.
Avoid `response_text` and the names of the parts in your [structured
answer](structured-answers.md), which the export adds as columns.
