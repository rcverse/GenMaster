# Public communication for GenMaster

Started 14 December 2026. Richard approved a complete, locally reviewable first edition
on 20 December 2026. Keep this working spec through review. Retire it under AGENTS.md
when the work lands.

## Local review, 20 December 2026

First edition prepared in the working tree. Start with [README](../../../README.md),
[guide](../../guide.md), [tutorial](../../tutorial.md) and [interactive site](../../../site/index.html).
[Desktop](../../../design/desktop.png) and [mobile](../../../design/mobile.png) previews
show the initial state. The [identity study](../../../design/identity.md) holds the banner
brief, wordmark, colour comparison and provisional compositions.

The local 0.2.0 rehearsal completed four items and resumed eight pending ones.
Both the tutorial export and sample workbook matched all twelve source records and scripted
answers. The separate interrupted run dispatched each ID exactly once. Browser checks
covered five widths from 320 to 1440 pixels and keyboard navigation. The full suite passed
with 2,398 tests and one live test skipped in a colour-capable terminal. After final copy
edits 82 targeted tests passed. Ruff, Pyright and actionlint passed.

Review the website headline and agent excerpts, ruri versus cobalt, Inter and the use of
scripted answers before publication. Richard owns banner artwork. The README keeps
a text heading until a release can supply an absolute tag-pinned image. The Pages
workflow is manual and unexecuted. Suggested commit order after approval is demo
sources and assets, documentation and tests, identity and site, then Pages workflow.
Leave the existing local render log out of the proposed commits.

## Scope of the one-off session

Work in the existing checkout. Follow AGENTS.md.
Read this spec, `demo/README.md` and `demo/agent-route.md` before implementation.
The uncommitted `demo/`, `design/` and this spec belong to this work. Preserve unrelated
changes. Complete the documentation, demos, identity and website locally, including
verification. Make reversible editorial and visual choices and flag them for review.

**No paid calls, commits, pushes, publication or deployment.** Use the local demo server
exclusively for model requests. Keep live tests disabled. No product or CLI behaviour
changes, dependency changes, branch changes or release actions. Leave the real banner
generation, final design approval and Pages settings to Richard. Prepare a Pages workflow
for review only. Do not enable or trigger it.

## Agreed direction

**Task-led in the promise, agent-led in the demonstration.** People who write scripts
want to avoid rebuilding the same pipeline. People who cannot write them want to describe
the work and stay in control. Give both a first-class route in.

Answer the question “Why wouldn't I just ask my agent to do it directly?” An agent can
screen a few papers or write its own script. The skill helps the user and agent settle
instructions, output, acceptance criteria and permission to send. The CLI implements
preview, comparison, execution, validation and per-item recovery, with records on disk
that outlast the conversation. Show what these do for a user. Avoid claims of uniqueness,
guaranteed accuracy or blanket protection against duplicate billing.

Use one story throughout. Does caffeine improve cognitive performance in adults?
Use the twelve invented abstracts in `demo/data/abstracts.csv`, the screening instructions
in `demo/prompts/screen-v2.txt` and `demo/schema.json` for decision (include, exclude,
maybe) and reason. Use the scripted answers in `demo/answers.jsonl` for this edition,
clearly labelled. Keep their provenance. Publication of recorded model answers remains
an owner decision.

- **README.** Introduce the Python package in plain, technically credible language.
  Use the draft below. Preserve the agreed opening, with the skill and CLI each explaining
  their value. No slogan, separate sales pitch, long recording or chat walkthrough. Give a
  compact example, agent first, direct CLI access, practical limits and a documentation map.
  Keep the copyable prompt strictly about installation and onboarding. Introduce the
  caffeine task separately after setup.
- **Guide.** Explain behaviour, choices and limits in detail.
- **Tutorial.** Teach the complete worked example with real commands and downloadable files.
- **Website.** Let visitors see what working with an agent feels like and choose how to
  start. Use the same facts and story as the README with a separate headline and visual
  treatment. The site must stay within the product claims supported by the documentation.

## Deliverables and checks

1. **Documentation.** Finalise `README.md`, write `docs/guide.md` and `docs/tutorial.md`.
   Check the current README section by section before moving detail. Preserve its product
   commitments and reconcile with `docs/cli-reference.md` and the packaged skill. Cover
   provider and agent data flows, preview and approval, uncertain delivery and billing,
   pending versus failed work, attachment timing and the separate Gemini batch rules.
   Update `AGENTS.md` to assign product truth to README plus guide, and sync `llms.txt`.
   Move relevant pinned wording checks to the guide and preserve the executed walkthrough.
   Verify the examples through the real CLI against the local demo. A short preview
   command in the README and the exact example layout are editorial choices for review.
