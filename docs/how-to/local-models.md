# Use a model on your own computer

At the end GenMaster sends your rows to a model that runs on your own computer, with no key and no bill. Use
this to try GenMaster without a paid account, or for simple questions about rows you would rather not send to
a company. This page uses [Ollama](https://ollama.com). It was tried on 27 December 2026 with Ollama 0.40.26 and
the model `qwen3.5:2b`, on a Mac with 16 GB of memory.

## Get a model

1. Install Ollama from [ollama.com/download](https://ollama.com/download) and start it.
2. Download a model. This one takes 2.7 GB of disk space:

   ```bash
   ollama pull qwen3.5:2b
   ```

3. Check its name. You give GenMaster the name exactly as it is listed:

   ```bash
   ollama list
   ```

Another program works in the same way if it offers Chat Completions at an address on your computer. Only
Ollama has been tried.

## Set up GenMaster for it

Run [`genmaster setup`](../commands/workspace.md#genmaster-setup) in the folder that holds your table. At `5. Which
model?` choose `A model on this computer`, press Enter to accept Ollama's address, and type the model's name.
There is no question about a key.

To use the model for a recipe you have, or at step 2 of [Your first run](../tutorial.md), these are the settings:

```bash
genmaster recipe update review v2 --api-format openai-chat --model qwen3.5:2b \
  --base-url http://localhost:11434/v1 --api-key-env "" \
  --thinking-level none --concurrency 1
```

| Setting | Why |
| --- | --- |
| `--base-url http://localhost:11434/v1` | Ollama's address on your computer. |
| `--api-key-env ""` | The recipe names no key. GenMaster then sends none, whatever your shell holds. In `recipe create` and `run one-shot`, leave the option out. |
| `--thinking-level none` | Turns off the thinking that some models do before they answer. |
| `--concurrency 1` | One row at a time. Ollama usually answers one request and keeps the others waiting. |

The preview names the address and says that no key is needed. Recorded with Ollama:

```console
$ genmaster setup
[...]
  5 of 12 rows would be sent to localhost:11434. Nothing has been sent.

▤ Data
  Rows        the first 5 of 12, from source.csv
  Sends       columns title, abstract · no files

◉ Recipe · default
  Prompt      system_prompt.txt
  Response    structured output, checked against the schema

⇄ Model
  To          openai-chat · qwen3.5:2b · http://localhost:11434/v1
  Key         none needed for an address on this computer
  Request     reasoning_effort=none, response_format=json_schema (schema: schema.json)
[...]
  Settings    1 at a time · up to 3 retries · thinking none

✓ Saved. Nothing has been sent.
[...]
```

## What a small model is good for

A small model suits a clear question about a short text: does this row match a rule, which of these four
kinds is it. It suits trying out a prompt and learning GenMaster. It does not suit fine judgement, long
documents, or answers that you cannot check.

This is what happened with the twelve abstracts of the tutorial. It is one trial with one model, not a
measure of its quality.

- With thinking off, twelve rows took 12 seconds, and all twelve fitted the schema.
- The model answered `maybe` for nine of them. A larger model, or a reader, would settle more.
- In another trial of five rows, one reason came back empty. A small model follows the answer format less well,
  so expect more `failed_validation` rows and more answers of the right shape that say nothing.
- With thinking on, five rows took almost six minutes, and two ran out of room before they answered.

So read more of the responses than you would from a large model, and say in the prompt what each answer means.

Ollama gives a model room for 4,096 tokens unless you change it, and the row, the prompt and the response must
all fit. For longer texts start Ollama with a larger value, such as `OLLAMA_CONTEXT_LENGTH=8192`, if your
computer has the memory.

## What can still leave your computer

GenMaster sends the rows to the address in the recipe and to nowhere else. It cannot know what the program at
that address does with them.

- **Ollama can run cloud models through the same address.** They need an Ollama account. To turn them off, put
  this in `~/.ollama/server.json` and start Ollama again. Its log then says `Ollama cloud disabled: true`.

  ```json
  {
    "disable_ollama_cloud": true
  }
  ```

- **A coding agent sends what it reads to its own provider.** A local model in the recipe does not change that.
  To keep rows on your computer, let the agent work from column names and counts, and read the responses
  yourself. See [Work with a coding agent](agent.md#what-it-asks-before-doing).

## If it does not work

| What you see | Cause | What to do |
| --- | --- | --- |
| `Connection error.` | Ollama is not running, or its address differs. | Start Ollama, then send the failed rows again. If the address was wrong, change the recipe as below. |
| `Error code: 404 - model '...' not found` | The model is not downloaded, or its name is spelled differently. | Run `ollama list`, then `ollama pull`. If the name was wrong, change the recipe as below. |
| `404` with `Unknown path` or `page not found` | The address lacks `/v1`. | Change the recipe as below. |
| Each row takes minutes, or stops with `length` | The model thinks before it answers, or the row is too long. | Use `--thinking-level none`, or give Ollama more room. |

A run keeps the address and the model it started with, so a corrected recipe needs a new run. Correct it, then
preview again:

```bash
genmaster recipe update <project> <recipe> --base-url http://localhost:11434/v1 --model <model>
genmaster run start <project> --recipe <recipe> --limit 5 --dry-run
```

When the recipe was right, [Deal with failed rows](failures.md) shows how to send the rows again.
