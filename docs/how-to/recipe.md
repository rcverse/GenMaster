# Write a recipe

Step 2 of 6. At the end you have a recipe: a saved setup that holds the prompt, the columns
to send, the model and how to run it. You need a [project](data.md). Creating a recipe sends
nothing.

## Write the prompt

Put what should be done with every row in a text file. The model sees one row at a time, so
write for that: say what the row is, what to do with it, what form the response takes and what to
do when the row does not settle the question. [Your first run](../tutorial.md) uses
[screen-v2.txt](../assets/screen-v2.txt):

```text title="screen-v2.txt"
Screen each study for a systematic review of caffeine and cognitive performance in adults.
Decide include, exclude or maybe, and give a reason of at most eight words.
Include only primary studies of human adults that compare caffeine with a control and measure a cognitive outcome.
Exclude animal studies, reviews, corrections, studies of one person, and studies whose outcome is not cognition.
Answer maybe when the abstract alone cannot settle it.
```

## Create the recipe

This recipe, `v2`, sends each row's title and abstract and asks for a decision and a reason in the
shape given by [schema.json](../assets/schema.json):

```bash
genmaster recipe create review v2 --prompt-mode default \
  --prompt-instructions screen-v2.txt --field title --field abstract \
  --structured-output --schema schema.json --api-format gemini \
  --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY --concurrency 2
```

```console
❯ GenMaster.  ◉ Recipe created

  ✓ Recipe v2 is saved in project review.

▤ Data
  Project                 review
  Columns to send         title, abstract

◉ Recipe
  Name                    v2
  Prompt mode             default
  Prompt file             system_prompt.txt
  Structured output       yes
  Schema                  schema.json
[...]
  Model                   gemini-3.1-flash-lite
[...]
  API key variable        GEMINI_API_KEY
[...]
  Not set                 attachment columns, extra settings column, user suffix, strict
                          schema, max output tokens, thinking level, media resolution,
                          extra settings
```

Check three lines: `Columns to send` is what leaves your computer, `Model` is what receives it, and
`API key variable` is the name your key goes under.

- Name each column to send with `--field`, in the order you want the model to read them. A column
  you do not name is not sent. Name file columns with `--attachment-field`.
- The provider and model belong to the recipe. [Connect a model](provider.md) shows how to choose
  another and how to save the key.
- `--structured-output` and `--schema` give you named parts in place of free text. Leave them out
  for free text. See [Get structured output](structured-answers.md).

## What the model receives

In default mode the prompt goes as the system instruction. Each row then becomes one
message: every column wrapped in its name in capitals, followed by an optional suffix that you
give as a file with `--prompt-user`.

GenMaster recorded this for the first row of a recipe with the same two columns, a one-line
prompt file and the suffix `Answer in one sentence.` The system instruction:

```text
Read this study and say whether it is about caffeine.
```

The message:

```text
<TITLE>
Caffeine and working memory: an RCT
</TITLE>

<ABSTRACT>
240 adults received 200 mg of caffeine or a placebo in a double-blind design. Caffeine improved n-back accuracy by 6%.
</ABSTRACT>

Answer in one sentence.
```

- The prompt and suffix go as written, braces included. Spaces and line breaks at either
  end are trimmed.
- Cell values are not trimmed or escaped.
- With no `--field`, the message holds the suffix alone, and may be empty. A recipe with
  attachment columns and no text columns sends `Analyze the attached file.` with each row's files.
  A row with no file then has nothing to send, and fails without a request.

To read the finished text for one row before you send anything, [preview it with
`--show-row`](try.md#see-one-finished-request). After a run has sent a row, its exact text is in
the run's `events.jsonl`, in the `system_instruction` and `request_text` of each `prepared` event.

## Write the whole prompt yourself

Use customised mode when the labelled blocks do not fit, for instance when a value belongs
inside a sentence. You write the whole message, the user prompt, in `user.txt`:

```text title="user.txt"
Study title: {title}

{abstract}
```

A system prompt is optional here and may use columns too. This is `instr.txt`:

```text title="instr.txt"
You screen studies. Reply as {{"caffeine": true or false}} for "{title}".
```

```bash
genmaster recipe create review templated --prompt-mode customized \
  --prompt-instructions instr.txt --prompt-user user.txt \
  --field title --field abstract \
  --api-format gemini --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY
```

The messages for the same row are `You screen studies. Reply as {"caffeine": true or false}
for "Caffeine and working memory: an RCT".` as the system instruction, and the title and
abstract in your layout as the user message.

- Write `{column}` for a value, and `{{` or `}}` for a literal brace.
- Every column in braces must also be named with `--field`. A named column that neither file
  uses is not sent.
- Only names made of letters, digits and underscores, not starting with a digit, work in
  braces. Formatting such as `{title:>10}` is refused.
- Nothing is added or trimmed. A final line break in your file is sent.

## Change a recipe safely

A recipe keeps copies of your files, so editing `screen-v2.txt` changes nothing. Give the file
again:

```bash
genmaster recipe update review v2 --prompt-instructions screen-v2.txt
```

Options you leave out stay as they are. `--field` and `--attachment-field` replace the whole
list, so repeat every column you want.

Runs you already have keep the recipe they started with, and resuming one still uses it. A
preview saved before the change is refused, so preview again. Responses from the changed recipe
need a new run, which sends and pays for its rows afresh.

## Keep two versions side by side

To try a different wording without losing the old one, copy the recipe and change the copy:

```bash
genmaster recipe duplicate review v2 v3
genmaster recipe update review v3 --prompt-instructions screen-v3.txt
```

Then [compare them on the same rows](compare.md). If your project has no default recipe, a run
without `--recipe` uses the newest one, so name the recipe or [set a
default](../commands/project.md#genmaster-project-update).

## Check what is saved

```bash
genmaster recipe show review v2
```

It prints every setting and the names of the recipe's files. It never prints the prompt text or the
key. To read the text, open the files in `genmaster/projects/review/recipes/v2/`. `genmaster recipe
list review` names the recipes.

You can also create or edit a recipe by answering questions, with `genmaster recipe configure
review v2`. A coding agent [writes the recipe with you](agent.md) and shows you the result.

## When it goes wrong

- **A column is missing from the source CSV.** Use a name from the list in the message.
- **The recipe already exists.** Choose another name, or change it with `recipe update`. No command
  removes a recipe, because runs refer to it.
- **A customised prompt is refused.** A column in braces is not named with `--field`, or a literal
  brace is not doubled.
- **A setting or an extra setting is refused.** Either the API format has no such setting, or the
  extra setting is a request field that GenMaster sets or does not allow. See [Settings by API
  format](../reference/settings.md#settings-by-api-format) and [Extra settings that
  are refused](../reference/settings.md#extra-settings-that-are-refused).

The messages are listed in [Errors and fixes](../reference/errors.md#recipes). Every option is
under [`genmaster recipe create`](../commands/recipe.md#genmaster-recipe-create) and [`genmaster
recipe update`](../commands/recipe.md#genmaster-recipe-update), and each line of `recipe.yaml` is
in [Settings](../reference/settings.md#recipeyaml).
