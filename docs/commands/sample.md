# Sample commands

## genmaster sample-set create

<!-- cli: genmaster sample-set create -->

```text
genmaster sample-set create PROJECT NAME [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project whose source rows to select. |
| `NAME` | New sample-set name. |

| Option | Value | What it does |
| --- | --- | --- |
| `--rows` | `N` | Select exactly N rows; mutually exclusive with --percent. |
| `--percent` | `PERCENT` | Select PERCENT of rows (0 < PERCENT <= 100); mutually exclusive with --rows. |
| `--seed` | `N` | Seed row selection for reproducible samples. |

<!-- /cli -->

## genmaster sample-set list

<!-- cli: genmaster sample-set list -->

```text
genmaster sample-set list PROJECT
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project whose sample sets to list. |

<!-- /cli -->

## genmaster sample-set show

<!-- cli: genmaster sample-set show -->

```text
genmaster sample-set show PROJECT NAME
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project that owns the sample set. |
| `NAME` | Sample-set name to inspect. |

<!-- /cli -->

## genmaster sample run

<!-- cli: genmaster sample run -->

```text
genmaster sample run PROJECT [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project to sample. |

| Option | Value | What it does |
| --- | --- | --- |
| `--sample-set` | `NAME` | Sample set to use; omit to use the project's default or resolved selection. |
| `--recipe` | `NAME` | Repeatable recipe to run; omit to use the project's recipe selection. |
| `--yes` |  | Grant permission to execute provider requests; required headlessly. |
| `--dry-run` |  | Save a local preview without writing run artifacts or spending. |

<!-- /cli -->

## genmaster sample compare

<!-- cli: genmaster sample compare -->

```text
genmaster sample compare PROJECT [OPTIONS]
```

| Argument | What it is |
| --- | --- |
| `PROJECT` | Project containing the sample runs. |

| Option | Value | Default | What it does |
| --- | --- | --- | --- |
| `--run` | `NAME` | required | Repeatable sample-run name; provide the runs to compare. |

<!-- /cli -->
