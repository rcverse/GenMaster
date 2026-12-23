# Connect a provider

A recipe says which model to send your rows to, at which address, with which key and settings.
This page shows how to set those for Gemini, OpenAI or a service that speaks one of their APIs.

## Start with Gemini

New recipes use Gemini with a default model. Name the variable that holds your key:

```bash
genmaster recipe create review screen --prompt-mode default \
  --prompt-instructions task.txt --field title --api-key-env GEMINI_API_KEY
genmaster project configure review --section api-key
```

The second command asks for the key and saves it. `--model` chooses another model.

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
project's `.env` file, and if it is not there, from your shell. So you have two ways to give a
key: export the variable as you usually do, or store it with
`genmaster project configure PROJECT --section api-key` once a recipe exists. No option takes
the key itself. The stored file is plain text in the project folder.

Use a different variable for each service. A recipe that points at another company while
naming `OPENAI_API_KEY` sends that company your OpenAI key.

## Connect an OpenAI-compatible service

1. In the service's documentation, find the base address, the model name and whether it offers
   Chat Completions or the Responses API.
2. Choose a variable name for its key, such as `EXAMPLE_API_KEY`.
3. In the shell you will run from, remove OpenAI's extra variables. If they are set, GenMaster's
   requests carry them to the service:

   ```bash
   unset OPENAI_ORG_ID OPENAI_PROJECT_ID OPENAI_CUSTOM_HEADERS
   ```

4. Create the recipe, then store the key:

   ```bash
   genmaster recipe create review other --prompt-mode default \
     --prompt-instructions task.txt --field title \
     --api-format openai-chat --model MODEL \
     --base-url https://api.example.com/v1 --api-key-env EXAMPLE_API_KEY
   genmaster project configure review --section api-key
   ```

5. [Try three rows](#try-three-rows-first).

To change the format of a saved recipe, `recipe update` also wants `--model` and
`--api-key-env`, and `--base-url` or `--clear-base-url` if it has an address.

## Get the address right

> [!IMPORTANT]
> Always use an `https` address for anything that is not on your own computer. The OpenAI
> formats refuse plain `http` elsewhere. The gemini format does **not** check, so an `http`
> address would send your key and data unencrypted.

- GenMaster takes the address from the recipe only. It ignores `OPENAI_BASE_URL`,
  `GOOGLE_GEMINI_BASE_URL` and the Vertex AI variables. Your proxy settings apply, except to an
  address on your own computer.
- For the OpenAI formats, include the path the service documents, usually `/v1`. GenMaster
  adds `/chat/completions` or `/responses` after it.
- For `gemini`, leave `/v1beta` off. GenMaster adds it.
- Do not put a query string such as `?api-version=1` in an address. It is accepted and then
  mangled.

## Settings and your provider

GenMaster's settings do not control the model directly. Each one becomes a named field in the
request, and your provider decides what that field does. The preview lists the fields on its
`Request` line. Recorded against a local stand-in:

```console
$ genmaster run start review --recipe chat --limit 3 --dry-run
[...]
  To        openai-chat · stub-model · http://127.0.0.1:8870/v1
[...]
  Request   response_format=json_schema (schema: schema.json)
[...]
```

Before relying on a setting, find its field in your provider's documentation. The
[field names for each format](../reference/settings.md#settings-by-api-format) are listed in
the reference.

| The provider's documentation | Do this |
|---|---|
| describes that field | use the GenMaster setting |
| offers the same control under another name or shape | leave the setting unset and pass the provider's field as an extra |
| says the field is ignored, or never mentions it | leave the setting unset; there may be no equivalent |

A provider can ignore a field or an attached file and still answer normally. For a schema it
does not take in the request, use [schema-in-prompt](structured-answers.md). For a file type it
does not take, convert the files or choose another provider.

- `--thinking-level` is sent as you type it. Accepted levels differ between models. Leave it out
  to use the model's own default.
- `--max-output-tokens` limits the answer's length. A cut-off answer fails and may still be
  charged.
- `--media-resolution` is for images, video and PDFs with `gemini` only.

`recipe update` clears these with `--clear-thinking-level`, `--clear-max-output-tokens` and
`--clear-media-resolution`.

## Pass other fields with extras

Anything else your provider accepts, such as temperature, goes in extras: a JSON object added
to every request.

```bash
genmaster recipe update review other --extra-body '{"temperature": 0.2}'
```

`--extra-body-file` reads the object from a file. On update, the new extras replace all the old
ones, and `'{}'` removes them. GenMaster does not check what your provider makes of them, and
[refuses some](../reference/settings.md#extras-that-are-refused). If a Chat service wants
`max_completion_tokens` and rejects `max_tokens`, leave `--max-output-tokens` unset and pass
it as an extra.

## Try three rows first

```bash
genmaster run start review --recipe other --limit 3 --dry-run
```

Check the `To`, `Key`, `Sends` and `Request` lines. Then apply the preview with its ID. These
three rows are sent and may be charged. Read the answers, and look at one in detail:

```bash
genmaster run inspect review RUN --job 0001
```

It shows the last error, if any, in the provider's words. Where the provider reports them, it
also shows the model that answered and the tokens used. A mismatch line means the reply
disagrees with what was sent. When the answers look right,
[resume the run](run.md) to send the other rows.