2. **Demonstrations.** Provide the CSV, prompts, schema and verified workbook alongside
   the example. Show the input, natural-language instructions and resulting table outside
   the terminal. Make short, independent CLI clips for the guide and tutorial. Suggested
   cuts are guided setup (10–15s), preview (6–8s), progress (8–10s), comparing prompts
   on the same sample and recovery (10–15s each). Favour readable pauses over duration
   targets. Capture stills for trying a few items or two versions, inspecting the preview
   and resuming without resending finished items. Prepare assets under `docs/assets/`.
   Check workbook IDs, all twelve answers and source columns against the fixtures.
3. **Agent experience.** Revise `demo/agent-route.md` and implement a generic agent
   window on the website with selectively presented, clearly labelled illustrative
   excerpts. Show the skill being read and the decisions it guides. Check headings,
   approval boundaries and sequence against the packaged skill references. One suggested
   sequence shows criteria agreed, four pilot requests approved, an answer reviewed,
   then a separate preview and approval for eight pending items and a twelve-item
   workbook. Continuing the same run assumes unchanged instructions and settings.
   The fourth paper's p-value could illustrate the distinction between eligibility and
   significance. This dialogue is a proposal. Keep excerpts easy to read at the visitor's
   pace. Never represent them as a recording.
4. **Identity.** Develop direction A, the 3×3 grid with a filled final column, from
   `design/identity-sketches/a-grid.png` and `make_sheets.py` in that folder. Hand-build
   SVG and favicon variants, check at 16 px, compare ruri with the sketch's cobalt and
   choose a provisional blue. Propose an open-licence grotesk wordmark with JetBrains
   Mono for code. Prepare header, social card and backdrop compositions and a prompt for
   Richard to generate the banner artwork without lettering. Add the wordmark separately.
   Use a locally reviewable composition while awaiting artwork. Fix the existing line
   lengths in `design/terminal-palette/make_swatches.py`.
5. **Website.** Build responsive, accessible static HTML and CSS in `site/`, with no
   build step. Show the before-and-after, agent experience, execution evidence and two
   ways in. Check desktop and mobile layouts and links locally. Prepare the GitHub Pages
   workflow for review. Leave deployment and Pages configuration to Richard.
6. **Handover.** Check links, actual rendered assets, documentation consistency and
   the diff including untracked files. Follow AGENTS.md verification gates, including
   pytest, Ruff and Pyright for test changes. Keep local links usable. For publication
   PyPI needs absolute README image URLs pinned to a release containing the assets.
   Flag that release step rather than inventing a tag. Report local review links,
   verification results, any concrete gaps, provisional choices and a proposed commit
   sequence. Leave all work uncommitted.

## Recording evidence and practical notes

- The approved guided setup, schema and all-twelve CLI sequence exists in
  `demo/tapes/hero.tape`. The light cut runs 46.24 seconds. It is source material
  for shorter clips. The earlier dark render has different pacing and colour settings.
  Light uses kinari `#F7F5EE` and ruri `#1E50A2`. Preserve native CLI colours.
  `demo/render.sh` clears inherited `NO_COLOR` and supplies a truecolour terminal.
  Some labels and selections look faint. Leave the CLI itself untouched.
- Use VHS 2.0.0 and `demo/render.sh [hero compare safety]` with `DEMO_THEME=light`
  and `GENMASTER_BIN` pointing to the verified released package. The prior session used
  the 0.2.0 PyPI wheel via `/tmp/hero-release.Ztp7xr/genmaster-cli`. Check availability
  and version. The executable on PATH was older. Consult the packaged operator skill
  before CLI work. Verify loopback and dummy credentials before any demo dispatch.
- `demo/out/` is ignored. The renderer recreates `/tmp/caffeine-review`. Check it
  contains disposable demo files before running. Work outside the checkout to avoid
  workspace discovery matching the repository name. The macOS prompt hook uses
  `pbcopy` for the preview ID. See `demo/README.md` for prerequisites. VHS starts
  zsh without startup files. Source `tapes/open.tape` and finish with
  `tapes/close.tape`. Use `command ls` because the owner's shell aliases `ls`.

## Latest README draft for implementation

The following is the draft Richard reviewed. Its opening and onboarding-only prompt
are agreed. The rest is the starting point for a tight final edit. The guide and
tutorial links anticipate the files above.

````markdown
# GenMaster

