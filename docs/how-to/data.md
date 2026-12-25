# Bring your data

Step 1 of 6. At the end you have a project: a folder that holds its own copy of your data.
GenMaster works from a CSV with a header row, and each item you want processed is one row. You
need GenMaster [installed](../install.md).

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
  Scanned files  –
```

The project is inside your [workspace](../concepts.md#where-everything-lives), a folder called
`genmaster`. Check the first line of the copy, which holds your column names:

```bash
head -n 1 genmaster/projects/review/inputs/source.csv
```

You should see each column name, separated by commas. These are the names your
[recipe](recipe.md) will use. [`genmaster setup`](../commands/workspace.md#genmaster-setup) does
this step and the next two by asking questions.

## What your CSV must be

The file must be:

- named `.csv`;
- saved as UTF-8. A byte order mark, as some spreadsheet programs add, is fine;
- separated by commas;
- headed by a first row of column names, each different;
- even, with as many cells in every row as there are column names.

A cell may span several lines if it is quoted, and blank lines are skipped. GenMaster refuses a
file that breaks the header or cell-count rules. It does not notice the wrong separator: a file
separated by semicolons is read as one long column.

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

A project keeps its own copy of your CSV in `inputs/source.csv`. Later edits to your original
file are not seen, and no command replaces the copy. To work on corrected data, create a new
project from it. That keeps each project's runs together with the data they used.

If you edit the project's copy by hand, keep every column a recipe uses. A preview is refused when
one is missing.

## When it goes wrong

- **The command names a duplicate header, bad encoding or a row with too few or too many cells.**
  Fix your file and run the command again.
- **All your column names appear as one name.** The file is separated by something other than
  commas. Save it with commas and create a project under another name.
- **The project already exists.** Choose another name.
- **A preview says the source has no rows yet.** Add rows to the project's `inputs/source.csv`.

Each message is listed in [Errors and
fixes](../reference/errors.md#installing-setting-up-and-projects). Every option is under
[`genmaster project create`](../commands/project.md#genmaster-project-create), and [`genmaster
project show`](../commands/project.md#genmaster-project-show) shows what a project holds.
