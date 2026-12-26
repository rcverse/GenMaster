# Irreversibles — actions that wait for the user's go-ahead
<!-- seeded by harness-init · universal defaults + this repo's own entries ·
     the installed guard is generated from this file; keep them in step -->

- **Pushing to `main`**, merging a pull request included — ask first. *(It can publish the website at
  once, without waiting for the tests.)* A delta's branch, its `archive/D-NNN` tag and a `handoff/`
  branch are pushed without asking.
- **Force-pushing, and deleting or moving anything on GitHub** (branches, `v*` tags) — **never** without
  an explicit user ask naming it.
- **Rewriting pushed history** (rebase, amend, reset on a shared branch) — **never** silently.
- **Releasing** (the release workflow, a GitHub Release, PyPI) — ask first; `/release` holds the steps.
  *(PyPI never accepts the same version twice.)*
- **Paid or quota-using calls** — ask first: anything sent to a real provider,
  `GENMASTER_LIVE_GEMINI=1`, `scripts/live_canary.py`, and agent evaluations
  (`tests/e2e/agent_task.py launch`). The local stand-ins and the default reviewer need no go-ahead.
- **Deleting files** — trash over `rm`, always; bulk or recursive deletion asks first.
  *(Recoverable beats gone.)*
- **Deleting run records** (anything under a real `genmaster/` workspace) — ask first. *(They are the
  only evidence of answers someone paid for.)*
- **Discarding uncommitted work** (`reset --hard`, `clean -f`, checkout-over) — ask first.
- **Secrets** (`.env`, keys, credentials) — **never** commit or print; edits ask first.
- **Dependencies and GitHub workflows** — ask first before adding, removing or upgrading a dependency,
  or editing `.github/workflows/`.
- **Other outward actions** (repository settings, issues, messages to real people) — ask first.
  *(Published can be cached even if deleted.)* A delta's own pull request is opened without asking.
- **Writes outside the repo boundary** — ask first, unless a brief the owner approved themselves names
  the write and how it is undone. Disposable workspaces under the system's temporary folder are fine.
  *(The working tree is the sandbox; beyond it nothing is scoped.)*

## The guard

`.claude/settings.json` makes Claude Code ask before the usual commands for these, and blocks reading
`.env`. It lets a command on one file, one branch or one stash pass, and asks before the bulk and forced
forms. It matches command text, so another spelling of the same command can pass. This list is the rule;
the guard is a reminder. Other agents have only the list.
