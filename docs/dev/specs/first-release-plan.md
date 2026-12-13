# First public release plan

Status: active. Owner-approved direction from the release audit of 2026-12-06. Retire this
file, with the audit folder, when the release is published.

## Goal

Publish GenMaster's first public release: a public GitHub repository and a PyPI package under
the MIT licence. The audit (`docs/dev/reviews/2026-12-06-release-audit/`) stands in for phase
10's whole-phase external review. `04-adjudication.md` there holds every finding, its
evidence, and the owner's rulings; `02-review-report.md` and
`03-install-publishing-docs-report.md` hold the detail behind each finding ID used below.

## Agreed positioning

Position GenMaster on the user's job and on control, not on its mechanism. It does the same AI
task on every item in a spreadsheet, for researchers and others: coding survey answers,
screening papers, tagging tickets, pulling fields from documents. The user tries it on a few
items first, sees exactly what will be sent before paying, never pays twice for finished
items, and keeps a record of every answer. They use it directly from the terminal, or let a
coding agent run it with their consent. Plain prose says **item**, defined once as one row of
the spreadsheet; "row" stays where the user is looking at the spreadsheet itself.

Owner's working draft of the opening:

> **GenMaster** does the same AI task on every item in a spreadsheet — coding survey answers,
> screening papers, tagging tickets, pulling fields from documents. Try it on a few items
> first, see exactly what will be sent before you pay, and keep a record of every answer. Use
> it yourself from the terminal, or let your coding agent run it for you: it asks before it
> reads your data and before it spends.

Open: whether the agent route leads the README (owner to confirm when the rewrite starts).

## Steps

Work them in order. Each ends on its completion criterion; stop for the owner at the end of
each step.

1. **Finish the fix batch.**
   - Skill item 3 (approved): no skill change. In `deferred-work.md` "Evaluation limits",
     record that the quotation-source-lines observation closed as working: the agent followed
     `conversation.md`'s one-short-source-line rule and its excerpts were accurate.
   - Skill item 4 (approved): one sentence in `references/setup.md`'s save-the-skill step. The
     skill is saved outside the task folder, so the agent's own app may ask for permission
     once; if the write is blocked, retry with that permission. It is not a GenMaster failure,
     and the agent never bypasses the sandbox. Evidence: the 0.3.24 rerun, where `skill --yes`
     exited 1 under the sandbox at 04:07:40 and succeeded after the host prompt at 04:10:32.
   - Developer documents, finding E in report 03: retire
     `specs/prompt-modes-open-question.md` with its S1–S5 evidence records,
     `2026-10-15-prompt-modes-s5-comparison/` and `2026-10-15-prompt-modes-s6-review/` (S6 is
     covered by the audit; first confirm nothing else in its S5 decision boundaries is open,
     and update the origin link in `pricing-design-deferred.md`); retire the 2026-10-15
     test-suite audit and the 2026-10-22, 2026-10-24 and 2026-10-26 records; update
     `deferred-work.md` (evaluation limits after items 3 and 4; add deferred findings C3, C4,
     C5, the A7 partial-export marker and a source-refresh command from A5) and
     `parameter-contract-follow-ups.md` line 23 with the stop/drain evidence below; rewrite
     `maintenance-concerns.md` as current (keep its three tables and the recording rule, carry
     any still-unverified assumption from the dated log into the tables, keep the strings
     `tests/cli/test_s3_framing.py:109-112` reads); move `docs/maintenance.md` under
     `docs/dev/` and retarget or remove its readers (`README.md` twice, `docs/cli-reference.md`,
     `docs/for-agents.md`, `llms.txt`, the Current list in `AGENTS.md`,
     `maintenance-concerns.md`, and `tests/cli/test_operator_protocol.py:115-123`, which
     asserts those links). Keep `2026-10-19-provider-surface-live-gate.md` until step 6.

   Done when: both skill items and every row of report 03's section E are committed, and
   `grep -rn` finds no link to a retired or moved file.

2. **Update dependencies.** Refresh `uv.lock` to current versions within the existing ranges;
   move `typer` from the exact pin 0.27.2 to the current 0.29.x and fix what its help output
   changes. For `google-genai` (pinned 2.25.0; 3.7.0 current), read the 3.x changelog and
   report to the owner what the upgrade touches before changing the pin: the Gemini adapter
   disables SDK retries through private SDK internals and pins its endpoint, and
   `docs/dev/maintenance-concerns.md` lists the checks every SDK upgrade needs.

   Done when: the suite passes on the refreshed lock with real keys removed, the owner has
   decided the `google-genai` pin, and any chosen upgrade passes the maintenance checks.

