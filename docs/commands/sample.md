# Sample commands

A sample set is a fixed selection of rows. A sample run sends those rows through one or more
recipes and compares the answers. For the job these commands do together, see
[Compare recipes on a sample](../how-to/compare.md).

Only `sample run` can send data or cost money. The other commands read and write local files.

## `genmaster sample-set create`

<!-- cli: genmaster sample-set create -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | A sample set, with the chosen rows and seed. | Yes. |

```text
genmaster sample-set create PROJECT NAME [OPTIONS]
```

```bash
genmaster sample-set create review pilot --rows 8
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project whose source rows to select. |
| `NAME` | New sample-set name. |

| Option | What it does |
| --- | --- |
| `--rows N` | Select exactly N rows; mutually exclusive with `--percent`. |
| `--percent PERCENT` | Select PERCENT of rows (0 < PERCENT <= 100); mutually exclusive with `--rows`. |
| `--seed N` | Seed row selection for reproducible samples. |

<!-- /cli -->

Give exactly one of `--rows` and `--percent`. A percentage is rounded down, with a minimum of one
row, so 50 percent of five rows is two. The rows are chosen at random and kept in the order of your
data.

A sample set cannot be changed or deleted by a command. To choose different rows, create another
one under a new name. It is tied to the project's data as it was at that moment. If
`inputs/source.csv` changes, the set can no longer be used for new runs. A preview does not notice
this. Applying it fails and uses up the ID, so create a new set first.

It writes `sample_set.yaml`, with the seed and the positions of the chosen rows, and `subset.csv`,
with the rows themselves, to `projects/PROJECT/inputs/sample_sets/NAME/`.

## `genmaster sample-set list`

<!-- cli: genmaster sample-set list -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Nothing. | Yes. |

```text
genmaster sample-set list PROJECT
```

```bash
genmaster sample-set list review
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project whose sample sets to list. |

<!-- /cli -->

Prints the name, the way the rows were chosen and the number of rows for each set.

## `genmaster sample-set show`

<!-- cli: genmaster sample-set show -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Nothing. | Yes. |

```text
genmaster sample-set show PROJECT NAME
```

```bash
genmaster sample-set show review pilot
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project that owns the sample set. |
| `NAME` | Sample-set name to inspect. |

<!-- /cli -->

Prints the number of rows and where the files are. To see which rows were chosen, open
`subset.csv`, or run the command with `--output jsonl` to get their positions and the seed.

## `genmaster sample run`

<!-- cli: genmaster sample run -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| Yes, the sample's rows, once per recipe, after approval. With `--dry-run`, no. | Yes. | One run per recipe, and a comparison for two or more. With `--dry-run`, only a saved preview. | Yes. |

```text
genmaster sample run PROJECT [OPTIONS]
```

```bash
genmaster sample run review --sample-set pilot --recipe v2 --dry-run
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project to sample. |

| Option | What it does |
| --- | --- |
| `--sample-set NAME` | Sample set to use; omit to use the project's default or resolved selection. |
| `--recipe NAME` | Repeatable recipe to run; omit to use the project's recipe selection. |
| `--yes` | Grant permission to execute provider requests; required headlessly. |
| `--dry-run` | Save a local preview without writing run artifacts or spending. |
| `--show-row ROW` | Also show the finished request for one row, by its number: all the text, the files and the schema. It prints your data and is never saved in the preview. |

<!-- /cli -->

Each recipe is sent every row of the sample. When the project has one sample set you can leave
`--sample-set` out. With several, name one or set a default with [`project
update`](project.md#genmaster-project-update). Without `--recipe`, the project's default recipe
runs, or the newest recipe if no default is set.

With `--dry-run` the command saves a preview, and [`run apply`](run.md#genmaster-run-apply) runs it.
With `--yes` it sends the rows straight away. With neither, it shows the preview and asks.

One run is created for each recipe, named `RECIPE-sample-DATE-TIME`. With two or more recipes it
also writes a comparison workbook. The recipes run one after the other. All their API keys are
checked before the first request.

Some things work differently from a production run:

- A sample run cannot be resumed, exported or labelled. [`run status`](run.md#genmaster-run-status)
  and [`run inspect`](run.md#genmaster-run-inspect) read it by its full name.
- A column that [chooses the recipe for each row](../how-to/per-row.md) is ignored.
- It cannot use [Gemini batch](../how-to/batch.md).

## `genmaster sample compare`

<!-- cli: genmaster sample compare -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | A new folder under `compare/`, with the workbook and a list of its runs. | Yes. |

```text
genmaster sample compare PROJECT [OPTIONS]
```

```bash
genmaster sample compare review --run v1-sample-20261223-175948-863981 \
  --run v2-sample-20261223-175948-863981
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the sample runs. |

| Option | What it does |
| --- | --- |
| `--run NAME` | Repeatable sample-run name; provide the runs to compare. **Required.** |

<!-- /cli -->

Builds a new workbook from sample runs that already exist, and sends nothing. Name at least two
runs, in full. They must come from the same project and the same sample set. Earlier workbooks are
kept.

The workbook is `comparison.xlsx`, in a new folder under `projects/PROJECT/compare/`:

| Sheet | Contents |
|---|---|
| `Comparison` | Every column of your data as `source:COLUMN`, then each recipe's answer as `RECIPE:COLUMN`. |
| One sheet for each run | The same columns for one recipe. |

The answer columns are the top-level properties of the recipe's schema, or `response_text` when the
recipe has none. A row without an answer shows `[FAILED_REQUEST]`, `[FAILED_VALIDATION]`,
`[PENDING]` or `[SKIPPED]`.
