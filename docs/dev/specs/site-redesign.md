# Site redesign: animated, demonstration-led

Written 21 December 2026 as a handoff to a fresh agent. Retire under AGENTS.md when the
redesign lands.

## Goal

Redesign the public site (`site/`) so a cold visitor understands what GenMaster is and what
it does mainly by watching it work: animation and clear visual demonstration first, text as
headlines and captions. This is a redesign, not a revision of the current page. Treat the
current build as evidence of what did not communicate, not as a base to polish.

Start with prototypes the owner can judge before building the full page.

## Where things stand

Branch `site-redesign` (not merged) holds three commits on top of `main`:

- `598f9b1` the settled logo files in `site/` (`logo.svg`, `logo-light.svg`, `favicon.svg`,
  `icon-16/32/180.png`, `wordmark.svg`, `wordmark-dark.svg`).
- `4bc8920` the current page (`site/index.html`, `style.css`, `site.js`): a "coding sheet"
  look with a four-task hero, a six-step walkthrough in "With your agent" and "In the
  terminal" tabs, a comparison table, a workspace tree and a start section.
- `e8a80a9` `PRODUCT.md`, `DESIGN.md`, `.impeccable/` brief and design file.

The owner's verdict on that page: the hero examples are opaque (what is `responses.csv`,
"Instruction", "Comment", the blue columns?); "Why not just ask your agent" strawmans; the
walkthrough does not show the skill or sound like it, and reads plain and opaque; the
workspace tree is documentation, not page material. A later copy draft read like an
advertisement rather than an introduction.

Other uncommitted work in the tree (README, guide, tutorial, tests, `demo/`, `design/`,
`docs/assets/`, `.github/workflows/pages.yml`) predates this redesign. Leave it alone.

## Settled with the owner

- **Logo:** plain chevron with square-cut ends beside "Gen." in Figtree 800, medium spacing,
  chevron and full stop in daidai `#EE7800`, on Deep Ai `#264263`. Files are final.
- **Palette:** Deep Ai `#264263`, kinari `#F7F5EE` and the CLI's mineral pigments, as recorded
  in `DESIGN.md`. Daidai appears only in the mark.
- **Positioning:** for people who already have a job shaped like "the same LLM task for every
  row". Don't argue against coding agents; in the agent route the agent is the one running
  GenMaster.
- **Vocabulary:** keep "run an LLM task". "Ask the same question of every row" was judged
  more opaque.
- **Running example:** one realistic example throughout: survey coding (free-text answers
  coded against a codebook).
- **Introduction spine** (owner's draft, to be tightened into headline form, not expanded):
  "GenMaster is a Python command-line tool to run batch LLM API calls in a safe, controlled
  and resumable manner. It ships with a built-in agent skill, which saves you learning the
  commands and lets you delegate the task in natural language." Then: ideal for coding survey
  responses, screening papers, extracting from documents, classifying tickets, whenever
  tabular data needs processing with generative AI; instead of one-off scripts, manage tasks
  systematically: pilot, compare prompts and results, export to XLSX, CSV or JSONL.
  Two wording notes to raise with the owner: "batch" collides with GenMaster's Gemini
  provider-batch feature, and "safe" must stay within what the product guarantees (no
  blanket safety claims, per `PRODUCT.md`).
- **Getting started** has three routes: a prompt asking the agent to explain what GenMaster
  could do for the user's own work without installing or reading files; the README's
  onboarding prompt, verbatim; and `uv tool install genmaster` then `genmaster setup`.
  The explain-first route may need one sentence in `docs/for-agents.md`; that edit needs the
  owner's approval.

## The owner's intended design (21 December 2026)

1. **Headline-like introduction.** One or two sentences that say what GenMaster is. Mechanism
   detail (one request per row, preview, validation, resume) belongs further down.
2. **Animated hero example.** Raw survey rows appear first, a GenMaster step happens, then the
   answer columns are generated into the table.
3. **Animated function demonstrations.** Same visual language as the hero.
4. **Structure.** One clean, simplified walkthrough animation of a whole run, then the
   functions in tabs. Each function shows how it looks with an agent (in the skill's real
   wording) and in the terminal (real commands and output).

## Open questions to settle with the owner, through prototypes

- **How to depict GenMaster's setup in animation.** The owner sees this as the main ambiguity:
  a generic "genmaster" step or icon is simple but hides what the user supplies; the full
  recipe and command is too heavy. One candidate: a single visible card holding the
  instruction and the columns asked for. Prototype two or three treatments.
- **What the walkthrough animation shows:** the agent conversation, the terminal, or an
  abstract rows-to-answers flow with the routes left to the function tabs.
- **Which functions get tabs.** A previous draft had five: describe the task once; preview
  before sending; pilot and compare versions; run the rest and recover; export beside your
  data.
- **Whether the current visual world survives** beyond the settled palette and logo.

## Constraints

- Static site, no build step, vanilla HTML, CSS and minimal JS; responsive and accessible.
  Respect `prefers-reduced-motion`: every animation needs a readable still state.
- Truth: every claim within `README.md` and `docs/guide.md`. Agent-tab text follows the
  skill's cards (`src/genmaster/skills/genmaster/references/conversation.md`, `intake.md`,
  `send.md`, `stages.md`, `recovery.md`, `handback.md`) and is labelled illustrative.
  Terminal text is transcribed from real GenMaster output, never invented. Data is labelled
  invented with scripted answers. No testimonials, counts, benchmarks or prices.
