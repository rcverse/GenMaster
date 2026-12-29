# Glossary

The words these pages use, with one meaning each. The step numbers are those of the
[job in six steps](../index.md#the-job-in-six-steps).

| Word | Meaning |
|---|---|
| API format | The kind of request GenMaster sends: `gemini`, `openai-responses` or `openai-chat`. A recipe setting, chosen in step 2. See [Connect a model](../how-to/provider.md). |
| Apply | To carry out a saved preview, with [`run apply --id <plan-id>`](../commands/run.md#genmaster-run-apply). Steps 4 and 5. |
| Approve | To decide that a preview may be sent and paid for. A person does this, before steps 4 and 5 send anything. |
| Attachment | A file named in a row and sent with it, such as a PDF or an image. Set up in step 1, [Bring your data](../how-to/data.md). |
| Attempt | One try at a job, with its request, response and checks. It is never changed afterwards. Sending a row again in step 5 adds one. |
| Automatic retry | A repeat that GenMaster makes by itself inside one attempt, during a send. See [Statuses and retries](statuses.md). |
| Chosen response | The response GenMaster exports for a row: the one from its latest successful attempt, or the one you accepted. The export keeps a row without one, with its [status](../how-to/export.md#read-the-status-of-each-row). See [Attempts and retries](statuses.md#attempts-and-retries). |
| Column | One of the named values in your table. A recipe, written in step 2, lists the ones to send. |
| Endpoint | The web address requests go to. A recipe's base URL changes it. Steps 2 and 3. |
| Extra settings | Provider settings that GenMaster passes on as you wrote them, for the whole recipe or from a column. Step 2. See [Connect a model](../how-to/provider.md#pass-extra-settings). |
| Freeze | To copy the recipe and rows into a run, so that later edits do not affect it. Happens when a run starts, step 4. |
| Gemini batch | Google's service for many requests that can wait for their responses. An option of step 4. See [Use Gemini batch](../how-to/batch.md). |
| Job | One row's work inside a run, with a number such as `0004`. See one with [`run inspect --job`](../commands/run.md#genmaster-run-inspect). |
| Label | A short name you give a run, with [`run label`](../commands/run.md#genmaster-run-label). |
| Pending | Not sent yet, or part of a [Gemini batch](../how-to/batch.md) whose responses are not saved yet, which Google may charge for. Step 5 sends what is pending. |
| Plan ID | The code a saved preview prints, which `run apply --id` takes. |
| Possibly billed | Sent, or perhaps sent, so the provider may have charged for it. See [`run inspect --job`](../commands/run.md#genmaster-run-inspect). |
| Preview | A look at what would be sent, made with `--dry-run` and saved. Nothing is sent. Steps 4 and 5. |
| Production run | A real run over your rows, made by `run start` (steps 4 and 5) or `run one-shot`, as opposed to a sample run. Its name contains `production`. |
| Project | One copy of your data, with its recipes, key and runs. Made in step 1 by [`project create`](../commands/project.md#genmaster-project-create). |
| Prompt | The text you write that says what to do with every row, saved in the recipe. You write it in step 2. In customised mode it has two parts: a user prompt and an optional system prompt. |
| Provider | The company or server that runs the model. You connect it in step 3. |
| Recipe | A saved setup: the prompt, the columns to send, the model and how to run it. Made in step 2 by [`recipe create`](../commands/recipe.md#genmaster-recipe-create). |
| Request | Everything sent for one row: the prompt, the row's columns and any files. Read one with [`--show-row`](../how-to/try.md#see-one-finished-request). |
| Response | What the model sends back for one row. You read a few in step 4, with [`run inspect --answers`](../commands/run.md#genmaster-run-inspect). |
| Resume | To send more of the rows of an existing run. Step 5, with [`run resume`](../commands/run.md#genmaster-run-resume). |
| Row | One line of your table. Each thing you want processed is one row. Step 1. |
| Run | One execution of a recipe over the rows, with frozen copies of both. Starts in step 4. |
| Sample run | A trial of one or more recipes over a sample set, made by [`sample run`](../commands/sample.md#genmaster-sample-run) to compare them. It cannot be resumed or exported. |
| Sample set | A fixed selection of rows to try recipes on, made by [`sample-set create`](../commands/sample.md#genmaster-sample-set-create). |
| Schema | A file, in JSON Schema form, that says what structured output must contain. Part of a recipe, step 2. |
| Skill | The operating instructions for coding agents that come with GenMaster, printed by [`genmaster skill --print`](../commands/workspace.md#genmaster-skill). |
| Stand-in | A local server that gives scripted responses. The examples in these pages were recorded with one. |
| Structured output | A response that is a JSON object and has been checked against the schema. See [Get structured output](../how-to/structured-answers.md). |
| Workspace | The `genmaster` folder that holds your projects. |
