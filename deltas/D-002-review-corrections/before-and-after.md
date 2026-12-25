# D-002 — before and after

The same runs by the program before this work (`300e337`, 0.4.0) and after it (branch `D-002`), on a
local stand-in with a dummy key. Nothing was sent to a provider.

## The next step GenMaster names

| The run | Before | After |
|---|---|---|
| Three rows: one done, one failed, one unsent | `needs_resolution`, next action `resolve` | the same |
| The same run, after you accept the failed response | `incomplete`, next action `resolve` | `incomplete`, next action `resume` |
| Every row skipped | `complete`, next action `resolve` | `complete`, next action `–` |
| A Gemini batch that Google refused, two rows unsent | "Review the failed rows": `run resolve …` | "Preview the rows still pending": `run resume … --dry-run` |
| A Gemini batch that expired, two rows pending | next action `resolve` | next action `resume`; "Preview the rows still pending" |
| `run resolve` while another command is sending a row | `needs_resolution`, `resolve`, the row listed as a failure | `running`, `wait`; it says that the run is being sent, and stops |
| A batch from a pre-release version, never confirmed | next action `resolve` | next action `batch-collect`, which says what to check |
| Skipping the last row, which has a response | "Next steps": bring it back | "Undo": bring it back |

`run status`, `run list` and `run resolve` name the same action, because `run resolve` takes it from the
same place. `next_action` in JSONL is null where the screen shows `–`.

## The four faults found on the way

One script ran the same four cases on 0.4.0 and on the branch.

