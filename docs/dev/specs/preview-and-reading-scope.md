# Trustworthy previews and scoped reading (the next delta, D-003)

Status: proposed, not opened. Written on 2026-12-25 so that a new session can start from this file alone.
Start it with `/harness-spec D-003` after D-002 closes. The owner has agreed the subject and the order,
and nothing below: scope, words and recommendations go to them in the brief.

## What it is for

A person who approves a preview should know exactly which rows, columns and files will go. Their agent
should read only what they agreed to show it. Today neither always holds.

## What was reproduced

On `cf1c649` (0.4.0), with a local stand-in, dummy keys and made-up rows. An end-to-end review by another
agent found these; each was run again, except where marked. Cases 1 to 9 were run once more on `5e7ddc2`,
at the end of D-002's first round, with the same results.

**The preview describes the whole table, not this send**

1. Four rows, a recipe column holding blank, `alt`, blank, blank, and `run start --limit 2`. The preview
   says `basic: 3 rows`, `alt: 1 rows`. One of each is sent.
2. Only row 2 has a file, and `--limit 1`. `run start` says `1 files; first: note.txt` and lists the
   document in `Request`. `--show-row 1` says `Files  none`. `run one-shot` says 0 files, correctly, and
   so does a sample preview.
3. Two recipes read the same file column, and the only file is in a row sent to `alt`. Both recipes show
   `1 files`.
4. `run resume --job 0003`, a row of the default recipe, also shows the recipe `alt`.
5. A Gemini batch in which every row names a Gemini recipe is refused because the default recipe, which no
   row uses, has another format: "Batch runs require the gemini API format, but this recipe uses
   'openai-chat'." The remedy it prints, `run start demo --recipe basic --dry-run`, is for the wrong recipe.
   `--recipe alt` works.

Where: `app/runs.py`. `_plan_existing_project_run` takes attachments from
`summarize_project_attachments`, which reads every row and ignores the recipe column; request fields from
rows grouped over the whole source; and batch checks from the selected recipe. Only `unsendable_rows`
applies the limit. `plan_resume_run_jobs` lists every frozen recipe. `runs/service.py`, near "Decide the
freeze layout", shows how a run finds the recipe its rows use.

One preview reads the source eight times and works out the recipes four times (one-row limit, recipe
column, two recipes with files). One list of "the rows this approval sends, each with its recipe" would
serve all five points and end most of the rereading.

**An agent is given more than the user agreed**

6. After a two-row pilot of four rows, `run inspect --answers` returns all four rows with every column,
   the unsent ones included. `references/stages.md` recommends that command.
7. `run inspect --answers --job 0001` returns one row, with every column of it.
8. `run inspect --job 0001` without `--answers`, which the skill uses to look into failures, also returns
   that row's data. `run inspect` without `--job` held none, but an error text can quote a response, such
   as `'probably' is not one of …` (read, not run).
9. A preview with `--show-row` returns columns that are not sent: in `source_row_data`, and on screen in
   `Not sent`. A plain preview holds no row text.

The skill offers three kinds of permission: names only, chosen examples, or counts. It does not say which
commands stay inside each. It offers no permission by column.

**An agreed exclusion cannot always be kept**

10. (Read, not run.) `references/intake.md`, "Flag instructions found in the data", offers to skip a row
    with a reason. `run skip` needs a run, and the first run sends the first N rows, so a flagged row can
    go before it can be skipped. A batch takes every row.

**What D-002 changed close to this**

- `run resolve` takes its state and next action from `_run_summary`, as `run status` does. Keep one owner.
- A step names "the rows not yet sent" only when the run never had a batch; otherwise "the rows still
  pending" (`cli/views.py`, `_next_run_step`). `run inspect --answers` still says "not sent yet" for both.
- D-002's T16 makes a response recovered after a crash show in `run inspect` as usable. Check cases 6 to 8
  against such a row too.
- `SKILL.md`, `send.md` and `recovery.md` have new sentences on uploads, lost output and ended batches.
  Splitting the long paragraph in `send.md` must keep its own.

## What must hold afterwards

- The counts, recipes, columns, files and request fields of a preview match the requests the stand-in
  recorded, for `run start`, `run one-shot`, `sample run` and `run resume`, on screen and in JSONL. Cover
  mixed recipes, limits, file columns, unknown recipe names, rows that cannot be sent, earlier failures and
  chosen jobs.
