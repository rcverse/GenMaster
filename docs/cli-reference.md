# CLI reference

The reference is divided by what you want to look up. This page keeps the addresses that older
links and messages point to, and says where each subject is covered.

## Command map

Every command, with its options, defaults and effects:

| Commands | Page |
|---|---|
| `setup`, `workspace`, `skill` and the global options | [`genmaster setup`, `workspace` and `skill`](commands/workspace.md) |
| `project create`, `list`, `show`, `update`, `configure`, `reset`, `remove` | [`genmaster project`](commands/project.md) |
| `recipe create`, `list`, `show`, `update`, `duplicate`, `configure` | [`genmaster recipe`](commands/recipe.md) |
| `sample-set create`, `list`, `show`, and `sample run`, `compare` | [`genmaster sample`](commands/sample.md) |
| `run start`, `one-shot`, `apply`, `list`, `status`, `inspect`, `resume`, `stop`, `label`, `accept`, `skip`, `resolve`, `export`, `batch-collect` | [`genmaster run`](commands/run.md) |

[All commands](reference/commands.md) has them in one table. `genmaster COMMAND --help` prints the
same options in the terminal.

### Why the names differ

`run start --recipe` chooses a recipe that exists. `run one-shot --recipe-name` names the recipe it
is about to create. See [`run one-shot`](commands/run.md#genmaster-run-one-shot).

## Atomic and guided commands

`setup`, `project configure`, `recipe configure` and `run resolve` ask questions and need a
terminal. Every other command takes its values as options, so a script or an agent can run it. See
[Run it from a script](how-to/scripts.md).

### Saved previews and plan application

`--dry-run` saves a preview, and `run apply --id <plan-id>` runs it once. See [Try a few
rows](how-to/try.md), [`run apply`](commands/run.md#genmaster-run-apply) and [Files and run
records](reference/files.md).

### Operating runs

Watching, stopping and resuming runs are covered in [Run the rest](how-to/run.md), and labelling in
[Try a few rows](how-to/try.md). Exporting is covered in [Export the responses](how-to/export.md).

### API keys

A recipe names the variable that holds its key with `--api-key-env`. GenMaster reads that variable
from the project's `.env` first, then the process environment. The usual names are `GEMINI_API_KEY`
and `OPENAI_API_KEY`. See [Connect a model](how-to/provider.md).

### Sample runs

See [Compare recipes](how-to/compare.md) and [`genmaster sample`](commands/sample.md).

## Agent skill

`genmaster skill --print` prints the operating instructions for coding agents, and `genmaster
skill` installs them. See [`genmaster skill`](commands/workspace.md#genmaster-skill) and [Work
with a coding agent](how-to/agent.md).

## Run evidence

Everything a run writes to disk is described in [Files and run records](reference/files.md).

## Generation parameter contract

Which settings each API format accepts, the request field each one becomes, and how to pass
extra settings through `generation.extra_body`: see [Connect a model](how-to/provider.md) and
[Settings](reference/settings.md).

### Prompt authoring

See [Write a recipe](how-to/recipe.md).

### Prompt rendering

See [What the model receives](how-to/recipe.md#what-the-model-receives).

### Schema delivery modes

See [Get structured output](how-to/structured-answers.md).

### Per-row recipes

See [Choose the recipe for each row](how-to/per-row.md#choose-the-recipe-for-each-row).

### Per-row extra settings

See [Change provider settings for one row](how-to/per-row.md#change-provider-settings-for-one-row).

## Job status and dispatch ownership

Every status, what is retried automatically and what counts as possibly billed: see
[Statuses and retries](reference/statuses.md).

## Resume selection and creation identity

Which rows each resume option selects: see [Statuses and retries](reference/statuses.md). How to
decide what to do with them: see [Deal with failed rows](how-to/failures.md).

## Batch advancement and waiting

See [Use Gemini batch](how-to/batch.md).

## Output formats

JSON Lines records, error codes and the layout of exports: see [Output and exit
statuses](reference/output.md).

## Exit status

`0` means the command did what it was asked, even if some rows failed. `1` means the command
failed. `2` means the command was typed wrongly. See [Output and exit
statuses](reference/output.md#exit-statuses).
