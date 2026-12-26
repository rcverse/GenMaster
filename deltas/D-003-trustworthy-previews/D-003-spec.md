# D-003 — trustworthy previews
D-003-trustworthy-previews · depth: normal · 2026-12-26 · source: `docs/dev/specs/preview-and-reading-scope.md`

A person who approves a preview should know exactly which rows, columns and files will go, and their agent
should read only what they agreed to show it. Today a preview often describes the whole table, and one
reading command returns rows that were never sent, with every column.

## The brief

**What you will get**
- A preview's recipe counts, recipes, files and request fields describe only the rows about to be sent, for
  `run start`, `run one-shot`, `sample run` and `run resume`, on screen and in JSONL.
- A Gemini batch is judged by the recipe its rows use, so a default recipe that no row uses cannot block it.
- `run inspect --answers` leaves out rows that were never sent, and says how many there are.
- `run inspect` gets one new option, `--source-column COLUMN`, repeatable, named as in `run export`. It
  chooses which of your columns the command shows.
- `--show-row` names the columns that stay behind and no longer prints what is in them.
- Rows of a Gemini batch that failed, expired or was cancelled are no longer called "not sent". The screens
  and a resume preview say that Google received them and may have charged for them.
- The skill tells an agent which command fits each kind of permission, and to ask only for the rows and
  columns you agreed to. A row you exclude before the first run is left out of a prepared copy of the table,
  and named at hand-back.
- Five small faults are gone: `--display-name` on a column whose name holds `=`; `run stop` on a sample run
  that is sending; the refused partial export that prints `PROJECT RUN` and drops `--workspace`; a skill
  install into a read-only home that names no next step; a folder named `GenMaster` taken for a `genmaster`
  workspace on a Mac.
- The docs and the skill describe all of this. The release notes will say that some preview values are
  corrected and that `run inspect --answers` returns fewer rows.

**What it will not do**
- It sends nothing different. Which rows go, in what order, with what content, stays as it is.
- The checks that protect the whole run stay: a missing column, a bad schema or a missing key in any recipe
  the table reaches is still refused before anything is paid for. So do approvals, saved previews, frozen
  runs and the rule that a batch is never sent twice.
- No other new option or command, no permission by column inside a response, no Send card written by the CLI,
  no status column in exports, no change to guided setup, no dependency updates, no release.
- A response or an error message can still quote your data. The new option chooses columns, and does not
  search the text a model wrote.

**How you will be shown that it works**
- Cases 1 to 10 of the seed, each shown failing before and working after, with made-up rows and a local
  stand-in.
- For each kind of preview, a comparison of what it said with the requests the stand-in recorded.
- Marked text in rows and columns nobody agreed to show, and a check that the commands the skill names for
  each permission never print it.
- The five small faults, before and after.
- Two outside reviews by Codex: one of the previews and the reading commands before the skill and the docs
  build on them, one of everything at the end.

**Your calls**
1. Do recipe counts cover only the rows about to be sent? — I recommended yes. **Ruled:** yes.
2. Are the JSON output's existing fields corrected, with a line in the release notes? — I recommended yes.
   **Ruled:** yes.
3. How does an agent read less? — I recommended skill text only. **Ruled:** no, fix it in the CLI: leave out
   and count the rows never sent, add an option for the columns, name it to match the existing ones, and have
   the skill ask only for agreed rows and columns. The release notes say that fewer rows come back.
4. Is an excluded row left out of a prepared copy of the table and named at hand-back? — I recommended yes.
   **Ruled:** yes.
5. Does a row that failed before it was sent count as "never sent"? — I recommend yes, taking your words as
   they are; the count says so, and plain `run inspect` still names each failure. The other answer shows an
   unsent row's data. Decided for the owner under the delegation.
6. Does `--show-row` stop printing the text of columns that are not sent? — I recommend yes, because approving
   a request needs only their names. The other answer leaves one command that prints columns nobody agreed to
   show. Decided for the owner under the delegation.

## The working contract

### Acceptance
1. For `run start` with a limit, a recipe column, or both: `recipe_breakdown`, `recipes`, `generations`,
   `attachment_forecasts` and the screen cover the rows of this send. When a column chooses the recipe, the breakdown's totals add up to
   `invocation_job_count`; without one there is no breakdown. `row_count` stays the whole table's.
