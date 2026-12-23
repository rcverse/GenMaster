# Compare recipes

At the end you have one workbook with the answers of two or more recipes side by side, on the same
rows. Use this when you want to choose between two sets of instructions, two models or two settings.
GenMaster does not score the answers. You read them and decide.

It adds to step 4, [Try a few rows](try.md), before you [run the rest](run.md). You need a project,
the recipes to compare and a [key](provider.md). To make a second version of a recipe, see
[Keep two versions side by side](recipe.md#keep-two-versions-side-by-side).

## Choose the rows once

A sample set is a selection of rows that is saved and then never changes, so every recipe you try
later meets the same rows.

```bash
genmaster sample-set create review pilot --rows 8 --seed 20
```

GenMaster picks eight rows at random. The seed makes the choice repeatable: the same seed on the
same data picks the same rows. Without `--seed` the choice is random and cannot be repeated.
Use `--percent 10` in place of `--rows` for a share of the data.

To see which rows were picked, open `subset.csv` in the folder the command prints.

## Preview and run

These commands compare two recipes called `v1` and `v2`. Name every recipe you want to compare:

```console
$ genmaster sample run review --sample-set pilot --recipe v1 --recipe v2 --dry-run
◆ GenMaster · Sample Preview

▶ Sample
  Sending  8 rows of sample set pilot to 2 recipes (16 requests)
           then a workbook comparing v1, v2
[...]
```

> [!IMPORTANT]
> Every recipe is sent every row in the sample. Two recipes over eight rows is 16 paid requests,
> and a production run later sends those eight rows again.

Below the first lines, the preview describes each recipe in turn. Check that they differ only
where you meant them to. If you are comparing instructions, the model and settings should match. Add
`--show-row 1` to read the first row's finished request for each recipe.

Apply the preview with the ID it prints:

```bash
genmaster run apply --id d78c5d9b1d4173d1 --yes
```

```console
◆ GenMaster · Apply Result

▶ Sample
  Project     review
  Sample set  pilot
  Comparison  ~/caffeine-review/genmaster/projects/review/compare/20261223-175951
              /comparison.xlsx

◉ v1
  Rows  completed 8
  Run   v1-sample-20261223-175948-863981

◉ v2
  Rows  completed 8
  Run   v2-sample-20261223-175948-863981
```

The recipes run one after the other, not at the same time.

## Read the workbook

The `Comparison` sheet has one line per row of the sample. Your own columns come first, named
`source:title` and so on, then each recipe's answer in columns named after the recipe. These are
four lines from the caffeine review, where `v1` asks for a decision and `v2` also states the
criteria:

| source:title | v1:decision | v2:decision |
|---|---|---|
| Coffee and a PhD: a seven-year self-study (n = 1) | include | exclude |
| Espresso and maze performance in rats | exclude | exclude |
| A systematic review of systematic reviews | maybe | exclude |
| Thinking you had coffee | include | maybe |

Start with the rows where the recipes disagree. For each one, ask which answer you would have
given, and which sentence in the instructions led to it. A row that both recipes get wrong
usually means the instructions leave something out.

A recipe that failed on a row shows `[FAILED_REQUEST]` or `[FAILED_VALIDATION]` there. The other
sheets hold each recipe's answers on their own.

## Compare sample runs you already have

You can add a recipe later without paying for the others again. Run it alone on the same sample
set, then build a new workbook from the saved runs. This reads local files only.

```bash
genmaster sample compare review --run v1-sample-20261223-175948-863981 \
  --run v2-sample-20261223-175948-863981
```

Use the full run names. The runs must come from the same sample set.

## If something goes wrong

- **The data changed.** A sample set belongs to the exact data it was drawn from. If you edit
  `inputs/source.csv` afterwards, create a new sample set before you preview. The preview does not
  warn you, and applying it fails.
- **Some rows failed.** A sample run cannot be resumed. Fix the cause, then preview a new sample
  run. Every row in it is sent again.
- **You stopped it with Ctrl-C.** The requests already sent are finished and saved. The workbook is
  still written, with `[PENDING]` for the rows that were not sent.

When you have settled on a recipe, [run it on all your data](run.md). The exact entries are
[`sample-set create`](../commands/sample.md#genmaster-sample-set-create),
[`sample run`](../commands/sample.md#genmaster-sample-run) and
[`sample compare`](../commands/sample.md#genmaster-sample-compare).
