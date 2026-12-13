# Deferred work and open product questions

Status: living backlog. Each entry names its source; retired sources are in the private
archive repository (`fb83c16:<path>`). Nothing here is scheduled; each item needs its own
approval before work starts.

## Deferred engineering

**F11 — module decomposition of `app/runs.py`** (from the 2026-10-11 maintainability and
usability review, `fb83c16:docs/specs/2026-10-11-maintainability-and-usability-memo.md` in the private archive).
`app/runs.py` combines many workflows; the single-job executor nests preparation, retries,
finalization, and interruption handling. The review round deliberately deferred this: no
wholesale decomposition, and the existing app layer and execution/storage ownership remain
intact. When a concrete change needs it, split cohesive responsibilities; concentrate
duplicated completion rules only if the change reduces caller knowledge and keeps live
state and event-folded state equivalent. Moving functions alone is insufficient.

## Open product questions

From the phase-10 skill review (`fb83c16:docs/specs/agent-surface-hardening-plan.md` in the private archive,
recorded as out-of-scope findings, not fixed):

1. **A supported reader for one-recipe sample runs.** Sample runs compare two or more
   recipes; a one-recipe sample run has no reader. Also question 1 of the four product
   questions recorded in
   [the validation-workflow skill memo](2026-10-12-validation-workflow-skill-memo.md),
   which owns that list.
2. **`stop_run`'s unreachable `genmaster sample run` entry.** `stop_run`
   (`src/genmaster/app/runs.py`) accepts `sample run` as a lock owner, but the entry is
   unreachable because it resolves production runs only.

From the operator workflow closeout, 2026-11-06
(`fb83c16:docs/specs/2026-10-12-phase-10-evaluation-plan.md` in the private archive; Q5 is detailed
in `fb83c16:docs/reviews/2026-10-13-phase-10-agent-evaluation.md` in the private archive):

3. **Q5 — wheel-only discovery.** The documented wheel entry asks the agent to read the
   skill first. Autonomous wheel-only discovery and controls before the skill loads remain
   untested.

Resolved on 2026-11-06: the ambient-default key question ("an ambient `OPENAI_API_KEY` can be
sent to a configured custom endpoint") closed with the no-default rule in 0.3.26 — every
recipe names its key variable explicitly, so no ambient default can flow to any endpoint.

## Deferred from the 2026-12-06 release audit

Finding IDs refer to `docs/dev/reviews/2026-12-06-release-audit/04-adjudication.md` in git
history; each entry below stands on its own. Open items from the release itself are in
[release-follow-ups.md](release-follow-ups.md).

- **C3 — raw log lines in the human console.** During a run, loguru lines such as
  `… | ERROR | run=… job=0003 attempt=attempt_001 | attempt_failed …` interleave with the
  progress display, although the Attention block reports the same failure. Keep that sink out
  of the human console, or show only the Attention block.
- **C4 — remedies with placeholders.** Some remedies print `PROJECT RUN` where the names are
  known (the partial-export refusal: `genmaster run export PROJECT RUN --allow-partial`), and
  none carries the `--workspace` the user passed. Fill in known names and carry the option.
- **C5 — yes/no facts shown as `On`/`Off`.** Workspace `Exists Off`, API key `Configured Off`
  and export `Partial On` are facts, not switches; `yes`/`no` reads better.
- **A7 — a partial export marks nothing.** A partial export writes only rows with an
  exportable answer (6 rows gave 4), with no marker for the rest. An optional status column
  would let a user who joins on their key see why a row is blank. The README's export and
  join description belongs to the release documentation rewrite.
- **A5 — no source refresh.** A project's source is copied to `inputs/source.csv` at
  creation; `project update` and `project configure` have no source option, so corrected
  data needs a new project. A refresh command is a separate product decision; the release
  documentation states the copy and the new-project route.

## Evaluation limits to carry into the next evaluation

From the same closeout, the pre-release 0.3.24 rerun showed:

- a live opening that used "wheel"; the release documentation makes PyPI the default install
  source, and the next evaluation should observe the opening;
- a separate host prompt for permission to write the skill, which the save-the-skill step in
  `references/setup.md` covers;
- inconsistent stage headings after setup, which led to fixed card headings in the pre-release
  0.3.29; the next evaluation should observe them;
- short source lines for host-required skill quotations, which closed as working: the agent
  followed `references/conversation.md`'s one-short-source-line rule, and its excerpts were
  accurate.

The 0.3.23 difference in aggregate allowed-label checks is addressed in the skill text
(`references/stages.md`: count answers outside a closed set before showing the card) and
awaits behavioural observation. The 0.3.24 rerun used simulated replies and did not exercise a
live provider.
