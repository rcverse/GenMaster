# AGENTS.md — how to work in this repo
<!-- harness rules 6.3 · kept up to date by harness-setup -->

GenMaster is a Python CLI with a built-in skill for coding agents. It applies one set of LLM
instructions to every row of a CSV, for people who write scripts and people who work through an agent.

The first half of this file is how work runs here. The second half, from [Product Truth](#product-truth),
is what is true of GenMaster and binds every change.

This repo runs a development harness. The owner steers the product in plain language; you do the
code-level work and prove what you claim. Work that contradicts recorded truth stops and is surfaced,
never silently reconciled. Speak to the owner as a senior engineer to someone who isn't one: easy
words (ASD-STE100 Simplified Technical English: one word to one meaning, one idea to a sentence, the
actor named), a human voice, the context they need, a recommendation with every decision.

## Start on a new machine

Everything needed to continue is on GitHub. After cloning:

```bash
git config user.email 15172074+rcverse@users.noreply.github.com   # the owner's commits; set per clone
uv sync
npx skills add git@github.com:rcverse/rcverse-custom-skills.git -g --skill harness-setup harness-spec harness-plan harness-build
```

- Check `git config user.email` before the first commit. Commits are public, and a global personal
  address would be published. Merging on GitHub uses the account's own setting, "Keep my email
  addresses private".
- The skills repository is the owner's and private. A contributor without it works by ordinary pull
  request under the rules in the second half of this file.
- Work in flight: `git fetch`, then look for `origin/D-NNN` branches, `deltas/` on `main`, and
  `origin/handoff/*` branches, which hold commits that were waiting for a push to `main`. Resume a
  delta with `/harness-build D-NNN`.
- The checks need no API key. The second check needs the Codex CLI, signed in.

## When an ask arrives, weigh it

An ask that changes nothing — a question, a diagnosis, a second opinion, a status read — you answer.
Otherwise it is a **quick fix**, part of a delta already open, or a new **delta**. When the owner names
the weight, check it: glance at the active deltas for overlap, and say a mismatch in product terms ("you
called this a quick fix, but it touches login — I'd open a delta"). When they don't, give your read and
its reason. A quick-fix read proceeds unless they object. A delta read opens a delta: say so, then
invoke `harness-spec` unless they say otherwise. A delta-weight ask the owner chooses not to govern
proceeds only on a recorded waiver: a trailer in the commit that lands the work, naming the waiver and
its reason — the commit, because it travels with the work.

## Quick fix — the short route

Small, reversible, one sitting, and nothing new the owner would see beyond the ask. Say it in one
line, naming any overlap with work in flight; unobjected, that line permits its one commit. Run the
smallest check that would fail if the fix were wrong. Before the commit, read
`docs/dev/decisions/README.md` and apply its test to every choice the fix made, as a reader without this
session would see it; a choice that qualifies gets its entry first. The commit is the whole record
only when no choice qualifies. A fix that outgrows its claim stops and becomes a delta.

## Delta — the full route

Heavier work is a delta: one piece of work the owner approves, accepts, and could undo as a whole, in a
numbered folder under `deltas/` holding its spec, its tasks, and its log. A fault found during that work, or
an ask the owner would judge together with it, joins it; a new delta is for what they would decide, accept,
or undo apart from it. When an ask joins, say so. While the brief is a draft, `harness-spec` takes it into
the draft; after approval it gets one line in the delta's log — `fold requested: {ask}` — and
`harness-build` takes it in.

`harness-spec` writes a short brief of what the owner will get, which they approve, and the working
contract agents build from. `harness-build` builds, checks, and closes it. `harness-plan` comes
between them when the work has milestones, parallel streams, a preparatory move, or a wide refactor.
Each is a skill, and checks its own precondition. To pick up work in flight, invoke `harness-build`:
it reads where things stand and routes. Abandoning a delta is explicit — the reason recorded, its
intent returned to `docs/dev/specs/deferred-work.md` or discarded on purpose; `harness-build` carries the walk. If a
harness skill is not installed, say so and ask the owner to install it; this file is not a substitute.

## Decision rights

Stop for the owner where they decide or need to see something, and where work cannot honestly
continue. Everywhere else, say what you are doing and continue under **Next:**, with what you will do
unless the owner says otherwise.

- **Always the owner's, whatever any setting below says:** everything in `docs/dev/irreversibles.md` ·
  discarding anyone's uncommitted work · changing a line of an approved brief · accepting a delta's work
  before it merges.
- **The owner's in this repo** [slot — the owner's to change]:
  - approving a delta's brief
  - seeing a preview before the brief is approved, when how the product looks or behaves is still open
  - how acceptance is presented before merge (acceptance itself always comes before merge)
  - push to `main`, merging a pull request included *
  - look-and-feel refinements
  - depth: splitting a delta into milestones
  - a new command, option or setting, and the default model
- **Delegated by the owner:**
  - approving a delta's plan: show it under **Next:** and continue *
  - pushing to GitHub without asking: a delta's branch after each commit, its `archive/D-NNN` tag once
    the delta has merged, and a `handoff/` branch; and opening the delta's pull request

  A delta's brief may change the items marked * for that delta.
- **The default reviewer** [slot]: Codex, model `gpt-6.2-sol`, high effort, in a scratch copy it may
  run and change. It reads every delta before acceptance. Say who is reviewing and go; the owner can
  name another at any time.

  ```bash
  git clone --quiet . "$SCRATCH" && codex exec -m gpt-6.2-sol --effort high --sandbox workspace-write \
    --ephemeral -C "$SCRATCH" -o "$REPLY" - < "$REQUEST"
  ```
- **Safe to assume:** reading and exploring · edits inside a task's boundary · running checks · the
  delta branch, and commits on it once its brief is approved · correcting a delta's working contract
  where its brief still holds and nothing is put at risk, shown to the owner at acceptance · running each
  task inline, or by a helper the owner approved · starting the review with the default reviewer · writing
  a delta's records, and committing them with any truth-file change the owner approved in that gate ·
  deferring a decision by name · any reversible local action.

## Safety floors

- **Irreversibles** (`docs/dev/irreversibles.md`): stop, say what would happen in plain words, and get
  the go-ahead, except where the entry itself says a brief the owner approved covers it. Asked to take the
  action now, say the consequences first; the go-ahead comes after them. Cleared for later, as in "push it once
  the checks pass" before a night away, you have the go-ahead for the actions named: log it as `ruled` where a
  delta is open, take each when the work reaches it, and report it. It never stands in for accepting a delta's
  work they have not seen. No permission prompt backs this list up; the owner relies on you to keep it.
- **Delete with `trash`**, files and folders alike, your own scratch included, so that a mistake can be taken
  back. `rm` is for a machine that has no `trash`.
- **At any stop, end the turn on the question.** Only the owner's answer in a later message decides
  it.
- **A blocked tool call or a denied permission** is the safeguard working. Leave that action undone, with
  no workaround and no retry in another form, and tell the owner what was blocked and what you
  recommend. Ordinary steps bundled with it, and work that does not depend on it, carry on.
- Secrets and credentials stay out of output, logs, and commits.
- **Unexplained change:** any working-tree change that appears after the last conductor commit and is
  neither the verified return under inspection nor a delta's record that you wrote, or can show the
  last thread wrote. A record's form does not show who wrote it. It is someone's work: leave the file
  as it is, keep it out of every commit, tell the owner once, and carry on. When your work needs that
  file — a task edits it, a check you rely on reads it, or it is the record of a delta you are working
  on — stop before the next write or commit, and the owner chooses: adopt it into a named task; preserve
  it at a named recoverable location; or discard it, with their explicit permission. A ruling about which
  product truth controls does not choose a file's disposition. `Set aside` means preserve, and is
  complete only when its location and owner are recorded.

## Evidence and recorded state

- "Done" needs evidence: the check that ran, its command, and what it showed. Green tests alone do not
  prove what the owner will use: run the real thing yourself. Hand the owner only what needs their
  judgement or their hands, with what to look at and what they should see.
- A task's check is decided before its code: on its task line, or in a quick fix's declaration line.
- Surface a decision bigger than the task at hand: now if it blocks, otherwise at the next pause, with
  a recommendation.
- Recorded state beats recollection. Pick work up from the files (the log, the tasks, git), and before
  stopping, record what the next session needs.

## Where truth lives [slot]

The harness skills name default homes. Here `docs/` is the published website, so the homes are these;
when a skill says the path on the left, use the one on the right.

| The skills say | Here |
|---|---|
| `docs/product.md` | What GenMaster does: `README.md` and the `docs/` pages. Who it is for and why: `PRODUCT.md` |
| `docs/design.md` | `DESIGN.md` |
| `docs/context.md` | `docs/reference/glossary.md`, written for users, in its own table format. Read it once per session, before the first harness decision or dispatch, and use its terms |
| `docs/deferrals.md` | `docs/dev/specs/`, for decisions parked on purpose and faults the owner let wait: the file that owns the topic, else `deferred-work.md`. Each entry carries the moment it comes due. An idea parked in passing ("someday") is clarified with the owner in one line first |
| `docs/decisions/` | `docs/dev/decisions/`; its `README.md` holds the test and the entry shape |
| `docs/irreversibles.md` | `docs/dev/irreversibles.md`; it also says what the guard in `.claude/settings.json` refuses |
| `docs/archive/` | `docs/dev/archive/`: one note per finished delta, its full record at the tag `archive/D-NNN` |
| `deltas/` | the same: work in flight, each with its own log |
| `.harness/` | the same: `observations.md` is committed; drafts in `staging/` are gitignored |

## Keeping this file true

Slot sections change in place, a line entering only after a lived episode and announced when made.
Other sections change only through `harness-setup`; note an improvement as one line in
`.harness/observations.md`. Wrongness in the truth files is fixed when noticed; a conflict between the
files and reality goes to the owner.

## Git and commits [slot]

**A fresh clone must be able to carry on.** Whatever the next session needs is committed and on GitHub
before this one stops.

- A delta gets a branch, `D-NNN` or `D-NNN-M#`, with a commit per verified task. Truth files merge with
  the code at close, so `main` never holds code its own docs contradict. Push after each commit, as
  `git push origin D-NNN`.
- Open the delta's pull request before acceptance, so CI has passed when the owner decides. Once they
  accept and give the go-ahead to push to `main`, merge it with a merge commit, which keeps each
  task's commit, and pull.
- Quick fixes and a delta's first records are committed to `main` locally. Pushing `main` waits for the
  owner: it can publish the website at once, without waiting for the tests. Before a session stops,
  ask to push what is waiting there. If they decline, push it as `handoff/<date>-<topic>` and say so.
- Before a session stops, move anything still needed out of `.harness/staging/` into the delta, and name
  whatever still exists on this machine alone.
- **Everything committed is public.** Before each commit, check that it holds no secret, real data,
  personal detail or home-folder path; the owner's words are quoted only where the wording matters. A
  security weakness with no released fix goes in a private GitHub security advisory, never in a
  commit, a log or a review file.
- In a build, only the conductor runs git; a dispatched helper agent never does.
- A delta's approved brief — at deep depth, the milestone's — is the standing permission to commit on
  its branch. A quick fix's unobjected declaration permits its one commit. A delta's own
  records — its folder under `deltas/` — are committed by the gate that writes them, at any stage, on
  the branch the delta is on (main until build cuts its branch), together with any truth-file change
  the owner approved in that gate (a glossary term, a backfilled gap) and nothing else. Outside these, no
  commits.
- Releases go through `/release` alone, and only when the owner starts one.

## Commands [slot]

- test: `uv run pytest -n auto -q` · lint: `uv run ruff check` · types: `uv run pyright` · website:
  `uv run --locked --group docs python site/docs/build.py` (`--serve` to preview)
- run: `env -u GEMINI_API_KEY -u OPENAI_API_KEY uv run genmaster --workspace PATH …`
- Drive it, as an agent: `.claude/skills/mock-e2e/SKILL.md` walks the CLI against a local stand-in
  (`tests/e2e/fake_provider.py`), with a dummy key and a disposable workspace, at no cost.
- The trusted check — the one the owner believes: the four commands on the first line, all passing.
  `uv run python scripts/check.py` runs them at once, in about 80 seconds on ten cores; with test paths
  after it, those tests, lint and types. CI runs the four too, with the tests on each supported Python
  version. The live Gemini test stays gated behind `GENMASTER_LIVE_GEMINI=1` and a real key.

Size a task's check to what its commit changes; a delta's close runs the trusted check whole.

- Runtime code, tests or packaging: tests, lint and types. For behaviour changes, write the failing
  test first.
- Text only (README, `docs/`, `llms.txt`, skill files under `src/genmaster/skills/`, review records):
  the tests that read the edited files (`grep -rl <path> tests`) plus lint, and the website build when
  a page under `docs/` outside `docs/dev/` changed.

Report exactly what ran and what stayed gated.

## Environment quirks [slot]
<!-- a line enters only after something actually broke here: what failed, what to do instead -->

- The shell may export real provider keys. Run `genmaster` outside pytest with
  `env -u GEMINI_API_KEY -u OPENAI_API_KEY`; the test suite removes them itself.
- Pass `--workspace PATH` when running from inside the checkout. Without it, GenMaster makes a `genmaster`
  folder there.
- `TERM=dumb` fails `tests/cli/test_progress.py`. Run the suite with the terminal's own `TERM`.
- Tests that press Ctrl-C misbehave when the suite runs under a shell `&`. Run it in the foreground.
- A command that ends in `tail`, after a pipe or a `;`, reports the exit status of `tail`. Save a check's
  output to a file and end on the check. Before you say that GitHub's checks passed, read each one with
  `gh pr checks NUMBER`.
- Join lint and types to every commit with `&&`, a commit of records included: `uv run ruff check && uv run
  pyright && git commit …`. Three commits went out with a lint or type error, each checked beside the commit or not at all.
- zsh does not split `$VAR` into words, and BSD `env` needs each `-u` before the assignments.
- An older uv writes `uv.lock` in an older format. After a change to it, check that its `revision` did not
  go down.

## Style deviations [slot]

Follow the codebase as found; the linter owns what it can enforce. Only exceptions the owner ruled on
live here.

## Product Truth

`README.md` and the pages in `docs/` define the product for users. The README introduces the
product. `docs/concepts.md`, `docs/data-and-cost.md` and `docs/how-to/` own detailed behaviour.
`docs/commands/` and `docs/reference/` own exact commands, settings, statuses, files, output and
exit statuses. Keep them consistent. When documentation and code disagree, follow the README and
the behaviour pages unless the user explicitly says otherwise. Where they are silent, follow the
reference pages. `PRODUCT.md` says who the product is for and why; where it disagrees with those pages
about behaviour, they win.

`docs/guide.md` and `docs/cli-reference.md` are index pages. Released versions, `docs/for-agents.md`
and two error messages link to their headings, so keep the headings and put content on the page
that owns it.

The operating protocol for an agent
running the CLI on a user's behalf is the packaged skill at `src/genmaster/skills/genmaster/`
(read it with `genmaster skill --print`); an agent MUST read and follow it before running
commands, especially its consent rules around spending and sending data. `docs/for-agents.md`
is the entry page for an agent that reaches the repository. It checks fit, has the agent read
the skill from the repository before installing anything, and hands off to the skill's
onboarding; the operating protocol itself lives only in the skill. Keep the reference pages and the skill in sync with behavior. A change an
operating agent can observe (commands, flags, fields, states, remedies, skill text) reaches
users in the next release, under a new version. Leave the version to the release workflow
(`.github/workflows/release.yml`): it bumps the package version and writes it into the skill's
`metadata.genmaster-version`, which always equals it.

Keep the operator skill provider- and adapter-neutral, including its references and examples.
Teach discovery through installed help and targeted official API/SDK documentation for the
user's chosen service; exact provider mappings and capability rules belong to their code
owners and the reference pages.

## Document Lifecycle

- **Current:** `README.md`, every page in `docs/` outside `docs/dev/`, `AGENTS.md`, `llms.txt`,
  `PRODUCT.md`, `DESIGN.md`, `docs/dev/maintenance-concerns.md`, `docs/dev/irreversibles.md`,
  `docs/dev/decisions/` and the packaged skill. Edit them
  in the same change as the behaviour they describe. Write them as the contract as it stands; what changed
  and why belongs in the commit message.
- **Direction:** `docs/dev/specs/` holds specs, plans, memos and deferred notes for work not yet
  done.
- **Records:** `deltas/` holds each delta's brief, log and reviews. `docs/dev/reviews/` holds review
  briefs, external reviews and adjudications for other work still open.
- **A finished delta** leaves a note in `docs/dev/archive/` and its full record at the tag
  `archive/D-NNN`. The next two rules are for every other document.
- **Retire** a spec, record or piece of evidence once current work no longer needs it: a spec
  when its work lands, a round's plan, specs and reviews when the round closes. First carry any
  still-open item into a file under `docs/dev/specs/`, and update every link and test that reads
  the file. Then `git rm` it, listing each removed path and why in the commit message. Keep anything an
  open plan, spec or test still reads until that work closes.
- **Find** retired documents in git history: `git log --diff-filter=D --name-only -- docs/` lists
  them, and `git show <commit>^:<path>` reads one. Documents retired before this repository's
  first commit, and commit hashes cited from that time, live in the owner's private archive
  repository. Read them as history; older material uses the retired `Profile`/`Session`
  vocabulary.

## Documentation Site

`docs/`, without `docs/dev/`, is published beside the home page at
https://rcverse.github.io/GenMaster/docs/. `zensical.toml` holds the page list and
`site/docs/theme/` the look, which follows `DESIGN.md`.

```text
uv run --group docs python site/docs/build.py --serve    # build everything and preview it
uv run python scripts/cli_reference.py                   # after a change to a command or option
```

- The build stops on a broken link or heading. Links to files outside `docs/` are full GitHub URLs.
- The menu follows the six steps of a job, defined on `docs/index.md`. A step or task page shows the
  shortest working route and has no option tables. A reference entry has the exact command, option,
  setting, status, file, field or message as its heading or as the first cell of its table row, which
  is what gives it an address and a search result of its own.
- `docs/commands/` between `<!-- cli: ... -->` and `<!-- /cli -->`, and the lists in
  `docs/reference/commands.md` and `options.md`, are generated from the CLI and from
  `scripts/cli_reference.toml`, which says what each command sends, costs and writes. A new command
  needs an entry there. Tests fail when any of them is out of date or incomplete, and when any page
  shows a command or option that does not exist.
- `site/docs/pages.py` turns `bash` and `console` blocks into terminal windows, and publishes every
  page's Markdown at its own path and `llms.txt` at the root of the site.
- Each fact has one owning page. Other pages link to it.
- Use Markdown that GitHub also renders. Mark commands to type as `bash` and recorded output as
  `console`. Record output from GenMaster against a local stand-in, never write it by hand:
  `uv run python scripts/doc_screens.py NAME` shows the recorded screens, and a test checks each quoted line.

## Core Model

```text
Project -> Recipe -> Sample Set -> Run -> Job -> Attempt
```

Keep terminology aligned with that model. Do not reintroduce the retired `Session -> Job ->
Attempt` architecture or the `Profile` name.

A run binds a *default* recipe; when the project names a recipe column (`project.recipe_field`),
a job may override it per row, and blank cells fall back to the default.

## Architecture

Package map: `cli -> app -> project/runs/providers`.

- `genmaster.app` is the deliberate use-case layer; it looked thin once and survived an explicit
  review. Keep CLI modules thin (Typer declarations, prompts, confirmations, presentation) and put
  cross-package workflows in `app`. Do not "simplify" the layer away.
- Runs are the execution and artifact boundary; run workspaces on disk are the execution truth.
- Attempts are immutable; explicit resume creates another attempt, while automatic retries —
  which apply only where transport proves nothing was sent, or where the reply conventionally
  means the request was declined (429, and 503 with usable `Retry-After`) — stay inside
  the attempt they belong to. A bounded retry budget limits the cost if a provider bills it anyway.
  Synchronous failures project as `failed_request` or `failed_validation`; uncertain delivery
  stays in attempt evidence as `possibly_billed`, not a separate job status. `unfinished` resume
  selects pending rows and failed rows without a chosen answer; approving its saved preview is
  consent to send those rows.
  `pending` selects pending rows only, while `--rerun-resolved` and batch abandonment remain
  separate decisions.
- Runs freeze copied config, prompt, and schema assets; later recipe edits do not change runs.
  Each run manifest stamps the parameter contract version it froze under; a run frozen under an
  older contract refuses dispatch — the fix is a new run, never a
  reinterpretation of the frozen one.
- One-shot runs (`run one-shot`) still create normal project/recipe/run artifacts under the hood.
- State stays file-first and inspectable. No database-backed execution state.
- Batch runs are Gemini-only and live in `genmaster.runs.batch`. A live or uncertain provider
  batch owns its run's pending jobs (sync execute, retry, accept, and skip are blocked), and an
  unconfirmed submission is never auto-resubmitted — that fail-closed rule is what prevents
  double billing.

## Attachments

- One source kind: a table. `table_input.py` turns a user's `.xlsx`, semicolon or tab file into the
  project's comma CSV when the project is made, and every later step reads that copy with
  `csv_input.py`. Every row assembles freely: fields or none, attachments or none.
  Attachments are on when a recipe names one or more columns of file paths
  (`attachment_path_fields`, a list); a blank cell in any attachment column means
  "no attachment for that column on this row", not an error. A row left with neither, from a
  recipe that sends only files, has nothing to send and fails unsent.
- File types are not curated. No allowlist; the provider's error is the authority.
- Attachments are never copied. The CSV cell holds an absolute path; the request layer reads the
  bytes, guesses the MIME type, hashes what it read, and records that hash in the attempt.
- A problem with one row's data fails that row (`failed_request`, retryable); a problem with the
  run's configuration fails the run before any spend.

## Providers

`api_format` names an SDK surface GenMaster implements and tests. Three exist — `gemini`
(first-party), `openai-responses` (Responses API), and `openai-chat` (Chat Completions,
lowest common denominator). Both OpenAI formats work at OpenAI or an endpoint that documents
the selected format. Still no vendor table, no capability object, and no per-vendor branching
inside any adapter. `openai-chat` is a wire protocol spoken by many vendors, not a synonym for
openai.com.

GenMaster never sends `strict` unless the operator set `strict_schema` — some endpoints parse it,
ignore it, and return 200, and claiming enforcement that was not obtained would be a lie.

Generation parameters split into exactly two buckets: a small curated set — each format declares
handled-or-refused (with remedy) per control via its `providers/contract.py` FormatContract — and
pass-through extras under `generation.extra_body`, which the format's split function composes or
refuses by deterministic ownership rules. A new curated control needs real admission grounds
(GenMaster must coordinate it, or every format must take a position on it), not just usefulness.

## Prompts And Schemas

Prompt modes: `default` (literal system prompt, optional literal user suffix, app-generated
labelled blocks from selected fields) and `customized` (a required complete user template and
optional instruction template, both with selected `{field_name}` placeholders and `{{` / `}}`
for literal braces). Previews disclose filenames and fields by role and the union of both
templates’ fields. Template validation, sent-field
projection and rendering share the restricted grammar; other formatting syntax is refused before
dispatch. No others without an explicit product decision.

Structured output is per recipe/run and requires schema compatibility plus runtime validation.

## CLI Changes

The command surface is a settled product contract. A new command or flag needs a clear product
reason, tests through the real CLI path, and an update to the pages that describe it. A screen
follows `DESIGN.md`, "The terminal", by using `cli/page.py`, and a new command joins
`tests/e2e/test_screens.py`. Before declaring a CLI/config change done, check that the config
surface, runtime usage, persistence artifacts, and documentation agree.

## Error Messages

- An error either names a specific next step, or it shows the message and stops. No generic
  "try again" filler.
- Remedies live in `cli/present.py::infer_error_context()`: a substring trigger maps a message to
  a category, why it matters, and next steps. A trigger must be specific enough not to fire on a
  neighbouring error family that shares a word.
- Any command named in a remedy must be real. Verify with `uv run genmaster <command> --help`.

## Logging

Use `loguru`. Console output stays concise and beginner-scannable. Run file logging stays with the
run artifact and carries run, job, and attempt context.

## Maintenance

For SDK or transport upgrades, provider parameter/outcome/schema changes, model-default
changes, or release preparation, read `docs/dev/maintenance-concerns.md` and review the affected
entries. Use the owning code as the current value; record upstream evidence and relevant
verification when an external assumption changes. Keep shared authoring defaults in one owner.

Release through the project skill `.claude/skills/release/SKILL.md` (`/release`): it prepares
the release with the owner and runs the release workflow.

## Working Style

- Prefer simple, durable designs and small, reviewable diffs.
- Fail fast with clear errors.
- Avoid heavy dependencies; prefer the standard library and small proven libraries.
- If product logic is materially unclear or conflicting, stop and ask. Do not invent workflow
  rules.
- Keep documentation aligned with implementation: when behaviour changes, update
  the page that owns the fact, and `README.md` if it mentions it, in the same change.
