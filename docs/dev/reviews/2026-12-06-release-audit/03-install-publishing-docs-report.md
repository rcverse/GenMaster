# Release audit — installed-package walk, publishing and repository documents

Prepared: 2026-12-06 by the main session, alongside the outside review of purpose fit and
claims (`02-review-report.md`), which it did not read. Source: `main` at `93727ea`,
GenMaster 0.3.29. Nothing was committed; nothing was spent. Every generation request went to
the loopback stub `tests/e2e/fake_provider.py`. The shell exports real Gemini and OpenAI key
variables, so every GenMaster command ran through a wrapper that removed both from its
environment; recipes named a dummy variable.

Severity uses the brief's scale: **blocks release**, **fix before release**, **later**.
Severities here are proposals for the adjudication.

## C — Fresh-user walk

Setup: wheel built from `93727ea` into a temporary directory, installed into clean virtual
environments on Python 3.12.9 (the minimum supported) and 3.15.2, outside the repository.

| # | Step | Expected | Observed | Verdict |
|---|---|---|---|---|
| 1 | Install wheel, `genmaster --help`, `--version` on 3.12 | Installs and runs | Installs; help and `0.3.29` print | pass |
| 2 | Same on 3.15 | Installs and runs | `0.3.29` | pass |
| 3 | README quick start: files, `workspace`, `project create`, `recipe create` | Local, spends nothing | All exit 0 | pass |
| 4 | `project configure papers --section api-key` without a terminal | A clear stop | Exit 1, "Unexpected error … every value a prompt can ask for has a flag" | finding C2 |
| 5 | `run start … --limit 2 --dry-run` with no key anywhere | Preview, nothing sent | Preview saved; `Credential missing`; apply line printed | finding C1 |
| 6 | `run apply --id … --yes` with no key | Refusal before spend | Exit 1, "Cannot start a run: GEMINI_API_KEY is not set for gemini", remedy names `project configure papers --section api-key`; run created with both rows pending | finding C1 |
| 7 | Chat-stub run, 4 rows, one scripted HTTP 500 | Three succeed, one fails without resend | 3 succeeded, `failed_request` 1; 5 `dispatched` events = 5 stub calls across steps 7 and 10, so the 500 was not resent | pass |
| 8 | `run export` with a failed row | Refusal with remedy | Exit 1, partial-export refusal naming `--allow-partial` | pass; finding C4 |
| 9 | `run export --allow-partial` | Partial XLSX | Written under the run's `exports/` | pass |
| 10 | `run resume … --scope unfinished --dry-run`, apply, stub without failure | One new attempt for the failed job; earlier evidence unchanged | Exactly one new attempt (`0003/attempt_002`); old `events.jsonl` is a byte-identical prefix; state `complete` | pass |
| 11 | Full export; CSV cell `=cmd\|' /c calc'!A1` | No formula cells | 0 `<f>` elements in `sheet1.xml` | pass |
| 12 | Temporary files at project root | None | None | pass |
| 13 | `skill --print`; `skill --dry-run` | Prints skill; writes nothing | Both as expected | pass |

One fixture error was corrected during the walk: an early apply appeared to exit 0 because
the shell reported the exit status of a `tail` pipe, not of GenMaster. The repeat with full
output is the evidence for step 6.

### Findings

**C1 — fix before release. A missing key is only flagged after the preview has been approved
and used, and the refusal leaves an empty run behind.** Observed. The dry run shows
`Credential missing` in its recipe table and then prints "Spending requires the user's
approval of this plan. To run exactly this:" with the apply line. The apply refuses with
exit 1 and a good remedy, but only after creating the run (`frozen/`, `jobs.jsonl`,
`run.json`, empty `events.jsonl`) and consuming the preview. The run then reads
`needs_resolution` with every row pending. Nothing is sent. For the user: a preview they
approved can't run, and an empty run sits in `run list`. For an agent: the skill asks for
approval of a preview that can't run. Remedy: refuse or warn at the dry run when the
credential is missing, or check the credential before the apply creates the run.

**C2 — fix before release. Without a terminal, the key prompt gives a false remedy and calls an
expected condition "Unexpected error".** Observed. `project configure papers --section
api-key` with no terminal prints "Unexpected error: This prompt needs an interactive
terminal. Re-run with explicit flags; every value a prompt can ask for has a flag". The key
value has no flag, by design: the README says never to paste a key into a command, and
`project configure --help` offers only `--section`. This breaks AGENTS.md's rule that an
error names a real next step. Remedy: for this section, say the user enters the key in their
own terminal, or exports the variable or adds it to the named project `.env`.

**C3 — later. A raw log line prints into the human console during a run.** Observed. When the
scripted 500 occurred, the progress display was interleaved with
`2026-12-06 21:55:17 | ERROR | run=… job=0003 attempt=attempt_001 | attempt_failed …`.
The same failure then appears properly in the Attention block. AGENTS.md asks for console
output that is concise and beginner-scannable, and run/job/attempt context belongs in the
run log file. Remedy: keep that sink out of the human console, or show only the Attention block.

