# All commands

Every command, in the order of the job. Each links to its full entry, with its options and an
example. For an option you have seen somewhere, look in [All options](options.md).

A command that sends data asks first, and a key pressed before the question does not answer it. `--dry-run` shows what would be sent and sends nothing.

<!-- commands -->

## Set up GenMaster

`genmaster setup` asks six questions, does steps 1 to 3 and previews step 4.

| Command | What it does | Sends rows, can cost | Changes files | In a script |
| --- | --- | --- | --- | --- |
| [`genmaster setup`](../commands/workspace.md#genmaster-setup) | Ask six questions, save a first project and preview its first five rows. | No | Yes | No |
| [`genmaster workspace`](../commands/workspace.md#genmaster-workspace) | Show which workspace commands run here would use. | No | No | Yes |
| [`genmaster skill`](../commands/workspace.md#genmaster-skill) | Install, print or remove the operating instructions for a coding agent. | No | Yes | Yes |

## 1. Bring your data

A project holds a copy of your data. See [Bring your data](../how-to/data.md).

| Command | What it does | Sends rows, can cost | Changes files | In a script |
| --- | --- | --- | --- | --- |
| [`genmaster project create`](../commands/project.md#genmaster-project-create) | Create a project with its own copy of your data. | No | Yes | Yes |
| [`genmaster project list`](../commands/project.md#genmaster-project-list) | List the projects in the workspace. | No | No | Yes |
| [`genmaster project show`](../commands/project.md#genmaster-project-show) | Show a project's settings, recipes and sample sets. | No | No | Yes |
| [`genmaster project update`](../commands/project.md#genmaster-project-update) | Change a project's defaults, export or logging settings. | No | Yes | Yes |
| [`genmaster project reset`](../commands/project.md#genmaster-project-reset) | Delete a project's runs and comparisons, after approval. | No | Yes | Yes |
| [`genmaster project remove`](../commands/project.md#genmaster-project-remove) | Delete a whole project, after approval. | No | Yes | Yes |

## 2. Write a recipe

A recipe holds the prompt, the columns to send, the model and its settings. See [Write a recipe](../how-to/recipe.md).

| Command | What it does | Sends rows, can cost | Changes files | In a script |
| --- | --- | --- | --- | --- |
| [`genmaster recipe create`](../commands/recipe.md#genmaster-recipe-create) | Save a new recipe: prompt, columns, model and settings. | No | Yes | Yes |
| [`genmaster recipe list`](../commands/recipe.md#genmaster-recipe-list) | List a project's recipes. | No | No | Yes |
| [`genmaster recipe show`](../commands/recipe.md#genmaster-recipe-show) | Show a recipe's settings and file names. | No | No | Yes |
| [`genmaster recipe update`](../commands/recipe.md#genmaster-recipe-update) | Change the settings or files of a saved recipe. | No | Yes | Yes |
| [`genmaster recipe duplicate`](../commands/recipe.md#genmaster-recipe-duplicate) | Copy a recipe under a new name. | No | Yes | Yes |
| [`genmaster recipe configure`](../commands/recipe.md#genmaster-recipe-configure) | Create or edit a recipe by answering questions. | No | Yes | No |

## 3. Connect a model

The recipe names the model. This command saves the key it needs. See [Connect a model](../how-to/provider.md).

| Command | What it does | Sends rows, can cost | Changes files | In a script |
| --- | --- | --- | --- | --- |
| [`genmaster project configure`](../commands/project.md#genmaster-project-configure) | Change one group of project settings by answering questions. | No | Yes | No |

## 4. Try a few rows

Preview, approve, then read the responses. See [Try a few rows](../how-to/try.md).

| Command | What it does | Sends rows, can cost | Changes files | In a script |
| --- | --- | --- | --- | --- |
| [`genmaster run start`](../commands/run.md#genmaster-run-start) | Start a new run: send some or all rows through a recipe. | Yes | Yes | Yes |
| [`genmaster run apply`](../commands/run.md#genmaster-run-apply) | Carry out a saved preview, exactly as it was shown. | Yes | Yes | Yes |
| [`genmaster run inspect`](../commands/run.md#genmaster-run-inspect) | Read a run's responses, or every attempt of one row. | No | No | Yes |
| [`genmaster run label`](../commands/run.md#genmaster-run-label) | Give a run a short name to use in other commands. | No | Yes | Yes |
| [`genmaster run status`](../commands/run.md#genmaster-run-status) | Show a run's state and its rows by status. | No | No | Yes |
| [`genmaster run list`](../commands/run.md#genmaster-run-list) | List a project's runs, with their state and next action. | No | No | Yes |
| [`genmaster run one-shot`](../commands/run.md#genmaster-run-one-shot) | Make a project, a recipe and a run from one table in one command. | Yes | Yes | Yes |

## 5. Run the rest

Send what is left, stop safely, and settle rows that failed. See [Run the rest](../how-to/run.md) and [Deal with failed rows](../how-to/failures.md).

| Command | What it does | Sends rows, can cost | Changes files | In a script |
| --- | --- | --- | --- | --- |
| [`genmaster run resume`](../commands/run.md#genmaster-run-resume) | Send more of an existing run: pending rows, failed rows or both. | Yes | Yes | Yes |
| [`genmaster run stop`](../commands/run.md#genmaster-run-stop) | Stop a run that another terminal is sending, without losing responses. | No | Yes | Yes |
| [`genmaster run resolve`](../commands/run.md#genmaster-run-resolve) | Work through pending and failed rows, one question at a time. | Only if you choose to send a row again | Yes | No |
| [`genmaster run accept`](../commands/run.md#genmaster-run-accept) | Choose which attempt gives a row's response. | No | Yes | Yes |
| [`genmaster run skip`](../commands/run.md#genmaster-run-skip) | Leave a row out of the run; the export keeps it without a response. | No | Yes | Yes |
| [`genmaster run batch-collect`](../commands/run.md#genmaster-run-batch-collect) | Fetch the results of a Gemini batch and save them. | No rows | Yes | Yes |

## 6. Export the responses

See [Export the responses](../how-to/export.md).

| Command | What it does | Sends rows, can cost | Changes files | In a script |
| --- | --- | --- | --- | --- |
| [`genmaster run export`](../commands/run.md#genmaster-run-export) | Write the responses beside your columns, as a workbook, CSV or JSONL. | No | Yes | Yes |

## Compare recipes on a sample

Optional, between steps 4 and 5. See [Compare recipes](../how-to/compare.md).

| Command | What it does | Sends rows, can cost | Changes files | In a script |
| --- | --- | --- | --- | --- |
| [`genmaster sample-set create`](../commands/sample.md#genmaster-sample-set-create) | Pick a fixed set of rows to try recipes on. | No | Yes | Yes |
| [`genmaster sample-set list`](../commands/sample.md#genmaster-sample-set-list) | List a project's sample sets. | No | No | Yes |
| [`genmaster sample-set show`](../commands/sample.md#genmaster-sample-set-show) | Show a sample set's size and where its files are. | No | No | Yes |
| [`genmaster sample run`](../commands/sample.md#genmaster-sample-run) | Send a sample set through one or more recipes. | Yes | Yes | Yes |
| [`genmaster sample compare`](../commands/sample.md#genmaster-sample-compare) | Build a comparison workbook from existing sample runs. | No | Yes | Yes |

<!-- /commands -->
