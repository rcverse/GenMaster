# GenMaster first public release — audit report (purpose fit and claims)

## 1. Header

- **HEAD:** `93727eae418ea0b33786a3cd4a8a7d3fa0216755`, branch `main`, package version 0.3.29
  (`genmaster --version` prints `0.3.29`).
- **`git status --short` at start:** `?? docs/dev/reviews/2026-12-06-release-audit/`
- **Date:** 2026-12-06.
- **Read in full:** `AGENTS.md`, `README.md`, `docs/for-agents.md`, `llms.txt`,
  `src/genmaster/skills/genmaster/SKILL.md` and all eight files under its `references/`,
  `pyproject.toml`, and `docs/maintenance.md` (as evidence for the runbook move only).
- **Read in part:** `docs/cli-reference.md` (section map, command map, atomic and guided
  commands, operating runs, API keys, sample runs, agent skill, job status, resume, exit status);
  `providers/keys.py`, `providers/gemini.py` (request contract and `generate`),
  `providers/openai.py` and `providers/openai_compatible.py` (client construction, `strict`),
  `project/service.py` (scaffold), `app/runs.py` (inspection, connector construction, accept,
  skip, export), `project/env_file.py`, `csv_input.py`; tests named below;
  `.claude/skills/mock-e2e/SKILL.md` and `tests/e2e/fake_provider.py`.
- **Ran (nothing spent, nothing sent to a provider):**
  - `--help` for the root, every group and all 35 leaf commands.
  - A scripted check that every `--flag` (51) and every backticked command named in `README.md`,
    `docs/for-agents.md`, `llms.txt`, `SKILL.md` and the references exists in `--help`.
  - The README quick start up to and including its `--dry-run`, in `/tmp` (Gemini recipe;
    never applied).
  - A loopback walk in `/tmp` against `tests/e2e/fake_provider.py` on `127.0.0.1:18763`, with an
    `openai-chat` recipe and the placeholder variable `DUMMY_KEY=local-dummy`, injecting a 500 and
    a 429 with `Retry-After`. It covered a dry run and apply without the key, then with it;
    replay without `--yes`; apply under `--no-input` without `--yes`; drift after preview; an
    `unfinished` resume preview; full and partial export; `run start --limit 1`; a loopback
    `run one-shot --limit 1`; a two-recipe sample with comparison; and the directory and
    `--column` project sources. In total the stub received 10 synchronous calls plus 4 from the
    sample and 1 from the one-shot.
  - `genmaster skill --dry-run` and `skill --print` with `HOME` set to a `/tmp` directory.
  - Targeted tests (§5 lists them). 367 passed in one batch. In a second batch, 152 passed and 5
    failed, all because the tests need an ambient key (B7).
- **Safety:** every `genmaster` command and test ran with `GEMINI_API_KEY`, `OPENAI_API_KEY` and
  `GOOGLE_API_KEY` removed from the environment. No Gemini or non-loopback preview was applied,
  and no key value was read or printed.

## 2. Verdict per lens

**Lens A — purpose fit.** The command surface is coherent and covers all seven job stages, and
the operator skill serves the job closely, particularly agreeing the task, piloting and handing
back with a checked join. The front door does not match that quality. On PyPI the install command
(`pip install .`) and every documentation link fail, and the package description is internal
jargon. The README's purpose statement ("running a settled prompt") contradicts its own sampling
feature and the skill's design-and-pilot loop. The README is a 670-line operator manual that
duplicates the CLI reference and skill, and still carries private-development residue: contract
numbers, retired names, conversion links and wheel-file distribution. Nothing here meets
"Blocks release", but the front-door findings (A1–A3) should be fixed before a public announcement.

**Lens B — claims.** The consent and spending machinery does what the documents say. I observed
this on the loopback walk, and passing tests back it: nothing is sent without an applied preview,
drift is refused, replay without `--yes` spends nothing, `--no-input` grants nothing, automatic
retries follow the stated eligibility and budget, `possibly_billed` follows the stated rules, and
batch ownership blocks local mutation. I found no wrong Tier 1 claim. The defects are caveats the
public text omits, each with a money or data consequence:

- a batch run after a synchronous pilot pays for the pilot rows again;
- Gemini attachments are stored in the provider's Files API;
- the workspace holds the key and copies of the data, and the README gives no version-control
  warning;
- "reproducible" covers inputs only.

On contract drift, two `--help` examples fail as printed and the result-shape guidance omits
`run apply`. Every other flag and command named in the docs exists, and the skill version
matches the package.

## 3. Answers to the owner's two open questions

### 3.1 "Settled prompt" versus helping to settle it

**Answer: describe GenMaster as applying one prompt to every row of a table, with a pilot and
side-by-side comparison on a few rows before paying for all of them. Keep a sharpened "not an
eval framework": it does not score answers or measure accuracy.** The current text misleads in
the first direction (a user must arrive with a finished prompt) and is accurate in the second
only once "eval" is made precise.

Grounds:

- **The README contradicts itself.**
  - `README.md:17-19` says GenMaster is "not a prompt playground, an eval framework … the
    operations tool for running a settled prompt".
  - `README.md:34-35` advertises "Sampling and comparison — lock a random row subset, trial
    recipes against it, and compare results before the full spend".
  - `README.md:454-455` tells the reader to "Run a few rows and read the answers before a large
    run".
- **The skill's central work is settling the prompt with the user, on their data.**
  - `intake.md:94-106` works backwards from the intended result and has the user settle
    criteria.
  - `intake.md:213-251` drafts the complete prompt for agreement.
  - `stages.md:9-11, 61-75` sets acceptance criteria, then diagnoses and revises after the pilot.
  - `stages.md:77-85` compares variants on a sample set.
- **The CLI ships the tools for that loop:** `sample-set create`, `sample run` with repeated
  `--recipe`, `sample compare`, `recipe duplicate`, and `run start --limit` followed by
  `run resume --scope pending` (observed: `run start --limit 1` froze 6 rows and left 5 pending).
