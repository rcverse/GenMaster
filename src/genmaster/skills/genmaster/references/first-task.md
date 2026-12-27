# First task: from a waiting table to the first five answers

This is the short way in for someone who is new to GenMaster and has a table waiting. It agrees six
things, one question at a time, and ends at the Send card for the first five rows. Go to `intake.md`
instead when the task needs more than this: a codebook to work out, several stages, files beside the
columns, or an existing pipeline. The user can ask for that fuller way at any point; carry over what
they have already settled.

Three permissions stay separate, as `SKILL.md` describes: to install, to read, and to send. A yes to one
is never a yes to another, and picking an option from a menu counts only for the question it answers.

## Before the questions

If GenMaster is not installed, ask to install it as `setup.md` describes under Install GenMaster. Say in
the same message what follows: six short questions, then a preview, and nothing is sent until they
approve it. Leave the offer to save the skill until after the first answers.

If the user has no table yet, offer the tutorial's: twelve invented abstracts and a prompt, linked from
https://rcverse.github.io/GenMaster/docs/tutorial/. Download them only on their yes.

## Ask one thing at a time

- Ask each question on its own, with two to four choices. Put the one you recommend first and mark it
  "(recommended)", with the reason in a few words. The user can always answer in their own words.
- Use your app's own choice menu when it has one. Otherwise number the choices.
- Show where they are: **2 of 6 · Your prompt**.
- Skip what the user has already told you. Say what you took from their words, and go to the next open
  question. A request such as "sort these tickets into billing, bug and other" settles most of the second
  and fourth.

| | Settle | Offer |
|---|---|---|
| 1 | **Your table**, and what you may read of it | The tables you see by file name. Then the reading permission: the column names and the first five rows, with their answers once they arrive (recommended when nothing in them is private), or the column names alone. |
| 2 | **Your prompt**: what the model should do with each row | A short draft in the user's words, shown whole: use it, change it, or write their own. Say what each possible answer means. |
| 3 | **Columns to send** | The columns the prompt needs (recommended). Name the ones that stay behind, such as names and IDs. |
| 4 | **What comes back** | One answer from a list, with the words proposed and a short reason (recommended for sorting); free text; or several fields. |
| 5 | **The model** | The service they already have a key for (recommended), another service, or a model on this computer. `recipe create --help` lists the formats that GenMaster sends. Then the model's name. |
| 6 | **The key** | They enter it in their own terminal, or it is already in their environment. A model on this computer needs none. |

Ask for the reading permission before you open the table, column names included, and say that what you
read goes to your own model provider. If they allow nothing, ask them to tell you the column names.

**A model on this computer**, served by a program they run, needs no key and no payment. Say what it does and
does not keep private: GenMaster sends the rows only to that address, so they stay on the computer as
long as the program there runs the model itself. What you read still goes to your own provider. If
privacy is the reason for choosing it, work from the column names alone, and let the user read the
answers in their own terminal. Settings are in
https://rcverse.github.io/GenMaster/docs/how-to/local-models/.

## Save it, then the key

After the fifth answer, show the whole setup in one message: the table and its row count, the complete
prompt, the columns sent and those that stay, what comes back, the service and model, and where the files
go. The folder is the one that holds the table, with the workspace in `genmaster/` inside it, unless the
user names another. Say what you chose for them: the project and recipe names, and the settings
GenMaster uses when none is given. Ask whether to save it.

On their yes, write the prompt file, and for a list or several fields the schema file, beside the table.
A list of answers is an object schema with `answer`, whose `enum` holds the agreed words, and `reason`
when they want one; both required, and `"additionalProperties": false`. When the table has a column with
one of those names, use another name. Start `GENMASTER.md` as `intake.md` describes. Then create the
project and the recipe:

```bash
genmaster --workspace PATH --output jsonl --no-input project create PROJECT --data FILE
genmaster --workspace PATH --output jsonl --no-input recipe create PROJECT default --prompt-mode default --prompt-instructions prompt.txt --field COLUMN --structured-output --schema schema.json --api-format FORMAT --model MODEL --api-key-env KEY_VARIABLE
```

For free text use `--no-structured-output` without a schema. Give `--base-url` for every address the user
named; without it, the requests go to the format's own provider. For a model on this computer, also leave
out `--api-key-env`, and add `--concurrency 1 --thinking-level none`.

Then the sixth question. The user stores the key in their own terminal with
`genmaster --workspace PATH project configure PROJECT --section api-key`. Never ask for it in the chat.

## End at the Send card

Preview the first five rows:

```bash
genmaster --workspace PATH --output jsonl --no-input run start PROJECT --recipe default --limit 5 --dry-run
```

`credential_configured` must be true. `credential_source` is `not_needed` for a model on this computer.
The address and the model in the preview must be the ones the user agreed. If they differ, correct the
recipe and preview again. Read `send.md`, show the Send card, and end the turn on its question. Only an explicit yes to that card
sends the five rows.

After they are sent, show the answers beside their rows when the first question's permission covers them.
Otherwise give the user the command that shows them. This is the pilot: go on with `stages.md`. Then offer to save the skill,
as `setup.md` describes, so that a later session knows GenMaster.
