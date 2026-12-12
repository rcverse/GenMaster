# Release audit — adjudication

Prepared: 2026-12-06 by the main session. Source: `main` at `93727ea`, GenMaster 0.3.29.
Inputs: the brief (`01-brief.md`), the outside review of purpose fit and claims
(`02-review-report.md`, `gate-reviewer`, Opus at xhigh effort), and the installed-package,
publishing and repository-documents pass (`03-install-publishing-docs-report.md`). This audit
stands in for phase 10's whole-phase external review (slice 7), which never ran.

The owner rules on each line below. Nothing has been changed in the product yet.

## Verdict

Nothing found puts money or consent at risk on its own. Every Tier 1 claim the reviewer
could check held, and the install walk's spending, resume and evidence checks all passed.
What fails is the public surface: a PyPI reader can't install from the quick start or reach
the linked docs; the front door describes the tool's mechanism and an audience it doesn't
have; some disclosures that bear on spending and data are missing from the README; and
the test suite is not green, or not hermetic, for anyone but the owner. Licence metadata is
the only item that blocks release outright, and it is already decided.

## How each finding was checked

- **Reproduced**: rerun by the main session today.
- **Code-checked**: the cited code or help output read by the main session.
- **Accepted on report**: the reviewer's evidence is specific and wasn't re-run.

C1 (report 03) and B5 (report 02) are the same defect seen from two sides; they are merged
as B5. D3 (report 03) is part of A2.

## Findings and recommendations

Severity scale from the brief: **blocks release**, **fix before release**, **later**. The
recommendation column says fix (in the release work) or defer (to `deferred-work.md`).

| ID | Finding | Severity | Checked | Recommendation |
|---|---|---|---|---|
| D1 | No licence file or licence metadata; no classifiers or project URLs | blocks release | reproduced | fix (MIT decided) |
| A1 | Quick start installs with `pip install .`; no `[project.urls]`; relative README links will break on PyPI | fix before release | install line and metadata reproduced; PyPI link rendering is remembered behaviour, not observed | fix: PyPI install commands, absolute links, project URLs |
| A2 | Front door is mechanism-shaped; "settled prompt" misleads; PyPI summary uses internal "project-first batch generation" | fix before release | accepted on report; summary reproduced (D3) | fix, with the owner's answer to question 1 |
| A3 | Agent route assumes a shared wheel; PyPI never named in README, `for-agents.md`, `llms.txt` or skill | fix before release | accepted on report | fix: PyPI as the default source, wheel as secondary |
| A4 | README 670 lines; contract rules restated in three places; skill terms undefined in README | fix before release | accepted on report | fix, with the owner's answer to question 2 |
| A5 | Project source is a copy, with no refresh route and no public statement of either | fix before release | code-checked (`project update --help` has no source option) | fix the docs now; a refresh command is a separate product decision |
| A6 | Private-development residue: historical contract notes, retired format values, conversion links | fix before release | accepted on report | fix, together with the runbook move |
| B1 | Workspace holds the API key and data copies; GenMaster writes no ignore file; README never warns | fix before release | code-checked (no `.gitignore` handling in `src/`; README has no Git mention) | fix: README sentence; owner decides on writing a `.gitignore` (decision 3) |
| B2 | Gemini batch after a synchronous pilot pays for the pilot rows again; README and `for-agents.md:14` omit it | fix before release | code-checked (skill states it at `stages.md:139-140`; `--batch` refuses `--limit`) | fix: one sentence in each |
| B3 | Gemini attachments are uploaded to the Files API and deleted best effort; undisclosed | fix before release | code-checked (`providers/gemini.py:567`, `finally` delete only logs on failure) | fix: README and Send-card sentence |
| B4 | "Reproducible" covers inputs only | fix before release | accepted on report | fix: wording |
| B5 (= C1) | A missing key is caught only at apply; the approved preview is used up, an empty run created, and re-applying exits 0 doing nothing | fix before release | reproduced by both passes | fix: check the credential before the preview is consumed (decision 4) |
| B6 | `recipe create` and `run one-shot` help examples omit the required `--api-key-env`; `--recipe-name` says "temporary" | fix before release | reproduced | fix |
| B7 | Five tests in `tests/cli/test_s5a_surface.py` pass only when a real `GEMINI_API_KEY` is exported | fix before release | reproduced (5 failed with keys removed) | fix: dummy key via `monkeypatch` |
| C2 | Key prompt without a terminal: "Unexpected error" and a false remedy ("every value … has a flag") | fix before release | reproduced | fix |
| D2 | Fresh install resolves untested versions; rich 15 breaks the `run status --watch` test (trailing newline); openai 3.65 passes | fix before release | reproduced | fix the newline; bounds versus CI is decision 5 |
| D4 | No CI | fix before release | reproduced | owner decides (decision 5) |
| D5 | Two known failing tests: no-colour assertion; stop/drain timing failure | fix before release | reproduced | fix: decision 6 for the first; diagnose the second |
| A7 | README thin on export and join; partial export omits rows without a marker | later | accepted on report | fix in the README rewrite (cheap then); the export marker is deferred |
| A8 | `next_action: resolve` names an interactive-only command for headless callers | later | code-checked | fix: one skill sentence |
| B8 | Skill omits `run apply` result shapes; exit-0 list overstates one case | later | accepted on report | fix: one skill sentence |
| C3 | Raw loguru `ERROR` line printed in the human console during a run | later | reproduced | defer |
| C4 | Remedies use `PROJECT RUN` placeholders and drop `--workspace` | later | reproduced | defer |
| C5 | Yes/no facts displayed as `On`/`Off` | later | reproduced | defer |
| D6 | Public history: local paths in seven review records; author email on PyPI; three private tags; `dist/` not ignored | later | reproduced | ignore `dist/`; the rest is decision 8 |
| E | Developer documents: move the runbook; rewrite `maintenance-concerns.md`; retire the prompt-modes spec and closed October records; update `deferred-work.md` and `parameter-contract-follow-ups.md` | fix before release | reproduced (reader map in report 03) | fix as listed in report 03, section E |

