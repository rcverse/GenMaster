# `genmaster setup`, `workspace` and `skill`

The workspace is the `genmaster` folder that holds your projects. These commands set up a first
project by asking questions, show which workspace you are in, and give a coding agent its
operating instructions. For the job in order, see [Your first run](../tutorial.md) and [Work with a
coding agent](../how-to/agent.md).

The global options apply to every GenMaster command. No command on this page sends data or costs
money.

## Global options

The options that set the workspace, the output format and prompting for any GenMaster command.

<!-- cli: genmaster -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Nothing. `--install-completion` writes shell completion files. | Yes. |

```text
genmaster [GLOBAL OPTIONS] COMMAND
```

```bash
genmaster --version
```

| Option | What it does |
| --- | --- |
| `--version` | Print the installed GenMaster version and exit. |
| `--workspace PATH` | GenMaster workspace directory. It contains the projects directory. |
| `--output OUTPUT` | Output format: human or jsonl. One of `human`, `jsonl`. Default: `human`. |
| `--no-input` | Disable prompts without granting spend or destructive permission. |
| `--install-completion` | Install completion for the current shell. |
| `--show-completion` | Show completion for the current shell, to copy it or customize the installation. |

<!-- /cli -->

**Result.** The command after them runs with these settings. Global options go before the command
name:

```bash
genmaster --workspace ~/study/genmaster run list review
```

Placed after it, they are refused with `No such option` and exit status 2.

`--output jsonl` also turns on `--no-input`. With either one, GenMaster never asks a question. A
command that needs a permission then fails unless you gave the matching option, such as `--yes`.

`--install-completion` writes a completion file in your home folder and may add a line to your
shell's start file.

See also: [Run it from a script](../how-to/scripts.md), [Output and exit
statuses](../reference/output.md).

### How the workspace is found

The workspace is the folder that holds your projects. GenMaster chooses it like this:

1. With `--workspace`, it uses that path. The folder need not exist yet.
2. Otherwise it looks at the current folder, then each folder above it. A folder qualifies if
   it is named `genmaster` and holds `projects/`, or if it has a folder named `genmaster`
   inside it, even an empty one.
3. If none qualifies, it uses `genmaster` inside the current folder. Creating your first
   project creates it.

The search reaches up as far as it can, so a `~/genmaster` folder serves every folder under
your home. On macOS the names are not case-sensitive by default, so a checkout of the source
code named `GenMaster` also matches.

## `genmaster setup`

Guides you through creating a project, a first recipe and its key, by asking questions.

<!-- cli: genmaster setup -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | A project and, if you choose, a recipe and the key in its `.env`. | No. It asks questions at a terminal. |

```text
genmaster setup
```

```bash
genmaster setup
```

<!-- /cli -->

**Result.** A project and, if you wish, a first recipe and the project's key. Setup ends by
printing a preview command for 20 rows. That command leaves out `--workspace`, so add it if you
gave it to `setup`. Setup does not make the recipe the project's default.

