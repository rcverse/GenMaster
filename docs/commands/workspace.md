# Setup, workspace and skill commands

## Global options

<!-- cli: genmaster -->

```text
genmaster [GLOBAL OPTIONS] COMMAND
```

| Option | Value | Default | What it does |
| --- | --- | --- | --- |
| `--version` |  |  | Print the installed GenMaster version and exit. |
| `--workspace` | `WORKSPACE` |  | GenMaster workspace directory. It contains the projects directory. |
| `--output` | `OUTPUT` | `OutputFormat.HUMAN` | Output format: human or jsonl. |
| `--no-input` |  |  | Disable prompts without granting spend or destructive permission. |
| `--install-completion` |  |  | Install completion for the current shell. |
| `--show-completion` |  |  | Show completion for the current shell, to copy it or customize the installation. |

<!-- /cli -->

## genmaster setup

<!-- cli: genmaster setup -->

```text
genmaster setup
```

<!-- /cli -->

## genmaster skill

<!-- cli: genmaster skill -->

```text
genmaster skill [OPTIONS]
```

| Option | Value | What it does |
| --- | --- | --- |
| `--agent` | `AGENT` | Install for one agent only: claude (a real copy in ~/.claude/skills) or agents (~/.agents/skills). Omit for ~/.agents/skills plus a ~/.claude/skills symlink. |
| `--print` |  | Print the skill with absolute reference paths; installs nothing. |
| `--force` |  | Grant permission to replace an installed skill that differs. |
| `--dry-run` |  | Show what would be installed without writing anything. |
| `--yes` |  | Grant permission to install; required headlessly. |

<!-- /cli -->

## genmaster workspace

<!-- cli: genmaster workspace -->

```text
genmaster workspace
```

<!-- /cli -->
