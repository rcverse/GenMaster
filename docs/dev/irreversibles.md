# Irreversibles — actions that wait for the user's go-ahead
<!-- universal defaults + this repo's own entries -->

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
- **Deleting files** — what you made in this work goes to the trash without asking, folders included. Any
  other bulk or recursive deletion asks first. *(Recoverable beats gone.)*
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

The guard in `.claude/settings.json` refuses a few commands outright: a forced push, deleting the GitHub
repository, and opening `.env`. A command belongs there only if the owner would never say yes to it in
ordinary work here; when they do want one, give them the command to run themselves. Every other entry above
is kept by asking in chat.

The guard has no rule that asks, because a permission prompt holds the whole run until the owner answers it.
Each `Bash` refusal has one `*` at most: with two, Claude Code reads on into the rest of the line, and
`Bash(git push * -f*)` also refuses `git push origin main; rm -f notes.txt`. It matches the text of a command,
so another spelling can pass: the list is the rule.
