# Project commands

## genmaster project create

<!-- cli: genmaster project create -->

```text
genmaster project create NAME [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `NAME` | Project name to create. |

| Option | Value | What it does |
| --- | --- | --- |
| `--data` | `PATH` | Existing CSV file or directory source; choose exactly one source mode. |
| `--column` | `COLUMN` | Repeatable named source column. GenMaster adds id first and attachment last, so --column id or --column attachment is refused; choose exactly one source mode. |
| `--empty-source` |  | Create an empty source with only the generated id and attachment columns; choose one source mode. |
| `--recursive` |  | Include nested files; valid only when --data names a directory. |

<!-- /cli -->

## genmaster project list

<!-- cli: genmaster project list -->

```text
genmaster project list
```

<!-- /cli -->

## genmaster project show

<!-- cli: genmaster project show -->

```text
genmaster project show PROJECT
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project name to inspect. |

<!-- /cli -->

## genmaster project update

<!-- cli: genmaster project update -->

```text
genmaster project update PROJECT [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project name to update. |

| Option | Value | What it does |
| --- | --- | --- |
| `--default-recipe` | `RECIPE` | Recipe used when a run omits --recipe. |
| `--default-sample-set` | `SAMPLE_SET` | Sample set used when sample run omits --sample-set. |
| `--recipe-field` | `COLUMN` | Source column whose nonblank value selects a row's recipe. |
| `--source-column` | `COLUMN` | Repeatable export source column; replaces the saved source-column list. |
| `--generated-column` | `COLUMN` | Repeatable export generated column; replaces the saved generated-column list. |
| `--column-order` | `COLUMN` | Repeatable export column order; replaces the saved order. |
| `--display-name` | `COLUMN=NAME` | Repeatable export header rename in COLUMN=NAME form. |
| `--console-level` | `LEVEL` | Level of log lines printed to stderr: DEBUG, INFO, WARNING, or ERROR. A human run's progress display leaves them to the run log. |
| `--file-level` | `LEVEL` | Run-file log level: DEBUG, INFO, WARNING, or ERROR. |
| `--file-path` | `PATH` | Relative run log path inside the run workspace. |

<!-- /cli -->

## genmaster project reset

<!-- cli: genmaster project reset -->

```text
genmaster project reset PROJECT [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project whose run and comparison artifacts to delete. |

| Option | What it does |
| --- | --- |
| `--force` | Grant destructive permission; required with --no-input. |

<!-- /cli -->

## genmaster project remove

<!-- cli: genmaster project remove -->

```text
genmaster project remove PROJECT [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project and all its artifacts to remove. |

| Option | What it does |
| --- | --- |
| `--force` | Grant destructive permission; required with --no-input. |

<!-- /cli -->

## genmaster project configure

<!-- cli: genmaster project configure -->

```text
genmaster project configure PROJECT [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project to configure. |

| Option | Value | What it does |
| --- | --- | --- |
| `--section` | `SECTION` | Open defaults, export, logging, or api-key directly. |

<!-- /cli -->
