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

GenMaster sends each title and abstract independently to your chosen model. The [schema](docs/assets/schema.json) defines the two columns added to the exported workbook.

| Title | Decision | Reason |
|---|---|---|
| Caffeine and working memory: an RCT | include | Adult RCT with placebo. |
| Coffee and a PhD: a seven-year self-study (n = 1) | exclude | A study of one person. |
| Espresso and maze performance in rats | exclude | Animal study. |
| Caffeine and reaction time (p = 0.051) | include | Adult trial with placebo. |

*Invented abstracts and scripted answers. Original IDs and abstract text omitted for brevity.*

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

For a project named `review` and a recipe named `v2`, preview the first four items without sending anything:

```bash
genmaster run start review --recipe v2 --limit 4 --dry-run
```

## What it supports

| Feature | Options |
|---|---|
| Input | CSV files, folders and file attachments, including PDFs, images and audio |
| API formats | Gemini, OpenAI Responses and OpenAI Chat Completions, including compatible endpoints |
| Answers | Free text or structured output validated against a JSON schema |
| Execution | Concurrent requests and asynchronous Gemini batch processing |
| Export | Excel (`.xlsx`), CSV and JSONL |

GenMaster works best when each item can be processed independently. Tasks that require reasoning across an entire collection, such as identifying shared themes across interviews or finding duplicate records, need a different approach.

## Data and costs

GenMaster runs locally. Your workspace holds a copy of your CSV, instructions, settings and execution records. You can return to it from another agent conversation or directly from the terminal.

You pay your model provider directly. The selected data and instructions are sent to that provider. If you use a coding agent, anything it reads may also go to its own model provider.

Keep your workspace private. Never paste an API key into a chat. Enter it through GenMaster's terminal prompts or configure it through an environment variable.

## Documentation

- [Tutorial](docs/tutorial.md) — screen twelve research abstracts from start to finish.
- [User guide](docs/guide.md) — prepare data, configure models, compare approaches, manage runs and recover from failures.
- [CLI reference](docs/cli-reference.md) — commands, configuration, output formats and execution records.
- [For coding agents](docs/for-agents.md) — entry point for agents operating GenMaster on your behalf.

## Development

From a checkout:

```bash
uv sync
uv run pytest
uv run ruff check
uv run pyright
```

The default test suite makes no paid model calls. See [AGENTS.md](AGENTS.md) for development guidelines.

Released under the [MIT licence](LICENSE).