3. **Diagnose the process-test failures.** `tests/e2e/test_phase8_processes.py`'s stop/drain
   cases and `tests/e2e/test_walk.py::test_two_processes_apply_one_plan_create_and_dispatch_once`
   pass alone and fail under `pytest -n auto` load (five or six stop/drain cases per run when
   `tests/e2e` runs in parallel, on the baseline too). The inference so far is a stop signal
   landing late, so more jobs dispatch before the stop; a race in `run stop` is not ruled out.

   Done when: each failure is shown to be test timing (and the test made robust) or a product
   race (and fixed), and the full parallel suite passes three runs in a row.

4. **Packaging and CI.** Add the MIT `LICENSE` (ask the owner for the copyright holder's
   name). In `pyproject.toml`: `license = "MIT"` with `license-files`, classifiers,
   `[project.urls]` for the public repository, a description written from the positioning, and
   a noreply author email (owner ruling). Add one GitHub Actions workflow: tests, `ruff check`
   and `pyright` on Python 3.12 and the newest supported version, plus one job on a fresh
   dependency resolution, with ranges left open (owner ruling 5).

   Done when: a wheel built from the tree carries the licence and URLs, and the workflow runs
   green on a branch.

5. **Rewrite the docs and skill on the positioning.** README to about 200–280 lines in the order
   of report 02 §3.2, with exact contract detail moved to `docs/cli-reference.md` as its single
   owner. Findings to close: A1 (PyPI install commands, absolute links), A2, A3 (PyPI as the
   default install source in `docs/for-agents.md`, `llms.txt` and `references/setup.md`, the
   wheel route secondary), A4, A5, A6, A7, B2, B3, B4, plus the skill sentences A8 and B8.

   Done when: every finding listed above is closed or ruled deferred by the owner, the README
   quick start passes `tests/cli/test_readme_walkthrough.py`, and the text-only gate in
   `AGENTS.md` passes.

6. **Acceptance.** Full suite on the locked and the fresh dependency versions; the release
   review in `maintenance-concerns.md`; one tiny live run per API format (the owner approves
   and pays); a fresh skill evaluation (the owner drives). Replace the 2026-10-19 live-gate
   record with this one.

   Done when: the owner accepts the evidence.

7. **Publish.** Check the release tree for secrets and personal paths. Retire this plan and the
   audit folder. Create the public repository with a single initial commit (the owner's
   leaning; this repository stays private as the archive) and reword developer-doc
   `git show <hash>` references to say history lives in the private archive. Confirm the PyPI
   name, then publish. Every outward action needs the owner's explicit go-ahead.

   Done when: the package installs from PyPI into a clean environment and `genmaster --version`
   prints the released version.

## Status

- 2026-12-06: GenMaster 0.3.30 at `a3df566`, unpushed. Done from the audit: B5 and C1 (key
  checked before a start or resume preview is used; dry-run warning), B1 (workspace
  `.gitignore`), B6 (help examples, tested as printed), B7 (suite strips real keys), C2
  (`needs_terminal`), D2 newline fix, D5 no-colour test, `dist/` ignore, stub docstring. Owner
  paused after B1. Next: step 1.
- 2026-12-12: No step worked; the owner asked first for an end-to-end picture of function and
  publishability. A wheel built from `e82c824` and installed into a clean Python 3.12 virtualenv
  (fresh resolution: openai 3.68.0, rich 15.0.0, httpx 0.29.0, pydantic 2.14.4) was walked against
  the Chat and Responses loopback stubs: quick start, applied-ID replay, pending and unfinished
  resume, injected 500/429/malformed/incomplete/refused/dropped replies, skip, partial and full
  export, formula-injection cell, missing key at apply (B5 holds), retired format, non-loopback
  HTTP, non-object schema root, zero-row source, single and double SIGINT, and `skill --print`,
  `--dry-run` and `--yes` into a temporary home. Structural checks passed (event-log prefix
  unchanged, dispatched events equal stub calls, no formulas, no temp files). Not walked:
  Gemini through the CLI (endpoint pinned; step 6 live run), batch, attachments, sample sets,
  `setup` and the other interactive commands. Suite: 2428 passed, 4 stop/drain failures under `-n auto`
  on both the lock (Python 3.14) and the fresh versions (Python 3.12); the four pass alone
  (step 3). Two new findings for the owner: W1, applied-ID replay shows `Credential missing`
  because recovery hard-codes `credential_configured=False` (`app/runs.py:3580`, `:3648`);
  W2, a zero-row source saves a zero-job preview without warning and is refused only at
  apply. Next: step 1, unchanged.