Run it in the folder that holds your files. With `--no-input`, `--output jsonl` or no terminal it
fails. Use [`project create`](project.md#genmaster-project-create) and
[`recipe create`](recipe.md#genmaster-recipe-create) there.

It asks about the project first:

1. `Project name`
2. `Source type`: Table, Folder, Named columns or Empty source
3. One of these, by source type:
   - `Source file`, from the Excel and CSV files in the current folder or another path, then `Sheet` when
     several sheets hold data
   - `Source folder`, then `Include subfolders?`, which defaults to no
   - `Column names`, separated by commas
   - nothing, for an empty source

The project is saved at this point. [Bring your data](../how-to/data.md) explains the four
sources.

Then it asks about the recipe:

1. `Create the first recipe now?`
2. `Recipe name`, default `default`
3. `Prompt mode`: Default or Customized
4. The prompt files. Default mode asks for `Prompt file`, then `Add user suffix file?`
   and the file. Customized mode asks for `User prompt file`, then
   `Add system prompt file?` and the file.
5. `Choose the columns to send`: the space bar selects a column, or Tab in a list of more than ten.
   Select none to send only files
6. `Which columns hold files to attach?`, selected the same way. If you chose nothing in either list,
   both are asked again
7. `Extra settings column`
8. `Customize generation settings?`, default no
9. `API format`, if you said yes
10. `Structured output?`. If yes, `Schema mode` and `Schema file`, then for the
    OpenAI formats `Request strict schema enforcement?`, unless the schema goes in the prompt
11. If you are customising: `Model`, `Base URL`, `Max output tokens`, `Thinking level`,
    `Media resolution`, `Concurrency`, `Retry count` and `Seconds to wait for each response`. A
    question the format has no use for is left out.
12. `API key environment variable`
13. A review, then `Save this recipe?`

If you do not customise, the recipe uses the Gemini format and GenMaster's default model. Check
the model in the review.

Last, it asks about the key:

1. `Store an API key for this project now?`, default no
2. If yes, the key, hidden as you type. An empty answer stores nothing.

If you stop partway, what was already saved stays. To finish the recipe, run
[`recipe configure`](recipe.md#genmaster-recipe-configure). After an error such as a project name
that is taken, setup exits without listing what it saved. Check with `genmaster project list`.

See also: [Your first run](../tutorial.md), [Write a recipe](../how-to/recipe.md), [Connect a
model](../how-to/provider.md).

## `genmaster skill`

Installs or prints the skill, which is the operating instructions a coding agent follows.

<!-- cli: genmaster skill -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | The skill, in your agent skills folders. With `--remove`, deletes it from there. With `--print` or `--dry-run`, nothing. | Yes. |

```text
genmaster skill [OPTIONS]
```

```bash
genmaster skill
```

| Option | What it does |
| --- | --- |
| `--agent AGENT` | Install for one agent only: claude (a real copy in ~/.claude/skills) or agents (~/.agents/skills). Omit for ~/.agents/skills plus a ~/.claude/skills symlink. With `--remove`, the one agent to remove it for. One of `claude`, `agents`. |
| `--print` | Print the skill with absolute reference paths; installs nothing. |
| `--remove` | Delete the installed skill: only a copy or link that GenMaster installed, after showing what would go. |
| `--force` | Grant permission to replace or remove an installed skill that differs. |
| `--dry-run` | Show what would be installed or removed, and whether an installed copy differs. |
| `--yes` | Grant permission to install or remove; required headlessly. |

<!-- /cli -->

**Result.** Without `--print` or `--remove`, the command installs these:

| Command | What it writes |
| --- | --- |
| `genmaster skill` | A copy in `~/.agents/skills/genmaster`, and a link to it at `~/.claude/skills/genmaster`. |
| `genmaster skill --agent agents` | The copy in `~/.agents/skills/genmaster` only. |
| `genmaster skill --agent claude` | A real copy in `~/.claude/skills/genmaster` only. |

If one of those skills folders is a link to the other, both paths are the same folder. Plain
`genmaster skill` then writes the one copy, and the list of targets shows the second path as
`same folder`.

It first lists each target with one of three states:

| State | Meaning |
| --- | --- |
| `create` | Nothing is there, or only a link that points to itself. |
| `current` | The copy matches this version file for file, or the link points to the right place. |
| `would_replace` | Anything else: another version, an edited or added file such as `.DS_Store`, a folder where a link belongs, or a relative link. |

`--dry-run` stops after that list. A `would_replace` target needs `--force`, or the command
refuses before writing anything. Installing also needs your approval: `--yes`, or your answer
in a terminal. `--force` does not stand in for `--yes`. If every target is `current`, nothing
is asked or written.

`--print` writes `SKILL.md` to the screen, with its links to the reference files turned into
full paths inside the installed package. It takes no other option. The command reads and writes
only local files.

With `--output jsonl`, the `plan` record lists `targets`, each with `path`, `kind`, `link_to` and
`state`, beside `source`, `version`, `force_required` and `same_folder`, which is `null` unless
one copy serves both paths. `installed_version` is the version of a copy that differs, or null.
The result gives each target an `outcome` of `installed` or `current`.
`--print` returns `text` and `package_path`.

See also: [Work with a coding agent](../how-to/agent.md).

### After an upgrade

The installed skill carries the version number, so an upgrade of GenMaster makes your copy
differ. [`genmaster workspace`](#genmaster-workspace) says so. Check it, with the same `--agent`
choice as before:

```bash
genmaster skill --dry-run
```

The check shows the old copy like this, with paths shortened. The line cut here gives the version of
that copy and of this GenMaster:

```console
$ genmaster skill --dry-run
[...]
◇ Targets
  would_replace copy  ~/.agents/skills/genmaster
[...]
  current symlink     ~/.claude/skills/genmaster
  points to           ~/.agents/skills/genmaster
◆ GenMaster · Skill
  Dry run — nothing was executed.
```

> [!WARNING]
> `--force` deletes the old target and keeps no backup. Any edits or extra files in it are
> lost.

Then replace it:

```bash
genmaster skill --force --yes
```

### Remove the skill

See what would be deleted:

```bash
genmaster skill --remove --dry-run
```

Then delete it:

```bash
genmaster skill --remove --yes
```

GenMaster deletes only a copy or link that it installed. Anything else in those places is listed as
`keep` and stays. A copy that differs from this version may hold your own changes, so it also needs
`--force`. That includes a copy from an older version. With `--agent`, only that agent's copy goes,
and a link to it. Remove the skill before you uninstall GenMaster.

With `--output jsonl`, the `state` of each target is `remove`, `remove_changed` or `keep`, and its
`outcome` is `removed` or `kept`.

## `genmaster workspace`

Shows which workspace a command run here would use.

<!-- cli: genmaster workspace -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Nothing. | Yes. |

```text
genmaster workspace
```

```bash
genmaster workspace
```

<!-- /cli -->

**Result.** The workspace's path, whether it exists and how many projects it holds. If a skill that
GenMaster installed differs from this version, a `Skill` line says so and names the command to
check it. The command creates nothing and exits 0 even when there is no workspace.

```console
$ genmaster workspace
◆ GenMaster · Workspace

◇ Workspace
  Root      ~/caffeine-review/genmaster
  Exists    yes
  Projects  1
```

With `--output jsonl` the fields are `workspace_root`, `exists`, `project_count` and
`skill_differences`.

See also: [How the workspace is found](#how-the-workspace-is-found), [Files and run
records](../reference/files.md).
