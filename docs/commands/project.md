# `genmaster project`

A project holds one copy of your data together with its recipes, key and runs. It is a folder
under `projects/` in your workspace. These commands create, read, change and delete projects. For
the job in order, see [Bring your data](../how-to/data.md).

No command on this page sends anything to a provider. `reset` and `remove` delete responses you may
have paid for.

## `genmaster project create`

Creates a project with its own copy of your data.

<!-- cli: genmaster project create -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | A project folder and, if missing, the workspace `.gitignore`. | Yes. |

```text
genmaster project create <name> [OPTIONS]
```

```bash
genmaster project create <project> --data <file.csv>
```

| Argument | What it is |
| --- | --- |
| `<name>` | Project name to create. |

| Option | What it does |
| --- | --- |
| `--data <path>` | Excel (.xlsx) or CSV file, or a directory, to use as the source; choose exactly one source mode. |
| `--column <column>` | Repeatable named source column. GenMaster adds id first and attachment last, so `--column` id or `--column` attachment is refused; choose exactly one source mode. |
| `--empty-source` | Create an empty source with only the generated id and attachment columns; choose one source mode. |
| `--recursive` | Include nested files; valid only when `--data` names a directory. |
| `--sheet <name>` | Which sheet of an .xlsx file to use. Needed when several hold data; a terminal asks and a script is refused. |

<!-- /cli -->

**Result.** A folder `projects/<name>/` in the workspace, holding `project.yaml` and
`inputs/source.csv`. It says how many rows and columns it found, and by which separator or in which sheet.
The command makes no recipe, and asks a question only when an `.xlsx` file has data in several sheets.

Give exactly one of `--data`, `--column` and `--empty-source`. A name is one folder name, without
`/` or `\`, and a project of that name must not exist already.

The first project in a workspace also gets a `.gitignore` there, which keeps keys, data, responses
and saved previews out of version control. An existing `.gitignore` is left alone.

See also: [Bring your data](../how-to/data.md),
[`recipe create`](recipe.md#genmaster-recipe-create).

## `genmaster project list`

Lists the projects in the workspace.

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

**Result.** Each project's name, default recipe and folder. A project whose `project.yaml` cannot
be read is listed with its problem.

See also: [`project show`](#genmaster-project-show) for one project,
[`genmaster workspace`](workspace.md#genmaster-workspace).

## `genmaster project show`

Shows one project's settings, recipes and sample sets.

<!-- cli: genmaster project show -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Nothing. | Yes. |

```text
genmaster project show <project>
```

```bash
genmaster project show <project>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project name to inspect. |

<!-- /cli -->

**Result.** The folder, default recipe, recipe column, recipes and sample sets. With
`--output jsonl` it also gives the saved export and logging settings and up to five recent
production runs and five recent sample runs.

