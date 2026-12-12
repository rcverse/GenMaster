# GenMaster first public release — audit brief (purpose fit and claims)

Prepared: 2026-12-06. Reviewer: the `gate-reviewer` agent (Opus, xhigh effort), dispatched by
the main session at the owner's request. This audit stands in for phase 10's whole-phase
external review, which never ran. A separate pass covers the installed-package walk and
publishing checks; its report is not yours to read.

## What you are reviewing and why

Repository: the checkout you start in. Branch `main`, commit `93727ea`, package version
0.3.29. Start by recording `git rev-parse HEAD`, the branch and `git status --short`. The
untracked folder `docs/dev/reviews/2026-12-06-release-audit/` belongs to this audit. Read
only this brief in it; do not open any other file there.

The owner is preparing GenMaster's first public release. The GitHub repository becomes public,
with its full history, and the package is published to PyPI under the MIT licence. A
newcomer will meet the project through the GitHub page, the PyPI page, `pip install
genmaster`, the README and, if they work through a coding agent, `docs/for-agents.md` and
the packaged operator skill.

Your job is to judge, from first principles, whether what that newcomer meets serves the
purpose GenMaster claims, and whether its claims hold. Find what is wrong, missing,
orphaned, misleading or in the wrong place. Report findings; do not implement them. A clean
lens is a valid result.

## The purpose as the repository states it

Read these as the claimed purpose, not as settled truth: `README.md` lines 1–22, section 1
("Check the fit") of `docs/for-agents.md`, and the core model in `AGENTS.md`
(`Project -> Recipe -> Sample Set -> Run -> Job -> Attempt`). Part of lens A is judging
whether these statements are right, as well as whether the rest of the surface serves them.

Working frame for the user's job (the main session's framing; correct it if the code or
docs show a better one):

1. Install GenMaster.
2. Connect a provider and key.
3. Set up a project and recipe for a task.
4. Try it on a few rows: sample sets, pilots, recipe comparison.
5. Run all rows: synchronous, or Gemini provider batch.
6. Handle failures: inspect, accept, skip, resume.
7. Export the results and join them back to the user's data.

There are two routes through it: a person at a terminal following the README, and a coding
agent acting for a person, entering through `docs/for-agents.md` and the operator skill.

## Reading list

1. `AGENTS.md`, completely. It defines the architecture, the rules and which documents are
   current.
2. `README.md`, completely.
3. `docs/for-agents.md` and `llms.txt`.
4. The operator skill: `src/genmaster/skills/genmaster/SKILL.md` and every file under its
   `references/`.
5. `docs/cli-reference.md` (about 1,400 lines) as needed: read its section map, then the
   sections a finding depends on. It owns exact contracts and must agree with the README.
6. Code under `src/genmaster/` (about 26,000 lines) and tests under `tests/` as needed to
   check claims. `uv run genmaster <command> --help` shows the actual command surface.

Outside the public product, so not under review: `docs/dev/**` (developer records; several
will be retired before release) except as evidence, `scripts/`, and `docs/maintenance.md`.
The owner has decided to keep legacy storage conversion as a maintainer tool: its runbook
moves under `docs/dev/` and leaves `llms.txt` and the user path of `docs/for-agents.md`.
Comment only if that decision leaves a gap for public users.

## Lens A — purpose fit

1. **Map the surface to the job.** List every command and subcommand (walk `--help`), every
   README section and every skill reference. For each, name the job stage it serves. Report
   stages that are poorly served or not served, surfaces that serve no stage, duplication
   between README, CLI reference and skill that risks divergence, and places where a
   newcomer meets something before what it depends on.
2. **Answer the owner's two open questions**, with grounds, whichever way they fall:
   - The README calls GenMaster "the operations tool for running a settled prompt over real
     data" and "not a prompt playground, an eval framework, or an app framework". Sample
     sets, comparison and much of the skill help a user settle the prompt. Which account
     should the public docs give, and does the current text mislead in either direction?
   - Who is the README's primary reader: a person at a terminal, or a person working through
     a coding agent? What order and length would serve that reader on first contact? The
     README is about 670 lines.
