# Errors and fixes

Find the message you got, by the stage where you met it, with its cause and what to do. Search
the page for a few words of the message. `NAME`, `PROJECT`, `RUN` and similar stand for your
own values. Messages that say all there is to say are not listed.

> [!IMPORTANT]
> After an unclear failure in a command that sends data, do not run it again straight away.
> Run `genmaster run list PROJECT` first, and look at what was sent. To see what
> a saved preview did, run `genmaster run apply --id ID` without `--yes`. If it asks
> `Apply this saved plan and send its data?`, answer no. That preview was never applied.

A command that fails exits 1. A wrong option or missing argument exits 2. A row that fails
does not make the run command fail: the run still exits 0, and the message is in
[`run inspect`](../commands/run.md#genmaster-run-inspect).

## Installing, setting up and projects

| Message | Cause | What to do |
| --- | --- | --- |
| `No such option: --workspace` | A global option came after the command. | Put it straight after `genmaster`. |
| `Permission required. Re-run with --yes.` or `--force` | The command cannot ask you, so it needs the option. | Read what it would do, then add the option. |
| `This guided command requires input.` | `--no-input` or `--output jsonl` on a guided command. | Run it in a terminal without them. |
| `This prompt needs an interactive terminal.` | Input is not a terminal. | Use a terminal, or the command's options. |
| `Storing a key needs the user's own terminal` | The key prompt cannot run here. | Run the command it prints yourself, or set the variable. See [Connect a provider](../how-to/provider.md). |
| `Project 'NAME' does not exist in workspace PATH.` | Wrong name or wrong workspace. | `genmaster workspace`, then `genmaster project list`. |
| `Unexpected error: Source CSV PATH has duplicate headers` | Two columns share a name. | Rename one. |
| `Unexpected error: Failed to read CSV file PATH: invalid UTF-8 encoding.` | The file is not UTF-8. | Save it as UTF-8. |
| `Unexpected error: Source CSV PATH row N is missing a value` or `has extra values` | A row has too few or too many cells. | Fix the row. |
| `Source CSV PATH has no rows yet.` | The project was made without rows. | Add rows to its `inputs/source.csv`. |
| `Unexpected error: argument choices cannot be empty` | `project configure` was asked to change a default with no recipe or sample set to choose. | Create one first, or choose `Keep current`. |
| `Unexpected error: while parsing` | A `project.yaml` has a syntax error. | Fix the YAML. The message names the line but not the file, so check each project you edited. |
| `Unexpected error: [Errno 20] Not a directory` | `--workspace` points inside a file. | Give a folder. |
| `Installing would replace a skill that differs from this version` | The installed skill is another version or was changed. | See [`genmaster skill`](../commands/workspace.md#genmaster-skill) before adding `--force`. |
| `Too many levels of symbolic links` when an agent opens the skill | Plain `genmaster skill` ran where one skills folder links to the other. | `genmaster skill --agent agents --force --yes` |

## Recipes

| Message | Cause | What to do |
| --- | --- | --- |
| `Selected input fields are missing from the source CSV` | A column name does not match. | Use a name from the list in the message. |
| `'utf-8' codec can't decode` | A prompt file is not UTF-8. The message does not name it. | Save your prompt files as UTF-8. |
| `validation error for RecipeGenerationConfig` | A number is out of range or a value is empty. | Fix the setting named below that line. |
| `Unknown generation key(s)` or `Unknown section(s)` | A hand edit added a key GenMaster does not know. | Fix `recipe.yaml`. |
| `moved to generation.extra_body` | A setting written under `generation` belongs under `extra_body`. | Move it there. |
| `api_format 'openai' was renamed to 'openai-responses'.` | An old name in a recipe. | Change it in `recipe.yaml`, or choose `openai-chat` if your endpoint needs that. |
| `is refused for api_format` | The API format has no such setting. | Clear the setting, or change format. |
| `Changing API format requires an explicit choice` | Saved key variable or endpoint may belong to the old format. | Give `--api-key-env`, and `--base-url` or `--clear-base-url`, with the change. |
| `generation.api_key_env is required` | The recipe names no key variable. | Add `--api-key-env NAME`. |
| `Custom base_url must be an absolute HTTPS URL` or `must use HTTPS` | Plain HTTP is allowed only for this computer. | Use the HTTPS address. |
| `extra_body keys colliding with parameters` | An extra repeats something GenMaster sets itself. | Remove that key. |

A change of format needs the key variable even if you keep the same one:

```bash
genmaster recipe update PROJECT RECIPE --api-format FORMAT --model MODEL \
  --api-key-env NAME
```

For settings and extras, see [Connect a provider](../how-to/provider.md) and [Project and recipe
settings](settings.md). For schema messages, see [Get structured
answers](../how-to/structured-answers.md).

## Preview and apply

Nothing has been sent when you see these.

| Message | Cause | What to do |
| --- | --- | --- |
| `No recipes exist yet.` or `Recipe 'NAME' does not exist.` | Wrong name, or none made. | `genmaster recipe list PROJECT` |
| `Cannot start a run: VAR is not set` or `Cannot resume jobs: VAR is not set` | No key for this recipe. | Set the variable, or `genmaster project configure PROJECT --section api-key`. |
| `Multiple sample sets exist; choose one explicitly.` | No default sample set. | Add `--sample-set NAME`. |
| `Sample set no longer matches the current source CSV.` | The data changed after the set was made. | Create a new sample set. |
| `Batch runs do not support --limit` | A batch sends every row. | Drop `--limit`, or run without `--batch`. |
| `Batch execution requires one Gemini recipe without media_resolution.` | The recipe cannot use Gemini batch. | See [Use Gemini batch](../how-to/batch.md). |
| `Batch runs cannot carry generation.extra_body` or `per-row provider options` | Gemini batch takes no extras. | Remove them, or run without `--batch`. |
| `Saved plan 'ID' is missing` or `Invalid plan ID` | Wrong ID or wrong workspace. | Preview again, or give the right `--workspace`. |
| `Previewed intent changed; preview again with --dry-run before spending.` and other `intent changed` or `changed after planning` messages | Data, instructions, settings or run state changed since the preview. | Make a new preview and read it. |
| `Saved preview uses` a retired format name, shape or arguments | The preview is from an older version. | Preview again. |
| `Applied plan has missing run artifacts` | The preview was applied and its run folder has since gone. | Find out what happened to the run before you send again. |
| `Run 'NAME' already exists.` | Two runs of one recipe started in the same second. | Check `run list`, then preview again. |

## While rows are being sent

These are stored against a row. [Deal with failed rows](../how-to/failures.md) explains what to
do next, and [Statuses and retries](statuses.md) what is retried and what may be billed.

| Message | Cause | What to do |
| --- | --- | --- |
| `Provider request failed during chat completion` or `during response creation` | The provider answered with an error, shown after `Provider message:`. | Act on that message. A 401 is a wrong key, a 404 usually a wrong model or address. |
| `Error code: 401`, `403` or `404`, with the `gemini` format | The provider refused the request. The rest of the line is its answer. | A 401 or 403 is usually the key, a 404 the model or address. |
| `Request timed out.`, `Connection error.`, `Connection refused` or `timed out` | No usable reply. A timeout may still be billed. | Check the endpoint. Preview a resume and read the billing count. |
| `Attempt has dispatch evidence but no terminal report` | The process was killed while a request was out. It may be billed. | Preview a resume. |
| `Stopped before an automatic retry.` | You stopped the run during a wait. | Resume when ready. |
| `Provider returned an unsupported result mode` or `no usable text` | The reply was not a text answer, for example a tool call. | Check the model and any extras. |
| `Attached source file is missing` | The file in the cell is not there. | Put the file back, then resume. |
| `Attachment path must be absolute` | A relative path in a cell. | A run keeps its cells. Fix the CSV in a new project, or skip the row. |
| `named in this row does not exist in the project` | The recipe column names an unknown recipe. | Fix the CSV and start a new run, or skip the row. |
| `Provider options column 'NAME' must hold a JSON object` | A bad cell. Nothing was sent for it. | Fix the CSV and start a new run, or skip the row. |
| `Structured output is not valid JSON.` or `failed schema validation` | The answer arrived but did not fit. It is billed. | Resume, skip, or change the recipe and start a new run. |
| `Kill switch fired  yes` in the result, or `Execution stopped after repeated failures` | Ten rows failed in a row, so no more were started. | Read the latest error with `run inspect --job` before sending more. |

A rejected request shows the advice `Provider rejected the request` and asks you to correct the
configuration. The same advice appears for a wrong key, so read the provider's message first.

## Running, stopping and deciding

| Message | Cause | What to do |
| --- | --- | --- |
| `Local mutation lock is already in use` or `The run lock is held by` | Another command is working on the run. | Wait, or `genmaster run stop PROJECT RUN`. Never delete the lock file. |
| `did not acknowledge the stop request` | The running process did not answer in time. | Press Ctrl-C in its terminal. |
| `Run 'NAME' does not exist in project` or `No production runs exist yet.` | Wrong name or label. | `genmaster run list PROJECT` |
| `Run label 'NAME' matches multiple production runs` or `Multiple production runs exist` | The command needs one run. | Give the full run name. |
| `is a sample run. Only run status and run inspect read sample runs` | Sample runs cannot be resumed, exported or changed. | Preview a new sample run. |
| `Run resolution requires an interactive human terminal.` | `run resolve` asks questions. | Use `run inspect`, `run resume`, `run accept` and `run skip`. |
| `Cannot select a request-failed attempt.` or `a cancelled attempt` | There is no answer to accept. | Resume or skip the row. |
| `Cannot select an attempt on a skipped job.` | The row is skipped. | To send it again, resume with `--job` and `--rerun-resolved`. This is a new paid request. |
| `Cannot select a failed-validation attempt without an export payload.` | A structured answer that failed its check cannot be accepted. | Resume, skip, or change the recipe. |
| `Selecting a failed-validation attempt requires an override reason.` | No reason given. | Add `--reason`. |
| `was frozen under parameter contract` | The run was made by an older version with different request rules. | Start a new run from the recipe. The old run can still be read and exported. |

## Exporting, comparing and batch

| Message | Cause | What to do |
| --- | --- | --- |
| `Partial export detected` | Rows are pending or failed. | Finish them, or add `--allow-partial`. |
| `name both a source column and a generated column` | An answer property has the name of one of your columns. | Leave one of them out with `--source-column` or `--generated-column`. `--display-name` does not help. See [Export and join answers](../how-to/export.md). |
| `Unknown source columns`, `Unknown generated columns` or `Unknown column_order entries` | An option, or a choice saved earlier, names a column this run does not have. | Give the column options again, `--column-order` included. See [Export and join answers](../how-to/export.md#save-your-choice). |
| `JSONL export requires distinct output names` | Two columns would get one key. | Change `--display-name`. |
| `Compare requires at least two sample runs.` or `must use the same` | The runs cannot be compared. | Name two sample runs of one sample set. |
| `has an active or uncertain batch` | Google may still hold the rows. | `genmaster run batch-collect PROJECT RUN` |
| `--abandon-batch requires zero-match submission_unknown or collection_failed.` | The batch is in a state that cannot be given up. | Collect first. See [Use Gemini batch](../how-to/batch.md). |

## A damaged run

| Message | Cause | What to do |
| --- | --- | --- |
| `Run assets changed after freeze.` | A file under `frozen/` was edited. | Restore the file from a backup. Otherwise start a new run. |
| `Malformed record in` or `Invalid event sequence` | A record file is damaged before its last line. | Keep a copy of the run folder. There is no repair command. |
| `Missing published run.json` | The run folder is incomplete. | Keep it. Check what was sent before starting again. |
| `Unconverted directory run` | A pre-release version wrote the run. | This version cannot read it. |
| `Skip needs a job and reason.` | A row was skipped with an empty reason. | Repair it as below. |

### A run damaged by an empty skip reason

`run skip` needs a reason that is not empty. An empty one, `--reason ""`, is written to the run
and then refused every time the run is read. `run status`, `run list`, `project show` and
applying previews can all fail with `Skip needs a job and reason.`

To repair it:

1. Stop anything that is using the run.
2. Go to the run folder, `projects/PROJECT/runs/RUN` in your workspace.
3. Copy the log: `cp events.jsonl events.jsonl.backup`
4. Look at the last line: `tail -n 1 events.jsonl`
5. Continue only if it has `"event": "skipped"` and `"data": {"reason": ""}`.
6. Delete that one line.

```bash
# macOS
sed -i '' '$d' events.jsonl
# Linux
sed -i '$d' events.jsonl
```

Then run `genmaster run status PROJECT RUN`. Skip the row again with a real reason if you still
want to. If the bad line is not the last one, leave the file as it is and keep your copy.
