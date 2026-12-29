# Errors and fixes

Find the message you got, by the stage where you met it, with its cause and what to do. Search
the page for a few words of the message. `<name>`, `<project>`, `<run>` and similar stand for your
own values. Messages that say all there is to say are not listed.

> [!IMPORTANT]
> After an unclear failure in a command that sends data, do not run it again straight away.
> Run `genmaster run list <project>` first, and look at what was sent. To see what
> a saved preview did, run `genmaster run apply --id <plan-id>` without `--yes`. If it asks
> `Apply this saved plan and send its data?`, answer no. That preview was never applied.

A command that fails exits 1, and so does sending a Gemini batch that was not accepted. A wrong
option or missing argument exits 2. A row that fails does not make the run command fail: the run
still exits 0, and the message is in
[`run inspect`](../commands/run.md#genmaster-run-inspect).

## Installing, setting up and projects

| Message | Cause | What to do |
| --- | --- | --- |
| `No such option: --workspace` | A global option came after the command. | Put it straight after `genmaster`. |
| `Permission required. Re-run with --yes.` | The command cannot ask you, so it needs the option. | Read what it would do, then add the option. |
| `Permission required. Re-run with --force.` | The command cannot ask you, so it needs the option. | Read what it would do, then add the option. |
| `This guided command requires input.` | `--no-input` or `--output jsonl` on a guided command. | Run it in a terminal without them. |
| `This prompt needs an interactive terminal.` | Input is not a terminal. | Use a terminal, or the command's options. |
| `Storing a key needs the user's own terminal` | The key prompt cannot run here. | Run the command it prints yourself, or set the variable. See [Connect a model](../how-to/provider.md). |
| `Project '<name>' does not exist in workspace <path>.` | Wrong name or wrong workspace. | `genmaster workspace`, then `genmaster project list`. |
| `has duplicate headers` | Two columns share a name. | Rename one. |
| `Failed to read CSV file <path>: invalid UTF-8 encoding.` | The file is not UTF-8. | Save it as UTF-8. |
| `a quotation mark opens in row <n> and is never closed` | The rows after it would become one cell. | Close it, or write it twice if it is part of the text. |
| `has text after a closing quotation mark` | The cell is only partly quoted. | Quote the whole cell, and write a quotation mark inside it twice. |
| `GenMaster cannot read <name>.` | The file is not `.xlsx`, `.csv` or `.tsv`. | Save it as `.xlsx` or CSV. |
| `There is no file or folder at <path>.` | A wrong name, or another folder. | Check the path. |
| `has data in several sheets` | GenMaster does not choose between them. | Add `--sheet` with one of the names. |
| `has no data in a sheet named '<name>'` | A wrong name, or an empty sheet. | Use a name from the list in the message. |
| `has values in column X but no heading for it` | Row 1 of the sheet is empty there. | Give the column a heading, or clear it. |
| `has nothing in row 1` | The table starts lower down. | Move the headings to row 1. |
| `has a formula in cell X and no saved result for it` | The program that made the file did not calculate it. | Open the file in your spreadsheet program and save it. |
| `is formatted as a date, and its number is not one Excel can show as a date` | A number too large or below zero. | Correct the cell or its format. |
| `could not open <name> as an Excel file` | A password, a damaged file, or another kind of file with this ending. | Take off the password, or save it again as `.xlsx`. |
| `Source CSV <path> row <n> is missing a value` | A row has too few cells. | Fix the row. |
| `has extra values` | A row has too many cells. The message starts with `Source CSV`. | Fix the row. |
| `Source CSV <path> has no rows yet.` | The project was made without rows. | Add rows to its `inputs/source.csv`. |
| `is not valid YAML at line <n>` | A hand edit broke the syntax of the file named in the message. | Fix that line. |
| `has a setting GenMaster cannot use` | A hand edit gave a setting a value it cannot take. | Correct the setting the message names. |
| `Unexpected error: [Errno 20] Not a directory` | `--workspace` points inside a file. | Give a folder. |
| `Installing would replace a skill that differs from this version` | The installed skill is another version or was changed. | See [`genmaster skill`](../commands/workspace.md#genmaster-skill) before adding `--force`. |
| `Could not install the skill at` | GenMaster cannot write to that folder. | Give it a folder it can write, or let the agent read the skill with `genmaster skill --print`. |
| `A folder named <name> is already here, and this disk does not tell that name from` | On most Macs, `GenMaster` and `genmaster` are one folder. | Name another place with `--workspace <path>`. |
| `Too many levels of symbolic links` when an agent opens the skill | GenMaster 0.2.0 saved it where one skills folder links to the other. | Run `genmaster skill --yes` again. |

## Recipes

| Message | Cause | What to do |
| --- | --- | --- |
| `Columns to send are missing from the source CSV` | A column name does not match. | Use a name from the list in the message. |
| `'utf-8' codec can't decode` | A prompt file is not UTF-8. The message does not name it. | Save your prompt files as UTF-8. |
| `validation error for RecipeGenerationConfig` | A number is out of range or a value is empty. | Fix the setting named below that line. |
| `Unknown generation key(s)` | A hand edit added a setting GenMaster does not know. | Fix `recipe.yaml`. |
| `Unknown section(s)` | A hand edit added a section GenMaster does not know. | Fix `recipe.yaml`. |
| `moved to generation.extra_body` | A setting written under `generation` belongs under `extra_body`. | Move it there. |
| `api_format 'openai' was renamed to 'openai-responses'.` | An old name in a recipe. | Change it in `recipe.yaml`, or choose `openai-chat` if your endpoint needs that. |
| `is refused for api_format` | The API format has no such setting. | Clear the setting, or change format. |
| `Changing API format requires an explicit choice` | Saved key variable or endpoint may belong to the old format. | Give `--api-key-env`, and `--base-url` or `--clear-base-url`, with the change. |
| `generation.api_key_env is required` | The recipe names no key variable, and its address is not on this computer. | Add `--api-key-env <name>`. |
| `Custom base_url must be an absolute HTTPS URL` | Plain HTTP is allowed only for this computer. | Use the HTTPS address. |
| `must use HTTPS` | Plain HTTP is allowed only for this computer. | Use the HTTPS address. |
| `extra_body keys colliding with parameters` | An extra setting repeats something GenMaster sets itself. | Remove that key. |

A change of format needs the key variable even if you keep the same one:

```bash
genmaster recipe update <project> <recipe> --api-format <format> --model <model> \
  --api-key-env <env-var>
```

For settings, extra ones included, see [Connect a model](../how-to/provider.md) and
[Settings](settings.md). For schema messages, see
[Get structured output](../how-to/structured-answers.md).

## Preview and apply

Nothing has been sent when you see these.

| Message | Cause | What to do |
| --- | --- | --- |
| `No recipes exist yet.` | The project has no recipe. | Make one with `genmaster recipe create` or `genmaster recipe configure`. |
| `Recipe '<name>' does not exist.` | Wrong name. | `genmaster recipe list <project>` |
| `Cannot start a run: <env-var> is not set` | No key for this recipe. | Set the variable, or `genmaster project configure <project> --section api-key`. |
| `Cannot resume jobs: <env-var> is not set` | No key for this recipe. | Set the variable, or `genmaster project configure <project> --section api-key`. |
| `Multiple sample sets exist; choose one explicitly.` | No default sample set. | Add `--sample-set <name>`. |
| `Sample set '<name>' no longer matches the project's data` | The data changed after the set was made. | Create a new sample set. |
| `Batch runs do not support --limit` | A batch sends every row. | Drop `--limit`, or run without `--batch`. |
| `Batch runs require the gemini API format` | The recipe that the rows use, which the message names, has another format. | Run without `--batch`. |
| `Batch runs cannot carry media_resolution` | The recipe that the rows use sets it, and Gemini batch has no such setting. | Clear it, or run without `--batch`. |
| `A batch runs one recipe` | The recipe column picks several. | Run without `--batch`. |
| `Batch runs cannot carry generation.extra_body` | Gemini batch takes no extra settings. | Remove them, or run without `--batch`. |
| `extra settings per row` | Gemini batch takes no extra settings. | Remove them, or run without `--batch`. |
| `Saved plan '<plan-id>' is missing` | Wrong ID or wrong workspace. | Preview again, or give the right `--workspace`. |
| `Invalid plan ID` | The ID is not 16 characters from 0-9 and a-f. | Copy the ID that the preview printed after `--id`. |
| `Previewed intent changed; preview again with --dry-run before spending.` | Data, prompt, settings or run state changed since the preview. | Make a new preview and read it. |
| `intent changed` | Data, prompt, settings or run state changed since the preview. | Make a new preview and read it. |
| `changed after planning` | Data, prompt, settings or run state changed since the preview. | Make a new preview and read it. |
| `does not say which rows would not be sent` | The saved preview is damaged. | Make a new preview and read it. |
| `changed while this was being applied` | Another program or person saved the data or a recipe at that moment. Nothing was sent. | Make a new preview and read it. |
| `changed while this preview was being made` | Another program or person saved the data or a recipe at that moment. | Preview again. |
| `Saved preview uses` a retired format name, shape or arguments | The preview is from an older version. | Preview again. |
| `Applied plan has missing run artifacts` | The preview was applied and its run folder has since gone. | Find out what happened to the run before you send again. |
| `Plan '<plan-id>' never sent anything.` | GenMaster 0.2.0 started two runs in the same second and kept only one. | Preview again. |

## While rows are being sent

These are stored against a row. [Deal with failed rows](../how-to/failures.md) explains what to
do next, and [Statuses and retries](statuses.md) what is retried and what may be billed.

| Message | Cause | What to do |
| --- | --- | --- |
| `Provider request failed during chat completion` | The provider replied with an error, shown after `Provider message:`. | Act on that message, and on the advice `run inspect --job` adds. A 404 is usually a wrong model or address. |
| `Provider request failed during response creation` | The provider replied with an error, shown after `Provider message:`. | Act on that message, and on the advice `run inspect --job` adds. A 404 is usually a wrong model or address. |
| `Error code: 401` | With the `gemini` format, the provider refused the request. The rest of the line is the provider's own message. | Usually the key. |
| `Error code: 403` | With the `gemini` format, the provider refused the request. | Usually the key. |
| `Error code: 404` | With the `gemini` format, the provider refused the request. | Usually the model or address. |
| `Request timed out.` | No response in time. It may still be billed. | Check the endpoint. Preview a resume and read the billing count. To [wait longer](../how-to/failures.md#give-slow-rows-more-time), add `--timeout-seconds`. |
| `tried to pass this request on to` | The service redirects, or gives a link to upload to, at another address. Nothing went there. | Put the address the service itself answers at in the recipe, and [start a new run](../how-to/provider.md#get-the-address-right). |
| `Connection error.` | No usable response. | Check the endpoint. Preview a resume and read the billing count. |
| `Connection refused` | No usable response. | Check the endpoint. Preview a resume and read the billing count. |
| `timed out` | No response in time. It may still be billed. | Check the endpoint. Preview a resume and read the billing count. To [wait longer](../how-to/failures.md#give-slow-rows-more-time), add `--timeout-seconds`. |
| `Attempt has dispatch evidence but no terminal report` | The process was killed while a request was out. It may be billed. | Preview a resume. See [After a crash or a power cut](../how-to/run.md#after-a-crash-or-a-power-cut). |
| `Stopped before an automatic retry.` | You stopped the run during a wait. | Resume when ready. |
| `Provider returned an unsupported result mode` | The response was not a text response, for example a tool call. | Check the model and any extra settings. |
| `no usable text` | The response had no text. | Check the model and any extra settings. |
| `Attached source file is missing` | The file in the cell is not there. | Put the file back, then resume. |
| `The approved preview said that this row would not be sent` | What stopped the row is gone, such as a missing file that has appeared, but you approved a preview that left it out. Nothing was sent for it. | Preview a resume to send it. |
| `This row has nothing to send` | The recipe sends only files, and the row has none. | Skip the row, or add its file to the data of a new project. |
| `Attachment path must be absolute` | A relative path in a cell. | A run keeps its cells. Fix the CSV in a new project, or skip the row. |
| `named in this row does not exist in the project` | The recipe column names an unknown recipe. | Fix the CSV and start a new run, or skip the row. |
| `Extra settings column '<name>' must hold a JSON object` | A bad cell. Nothing was sent for it. | Fix the CSV and start a new run, or skip the row. |
| `Structured output is not valid JSON.` | The response arrived but did not fit. It is billed. | Resume, skip, or change the recipe and start a new run. |
| `failed schema validation` | The response arrived but did not fit. It is billed. | Resume, skip, or change the recipe and start a new run. |
| `Kill switch fired  yes` | Ten rows failed in a row, so no more were started. | Read the latest error with `run inspect --job` before sending more. |
| `Execution stopped after repeated failures` | Ten rows failed in a row, so no more were started. | Read the latest error with `run inspect --job` before sending more. |

`run inspect --job` adds advice to a rejected request. `Provider refused the key` follows a 401 or
403. `Provider rejected the request` means GenMaster has nothing to add to the provider's own
message.

## Running, stopping and deciding

| Message | Cause | What to do |
| --- | --- | --- |
| `Local mutation lock is already in use` | Another command is working on the run. | Wait, or `genmaster run stop <project> <run>`. Never delete the lock file. |
| `The run lock is held by` | Another command is working on the run. | Wait, or `genmaster run stop <project> <run>`. Never delete the lock file. |
| `did not acknowledge the stop request` | The running process did not answer in time. | Press Ctrl-C in its terminal. |
| `Run '<name>' does not exist in project` | Wrong name or label. | `genmaster run list <project>` |
| `No production runs exist yet.` | The project has no run. Sample runs do not count. | Preview one with `genmaster run start <project> --dry-run`. |
| `Run label '<name>' matches multiple production runs` | The command needs one run. | Give the full run name. |
| `Multiple production runs exist` | The command needs one run. | Give the full run name. |
| `was never sent, so it has no response to show` | `run inspect --answers --job` names a row that has not gone. | Name a row that was sent. `run status` counts the others. |
| `This run's data has no column named` | `--source-column` on `run inspect` names a column the run does not have. | Use one of the names the message lists. |
| `is a sample run. Only run status and run inspect read sample runs` | Sample runs cannot be resumed, exported or changed. | Read the responses with `run inspect --answers`, or in the [comparison workbook](../how-to/compare.md#read-the-workbook). To send rows again, preview a new sample run. |
| `Run resolution requires an interactive human terminal.` | `run resolve` asks questions. | Use `run inspect`, `run resume`, `run accept` and `run skip`. |
| `Cannot select a request-failed attempt.` | There is no usable response to accept. | Resume or skip the row. |
| `Cannot select a cancelled attempt` | There is no usable response to accept. | Resume or skip the row. |
| `Cannot select a failed-validation attempt without an export payload.` | Structured output that failed its check cannot be accepted. | Resume, skip, or change the recipe. |
| `Selecting a failed-validation attempt requires an override reason.` | No reason given. | Add `--reason`. |
| `was frozen under parameter contract` | The run was made by an older version with different request rules. | Start a new run from the recipe. The old run can still be read and exported. |

## Exporting, comparing and batch

| Message | Cause | What to do |
| --- | --- | --- |
| `Partial export detected` | Rows are pending or failed. | Finish them, or run the command it prints, which adds `--allow-partial`. |
| `name both a source column and a generated column` | A response property has the name of one of your columns. | Leave one of them out with `--source-column` or `--generated-column`. `--display-name` does not help. See [Export the responses](../how-to/export.md). |
| `Unknown source columns` | An option, or a choice saved earlier, names a column this run does not have. | Give `--source-column` again with the right name. See [Export the responses](../how-to/export.md#save-your-choice). |
| `Unknown generated columns` | An option, or a choice saved earlier, names a column this run does not have. | Give `--generated-column` again with the right name. See [Export the responses](../how-to/export.md#save-your-choice). |
| `Unknown column_order entries` | `--column-order` names a column this export does not have. | Correct the name, or add the column with `--source-column` or `--generated-column`. |
| `JSONL export requires distinct output names` | Two columns would get one key. | Change `--display-name`. |
| `Compare requires at least two sample runs.` | Fewer than two `--run` options. | Name two sample runs of one sample set. |
| `must use the same` | The runs come from different sample sets or data. | Name two sample runs of one sample set. |
| `has an active or uncertain batch` | Google may still hold the rows. | `genmaster run batch-collect <project> <run>` |
| `--abandon-batch requires a batch that failed to collect` | The batch is in a state that cannot be given up. | Collect first. See [Use Gemini batch](../how-to/batch.md). |

## A damaged run

| Message | Cause | What to do |
| --- | --- | --- |
| `Run assets changed after freeze.` | A file under `frozen/` was edited. | Restore the file from a backup. Otherwise start a new run. `run batch-collect` sends nothing until then, and the batch stays with Google. |
| `Malformed record in` | A record file is damaged before its last line. | Keep a copy of the run folder. There is no repair command. |
| `Invalid event sequence` | A record file is damaged before its last line. | Keep a copy of the run folder. There is no repair command. |
| `Missing published run.json` | The run folder is incomplete. | Keep it. Check what was sent before starting again. |
| `Unconverted directory run` | A pre-release version wrote the run. | This version cannot read it. |
