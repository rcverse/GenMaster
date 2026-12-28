# D-003 trustworthy-previews — closed 2026-12-26
normal · opened 2026-12-26
full record: tag `archive/D-003` — the log at
`git show archive/D-003:deltas/D-003-trustworthy-previews/D-003-status.md`, each task's evidence in its
commit, `git log archive/D-003`

**Delivered.** A preview describes the rows of this send and nothing else: their counts, recipes, files and
request fields. An approval sends only what its preview said would go. `run inspect --answers` leaves out rows
never sent, `--source-column` limits the columns shown, and the agent's skill gives each reading permission its
commands. Rows of a batch that ended without results count as possibly billed. Five small faults are gone.

**How it went.** The owner approved the subject and ruled on four calls, one against the recommendation: an
agent reads less through the program, not through skill text alone. The build ran under delegation. Codex
reviewed T1 to T5 (7 must-fix) and the whole delta (16). A missing file that arrives late first refused the
whole preview; after the second review its row stays behind and the others go. A late review of the repairs was
stopped by OpenAI's own filter before it replied. Its log showed eight more faults, repaired in T15 and T16,
which no outside reviewer has read.

**Where the results live.** Previews: `docs/how-to/try.md` and `docs/reference/output.md`. Reading:
`docs/commands/run.md` and the skill's `SKILL.md`, "Ask before you look at the data". Corrected JSON values:
`docs/dev/decisions/2026-12-26-preview-values-corrected-in-place.md`. The runs before and after, with the
script that makes them: `D-003-demonstrations.md` and `demonstrate.py` in the folder at the tag.

**Left out.** The ten-failure stop, and a replayed preview that misses a held row:
`docs/dev/specs/deferred-work.md`. The Send card's facts and guided setup:
`docs/dev/specs/operator-experience-backlog.md`. Release notes, dependencies and clips:
`docs/dev/specs/release-follow-ups.md`. Not tried: a live provider, and the changed skill with a live agent.
