# Install and first run

This page takes you from nothing installed to one exported result. The first run uses two short
rows, so it costs very little.

If you would rather have a coding agent do this with you, start with [Work with a coding
agent](how-to/agent.md).

## Install

You need Python 3.12 or later on macOS or Linux. On Windows, use WSL. With
[uv](https://docs.astral.sh/uv/):

```bash
uv tool install genmaster
```

`pipx install genmaster` and `pip install genmaster` also work. Check that it is there:

```bash
genmaster --version
```

You also need an API key from a model provider. The examples use Google Gemini.
[Connect a provider](how-to/provider.md) covers OpenAI and services that speak the same API.

## Set up with questions

In a folder that holds your CSV file and a text file with your instructions, run:

```bash
genmaster setup
```

It asks for a project name, your data, the instructions, the columns to send and the key, and
saves the answers as a project and a recipe. Tick columns with the space bar. It uses Google
Gemini and a default model unless you answer yes to `Customize generation settings?`, which is
where you choose another. It sends nothing. When it finishes it prints the command that previews a
first run. This is the quickest way to start with your own data.

The rest of this page does the same with ordinary commands, so you can see each part.

## Set up with commands

Start somewhere other than the folder where you ran `setup`, because GenMaster would use the
workspace it finds there. Make a folder with two rows of data and one line of instructions:

```bash
mkdir genmaster-demo
cd genmaster-demo
mkdir prompts
cat > papers.csv <<'CSV'
title,abstract
Local example A,A short example about learning.
Local example B,A short example about feedback.
CSV
cat > prompts/system.txt <<'PROMPT'
Summarise each row in one sentence. Use only the supplied title and abstract.
PROMPT
```

Create a project from the data, and a recipe that says what to do with it:

```bash
genmaster project create papers --data papers.csv
genmaster recipe create papers summary \
  --prompt-mode default --prompt-instructions prompts/system.txt \
  --field title --field abstract --no-structured-output --api-key-env GEMINI_API_KEY
```

GenMaster now has a folder called `genmaster` beside your files. It holds its own copy of the data
and everything it does from here on.

Give it the key. The command asks for the value, hides what you type and saves it in the project:

```bash
genmaster project configure papers --section api-key
```

If the variable `GEMINI_API_KEY` is already set in your shell, you can skip this. Never put a key
in a command or paste it into a chat.

## Preview, then run

```bash
genmaster run start papers --recipe summary --limit 2 --dry-run
```

Nothing has been sent yet. The preview shows how many rows would go, to which service and model,
and which columns they carry. It ends with an ID.

> [!IMPORTANT]
> The next command sends the two rows to your provider, which may charge you for them.

Replace `ID` with the one from your preview:

```bash
genmaster run apply --id ID --yes
```

If the result shows `failed_request`, for example because of a wrong key, see [Deal with failed
rows](how-to/failures.md). Otherwise it names the run. Use that name in place of `RUN`:

```bash
genmaster run export papers RUN
```

This prints the path of an Excel workbook with your two columns and the answers beside them.

## Upgrade or remove

```bash
uv tool upgrade genmaster
```

Your workspace stays as it is. A run made with an earlier version can always be read and exported.
If the rules for sending requests have changed since, GenMaster refuses to send more rows from
that run and asks you to start a new one. If you saved the agent skill, replace it so the two
match, as [After an upgrade](commands/workspace.md#after-an-upgrade) shows.

`uv tool uninstall genmaster` removes the program and leaves your workspace alone. The workspace is
an ordinary folder. Deleting it deletes the data copies, the answers and any key you saved there.

Next, work through [the tutorial](tutorial.md), which checks the answers of a real job before
running the rest.
