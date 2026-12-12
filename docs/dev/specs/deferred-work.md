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

## Evaluation limits to carry into the next evaluation

From the same closeout: the pre-release 0.3.24 rerun showed inconsistent stage headings after
setup, a live opening that used "wheel", and a separate host prompt for permission to write
the skill (the save-the-skill step in `references/setup.md` covers that prompt). Its short source lines for host-required skill quotations closed as working: the
agent followed `references/conversation.md`'s one-short-source-line rule, and its excerpts
were accurate. The 0.3.23 difference in aggregate allowed-label checks remains open. The
0.3.24 rerun used simulated replies and did not exercise a live provider.
