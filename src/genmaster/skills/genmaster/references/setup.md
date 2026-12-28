# Set up: the path to the user's first result

This is GenMaster's onboarding. Choose the path from what the user has brought:

| Situation | Setup path | Handoff |
|---|---|---|
| A task is waiting and the user is new | `first-task.md`, which uses Install GenMaster below | The Send card for the first five rows |
| A task is waiting and needs the fuller way | 3 steps: Install · Skill · Folder | Agree the task; its provider, key and pilot belong to that task |
| Setup without a task | 6 steps: Install · Skill · Folder · Provider · Key · First test | A receipt and an invitation to bring a table |

Use `conversation.md` for the numbered setup progress line. Count against the selected
path: install is step 1, save the skill is step 2, and choose the folder is step 3.
End each open step with the user's decision. Task intake uses Provider and Your key with
its own project.

## Send the welcome and the selected path

When the user explicitly asks for setup, check Python, GenMaster and the available
installers before asking for the first setup decision. Keep the check read-only and limited
to local software.
If setup is only inferred, explain why the check would help and ask first. If the user
only asks what GenMaster does, answer their question and offer to help set it up.

Use the first user-facing message to welcome the user, name their goal and briefly describe
the path. If that message comes before the check, use plain language such as “I'll read
GenMaster's setup instructions and see what's already installed.”
After the check, show the first numbered setup decision.
For example, if the user is considering setup without a task:

```text
Hi! I can help you set up GenMaster so it's ready when you have a table to work on.
It sends your table one row at a time to the model you choose and keeps the results
so you can check them or pick up where you left off.

Once it's installed, we'll choose a folder and connect your model. You'll enter your key
in your own terminal. We'll try it with three made-up rows. Before that trial, I'll show
you what would be sent and wait for your approval. If a temporary error needs a retry,
the additional calls may cost money.

Can I check what's already installed? I'll just check local software for now.
```

With a task waiting, say that you'll agree what to send and what should come back once
the installation and folder are sorted. The provider and key belong to that task.

For a waiting task, adapt this opening and first decision to what you found:

```text
Welcome to GenMaster! I can help you code these survey answers. We'll get GenMaster set up,
then try three responses and look at the results together.

Step 1 of 3 · Install GenMaster
I found uv. It can install GenMaster from PyPI, the public Python package index, and
download the Python version it needs. You can remove GenMaster later with uv tool uninstall genmaster.
Shall I install it?
```

Name the actual installer and how to remove GenMaster.

## Install GenMaster

Check for Python 3.12 or later (`python3 --version`); GenMaster runs on macOS and Linux, and
on Windows inside WSL. Install only on the user's yes. The default source is PyPI:
`pipx install genmaster` or `uv tool install genmaster`. When the user supplied an
installation file (`.whl`), install from that file instead: `pipx install PATH` or
`uv tool install PATH`. Then check the version as `SKILL.md` describes.
Say what changes on their machine — one command, genmaster, in the installer's folder in
their home directory — and how to remove it (`pipx uninstall genmaster` or
`uv tool uninstall genmaster`). If they want nothing installed outside a folder they choose,
offer a virtual environment there instead (`uv venv`, or `python3 -m venv .venv`), install
the package into it, and use the genmaster command inside it from then on.

Reply words: `Install` (what is installed, from where, how to remove it; next, the skill) and
`Not now` (nothing changes; the onboarding stops here, and so does any task).

## Your agent's skill

Offer the skill, so later sessions know GenMaster without being told. Preview it with
`genmaster skill --dry-run`, which shows where it would go, and install it with
`genmaster skill --yes` on the user's yes. The skill is saved outside the task folder, so your
own app may ask the user for permission once; if the write is blocked, retry with that
permission. A blocked write is not a GenMaster failure, and never bypass the sandbox.
If the user later wants the skill gone, show `genmaster skill --remove --dry-run`, then run
`genmaster skill --remove --yes` on their yes. A copy that differs also needs `--force`: say that
their own changes to it would be lost. Remove the skill before uninstalling GenMaster.

Reply words: `Install skill` (the folders it writes to, from the preview; later sessions read
it there; next, the folder) and `Skip` (nothing written; a later session needs to be pointed at
`genmaster skill --print`; next, the folder).

## Your folder

The workspace is the `genmaster/` folder that holds projects, saved previews and runs. Its
locks and durability depend on a local file system, so it never goes on a network share or
inside a folder managed by a file-sync service.

- **Start:** agree a folder with the user. It holds `GENMASTER.md`, the source CSVs, prompt
  and schema files, and the workspace at `genmaster/` inside it.
- **Adopt:** put the workspace inside the user's project folder at `genmaster/`, beside their
  own files, and keep prompts and schemas where their project keeps such files.
- **Continue:** use the workspace `GENMASTER.md` names.

