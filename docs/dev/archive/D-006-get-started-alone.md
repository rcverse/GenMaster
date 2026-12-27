# D-006 get-started-alone — closed 2026-12-27
normal · opened 2026-12-27
full record: tag `archive/D-006` — the log at
`git show archive/D-006:deltas/D-006-get-started-alone/D-006-status.md`, each task's evidence in its
commit, `git log archive/D-006`

**Delivered.** `genmaster setup` asks six things, chooses the rest and shows it, and ends at the saved preview of the
first five rows with the command that sends them. A coding agent takes a newcomer the same way in the conversation. A
model on the user's own computer needs no key. The home page, the README and the tutorial start with this way, and say
why not to just ask an agent.

**How it went.** The brief changed once: "one answer from a list" was built, and the owner took it out after the first
try-out, because it did the same as a schema file. A trial with Ollama led setup to turn thinking off for a local model:
five rows went from almost six minutes to 14 seconds. Codex reviewed the key handling (repaired in T10) and the whole
delta (9 must-fix, repaired in T11). No outside reviewer has read T11 to T13. The Ollama trial and the agent's
conversation were not repeated after the answer list went.

**Where the results live.** Setup: `docs/commands/workspace.md`, with the code in `app/setup.py` and
`cli/guided/setup.py`, and `tests/e2e/test_setup_walk.py`. Local models: `docs/how-to/local-models.md` and
`tests/e2e/test_local_address.py`. The agent's way: `references/first-task.md` in the skill. What was shown, and the
two conversations: `D-006-demonstrations.md` and `D-006-agent-conversations.md` in the folder at the tag.

**Left out.** The terminal's design, which becomes D-007: `docs/dev/specs/deferred-work.md`. G4 to G11, dark mode, a real
provider's example and the GitHub page's links: `docs/dev/specs/improvement-backlog.md`. What to settle and say at the
next release: `docs/dev/specs/release-follow-ups.md`.
