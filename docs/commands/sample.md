# `genmaster sample`

A sample set is a fixed selection of rows. A sample run sends those rows through one or more
recipes and compares the responses. The `sample-set` commands make and read sample sets, and the
`sample` commands run and compare them. For the job in order, see [Compare
recipes](../how-to/compare.md).

Only `sample run` can send data or cost money. The other commands on this page read and write
local files.

## `genmaster sample-set create`

Picks a fixed set of rows from a project's data and saves it under a name.

<!-- cli: genmaster sample-set create -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | A sample set, with the chosen rows and seed. | Yes. |

```text
genmaster sample-set create <project> <name> [OPTIONS]
```

```bash
genmaster sample-set create <project> <sample-set> --rows 8
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project whose source rows to select. |
| `<name>` | New sample-set name. |

| Option | What it does |
| --- | --- |
| `--rows <n>` | Select exactly N rows; mutually exclusive with `--percent`. |
| `--percent <percent>` | Select PERCENT of rows (0 < PERCENT <= 100); mutually exclusive with `--rows`. |
| `--seed <n>` | Seed row selection for reproducible samples. |

<!-- /cli -->

**Result.** `sample_set.yaml`, with the seed and the positions of the chosen rows, and
`subset.csv`, with the rows themselves, in `projects/<project>/inputs/sample_sets/<name>/`.

Give exactly one of `--rows` and `--percent`. A percentage is rounded down, with a minimum of one
row, so 50 percent of five rows is two. The rows are chosen at random and kept in the order of your
data.

A sample set cannot be changed or deleted by a command. To choose different rows, create another
one under a new name. It is tied to the project's data as it was at that moment. If
`inputs/source.csv` changes, `sample run` refuses the set, at the preview too, so create a new
one.

See also: [Compare recipes](../how-to/compare.md), [`sample run`](#genmaster-sample-run).

## `genmaster sample-set list`

Lists a project's sample sets.

<!-- cli: genmaster sample-set list -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Nothing. | Yes. |

```text
genmaster sample-set list <project>
```

```bash
genmaster sample-set list <project>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project whose sample sets to list. |

<!-- /cli -->

**Result.** For each set, its name, the way the rows were chosen and the number of rows.

See also: [`sample-set show`](#genmaster-sample-set-show) for one set.

## `genmaster sample-set show`

Shows one sample set's size and where its files are.

<!-- cli: genmaster sample-set show -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Nothing. | Yes. |

```text
genmaster sample-set show <project> <name>
```

```bash
genmaster sample-set show <project> <sample-set>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project that owns the sample set. |
| `<name>` | Sample-set name to inspect. |

<!-- /cli -->

**Result.** The number of rows and where the files are. To see which rows were chosen, open
`subset.csv`, or run the command with `--output jsonl` to get their positions and the seed.

See also: [Files and run records](../reference/files.md).

## `genmaster sample run`

Sends the rows of a sample set through one or more recipes.

<!-- cli: genmaster sample run -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| Yes, the sample's rows, once per recipe, after approval. With `--dry-run`, no. | Yes. | One run per recipe, and a comparison for two or more. With `--dry-run`, only a saved preview. | Yes. |

```text
genmaster sample run <project> [OPTIONS]
```

```bash
genmaster sample run <project> --sample-set <sample-set> --recipe <recipe> --dry-run
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project to sample. |

| Option | What it does |
| --- | --- |
| `--sample-set <name>` | Sample set to use. Without it, the project's default, or its only sample set. |
| `--recipe <name>` | Recipe to run; repeat it to compare several. Without it, the project's default recipe, or the newest if no default is set. |
| `--yes` | Grant permission to execute provider requests; required headlessly. |
| `--dry-run` | Save a local preview without writing run artifacts or spending. |
| `--show-row <row>` | Also show the finished request for one row, by its number: all the text, the files and the schema. It prints your data and is never saved in the preview. |

<!-- /cli -->

**Result.** One run for each recipe, named `<recipe>-sample-<date>-<time>`, each with every row of the
sample. With two or more recipes there is also a comparison workbook. The recipes run one after
the other. All their API keys are checked before the first request.

When the project has one sample set you can leave `--sample-set` out. With several, name one or
set a default with [`project update`](project.md#genmaster-project-update). Without `--recipe`,
the project's default recipe runs, or the newest recipe if no default is set.

With `--dry-run` the command saves a preview, and [`run apply`](run.md#genmaster-run-apply) runs
it. With `--yes` it sends the rows straight away. With neither, it shows the preview and asks.

Some things work differently from a production run:

- A sample run cannot be resumed, exported or labelled. [`run status`](run.md#genmaster-run-status)
  and [`run inspect`](run.md#genmaster-run-inspect) read it by its full name, and [`run
  stop`](run.md#genmaster-run-stop) stops it while it is sending.
- A column that [chooses the recipe for each row](../how-to/per-row.md) is ignored.
- It cannot use [Gemini batch](../how-to/batch.md).

See also: [Compare recipes](../how-to/compare.md), [`sample compare`](#genmaster-sample-compare).

## `genmaster sample compare`

Builds a comparison workbook from sample runs that already exist.

<!-- cli: genmaster sample compare -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | A new folder under `compare/`, with the workbook and a list of its runs. | Yes. |

```text
genmaster sample compare <project> [OPTIONS]
```

```bash
genmaster sample compare <project> --run <sample-run-1> \
  --run <sample-run-2>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project containing the sample runs. |

| Option | What it does |
| --- | --- |
| `--run <name>` | Repeatable sample-run name; provide the runs to compare. **Required.** |

<!-- /cli -->

**Result.** `comparison.xlsx`, in a new folder under `projects/<project>/compare/`. Earlier
workbooks are kept.

| Sheet | Contents |
|---|---|
| `Comparison` | Every column of your data as `source:<column>`, then each recipe's response as `<recipe>:<column>`. |
| One sheet for each run | The same columns for one recipe. The sheet has the recipe's name, cut to 31 characters, with `-` for a character that Excel refuses in a sheet name. When two would be the same, the later one ends in a number, still within 31. |

Name at least two runs, in full. They must come from the same project and the same sample set.

The response columns are the top-level properties of the recipe's schema, or `response_text` when
the recipe has none. A row without a chosen response shows `[FAILED_REQUEST]`,
`[FAILED_VALIDATION]`, `[PENDING]` or `[SKIPPED]`.

See also: [Compare recipes](../how-to/compare.md), [Statuses and
retries](../reference/statuses.md).
