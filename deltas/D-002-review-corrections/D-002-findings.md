# D-002 — what each review point came to

Two outside reviews, a docs audit (F1 to F37, then clarity and readability notes) and a home page review
(H1 to H10), were read in full on 2026-12-25 and checked against `cf1c649`. **Ran** means the program or
page was run, with a local stand-in and dummy keys. **Read** means the owning code or page was read.
Line numbers are from `cf1c649`.

Results: **fixed** (in D-002; the text says what the correction is) · **D-003** (moved) · **not true** ·
**left** (true or arguable, with the reason it stays).

## Docs and program

| Point | Checked | Result |
|---|---|---|
| F1 `how-to/batch.md:46`: "Exit status is 0 even when the submission failed" | Ran (`tests/e2e/test_batch_outcomes.py`) | **fixed.** It exits 1 when the batch is refused or may not have arrived, and still prints the result. Line 86 is right. |
| F2 `how-to/batch.md:128`: every waiting state refuses a resume | Read `plan_resume_run_jobs` | **fixed.** A `preparing` or `prepared` batch is continued with `run resume`, and three cases can be given up. `statuses.md`, "Batch states", is right: say it briefly and link. |
| F3 `how-to/compare.md:109`: "The preview does not warn you, and applying it fails" | Ran | **fixed.** The preview refuses, exit 1: "Sample set 'pilot' no longer matches the project's data …". |
| F4 `references/handback.md:20`: formula-like cells "are the user's data, unchanged" | Read `runs/export.py` | **fixed.** Headings, the user's cells and the model's responses are all counted. `how-to/export.md` already says so. |
| F5 `statuses.md:75`: next actions | Ran | **fixed in the program.** All rows skipped gives `complete` with `resolve`; an accepted failure beside pending rows gives `incomplete` with `resolve`. See acceptance 2. The same rule covers a batch that no longer holds its rows. |
| F6 lost output: `agent.md`, `SKILL.md:143` and `recovery.md:145` disagree | Ran | **fixed, smaller than claimed.** `agent.md` is right. On an applied preview, `--dry-run` prints "already applied" and the run's name. Without `--yes`, an applied preview gives its result, and an unapplied one is refused headless with "Permission required", having sent nothing. Say that last part in the skill: the preview was never applied, so ask before applying it. |
| F7 `how-to/try.md:191`: the one-shot preview "counts only the rows it will send" | Ran | **fixed.** It prints "2 of 3 rows from b.csv (the first 2)". |
| F8 `commands/run.md:291`: how the older-contract message begins | Read `runs/service.py` | **fixed.** It begins `Run 'NAME' was frozen under parameter contract`. |
| F9 `llms.txt:23`: every page is also on the website | Ran, on the live site | **fixed.** README.md and `docs/dev/` give 404 there. Only the user pages under `docs/` are published. |
| F10 `references/send.md:37`: the CLI reference says how long uploads stay | Read; Google's Files page read 2026-12-25: "automatically deleted after 48 hours" | **fixed.** Put the fact in `data-and-cost.md`, point the skill there, and mark the figure checked in `maintenance-concerns.md`. |
| F11 `structured-answers.md:65`, `request-design.md:105`: schema "at the end of your prompt" | Ran | **fixed.** It goes at the end of the system prompt. With no system prompt it becomes the system prompt. |
| F12 `try.md:117`: `--job 0004` shows the response | Ran | **fixed.** Only together with `--answers`. |
| F13 `data.md:126`: a shared column name is always refused | Ran | **fixed.** Not when the project's saved export columns leave one side out. |
| F14 `failures.md:16`, glossary "Pending": never sent | Read | **fixed.** Rows of a Gemini batch are pending too until collected, and may be billed. |
| F15 `cli-reference.md:108`, `scripts.md:145`: exit statuses shortened | Read | **left.** An index page that links to the full table. In `scripts.md` add "or may not have arrived": **fixed**. |
| F16 `cli-reference.md:28`: other commands ask questions too | Read | **not true.** They ask for approval, which `--yes` gives. The sentence is about commands that need a terminal. |
| F17 `SKILL.md:112`: updating changes a one-agent install | Ran, in a scratch home folder | **fixed.** Plain `genmaster skill` would add `~/.agents` and turn the Claude copy into a link. `genmaster workspace` already reports the right `check_command`. |
| F18 `agent.md:53`, `:80`, `:82` | Read | **not true.** The table says what is asked, the skill does save a log of a long run in the task folder, and both paths exist after a default install. |
| F19 `for-agents.md:48`: repeats the protocol | Read | **left.** Decision 4. |
| F20 `reference/output.md` fields | Read | **fixed:** rows of `run inspect --answers` also have `recipe_name` and `sent`; `run_name` is in `data.summary` for `run batch-collect`; `batch_state` is in `data.inspection` for `run inspect`. The `interrupted` code is **not true**: line 249 has it. |
| F21 `settings.md:140`, `:197` | Read `providers/gemini.py`, `extra_body.py` | **fixed.** In a batch the level is sent in capitals under `generation_config.thinking_config`, and the schema under `generation_config.response_format.text`. `prewarm` is refused only when it is on. |
| F22 `concepts.md:47`, `data-and-cost.md` | Read `runs/execute.py` | **fixed** in `concepts.md`: the fingerprint is taken while the request is prepared, and the file is read again to send it. The points on `data-and-cost.md` are **left**: "said when to try again" and "marks such a row as possibly billed" are right in plain words. |
| F23 `--extra-body` help | Read | **fixed in the program.** Acceptance 4. |
| F24 README: results table | Read | **fixed.** Say that it shows four rows and leaves out the abstracts. The plan IDs are **left**: each comes from its own preview. |
| F25 `install.md:40`, `index.md:21`: setup's optional steps | Read | **left.** `install.md` says the key is optional; the recipe question is in the command's own entry. |
| F26 `structured-answers.md:113`: lists in a cell | Read | **left.** It speaks of cells; `export.md` says what JSONL keeps. |
| F27 `compare.md:114`: no workbook after Ctrl-C | Read `app/samples.py` | **not true.** All runs are created before the first request, so the workbook is written. |
| F28 `per-row.md:56`, `batch.md:240` | Read | **fixed.** Name `project update --clear-recipe-field` beside the terminal route. Add to the batch list: rows that name a recipe that does not exist. |
| F29 `provider.md`, `recipe.md:147` | Read | **left.** `data-and-cost.md` has the two account variables and `provider.md` says that extra settings are replaced. |
| F30 `run.md:59` | Read | **left.** The exact rule is linked. |
| F31 `statuses.md:111`: batches from old versions | Read | **left.** Only for batches that a pre-release version submitted; the program says what to do. |
| F32 `commands/` conditions | Read | **fixed** in `workspace.md`: strict is not asked for a schema in the prompt; and in `sample.md`: a sheet's name is cut to 31 characters. The rest is **left**. |
| F33 `files.md:135`: old event names | Read | **fixed.** `batch_abandoned` and `batch_cleanup_recorded` are only read, from older runs. Give them their own row. |
| F34 `setup.md:166` | Ran | **left.** An applied preview says the key was not checked, and needs none. |
| F35 `scripts.md:134`: `--force` | Ran | **fixed.** It also allows removing an installed skill that differs. |
| F36 `llms.txt`, README, glossary words | Read | **left.** "Item" and "ID" are clear where they stand. |
| F37 `index.md:25`: "Nothing is sent until you approve it" | Read | **not true.** `--yes` is the approval. |
| Three failing tests in `test_operator_safety.py` | Ran, alone and with the review's own filter | **not true.** All pass. |
| `AGENTS.md` and `PRODUCT.md` say CSV only | Read `scan_folder_rows` | **fixed** in `PRODUCT.md`, Inputs: a folder of files too. `AGENTS.md` is right: decision 5. |

