# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Anyone who needs to run the same LLM task across hundreds or thousands of independent records,
in any domain: screening research papers, coding survey responses, classifying support tickets,
extracting information from documents. No domain leads; the caffeine screening story used in
the documentation and site is an example, not a target market.

**General-purpose, with functions that come from research needs.** Researchers have to defend every
answer, so their needs decide what GenMaster learns to do next; anyone with a table can use the result. A
new function passes two tests: research needs it, and someone sorting support tickets could use it without
learning a research term.

They arrive by one of two routes, and both are first-class:

- **Script writers** who could build a processing pipeline but do not want to rebuild one for
  every task.
- **People who do not write scripts**, who describe the work to a coding agent in ordinary
  language and want to stay in control of what is sent and what it costs.

## Product Purpose

GenMaster is a Python CLI with a built-in skill for coding agents. It applies one set of
instructions to every row of an Excel or CSV file, each row on its own, through the user's own model
provider, and exports every row with its response and status to Excel, CSV or JSONL, so the results join
back to the user's data.

The skill helps the user and their agent settle the prompt, the response format, the
acceptance criteria and permission to send data or spend money. The CLI implements preview,
comparison of prompts or models on the same sample, concurrent execution, structured-output
validation and per-item recovery, with records on disk that outlast any conversation.

Success means a user gets a validated table of responses they trust, having seen what would be
sent before paying for it, without writing a new script for the task.

## Positioning

The headline is "Batch LLM jobs without writing another script". Under it stands what sets GenMaster
apart: you see what will be sent before you pay, and every row comes back with its answer or the reason
it has none.

The question the product must answer is "Why wouldn't I just ask my agent to do it directly?"
The home page and the README both answer it. An agent can screen a few papers or write a one-off
script. GenMaster adds a protocol the agent follows (agreeing criteria, piloting on a few items,
asking before reading data and before spending) and an execution layer that previews requests, records every attempt, validates
responses and resumes interrupted work without resending finished items. Show what these do for
the user; do not claim uniqueness, guaranteed accuracy or blanket protection against duplicate
billing.

## Operating Context

Users work locally in a project folder holding their data, prompt, settings and run
records, either through a coding agent that can read files and run terminal commands, or
directly in a terminal. They bring their own API key for Gemini, OpenAI or an endpoint that
documents the OpenAI Responses or Chat Completions format, and pay that provider directly. A model on
their own computer needs no key.

A newcomer starts with `genmaster setup`: six questions, a summary, and a preview of the first five
rows with the command that sends them. Setup sends nothing. Through an agent, the same six things are
agreed one at a time.
Results go back into spreadsheets and analysis tools.

Public surfaces:

- `README.md` (GitHub and PyPI): introduction, compact example, two ways to start, limits.
- `docs/concepts.md`, `docs/data-and-cost.md`, `docs/how-to/`: detailed behaviour, choices and limits.
  With the README, the product truth.
- `docs/tutorial.md`: the complete worked example with downloadable files.
- `docs/commands/`, `docs/reference/`: exact commands, settings, statuses, files, output and errors.
- `docs/for-agents.md`: entry page for a coding agent reaching the repository.
- `site/`: the website, https://rcverse.github.io/GenMaster/. It shows what a recipe is, what GenMaster
  does with one, and how to start.

## Capabilities and Constraints

- Inputs: one sheet of an `.xlsx` file or a CSV separated by commas, semicolons or tabs, optionally with
  file attachments by absolute path (PDFs, images, audio); or a folder of files, with one row for each
  file. The project keeps its own copy as a comma separated CSV.
- API formats: `gemini`, `openai-responses`, `openai-chat`. Gemini also supports asynchronous
  provider batch.
- Responses: free text, or structured output validated against a JSON schema.
- Core model terminology: Project, Recipe, Sample Set, Run, Job, Attempt.
- Requires Python 3.12+ on macOS, Linux or Windows with WSL.
- Fits only when each record can be handled alone. Not for work across records (themes,
  deduplication, synthesis, statistics), conversation between rows, tool calls, streaming,
  image or audio output, provider fallback, or cost estimates.
- Data flow must be stated honestly: selected data and the prompt go to the model provider;
  anything a coding agent reads may also go to that agent's provider. API keys are entered
  through GenMaster's terminal prompts or environment variables, never pasted into a chat.
- The website is static HTML, CSS and a small script, without dependencies. `python3 site/build.py`
  builds it into `site/public/`, filling the page with GenMaster output recorded by
  `site/record.py` and `site/save_recipes.py` against a local stand-in.
  `.github/workflows/pages.yml` publishes it when a change to it reaches `main`.
- README images must use absolute URLs pinned to a release tag so PyPI can display them.
- Every public surface stays within the claims the README and documentation support.

## Brand Commitments

The name is GenMaster. Voice, per the README: plain, technically credible language; no slogan,
no separate sales pitch.

The logo is settled: a daidai chevron beside "GenMaster" and a daidai full stop, on Deep Ai
(`site/logo.svg`, `site/wordmark.svg` and their variants). Banner artwork belongs to the owner.

## Evidence on Hand

- Twelve invented abstracts: `demo/data/abstracts.csv` (also `docs/assets/abstracts.csv`).
- Screening prompt: `demo/prompts/screen-v2.txt`. Schema: `demo/schema.json`
  (decision: include, exclude, maybe; reason).
- Scripted responses: `demo/answers.jsonl`, served by the local demo server `demo/server.py`.
- Verified sample workbook: `docs/assets/screening.xlsx`.
- CLI clips and stills: `docs/assets/` (setup, preview, progress, compare, recovery).
- Agent-dialogue proposal: `demo/agent-route.md`. Excerpts are illustrative and must never be
  presented as a recording.

Demo responses must always carry their provenance. The scripted responses are labelled as scripted.
A recorded real model run may replace them once the owner approves it, labelled as recorded.
There are no testimonials, user counts, benchmarks, pricing or case studies; do not invent any.

## Product Principles

1. **Task-led in the promise, agent-led in the demonstration.** Lead with the work the user
   wants done; show the agent experience as the way it gets done.
2. **One concrete story over feature lists.** Show value through a single before-and-after
   example with authentic, labelled demos.
3. **Control before spend.** The user sees what will be sent and approves it before anything
   costs money; surfaces should make that boundary visible.
4. **Inspectable over magical.** Records on disk, frozen runs and per-item recovery are the
   product's substance; show them rather than asserting reliability.
5. **Honest limits.** Say plainly when GenMaster is the wrong tool and what leaves the user's
   machine.
