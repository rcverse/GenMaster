# D-005 — plan

## Tasks

- [x] T1 The exported file has every row of the run, with `genmaster_status` last, a count by status, and
  `--answered-only` for the file without them — serves 1, 2, 3, 4, 5, 6 · respects Decision 2 · boundary: export in
  `runs`, `app` and the CLI, its pages and the skill's hand-back · check: `pytest tests/runs/test_export.py
  tests/e2e/test_export_every_row.py` — red on a file that drops the skipped row, or that puts a row out of order
- [x] T2 A CSV separated by semicolons or tabs is read by its separator, kept as a comma CSV, and the screen and JSON
  say what was found — serves 10, 11 · respects Decision 1 · boundary: source reading, project creation, one-shot,
  setup, their pages · check: `pytest tests/test_table_input.py tests/e2e/test_bring_in_tables.py` — red on a semicolon
  file kept as one column, or a comma file whose bytes change
- [x] T3 `.xlsx` is accepted wherever `--data` takes a CSV and in setup, one sheet at a time — serves 7, 8, 9, 12 ·
  respects Decisions 1, 3 · boundary: as T2 · check: the same two files — red on `007` sent as `7`, a date sent as a
  number, or a hidden row dropped without a word
- [x] T4 A dated or three-digit version of the model that was asked for is no mismatch — serves 13 · boundary: provider
  report comparison and its pages · check: `pytest tests/runs/test_provider_reports.py` — red on `claude-opus-5` against
  `claude-opus-5-6` called the same
- [x] T5 The run list, the run inspection and the home page say what the brief promises — serves 16 · boundary: views,
  the home page · check: `pytest tests/cli/test_views.py tests/cli/test_human_presentation.py` and a search of the page —
  red on "None found" for a project that has sample runs
- [x] T6 Commands that GenMaster suggests hold the real names and the `--workspace` that was given, and work when
  pasted — serves 15 · boundary: remedies and next steps in `app`, `runs`, `cli` · check: `pytest
  tests/e2e/test_suggested_commands.py`, which runs each one — red on a capital-letter placeholder, or a command that
  looks in another workspace
- [x] T7 A run gets the name its preview showed, with a number added when the name is taken — serves 14 · boundary: plans
  and run creation · check: `pytest tests/e2e/test_previewed_names.py` — red on two previews made in the same second
  whose applied records name the same run
  - review: an auditor of paid requests — can applying a preview send twice, or lose the record that it was sent, because
    of how its run is named?
- [x] T8 The pages, the skill, the recorded output and the home page show the product as it is — serves 17 · boundary:
  `docs/`, `README.md`, `PRODUCT.md`, the skill, `site/` · check: `pytest tests/docs tests/test_skill_content.py`, the
  website build, and the recordings made again from GenMaster — the pages read against what each command prints
- [x] T9 An applied one-shot sends exactly the rows its preview read, under a project it reserved first, and a record of
  an application is believed only when the run is its own (review 11 to 15) — serves 14 and the brief's "previews made by
  0.5.0 keep working" · boundary: one-shot planning and creation, sample recovery, plan evidence · check: `pytest
  tests/e2e/test_previewed_names.py tests/e2e/test_approved_rows.py` — red on a row that was not in the preview reaching
  the stand-in, or a replay that shows another preview's run
  - review T7-2: an auditor of paid requests — do the repairs hold, and did they open another way to send something
    other than what was approved?
- [x] T13 The frozen run itself is compared with what was approved, and a failed one-shot deletes only what it made (from
  the late review, which ran out of quota before it could reply) — serves 14 · boundary: one-shot creation · check:
  `pytest tests/e2e/test_approved_rows.py` — red on an edit that is undone before the check
- [x] T14 The smaller faults that the late reviewer's unfinished script shows: names with spaces or other letter cases, an
  unseen mark in a heading, `1` against `true`, one more open quotation mark, a resume replayed on another run — serves
  11, 14 · boundary: names, `table_input.py`, plan evidence · check: `pytest tests/e2e/test_approved_rows.py
  tests/test_table_input.py` — red on a valid apply that is refused, or a preview used up without a send
- [x] T15 A run is made from a private copy that is checked against the approval, and a one-shot's project appears only when
  it is complete (late review 1 to 4, 6 to 10) — serves 8, 10, 11, 13, 14 · boundary: run creation, one-shot creation,
  names, plan evidence, `table_input.py` · check: `pytest tests/e2e/test_approved_rows.py tests/test_table_input.py` —
  red on an edit that is undone during the copy
  - review T7-3: an auditor of paid requests — can a run now send something other than what was approved, send it twice, or
    lose the record of it?
- [x] T16 What a run is made from is read once, compared with the approval, and kept where git ignores it (third review 1, 2,
  3, 7, 10) — serves 14 and the brief's "what is sent stays as it is" · boundary: one-shot planning and creation, run
  creation, `read_comma_table` · check: `pytest tests/e2e/test_approved_rows.py` — red on a file that is another one for a
  single read, a prompt named `recipe.yaml`, a linked recipe that is edited or refused, and a hard exit that leaves rows
  where git sees them
- [x] T17 A send, a record and a cleanup keep to the run they belong to (third review 4, 5, 6, 9) — serves 14 · boundary: the
  run lock in `runs/execute.py` and `runs/batch.py`, plan evidence, resume, project creation · check: `pytest
  tests/e2e/test_approved_rows.py` — red on a replaced run that gets the first command's rows, or a failed `project
  create` that deletes a paid run
- [ ] T18 Two different Excel texts stay two (third review 8) — serves 8 · boundary: `table_input.py` · check: `pytest
  tests/test_table_input.py` — red on `a_x005F_b` read as `a_b`
- [x] T10 A table is refused, or read as its program meant it: quotes, times, formulas, escapes, hidden sheets (review 16
  to 21) — serves 8, 9, 10 · boundary: `table_input.py` and its page · check: `pytest tests/test_table_input.py` — red on
  a row swallowed by an open quotation mark
- [x] T11 The status, the counts and the suggested command of an export are right in the cases the review found (review 1
  to 5) — serves 2, 3, 4, 5, 6, 15, 17 · boundary: export, its result, its page and the skill's hand-back · check: `pytest
  tests/e2e/test_export_every_row.py` — red on an accepted answer called `completed`
- [x] T12 Model names, suggested retries, the batch refusal, the pages and the demonstrations (review 6 to 10) — serves
  13, 15, 17 · boundary: provider report comparison, inspection steps, provider option refusals, pages · check: `pytest
  tests/runs/test_provider_reports.py tests/e2e/test_suggested_commands.py`, each command run through a shell — red on a
  retry that selects no row
