# Write a recipe

A recipe is the saved setup for your rows: the instructions, the columns to send, the model and
how to run it. This page shows how to write one, what the model receives and how to change it
without losing track of what produced which answer. You need a [project](data.md) first.

## Write the instructions

Put what should be done with every row in a text file. The model sees one row at a time, so
write for that: say what the row is, what to do with it, what form the answer takes and what to
do when the row does not settle the question. For example, `task.txt`:

```text
Read this study and say whether it is about caffeine.
```

## Create the recipe

```bash
genmaster recipe create review short --prompt-mode default \
  --prompt-instructions task.txt --prompt-user suffix.txt \
  --field title --field abstract \
  --api-format gemini --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY
```

Name each column to send with `--field`, in the order you want the model to read them. A column
you do not name is not sent. `--prompt-user` is optional text added after every row; here
`suffix.txt` says `Answer in one sentence.`

`--api-key-env` names the variable that holds your key. For other models and services, see
[Connect a provider](provider.md). To get named fields back in place of free text, see
[Get structured answers](structured-answers.md). Creating a recipe sends nothing.

## What the model receives

In default mode the instructions go as the system instruction. Each row then becomes one
message: every column wrapped in its name in capitals, followed by your suffix. GenMaster
recorded this for the first row. The system instruction:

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

- The instructions and suffix go as written, braces included. Spaces and line breaks at either
  end are trimmed.
- Cell values are not trimmed or escaped.
- With no `--field`, the message holds the suffix alone, and may be empty. A recipe with
  attachment columns and no fields sends `Analyze the attached file.` with each row's files.
  A row with no file then has nothing to send, and fails without a request.

A preview shows which columns and files are sent, but not the text. After a run has sent a row,
its exact text is in the run's `events.jsonl`, in the `system_instruction` and `request_text` of
each `prepared` event. To check before committing to the whole file, run one row with
`--limit 1`.

## Write your own template

Use customised mode when the labelled blocks do not fit, for instance when a value belongs
inside a sentence. You write the whole message in `user.txt`:

```text
Study title: {title}

{abstract}
```

Instructions are optional here and may use columns too. This is `instr.txt`:

```text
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

A recipe keeps copies of your files, so editing `task.txt` changes nothing. Give the file again:

```bash
genmaster recipe update review short --prompt-instructions task.txt
```

Options you leave out stay as they are. `--field` and `--attachment-field` replace the whole
list, so repeat every column you want.

Runs you already have keep the recipe they started with, and resuming one still uses it. A
preview saved before the change is refused, so preview again. Answers from the changed recipe
need a new run, which sends and pays for its rows afresh.

## Keep two versions side by side

To try a different wording without losing the old one, copy the recipe and change the copy:

```bash
genmaster recipe duplicate review short short-v2
genmaster recipe update review short-v2 --prompt-instructions screen-v2.txt
```

Then [compare them on the same rows](compare.md). If your project has no default recipe, a run
without `--recipe` uses the newest one, so name the recipe or [set a
default](../commands/project.md#genmaster-project-update).

## Check what is saved

`genmaster recipe list review` names the recipes, and `genmaster recipe show review short`
prints every setting and the names of its files. It never prints the prompt text or the key. To
read the text, open the files in `genmaster/projects/review/recipes/short/`.

`genmaster recipe configure review short` asks the same questions on screen, for creating or
editing. A coding agent [writes the recipe with you](agent.md) and shows you the result. Every
option is under [Recipe commands](../commands/recipe.md).
