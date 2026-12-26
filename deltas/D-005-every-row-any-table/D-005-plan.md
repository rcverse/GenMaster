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
- [ ] T5 The run list, the run inspection and the home page say what the brief promises — serves 16 · boundary: views,
  the home page · check: `pytest tests/cli/test_views.py tests/cli/test_human_presentation.py` and a search of the page —
  red on "None found" for a project that has sample runs
- [ ] T6 Commands that GenMaster suggests hold the real names and the `--workspace` that was given, and work when
  pasted — serves 15 · boundary: remedies and next steps in `app`, `runs`, `cli` · check: `pytest
  tests/e2e/test_suggested_commands.py`, which runs each one — red on a capital-letter placeholder, or a command that
  looks in another workspace
- [ ] T7 A run gets the name its preview showed, with a number added when the name is taken — serves 14 · boundary: plans
  and run creation · check: `pytest tests/e2e/test_previewed_names.py` — red on two previews made in the same second
  whose applied records name the same run
  - review: an auditor of paid requests — can applying a preview send twice, or lose the record that it was sent, because
    of how its run is named?
- [ ] T8 The pages, the skill, the recorded output and the home page show the product as it is — serves 17 · boundary:
  `docs/`, `README.md`, `PRODUCT.md`, the skill, `site/` · check: `pytest tests/docs tests/test_skill_content.py`, the
  website build, and the recordings made again from GenMaster — the pages read against what each command prints