| The case | Before: failing | After: working |
|---|---|---|
| The process is killed as soon as the response to row 1 is on disk; row 2 is unsent | Row 1 is `failed_request`, its text under `unusable_answer`. The next action is `resolve` | Row 1 is `completed`, with its response. The next action is `resume` |
| Then you preview and send what is left | "Sending 2 unfinished rows … jobs 0001–0002", "Possibly billed 1 of 2 rows". The provider got row 1 **twice** | "Sending 1 unfinished row … jobs 0002", "Possibly billed 0 of 1 row". The provider got row 1 **once** |
| Google refuses a batch (`submission_failed`) | No deletion. The upload stayed until `run batch-collect` | The upload is deleted at once. `run batch-collect` asks for nothing more |
| Two recipes alike for 31 characters are compared | Sheets `screening-of-titles-and-abstrac` (31 characters) and `screening-of-titles-and-abstrac1` (**32**, one over Excel's limit) | The second is `screening-of-titles-and-abstra1`, 31 characters |
| `genmaster setup` on a folder of files, choosing no text column | "Choose at least 1 item", again and again. No recipe | "Setup complete". The preview says "columns – · files from attachment (1 files; first: a.txt)" |

A saved response still has to pass its checks. After the same crash, a response that breaks the schema and one
that was cut off are both `failed_validation` with the reason, and are not exported. A crash before any
response stays `failed_request`, possibly billed. These are in `tests/e2e/test_saved_response.py`.

Two more faults in setup's questions, found while repairing the last one:

| The case | Before | After |
|---|---|---|
| A list of more than ten columns, Enter with nothing ticked | The highlighted column was taken, so "Which columns hold files to attach?" chose the first one | Nothing is chosen. The help under the question names Tab, the key that works in a long list |
| Setup stopped before the recipe was saved | "Persisted … Recipe default", and advice to run it | It names only what was saved, and how to make the recipe |

What the closing review found in this work, each shown failing and then repaired by a test:

| The case | Before the repair | After |
|---|---|---|
| Two responses are saved, then a crash. The first holds a number too long to read | Both rows were `failed_request`, and a resume listed both | The first is `failed_validation` with the reason. The second is `completed` and is not listed |
| The same unreadable response in a run that nobody interrupts (0.4.0 does this too) | The whole run stopped with an error | Only its own row fails |
| A row is skipped, and its old attempt is closed afterwards | The row came back as `completed`, and was exported | It stays skipped. Its response can still be accepted |
| The program is stopped before it deletes a refused batch's uploads | GenMaster counted them as deleted | `run batch-collect` deletes them |
| A recipe called `review?draft` is compared | The responses were paid for, and no workbook was made | A workbook, with the sheet `review-draft` |

## Exporting a sample run

Before:

> Run 'summary-sample-…' is a sample run. Only run status and run inspect read sample runs; to retry its
> rows, preview a new sample with sample run --dry-run.

After:

> Run 'summary-sample-…' is a sample run. Only run status and run inspect read sample runs. Read its
> responses with run inspect --answers, or in the comparison workbook if you compared recipes. To retry
> its rows, preview a new sample with sample run --dry-run.

A sample run of one recipe makes no workbook, so the message says when there is one. The same message
appears for `run resume`, `run skip` and `run accept`, which also refuse a sample run.

## Help for `--extra-body`

`recipe create` and `run one-shot` no longer speak of an update. Before: "… duplicate top-level keys
refuse. On update, replaces saved extra settings; {} clears them; omission preserves them." After: "…
duplicate top-level keys refuse." `recipe update` keeps the rest.

## What the pages and the skill say, beside what the program did

| Now said | What the program did when tried |
|---|---|
| A refused batch exits 1 and still prints its result (`how-to/batch.md`) | Exit 1, with `State  submission_failed` |
| After the data changes, a sample preview is refused and shows the command for a new set (`how-to/compare.md`) | Exit 1: "Sample set 'pilot' no longer matches the project's data … Make a new one with genmaster sample-set create demo NAME --rows 2" |
| A one-shot preview gives both numbers (`how-to/try.md`) | `Sending  2 of 3 rows from b.csv (the first 2)` |
| `--answers` with `--job` shows a row and its response (`how-to/try.md`) | Alone, `--job` listed the attempts. With `--answers` it showed the row and the response |
| A schema in the prompt ends the system prompt, or is the whole of it (`how-to/structured-answers.md`, the skill) | The request's system message held the prompt and then the schema text; without a system prompt, the schema text alone |
| Saved export columns can lift the refusal of a shared column name (`how-to/data.md`) | Refused; after `project update --source-column title`, the preview was made |
| A batch refuses a row whose recipe does not exist (`how-to/batch.md`, `per-row.md`) | Exit 1: "Some rows name a recipe that does not exist: nosuch." No run was made |
| A batch sends the thinking level in capitals and the schema under `generation_config` (`reference/settings.md`) | The batch input held `"thinking_level":"LOW"` and `generation_config.response_format.text` |
| The fields of `run inspect --answers`, `run batch-collect` and `run inspect` (`reference/output.md`) | Each named field was in the output at that place |
| Updating one saved copy of the skill leaves it one copy (the skill) | The reported command replaced the copy in `~/.claude/skills`. Plain `genmaster skill --force --yes` added `~/.agents/skills` and made the first a link |
| A refusal for want of `--yes`, after lost output, means nothing was sent (the skill) | A preview never applied: "Permission required. Re-run with --yes." and no request. One that gives up a batch: "Applying batch abandonment requires --yes". An applied one: its run, and no request |
| A sample run's entry has counts, and no state or next action (the skill) | It held `job_counts`, and neither of the others |
| Batch uploads are deleted when Google refuses the batch, or when `run batch-collect` finds that it has ended (`data-and-cost.md`, `how-to/batch.md`, the skill) | A refused batch: one deletion at once. Expired and finished batches: none before `run batch-collect`, one after |
| Google deletes whatever is left after 48 hours (the same pages) | Google's Files page, read 2026-12-25: "Files are automatically deleted after 48 hours." Not tried live |
| A collection that stops partway keeps the rows it saved, and collecting again saves the rest (`how-to/batch.md`) | With a full disk imitated at the second row: `collection_failed`, 2 completed and 1 pending; then 3 completed, from the file already downloaded |
| A `preparing` or `prepared` batch is continued with `run resume` (`how-to/batch.md`) | Both states, interrupted and continued, in `tests/e2e/test_gemini_wire.py` |
| Rows of a batch are pending until collected (`how-to/failures.md`, the glossary) | `run status` after submission: every row `pending` |
| Formula-like cells can be headings, your cells or the model's responses (the skill) | A CSV with the heading `+note`, the cell `=1+1` and the response `=SUM(A1)`: counted 3, written unchanged |
| `{column}` works only in a customised prompt (the skill) | In default mode the request held `Judge {title}.` as typed |
| `project update --clear-recipe-field` stops choosing by row (`how-to/per-row.md`) | `Recipe column  –` |
| `--force` also allows removing a skill copy that differs (`how-to/scripts.md`) | Without it, exit 1 and the copy stays; with it, removed |
| A sheet's name is cut to 31 characters, and a second one ends in a number within them (`commands/sample.md`) | Two names alike for 31 characters: two sheet names of 31 |
| A limit saved in a recipe shows on the preview's `Request` line (`how-to/provider.md`) | `Request   max_tokens=500`; recorded |

Read in the code that owns it, and not run: the two readings of an attached file (`concepts.md`), the
`prewarm` rule (`settings.md`), how the message about older runs begins (`commands/run.md`), the two old
event names (`reference/files.md`), when setup asks about strict (`commands/workspace.md`), and which
folder setup uses (`install.md`). Checked by reading alone: what `llms.txt` says is on the website, the
README's table against its data file, and the inputs in `PRODUCT.md`.

## The home page

Before on the left, after on the right.

| | Desktop, 1440 wide | Phone, 360 wide |
|---|---|---|
| The line | [picture](pictures/line-desktop.png) | [picture](pictures/line-phone.png) |
| The demo | [picture](pictures/demo-desktop.png) | [picture](pictures/demo-phone.png) |
| The card on preparing a spreadsheet | [picture](pictures/wording-card-desktop.png) | [picture](pictures/wording-card-phone.png) |
| The footnote (before above, after below on desktop) | [picture](pictures/wording-footnote-desktop.png) | [picture](pictures/wording-footnote-phone.png) |

The card said that your agent "sets up a spreadsheet that's ready for GenMaster". The skill has the agent say
what is missing and offer help, so the card says that, under "Helps prepare your spreadsheet".

Headings a screen reader finds inside a conversation: 8 before, 0 after. The page has one `h1`. Every
title keeps its size, weight, colour and line height. At 1440 the page is as tall as before. At 360 each
`run apply` takes a second line, 38 pixels in all, and the card's heading takes another, 23 pixels. The demo played through after Send with no error.

## The lock file

urllib3 2.8.0 → 2.8.1 and Pygments 2.21.0 → 2.21.1. The other 71 packages and every other field are the
same.
