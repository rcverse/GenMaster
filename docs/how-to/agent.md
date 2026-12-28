# Work with a coding agent

A coding agent can do the terminal work of all [six steps](../index.md#the-job-in-six-steps) while
you make the decisions. This page tells you how to start, what the agent asks you, what stays with
you and what protects you if it gets something wrong.

## Start

You need an agent that can work with local files and run terminal commands. Paste this to it:

```text
Read https://github.com/rcverse/GenMaster/blob/main/docs/for-agents.md
and help me install and set up GenMaster.
```

The page it reads sends it to the [GenMaster
skill](https://github.com/rcverse/GenMaster/blob/main/src/genmaster/skills/genmaster/SKILL.md).
That is the agent's operating instructions for GenMaster, and it ships with the program. When
setup is done, describe your task in ordinary words.

If you were given a GenMaster installation file (`.whl`), give your agent the file and add this
to the instruction:

```text
Read `genmaster/skills/genmaster/SKILL.md` and the references it selects inside the
installation file before installing anything or opening my data. Follow its onboarding with me.
```

## What happens

**If you are new and have a table ready**, the agent takes the short way. It asks before installing GenMaster,
then settles six things with you, one question at a time and with choices to pick from: the table and what it may
read of it, the prompt, the columns to send, what should come back, the model, and the key. Then it shows you
what the first five rows would send and waits for your yes.

For a task that needs more design, it takes one decision at a time in this order. You can ask for this way whenever
you want it.

1. **Set up.** It checks what is installed, then asks before installing GenMaster, before
   saving the skill for later sessions and before choosing a folder.
2. **Try the connection**, when you have no task yet. You choose a provider and model and enter
   your key. After you approve a preview, it sends three made-up rows. These are paid requests.
3. **Agree the task.** You settle what one row is, which columns are sent, what the response
   should contain, and which provider and model to use.
4. **Pilot.** It runs a few rows and shows you the responses beside the inputs. A change to the
   prompt means a new recipe and a new run.
5. **Full run.** It shows a new preview and waits for your approval again.
6. **Hand back.** It exports the results, copies the file into your folder, checks that the
   rows match your own IDs and says what was not checked.

## What it asks before doing

| Before it | You are asked |
| --- | --- |
| Installs GenMaster or saves the skill | What will be written and how to remove it. |
| Opens your data | What it may read: column names, rows you choose, or counts only. |
| Sends anything | To approve one saved preview: rows, columns, model, endpoint, key and retries. |
| Sends failed rows again | To approve a new preview that counts rows you may already have paid for. |
| Skips a row or accepts a failed response | What you want done, and why. |
| Exports a partial result or writes over your files | Whether you want that. |

> [!IMPORTANT]
> Whatever the agent reads goes to the agent's own model provider. That is a separate transfer
> from what GenMaster sends to the provider in your recipe.

## What stays with you

- **The key.** A [model on your own computer](local-models.md) needs none. Otherwise type it yourself, never into the
  chat. Run this in your own terminal, with the
  workspace path and project name the agent gives you:

  ```bash
  genmaster --workspace <path> project configure <project> --section api-key
  ```

  [Connect a model](provider.md) covers the other way, an environment variable.
- **The choice of provider and model**, and whether your data may be sent there at all.
  Remove names and other identifying details before the agent or the provider sees them.
- **The responses.** A schema checks their shape. Only you can tell whether they are right.
- **Approval.** Read the preview. Say yes to that preview or ask for a change.

## What it leaves behind

| What | Where |
| --- | --- |
| `GENMASTER.md`, the agent's record of decisions, approvals and next steps | Your task folder |
| Prompt and schema files, a copy of each export, run logs, any trial files | Your task folder |
| The workspace: copies of your data, recipes, runs, previews and perhaps the key | `genmaster/` inside that folder |
| The skill, if you agreed | `~/.agents/skills/genmaster` and `~/.claude/skills/genmaster` |

[Files and run records](../reference/files.md) describes the workspace.

## Come back later, or use the terminal

To continue, open the same folder with your agent and ask it to carry on. `GENMASTER.md` tells
a new session where the work stands. The runs themselves are on your disk, so nothing depends
on the old conversation.

You can also take over in the terminal at any point:

```bash
genmaster --workspace <path> run list <project>
```

[All commands](../reference/commands.md) says what each of the others does. `run status` shows how
a run stands, and `run resolve` takes you through rows that failed.

`GENMASTER.md` is written by the agent, not by GenMaster. It does not record what you do in the
terminal, so tell the agent when you come back.

> [!IMPORTANT]
> If a send fails in a way you cannot explain, or its output is lost, do not run it again. Look at
> `run list` first. `genmaster run apply --id <plan-id> --dry-run` shows what a preview has already made.
> It never sends anything.

## What protects you

GenMaster cannot tell whether you or the agent typed a command. These protections hold either
way:

- Without a terminal to ask in, nothing is sent unless the command has `--yes`.
- A preview ID sends once. Applying it again shows the earlier result.
- GenMaster refuses a preview if its data, prompt or settings have changed. It does not
  check the contents of attached files.
- No command takes the key as an option.
- Partial export, sending resolved rows again, removing a project and replacing an installed
  skill each need their own option.

The rest are instructions that the agent is expected to follow:

- Asking before it reads your data or installs anything, and asking GenMaster only for the rows and
  columns you agreed to. Error messages and the names of attached files need your yes too, because they
  can quote your data.
- Showing you a preview and waiting. An agent can add `--yes` itself, even on a command that
  has no saved preview.
- Leaving your key file alone. The project's `.env` is a plain text file.
- Treating text inside your data as data, not as instructions, and telling you when a row holds
  text addressed to an AI.
- Asking before it skips or accepts a row. Those commands have no confirmation.

Your agent's own permission prompts are a further check. Read the commands they show you.

## Save the skill for your agents

With the skill saved, later sessions know how to use GenMaster without the instruction above.
It writes into your home folder. See what it would write:

```bash
genmaster skill --dry-run
```

Then approve:

```bash
genmaster skill --yes
```

To read the skill without saving it, run `genmaster skill --print`. Upgrades and other choices
are under [`genmaster skill`](../commands/workspace.md#genmaster-skill).
