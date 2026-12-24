# Get structured answers

At the end you have answers with the same named parts in every row, such as a decision and a
reason. Each answer is a JSON object that fits your schema, GenMaster checks it on your computer,
and each property gets its own column in the export. Use this when you want to sort, count or
filter the answers instead of reading free text.

It changes step 2, [Write a recipe](recipe.md), and the columns you get at step 6, [Export the
answers](export.md). You need a [project](data.md) and an [instruction file](recipe.md).

## Write the schema and turn it on

A schema is a [JSON Schema](https://json-schema.org/) in a `.json` file. This is
[schema.json](../assets/schema.json) from [Your first run](../tutorial.md):

```json title="schema.json"
{
  "type": "object",
  "properties": {
    "decision": {"type": "string", "enum": ["include", "exclude", "maybe"]},
    "reason": {"type": "string"}
  },
  "required": ["decision", "reason"],
  "additionalProperties": false
}
```

Give it to a new recipe, or to one you have. `recipe update` takes the same two options.

```bash
genmaster recipe create review v2 --prompt-mode default \
  --prompt-instructions screen-v2.txt --field title --field abstract \
  --structured-output --schema schema.json --api-key-env GEMINI_API_KEY
```

Then preview a few rows, as in [Try a few rows](try.md). This sends nothing:

```bash
genmaster run start review --recipe v2 --limit 4 --dry-run
```

The preview's `Answer` line reads `JSON, checked against the schema`. After you apply it, read the
answers against their rows.

The recipe keeps its own copy of the schema, so give the file again after you change it.
`--no-structured-output` turns the check off and removes the copy.

## What GenMaster accepts

- The file must be valid JSON and a valid JSON Schema.
- The top level must say `"type": "object"`. Put a list or a single value inside a named
  property.
- Lists and objects inside properties are allowed.
- Every definition must be in the one file. A `$ref` may only point to a definition in the same
  file, such as `#/$defs/author`. GenMaster never fetches a schema from another file or a web
  address.

GenMaster checks this when you save the recipe and again at every preview.

## Choose how the schema reaches the model

By default the schema goes in the request, in the provider's own field for it. This is
`--schema-mode schema-in-request`.

Some OpenAI-compatible services have no such field, or ignore it. For them, use
`--schema-mode schema-in-prompt`. GenMaster then sends no schema field and adds this to the end
of your instructions:

```text
Respond with only a JSON object that matches this JSON Schema:
<your schema as compact JSON>
```

The preview shows `schema appended to the instructions`. Answers are checked in the same way.
Nothing forces the model to follow text in a prompt, so expect more failures.

## What is checked

GenMaster reads the answer as JSON. If that fails, it tries the one fenced code block in the
answer, and then the text from the first `{` to the last `}`. It never repairs broken JSON. The
result must be an object that fits your schema.

- Extra properties pass unless the schema has `"additionalProperties": false`.
- `format` is **not** checked. A property with `"format": "email"` accepts any string.
- A property that is not in `required` may be missing.
- A fitting answer can still be wrong. Read some against their rows.

## Strict mode

`--strict-schema` asks an OpenAI-format provider to hold the model to the schema. It is off
unless you set it. It needs `schema-in-request`, and the gemini format refuses it. The provider
decides what it enforces, and GenMaster checks every answer either way.

A preview warns about parts of your schema that OpenAI's strict mode does not accept. For a
schema with an optional `note` property and no `additionalProperties`, recorded against a local
stand-in:

```console
$ genmaster run start review --recipe strict --limit 3 --dry-run
[...]
  Schema warnings  OpenAI Structured Outputs, schema path $: strict mode
                   requires additionalProperties: false on every object. Source:
[...]
                   decisions., OpenAI Structured Outputs, schema path $: strict
                   mode requires every property in required; missing: note.
[...]
```

Warnings do not block the run. Fix them, or turn strict mode off with `--no-strict-schema`.

## How properties become columns

Each property at the top level of the schema is one export column, in the schema's order. A
list or object is written into its cell as JSON text. A missing property leaves an empty cell,
and properties the schema does not list get no column.

A property cannot share its name with a column of your data, such as `title`, because the export
could not hold both. The preview is refused, so nothing is paid for. Rename the property. If you
do not want your own column in the export, save the columns you do want instead:

```bash
genmaster project update review --source-column id --source-column abstract
```

## When it goes wrong

If the preview is refused because a property has the name of one of your columns, see [How
properties become columns](#how-properties-become-columns).

### An answer fails the check

The row gets the status `failed_validation`. The raw answer is kept in the run, the export does not
include it, and GenMaster does not send the row again by itself. The provider may still charge for
it. An answer cut off by a length limit fails too. `genmaster run inspect PROJECT RUN` gives the
reason:

```console
0007: failed_validation · Structured output failed schema validation: 'probably' is not
one of ['include', 'exclude', 'maybe'] (path: decision)
```

- You cannot accept a structured answer that failed. [Deal with failed rows](failures.md) shows
  how to send a row again or skip it.
- A resumed run keeps its original schema. To change the schema, update the recipe and start a new
  run. Try a few rows first with `--limit`.

The exact options are under [`recipe create`](../commands/recipe.md#genmaster-recipe-create),
[`recipe update`](../commands/recipe.md#genmaster-recipe-update) and
[`project update`](../commands/project.md#genmaster-project-update).
