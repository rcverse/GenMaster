# D-002 — before and after

The same runs by the program before this work (`300e337`, 0.4.0) and after it (`c2ef1d0`), on a local
stand-in with a dummy key. Nothing was sent to a provider.

## The next step GenMaster names

| The run | Before | After |
|---|---|---|
| Three rows: one done, one failed, one unsent | `needs_resolution`, next action `resolve` | the same |
| The same run, after you accept the failed response | `incomplete`, next action `resolve` | `incomplete`, next action `resume` |
| Every row skipped | `complete`, next action `resolve` | `complete`, next action `–` |
| A Gemini batch that Google refused, two rows unsent | "Review the failed rows": `run resolve …` | "Preview the rows not yet sent": `run resume … --dry-run` |
| A Gemini batch that expired, two rows unsent | next action `resolve` | next action `resume` |

`run status`, `run list` and `run resolve` name the same action, and `next_action` in JSONL is null where
the screen shows `–`.

## Exporting a sample run

Before:

> Run 'summary-sample-…' is a sample run. Only run status and run inspect read sample runs; to retry its
> rows, preview a new sample with sample run --dry-run.

After:

> Run 'summary-sample-…' is a sample run. Only run status and run inspect read sample runs. Read its
> responses with run inspect --answers, or in the comparison workbook if you compared recipes. To retry
> its rows, preview a new sample with sample run --dry-run.

A sample run of one recipe makes no workbook, so the message says when there is one.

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
| `Permission required` after lost output means nothing was sent (the skill) | On a preview never applied: that message and no request. On an applied one: its run, and no request |
| A sample run's entry has counts, and no state or next action (the skill) | It held `job_counts`, and neither of the others |
| Uploaded files stay at Google for 48 hours at most (`data-and-cost.md`, `how-to/batch.md`) | Google's Files page, read 2026-12-25: "Files are automatically deleted after 48 hours." Not tried live |

Read in the code that owns it, and not run: the two readings of an attached file (`concepts.md`), the
`prewarm` rule (`settings.md`), the 31-character sheet name (`commands/sample.md`), the two old event
names (`reference/files.md`), and when setup asks about strict (`commands/workspace.md`).

## The home page

Before on the left, after on the right.

| | Desktop, 1440 wide | Phone, 360 wide |
|---|---|---|
| The line | [picture](pictures/line-desktop.png) | [picture](pictures/line-phone.png) |
| The demo | [picture](pictures/demo-desktop.png) | [picture](pictures/demo-phone.png) |

Headings a screen reader finds inside a conversation: 8 before, 0 after. The page has one `h1`. Every
title keeps its size, weight, colour and line height. At 1440 the page is as tall as before. At 360 each
`run apply` takes a second line, 38 pixels in all. The demo played through after Send with no error.

## The lock file

urllib3 2.8.0 → 2.8.1 and Pygments 2.21.0 → 2.21.1. The other 71 packages and every other field are the
same.