GenMaster is a Python CLI with a built-in skill for coding agents. It helps you run the same LLM task across hundreds or thousands of items without writing a new processing script for every task.

Use it to screen research papers, code survey responses, classify support tickets or extract information from documents. Bring your own API key for Gemini, OpenAI or a compatible endpoint, and export the results to Excel, CSV or JSONL.

**The [agent skill](https://github.com/rcverse/GenMaster/tree/main/src/genmaster/skills/genmaster)** lets you work in natural language. Describe what you want to accomplish, and your agent helps you develop the instructions, define the output format, test them on real examples and review the answers with you. It asks before reading your data and before spending on API requests.

**The CLI** provides a reusable execution pipeline. Preview what will be sent, compare prompts or models on the same sample, and process items concurrently. GenMaster validates structured answers, retries eligible failures automatically and records every attempt. You can inspect individual requests and responses, decide how to handle failed items, and resume interrupted runs without resending completed work.

[Get started with your coding agent](#with-a-coding-agent) · [Use the CLI directly](#from-the-terminal) · [Tutorial](docs/tutorial.md) · [User guide](docs/guide.md)

## Example

Suppose you have a spreadsheet of research abstracts and want to screen them for a systematic review.

**Your instructions**

> Screen each study for a systematic review of caffeine and cognitive performance in adults.
>
> Include only primary studies of human adults that compare caffeine with a control and measure a cognitive outcome. Exclude animal studies, reviews, corrections, studies of one person, and studies whose outcome is not cognition.
>
> Decide include, exclude or maybe, and give a reason of at most eight words. Answer maybe when the abstract alone cannot settle it.

**Your results**

GenMaster sends each title and abstract independently to your chosen model and adds two columns to your spreadsheet.

| Title | Decision | Reason |
|---|---|---|
| Caffeine and working memory: an RCT | include | Adult RCT with placebo. |
| Coffee and a PhD: a seven-year self-study (n = 1) | exclude | A study of one person. |
| Espresso and maze performance in rats | exclude | Animal study. |
| Caffeine and reaction time (p = 0.051) | include | Adult trial with placebo. |

*Invented abstracts and illustrative answers. Original IDs and abstract text omitted for brevity.*

[Follow the complete example, from source data to exported workbook →](docs/tutorial.md)

## Getting started

### With a coding agent

Copy this instruction into a coding agent that can work with local files and run terminal commands.

```text
Read https://github.com/rcverse/GenMaster/blob/main/docs/for-agents.md
and help me install and set up GenMaster.
```

Your agent will read the skill and walk you through installation and setup. Once you're ready, describe your task in ordinary language.

### From the terminal

Requires Python 3.12+ on macOS, Linux or Windows with WSL.

Install with [uv](https://docs.astral.sh/uv/):

```bash
uv tool install genmaster
```

Or use `pipx install genmaster` or `pip install genmaster`.

Start in a new folder containing your data and instructions, then launch guided setup:

```bash
genmaster setup
```

To explore the available commands:

```bash
genmaster --help
```

## What it supports

| | |
|---|---|
| Input | CSV files, folders and file attachments, including PDFs, images and audio |
| API formats | Gemini, OpenAI Responses and OpenAI Chat Completions, including compatible endpoints |
| Answers | Free text or structured output validated against a JSON schema |
| Execution | Concurrent requests and asynchronous Gemini batch processing |
| Export | Excel (`.xlsx`), CSV and JSONL |

GenMaster works best when each item can be processed independently. Tasks that require reasoning across an entire collection, such as identifying shared themes across interviews or finding duplicate records, need a different approach.

## Data and costs

GenMaster runs locally. Your workspace holds your source data, instructions, settings and execution records. You can return to it from another agent conversation or directly from the terminal.

You pay your model provider directly. The selected data and instructions are sent to that provider. If you use a coding agent, anything it reads may also go to its own model provider.

Never paste an API key into a chat. Enter it through GenMaster's terminal prompts or configure it through an environment variable.

## Documentation

- [Tutorial](docs/tutorial.md) — screen twelve research abstracts from start to finish.
- [User guide](docs/guide.md) — prepare data, configure models, compare approaches, manage runs and recover from failures.
- [CLI reference](docs/cli-reference.md) — commands, configuration, output formats and execution records.
- [For coding agents](docs/for-agents.md) — entry point for agents operating GenMaster on your behalf.

## Development

```bash
uv sync
uv run pytest
uv run ruff check
uv run pyright
```

The default test suite makes no paid model calls. See [AGENTS.md](AGENTS.md) for development guidelines.

Released under the [MIT licence](LICENSE).
````