3. **The front door.** Judge what a newcomer sees first: the top of the README on GitHub,
   and the `description` in `pyproject.toml` with the README as the PyPI long description.
   Does it say accurately what this is, who it is for and what it is not?
4. **Private-development residue.** Find what the public surface exposes that only made
   sense during private development: internal phase or slice names, retired vocabulary
   (`Profile`, `Session`), references to developer records, commands or files that do not
   exist for a PyPI user.

## Lens B — claims

1. **Extract** the behavioural claims from `README.md`, `llms.txt`, `docs/for-agents.md` and
   `SKILL.md`, and from the skill references where they promise CLI behaviour. A behavioural
   claim is anything a user could rely on about what GenMaster does, refuses, records,
   sends, costs or guarantees.
2. **Check them in this priority order:**
   - Tier 1: spending, billing, consent, data sent to providers, credentials.
   - Tier 2: resume, retries, freezing and reproducibility, batch fail-closed behaviour,
     exit statuses.
   - Tier 3: everything else.
3. **Give each checked claim a verdict:** holds; holds with a caveat the text omits; wrong;
   untested (the code supports it but no test exercises it); could not check. Cite the
   evidence: `file:line` in code, test names, or a command you ran with its output.
4. **Contract drift.** Check that every command and flag named in the README, the skill and
   `docs/for-agents.md` exists and behaves as described in `--help`, and that the skill's
   `metadata.genmaster-version` equals the package version.
5. **Report coverage:** claims extracted, claims checked per tier, and which were not checked.

## Limits

- Read-only. Write only `docs/dev/reviews/2026-12-06-release-audit/02-review-report.md`. Do
  not edit, commit, switch branches, install anything into the user's environment, or run
  `genmaster skill --yes` (it writes into the home directory).
- Spend nothing and send nothing to a provider. No live provider calls; never read, print or
  use a real API key. You may run `--help`, `--dry-run` and other commands that spend
  nothing, targeted `uv run pytest <path>`, and the local stub `tests/e2e/fake_provider.py`
  (`.claude/skills/mock-e2e/SKILL.md` shows how). Put any GenMaster workspace you create
  under a fresh `/tmp` directory, never in the repository or the home directory, and name a
  dummy key variable with a placeholder value.
- Known, so do not report: no LICENSE file yet (MIT will be added); two known test failures
  (`tests/cli/test_progress.py::test_no_color_progress_emits_no_ansi_sequences` and the
  timing-sensitive stop/drain test in `tests/e2e/test_phase8_processes.py`);
  `docs/dev/specs/prompt-modes-open-question.md` and the October review records are stale and
  will be retired; `references/setup.md` will gain one sentence saying the agent's host app
  may ask its own permission when the skill is saved outside the task folder.
- Do not duplicate the separate pass (building and installing the wheel, package contents,
  licence metadata, dependency ranges, CI, repository history). Report anything relevant you
  happen to find.

## Report format

Write in British English.

1. **Header:** HEAD, branch, `git status --short`, date, what you read, what you ran.
2. **Verdict per lens:** two to five sentences each.
3. **Answers to the two open questions** in lens A, with their grounds.
4. **Findings**, numbered `A1…` and `B1…`, most severe first. Each finding gives:
   - severity (definitions below);
   - location (`file:line`);
   - what is wrong, marked as observed or inferred;
   - evidence;
   - why it matters to the user;
   - a remedy in one or two sentences (no patches).
   Group repeated instances of one problem into one finding that lists the locations.
5. **Claim table for lens B:** claim (short, with location), tier, verdict, evidence. Then
   coverage numbers and the list of unchecked claims.

Severity:

- **Blocks release:** a public user could spend money or send data without consent, lose
  results, or act on something false; or the front door misstates what the tool is.
- **Fix before release:** wrong or misleading but low-harm; structure that confuses a
  first-time reader; drift between documents.
- **Later:** an improvement, not a defect.

Report what would change what a user does or believes. Skip style points unless they cause a
misreading. Stop when every lens question has an answer and coverage is reported.

Your final message to the main session gives the report path, finding counts by severity,
the three most important findings in one line each, and the limits of your coverage.