**C4 — later. Remedies sometimes use placeholders where the names are known.** Observed. The
partial-export refusal suggests `genmaster run export PROJECT RUN --allow-partial`, while
the credential refusal names the real project. Neither carries the `--workspace` the user
passed. Remedy: fill in known names, and carry the workspace option when one was given.

**C5 — later. Yes/no states display as `On`/`Off`.** Observed: workspace `Exists Off`, API key
`Configured Off`, export `Partial On`. These are facts, not switches, so `yes`/`no` reads better.

Not covered by this walk: the Gemini and Responses formats past refusal, provider batch,
attachments, structured output, sample sets and comparison, the guided `setup` flow in a
terminal, interruption and `run stop`. Exit statuses are left to the claims review (lens B).

## D — Publishing readiness

**D1 — blocks release (already decided). No licence anywhere.** No `LICENSE` file. The wheel
`METADATA` has no licence field, no classifiers and no project URLs, and the sdist carries
no licence. Remedy: add the MIT `LICENSE`, `license = "MIT"` with `license-files`,
classifiers and `[project.urls]` in `pyproject.toml`.

**D2 — fix before release. A fresh install resolves dependency versions the tests never ran.**
Observed by installing the wheel into a clean environment and comparing it with the
development environment:

| Package | Fresh install | Tested (`uv.lock`) |
|---|---|---|
| openai | 3.65.0 | 3.19.2 |
| rich | 15.0.0 | 14.3.3 |
| loguru | 0.8.0 | 0.7.3 |
| pydantic | 2.14.4 | 2.12.5 |
| httpx | 0.29.0 | 0.28.1 |
| python-dotenv | 1.2.4 | 1.2.2 |

`google-genai` and `typer` are pinned exactly and match. `docs/dev/maintenance-concerns.md`
says a tested lockfile and an install under broad constraints are different compatibility
claims, and asks for retry suppression and endpoint pinning to be rechecked on every SDK
upgrade. A PyPI user gets an untested OpenAI SDK upgrade.

Full suite with the fresh-install versions layered over the project environment
(`uv run --with …`; `uv.lock` unchanged): 2 failed, 2416 passed, 1 skipped. One failure is
the known no-colour test (D5). The other is new:
`tests/cli/test_watch.py::test_watch_status_renders_each_poll_until_interrupted` fails 3 of 3
runs under rich 15.0.0 alone, and passes 3 of 3 under the locked 14.3.3.
`cli/watch.py:22` builds the live view with `Text.from_ansi(capture.getvalue())`. Under
rich 15 that keeps the captured trailing newline, so the user sees at most one extra blank
line under `run status --watch`. The OpenAI SDK at 3.65.0 broke no test, including the
retry-suppression and endpoint-pinning tests. That is test evidence, not the manual
SDK-constructor search the memo asks for.

Remedy: fix the trailing newline (strip it, or assert on rendered lines). Then choose
between upper bounds at the tested versions, or testing the fresh resolution routinely
(D4) and widening bounds on evidence. That choice is the owner's.

**D3 — fix before release. The package summary describes a different tool from the README.**
Observed. PyPI shows `pyproject.toml`'s description, "Project-first batch generation CLI for
Gemini, OpenAI Responses, and OpenAI Chat endpoints." The README opens "sends one LLM
request per CSV row". The front-door wording itself belongs to the purpose-fit review.

**D4 — fix before release. No continuous integration.** Observed: there is no `.github/`. A
public repository taking pull requests, and a PyPI release, have no automatic gate. Proposal
(a new mechanism, so the owner decides): one workflow running `uv run pytest`, `ruff check`
and `pyright` on Python 3.12 and the newest supported version, plus one job against a fresh
resolution (D2).

**D5 — fix before release. Two known test failures stand between the release and a green
gate.** Observed in today's full run (`-n auto`, 2 failed, 2416 passed, 1 skipped):

- `tests/cli/test_progress.py::test_no_color_progress_emits_no_ansi_sequences` asserts that
  no escape sequence of any kind appears when colour is off and a terminal is forced. Rich
  keeps bold, dim and cursor control under `no_color`, and the `NO_COLOR` convention covers
  colour only. Neither the README nor the CLI reference promises escape-free output (no
  mention found). Decide whether GenMaster promises no escape sequences when colour is off
  (then fix the renderer) or the test asserts too much (then narrow it to colour codes).
- `tests/e2e/test_phase8_processes.py::test_run_stop_drains_the_lock_owner_and_waits_for_release[start-no-ps]`
  failed today. It failed about 2 runs in 30 serially on 2026-11-22. It is undiagnosed, so
  a product race in `run stop` is not ruled out.

