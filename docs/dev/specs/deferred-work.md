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

From the operator workflow closeout, 2026-11-06
(`fb83c16:docs/specs/2026-10-12-phase-10-evaluation-plan.md` in the private archive; Q5 is detailed
in `fb83c16:docs/reviews/2026-10-13-phase-10-agent-evaluation.md` in the private archive):

1. **Q5 — wheel-only discovery.** The documented wheel entry asks the agent to read the
   skill first. Autonomous wheel-only discovery and controls before the skill loads remain
   untested.

Resolved on 2026-11-06: the ambient-default key question ("an ambient `OPENAI_API_KEY` can be
sent to a configured custom endpoint") closed with the no-default rule in 0.3.26 — every
recipe names its key variable explicitly, so no ambient default can flow to any endpoint.

## Deferred from the 2026-12-06 release audit

Finding IDs refer to `docs/dev/reviews/2026-12-06-release-audit/04-adjudication.md` in git
history; each entry below stands on its own. Open items from the release itself are in
[release-follow-ups.md](release-follow-ups.md).

- **A5 — no source refresh.** A project's source is copied to `inputs/source.csv` at
  creation; `project update` and `project configure` have no source option, so corrected
  data needs a new project. A refresh command is a separate product decision; the release
  documentation states the copy and the new-project route.

## Deferred from D-003

The owner ruled on 2026-12-26 that both wait. Neither sends or charges for anything by mistake.

- **Rows known to fail can set off the ten-failure stop.** Ten rows in a row that a preview listed under
  `Will fail` stop the run (`runs/stopping.py`), so the good rows after them are not sent, although the
  preview said that they would go. A resume sends them. The rule is documented in
  `docs/reference/statuses.md`, and what counts towards it is a product decision. Due when the stop rule is
  next changed.
- **An applied preview does not always list a row that its approval held back.** When a file is missing only
  at the moment a saved preview is applied at the prompt, its row stays behind as the screen said. Previewing
  that ID again repeats the saved preview, which does not list the row; `run status` counts it as failed. The
  repair adds what was shown to the record of the approval. Due when a user meets it.

## Deferred from D-005

- **`.xls` and `.ods` files, Google Sheets links, and CSV files that are not UTF-8** are refused with what to do
  instead. Due when a user asks for one of them.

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

## Deferred from D-006

- **The terminal screens need one design: colour, alignment, structure and layout.** The owner ruled on 2026-12-27 that
  this becomes D-007, with envctl as the reference. Due right after D-006 merges.
  - Colour, as measured: six fixed greyish values (`PALETTE` in `cli/present.py`), and fixed colours of their own in the
    question prompts. On a grey see-through background (`#5e5f66`) their contrast is 1.4 to 2.3, and errors are the
    worst. envctl asks the terminal for its background, has one palette for dark and one for light, and falls back to
    the terminal's basic colours.
  - Layout: envctl's `docs/design.md`, "Design grammar", has one page per run that owns the title, the blank lines, the
    columns and the wrapping, and tests that hold real screens to those rules at 80 and 44 columns. `DESIGN.md` here has
    no rules for the terminal.
- **A script that runs the whole suite in parts at once.** D-005 and D-006 each wrote one in `.harness/staging/`. The last
  took 2 minutes, with five parts of two workers on ten cores; 16 workers made timing tests fail. Put one in the
  repository, and name it in `AGENTS.md`. Due with D-007's first task.
