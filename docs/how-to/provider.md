# Connect a model

Step 3 of 6. At the end your recipe names the provider and model you want, and GenMaster can find
the key for it. Choosing a model and saving a key send nothing. The optional [test on three
rows](#try-three-rows-first) does, after you approve it.

You write the [recipe](recipe.md) first because it holds the name of the variable your key goes
under. The command that saves a key reads that name from the recipe.

## Choose the model and save the key

Unless you say otherwise, a recipe uses Google Gemini with a default model. To use another Gemini
model, change the recipe:

```bash
genmaster recipe update <project> <recipe> --model <model>
```

For another provider, see [Choose an API format](#choose-an-api-format). For a model that runs on your own
computer, which needs no key, see [Use a model on your own computer](local-models.md). Then save the key. The
command needs a terminal:

```bash
genmaster project configure review --section api-key
```

Choose `Store key`, type the key, which stays hidden, and answer yes to `Apply API key change?`.
The answer is no unless you say otherwise. If the variable the recipe names, such as
`GEMINI_API_KEY`, is already set in your shell, you can skip this. If your recipes name different
variables, the command first asks which recipe.

A preview then shows whether a key was found. This recorded one found it in the shell:

```console
$ genmaster run start review --recipe v2 --limit 4 --dry-run
[...]
  To          gemini · gemini-3.1-flash-lite · http://127.0.0.1:8797
  Key         ✓ GEMINI_API_KEY found in your environment
[...]
```

Check that `To` is the service and model you meant. The address here is a local stand-in. Finding a
key does not test it: that happens when you [send a few rows](try.md).

## Choose an API format

`--api-format` names the kind of request GenMaster sends. Pick the one your service documents.
GenMaster does not detect it.

| Format | Use it for | Default address | `--model` |
|---|---|---|---|
| `gemini` | Google Gemini | Google's | optional |
| `openai-responses` | OpenAI, or a service with the Responses API | OpenAI's | required |
| `openai-chat` | OpenAI, or a service with Chat Completions | OpenAI's | required |

When in doubt for another company's service, choose `openai-chat`. It is the most widely
offered. [Gemini batch](batch.md) works only with `gemini`.

## Keys

Each recipe names one environment variable with `--api-key-env`. GenMaster reads it from the
project's `.env` file, and if it is not there, from your shell. No option takes the key itself.
The stored file is plain text in the project folder. A recipe whose address is on your own computer can
leave the variable out. GenMaster then sends no key, whatever your shell holds.

Use a different variable for each service. A recipe that points at another company while
naming `OPENAI_API_KEY` sends that company your OpenAI key.

## Connect an OpenAI-compatible service

1. In the service's documentation, find the base address, the model name and whether it offers
   Chat Completions or the Responses API.
2. Choose a variable name for its key, such as `EXAMPLE_API_KEY`.
3. Create a recipe for it:

   ```bash
   genmaster recipe create review other --prompt-mode default \
     --prompt-instructions screen-v2.txt --field title --field abstract \
     --api-format openai-chat --model <model> \
     --base-url https://api.example.com/v1 --api-key-env EXAMPLE_API_KEY
   ```

4. Save its key. When the command asks which recipe, choose `other`, so that the key is stored as
   `EXAMPLE_API_KEY`:

   ```bash
   genmaster project configure review --section api-key
   ```

5. [Try three rows](#try-three-rows-first).

Changing the format of a saved recipe [needs other options with
it](../commands/recipe.md#genmaster-recipe-update).

## Get the address right

An address starts with `https`. Plain `http` is accepted only for your own computer, because
your key and data would travel unencrypted anywhere else.

- GenMaster takes the address from the recipe only. It ignores `OPENAI_BASE_URL`,
  `GOOGLE_GEMINI_BASE_URL` and the Vertex AI variables. Your proxy settings apply, except to an
  address on your own computer.
- For the OpenAI formats, include the path the service documents, usually `/v1`. GenMaster
  adds `/chat/completions` or `/responses` after it.
- For `gemini`, leave `/v1beta` off. GenMaster adds it.
- Give the address that the service itself answers at. GenMaster does not follow a redirect to another
  scheme, host or port, such as one from `http` to `https` or to `www`.
- Files go to a Gemini gateway only if it takes the uploads itself. Some gateways answer with Google's own
  upload link, and then the rows with files fail.
- An address cannot carry a query string such as `?api-version=1`.

## Settings and your provider

GenMaster's settings do not control the model directly. Each one becomes a named field in the
request, and your provider decides what that field does. The preview lists the fields on its
`Request` line. Here a limit is saved in the recipe `other`, and then previewed. Recorded against a
local stand-in:

```console
$ genmaster recipe update review other --max-output-tokens 500
[...]
$ genmaster run start review --recipe other --limit 3 --dry-run
[...]
  To          openai-chat · stub-model · http://127.0.0.1:8870/v1
[...]
  Request     max_tokens=500
[...]
  Settings    5 at a time · up to 3 retries · max output tokens 500
[...]
```

Before relying on a setting, find its field in your provider's documentation. The
[field names for each format](../reference/settings.md#settings-by-api-format) are listed in
the reference.

| The provider's documentation | Do this |
|---|---|
| describes that field | use the GenMaster setting |
| offers the same control under another name or shape | leave the setting unset and pass the provider's field as an extra setting |
| says the field is ignored, or never mentions it | leave the setting unset; there may be no equivalent |

A provider can ignore a field or an attached file and still respond normally. For a schema it
does not take in the request, use [schema-in-prompt](structured-answers.md). For a file type it
does not take, convert the files or choose another provider.

- `--thinking-level` is sent as you type it. Accepted levels differ between models. Leave it out
  to use the model's own default.
- `--max-output-tokens` limits the response's length. A cut-off response fails and may still be
  charged.
- `--media-resolution` is for images, video and PDFs with `gemini` only.

[`recipe update`](../commands/recipe.md#genmaster-recipe-update) has a `--clear-` option for each
of these.

## Wait longer for slow responses

GenMaster waits 120 seconds for each response. Some services take longer, above all on a cheaper
tier: Google aims for 1 to 15 minutes on Gemini's `flex` tier. A row that GenMaster stops waiting
for fails, and you may still be charged for it. Set a longer wait before you use such a service:

```bash
genmaster recipe update review v2 --timeout-seconds 1200
```

The preview shows the wait on its `Settings` line when it is not 120. It is GenMaster's own setting
and is not sent to the provider. Uploads and Gemini batches do not use it. If rows have already run
out of time, see [Deal with failed rows](failures.md#give-slow-rows-more-time).

## Pass extra settings

Anything else your provider accepts, such as temperature, goes in extra settings: a JSON object
added to every request.

```bash
genmaster recipe update review other --extra-body '{"temperature": 0.2}'
```

`--extra-body-file` reads the object from a file. On update, the new extra settings replace all the
old ones, and `'{}'` removes them. GenMaster does not check what your provider makes of them, and
[refuses some](../reference/settings.md#extra-settings-that-are-refused). If a Chat service wants
`max_completion_tokens` and rejects `max_tokens`, leave `--max-output-tokens` unset and pass it as
an extra setting.

## Try three rows first

```bash
genmaster run start review --recipe other --limit 3 --dry-run
```

Check the `To`, `Key`, `Sends` and `Request` lines. Then apply the preview with its ID. These
three rows are sent and may be charged. Read the responses:

```bash
genmaster run inspect <project> <run> --answers
```

Then look at one request in detail:

```bash
genmaster run inspect <project> <run> --job 0001
```

It shows the last error, if any, in the provider's words. Where the provider
reports them, it also shows the model that responded and the tokens used. A mismatch line means the
response disagrees with what was sent. A dated or numbered release of the model you named, such as
`gpt-4o-2024-08-06` for `gpt-4o` or a name that ends in `-001`, is not a mismatch. When the responses look right, [run the rest](run.md).

## When it goes wrong

- **The preview's `Key` line shows no key.** The recipe's variable is not in the project's `.env`
  or your shell. Check its name with `genmaster recipe show review v2`, then save the key.
- **`Create a recipe before storing its API key.`** Do [step 2](recipe.md) first.
- **`Storing a key needs the user's own terminal`.** The command cannot ask you here, for instance
  when an agent runs it. Run it in your own terminal, or set the variable in your shell.
- **Every row fails with 401, 403 or 404.** A 401 or 403 is usually the key, and a 404 the model or
  address. See [While rows are being sent](../reference/errors.md#while-rows-are-being-sent).

Every option is under [`genmaster project
configure`](../commands/project.md#genmaster-project-configure) and [`genmaster recipe
update`](../commands/recipe.md#genmaster-recipe-update).