- 2026-12-12 (later, private archive): W1 and W2 fixed in the private repository as `9c5b62f`
  (applied-plan recovery reports `credential_checked: false` and the card says the key was not
  checked) and `caa2977` (a source with no rows refuses at the dry run). Owner then moved the
  work to this repository: a fresh history from that tree, version 0.1.0, noreply author and
  committer, the step 1 retire list left out, the private repository kept as the archive. The
  owner swaps the folder names (`GenMaster-public` to `GenMaster`) outside a session.
- 2026-12-12 (this repository, `1ac3017`..): `1ac3017` first commit (secret and personal-data
  scan clean: no credentials; personal email and home paths left behind); `5bb7586` retired-
  document hashes point at the private archive (part of step 7); step 1: `fece2b8` skill item 3,
  `76bdc45` skill item 4, `6a23ffb` deferred-work (C3, C4, C5, A7 marker, A5 refresh, current
  evaluation limits), `7aec54a` stop/drain evidence, `73cd955` maintenance-concerns rewritten
  as current. Step 1 criterion: no link to a retired file and no broken relative link. Open in
  step 1: the runbook move, held for the owner's decision on the legacy conversion tooling
  (its scripts and 55 tests rebuild GenMaster from commits `d811865` and `8038f5a`, which only
  the private archive holds; the tests skip here). Step 3 done, `aa3377a` and `241175c`: both
  process-test failures were test timing (the stop/drain test released the provider before the
  run acknowledged the stop; the watch test interrupted the CLI during imports); the tests wait
  for observable readiness, and the full parallel suite passed three runs in a row (2383
  passed, 56 skipped). The two-process walk test has no timing assumption beyond a 30-second
  budget and did not fail in nine loaded runs. Next: step 2, which needs the owner's approval
  for the dependency change.
- 2026-12-12 (step 2 evidence, no dependency changed): in a throwaway copy, `uv lock
  --upgrade` within the ranges plus `typer>=0.29,<0.30` (resolves 0.29.3; openai 3.68.0,
  rich 15.0.0, pydantic 2.14.4, loguru 0.8.0, ruff 0.17.7, pyright 1.1.414) passed ruff,
  pyright and the full parallel suite except the test that asserts the exact `typer==0.27.2`
  pin; no help-output test changed. `google-genai` is at 3.9.0 (2026-12-09). Its changelog's
  3.0.0 breaking changes: Gemini Developer API default `v1` (was `v1beta`; some models and
  aliases exist only on `v1beta`; `GOOGLE_GENAI_API_VERSION` selects the version unless
  `HttpOptions(api_version=...)` is set) and `httpx2` as the transport with `httpx` no longer
  installed and the OS trust store replacing certifi; also "interactions: Retries = attempts -
  1" (3.0.0), HTTP 529 retried by default (3.8.0) and a `requires_continuation` interaction
  status (2.34.0). On 3.9.0 unchanged, 78 Gemini tests fail (requests go to `/v1/...`).
  Pinning `api_version="v1beta"` in the adapter's `HttpOptions` and importing `httpx2` in four
  test modules leaves 4 failures, all SDK-contract pins flagging real changes: `temperature`
  is a native `GenerationConfig` field the serializer keeps (the body-merge workaround and
  extras ownership rule assume otherwise), `requires_continuation` has no outcome mapping, and
  file parts gain a native `resolution` field. The SDK-retry tests pass, so `attempts=0` still
  yields no SDK retries locally. Owner to decide the pin.