## Clarity and readability notes

- **fixed** `provider.md`: `--recipe chat` and `recipe update review screen` name recipes the reader never
  made. Use `other` and `v2`; if recorded output changes, record it again.
- **fixed** `export.md:152`: the check uses `responses.csv`. Say that it is a copy of the exported CSV.
- **fixed** `install.md:33`: setup uses a `genmaster` folder in this folder or any above it, as
  `tutorial.md` warns.
- **fixed** `concepts.md:46` and `:62`: "folder project" becomes a project made from a folder, and 429 is
  explained as "too many requests"; the same in `failures.md:105`.
- **fixed** `batch.md:190`: "not valid text" becomes "not valid UTF-8 text".
- **fixed** `structured-answers.md:101`: the cut leaves "decisions." without its beginning. Record the
  warning again and cut it at a sentence.
- **fixed** `commands/recipe.md:234`: "Turn them off" becomes "Turn structured output off".
- **fixed** `scripts/cli_reference.toml:91`: `batch-collect` also writes the batch's state.
- **fixed** glossary: add **Chosen response**, used on seven pages and defined on none: the response
  GenMaster exports for a row, from its latest successful attempt or the one you accepted.
- **fixed** `request-design.md:60`: "Both accept" becomes "Both parts of a customised prompt accept". In
  default mode a placeholder is sent as plain text.