Pending skill items from the 2026-11-22 revision, outside this audit: item 3 (close the
quotation-lines item with a backlog note) and item 4 (one `setup.md` sentence on the host
app's own permission prompt).

## Decisions for the owner

1. **What GenMaster is for (question 1).** The reviewer proposes "applies one set of
   instructions to every row of a table … try on a few rows, compare versions side by side,
   then run the rest … does not score answers or measure accuracy" (report 02, §3.1). The
   main session agrees.
2. **Who the README is for (question 2).** The reviewer proposes a person deciding fit and
   choosing how to start, with the agent route probably the main one for researchers, and a
   README of about 200–280 lines with contract detail moved to the CLI reference (report 02,
   §3.2). That audience is an inference; only the owner can confirm it.
3. **B1: should the workspace protect itself?** Recommendation: on workspace creation, write a
   `.gitignore` covering `projects/*/.env`, `projects/*/inputs/` and `projects/*/runs/`, plus
   the README sentence. This is new behaviour and bumps the version.
4. **B5: where the credential check sits.** Recommendation: `run apply` checks the credential
   before it consumes the preview or creates the run, and the dry run warns visibly. The
   preview can still be shown before the key exists, which the agent route relies on.
5. **D2 and D4: dependency bounds and CI.** Recommendation: one GitHub Actions workflow (tests,
   ruff, pyright on Python 3.12 and the newest supported version, plus a fresh-resolution job),
   with bounds left open and changed on evidence. The alternative is upper bounds at the
   tested versions and no fresh-resolution job.
6. **D5: the no-colour test.** Recommendation: narrow the test to colour codes, matching the
   `NO_COLOR` convention, unless escape-free output is a promise the owner wants to make.
7. **Repository documents.** Release notes (a file, or GitHub Releases); `SECURITY.md`; where
   the validation-workflow memo lives.
8. **Public history.** Whether the author email in `pyproject.toml` should be a noreply
   address; whether to accept the local paths that stay in history.

## Proposed order of the release work

1. **Behaviour and tests:** B5, C2, B6, D2 newline, B7, D5, plus decisions 3 and 4. The suite
   is green with and without keys before any docs are rewritten, so the docs describe final
   behaviour.
2. **Packaging:** D1, A1 URLs, `dist/` ignore, CI (decision 5).
3. **Docs and skill, once:** the README rewrite (A1–A7, B1–B4) on the owner's answers to
   questions 1 and 2; `for-agents.md`, `llms.txt`, CLI reference residue; skill sentences (A3,
   A5, A8, B3, B8, items 3 and 4); the runbook move and developer-document work (E).
4. **Acceptance:** full suite with locked and fresh versions; the release review in
   `maintenance-concerns.md`; one tiny live run per API format (the owner spends); a fresh
   skill evaluation (the owner drives).
5. **Publish:** push, make the repository public, release to PyPI.

## Owner rulings, 2026-12-06

- Decision 3: yes. Write a `.gitignore` when the workspace is created.
- Decision 4: yes. `run apply` checks the credential before it consumes the preview.
- Decision 5: agreed. One CI workflow, including a fresh-resolution job; bounds stay open.
- Decision 6: agreed. Narrow the no-colour test to colour codes.
- Decision 8: a noreply author email.
- Decisions 1 and 2: open. The owner finds "row" unfamiliar to users, and confirms researchers
  as an audience but not the only one. Product positioning is under discussion.
- Decision 7: open, pending an explanation of `SECURITY.md`.
- New questions: publish this repository or a new one with fresh history; whether to update
  dependencies (`google-genai` is pinned at 2.25.0; 3.7.0 is current).

## Owner rulings, continued

- Decisions 1 and 2: agreed. Position GenMaster on the job and on control, not on the
  mechanism: the same AI task done on every item in a spreadsheet, for researchers and
  others; preview before paying, never pay twice, a record of every answer; usable directly
  or through a coding agent, with consent. Plain prose says "item", defined once as one row
  of the spreadsheet.
- Decision 7: no `SECURITY.md` for the first release.
- Repository: under consideration as a fresh public repository with a single initial commit.
  This repository stays private as the archive.
- Dependencies: refresh the lock, typer and the google-genai question in a new thread, as
  the first step of the release work.
