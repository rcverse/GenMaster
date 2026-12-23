# Operator experience: what the website and documentation work exposed

Status: a first round of fixes is on the branch `product-fixes`; this file holds what is left.
[Decisions](#decisions) lists what the owner has agreed; anything else here still needs a decision.
Findings were checked against 0.2.0 on 23 December 2026 with a local stand-in and throwaway
workspaces, so nothing was sent to a provider. The first part is about what a user needs to see.
[Defects](#defects) lists faults found by running every command for the documentation.

## The question

Explaining GenMaster to a stranger took four things: the recipe, the request it produces for
one row, the answer that comes back, and the file that answers end up in. The website
(`site/`) shows all four for a single paper, under "Add to your recipe as you need".

A user needs the same four to trust their own run, so GenMaster should show each of them.

## From first principles

A user wants an answer for every row that they can stand behind, without watching the work.
They cannot check thousands of rows, so their trust rests on four judgements. Each needs one
thing in front of them.

| Judgement | What they need to see | What GenMaster shows |
|---|---|---|
| Is this the right setup? | The recipe, complete and readable | Yes: `recipe show` and plain files |
| Is this what I meant to send? | The finished request for a real row | Yes: `--show-row` on a preview |
| Are these answers right? | Answers beside the rows they came from | Yes: `run inspect --answers` |
| Is the work complete, and what do I have? | Every row accounted for in the result file | Partly: skipped rows leave the export, and nothing in the file says so |

Two principles follow, both proposals:

1. **Show the thing, not a description of it.** A decision about a request should have the
   request in view.
2. **The CLI holds facts, and the skill holds judgement.** Where the skill explains how to
   assemble something the CLI already knows, the CLI should produce it.

## Findings

### Problems that appear after approval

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

## Defects

Found on 23 December 2026 by running every command against local stand-ins and reading the code.
These are the ones still open.

- **D35.** CSV exports write text that begins with `=` or `@` unchanged, so a spreadsheet may run it.
- **D36.** `project update` cannot clear a setting, `--display-name` replaces every saved name, and a
  saved column order makes later single-column options fail.
- **D37.** An installed skill that no longer matches the package gives no warning, and no command
  uninstalls it.

## Candidates, in suggested order

1. **Agree one name per idea,** then change setup, help, recipe files, cards and docs together.
   Saved field names are a compatibility question; labels are not.
2. **Let the CLI produce the Send card's facts,** leaving the skill the question, the
   recommendation and the consent rules.
3. **Turn the Job card into a Recipe card.** Drafted as `skill-recipe-card.patch`, in this
   folder. It passes the skill tests on a copy and has not been tried with an agent.
4. **Shorten first setup** to the prompt, columns, model and key, with the rest behind one
   "change other settings" question.
5. **Smaller items:** a status column for rows without an answer; an adjustable request timeout;
   fewer empty lines in `recipe.yaml`; the default model (`gemini-3.8-flash` today);
   an error status when a batch submission fails, which `run batch-collect` already gives.

## Decisions

Agreed on 23 December 2026:

- **Names:** labels change, saved field names do not.
- **Next round:** the candidates above, D35, D36 and D37. The adjustable request timeout
  comes first, because a slow Gemini tier can time out after it is charged.

Compare the current and revised skill on the same few tasks.
`tests/e2e/agent_eval.py` already prepares fixtures and grades evidence. Running agents uses quota,
so ask first.

## Limits of this evidence

These findings come from building a page and reading the product, not from watching users. The
word counts and question counts are measured; the claim that they cost a newcomer attention is
an inference. One observed session with a new user would test the order above better than more
analysis.