- 2026-12-12 (steps 4 and 5, partial): `0880a79` the loopback stubs skip `HTTPServer`'s
  reverse-DNS lookup (on Homebrew Python 3.15 on macOS `socket.getfqdn("127.0.0.1")` took 35 s
  and failed four stub-starting tests); full parallel suite green on 3.12, 3.13 and 3.14 with
  the lock and on 3.15 with a refreshed lock (2383 passed, 56 skipped each); with the current
  lock, 3.15 builds pydantic-core, jiter and rpds-py from source, while a fresh install of the
  wheel on 3.15 resolves wheels only. `4b36843` licence expression MIT, classifiers for 3.12-3.15,
  summary from the positioning; the wheel's metadata carries them. `94dd192` CI workflow (lint;
  suite on 3.12-3.15; fresh resolution), not yet run because it needs a push. Open in step 4:
  the LICENSE file and `license-files` (copyright holder's name), `[project.urls]` (public
  repository name), a green run on a branch. Step 5: `ecfa3c9` A8 and `2c972e6` B8 skill
  sentences; the README rewrite and A1-A7, B2-B4 wait for the owner's answer on whether the
  agent route leads. PyPI's JSON API returned 404 for `genmaster` and `gen-master` on
  2026-12-12, so no project holds the name.
- 2026-12-13: Owner rulings: drop the legacy conversion tooling; approve the lock refresh and
  typer; move google-genai to the current release; copyright holder `rcverse`. Step 1 done:
  `df18fb8` removes the converter, its runbook (`docs/maintenance.md`, retired rather than
  moved) and archive-only tests; pre-release runs and legacy batch states still refuse, with
  messages that name no script or archive commit; the contract-gate tests build current runs and
  run instead of skipping. `ccb49af` fixes a product race found under parallel load: the Gemini
  client was visible to other workers before SDK retries were set to 0, and the SDK fixes the
  Interactions retry count on first access, so a provider 500 could be sent twice (a regression
  test reads the retry count at publication). Step 2 done: `1e4cd58` lock refresh and typer
  0.29.3; `f492d9d` google-genai 3.9.0 with `api_version="v1beta"` pinned, httpx2 in tests, SDK
  pins updated with no wire change. Full parallel suite on 3.12, 3.14 and 3.15: 2386 passed,
  1 skipped. Step 4: `e81cf43` LICENSE and `[project.urls]` for `github.com/rcverse/GenMaster`;
  the wheel carries both. Open in step 4: renaming the private `rcverse/GenMaster` so the public
  repository can take the name, then a push and a green CI run (owner). Open for the owner:
  whether to send `media_resolution` on document parts, which google-genai 3.9.0 declares
  (step 6 live run would verify); whether the agent route leads the README (step 5).
- 2026-12-13 (later): `gh repo rename` moved the private repository to
  `rcverse/GenMaster-archive` (the archive's `origin` follows; 31 local commits are not on
  GitHub), freeing `rcverse/GenMaster` for the public repository. Owner rulings: the terminal
  route leads the README; send `media_resolution` on PDF parts (`3df2431`; Google's
  media-resolution page lists PDFs, unverified live on Interactions document parts, so it joins
  the step 6 live run). Step 5: `835e709` README rewrite (A1, A2, A4, A5, A6 in the README, A7,
  B1-B4; 337 lines against the 200-280 target), `bda4778` PyPI as the default agent install
  source (A3, B2), `7acf119` attachment destinations per format in the reference and a neutral
  Send-card sentence (B3), and the source-copy sentence in intake (A5). Full parallel suite:
  2387 passed, 1 skipped. Open in step 5: A6 residue in `docs/cli-reference.md` (historical
  contract notes, retired values, "older than 0.3.2"), and trimming the README. Open in step 4:
  creating the repository and pushing for a CI run (owner).
- 2026-12-13 (night): Step 4 done: `rcverse/GenMaster` created private and pushed; CI run
  49003586795 green on every job after `41f4838` gave the human plan test a fixed-width
  console (Linux Python 3.14 rendered it at 80 columns). The archive's 31 commits are pushed to
  `rcverse/GenMaster-archive`. Step 5: `2df47df` drops pre-release history from the CLI
  reference (A6); open: trimming the README (337 lines), after the owner reads it. Step 6
  started: `docs/dev/reviews/2026-12-13-release-verification.md` records the suites, the
  release review of `maintenance-concerns.md` (all owned values match), the distribution
  checks (twine, secret and path scan, clean install) and Google's model status; the live-run
  kit is at `~/Dev/genmaster-live-check`. Open for the owner: the live runs (paid), the skill
  evaluation, then step 7 (make the repository public, publish to PyPI).
