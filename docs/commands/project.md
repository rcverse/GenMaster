# Project commands

A project holds one copy of your data together with its recipes, key and runs. It is a folder
under `projects/` in your workspace. To get data into one, see [Prepare data and
files](../how-to/data.md).

None of these commands sends anything to a provider. `reset` and `remove` delete answers you may
have paid for.

## `genmaster project create`

<!-- cli: genmaster project create -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | A project folder and, if missing, the workspace `.gitignore`. | Yes. |

```text
genmaster project create NAME [OPTIONS]
```

```bash
genmaster project create review --data abstracts.csv
```

| Argument | What it is |
| --- | --- |
| `NAME` | Project name to create. |

| Option | What it does |
| --- | --- |
| `--data PATH` | Existing CSV file or directory source; choose exactly one source mode. |
| `--column COLUMN` | Repeatable named source column. GenMaster adds id first and attachment last, so `--column` id or `--column` attachment is refused; choose exactly one source mode. |
| `--empty-source` | Create an empty source with only the generated id and attachment columns; choose one source mode. |
| `--recursive` | Include nested files; valid only when `--data` names a directory. |

<!-- /cli -->

Give exactly one of `--data`, `--column` and `--empty-source`. The command asks no questions and
makes no recipe. A name is one folder name, without `/` or `\`, and a project of that name must
not exist already.

It writes `project.yaml` and `inputs/source.csv` to `projects/NAME/`. The first project in a
workspace also gets a `.gitignore` there, which keeps keys, data, answers and saved previews out
of version control. An existing `.gitignore` is left alone.

## `genmaster project list`

<!-- cli: genmaster project list -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Nothing. | Yes. |

```text
genmaster project list
```

```bash
genmaster project list
```

<!-- /cli -->

Prints each project's name, default recipe and folder. A project whose `project.yaml` cannot be read
is listed with its problem.

## `genmaster project show`

<!-- cli: genmaster project show -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Nothing. | Yes. |

```text
genmaster project show PROJECT
```

```bash
genmaster project show review
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project name to inspect. |

<!-- /cli -->

Prints the folder, default recipe, recipe column, recipes and sample sets. With
`--output jsonl` it also gives the saved export and logging settings and up to five recent
production runs and five recent sample runs.

## `genmaster project update`

<!-- cli: genmaster project update -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | The project's `project.yaml`. | Yes. |

```text
genmaster project update PROJECT [OPTIONS]
```

```bash
genmaster project update review --default-recipe v2
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project name to update. |

| Defaults | What it does |
| --- | --- |
| `--default-recipe RECIPE` | Recipe used when a run omits `--recipe`. |
| `--default-sample-set SAMPLE_SET` | Sample set used when sample run omits `--sample-set`. |
| `--recipe-field COLUMN` | Source column whose nonblank value selects a row's recipe. |

| Export | What it does |
| --- | --- |
| `--source-column COLUMN` | Repeatable export source column; replaces the saved source-column list. |
| `--generated-column COLUMN` | Repeatable export generated column; replaces the saved generated-column list. |
| `--column-order COLUMN` | Repeatable export column order; replaces the saved order. |
| `--display-name COLUMN=NAME` | Repeatable export header rename in COLUMN=NAME form. |

| Logs | What it does |
| --- | --- |
| `--console-level LEVEL` | Level of log lines printed to stderr: DEBUG, INFO, WARNING, or ERROR. A human run's progress display leaves them to the run log. |
| `--file-level LEVEL` | Run-file log level: DEBUG, INFO, WARNING, or ERROR. |
| `--file-path PATH` | Relative run log path inside the run workspace. |

<!-- /cli -->

Options you leave out stay as they are. A repeatable option replaces its whole saved list, and
`--display-name` replaces every saved rename, so give them all each time. `update` cannot clear
a setting. Use `project configure` for that.

A default recipe or sample set must exist. `--recipe-field` must name a column of your data and
needs a default recipe, which you may set in the same command. See [Vary the recipe by
row](../how-to/per-row.md). The export options do not check column names. [Export and join
answers](../how-to/export.md) explains their effect. The logging settings are listed in [Project
and recipe settings](../reference/settings.md).

## `genmaster project reset`

<!-- cli: genmaster project reset -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Deletes the `runs/` and `compare/` folders, with every answer in them. | Yes. |

```text
genmaster project reset PROJECT [OPTIONS]
```

```bash
genmaster project reset review
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project whose run and comparison artifacts to delete. |

| Option | What it does |
| --- | --- |
| `--force` | Grant destructive permission; required with `--no-input`. |

<!-- /cli -->

Deletes the project's `runs/` and `compare/` folders, with every answer and export in them. It
keeps the data, sample sets, recipes, settings and key. In a terminal it asks first. Elsewhere it
needs `--force`.

## `genmaster project remove`

<!-- cli: genmaster project remove -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Deletes the project folder, with its data, recipes, key and answers. | Yes. |

```text
genmaster project remove PROJECT [OPTIONS]
```

```bash
genmaster project remove review
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project and all its artifacts to remove. |

| Option | What it does |
| --- | --- |
| `--force` | Grant destructive permission; required with `--no-input`. |

<!-- /cli -->

Deletes the whole project folder, including the key, data copy, recipes and runs. In a terminal
it asks first. Elsewhere it needs `--force`. Saved previews in the workspace's `plans/` folder
remain.

Neither `reset` nor `remove` deletes anything while a run is still sending or the provider may still
hold a Gemini batch, even with `--force`. The message names the run and the command to use first:
[stop the run](../how-to/run.md) or [collect the batch](../how-to/batch.md).

> [!WARNING]
> Both delete every answer and the record of what you were billed for. Copy any export you want to
> keep.

## `genmaster project configure`

<!-- cli: genmaster project configure -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | The project's `project.yaml`, or its `.env` for the API key. | No. It asks questions at a terminal. |

```text
genmaster project configure PROJECT [OPTIONS]
```

```bash
genmaster project configure review
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project to configure. |

| Option | What it does |
| --- | --- |
| `--section SECTION` | Open defaults, export, logging, or api-key directly. |

<!-- /cli -->

Changes one group of settings by asking questions, so it needs a terminal. Without `--section`
it asks which one:

| Section | What you set |
|---|---|
| `defaults` | Default recipe, default sample set and recipe column. |
| `export` | Which columns an export holds, their order and their names. |
| `logging` | Log levels and the run log's file name. |
| `api-key` | Store or remove the key in the project's `.env`. |

In the list of fields to change, tick each one you want with the space bar. The `api-key` section needs a recipe first, because the recipe names the
variable. See [Connect a provider](../how-to/provider.md).
