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

You also need an API key from a model provider, or [a model on your own
computer](how-to/local-models.md), which needs none. The examples use Google Gemini. [Connect a
model](how-to/provider.md) covers OpenAI and services that speak the same API.

## Start your first job

There are two ways to begin.

**To learn how a job goes**, follow [Your first run](tutorial.md). It gives you twelve short
abstracts, a quick way to the first five answers, and then all six steps.

**To begin with your own data**, open a terminal in the folder that holds your Excel or CSV file, and answer six
questions:

```bash
genmaster setup
```

It uses the `genmaster` folder it finds here or in a folder above this one, and makes one here if
there is none. It asks for your data, your prompt, the columns to send, what should come back, the model and the
key. You can type the prompt there. It saves nothing until you agree to its summary, and it sends nothing. It ends
with a preview of your first five rows and the command that sends them, which is where [Read the
responses](how-to/try.md#read-the-responses) begins. Its entry lists [every question it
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
