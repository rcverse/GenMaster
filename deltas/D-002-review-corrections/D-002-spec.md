# D-002 — review corrections
D-002-review-corrections · depth: normal · 2026-12-25 · source: the ask, and two outside reviews of 0.3.0's text and home page

"Read in full, and independently validate, and see what shall we update." Two reviews listed what is
wrong in the docs, the agent's skill and the home page. Each point was checked against the program, so
the ones that hold can be corrected in one go and the rest answered once.

*What each review point came to: `D-002-findings.md`. The reviews themselves are not kept here: they
hold home-folder paths, and the findings file restates every point.*

## The brief

**What you will get**
- The docs say what GenMaster does, in every place a review showed otherwise: what a failed batch
  returns, when an interrupted batch can be resumed, what happens when your data changes after sampling,
  what a one-shot preview counts, which pending rows may be billed, and recipe names that exist.
- The agent's skill gives correct advice in five places: cells that look like formulas, updating a
  saved skill, how long Google keeps uploaded files, where `{column}` works, and what to conclude when
  the output of a send is lost. It also stops promising a state and a next action for sample runs.
- GenMaster stops saying `resolve` when no failed row is waiting for you. With rows still unsent it says
  `resume`. When every row was skipped it names no next step.
- `--extra-body` help speaks of updating only in `recipe update`. Exporting a sample run tells you where
  its responses are.
- On the home page, "Hard-core? Skip the agent. Setup still asks nicely about your data, prompt and
  model." becomes "Prefer to type it yourself? Setup asks you about your data, prompt and model." The
  demo shows the ID in `run apply`, and its card titles no longer count as page headings for screen
  readers. The footnote says that the papers, responses and model name are made up. The card about
  preparing your spreadsheet promises no more than the agent's skill does: it says what GenMaster needs
  and offers to help.
- Every point in the two reviews has a recorded result: fixed, moved, not true, or left with the reason.
- Four faults found on the way are repaired. A response that was saved just before a crash can be used, and
  is not paid for twice. A batch that Google refuses leaves no upload behind. Long recipe names always give
  a workbook that Excel can open. Guided setup works for a folder of files, with no text column.

**What it will not do**
- It does not touch what a preview counts, what `run inspect` returns, or the text of the Send card.
  Those are D-003: `docs/dev/specs/preview-and-reading-scope.md`. One exception: a response recovered after
  a crash shows in `run inspect` as the usable response it is.
- The home page keeps its order, its look, the wait for Send, the emoji and its light-only colours. The
  sentence about seeing what will be sent before you pay waits for D-003, when the preview is always
  right.
- No new command, option, setting or saved field. `next_action` in `--output jsonl` keeps its name; only
  the value changes, in the two cases above.
- It does not release anything. Merging can publish the website at once, while the program and the skill
  reach users with the next release.

**How you will be shown that it works**
- The program changes: the same runs before and after, on a local stand-in. An unsent row beside an
  accepted failure, a run with every row skipped, a run with a real failure (still `resolve`), and a
  sample export.
- The four faults: each shown failing, then working, on the stand-in.
- The docs and skill: each corrected statement next to what the program printed when it was tried.
- The home page: every changed place before and after, at desktop and phone width, looking the same
  apart from the words.
- The findings list, with no point left without a result.

**Your calls**
1. Is the new home page line right: "Prefer to type it yourself? Setup asks you about your data, prompt
   and model."? — I recommend it, because both routes are meant to be equal. Keeping the joke costs
   nothing but that. **Ruled:** yes, this line.
2. Update urllib3 to 2.8.1 and Pygments to 2.21.1 in the lock file, as a task of its own? — I recommend
   yes: both releases fix security or hanging problems. Users are not pinned to the old versions, so this
   protects this repository and its checks. Saying no leaves them for the next release. **Ruled:** yes, those two
   packages.

## The working contract

### Acceptance
1. Every line marked **fix** in `D-002-findings.md` is done, and each changed statement matches what the
   program does when run on a local stand-in.
2. `next_action` for a production run: `resume` when rows are pending and every failed row has a
   chosen response; null when every row is skipped; `resolve` when a failed row has no chosen response;
   `export` when every required row has a usable response. A run whose batch still holds the rows keeps
   its batch values; once the batch has let them go, these rules apply. The printed next step follows the
   value, and the human screens show `–` for null.
3. `docs/reference/statuses.md`, `docs/reference/output.md` and the skill describe those values.
4. `--extra-body` and `--extra-body-file` help mentions replacing and clearing only under
   `recipe update`. The generated reference pages match.