**D6 — later. What becomes visible when the repository goes public.** Observed:

- 669 commits, with no Google (`AIza…`) or OpenAI (`sk-…`) key-shaped strings and no
  committed `.env` file.
- Seven tracked review records contain local absolute paths, which expose the macOS
  username, and agent session IDs. Retiring them leaves them in history.
- History has one author email. The author email in `pyproject.toml` will show on PyPI.
- Only `v0.2.0` is on the remote. Three local tags (`archive/2026-03-19-pre-merge-dirt`,
  `pre-operator-skill-routing`, `pre-operator-skill-ux`) stay private unless pushed.
- `.gitignore` does not cover `dist/`, where `uv build` writes by default.

Also noted, later: on Python 3.14, `google-genai` 2.25.0 raises a `DeprecationWarning`
(`_UnionGenericAlias`, slated for removal in Python 3.17).

## E — Repository and developer documents

Scope: files outside the purpose-fit review: `docs/dev/**`, `docs/maintenance.md`,
`AGENTS.md`, and documents a public repository lacks. "Readers" means the tests and
documents that reference a file, which need updating if it moves or is retired.

| Document | State | Proposal |
|---|---|---|
| `docs/maintenance.md` | Legacy conversion runbook, kept as a maintainer tool (owner decision) | Move under `docs/dev/`. Readers to update: `README.md:309`, `README.md:657`, `docs/cli-reference.md:303`, `docs/for-agents.md:61`, `llms.txt:31`, the Current list in `AGENTS.md:26`, `docs/dev/maintenance-concerns.md:14`, and `tests/cli/test_operator_protocol.py:115-123`, which asserts that README, CLI reference and `for-agents.md` link to it |
| `docs/dev/maintenance-concerns.md` | Header frames it as a 2026-10-11 snapshot "atop `3ec549e`, including its uncommitted correctness follow-up". Lines 95–414 are a dated log of slice records (2026-10-11 to 2026-11-07) | Rewrite as current: keep the three concern tables and the recording rule, move any still-unverified assumption from the log into the tables, and leave the log to git history. `tests/cli/test_s3_framing.py:109-112` reads it. The release review it asks for belongs to acceptance |
| `docs/dev/specs/prompt-modes-open-question.md` | Stage line still reads "S6 brief awaits owner handoff" (2026-10-15). No S6 reviewer was dispatched. Prompt modes shipped and later evaluations exercised them | Retire. This release audit covers what S6 was for. Retire with it the S1–S5 evidence records, `2026-10-15-prompt-modes-s5-comparison/` and `2026-10-15-prompt-modes-s6-review/`. Update the origin link in `pricing-design-deferred.md`. Before removing it, confirm by reading its S5 decision boundaries that nothing else in it is still open |
| `docs/dev/reviews/` records from 2026-10-15 (test-suite audit), 2026-10-22 (two), 2026-10-24 and 2026-10-26 | Closed rounds. Their one open item, the check that answers stay inside the allowed labels, is in `deferred-work.md` and in the skill (`references/stages.md:90-91`) | Retire |
| `docs/dev/reviews/2026-10-19-provider-surface-live-gate.md` | The last live verification record | Keep until the release's live runs replace it. Then retire it and update `maintenance-concerns.md` and `parameter-contract-follow-ups.md`, which link to it |
| `docs/dev/specs/deferred-work.md` | Lines 46–49 list evaluation limits partly overtaken: stage headings were fixed in 0.3.29; the permission prompt is pending skill item 4; the label check is in the skill and awaits observation | Update when skill items 3 and 4 land |
| `docs/dev/specs/parameter-contract-follow-ups.md` | Line 23 "Isolated runs have passed" is contradicted by serial failures (D5). Lines 24–26 record the stale `providers/preflight.py` reference, still at `tests/e2e/fake_provider.py:11` | Fix the docstring and drop that observation; rewrite line 23 once the flake is diagnosed |
| `docs/dev/specs/2026-10-12-validation-workflow-skill-memo.md` | Direction for a skill in another, private repository | Owner's call: keep it, or move it to that repository. Public readers will see a reference they can't follow |
| `batch-extensions-deferred.md`, `pricing-design-deferred.md`, `sandbox-operation-deferred.md` | Deferred notes | Keep |
| `AGENTS.md` | Current apart from the maintenance path | Update the Current list when the runbook moves |

Documents a public repository usually has and this one does not:

- **LICENSE**: decided (MIT); see D1.
- **Release notes**: version history lives only in commit subjects ("GenMaster 0.3.29").
  PyPI users benefit from a changelog file or GitHub Releases. Owner's call.
- **SECURITY.md**: the tool handles API keys and sends user data to providers. A private
  reporting route is customary. Owner's call.
- **CONTRIBUTING**: AGENTS.md serves agents; a short human pointer to it, or to README's
  Development section, is optional.