- No paid model calls. Survey-coding terminal output needs new invented demo data (survey
  CSV, codebook, scripted answers) and support in the local demo server (`demo/server.py`
  only answers the caffeine abstracts today), or the fake provider in
  `tests/e2e/fake_provider.py`. The owner previously accepted the terminal being mimicked in
  HTML, provided the content is transcribed from real runs.
- Owner's taste: no dot-separated chips, kickers or eyebrows, decorative section numbers,
  italic accent words, small tracked caps labels, or monospace used as decoration. Keep
  "pilot" a clause, never a headline. British spelling.
- Do not edit runtime code, the CLI, the packaged skill, `README.md` or `docs/` (other than
  this spec) without the owner's approval. No commits, pushes or deployment without approval.

## Sources

- `PRODUCT.md`, `DESIGN.md`, `.impeccable/surfaces/site-index-html.md` (the current page's
  direction, to be replaced), `README.md`, `docs/guide.md`, `docs/for-agents.md`.
- The packaged skill and references above, for agent wording and the consent rules.
- Real CLI output for the caffeine example, captured 21 December 2026, is transcribed in
  `site/index.html` (terminal tabs); `demo/README.md` explains the local demo server.
- Impeccable is installed and governs design work and `DESIGN.md` here.

## First deliverable

Two or three animated prototypes, each a single self-contained HTML file, covering the hero
example, the walkthrough animation and one function tab, so the owner can compare treatments
of the setup step and the overall motion. Open them for the owner and ask which direction to
build. Verify each in a browser at desktop and mobile widths before showing it.

## Handoff after the first round of prototypes (21 December 2026)

Read this section with a cold eye. The first prototypes drifted in a direction the owner
did not want, and the owner's main concern is the drift, not any single detail.

### The owner's concern

The site is for people who already have a job shaped like "the same LLM task for every
row". It shows what GenMaster does for them: their table gains answer columns, with
control over what is sent. It is not there to teach how a batch LLM call works.

The prototypes over-educated and over-complicated. Prototype C's hero stages GenMaster
building a request, calling an API, checking the reply and saving a result, with a token
travelling to a provider box. That is a lesson in plumbing the visitor did not ask for,
and the owner doubts that explaining "a batch task means an API call per row" is within
the site's remit. The owner also found the first copy opaque ("One request per row",
"Instructions, the same for every row") and padded with the habits of generated copy.
Reaching for such words is the warning sign. Write the plain sentence a colleague would
say, and cut anything that explains the technology rather than the user's benefit.

Before building anything, test each element against one question: does it help a visitor
with this job see what they get and what stays in their control? If it explains how LLMs
or APIs work, remove it.

### What the owner said about the prototypes

- Prototype C's idea, blocks that each say what they are and where they live (the user's
  data file, what GenMaster does, the agent chat, the terminal), is right.
- The animation logic is mostly right, but the hero is too detailed. The hero gives the
  intuitive picture: rows go in and the answer columns fill. The detailed GenMaster steps
  belong to the step-by-step walkthrough.
- Whether a visitor needs to know that rows go to a model provider is the open question.
  One plain sentence about it is warranted, because what leaves the machine and what it
  costs is the product's honesty. API vocabulary in the hero is not. Test this with the owner.
- Keep the copy short. The owner suggested checking how comparable products introduce
  themselves. The first round looked at `llm` (Datasette), csv-prompt, Clay and the OpenAI
  Batch API: they state what the tool does in one sentence, then show a command or a
  result.
- No local server address anywhere. No repeated "illustrative" labels: one line near the
  foot is enough.

### State of the prototypes

Files are in `prototypes/site-redesign/`: `a-instruction-card.html`,
`b-column-heading.html` and `c-request-per-row.html`. The build sources are in
`prototypes/site-redesign/src/` (`build.py` writes the three single files; `cap.py` takes
real-time screenshots through headless Chrome; scripted survey data and answers are in
`src/data/`, with a scratch copy of the demo server that answers the survey). Only C
received the second round (labelled blocks, plainer copy, no local address). A and B still
hold round-one content.

The terminal text in C comes from real GenMaster 0.2.0 runs against `src/data/server.py`,
captured 21 December 2026. The agent text follows the skill's cards. Survey answers are
invented and the codes scripted.

### Known rough details

- In C's hero the GenMaster block is mostly empty at the start of the loop; the "request"
  token overlaps the "API call" label and count; the "Build request" stage label wraps.
- The function tab repeats the hero's diagram.
- The walkthrough caption for the send step still says "one request per row".
- Not done: Impeccable's finish and motion reviews; Safari, Firefox, keyboard and screen
  reader checks; the four placeholder tabs (describe the task, try versions on the same
  rows, run the rest and recover, export).
- The demos are drawn by script, so a page without JavaScript shows empty stages. The
  real build needs static HTML and still states.

### Still needing the owner

- Wording: the headline "Run an LLM task over every row of a table", the lead, and the
  tab names. The first round replaced "batch" and "safe" with plainer words.
- Whether the visual world beyond the palette and logo survives. The prototypes dropped the
  stacked sheets and folder tabs of the earlier page.
- Approval before editing `demo/server.py` (survey support) and `docs/for-agents.md` (the
  explain-first sentence).
- No commits, pushes or deployment without approval.