5. `run export` on a sample run names `run inspect --answers` and the comparison workbook. The first
   sentence of the message keeps its words.
6. The skill tells an agent to update a saved copy with the `check_command` that `genmaster workspace`
   reports, so an install for one agent stays an install for one agent.
7. The skill and `docs/data-and-cost.md` agree on what happens to files uploaded to Gemini: deleted after
   the request, or for a batch when it is refused or when `run batch-collect` finds that it has ended, and
   by Google after 48 hours otherwise, with Google named as the source.
8. The home page has one `h1` and no heading inside a simulated conversation. `run apply` in the demo
   carries the recorded plan ID and `--yes`. The footnote names the papers, responses and model name as
   made up. The card on preparing data claims what `references/intake.md` has the agent do: check the data,
   say what is missing, offer help.
9. `D-002-findings.md` has a final result on every line.
10. The lock file changes exactly two packages: urllib3 to 2.8.1 and Pygments to 2.21.1.
11. A process killed after `response_received` and before `finished` leaves a response that GenMaster
    finishes from the saved evidence, with the run's frozen recipe and schema and the ordinary checks: the
    row becomes `completed`, `failed_validation` with its reason, or `failed_request` when the response holds
    no text. A response that cannot be read fails its own row alone. A later skip, choice or attempt keeps
    deciding the row. No request is made, and an unfinished
    resume does not select a row that completed. An attempt with no saved response stays as it is: failed,
    with uncertain delivery. A Gemini batch keeps its own collection route.
12. When a batch submission ends as `submission_failed`, its uploads are deleted then, and `run
    batch-collect` does not ask again. A deletion that fails is recorded and does not change the exit status.
13. Every sheet name in a comparison workbook is unique, ignoring case, at most 31 characters, and free of
    what Excel refuses: `\ / ? * : [ ]`, an apostrophe at either end, and the name History.
14. Guided setup, and guided editing of a recipe's columns, accept no text column when a file column is
    chosen, and refuse a recipe that would send neither.

### Decisions
1. When every row is skipped the next action is null, not `export`: an export would hold no rows.
2. The program is corrected rather than its odd value documented, because agents act on `next_action`.
3. Lost output stays at `run apply --id ID` without `--yes` in the skill, and `--dry-run` in
   `docs/how-to/agent.md`. Both are right: an agent runs headless, where the first cannot send; a person at
   a terminal would be asked to send.
4. `docs/for-agents.md` keeps its short account of the two consents. It protects a user whose agent has
   not read the skill yet.
5. `AGENTS.md` keeps "One CSV source kind": a folder is turned into a CSV with `id` and `attachment`.

### Touched seams
- Next-action choice: `recommend_next_run_action` in `app/runs.py`; its next step in `cli/views.py`.
- Shared recipe options in `cli/commands/_recipe_options.py`, used by `recipe create`, `recipe update` and
  `run one-shot`; then `scripts/cli_reference.py`.
- The run-type error in `errors.py`.
- Docs: README, `llms.txt`, `docs/` pages named in the findings, `docs/reference/glossary.md`.
- Skill: `SKILL.md`, `references/handback.md`, `references/request-design.md`, and in
  `references/send.md` only the sentence on uploaded files.
- Home page: `site/page.html`, `site/build.py`, `site/style.css`.
- Truth files: `PRODUCT.md` (inputs), `DESIGN.md` (navigation),
  `docs/dev/maintenance-concerns.md` (uploaded-file retention).
- `uv.lock`.
- The folded repairs: `runs/execute.py` (`finalize_attempt`) and `runs/state.py`
  (`recover_incomplete_attempts`); the two `submission_failed` exits in `runs/batch.py`; the sheet titles in
  `runs/compare.py`; `choose_csv_fields` in `cli/interaction.py` and its two callers in
  `cli/guided/recipe.py`.

### Deferrals
- The home page's opening (the wait for Send, the order of the first sections, an earlier link to the
  tutorial) — when a few people who do not know GenMaster have tried the page. Goes to
  `docs/dev/specs/website-follow-ups.md` at close.
- A trial of the changed skill with a live agent — already in `release-follow-ups.md`; it uses quota.
- Preview facts, reading scope, the Send card's text, the step pages' tables — D-003.
Ledger: `website-follow-ups.md` (the `screening` label) postponed; C4 and A7 in
`deferred-work.md` postponed, A7 being the skipped rows an export does not show; none other due.
