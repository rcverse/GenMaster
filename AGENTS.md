# AGENTS.md

## Product Truth

`README.md` and the pages in `docs/` define the product for users. The README introduces the
product. `docs/concepts.md`, `docs/data-and-cost.md` and `docs/how-to/` own detailed behaviour.
`docs/commands/` and `docs/reference/` own exact commands, settings, statuses, files, output and
exit statuses. Keep them consistent. When documentation and code disagree, follow the README and
the behaviour pages unless the user explicitly says otherwise. Where they are silent, follow the
reference pages.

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
  `docs/dev/maintenance-concerns.md` and the packaged skill. Edit them
  in the same change as the behaviour they describe. Write them as the contract as it stands; what changed
  and why belongs in the commit message.
- **Direction:** `docs/dev/specs/` holds specs, plans, memos and deferred notes for work not yet
  done.
- **Records:** `docs/dev/reviews/` holds review briefs, external reviews and adjudications for
  work still open.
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
  `console`. Record output from GenMaster against a local stand-in, never write it by hand.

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

- One CSV source kind. Every row assembles freely: fields or none, attachments or none.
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
reason, tests through the real CLI path, and an update to the pages that describe it. Before declaring a CLI/config change
done, check that the config surface, runtime usage, persistence artifacts, and documentation agree.

## Error Messages

- An error either names a specific next step, or it shows the message and stops. No generic
  "try again" filler.
- Remedies live in `cli/present.py::_infer_error_context()`: a substring trigger maps a message to
  a category, why it matters, and next steps. A trigger must be specific enough not to fire on a
  neighbouring error family that shares a word.
- Any command named in a remedy must be real. Verify with `uv run genmaster <command> --help`.

## Logging

Use `loguru`. Console output stays concise and beginner-scannable. Run file logging stays with the
run artifact and carries run, job, and attempt context.

## Verification

```text
uv run pytest
uv run ruff check
uv run pyright
```

The live Gemini test is gated behind `GENMASTER_LIVE_GEMINI=1` and a real key; the default suite
spends nothing. For behavior changes, write the failing test first. Before claiming completion,
run the verification that covers the change and report exactly what ran and what stayed gated.
For behavioural evidence at no cost, run the local stub `tests/e2e/fake_provider.py`;
`.claude/skills/mock-e2e/SKILL.md` walks through it.

Size the gate to what the commit changes. Runtime code, tests or packaging: all three
commands above. Text only (README, `docs/`, `llms.txt`, skill files under
`src/genmaster/skills/`, review records): the tests that read the edited files
(`grep -rl <path> tests`) plus `uv run ruff check`; the full suite cannot fail on text it
never reads.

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
