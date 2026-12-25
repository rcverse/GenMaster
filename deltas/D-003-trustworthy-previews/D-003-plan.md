# D-003 — tasks

## Tasks

- [x] T1 `run start`, `run one-shot` and `sample run` previews describe the rows of this send — serves A1, A2, A6 · respects Decisions 1, 2, 3, 5 · boundary: planning and preview in `app`, `cli/views.py`, their tests · check: `tests/e2e/test_preview_scope.py`, comparing each preview with the stand-in's recorded requests — red on whole-table counts, files or recipes
- [x] T2 A resume preview, and a preview replayed after it was applied, describe the rows they cover — serves A2, A3, A4 · respects Decision 1 · boundary: as T1 · check: same file — red on a recipe or a file type no selected row uses
- [ ] T3 A batch is judged by the recipe its rows use, in preview and at execution — serves A5 · boundary: batch checks in `app/runs.py`, tests · check: same file, batch cases — red on a refusal naming an unused recipe
- [x] T4 `run inspect --answers` leaves out and counts rows never sent; an ended batch's rows count as sent and possibly billed — serves A7, A10 · respects Decisions 4, 5 · boundary: answers, resume planning, `cli/views.py`, tests · check: `tests/e2e/test_reading_scope.py`, marked rows — red on a marker printed or a wrong count
- [x] T5 `run inspect --source-column` and `--show-row` keep other columns' text out — serves A8, A9 · boundary: job inspection, answers, shown request, `run inspect`, tests · check: same file, marked columns — red on a marker anywhere in the output
  - review: a data-protection auditor who also pays the bill — can an approval send something its preview did not say, or a reading command print a row or column its options left out?
- [ ] T6 `--display-name` takes a column whose name holds `=`; a refused partial export names the project, run and workspace — serves A12 · boundary: export options and errors, tests · check: tests through the CLI — red on a rename that changes nothing, and on `PROJECT RUN`
- [ ] T7 `run stop` stops a sample run that is sending — serves A12 · boundary: `stop_run`, tests · check: a real child process against the stand-in — red on the refusal
- [ ] T8 A skill install that cannot write names `genmaster skill --print`; a folder named `GenMaster` is not taken for a workspace — serves A12 · boundary: skill install errors, workspace discovery, tests · check: tests through the CLI — red on no next step, and on the wrong folder
- [ ] T9 The skill maps each permission to its commands and covers an excluded row — serves A11 · boundary: the packaged skill, tests that read it · check: a test that runs the commands named for each permission against marked data, and the skill tests — red on a marker
- [ ] T10 The docs, recorded previews, README and home page match — serves A13 · boundary: `docs/` outside `docs/dev/`, `README.md`, `site/`, generated lists · check: the tests that read them, the website build, and recorded blocks compared with a fresh recording