See also: [`run list`](run.md#genmaster-run-list) for every production run,
[Settings](../reference/settings.md).

## `genmaster project update`

Changes a project's defaults, export settings or logging settings.

<!-- cli: genmaster project update -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | The project's `project.yaml`. | Yes. |

```text
genmaster project update <project> [OPTIONS]
```

```bash
genmaster project update <project> --default-recipe <recipe>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project name to update. |

| Defaults | What it does |
| --- | --- |
| `--default-recipe <recipe>` | Recipe used when a run omits `--recipe`. |
| `--clear-default-recipe` | Clear the default recipe. A recipe column needs one, so clear that too. |
| `--default-sample-set <sample-set>` | Sample set used when sample run omits `--sample-set`. |
| `--clear-default-sample-set` | Clear the default sample set. |
| `--recipe-field <column>` | Source column whose nonblank value selects a row's recipe. |
| `--clear-recipe-field` | Clear the recipe column, so every row uses one recipe. |

| Export | What it does |
| --- | --- |
| `--source-column <column>` | Repeatable export source column; replaces the saved source-column list. |
| `--clear-source-columns` | Clear the saved source columns, so exports have them all. |
| `--generated-column <column>` | Repeatable export generated column; replaces the saved generated-column list. |
| `--clear-generated-columns` | Clear the saved generated columns, so exports have them all. |
| `--column-order <column>` | Repeatable export column order; replaces the saved order. Columns it does not name follow the ones it does. |
| `--clear-column-order` | Clear the saved column order. |
| `--display-name <column=name>` | Repeatable export header rename in COLUMN=NAME form; adds to the saved names. |
| `--clear-display-names` | Clear every saved export header rename. |

| Logs | What it does |
| --- | --- |
| `--console-level <level>` | Level of log lines printed to stderr: DEBUG, INFO, WARNING, or ERROR. A human run's progress display leaves them to the run log. |
| `--file-level <level>` | Run-file log level: DEBUG, INFO, WARNING, or ERROR. |
| `--file-path <path>` | Relative run log path inside the run workspace. |

<!-- /cli -->

**Result.** The project's `project.yaml` holds the new settings.

Options you leave out stay as they are. A repeatable option replaces its whole saved list, except
`--display-name`, which adds to the saved headings. A `--clear-...` option removes one setting, and
cannot be given with the option that sets it. The logging settings always have a value, so set
another one instead.

A default recipe or sample set must exist. `--recipe-field` must name a column of your data and
needs a default recipe, which you may set in the same command. The export options do not check
column names.

See also: [Vary the recipe by row](../how-to/per-row.md) for `--recipe-field`, [Export the
responses](../how-to/export.md) for the effect of the export options,
[Settings](../reference/settings.md) for the logging settings.

## `genmaster project reset`

Deletes a project's runs and comparisons, and every response in them.

<!-- cli: genmaster project reset -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Deletes the `runs/` and `compare/` folders, with every response in them. | Yes. |

```text
genmaster project reset <project> [OPTIONS]
```

```bash
genmaster project reset <project>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project whose run and comparison artifacts to delete. |

| Option | What it does |
| --- | --- |
| `--force` | Grant destructive permission; required with `--no-input`. |

<!-- /cli -->

**Result.** The project's `runs/` and `compare/` folders are gone, with every response and export in
them. The data, sample sets, recipes, settings and key stay.

In a terminal it asks first. Elsewhere it needs `--force`.

> [!WARNING]
> `reset` deletes every response and the record of what you were billed for. Copy any export you
> want to keep.

It deletes nothing while a run is still sending or a Gemini batch still has to be collected,
even with `--force`. A batch that you [may abandon](../how-to/batch.md#abandon-a-batch) does not
stop it. The message names the run and the command to use first:
[stop the run](../how-to/run.md#stop-safely) or [collect the batch](../how-to/batch.md).

See also: [`project remove`](#genmaster-project-remove),
[`run export`](run.md#genmaster-run-export).

## `genmaster project remove`

Deletes a whole project, with its data, recipes, key and responses.

<!-- cli: genmaster project remove -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Deletes the project folder, with its data, recipes, key and responses. | Yes. |

```text
genmaster project remove <project> [OPTIONS]
```

```bash
genmaster project remove <project>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project and all its artifacts to remove. |

| Option | What it does |
| --- | --- |
| `--force` | Grant destructive permission; required with `--no-input`. |

<!-- /cli -->

**Result.** The whole project folder is gone, including the key, data copy, recipes and runs.
Saved previews in the workspace's `plans/` folder remain.

In a terminal it asks first. Elsewhere it needs `--force`.

> [!WARNING]
> `remove` deletes every response and the record of what you were billed for. Copy any export you
> want to keep.

It deletes nothing while a run is still sending or a Gemini batch still has to be collected,
even with `--force`. A batch that you [may abandon](../how-to/batch.md#abandon-a-batch) does not
stop it. The message names the run and the command to use first:
[stop the run](../how-to/run.md#stop-safely) or [collect the batch](../how-to/batch.md).

See also: [`project reset`](#genmaster-project-reset), which keeps the data and recipes.

## `genmaster project configure`

Changes one group of project settings, or the stored API key, by asking questions.

<!-- cli: genmaster project configure -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | The project's `project.yaml`, or its `.env` for the API key. | No. It asks questions at a terminal. |

```text
genmaster project configure <project> [OPTIONS]
```

```bash
genmaster project configure <project>
```

| Argument | What it is |
| --- | --- |
| `<project>` | Project to configure. |

| Option | What it does |
| --- | --- |
| `--section <section>` | Open defaults, export, logging, or api-key directly. |

<!-- /cli -->

**Result.** The changed settings in `project.yaml`, or the key in the project's `.env`. It needs a
terminal.

Without `--section` it asks which group:

| Section | What you set |
|---|---|
| `defaults` | Default recipe, default sample set and recipe column. |
| `export` | Which columns an export holds, their order and their names. |
| `logging` | Log levels and the run log's file name. |
| `api-key` | Store or remove the key in the project's `.env`. |

In the list of settings to change, tick each one you want with the space bar. The `api-key` section
needs a recipe first, because the recipe names the variable.

See also: [Connect a model](../how-to/provider.md), [`project
update`](#genmaster-project-update).