- **fixed** `SKILL.md:168`: a sample run's entries have counts only, no state or next action; and
  `run batch-collect` has its state, counts and next action under `data.summary`.
- **D-003** `send.md:10`, the 470-word paragraph; `send.md:27`, what to disclose when a customised
  recipe has no system prompt (the schema becomes the system prompt).
- **D-003** tables on `provider.md`, `try.md` and `export.md`, and the step 4 repeated in `provider.md`,
  which then skips to step 5.
- **left** `recipe.md` naming `events.jsonl`, `tutorial.md:197` `--scope pending`, `setup.md` and
  `intake.md` sharing the provider steps, `conversation.md:17`, `run.md:225`, `settings.md:190`,
  `errors.md:162`, repeated retry rules in `data-and-cost.md`, several names in one table cell, long
  sentences: each is right, and clear enough where it stands.

## Home page

| Point | Checked | Result |
|---|---|---|
| H1 speckled edges in both banners | Ran: enlarged, on light and dark | **not true.** The edges are clean; the slight unevenness is the hand-cut design. |
| H2 contrast below 4.5:1 | Ran, in Chrome at 1440 wide | **not true.** No pen note sits on Wash. The lowest are pen on Paper at 4.89 and file line numbers at 4.6. Highlighted line numbers are 14.4; the review missed the rule that sets them. |
| H3 emoji · GitHub link without a name · headings · navigation in `DESIGN.md` | Ran | Emoji **left**: taste, and it is in the handwritten line. Link name **not true**: it is there at 360 wide. Headings **fixed**: seven chat titles, and one more in "Two ways to make one". `DESIGN.md` **fixed**: add Docs. |
| H4 crossed-out file names below 1240 wide · the page holding still | Ran | **left.** The page is well set at 1100 without them, and `DESIGN.md` asks for the pause (measured 0.9 s). |
| H5 model names · `run apply` without its ID · old stills | Ran | ID **fixed**. The invented model name is **fixed**: the footnote says that it is made up. The stills are on no page; the clips are in `release-follow-ups.md`. |
| H6 "Hard-core? Skip the agent" | Ran | **fixed**, call 1. |
| H7 nothing shows until Send · the preview is not mentioned at the top | Ran | The sentence is **D-003**. The wait is **left** for the deferral: no evidence yet that it loses visitors. |
| H8 the agent section comes before the recipe | Read | **left** for the same deferral. |
| H9 social card, dark mode | Read | **left.** Dropped: taste, and `DESIGN.md` sets a light home page. |
| H10 CSV only | Read | As above: `PRODUCT.md` **fixed**. |
| A tutorial link at the top, "No account, MIT" earlier, "planted instructions" | Read | **left** for the same deferral. |
