# Operator experience: what the website work exposed

Status: backlog for a dedicated thread. Nothing here is approved; each change needs the
owner's decision. Findings were checked against 0.2.0 on 23 December 2026 with a local
stand-in and throwaway workspaces, so nothing was sent to a provider.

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

## Candidates, in suggested order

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

## How to start

1. Read this file, `AGENTS.md`, the packaged skill, and `deferred-work.md` for overlaps (A7, C4
   and the sample-run reader).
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