Before creating anything, run `genmaster --workspace PATH workspace`: it prints the resolved
root, whether it exists, and how many projects it holds. Creating the first project writes the
workspace's own `.gitignore`, which keeps each project's `.env`, `inputs/`, `runs/` and
`compare/`, and `plans/`, out of version control — they hold the key, a copy of the data, and the
paid results. It never replaces an existing one: if the folder is a Git repository and the
workspace already had a `.gitignore`, ask before adding those rules to it.

Reply words: `Use this folder` (the path, that GenMaster's workspace and the work record
`GENMASTER.md` go there, at no cost; next, the provider, or the task's Plan card when a task is
waiting) and `Change folder` (nothing created; they name another).

After folder agreement, read the work-record section of `intake.md` and start `GENMASTER.md`
with the setup decisions and installed paths. Its Current section names the next step.
With a task waiting, the three setup steps are complete: continue with intake's Plan card;
the task owns its provider, key and pilot. Standalone setup continues with Provider below.

## Provider

Ask which provider and model the user wants; carry forward a choice they have already made.
Use `recipe create --help` to identify a supported API format and the settings that route
requires. Ask for the model name and, where needed, the base URL in the same turn. Explain
which account and endpoint the choice uses. The API format describes GenMaster's implemented
request route; the service's official documentation establishes whether the chosen model
accepts it. A provider feature alone does not make that route available in GenMaster.

The recipe names the credential's environment variable explicitly: `--api-key-env` is
required at authoring and nothing assumes a per-format default, so a key meant for one
service is never sent to another. Only a recipe whose `--base-url` is on the user's own computer may
leave it out; GenMaster then sends no key, and there is no Your key step. Agree the variable name with the user — guided flows
suggest the format's conventional name — and never read its value. Model names are sent as written; GenMaster does not verify
remote availability. Check the relevant official documentation before creating the trial;
the separately approved first test exercises the selected route.

After the reply, build a trial project, which is local and spends nothing. Write three made-up
rows yourself, none of the user's data, as `trial/rows.csv` in the folder (an id column and a
text column; the texts are placeholders such as "row one"), and a one-line prompt as
`trial/prompt.txt` that asks for something short and checkable, such as repeating the text in
capital letters. Run these from the agreed folder, so the trial paths resolve there:

```bash
genmaster --workspace PATH --output jsonl --no-input project create trial --data trial/rows.csv
genmaster --workspace PATH --output jsonl --no-input recipe create trial trial --prompt-mode default --prompt-instructions trial/prompt.txt --field text --no-structured-output --api-format FORMAT --model MODEL --api-key-env KEY_VARIABLE
```

Add `--base-url URL` only when the supported route needs it. Keep all task-specific generation
and budget overrides out of this connection trial.

Reply words: `Use this service` with the model name and any required endpoint details, or
`Change` with their preferred choice. Explain that you write the two files in `trial/` and
create the trial project in the workspace, and nothing is sent yet; the first test later
sends three tiny requests at their provider's price. The key comes next.

## Your key

There are two routes, and the user chooses:

- **This project.** The user runs, in their own terminal,
  `genmaster --workspace PATH project configure PROJECT --section api-key`, with the trial
  project as `PROJECT`; the guided editor asks for the key there and saves it in the project's `.env`.
- **Their environment.** The user exports the variable in their own shell, so every project
  sees it — but only when the commands you run inherit that environment, which depends on how
  your host launches them. `run one-shot` creates its project as it runs, so it can only read
  the key from the environment.

When both exist, the project's key wins. Never ask for the key in the chat. Check with a
preview, never by opening `.env`: every `--dry-run` reports `credential_configured` for each
recipe, and `credential_source` says whether the key came from the project's `.env` or the
environment. `not_needed` means the recipe names no key, for an address on this computer. A preview reports that a key is present, not that it works; the first test shows
that. `false` means no approval can make a run execute; fix the key first.

Reply words: `Key entered` (you run a preview to check it is found, which spends nothing;
next, the first test) and `Use my environment` (the same check, which shows whether your
commands can see it).

## First test

Preview the trial (`run start trial --recipe trial --dry-run`), show it as the Send card, and
apply it with `run apply --id ID --yes` only on the user's `Send`. Show the three results.
This tests the credential and endpoint on these three requests; it does not establish support
for later schemas, attachments or settings.

## Close with the receipt

Tell the user what worked. Show the three trial responses and include:

- the GenMaster version and where it is installed;
- where the skill is installed, or that it was skipped;
- the folder and its workspace;
- the provider and model;
- where the key is kept (the project's `.env` or the environment), never the key;
- the trial's result;
- how to start a task: "tell me what you want done to which table";
- how to remove it all, each part the user's choice: the uninstall command, the skill folders
  the preview named, the workspace folder `genmaster/`, the trial's files in `trial/`, and the
  work record `GENMASTER.md`.

Record the receipt as a dated outcome in `GENMASTER.md`, and update Current: setup complete,
no task yet. A later session in the folder opens in Continue mode and starts a task from
the Plan card. End with a simple invitation to bring a table when they're ready.