2. `attachment_forecast` and `request_fields` cover the rows that will go: rows of this send, of that recipe,
   without those listed in `unsendable_rows`. The same holds in `run one-shot`, `sample run` and `run resume`;
   a resume preview counts files as the others do. A row whose extra settings cannot be used is unsendable.
   A batch that is already uploaded is described by its written requests, whatever local files say.
3. A resume preview shows only the recipes its selected rows use.
4. A preview replayed after it was applied describes the rows that approval covered.
5. A whole-table batch is accepted or refused by the recipe its rows use, in preview and at execution, and a
   refusal names that recipe. Two recipes, unknown names and unsupported settings are still refused.
6. Validation, preflight of keys and the freeze still cover every recipe the whole table reaches, and a
   preview says so when a recipe outside this send has no key, because applying it would be refused.
7. `run inspect --answers` returns the rows GenMaster began to send, and `unsent_rows` counts the rest.
   Began to send: a dispatch was recorded, a batch that may have reached Google held the row, or it has a
   chosen response. `row_count`, `answered_rows` and `tallies` still describe the whole run, except that
   `tallies` is empty with `--job`, because it would repeat what other rows answered. `--job` on a never-sent
   row is refused, without printing the row.
8. `--source-column` on `run inspect` limits `source_row_data` and `sent` with `--answers`, and
   `source_row_data` and attachment names and paths with `--job` alone. An unknown name is refused with the
   run's columns. Without `--answers` or `--job` the option is refused, because nothing would use it.
9. `--show-row` gives values only for columns the request uses, on screen and in `source_row_data`;
   `columns_not_sent` keeps the names.
10. Rows of an ended batch without responses: not called unsent, and counted in `possibly_billed_count`.
    A batch that was never submitted, or was refused, stays "not sent" and 0. One row's screen says the same
    as the screen of all rows.
11. The skill maps each permission to its commands, keeps every consent rule, stays provider-neutral, and
    carries an exclusion into every later run, batches included. Errors, and file names and recipe
    values, each need a yes of their own; without it the skill names the fields an agent may print.
12. The five small faults behave as the brief says, each with a test through the real CLI path.
13. An approval sends nothing that its preview left out. A row that could not be sent stays behind and fails
    unsent, even when it could be sent by then; the others go. The approval is refused when the data or a recipe
    changed while the preview was made, while the question was on the screen, or while the run copied it, and when the saved preview does
    not say which rows stay. A file that has gone holds back only its own row.
14. Every page, table, recorded output and generated list that shows a changed preview or command matches it.

### Decisions
1. One value holds the rows one approval sends, each with its recipe and whether it can go. Every preview fact
   that depends on rows is read from it, so two facts cannot describe different rows.
2. Whole-table facts (validation, keys, freeze, intent) keep their own path; narrowing them would let a
   pilot succeed and the full run fail after money was spent.
3. A recipe stays listed when all its rows in this send will fail unsent: the rows are part of the approval,
   and `Will fail` names them.
4. A dispatch marker counts as sent even when the connection then failed, because GenMaster began to send it.
5. `sent`, `source_row_data` and the other fields keep their names and types; `unsent_rows` is added.

### Touched seams
- Run planning, sample planning, request preview, shown request, answers and job inspection in `app`; run
  evidence and batch state in `runs` (read only); `run inspect`, `run stop`, `run export`, `project update`,
  `skill install` and workspace discovery in the CLI.
- Truth files: `docs/commands/`, `docs/reference/` (output, errors, statuses, options, glossary, files),
  `docs/how-to/`, `docs/tutorial.md`, `docs/data-and-cost.md`, `README.md`, the packaged skill, the home page.

### Deferrals
- The CLI prints the Send card's facts — once this delta is in use, and only if the card is still hard to fill.
- `how-to/provider.md` and `export.md` option tables — the next change to either page.
- Guided setup and the provider question — the next look at guided setup.
- Dependency updates — the next release preparation.
- A failing proxy that shows only "Connection error" — when a user meets it.
- The terminal clips — recorded from the next release. The `screening` label — with the home page's opening.
Ledger: known-faults ruling settled; `stop_run` entry and C4 settled here; the rest postponed as above.