- 2026-12-13 (live check): Step 6 live runs done, `68a46d6`. The owner approved three
  previews after choosing the cheapest settings (`gemini-4-hydrogen` costs twice
  `gemini-3.8-flash` on Google's pricing page, so the default model stayed, with
  `thinking_level: low` everywhere and the PDF at `media_resolution: low`). Gemini,
  Responses and Chat each completed 3 of 3 on first attempt, all nine answers valid against
  the schema, every run exported in full; the PDF row succeeded at `low` and its input tokens
  match the low figure. `medium` was not sent. The October live-gate record is retired.
  Next: the skill evaluation.
- 2026-12-13 (skill evaluation): Step 6 skill evaluation done, `c752bda`. A fresh
  subagent given only `docs/for-agents.md` and a five-line task completed a run against the
  Chat loopback stub; it waited for a yes to each saved preview and asked before reading
  data, apart from one read of the task CSV before it reached the skill. Two proposed fixes
  (look-consent placed before the fit check in `docs/for-agents.md`; `setup.md` naming the
  home-directory install location and a work-folder virtual environment) await the owner.
  Step 6 awaits the owner's acceptance of the evidence. Step 5: the README trim (280 lines,
  workspace tree moved to the reference) awaits the owner's review of the diff.
- 2026-12-13 (step 7 preparation): Step 5 done, `c670e54` (README 280 lines, workspace tree in
  the reference, concepts introduced as editable setup and frozen record). Publish prepared,
  nothing outward done. Full local gate on `c670e54`: ruff and pyright clean; pytest 131
  failed, 17 errors, 2239 passed. Cause: this Mac's system HTTP/HTTPS/SOCKS proxies are on,
  and `httpx2` (the OpenAI SDK's client) reads them while ignoring the system bypass list, so
  loopback stub traffic gets a proxy 502; Python's `urllib` bypasses loopback on the same
  machine. With `NO_PROXY=127.0.0.1,localhost` the in-process failures pass (194 of 214 in
  the affected files); the rest build a minimal or allowlisted subprocess environment (phase 8
  processes, live-canary rehearsal, operator walk), and the two-process walk passes alone.
  No code changed since `41f4838`, green in CI. Product finding for the owner: an
  `openai-*` recipe pointed at a loopback server on a Mac with a system proxy fails with 502.
  `uv build` into a clean directory and `twine check` pass; the sdist carries a
  `pyproject.toml.orig` identical to `pyproject.toml` (written by `uv_build`). The wheel
  installs into clean Python 3.12.9 (google-genai 3.9.0, openai 3.68.0, httpx2 2.18.1);
  `--version` prints 0.1.0 and `skill --print` works. PyPI returns 404 for `genmaster` and
  `gen-master`. Waiting for the owner: the loopback-proxy decision, the upload route, a push
  of `main` before the repository goes public, and the step 7 go-ahead.
- 2026-12-13 (loopback proxy fix): `4841679` sends loopback endpoints direct in every format
  (OpenAI and Chat through the SDK client's mounts, Gemini through `HttpOptions.client_args`);
  remote endpoints keep the user's proxy. Gemini needed it too: the reference allows a custom
  `base_url` on every format, and google-genai 3.x uses the same `httpx2` client. A new test
  points every proxy variable at a refusing port for all three formats and fails without the
  fix; the autouse fixture sets `NO_PROXY` for tests that call stubs with `urllib`. Full gate:
  ruff and pyright clean, 2390 passed, 1 skipped; with every proxy variable at a dead port, the
  suite went from 83 failures (75 Gemini wire tests) to the same 2390 passed. The system proxy
  was off during this check, so the macOS-system-proxy route was not re-observed after the fix;
  the environment-variable route was. Waiting for the owner: the version waiver, acceptance of
  the step 6 evidence, the upload route, and the go-ahead for the first push.
- 2026-12-14: Owner rulings: the version stays 0.1.0 (the bump rule is waived for `388a58b`
  and `4841679`, as 0.1.0 was never published); the step 6 evidence is accepted, so step 6 is
  done; the upload route is `uv publish` with a token the owner creates, uses and revokes, and
  trusted publishing comes before 0.1.1. `main` pushed at `490e25f`; CI run 49135684836 green
  on every job. Distributions rebuilt from `490e25f`: `twine check` passes, the wheel carries
  the proxy fix and installs into clean Python 3.12.9 (`--version` 0.1.0, `skill --print`
  0.1.0), PyPI returns 404 for `genmaster`. History scan before going public: one noreply
  author and committer; no home path, personal email or key-shaped string in any commit.
  Next: make the repository public (owner's go-ahead), then the owner's upload.
