# Glossary

The words these pages use, with one meaning each.

| Word | Meaning |
|---|---|
| Answer | What the model returned for one row. |
| API format | The kind of request GenMaster sends: `gemini`, `openai-responses` or `openai-chat`. See [Connect a provider](../how-to/provider.md). |
| Apply | To run a saved preview, with `run apply --id ID`. |
| Approve | To decide that a preview may be sent and paid for. A person does this. |
| Attempt | One try at a job, with its request, answer and checks. It is never changed afterwards. |
| Attachment | A file named in a row and sent with it, such as a PDF or an image. |
| Automatic retry | A repeat that GenMaster makes by itself inside one attempt. See [Statuses and retries](statuses.md). |
| Column | A column of your CSV. A recipe lists the ones to send. |
| Endpoint | The address requests go to. A recipe's base URL changes it. |
| Extras | Provider settings that GenMaster passes on as you wrote them, under `generation.extra_body`. |
| Freeze | To copy the recipe and rows into a run, so that later edits do not affect it. |
| Gemini batch | Google's service for many requests that do not need an immediate answer. See [Use Gemini batch](../how-to/batch.md). |
| Instructions | The file that says what to do with every row. |
| Job | One row's work inside a run, with a number such as `0004`. |
| Label | A short name you give a run. |
| Pending | Not sent yet. |
| Plan ID | The ID a saved preview prints. |
| Possibly billed | Sent, or perhaps sent, so the provider may have charged for it. |
| Preview | What `--dry-run` shows and saves. Nothing is sent. |
| Production run | A run made by `run start` or `run one-shot`. |
| Project | One copy of your data, with its recipes, key and runs. |
| Prompt | All the text sent for one row: the instructions and the row's columns. |
| Provider | The company or server that runs the model. |
| Recipe | A saved setup: the prompt, the columns to send, the model and how to run it. |
| Resume | To send more of the rows of an existing run. |
| Row | One line of your CSV. Each thing you want processed is one row. |
| Run | One execution of a recipe over the rows, with frozen copies of both. |
| Sample run | A trial run of one or more recipes over a sample set. |
| Sample set | A fixed selection of rows. |
| Schema | A JSON Schema file that says what a structured answer must contain. |
| Skill | The operating instructions for coding agents that come with GenMaster. |
| Stand-in | A local server that gives scripted answers. The examples in these pages were recorded with one. |
| Structured answer | An answer that is a JSON object and has been checked against the schema. |
| Workspace | The `genmaster` folder that holds your projects. |