- **What it does not do is evaluation in the usual sense.** It has no labels, scores, metrics
  or accuracy reports. The skill says so plainly: "a spot-check does not measure accuracy …
  judging the agreement is the user's" (`handback.md:70-74`). "Not a prompt playground" is also
  true: there is no interactive single-prompt loop, and every trial is a run with a preview and
  approval.

Proposed wording for the owner to judge: "GenMaster applies one set of instructions to every row
of a table — classifying, coding, extracting, summarising. Try your instructions on a few rows,
compare versions side by side, then run the rest; every request, answer and decision is recorded.
It does not score answers against labels or measure accuracy; judging the answers stays with you."

### 3.2 Who the README's primary reader is, and what order and length serve them

**Answer: the primary reader is a person deciding whether GenMaster fits and choosing how to
start. For the audience the skill is written for, the agent route is likely the main one; this
is inferred and should be checked against the owner's intent.**

Grounds:

- **The README sends readers in two directions.** `README.md:21-22` sends agents away ("read
  docs/for-agents.md instead. This README is written for people"), but `SKILL.md:121` tells the
  operating agent to "Read README for product context". The README therefore has two readers
  already, and its top serves neither the deciding person nor the agent well.
- **The intended end users look like researchers who may not be terminal-fluent.** The skill's
  worked shapes are coding open survey answers, interview segments, systematic-review screening
  and extraction from PDFs (`intake.md:172-179`). Its onboarding is written for someone who
  needs to be told what an installer is (`setup.md:29-55`). The README's own agent section
  (`README.md:151-225`, about 75 lines) explains to a person what the agent will do for them.
  That is the inferred basis for the claim above.
- **The bulk of the README is a terminal operator's manual that the CLI reference already
  covers.** Recipes and settings (`README.md:313-455`), production runs and the
  `possibly_billed` derivation (`489-558`), batch (`585-610`) and the file layout (`612-657`)
  together run to about 330 lines.

Proposed order for first contact, about 200–280 lines:

1. What it does, for which jobs, and what it is not. Use the task-shaped account in
   `docs/for-agents.md:9-24`; it is better than the README's mechanism-shaped opening.
2. How it protects data and money: saved previews, and approval before anything is sent.
3. Two ways to start, side by side.
   - **With a coding agent:** one sentence to give the agent, pointing at `docs/for-agents.md`
     by absolute URL.
   - **At a terminal:** `pipx install genmaster` (or `uv tool install genmaster`) and the
     existing quick start.
4. The job in five short sections: pilot, full run, failures, export and join, batch. Each links
   into the CLI reference for exact rules.
5. The concepts diagram and the file layout.
6. Development, or move it to a CONTRIBUTING file.

Move the prompt-rendering rules, extras composition, schema-delivery detail, `possibly_billed`
derivation and batch-state detail into the CLI reference, which already holds most of them.

## 4. Findings

Severity counts: Blocks release 0; Fix before release 13 (A1–A6, B1–B7); Later 3 (A7, A8, B8).

### Lens A

**A1 — Fix before release (first to fix). The PyPI front door's install command and every
documentation link fail.**

- **Location:** `README.md:56-58`, `README.md:21, 225, 306-309, 359, 384-386, 430, 463, 516,
  550, 609, 656-657, 661`; `pyproject.toml:1-8` (no `[project.urls]`).
- **What is wrong:**
  - (Observed.) The quick start installs with `pip install .`, which works only inside a source
    checkout. It contradicts the sentence before it ("Install it with any standard Python
    installer"), and a PyPI reader has no checkout.
  - (Observed.) `pyproject.toml` declares no project URLs, so the PyPI page will carry no link
    to the repository.
  - (Inferred; it cannot be observed before publication, and rests on remembered PyPI
    behaviour.) PyPI renders the README as the long description without rewriting relative
    links, so `docs/for-agents.md`, `docs/cli-reference.md#…`, `AGENTS.md` and
    `docs/maintenance.md` will resolve under `pypi.org/project/genmaster/` and fail.
- **Why it matters:** a newcomer arriving from PyPI gets an install command that fails, cannot
  reach the CLI reference the README defers to more than a dozen times, and cannot reach
  `docs/for-agents.md`, the entry the README tells coding agents to use instead
  (`README.md:21`).
- **Remedy:** use `pipx install genmaster` / `uv tool install genmaster` / `pip install genmaster`
  in the quick start, keep `uv sync` for checkouts, use absolute GitHub URLs for README links,
  and add `[project.urls]` (Homepage, Documentation, Source).

**A2 — Fix before release. The front door says how GenMaster works but not what it is for or
whom it serves, and its purpose statement misleads.**

- **Location:** `pyproject.toml:4`; `README.md:3-19`; `llms.txt:3-5`.
- **What is wrong (observed):**
  - The PyPI one-liner is "Project-first batch generation CLI for Gemini, OpenAI Responses, and
    OpenAI Chat endpoints". "Project-first" is internal vocabulary, and "batch generation"
    collides with the product's own use of "batch" for the Gemini provider batch API
    (`--batch`, `README.md:585-610`).
  - The README opening is mechanism-shaped ("sends one LLM request per CSV row"). It never names
    the jobs (classify, code, extract, summarise) or the users, both of which the skill
    description (`SKILL.md:3-12`), `agents/openai.yaml` ("Run one LLM prompt over every row of a
    table, with consent") and `docs/for-agents.md:9-24` state well.
  - `README.md:17-19` frames the tool as for a "settled prompt" (see §3.1).
- **Why it matters:** the one-liner and first screen decide whether the right people stay. A
  researcher with 2,000 survey answers will not recognise their job in "project-first batch
  generation", and one without a finished prompt is told this is not for them.
- **Remedy:** reuse the skill's task-shaped sentence as the description, for example "Run one LLM
  prompt over every row of a CSV — with previews before spending, resumable runs and a full audit
  trail". Open the README with the jobs, the fit test and the corrected purpose statement.

**A3 — Fix before release. The agent route assumes a shared wheel file and has no public
install path.**

- **Location:** `README.md:163-166`; `docs/for-agents.md:28-40`; `llms.txt:13-14`;
  `references/setup.md:51-55, 61-65`.
- **What is wrong (observed):**
  - The agent route installs only "from the source they have: `pipx install PATH` or
    `uv tool install PATH`" (`setup.md:62-63`). The welcome example says "install GenMaster
    from the file you shared" (`setup.md:52`).
  - `README.md:163-166` and `docs/for-agents.md:33-37` give instructions for a `.whl` the user
    hands over.
  - Neither names `genmaster` on PyPI. The protocol says to read the skill "before installing
    anything" (`docs/for-agents.md:28-30`), but a PyPI-only agent has no stated place to read it
    from other than the repository, which A1 makes unreachable from PyPI.
- **Evidence:** reading the four files. A `grep` for `pip install genmaster`, `pipx install
  genmaster` or `PyPI` in the README, `docs/for-agents.md`, `llms.txt` and the skill finds
  nothing.
- **Why it matters:** this is private-distribution residue. After release, a user who says "set
  up GenMaster" gets an agent with no sanctioned install source, or one that improvises outside
  the protocol's consent steps.
- **Remedy:** add PyPI as the default source in `setup.md`'s Install step and in
  `docs/for-agents.md` §2. Read the skill from the repository URL before installing. Keep the
  wheel route as the secondary case.

**A4 — Fix before release. The README's order and length do not serve first contact; contract
detail is restated in three places, and the agent section uses terms it never defines.**

- **Location:**
  - Structure: `README.md:151-225` (the agent route is a subsection of Quick start, after "Other
    setup routes"); `README.md:313-455, 489-558, 585-657`.
  - Routing conflict: `README.md:21-22` against `SKILL.md:121`.
  - Undefined terms: `README.md:176-179, 204-208, 345`.
- **What is wrong (observed):**
  - The agent section uses "counts-only reading permission", "Attachment Send cards",
    "Request-field previews" and "One Current section" with no definition. These are skill
    terms.
  - `README.md:345` cites "parameter contract 4", which the README never defines.
  - The same rules are restated in three or more places, which is a drift risk:
    - `possibly_billed` derivation: `README.md:535-540`, `recovery.md:83-93`,
      `cli-reference.md:1063-1070`.
    - Retry eligibility and budget: `README.md:26-27, 541-546`, `stages.md:180-184`,
      `recovery.md:65-67`, `send.md:34-36`, `cli-reference.md:1017-1035`, `--retry-count` help.
    - Resume scopes: `README.md:512-516, 549-550`, `stages.md:130-135`, `recovery.md:78-81`,
      `cli-reference.md:1072-1081`.
    - Batch ownership and states: `README.md:603-610`, `recovery.md:106-135`,
      `cli-reference.md:1141-1230`.
    - Prompt rendering: `README.md:315-346`, `request-design.md:35-65`,
      `cli-reference.md:561-650`.
  - I found no outright contradiction among the copies I compared (one exit-status nuance is in
    B8).
- **Why it matters:** a first-time reader meets bookkeeping rules (`possibly_billed` on HTTP
  declines, batch state names) before they know what a run is. Every behaviour change has to be
  made in three places, and `AGENTS.md:14` already obliges keeping the reference and skill in
  sync.
- **Remedy:** restructure the README as in §3.2. Make the CLI reference the single owner of
  exact rules, and have the README and skill state the consequence in a sentence with a link.

**A5 — Fix before release. The project's source is a copy, and nothing public says so or how to
refresh it; three of the four source forms are shown without what they produce.**

- **Location:** `README.md:142-149, 235-236`; `project update --help` (no source option);
  `project/service.py:95-100` ("an editable source CSV"); `intake.md:181-187`.
- **What is wrong:**
  - (Observed.) `project create --data papers.csv` writes
    `genmaster/projects/papers/inputs/source.csv`. Later edits to the user's own CSV are not
    seen, and no command replaces the source: `project update` and `project configure` have no
    source option.
  - (Observed.) `--data DIR --recursive` produces `id,attachment` rows with absolute paths, and
    `--column title --column body` produces an empty `id,title,body,attachment` file. The README
    lists both (`README.md:146-148`) without saying what results, that the user then edits
    `inputs/source.csv`, or that the `attachment` column must be named with
    `--attachment-field`.
  - (Inferred.) The skill sends users away to fix their table (`intake.md:181-187`) but does not
    say that an already-created project keeps the old copy.
- **Why it matters:** a user who fixes their CSV after `project create` pilots and pays for the
  old rows. The preview shows counts, not contents.
- **Remedy:** state in the README and in `intake.md` that the source is copied at creation and
  that corrected data needs a new project (or name the supported refresh route). Add one sentence
  per source form on what it creates and the next step.

**A6 — Fix before release. Private-development residue on the public surface.**

- **Location:**
  - Historical notes: `README.md:310-311` ("historical prompt names and approvals have no
    compatibility guarantee"); `README.md:345-346` and `650-651` ("parameter contract 4",
    "Historical inspection … no compatibility guarantee"); `README.md:395-396` (retired
    `openai`/`openai-compatible` values); `README.md:549` ("historical failures marked
    non-retryable"); `recovery.md:91-93` ("older converted status named `dispatch_unknown`").
  - Conversion and maintenance links: `README.md:309, 657`; `docs/for-agents.md:61-63`;
    `llms.txt:31-32`, which also lists the developer memo `docs/dev/maintenance-concerns.md`.
  - `docs/cli-reference.md`: `:83-84` (retired flat one-shot shape), `:303`, `:336` ("a
    GenMaster older than 0.3.2"), `:454`, `:463-471`, `:539`, `:554`, `:1048`, `:1095-1096`
    ("Older runs … There is no migration"), `:1101`, `:1158`, `:1162`, `:1221`, `:1259`,
    `:1265-1266`, `:1300`, `:1306`.
  - Wheel-file distribution: see A3.
  - No `Profile`/`Session`, phase or slice names in public text or user-facing code strings
    (checked with `grep`).
- **What is wrong (observed):** a first public user can have no older-contract run, converted
  storage, retired format value or legacy batch. These passages describe the owner's earlier
  workspaces.
- **Why it matters:**
  - They add noise to the documents a newcomer reads.
  - Some read as warnings ("no compatibility guarantee") that a newcomer may take to apply to
    their own runs.
  - The runbook move the owner decided on leaves five links dangling (`README.md:309, 657`;
    `docs/for-agents.md:61`; `llms.txt:31`; `cli-reference.md:303`).
  - `README.md:657` says the runbook "covers conversion and backups", but `docs/maintenance.md`
    has no backup guidance for users. That is a small gap the move exposes.
- **Remedy:** state the forward-looking rule once ("a run frozen under an older parameter
  contract refuses new requests; create a new run") and drop the historical clauses. Retarget or
  remove the maintenance links with the move. Either add a short "backing up a workspace" note
  or drop "and backups".

**A7 — Later. Stage 7 (export and join) is thin in the README, and a partial export silently
omits rows.**

- **Location:** `README.md:119, 128-129, 526-527`; `handback.md:21-35`.
- **What is wrong (observed):**
  - The README never says what an export contains. Observed CSV columns: the source columns plus
    `response_text`, or the schema properties for structured output.
  - The README does not say that rows without an exportable answer are absent. Observed: a
    partial export of 6 rows wrote 4, with no marker for the 2 failed rows.
  - The README does not say how to join the export back. The skill's hand-back covers this well;
    the terminal route does not.
- **Why it matters:** a terminal user who accepts `--allow-partial` and joins on their key sees
  blanks with no reason recorded.
- **Remedy:** add a short "Export and join" section listing columns, the omission of rows
  without answers, and the key-join check. Optionally add a status column to partial exports.

**A8 — Later. `next_action: resolve` names an interactive-only command for headless callers.**

- **Location:** `run resolve --help` ("Interactive only"); `cli-reference.md:1349-1352`;
  `SKILL.md:152`.
- **What is wrong (observed):** after a pilot (`completed 1, pending 5`) and after failures,
  status and apply results return `run_state: needs_resolution, next_action: resolve`. Under
  `--no-input`, `run resolve` is interactive only, and the skill never mentions
  `next_action: resolve`.
- **Why it matters:** an agent that follows `next_action` literally reaches a dead end. The
  skill's general rule ("guidance, not approval") keeps it safe but not informed.
- **Remedy:** have the skill map `resolve` to its headless equivalents (status, inspect, resume
  preview, accept, skip), or return a headless-friendly `next_action` under `--no-input`.

### Lens B

**B1 — Fix before release (closest call to "Blocks release"). The workspace holds the API key
and copies of the user's data, and the README's terminal route never says to keep it out of
version control.**

- **Location:** `README.md:81-99, 612-644`; `references/setup.md:93-95` (the skill does warn);
  `project/env_file.py:16-25`.
- **What is wrong:**
  - (Observed.) `project configure --section api-key` writes the key to
    `genmaster/projects/NAME/.env` (mode 0600). The workspace also holds
    `inputs/source.csv`, each run's `jobs.jsonl` and `events.jsonl` (with full request text,
    observed in the `prepared` event), and exports.
  - (Observed.) GenMaster writes no ignore file.
  - (Observed.) Only the agent route asks about ignore rules (`setup.md:93-95`). The README,
    which runs the quick start in the current folder, says nothing.
- **Why it matters:** a researcher who keeps their project in Git and commits after the quick
  start publishes their provider key, so others can spend their money, along with possibly
  personal research data. The user's own commit is required, which is why I rate this below
  "Blocks release".
- **Remedy:** write a `.gitignore` covering `projects/*/.env`, `projects/*/inputs/` and
  `projects/*/runs/` when the workspace is created, and add one README sentence saying what the
  workspace holds.

**B2 — Fix before release. A Gemini batch run after a synchronous pilot sends and pays for the
pilot rows again; the README omits this.**

- **Location:** `README.md:587-591`; `docs/for-agents.md:14`; `stages.md:139-141` (the skill
  states it); `run start --help`; `run resume --help` (no `--batch`).
- **What is wrong (observed from help and the skill):** `--batch` exists only on `run start`
  and `run one-shot`, and refuses `--limit`. A batch is therefore always a new run carrying every
  row. The README advises "pilot with a bounded synchronous run first" without saying the pilot
  rows are paid again, while its headline promises resumable runs that leave "completed rows
  alone" (`README.md:9-10`), and `docs/for-agents.md:14` says GenMaster "resumes without paying
  twice for finished rows".
- **Why it matters (Tier 1, spending):** a terminal user reasonably expects the batch to cover
  the remaining rows.
- **Remedy:** add one sentence to the README's batch section and to `docs/for-agents.md:14`
  matching `stages.md:139-141`.

**B3 — Fix before release. Gemini attachments are uploaded to the provider's Files API, which
the public documents do not disclose.**

- **Location:** `providers/gemini.py:539-608` (upload at `:567`, best-effort delete at
  `:600-608`); `README.md:457-466`; `SKILL.md:63-66`; `send.md:49`;
  `cli-reference.md:1036-1040, 1207-1209`.
- **What is wrong (observed in code):**
  - Synchronous Gemini requests with attachments call `client.files.upload` for each file, send
    the request referencing the uploads, then delete them in a `finally`. A failed delete is only
    logged as `provider_file_cleanup_failed`.
  - The README and skill say the files' bytes are sent. They do not say the files are stored at
    the provider between upload and deletion, or that a failed deletion leaves them there; the
    CLI reference gives 48-hour expiry for batch uploads only.
- **Evidence:** code read; tests `test_gemini_connector_upload_error_names_failing_file_and_cleans_previous_upload`
  and `test_cleanup_is_best_effort_for_only_explicitly_tracked_uploads` exist (the first passed
  in my run).
- **Why it matters (Tier 1, data sent):** the skill asks the user whether "governing permissions
  allow the intended external processing" (`intake.md:113-115`). Provider-side file storage is a
  material fact for that judgement, especially for documents about people.
- **Remedy:** add a sentence to the README's Attachments section and to the skill's Send-card
  guidance for Gemini: files are uploaded to the Gemini Files API and deleted after the request,
  best effort; the provider's retention terms apply.

**B4 — Fix before release. "Reproducible" holds for inputs only; the text omits that answers are
not reproducible.**

- **Location:** `README.md:9-12`; `llms.txt:5`.
- **What is wrong:** the claim "Runs are reproducible — each run freezes its prompts, settings,
  and row data" holds as stated for inputs. (Observed: `frozen/` holds the recipe and prompt
  copies, `jobs.jsonl` the full source rows, and `events.jsonl` each prepared request.) But
  model names are "sent verbatim" (`README.md:394`), outputs vary between calls, attachments are
  read live (`README.md:12, 465`), and providers can change what a model name serves. The skill
  words it correctly ("The frozen prompt, schema and settings in the run are the reproducible
  source", `handback.md:85-86`).
- **Why it matters:** the evident audience (researchers) reads "reproducible" in the scientific
  sense and may claim reproducible results in a methods section.
- **Remedy:** say "Runs are reproducible in their inputs" or "repeatable and auditable", and
  state in one clause that answers can differ on a rerun.

**B5 — Fix before release. Applying a preview whose key is missing consumes the preview and
creates a run; the remedy names only the key, and re-applying then does nothing with exit 0.**

- **Location:** `run apply` (observed); `references/setup.md:157`; `README.md:131`.
- **What is wrong (observed):**
  - With `DUMMY_KEY` unset, `run apply --id 778e410145b0c6b1 --yes` exited 1 with
    `code: missing_key`, and its only `next_steps` was
    `genmaster project configure walk --section api-key`. The stub received 0 calls, so no
    spend.
  - The plan was nonetheless marked `applied`, and run `r-production-20261206-135537` was
    created with `job_counts: {pending: 6}` and `next_action: resolve`.
  - After the key was supplied, the same `run apply --id … --yes` exited 0 with
    `request_reused: true` and `processed_job_ids: []`.
- **Why it matters:** no money is at risk. But a terminal user who fixes the key and re-runs the
  same line is told, with exit 0, that nothing happened, and is left with an orphan run that
  needs a resume preview they were never told about. The skill's rule ("`false` means no
  approval can make a run execute; fix the key first") prevents this on the agent route but
  describes the outcome inexactly.
- **Remedy:** check the credential before the plan is consumed and the run is created, or add
  the `run resume … --dry-run` continuation to the error's `next_steps`.

**B6 — Fix before release. Two `--help` examples fail as printed, and one help string
contradicts the README.**

- **Location:** `cli/commands/recipe.py:20` (`recipe create --help` examples);
  `cli/commands/run.py:217` (`run one-shot --help` example); `cli/commands/run.py:233`.
- **What is wrong (observed):**
  - Both `recipe create` examples and the `run one-shot` example omit the required
    `--api-key-env`. Running the `recipe create` example shape returned
    `generation.api_key_env is required …`.
  - `run one-shot --recipe-name` is described as "Name for the temporary recipe artifact",
    while `README.md:562` and `cli-reference.md:73-75` say one-shot creates normal, durable
    artifacts.
- **Why it matters:** the skill tells agents that installed help owns syntax (`SKILL.md:114,
  119-120`), and the README says "Every command has a complete `--help` with examples"
  (`README.md:308-309`). An agent copying an example hits an error on its first authoring
  command.
- **Remedy:** add `--api-key-env GEMINI_API_KEY` to the three examples, and say "Name for the
  generated recipe".

**B7 — Fix before release. The default test suite is not hermetic: five tests pass only when a
`GEMINI_API_KEY` is exported.**

- **Location:** `tests/cli/test_s5a_surface.py` —
  `test_one_shot_default_endpoint_preview_saved_omission_and_frozen_value[openai-responses]` and
  `[openai-chat]`, `test_sample_mixed_blank_routing_duplicate_and_frozen_resume_share_endpoint_facts`,
  and `test_old_name_applied_receipt_and_approval_trace_recover_without_new_work[False-one-shot]`
  and `[True-one-shot]`.
- **What is wrong (observed):** with the variable unset, all five fail with `code: missing_key`
  ("GEMINI_API_KEY is not set"). Each recipe names `api_key_env="GEMINI_API_KEY"` (for example
  `:72, :254`), but the tests set only `OPENAI_API_KEY`. The connector is stubbed
  (`_dummy_execution`, `:53-61`), so nothing is sent, and `README.md:669-670` ("does not … spend
  provider funds") holds.
- **Why it matters:** a public contributor or CI without the variable sees five unexplained
  failures beyond the two known ones. The suite also silently depends on a developer's real
  credential being present.
- **Remedy:** set `GEMINI_API_KEY` to a dummy value with `monkeypatch` in those tests, or name
  the variable they already set.

**B8 — Later. The skill's result-shape guidance omits `run apply`, and its exit-0 list
overstates one case.**

- **Location:** `SKILL.md:156-163`; `cli-reference.md:322-326`.
- **What is wrong (observed):**
  - The skill says where state sits for `run start`, `run resume`, `run one-shot` and
    `run status`. But the agent spends only through `run apply`, whose result takes the shape of
    the planned command: `data` for start (observed), `data.run` for one-shot (observed), and
    `data.runs[]` for samples (observed).
  - "A cancelled run … exit 0" is true for a first-signal drain, but a second Ctrl-C exits 1
    (`cli-reference.md:324-326`).
- **Why it matters:** this is minor. An agent reading a sample apply result has no stated path
  to its counts.
- **Remedy:** add one sentence saying that `run apply` returns the planned command's result
  shape, including `data.runs[]` for samples.

### Surface map (lens A, question 1)

Job stages: 1 install, 2 provider and key, 3 project and recipe, 4 trial, 5 full run, 6
failures, 7 export and join.

| Surface | Stage |
|---|---|
| `skill` | 1 (agent route) |
| `setup` | 2, 3 |
| `workspace` | 3 |
| `project create`, `list`, `show` | 3 |
| `project update` | 3 (routing column, defaults); 7 (export columns) |
| `project configure` | 2 (api-key); 7 (export section) |
| `project reset`, `remove` | none (housekeeping) |
| `recipe create`, `update`, `configure`, `list`, `show` | 3 |
| `recipe duplicate` | 4 |
| `sample-set create`, `list`, `show`; `sample run`; `sample compare` | 4 |
| `run start` | 4 (`--limit`), 5 |
| `run one-shot` | 3–5 combined |
| `run apply` | 4–6 (the spending gate) |
| `run list`, `status`, `inspect` | 5, 6 |
| `run stop` | 5 |
| `run batch-collect` | 5 (batch) |
| `run resolve`, `resume`, `accept`, `skip` | 6 |
| `run export` | 7 |
| `run label` | no clear stage; the README mentions it once (`:303`) |

| README section | Stage |
|---|---|
| Intro, Features | orientation |
| Quick start | 1, 2, 3, 5, 7 |
| Other setup routes | 3 |
| With a coding agent | all stages, agent route |
| Concepts | cross-cutting (consent) |
| Recipes, Settings and your provider, Attachments | 3 |
| Samples | 4 |
| Production runs and resolution | 5, 6 |
| One-shot | 3–5 |
| Batch runs | 5 |
| Files on disk | reference |
| Development | contributors (no user stage) |

| Skill file | Stage |
|---|---|
| `conversation.md` | all |
| `setup.md` | 1, 2 |
| `intake.md`, `request-design.md` | 3 |
| `send.md` | 4–6 |
| `stages.md` | 4, 5 |
| `recovery.md` | 6 |
| `handback.md` | 7 |

Stages that are poorly served:

- Stage 1 for PyPI users on both routes (A1, A3).
- Stage 3 source refresh (A5).
- Stage 7 on the terminal route (A7).

Surfaces that serve no public stage: the conversion and maintenance links and historical notes
(A6), Development, and arguably `run label`.

Places where a newcomer meets something before what it depends on: `README.md:176-179, 204-208`
(skill terms) and `:345` ("parameter contract 4").

## 5. Claim table (lens B)

Verdicts: **H** holds; **HC** holds with a caveat the text omits; **W** wrong; **U** untested
(the code supports it but no test exercises it); **NC** could not check or not checked.
"Observed" refers to the loopback walk or a dry run in `/tmp`.

| # | Claim (location) | Tier | Verdict | Evidence |
|---|---|---|---|---|
| 1 | Every recipe must name `--api-key-env`; there is no per-format default (`README.md:83-84`, `setup.md:115-117`) | 1 | H | Observed: `recipe create` without it is refused; `keys.py:29-38` |
| 2 | The key is read from the project `.env` first, then the environment (`README.md:86-87`, `setup.md:153`) | 1 | H | `keys.py:52-62`; observed `credential_source: environment`; `tests/cli/test_plan_credentials.py` passed |
| 3 | A key meant for one service is never sent to another through an ambient variable (`README.md:393-395`) | 1 | H | Only the named variable is resolved; clients receive an explicit key (`openai.py:296-298`, `openai_compatible.py:373`); Gemini raises when the key is empty (`gemini.py:512-518`) |
| 4 | `project configure` stores the key in `.env` and never prints it (`README.md:83-85`) | 1 | U | `env_file.py:16-25` creates the file with mode 0600; the interactive path was not run |
| 5 | The preview reports `credential_configured` (presence only) and `credential_source` (`README.md:274-277`, `SKILL.md:75`) | 1 | H | Observed `false/null`, then `true/environment` |
| 6 | A missing key means no approval can make a run execute (`setup.md:157`) | 1 | HC | Observed `missing_key` and 0 calls, but the preview is consumed and a run is created (B5) |
| 7 | Spending goes only through a saved preview; apply rechecks it and refuses drift (`README.md:271-285`, `SKILL.md:126-143`) | 1 | H | Observed "Previewed intent changed; preview again" after `recipe update`; `test_phase9_saved_plans.py` passed |
| 8 | Repeating an applied ID without `--yes` recovers and never spends (`README.md:131, 287-288`, `SKILL.md:142-143`, `recovery.md:139-140`) | 1 | H | Observed stub calls stayed at 9; `test_preview_saves_only_plans_and_execution_line_replays_without_spend` passed |
| 9 | `--no-input` grants nothing (`README.md:269`) | 1 | H | Observed "Permission required. Re-run with --yes" and 0 calls |
| 10 | Direct `--yes` on a spend command is unbound (`README.md:288-289`) | 1 | NC | Stated in `run start --help`; not exercised |
| 11 | Status, inspect, resolve, accept, skip, export and label never contact a provider; `batch-collect` is the refresh (`README.md:303-304`, `SKILL.md:131-135`) | 1 | H | Connectors are built only for execution and batch reconcile (`app/runs.py:1394-1396, 2279-2292`), not on accept/skip/export paths (`:2251-2277, 2857-2950`); observed no stub calls from status, inspect or export |
| 12 | The spend class is start, one-shot, resume, apply and sample run (`SKILL.md:133`) | 1 | H | `--help` for each shows `--yes`/`--dry-run` |
| 13 | Automatic retries cover only proven-unsent transport failures, 429, and 503 with usable `Retry-After`, from a shared budget of 3 (`README.md:26-27, 541-546`) | 1 | H | Observed: 429 gave 4 calls with delays 1, 2 and 4 s; 500 gave 1 call. `test_retry_after_sets_uncapped_minimum_wait` and `tests/runs/test_failure_limits.py` passed |
| 14 | Previews disclose the retry allowance (`README.md:173-174`, `send.md:34-36`) | 1 | H | Observed `generation.retry_count: 3` and human "Retries 3" |
| 15 | `possibly_billed` is true for a 5xx and false for a 429 (`README.md:535-540`, `recovery.md:83-93`) | 1 | H | Observed job 0003 (500) `true`, job 0004 (429) `false` |
| 16 | The resume preview shows possible charges and last failure reasons (`README.md:513-514`, `stages.md:121-135`) | 1 | H | Observed `possibly_billed_count: 1`, `failure_reason_counts: {other: 1, rate_limited: 1}` |
| 17 | Completed rows are not resent; no paying twice (`README.md:9-10`, `for-agents.md:14`, `stages.md:120`) | 1 | HC | Synchronous: observed `replay_counts.completed: 0`. Batch after a pilot re-pays (B2) |
| 18 | `strict` is sent only when `strict_schema` is set (`README.md:30-31`) | 1 | H | `openai.py:209-213`, `openai_compatible.py:212-215` |
| 19 | SDK option names are refused in extras (`README.md:426-427`) | 1 | H | Observed `timeout` refused |
| 20 | Gemini batch refuses extras (`README.md:366-367, 589-591`) | 1 | H | Observed dry-run error "Batch runs cannot carry generation.extra_body" |
| 21 | Base URL must be HTTPS or a literal loopback address (`README.md:398`) | 1 | H | Observed `http://example.com` refused and `127.0.0.1` accepted |
| 22 | Dispatch uses the frozen endpoint and ignores SDK environment overrides (`README.md:399-401`) | 1 | H | Explicit `base_url` in `openai.py:238, 296-298` and `gemini.py:525`; `test_s5a_surface` sets `OPENAI_BASE_URL` (`:191`) and passes |
| 23 | `recipe show` never prints prompt or schema contents or credentials (`README.md:403-404`) | 1 | H | Observed: no prompt text in output |
| 24 | Instructions, row content and attachment bytes go to the provider (`SKILL.md:63-66`, `send.md:49`) | 1 | HC | On Gemini, files are stored in the Files API and deleted best effort (B3) |
| 25 | Every request and answer lands in `events.jsonl` (`README.md:3-5, 12-14`) | 1 | H | Observed `prepared` with `request_text` and `system_instruction`; 9 `dispatched` events for 9 calls |
| 26 | A one-shot key must be in the environment (`README.md:562-563`, `setup.md:150-151`) | 1 | H | Observed: one-shot preview `credential_configured: false` without the environment variable |
| 27 | The skill install writes only after approval; `--force` replaces; the dry run writes nothing (`README.md:214-224`) | 1 | H | Observed `skill --dry-run` with `HOME=/tmp/…`: two targets planned, nothing written; `tests/cli/test_skill_command.py` passed |
| 28 | Token totals with coverage; not a cost estimate (`README.md:122-126`, `for-agents.md:24`) | 1 | H | Observed `provider_report_summary` with reported and missing counts |
| 29 | The workspace and keys are handled safely (implied by `README.md:81-99`) | 1 | HC | No version-control warning and no ignore file (B1) |
| 30 | Runs are resumable from their own records after interruption (`README.md:9-10`) | 2 | H | `test_crash_before_dispatch_recovers_without_setup_for_each_command` passed; observed resume targets only failed rows |
| 31 | Runs are reproducible: prompts, settings and rows frozen before the first request (`README.md:11-12`, `llms.txt:5`) | 2 | HC | Observed `frozen/` and full rows in `jobs.jsonl`; answers are not reproducible (B4) |
| 32 | Recipe edits never reach an existing run (`README.md:241-242, 429-430`) | 2 | H | Observed frozen copies, and drift refusal for an unapplied preview |
| 33 | An older-contract run refuses dispatch (`README.md:345-346`) | 2 | H | `test_old_contract_refuses_before_old_or_new_format_dispatch` passed |
| 34 | `unfinished` selects pending and failed rows; `pending` selects pending rows only (`README.md:512-516`, `stages.md:130-133`) | 2 | H | Observed: `unfinished` selected the 2 failed rows; `test_plan_resume_job_ids_*` passed |
| 35 | Ten consecutive failures stop starting rows (`README.md:553-558`) | 2 | H | `tests/runs/test_failure_limits.py` passed |
| 36 | `--limit` freezes all rows and leaves the rest pending; `resume --scope pending` continues (`README.md:575-578`, `stages.md:13-20`) | 2 | H | Observed with both `run start` and `one-shot --limit 1`: 1 completed, 5 pending |
| 37 | `--batch` refuses `--limit` (`README.md:578, 589`) | 2 | H | Observed refusal |
| 38 | While a batch owns jobs, execution, accept, skip and export are blocked (`README.md:605-607`, `recovery.md:108`) | 2 | H | `test_provider_owned_batch_blocks_export_and_resolution_mutations` passed |
| 39 | `batch-collect` never submits; an uncertain submission is never resubmitted (`README.md:40-41, 603-607`) | 2 | H | `test_dropped_batch_create_reply_leaves_the_submission_unknown`, `test_collection_failed_resume_never_dispatches_and_abandon_has_own_attestation` and `test_batch_collect_wait_on_abandoned_work_stops_without_spend` (in `tests/e2e/test_gemini_wire.py`, which passed in full) |
| 40 | Abandoning a batch needs `--abandon-batch` and an approved preview (`README.md:607-608`) | 2 | H | `test_zero_match_abandon_requires_yes_and_records_attestation` passed |
| 41 | `run stop` interrupts waits and prevents further calls (`README.md:545-546`) | 2 | H | `test_manual_stop_during_backoff_prevents_another_dispatch` passed |
| 42 | Exit 0 for a dry run, cancellation, timed-out wait and failed batch submission (`SKILL.md:156-158`) | 2 | HC | Observed dry run 0 and `missing_key` 1; a second Ctrl-C exits 1 (B8) |
| 43 | Full export needs every job resolved; partial export needs permission (`README.md:526-527`) | 2 | H | Observed `partial_export_required`, then 4 rows with `--allow-partial` |
| 44 | A torn final log line is repaired by the next locked command (`README.md:654-656`) | 2 | U | `test_log_dispatch_cannot_follow_a_torn_tail` passed; repair and kept bytes not checked |
| 45 | Other `run` commands refuse sample runs (`README.md:485-487`) | 2 | NC | Observed only that `run list` omits sample runs |
| 46 | One request per row (`README.md:3`, `for-agents.md:12`) | 3 | H | Retries and Gemini uploads are disclosed elsewhere |
| 47 | Python 3.12+, macOS/Linux, WSL (`README.md:50`) | 3 | H | `pyproject.toml` `requires-python`; platforms not checked |
| 48 | A UTF-8 byte-order mark is ignored (`README.md:52-53`) | 3 | H | `csv_input.py:18`; `test_csv_loader_strips_an_excel_byte_order_mark` |
| 49 | Install with `pip install .` (`README.md:57`) | 3 | W | Wrong for PyPI readers (A1) |
| 50 | The four source forms (`README.md:142-149`) | 3 | H | Observed directory (`id,attachment`) and `--column` sources |
| 51 | Workspace resolution and the `workspace` command (`README.md:250-261`) | 3 | H | Observed `./genmaster` default, root, exists, count |
| 52 | Default `gemini` / `gemini-3.8-flash` (`README.md:388`) | 3 | H | Observed in recipe; remote availability NC |
| 53 | Retired format values refused with a remedy (`README.md:395-396`) | 3 | H | Observed `api_format 'openai' was renamed to 'openai-responses'` |
| 54 | A multi-recipe sample reports a workbook; `sample compare` (`README.md:481-483`) | 3 | H | Observed `comparison_root` in the apply result |
| 55 | Default-mode rendering (`README.md:323-325`, `request-design.md:39-50`) | 3 | H | Observed `request_text` `<TEXT>\nROW-1 alpha\n</TEXT>` and literal `system_instruction` |
| 56 | File layout (`README.md:614-644`) | 3 | H | Observed `plans/`, `inputs/source.csv`, `run.json`, `frozen/`, `jobs.jsonl`, `events.jsonl`, `exports/` |
| 57 | The source CSV is the project's data source (`README.md:235`) | 3 | HC | It is a copy, with no refresh route (A5) |
| 58 | Every command has complete help with examples (`README.md:308-309`) | 3 | W | Two examples fail; "temporary" wording (B6) |
| 59 | Every flag and command named in the README, skill, `for-agents.md` and `llms.txt` exists | 3 | H | Scripted check: 51 flags and every backticked command found in `--help` |
| 60 | Skill `metadata.genmaster-version` equals the package version | 3 | H | `0.3.29` = `pyproject.toml` = `--version`; `tests/test_skill_content.py:105` passed |
| 61 | `skill --print` rewrites references to absolute paths (`request-design.md:152-153`) | 3 | H | Observed absolute paths |
| 62 | JSONL state locations (`SKILL.md:161-163`) | 3 | HC | `run apply` shape omitted (B8) |
| 63 | The default test suite spends nothing (`README.md:669-670`) | 3 | HC | The connector is stubbed, but 5 tests need an ambient key (B7) |
| 64 | `setup` guides project, recipe and credentials (`README.md:135-140`) | 3 | NC | Interactive only |
| 65 | Guided commands never open a persistent menu (`README.md:265-266`) | 3 | NC | Interactive only |
| 66 | Customised templates and brace rules (`README.md:326-337`) | 3 | NC | — |
| 67 | Schema delivery modes and extraction order (`README.md:352-361`) | 3 | NC | — |
| 68 | Schema-free JSON object through extras (`README.md:363-367`) | 3 | NC | — |
| 69 | `schema_warnings` for strict on OpenAI formats (`README.md:369-373`) | 3 | NC | — |
| 70 | Per-row recipes and per-row extras (`README.md:380-386`) | 3 | NC | — |
| 71 | Extras import and merge rules (`README.md:412-425`) | 3 | NC | Only the `timeout` refusal checked (#19) |
| 72 | Attachment hash at preparation time; blank cell means no attachment (`README.md:459-466`) | 3 | U | Observed the `attachment_hash_scope: preparation_time` field without an attachment |

**Coverage.** I extracted 72 claims, grouping where one passage makes one promise. The README's
recipe-contract passages (`README.md:313-455`) contain more fine-grained claims than the table
lists; I grouped them into rows 66–71.

| Tier | Claims | Checked by observation, code or test | Not checked |
|---|---|---|---|
| 1 | 29 | 28 | 1 (#10) |
| 2 | 16 | 15 | 1 (#45) |
| 3 | 27 | 19 | 8 (#64–#71) |

Claims #4 and #44 count as checked with verdict U: the code or a related test supports them, but
I did not exercise the full behaviour.

**Not checked:**

- Tier 1: #10, direct `--yes` being unbound.
- Tier 2: #45, sample-run refusals by other `run` commands.
- Tier 3: #64–#71 — guided `setup` and menus (interactive), customised templates, schema delivery
  and extraction, JSON-object extras, `schema_warnings`, per-row recipes and extras, and the full
  extras merge rules.
- Not attempted: live provider behaviour of any kind, including Gemini Interactions and batch
  wire behaviour beyond the passing stubbed tests, model availability, and provider billing.
  PyPI rendering (A1) is inferred and could not be observed before publication.
- Skill claims that govern agent conduct (consent questions, cards, `GENMASTER.md`) are protocol
  rules, not CLI behaviour. I read them for consistency with the CLI but did not count them as
  behavioural claims.

**Teardown.** The loopback stub was stopped, and this audit's disposable `/tmp` workspaces, help
dumps and wrapper scripts were removed.