- With markers in rows and columns the user did not agree to show, following the skill never prints one.
  Cover names only, counts only, chosen examples and full reading.
- An excluded row causes no request, also inside the first pilot, and is accounted for at hand-back.
- Checks that protect the whole run stay: a missing column or bad schema in any recipe the rows reach is
  still refused before paying. So do preview binding, replay, frozen runs, batch ownership, and every
  consent.

This is a consent boundary and a money path, so it is reviewed before anything builds on it.

## For the owner to decide

1. **What the recipe counts mean.** Recommended: this send, with the whole table's number kept in
   "2 of 4 rows". Show them a before and after of case 1.
2. **JSONL.** `output.md` promises that fields are only added within `genmaster/v3`. Recommended: correct the
   values of the present fields, because they are described as what is about to be sent, and say so in the
   release notes. The other way is new fields beside wrong ones.
3. **How an agent reads less.** Recommended first step: skill text only. Chosen examples use
   `run inspect --answers --job` for each agreed row; names only and counts only use neither `--job` nor
   `--answers`. This limits rows, not columns. Permission by column would need a new option, which is the
   owner's to grant; ask whether they want to offer it.
4. **Exclusions.** Recommended: skill text only. Before a run exists, the row is left out of a prepared copy
   of the table that the user agrees to, and named at hand-back.
5. **Who writes the Send card's facts.** The skill asks an agent to assemble up to 15 rows of facts from
   four shapes of preview. Once the preview is right, the CLI could print them. Recommended: decide after
   1 to 4, and only if the card is still hard to fill.

## Text that waits for this work

Moved from D-002, because the same text or behaviour changes here:

- `references/send.md`: split the 470-word paragraph under "Show every preview as the Send card", with no
  rule changed, and say that with no system prompt the schema becomes the system prompt.
- After a Gemini batch that failed, expired or was cancelled, `run inspect --answers` says that its rows
  "have not been sent yet", though Google received them, and a resume preview counts 0 of them as possibly
  billed. The screens and the Send card's possible charges should say that the batch may have been charged.
- The home page's opening text and `README.md`, once the preview is always right: you see what will be sent
  before you pay.
- The step pages have no option tables (`AGENTS.md`), yet `how-to/try.md` explains each preview line in a
  table, and `provider.md` and `export.md` hold others. `provider.md` also repeats step 4 and then links to
  step 5. The first table changes with the preview. The rest may be dropped if it grows. Keep the format
  chooser in `export.md`, and the headings other pages link to: `provider.md#pass-extra-settings`,
  `#wait-longer-for-slow-responses`, `#settings-and-your-provider` (from the home page), and
  `export.md#save-your-choice`.

Recorded previews in the docs and on the home page need recording again if the screen changes.

## Not part of it

Each needs its own approval. In the brief, ask about them once, with the recommendation given here.

- **Marking skipped rows inside an exported file.** A new feature and not a fault: the export's result
  already counts them ("completed 11 · skipped 1"). The owner heard on 2026-12-25 that it is dropped, and did
  not object.
- **Guided setup asks for the provider only under `Customize generation settings?`.** Recommended: leave it
  out, because [operator-experience-backlog.md](operator-experience-backlog.md) says setup already asks too
  much. The two belong in one look at setup. (That setup needs a text column is repaired in D-002, T15.)
- **Dependencies beyond the two in D-002:** newer Google Gen AI, OpenAI, Typer, Zensical and Ruff exist. Read
  [the maintenance concerns](../maintenance-concerns.md) first. Due at the next release preparation.
- **Teaching the ordinary journey before the six-part model** in root help. Dropped for now: no evidence that
  it confuses anyone.

## After it closes

In this order, because each step uses the one before:

1. **A release.** The program and skill changes of D-002 and D-003 reach users only then.
2. **The terminal clips,** recorded from that release, since the previews on them change here
   ([release-follow-ups.md](release-follow-ups.md)).
3. **A trial of the skill with a live agent,** in its new wording. It uses quota, so ask first (the same
   file).
4. **The home page's opening:** the wait for Send, the order of the first sections and an earlier link to the
   tutorial, once two or three people who do not know GenMaster have tried the page.

Every confirmed fault in the two reports and the end-to-end review is then fixed and released, except what
their records leave with a reason.
