# Every export has every row of the run, and a status column

An exported file holds each row of its run in the order of the data, and says in a last column,
`genmaster_status`, what became of it. The column is there also when every row has a response, so that the
columns of a file do not depend on how its run went. Files that held only answered rows let a row disappear
without a word; the price is that scripts written for them meet more rows and one more column.

## Consequences

- `--answered-only` writes answered rows without the status column, and `--column-order` on the command sets the
  exact columns.
- The status words are the job statuses, with `accepted` for a response that a person took after it failed its
  check.
