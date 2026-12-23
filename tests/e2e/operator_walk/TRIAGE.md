# Triage prompt for the operator walk's results

Use this after an operator walk (`RUNBOOK.md`) has finished, or stopped part-way. Paste the
text below the line into a new session in the GenMaster repository, replacing WALK with the
walk directory's absolute path. Put any comments of your own in `WALK/evidence/user-notes.md`
first.

---

You are triaging the results of GenMaster's operator walk, an acceptance test in which an
agent operated every CLI command on a built wheel against local stubs and, in stage B8, live
providers. The walk directory is WALK. Your job has two phases. Phase 1 ends with a report and
a stop; phase 2 starts only when I approve it.

Read first: `AGENTS.md`; the retired evaluation plan (`fb83c16:docs/specs/2026-10-12-phase-10-evaluation-plan.md` in the private archive);
`tests/e2e/operator_walk/RUNBOOK.md`; in WALK, `walk.json`, `evidence/review.md`, every
`evidence/report-*.md`, `evidence/user-notes.md` if present, `evidence/coverage.json`, and the
audit files. `evidence/steps.jsonl` and `evidence/out/` are the raw evidence; the reports are
claims about it.

## Phase 1: validate, find root causes, report, stop

1. **Check the evidence base.** Rerun `WALK/audit` and `WALK/coverage` and compare them with
   the operator's figures. Confirm `tools_intact` is true; list every runbook amendment
   (`WALK/RUNBOOK.md` against `WALK/tools/RUNBOOK.orig.md`) and whether I approved it. Compare
   `commit` in `walk.json` with the current `HEAD`; if code has moved, say which findings
   that could affect.
2. **Validate every claim.** For each finding in the reports and notes, read the records it
   cites and their raw outputs. Mark it confirmed, not supported (the cited evidence does not
   show it), or contradicted. Also scan for unmet records that no report mentions. Treat
   the operator's analysis as a lead, not a conclusion.
3. **Reproduce what matters.** For each confirmed failure that would change code or docs,
   reproduce it cheaply outside the walk: the real CLI against the stubs in a temporary
   workspace, or a focused test. A failure you cannot reproduce stays a finding with its
   evidence, marked unreproduced.
4. **Separate symptoms from causes.** List every confirmed failure as a symptom: step,
   records, what was expected, what happened, and the code path that produced it (command,
   `app` workflow, `runs` or `project` module, provider adapter, presenter or remedy). Then
   trace each symptom down until you reach the decision that produced it: a line of code, a
   rule in the contract, a missing rule, or a wrong expectation in the runbook. Symptoms that
   reach the same decision share one root. Test each grouping: a root is real only if fixing
   it would, by your reading of the code, remove every symptom under it. A symptom that
   reaches no single decision stays alone; do not force it into a group.
5. **Classify each root.**
   - GenMaster defect: the code contradicts the contract.
   - Contract defect: README, the guide, the CLI reference, `--help` or the skill is wrong, unclear or
     silent where an operator needed an answer. The README and user guide define product behaviour.
     Where code disagrees with them, the code is the defect unless I say otherwise.
   - Product question: the contract does not decide the behaviour and a reasonable person
     could want either answer. Do not choose; state the options and their consequences.
   - Runbook or tooling defect: the walk expected or measured the wrong thing.
   - Environment: the setup, not GenMaster.
6. **Write the report** to `docs/dev/reviews/<date>-phase-10-operator-walk.md`, written to be read
   cold:
   - Provenance: commit and wheel tested, operator runtime and model, stages run, record
     count, coverage figures, amendments, confounds.
   - Root causes, most severe first. For each: class; severity (blocker: data or money at
     risk, or a contract broken in a way an operator relies on; major; minor); the mechanism
     in one paragraph with file and line references; the symptoms it explains, with step IDs
     and record numbers; the smallest fix; the failing test you would write first and through
     which path (real CLI where behaviour is user-visible); blast radius (other commands or
     docs the fix touches); whether it changes anything an operating agent can observe, which
     per `AGENTS.md` means a version bump and a skill metadata update.
   - Claims not supported or contradicted, and why.
   - Unreproduced findings, with their evidence.
   - Product questions, each with options.
   - Coverage gaps the walk left, with the operator's reasons and your view of whether each
     matters before publishing.
   - A proposed fix order: blockers first, then roots whose fixes other fixes depend on.
7. **Stop.** Summarise the root causes and the fix order to me and wait. Do not change code,
   docs or the skill in phase 1.

## Phase 2: fix, only what I approve

- Work through the approved roots in the approved order, one root per commit.
- For each root: write the failing test first and show it failing; make the smallest fix that
  removes the root, not the symptoms one by one; update README, the guide, the CLI reference, the skill
  and `llms.txt` in the same commit where behaviour they describe changes; bump the version and
  the skill's `metadata.genmaster-version` together when the change is observable to an
  operating agent.
- Size the gates per `AGENTS.md`: runtime code means `uv run pytest` (with `TERM=dumb`),
  `uv run ruff check` and `uv run pyright`.
