# GenMaster documentation

GenMaster runs the same task on every row of your data with a language model, one request for each
row, and puts the responses back beside the rows. People use it to screen papers, code survey
answers, sort support tickets and pull facts out of documents.

## The job in six steps

Every job goes through the same steps, in this order. Each step has one main command and leaves you
with one thing.

| Step | Main command | What you have afterwards |
|---|---|---|
| [1. Bring your data](how-to/data.md) | [`project create`](commands/project.md#genmaster-project-create) | A project: your data, copied in. |
| [2. Write a recipe](how-to/recipe.md) | [`recipe create`](commands/recipe.md#genmaster-recipe-create) | A recipe: the prompt, the columns to send, the model and its settings. |
| [3. Connect a model](how-to/provider.md) | [`project configure`](commands/project.md#genmaster-project-configure) | A key that the recipe can use. |
| [4. Try a few rows](how-to/try.md) | [`run start --dry-run`](commands/run.md#genmaster-run-start), then [`run apply`](commands/run.md#genmaster-run-apply) | A run with a few responses, which you have read. |
| [5. Run the rest](how-to/run.md) | [`run resume --dry-run`](commands/run.md#genmaster-run-resume), then [`run apply`](commands/run.md#genmaster-run-apply) | The same run, complete. |
| [6. Export the responses](how-to/export.md) | [`run export`](commands/run.md#genmaster-run-export) | A file with the responses beside your rows. |

Type `genmaster` before each command. [`genmaster setup`](commands/workspace.md#genmaster-setup)
asks six questions, does steps 1 to 3 for you and previews step 4. `--dry-run` shows a preview, and `run apply` sends
it.

**Nothing is sent until you approve it.** Before a command sends any rows, a preview shows which
rows and columns would go, and to which service. The preview sends nothing and costs nothing.

**Every row you send is recorded.** The request, the response and any failure stay in plain files on
your own disk.

## Start here

- [Install GenMaster](install.md), then follow [Your first run](tutorial.md) with your own CSV
  or Excel file (or a tiny inline snippet): try a few rows, read the responses, run the rest and
  export.
- [Work with a coding agent](how-to/agent.md) if you would rather describe the task and let an
  agent type the commands. The steps, the files and your approval stay the same.
- [How GenMaster works](concepts.md) explains projects, recipes and runs.
  [Data, cost and limits](data-and-cost.md) says what is sent, what you can be charged for and what
  GenMaster cannot do.

## Look something up

| You have | Look in |
|---|---|
| A command | [All commands](reference/commands.md) |
| An option, such as `--limit` | [All options](reference/options.md) |
| A line in `recipe.yaml` or `project.yaml` | [Settings](reference/settings.md) |
| A status, such as `failed_validation` | [Statuses and retries](reference/statuses.md) |
| An error message | [Errors and fixes](reference/errors.md) |
| A file in the `genmaster` folder | [Files and run records](reference/files.md) |
| An exit status or a JSON field | [Output and exit statuses](reference/output.md) |
| A word you do not know | [Glossary](reference/glossary.md) |

You can also type any of these into the search.

## For coding agents

An agent that runs GenMaster for someone reads the operating instructions first. They come with
the program, as `genmaster skill --print`, and [For coding agents](for-agents.md) says how to
reach them before it is installed. These pages explain the product and do not replace them.

Every page is also plain Markdown at the same address, such as `how-to/run.md` for `how-to/run/`.
[llms.txt](https://rcverse.github.io/GenMaster/llms.txt) lists them all.

## About the examples

Commands that you copy and fill in use `<angle-bracket>` placeholders such as `<project>`, `<recipe>`
and `<plan-id>` for your own values. Recorded terminal output blocks show real output captured from
a 12-row sample review of caffeine and cognitive performance against a local server that gives
scripted responses, which is why some output shows the address `127.0.0.1`. The responses say nothing
about how accurate or fast a model is. Paths in the output are shortened to `~/caffeine-review`.
