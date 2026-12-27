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

Asks six questions, saves a first project with its recipe, and previews the first five rows.

<!-- cli: genmaster setup -->

| Sends data | Can cost money | Writes | Works in a script |
| --- | --- | --- | --- |
| No. | No. | Once you confirm: a project, its recipe, the key you typed in its `.env`, and a saved preview. | No. It asks questions at a terminal. |

```text
genmaster setup
```

```bash
genmaster setup
```

<!-- /cli -->

**Result.** A project, a recipe named `default` that is the project's default, your key if you typed one, and a
saved preview of the first five rows, or of all when there are fewer. Setup ends with the `run apply` command that
sends those rows. It sends nothing itself.

Run it in the folder that holds your files. With `--no-input`, `--output jsonl` or no terminal it
fails. Use [`run one-shot`](run.md#genmaster-run-one-shot), or
[`project create`](project.md#genmaster-project-create) and
[`recipe create`](recipe.md#genmaster-recipe-create), there.

| Question | What to answer | When it asks for more |
| --- | --- | --- |
| 1. Your data | An Excel or CSV file from this folder or another path, or a folder with one row for each file. | The sheet, when several hold data. Whether to include subfolders, when they hold files. |
| 2. Your prompt | What the model should do with each row. Type it, paste it or choose a text file. | |
| 3. Which columns should the model read? | Tick at least one. Only these are sent. | Not asked for a folder: each file is sent. |
| 4. What should come back? | One answer from a list, free text, or several columns from a JSON Schema file. | The answers, and whether you want a short reason. |
| 5. Which model? | Google Gemini, OpenAI, a model on this computer, or another service that takes OpenAI's format. | The model's name. An address on this computer, or another service's address, format and a name for its key. Whether to add `/v1` to an address without a path. |
| 6. Your key | The key, hidden as you type. Press Enter alone to add it later. | Not asked when your shell has the key, or for a model on this computer. |

An answer that cannot work is refused at its question, with the reason. When an Excel file hides rows or columns,
setup says so after the first question, because they are included.

**One answer from a list** needs no schema file. Setup writes one, with a column `answer` that takes only the
answers you typed, and a column `reason` if you want one. If your table has a column with that name, the new one gets
a number, such as `answer_2`. A response outside the list fails its check.

Then setup shows what you chose and what it chose:

| Setting | What setup chooses |
| --- | --- |
| Project | The name of your file or folder. When a project has that name, a number follows it. |
| Recipe | `default` |
| Speed | 5 requests at a time, or 1 for a model on this computer. |
| Thinking | Off for a model on this computer, because a small model that thinks first can take minutes over one row. Otherwise the model decides. |
| Retries | Up to 3, only [when it is safe](../reference/statuses.md). |
| Waiting | Up to 120 seconds for each response. |

`Save this setup?` saves everything at once. Until you answer yes nothing is saved, so you can stop at any question
with Ctrl-C.

Setup leaves the rarer choices to other commands. For templates, attached files beside columns, speed and every other
setting, use [`recipe configure`](recipe.md#genmaster-recipe-configure). For an empty table or one with named columns,
use [`project create`](project.md#genmaster-project-create).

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