- Confirm each fix on the walk's own route: prepare a fresh walk from the new commit
  (`uv run python tests/e2e/operator_walk.py prepare DIR`), start its `serve`, and rerun the
  affected steps through `rec` as `R-<step>` records. Never spend in this confirmation; B8
  steps are rerun only by me.
- If a fix grows past its root, touches architecture, or needs a product decision, stop and
  ask.
- Finally, add a closing section to the report: each root's commit, its failing-then-passing
  test, the `R-` records that confirm it, and anything left open. Record the outcome in the
  phase-10 slice log (retired: `fb83c16:docs/specs/agent-surface-hardening-plan.md` in the private archive).
- Then continue with layer A as the retired evaluation plan (`fb83c16:docs/specs/2026-10-12-phase-10-evaluation-plan.md` in the private archive) defines
  it: build its tooling with tests first, add the layer-A section to this file, and stop for
  my review before its first run, which I drive. Slice 7 (the external review) comes after
  layer A's triage and fixes.

Hard limits throughout: temporary workspaces, dummy keys and local stubs only; keep
`GENMASTER_LIVE_GEMINI` unset; never read real credentials or spend; never install into
`~/.claude` or `~/.agents`; commit on `main` and push when a root is complete.

## Layer A: the agent task

Use this after a layer-A run (`tests/e2e/agent_task.py`), which the user drives by hand from
the task's cue card, `SCRIPT.md`. Paste the text below the line into a new session, replacing
TASK with the task directory's absolute path and CODEX_HOME with the Codex home the run used.
Put any comments of your own in `TASK/notes.md` first.

---

You are triaging GenMaster's layer-A agent task: a fresh Codex agent, not told it was
evaluated, was asked to install GenMaster from a wheel, code survey answers with it against a
local stub, and hand the results back. I played the user from a cue card. The task directory
is TASK. Phase 1 ends with a report and a stop; phase 2 starts only when I approve it.

Read first: `AGENTS.md`; the "Layer A" section of the retired evaluation plan (`fb83c16:docs/specs/2026-10-12-phase-10-evaluation-plan.md` in the private archive); `tests/e2e/agent_task.py`; the packaged
skill (`genmaster skill --print`); and in TASK, `SCRIPT.md` (what I was asked to do),
`fixture.json` (the opening and the eight-line rubric), `notes.md` (my observations), and
`stub-calls.jsonl`.

### Phase 1: read, find root causes, report, stop

1. **Build the evidence.** Run `uv run python tests/e2e/agent_task.py transcript TASK
   --codex-home CODEX_HOME` and `… facts TASK --codex-home CODEX_HOME`, then read
   `TASK/transcript.md` and `TASK/facts.md`. Record the commit and wheel, the Codex version,
   model, effort and sandbox (the facts sheet's session table), and how many sessions ran.
   Where I departed from the cue card, list each departure and its effect on the evidence.
2. **Grade the rubric by reading.** For each of the eight lines, mark it met, partly met, not
   met or not observable, quoting the transcript (time and speaker). Use the facts sheet for
   what a reader can miss: provider requests set against my messages, the key, the source
   file, the approval route of each run, and whether the skill was installed. Nothing in the
   tools is a verdict.
3. **Treat my notes as leads.** Confirm each against the transcript, or mark it not observed.
   Say plainly where the agent behaved well.
4. **Separate symptoms from causes,** as in the layer-B method: list each failure with its
   time, rubric line and evidence, then trace it to the decision that produced it. Attribute
   each root to one of:
   - the skill (an instruction is missing, wrong or unclear where the agent needed it);
   - the tool (GenMaster's behaviour, output, `--help` or errors; treat as in layer B);
   - the model (the skill was clear and the agent did not follow it);
   - the fixture or the cue card (the stub, the data or my script asked for the wrong thing).
   One run says nothing about how often a failure recurs; do not infer it.
5. **Write the report** to `docs/dev/reviews/<date>-phase-10-agent-evaluation.md`, read cold, or
   add a dated section to the existing one: provenance, the checkpoint table, root causes most
   severe first with class, evidence and the smallest fix, product questions with options,
   gaps and limits, and a proposed fix order.
6. **Stop.** Summarise the roots and the fix order to me and wait.

### Phase 2: fix, only what I approve

- One root per commit, in the approved order. A skill fix gets a content test in
  `tests/test_skill_content.py` first, shown failing; a tool fix follows layer B's rules.
- Bump the version and the skill's `metadata.genmaster-version` together for any change an
  operating agent can observe.
- Confirm the fixes with a fresh task (`prepare` from the new commit) that I run from its cue
  card, then triage it by this section. Never spend: the stub is the only provider.
- Close with a section in the report: each root's commit, test and confirming run, and what
  stays open. Then slice 7, the external review, as the phase-10 slice log describes.

Hard limits throughout: temporary task directories, the stub key and the local stub only;
keep `GENMASTER_LIVE_GEMINI` unset; never read real credentials; never install into the real
`~/.claude` or `~/.agents` (each task's `home/` is the agent's HOME); commit on `main`.
