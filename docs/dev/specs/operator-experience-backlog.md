# Operator experience: what the website and documentation work exposed

Status: backlog for a dedicated thread. Nothing here is approved; each change needs the
owner's decision. Findings were checked against 0.2.0 on 23 December 2026 with a local
stand-in and throwaway workspaces, so nothing was sent to a provider. The first part is about
what a user needs to see. [Defects and mismatches](#defects-and-mismatches) lists faults found by
running every command for the documentation.

## The question

Explaining GenMaster to a stranger took four things: the recipe, the request it produces for
one row, the answer that comes back, and the file that answers end up in. The website
(`site/`) shows all four for a single paper, under "Add to your recipe as you need".

GenMaster itself shows a user the first and the last. The request had to be captured by a
stand-in server, and the answer read from a file on disk or a partial export. If a reader needs
to see those two to understand the product, a user needs them to trust their own run.

## From first principles

A user wants an answer for every row that they can stand behind, without watching the work.
They cannot check thousands of rows, so their trust rests on four judgements. Each needs one
thing in front of them.

| Judgement | What they need to see | What 0.2.0 shows |
|---|---|---|
| Is this the right setup? | The recipe, complete and readable | Yes: `recipe show` and plain files |
| Is this what I meant to send? | The finished request for a real row | No: the preview names files, fields and settings, never the assembled text |
| Are these answers right? | Answers beside the rows they came from | Only through an export |
| Is the work complete, and what do I have? | Every row accounted for in the result file | Partly: skipped rows leave the export, and nothing in the file says so |

Two principles follow, both proposals:

1. **Show the thing, not a description of it.** A decision about a request should have the
   request in view.
2. **The CLI holds facts, and the skill holds judgement.** Where the skill explains how to
   assemble something the CLI already knows, the CLI should produce it.

## Findings

### The two missing views

- **The finished request.** The preview prints `instructions system_prompt.txt` and
  `fields title, abstract`. Its JSONL and its saved plan contain neither the prompt nor any row
  text. A wrong placeholder or an empty column is therefore visible only after paying.
- **The answer.** `run inspect --job` reports status, tokens and `has_raw_response: true`, but
  prints no answer in either output form. To review a pilot, an agent opens attempt files or
  runs `run export --allow-partial`.

### Problems that appear after approval

- **Missing files.** A dry run lists `missing.pdf` and exits 0 when the file does not exist. The
  row fails once the run starts. Paths are local, so the preview could check them.
- **Rows without an answer.** Skipped rows are dropped from an export while the run counts as
  complete. This extends A7 in [deferred-work.md](deferred-work.md), which covers partial
  exports.
- **Slow service tiers.** Every adapter sets a fixed 120-second request timeout. Gemini's
  half-price `flex` tier can take 1 to 15 minutes, so a recipe can choose a tier that the
  timeout defeats.

### One idea, several names

| Idea | Names in use |
|---|---|
| The prompt | "Instructions file" (setup), `--prompt-instructions` (CLI), `system_prompt_file` (recipe), "Instructions" (Send card), saved as `system_prompt.txt` whatever the user called it |
| What comes back | "Structured JSON output" (setup), `structured_output` (recipe), "Answer format" (Send card), "answer contract" (skill) |
| Columns sent | "CSV fields" (setup), `selected_fields` (recipe), "Sent per row" (Send card) |
| The saved setup | "recipe" (CLI), but the skill's card is "Agree the request" |

On the page, a reader followed one idea across sections only once it kept one name.

### The first recipe costs too much attention

- Guided setup asked 27 questions in the recorded session, and several concern settings that
  most first runs leave alone.
- 12 of the 30 lines in the simplest `recipe.yaml` are empty or off. The page had to hide them
  before the file explained itself.

### The skill carries work the CLI could do

- The skill is about 14,000 words. An agent starting from setup is directed to roughly 9,700 of
  them before the first send.
- The Send card has up to 15 rows that the agent fills in by reading preview fields. The CLI
  has nearly all of those values already.
- `tests/test_skill_content.py` has 750 lines that mostly pin phrases. It protects consent
  rules well, but it cannot show whether users understand the cards.

## Defects and mismatches

Found on 23 December 2026 by running every command against local stand-ins and reading the code.
Paths are under `src/genmaster/` unless stated. **Twice** means reproduced in two separate sessions,
**once** in one, and **code** means read only. "Page" names the documentation that carries a warning
or workaround, to change when the fault is fixed.

### Fix first: money, data or secrets

| ID | Fault | Reproduce | Where | Evidence | Page |
|---|---|---|---|---|---|
| D1 | An empty skip reason is written before it is refused. The run can no longer be read, and `run list` and `project show` fail for the whole project. Deleting the last line of `events.jsonl` repairs it. | `run skip P RUN 0002 --reason ""`, then `run status P RUN` | `runs/state.py:274` refuses on reading; the check belongs before the write | twice | `reference/errors.md`, `how-to/failures.md` |
| D2 | `genmaster skill --yes` reports success and leaves a skill that links to itself when `~/.claude/skills` links to `~/.agents/skills`, or `~/.claude` to `~/.agents`. The skill's own onboarding runs this command. | Make that link in a throwaway `HOME`, then install | `app/skills.py:160,178` | twice | `how-to/agent.md`, `commands/workspace.md`, `reference/errors.md` |
| D3 | A schema `$ref` that points nowhere is accepted. Every row is sent and answered, then the run ends with `Unexpected error: can't set attribute` and no usable answers. | Schema property `{"$ref": "#/$defs/nope"}` | `schema.py:88` | twice | `how-to/structured-answers.md` |
| D4 | A `$ref` to a web address makes GenMaster fetch it, once for each row. | `$ref` to a local HTTP server | `schema.py` | twice | `how-to/structured-answers.md`, `data-and-cost.md` |
| D5 | If an attachment column disappears from the project's CSV after the recipe is saved, rows are sent as `Analyze the attached file.` with no file and marked completed. A row whose attachment cells are all blank is sent the same way. | Rename the column in `inputs/source.csv`, then run | `runs/requests.py`, `prompts.py:39` | twice | `how-to/data.md` |
| D6 | `OPENAI_ORG_ID`, `OPENAI_PROJECT_ID` and `OPENAI_CUSTOM_HEADERS` from the shell go to any OpenAI-format endpoint, and the preview does not show them. | Set them and point `--base-url` at a server that logs headers | `providers/openai.py:311`, `providers/openai_compatible.py` | twice | `data-and-cost.md`, `how-to/provider.md` |
| D7 | The `gemini` format accepts any base URL, including plain `http`, so a key and data could travel unencrypted. The OpenAI formats refuse it. | `--api-format gemini --base-url http://example.com` saves and previews | `providers/contract.py` | once, not sent | `how-to/provider.md` |
| D8 | `project reset --force` and `project remove --force` delete a run while a request is in flight, with no warning. Live batches look equally unguarded. | Hold a stand-in reply open, then reset | `project/service.py` | once; batch from code | `commands/project.md` |
| D9 | An XLSX export, the default, cuts cells at 32,767 characters and drops control characters without a warning. | Answer longer than the limit | `runs/export.py:507` | once | `how-to/export.md`, `data-and-cost.md` |
| D10 | After `--rerun-resolved` fails on a completed row, the export carries the earlier answer and reports `Partial no`. | Rerun a completed row against a failing stand-in, then export | `runs/state.py:58` | once | `how-to/export.md` |
| D11 | A schema property named like a CSV column passes creation, preview and the run. Only `run export` refuses, after the answers are paid for. | Schema property `title` with a `title` column | `runs/export.py:354` | once | `how-to/structured-answers.md` |
| D12 | Two runs of one recipe applied in the same second collide. The second fails, but its plan is recorded as applied to the other run, and replaying it reports that run as its own. | Apply two saved previews at once | `app/runs.py:1107` | once | `how-to/scripts.md` |
| D13 | A folder source turns hidden files into rows, including `.DS_Store` and `.env`, which would then be attached and sent. | `project create P --data FOLDER` | `file_input.py` | once | `how-to/data.md` |

### The preview says less, or other, than what happens

These add to candidate 3 below.

- **D14.** A stale sample set passes `sample run --dry-run`. Applying it uses up the ID and then
  fails. Once.
- **D15.** A relative attachment path, a missing input column and an unknown per-row recipe all pass
  the preview and fail their rows. Once.
- **D16.** `run one-shot --limit 2 --dry-run` on twelve rows prints `Sending 2 of 2 rows`. Once.
- **D17.** `run apply --id ID --dry-run` on an applied ID warns that a key is missing when it is set.
  The replay card reads `Sending 0 of 12` and `(new)` for a run that exists. Twice for the card.
- **D18.** The apply line that a preview prints has no `--yes`, so it fails without a terminal. Twice.
- **D19.** A base URL with a query string is accepted and then mangled. Once.

### Gemini batch

Checked against a local stand-in only, never against Google.

- **D20.** `run batch-collect` exits 0 after a timeout, a failed collection, a missing key and a 404.
- **D21.** A batch the provider answers 404 for stays `submitted`. Its rows are blocked and it cannot be
  abandoned, so only a new run helps.
- **D22.** `--wait` polls for ever on an unknown submission with no matching batch, and the apply output
  suggests `--wait`. Code.
- **D23.** Human output never prints the batch's display name, which the abandon statement asks the user
  to look for, nor the reason for `collection_failed` without `--wait`.
- **D24.** The preview shows concurrency and retries that a batch does not use. The preview of a resume
  after a batch shows the batch spelling, but the rows go as separate requests (`app/runs.py:2134`).
- **D25.** Ctrl-C during submission prints `Run cancelled by user.` without saying that a batch may be
  live.
- **D26.** The detailed refusals in `app/runs.py:939-993` cannot be reached, because an earlier check
  answers first.

### Messages, states and small faults

- **D27.** Remedies for thinking levels, `max_completion_tokens` and Gemini 2.5 in `cli/present.py`
  never show for a failed row. A generic "Provider rejected the request" replaces them, and a wrong key
  gets advice about configuration.
- **D28.** The remedy `recipe update --api-format FORMAT --model MODEL` is refused as written. It also
  needs `--api-key-env`, and a choice about a saved base URL.
- **D29.** After a failed answer is accepted, `run status` says `needs_resolution` for good, while
  `run resolve` says `complete`. While a run is sending, rows in flight count as `failed_request`.
- **D30.** `run skip` acts at once, even on a completed row, and only a new paid request brings the row
  back.
- **D31.** The stop message names "GenMaster older than 0.3.2" (`app/runs.py:3493`). The extras message
  cites `request_payload.json`, which does not exist (`providers/extra_body.py:115`). A Gemini timeout
  advises a `timeout` setting that does not exist.
- **D32.** CSV faults and hand-edit mistakes appear as `Unexpected error` with code
  `unexpected_error`. One broken `project.yaml` stops `project list`, and the message does not name the
  file.
- **D33.** Guided `project configure` crashes with `argument choices cannot be empty` when a default is
  changed before any recipe exists, and every box starts ticked. Guided `setup` accepts an empty project
  name and stops two questions later.
- **D34.** Removing a key reports success while an `export NAME=...` line in `.env` still supplies it.
- **D35.** CSV exports write text that begins with `=` or `@` unchanged, so a spreadsheet may run it.
- **D36.** `project update` cannot clear a setting, `--display-name` replaces every saved name, and a
  saved column order makes later single-column options fail.
- **D37.** An installed skill that no longer matches the package gives no warning, and no command
  uninstalls it.

### Help and documentation against behaviour

The documentation describes what 0.2.0 does. Help text is unchanged.

| ID | Help or earlier documentation | Behaviour |
|---|---|---|
| M1 | `unfinished` selects every failed row (`AGENTS.md` still says so) | A failed row with a chosen answer is left alone (`runs/execute.py:843`) |
| M2 | Any failed answer can be accepted with a reason | A structured answer that failed its check never can |
| M3 | A partial export can be confirmed at the terminal, also in the export's own message | `run export` never asks |
| M4 | `run resume --job` targets rows "instead of the scope" | The scope still applies, and `--rerun-resolved` ignores the scope |
| M5 | `run status --watch` is for a "human terminal only" | Without a terminal it loops silently unless `--no-input` or JSONL is set |
| M6 | `project show` shows saved settings and recent runs, and `sample-set show` its rows | Only JSONL output does |
| M7 | `--prompt-mode customized` uses "one template", and per-row options are "openai formats only" in guided setup | It takes two templates, and the options work with all three formats |
| M8 | The first Ctrl-C stops a run gently | After `run stop` or the ten-failure stop, the first Ctrl-C ends it at once. Code |
| M9 | `run apply --id ID --yes` is the only way to spend, in the skill | A rule for agents. `--yes` on a sending command also spends |

## Candidates, in suggested order

D1 to D13 come before these: they can cost a user money, answers or a secret.

1. **Show one finished request in the preview.** For example `--show-row ID`, printing the
   assembled prompt, file names and schema. Row text is the user's data, so it must stay opt-in,
   and the skill must treat it as reading data.
2. **Show answers beside their rows.** A local command for a pilot's rows and answers, in a table
   and in JSONL. The same reading consent applies.
3. **Check attachment paths during the preview,** and report missing files by row.
4. **Agree one name per idea,** then change setup, help, recipe files, cards and docs together.
   Saved field names are a compatibility question; labels are not.
5. **Let the CLI produce the Send card's facts,** leaving the skill the question, the
   recommendation and the consent rules.
6. **Turn the Job card into a Recipe card.** Drafted as `skill-recipe-card.patch`, in this
   folder. It passes the skill tests on a copy and has not been tried with an agent.
7. **Shorten first setup** to the prompt, columns, model and key, with the rest behind one
   "change other settings" question.
8. **Smaller items:** a status column for rows without an answer; an adjustable request timeout;
   fewer empty lines in `recipe.yaml`; the default model (`gemini-3.8-flash` today).

Items 1 and 2 come first because they fill the two empty rows in the table above, and because
the skill can only be simplified once the CLI shows these things itself.

## Questions for the owner

- Is showing the finished request worth a new flag, given that the command surface is settled?
- Should an agent see row text in a preview by default when the user has already allowed reading?
- Do field names in saved recipes change, or only the labels people see?
- For M1, M2 and M3, should the code change to what the guide used to promise, or does the behaviour
  stand? If it stands, correct `AGENTS.md`, the help and the messages.

## How to start

1. Read this file, `AGENTS.md`, the packaged skill, and `deferred-work.md` for overlaps (A7, C4
   and the sample-run reader). Start with D1 to D13. Each needs a failing test first, and a change to
   the page named beside it.
2. Settle the questions above before writing code.
3. Prototype items 1 and 2 as printed output only, using the caffeine example, and judge them
   with the owner.
4. Compare the current and revised skill on the same few tasks. `tests/e2e/agent_eval.py`
   already prepares fixtures and grades evidence. Running agents uses quota, so ask first.

## Limits of this evidence

These findings come from building a page and reading the product, not from watching users. The
word counts and question counts are measured; the claim that they cost a newcomer attention is
an inference. One observed session with a new user would test the order above better than more
analysis.
