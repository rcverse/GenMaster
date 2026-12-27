# Install GenMaster

At the end of this page GenMaster is on your computer and you know what else you need. You need
Python 3.12 or later on macOS or Linux. On Windows, use WSL.

If you would rather have a coding agent do this with you, start with [Work with a coding
agent](how-to/agent.md).

## Install

With [uv](https://docs.astral.sh/uv/):

```bash
uv tool install genmaster
```

`pipx install genmaster` and `pip install genmaster` also work. Check that it is there:

```bash
genmaster --version
```

You also need an API key from a model provider. The examples use Google Gemini. [Connect a
model](how-to/provider.md) covers OpenAI and services that speak the same API.

## Start your first job

There are two ways to begin.

**To learn how a job goes**, follow [Your first run](tutorial.md). It gives you twelve short
abstracts and takes you through all six steps.

**To begin with your own data**, open a terminal in a folder that holds your Excel or CSV file and a text
file with your prompt, and answer some questions:

```bash
genmaster setup
```

It uses the `genmaster` folder it finds here or in a folder above this one, and makes one here if
there is none. It asks for a project name, your data, the prompt, the columns to send and the key, and
saves the answers as a project and a recipe. It stores a key only if you answer yes to that
question. It sends nothing. When it finishes it prints the command that previews a first run,
which is where [Try a few rows](how-to/try.md) begins. Its entry lists [every question it
asks](commands/workspace.md#genmaster-setup).

## Upgrade

```bash
uv tool upgrade genmaster
```

Your workspace stays as it is. A run made with an earlier version can always be read and exported.
If the rules for sending requests have changed since, GenMaster refuses to send more rows from
that run and asks you to start a new one. If you saved the agent skill, replace it so the two
match, as [After an upgrade](commands/workspace.md#after-an-upgrade) shows.

## Remove

If you installed the skill, [remove it](commands/workspace.md#remove-the-skill) first. Then:

```bash
uv tool uninstall genmaster
```

This removes the program and leaves your workspace alone. The workspace is an ordinary folder.
Deleting it deletes the data copies, the responses and any key you saved there.
