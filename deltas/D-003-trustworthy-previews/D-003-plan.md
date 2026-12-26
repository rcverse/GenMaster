# D-003 — tasks

## Tasks

- [x] T1 `run start`, `run one-shot` and `sample run` previews describe the rows of this send — serves A1, A2, A6 · respects Decisions 1, 2, 3, 5 · boundary: planning and preview in `app`, `cli/views.py`, their tests · check: `tests/e2e/test_preview_scope.py`, comparing each preview with the stand-in's recorded requests — red on whole-table counts, files or recipes
- [x] T2 A resume preview, and a preview replayed after it was applied, describe the rows they cover — serves A2, A3, A4 · respects Decision 1 · boundary: as T1 · check: same file — red on a recipe or a file type no selected row uses
- [x] T3 A batch is judged by the recipe its rows use, in preview and at execution — serves A5 · boundary: batch checks in `app/runs.py`, tests · check: same file, batch cases — red on a refusal naming an unused recipe
- [x] T4 `run inspect --answers` leaves out and counts rows never sent; an ended batch's rows count as sent and possibly billed — serves A7, A10 · respects Decisions 4, 5 · boundary: answers, resume planning, `cli/views.py`, tests · check: `tests/e2e/test_reading_scope.py`, marked rows — red on a marker printed or a wrong count
- [x] T5 `run inspect --source-column` and `--show-row` keep other columns' text out — serves A8, A9 · boundary: job inspection, answers, shown request, `run inspect`, tests · check: same file, marked columns — red on a marker anywhere in the output
  - review: a data-protection auditor who also pays the bill — can an approval send something its preview did not say, or a reading command print a row or column its options left out?
- [x] T11 The T5 review's findings are repaired: an approval refuses a row that became sendable and inputs that changed, a replay repeats what was approved, an uploaded batch is described by its requests, and one row's reading keeps to that row — serves A2, A4, A7, A8, A10, A13 · respects Decision 1 · boundary: plans, planning, replay, job inspection, answers, tests · check: `tests/e2e/test_preview_scope.py` and `test_reading_scope.py` — red on a request the preview left out, or a fact the replay lost
- [x] T6 `--display-name` takes a column whose name holds `=`; a refused partial export names the project, run and workspace — serves A12 · boundary: export options and errors, tests · check: tests through the CLI — red on a rename that changes nothing, and on `PROJECT RUN`
- [x] T7 `run stop` stops a sample run that is sending — serves A12 · boundary: `stop_run`, tests · check: a real child process against the stand-in — red on the refusal
- [x] T8 A skill install that cannot write names `genmaster skill --print`; a folder named `GenMaster` is not taken for a workspace — serves A12 · boundary: skill install errors, workspace discovery, tests · check: tests through the CLI — red on no next step, and on the wrong folder
- [x] T9 The skill maps each permission to its commands and covers an excluded row — serves A11 · boundary: the packaged skill, tests that read it · check: a test that runs the commands named for each permission against marked data, and the skill tests — red on a marker
- [x] T10 The docs, recorded previews, README and home page match, and say that a refused batch can already have uploaded its data — serves A14 · boundary: `docs/` outside `docs/dev/`, `README.md`, `site/`, generated lists · check: the tests that read them, the website build, and recorded blocks compared with a fresh recording
- [ ] T12 The closing review's code findings: rows the preview said would stay are held back wherever a request is built, and a batch's record in JSONL holds no request text — serves A2, A4, A7, A8, A13 · boundary: `runs/requests.py`, `runs/execute.py`, `runs/batch.py`, `runs/models.py`, `app`, `cli/views.py`, tests · check: `tests/e2e/test_preview_scope.py`, `test_reading_scope.py`, `test_skill_permissions.py`, then the whole suite — red on a request the preview left out, or a marker in a batch record
- [ ] T13 The skill keeps errors, file names and routing values out of a names-or-counts permission, and carries an exclusion into every later run — serves A11 · boundary: the packaged skill, `tests/e2e/test_skill_permissions.py` · check: that file, extended with file names, a routing value, a ten-failure stop and a batch
- [ ] T14 The docs, contract and demonstrations match T12 and T13 — serves A14 · boundary: `docs/`, this folder · check: the tests that read them, the website build, and the demonstrations run again

notes: findings below are numbered as in `reviews/delta-review-reply.md`, P1 for its part 1 and P2 for part 2.
- **T12, written and passing its three files (80 tests, ruff and pyright clean); the whole suite has not run on it.**
  `RunRequestContext.held_back` is checked in `build_provider_request`; `plans.held_back(plan)` works out the
  jobs. It replaces the up-front refusal of T11 (`refuse_newly_sendable`), so a late file now leaves its row
  behind and the others go. Covers P2-1, P2-2, P2-3 (CLI half), P2-8, P2-9, P1-2, P1-3, P1-4, P1-5, and the
  saved preview without `unsendable_rows`. The new tests were written first, but not run against the old code:
  to show red, run them with `src/` from `e088414`.
- **T13, not started:** P2-4 (`execution_stop.latest_error` on a send's last line: print only named fields),
  P2-5 (ask before file names and recipe-column values are seen), P2-6 (errors need their own yes, in every
  recovery route), P2-7 (`run skip` belongs to one run: a replacement run or a batch needs a prepared copy).
- **T14, not started:** correct A13 in the spec to "stays behind" and log it as `settled`, replacing the line
  that says the preview is refused; A1's breakdown only when a column chooses the recipe (P1-6);
  `how-to/run.md` on `--scope pending`, and `unsent_rows` in `output.md` and `commands/run.md` (P1-7);
  `how-to/try.md`, `errors.md` and `send.md` still describe the refusal; `output.md` on `request_text` being
  null in `manifest` and on the `Approved` line; demonstrations: case 6 with `unsent_rows`, an excluded row,
  case 11 as it is after T12 (P1-8).
- Then: the whole suite, the website build, push, GitHub's checks, and one late review of T12 and T13
  (`review T12-2`) before acceptance. After acceptance: retire the seed spec, clear "Due now that D-002 has
  merged", `stop_run` and the partial-export half of C4 from `deferred-work.md`, D39 from
  `operator-experience-backlog.md`, and the workspace-name entry from `release-follow-ups.md`; put the owner's
  "let wait" fault rulings there.
- Tests that press Ctrl-C fail when the suite is started with a shell `&`; use separate parallel tool calls.
