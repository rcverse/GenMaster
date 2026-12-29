# Vary the recipe by row

At the end you have one run in which some rows are treated differently: another prompt, another
model or a different setting. A recipe column picks a whole recipe for each row. A column of extra
settings changes provider settings for a row and keeps the recipe. If the only difference is in the
data, put it in a [column the recipe sends](recipe.md) instead.

It changes step 2, [Write a recipe](recipe.md). Steps 4 and 5 run as usual. You need a
[project](data.md), a [recipe](recipe.md) and a [key](provider.md).

## Choose the recipe for each row

Add a column to your CSV with a recipe name, or nothing:

```csv
id,title,recipe
1,Caffeine and working memory,
2,Espresso and maze performance in rats,
3,A review of caffeine reviews,reviews
4,Decaf and the placebo effect,nosuch
5,Tea and attention,
```

[Create each recipe](recipe.md), then tell the project which column to read. The project needs a
default recipe at the same time:

```bash
genmaster project update mixed --default-recipe summary --recipe-field recipe
```

Then preview. It sends nothing, counts the rows for each recipe and describes each one:

```console
$ genmaster run start mixed --recipe summary --dry-run
❯ GenMaster.  ▶ Run preview

⚠ 4 requests would be sent to 127.0.0.1:8870, and 1 row would fail without being sent.
  Nothing has been sent.

▤ Data
  Rows        all 5, from source.csv
              recipe chosen per row by column recipe; blank cells use summary
              summary: 3 rows (0 named)
              nosuch: 1 row (1 named), no such recipe
              reviews: 1 row (1 named)
  Will fail   1 row, without being sent
              0004: the project has no recipe named nosuch
[...]
```

- A blank cell uses the recipe of the run, which is the one you give with `--recipe`, or the
  project's default.
- A name with `no such recipe` still previews. If you apply it, that row fails without being
  sent. Fix the cell or create the recipe first.
- Each row uses everything in its recipe: prompt, columns, model, key and schema. The column of
  names is not sent unless a recipe also lists it with `--field`.
- A [sample run](compare.md) ignores the column, so that compared recipes see the same rows.
- [Gemini batch](batch.md) needs a single recipe. It refuses a run that resolves to more, or a row
  that names a recipe the project does not have.

To stop choosing by row:

```bash
genmaster project update mixed --clear-recipe-field
```

At a terminal, `genmaster project configure mixed --section defaults` does the same: tick the recipe
column and choose `Clear`.

## Change provider settings for one row

Add a column whose cells hold a JSON object of extra settings. In CSV, quote the cell and
double the quotes inside it:

```csv
id,title,options
1,Caffeine and working memory,
2,Espresso and maze performance in rats,"{""temperature"": 0}"
```

Name that column in the recipe:

```bash
genmaster recipe update mixed summary --provider-options-field options
```

With `{"temperature": 0.2}` as the recipe's `--extra-body`, row 1 was sent with
`temperature` 0.2 and row 2 with 0. [Connect a model](provider.md) explains extra settings.

- A blank cell leaves the recipe's extra settings as they are.
- A row's field replaces the recipe's field of the same name. Nested objects are replaced
  whole, not merged.
- Extra settings cannot override what the recipe sets through its own options, such as the model or
  the thinking level.
- The column is not added to the prompt unless you also name it with `--field`.
- Gemini batch refuses a recipe that has this column, even if every cell is blank.

The preview says `rows may add or replace fields from options`, but it neither shows nor checks
the cells.

## When it goes wrong

- A cell that is not a JSON object, or that sets a field the recipe does not allow, fails its own
  row.
- So does a recipe name that does not exist.

Nothing is sent for that row, and the other rows run. To get the reason, run:

```bash
genmaster run inspect <project> <run> --job <job>
```

For a bad cell of extra settings it reads:

```text
Extra settings column 'options' must hold a JSON object. This row's cell is not valid
JSON (Expecting value at line 1 column 1). Correct the source cell and create a new run:
this run reads its frozen row, so it would fail the same way again.
```

A run holds its own copy of the rows, so resuming it cannot pick up a corrected cell. You can
[skip the row](failures.md), or correct the data and start a new run.

> [!IMPORTANT]
> A new run sends every row again, including those that already have responses, and you pay for
> them again. Check the JSON in your cells before you apply the first preview.

The exact options are under [`project update`](../commands/project.md#genmaster-project-update),
[`recipe update`](../commands/recipe.md#genmaster-recipe-update) and
[`run start`](../commands/run.md#genmaster-run-start).
