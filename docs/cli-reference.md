# CLI reference

The cross-command contracts of the GenMaster CLI: the command map, the conventions every
command follows, the machine-readable output protocol, and exit statuses.

This document deliberately does not repeat per-command flags and examples — those live in
the CLI itself and are always current there. Every command and leaf has a complete reference
via `--help`:

```bash
genmaster --help
genmaster run resume --help
```

Help is plain text. Option names and example lines print whole at any width, including
through a pipe; long descriptions wrap onto following lines instead.

For what the tool is and how its parts fit together, start from the
[README](../README.md).

## Command map

```text
genmaster setup
genmaster workspace
genmaster skill [--print] [--agent claude|agents] [--force] [--dry-run] [--yes]

genmaster project create NAME (--data PATH | --column NAME... | --empty-source) [--recursive]
genmaster project list
genmaster project show PROJECT
genmaster project update PROJECT [options]
genmaster project configure PROJECT [--section SECTION]
genmaster project reset PROJECT [--force]
genmaster project remove PROJECT [--force]

genmaster recipe create PROJECT NAME [recipe options]
genmaster recipe list PROJECT
genmaster recipe show PROJECT NAME
genmaster recipe update PROJECT NAME [recipe options]
genmaster recipe duplicate PROJECT SOURCE TARGET
genmaster recipe configure PROJECT NAME

genmaster sample-set create PROJECT NAME (--rows N | --percent P) [--seed N]
genmaster sample-set list PROJECT
genmaster sample-set show PROJECT NAME

genmaster sample run PROJECT [--sample-set NAME] [--recipe NAME...] [--yes | --dry-run]
genmaster sample compare PROJECT --run NAME...

genmaster run start PROJECT [--recipe NAME] [--limit N | --batch] [--yes | --dry-run]
genmaster run one-shot --data CSV [recipe options] [--limit N | --batch] [--yes | --dry-run]
genmaster run apply --id ID [--yes | --dry-run]
genmaster run list PROJECT
genmaster run status PROJECT RUN [--watch]
genmaster run stop PROJECT RUN
genmaster run batch-collect PROJECT RUN [--wait [--timeout-minutes N]]
genmaster run inspect PROJECT RUN [--job JOB]
genmaster run resolve PROJECT [RUN]
genmaster run resume PROJECT RUN [--scope unfinished|pending] [--limit N] [--job JOB...] [--rerun-resolved] [--abandon-batch] [--yes | --dry-run]
genmaster run accept PROJECT RUN JOB ATTEMPT --reason TEXT
genmaster run skip PROJECT RUN JOB --reason TEXT
genmaster run export PROJECT RUN [--format xlsx|csv|jsonl] [export options]
genmaster run label PROJECT RUN LABEL
```

`project create --column` and `--empty-source` write a source CSV whose headers start with
`id` and end with `attachment`, around any named columns. Both names are reserved, so
`--column id` and `--column attachment` are refused.

Creating the first project writes `WORKSPACE/.gitignore` when none exists. It ignores
`projects/*/.env`, `projects/*/inputs/`, `projects/*/runs/`, `projects/*/compare/` and `plans/`:
the key, data copies, requests, answers and saved previews. An existing `.gitignore` is never
changed.

### Why the names differ

`--recipe NAME` (`run start`, `sample run`) **selects** an existing recipe for the run to use.
`--recipe-name NAME` (`run one-shot`) instead **names** the recipe being created: a one-shot
generates its own project and recipe artifacts, so the value is new artifact identity, not a
lookup. The two spellings are deliberately different so a reader can tell a selection from a
creation at the call site.

One-shot uses the same recipe definition and admission as `recipe create`. Its `--limit N`
requires N >= 1, freezes every source row, and selects at most the first N rows in source order.
Its preview exposes `limit` and the selected `row_count`; progress totals follow that selection.
Execution returns the generated project/run identities; `run resume PROJECT RUN --scope pending
--dry-run` previews the remaining rows in that same run. `--batch` with `--limit` refuses before
preview or project creation. Applied previews recover without rereading original authoring assets, including flat historical
one-shot request evidence. Unapplied one-shot previews with the retired flat shape refuse with
“preview again”; author a fresh preview before spending.

`recipe` and `sample-set` have no `remove` verb. Runs freeze references to both — a run carries
its own copied prompt, schema, and configuration, and sample runs record the locked sample set
they drew from — so removal would orphan the history those runs depend on. The absence is
deliberate: supersede a recipe or sample set by creating a new one under a new name.

## Atomic and guided commands

`run resume --job` is repeatable to select several jobs. Repeated IDs select each
job once, preserving first-occurrence order. `--limit` applies to distinct eligible
jobs, and locked execution preserves the same unique-target rule.

`setup`, `project configure`, `recipe configure`, and `run resolve` are guided commands. They
collect input for one task and exit. They do not open a persistent menu.

A guided command needs the user's interactive terminal. Under `--no-input` or JSONL output,
or when a prompt finds no terminal, it refuses with error code `needs_terminal`. The API key
section's refusal names the terminal command, the variables the project's recipes name, and the
project's `.env`: the key is typed by the user and never passed as a flag.

`project configure` edits one selected Defaults, Export, Logging, or API key section.
`recipe configure` creates a missing recipe or edits one selected Prompt and input, Structured
output, or Generation section. Both show current values, prompt only for selected fields, review
the changes once, and leave saved values untouched when cancelled.

Every other route is atomic. Atomic routes never ask for missing request data or open discovery
menus. They may ask only for permission to spend, export partial results, reset a project,
remove a project, or install the agent skill.

- `--yes` grants execution permission.
- `--allow-partial` grants partial export permission.
- `--force` grants reset or removal permission, and on `skill` permission to replace an
  installed skill that differs.
- `--rerun-resolved` adds resolved jobs to intentional replay on `run resume`; scopes alone
  select unresolved work. It grants no execution permission.
- A resume preview reports how many selected rows may already have cost money and the last
  failure reasons. Approval of that preview is consent to send all selected rows, including
  failed rows whose requests may already have reached the provider.
  `--rerun-resolved` remains a separate choice for completed, accepted, or skipped jobs.
- `--dry-run` prints the plan and ends with a result that says nothing was executed (in JSONL,
  `executed: false`); it saves only the fresh preview, with no run mutation or spend.
- `--no-input` disables prompts but grants no permission.

Remedies and `next_steps` that lead to spending name the `--dry-run` preview, never a `--yes`
line. Apply the saved preview with `run apply --id ID` after approval. An error's
`operational_error.required_permission` names the permission involved; it is not a command.

A dry run still checks the configuration that planning can know without a provider: a recipe whose
per-row options column is missing from the source CSV, or configured on a format with no extras
surface, fails the dry run, and so does a source with a header and no rows. It never uses a
credential value, builds no provider client, and validates no individual row cells — a malformed options cell is reported when that row's job runs.
Every plan records, per recipe, whether the provider credential is configured
(`credential_configured`: presence only, never the value), so consent is not spent on a run that
cannot execute, and where it was found (`credential_source`: `project` for the project's `.env`,
`environment` for the process environment, or null). A human dry run with a missing key warns
before its approval line. Applying a start or resume preview checks every previewed recipe's key
again first: a missing key refuses with `missing_key` before the preview is used or a run is
created, so the same preview applies once the key is set. Plans also name each recipe's `prompt_mode` and `selected_fields`, the source fields its
requests are rendered from: in `default` mode every selected field is sent; in `customized`
mode only the union of fields named by its instruction and user templates is sent.

Each recipe preview also supplies `prompt_roles`. Production and sample plans put it on
each `recipes` entry; one-shot puts it at the top level; resume uses a map keyed by recipe
name. Its shape is:

```json
{
  "instructions": {"file": "system_prompt.txt", "fields": ["policy"]},
  "user": {"file": "prompt.txt", "fields": ["title"]}
}
```

Customised instructions are null when absent. Default instructions have no interpolated
fields; its user role lists every selected field and `file` identifies the optional literal
suffix, or is null when no suffix is supplied. This user role includes the generated
labelled payload. Customised role fields follow placeholder occurrence order and are
deduplicated within each role; `selected_fields` remains their deduplicated instruction-first
union. Literal escaped field-shaped text contributes no field.

Filenames are basenames: supplied file names in one-shot previews and canonical admitted
names in production/sample/frozen-resume previews. Applied-ID recovery reports frozen
roles, including for sample and resume, without reading original sources or dispatching.
Human previews label Instructions file, Instruction fields, User template/User suffix and
User fields. These fields describe prompt text; attachment columns retain their own
existing disclosure.

Each recipe preview also supplies `request_fields`: the exact request fields the recipe's
requests carry, listed as `path=value` lines in the format's own spelling and projected
from the same prepared request that execution records and dispatch consumes. Production
and sample plans put it on each `recipes` entry; one-shot puts it at the top level;
resume uses a map keyed by recipe name. The projection rules are:

- Tuning parameters render at their wire paths (for example `max_tokens=800`,
  `reasoning.effort=high`, `generation_config.thinking_level=low`). Residual extras
  flatten out of the SDK's `extra_body` wrapper to the top-level wire fields they
  become; recognized extras natives keep their composed containers.
- The schema body never appears. A schema-bearing container collapses to its type and
  the schema's filename: `response_format=json_schema (schema: schema.json, strict)` on
  the chat format, `text.format=json_schema (schema: schema.json)` on Responses, and
  `response_format=json (schema: schema.json)` on Gemini (batch previews use the
  generateContent spellings under `generation_config`).
- Fixed request policy the connector always writes is disclosed beside the tuning
  fields: `store=false` on the Responses format and on Gemini sync requests (the
  Gemini batch line carries no `store` field).
- Attachments render as one line per planned file part type with a bounded example
  filename and the MIME type guessed from its name, for example
  `file (doc.pdf, application/pdf)`; a Gemini part carrying media_resolution says so.
  Planned type coverage derives from every selected path cell, not the attachment
  forecast's example names, and blank cells contribute no part. Row content, prompt
  text and attachment bytes never appear.
- When the recipe names a provider-options column, the list ends with `rows may add or
  replace fields from COLUMN`, because a row's cell replaces top-level defaults. The
  preview is a recipe-level forecast: it never claims a particular row's values.

Building this list needs no credential, no provider client and no file read, so every
preview route stays credential-free: the model, endpoint and content roles are
disclosed elsewhere in the same preview, and frozen resume and applied-plan replays
project from the frozen configuration, so later recipe edits cannot change them.

Strict OpenAI recipe previews also supply `schema_warnings`, using the same production/sample
`recipes` entry, one-shot top-level field and per-recipe resume map shapes as `request_fields`.
Each warning names OpenAI's Structured Outputs source URL and the schema keyword or object path
that caused it; a path or missing-required finding can name property keys, but the schema body
is not printed. Human previews show the same strings in a **Schema warnings** row. These are
advisory findings, not dispatch refusals or proof of endpoint/model behaviour. Frozen resume and
applied-plan replays rebuild them from the frozen schema and configuration, without reading the
original assets.

Planning, dry runs, and run/job inspection use only local artifacts and persisted batch state.
They do not acquire mutation locks, construct provider clients, contact providers, or write
recovery. Interrupted attempts with a dispatch marker and no terminal report project as
`failed_request`, retain `stage: dispatch`, and report `possibly_billed: true`; attempt inspection
reports `recovery_projected: true` until execution persists recovery. Plan counts and selection
use the same projected state. Status, inspection, guided resolution, accept, skip, export, and
label never contact the provider. Status summary counts/run state and export readiness use the
same local job projection. Refresh provider state and collect results with `run batch-collect`
before previewing an owning operation. Stale local provider ownership fails closed.
Execution recovers and rechecks under the run mutation lock before synchronous setup.
Export also persists local recovery under its existing mutation lock, after the batch-ownership
guard, so durable completed reports shown as export-ready can be exported.

Resume planning checks the frozen parameter contract before consent, including dry runs and
batch operations that create requests or abandon results to spend again. A stale contract
requires a new run from the corrected recipe. Inspection, export, and collection of
existing paid work remain available; the gate never reinterprets historical artifacts.

Use complete flags for headless work:

```bash
genmaster --no-input run start papers --recipe summary --dry-run
# After approving the preview, substitute its printed ID:
genmaster --no-input run apply --id ID --yes
genmaster --no-input project remove papers --force
```


### Saved previews and plan application

A fresh `--dry-run` on `run start`, `run one-shot`, `run resume`, or `sample run`
saves the normalized arguments, full internal intent fingerprint, and displayed JSONL
plan forecast at `WORKSPACE/plans/ID.jsonl`. The plan reports `plan_id`, `plan_path`,
and a workspace-qualified `execution_line`:

```bash
genmaster --workspace /abs/genmaster run apply --id ID
# After approval of the preview and data transfer:
genmaster --workspace /abs/genmaster run apply --id ID --yes
# Recheck without writing or consuming:
genmaster --workspace /abs/genmaster run apply --id ID --dry-run
```

Saving a preview writes only its `previewed` record. It creates no run, writes no recovery,
and contacts no provider. Generated project/run names remain provisional until execution.
Each fresh preview has a distinct workspace-scoped ID for deliberate new work.

`run apply` is the only route for previewed execution. Every unused application needs
terminal approval or headless `--yes`, including an empty resume or reuse-only creation.
Batch abandonment requires explicit `--yes` with its saved attestation, even interactively.
Application never adds `--rerun-resolved` or `--abandon-batch` permission.
The arguments and the source, recipe, prompt/schema, selection, options, and resume state
are rechecked before spending, including under the relevant mutation lock. Drift refuses.

Under an exclusive lock on the plan file itself, application appends one `applied` record
with all recorded run roots before the first request. A run keeps its creation trace as
`approval` in `run.json`. Each later resume or creation-reuse approval is appended under the
run lock to `events.jsonl` as an `approval_recorded` event; `run status`, `run inspect` and
`run label` report these in order as `approval_history`. Reusing an existing run preserves its
original creation trace. Routes are `plan`, `yes`, and `interactive`;
traces use `plan_id`, `command`, `arguments`, `intent_fingerprint`, and `approved_at`.
Sample traces retain the complete member list as backup consumption evidence. A finished
comparison adds a `compared` record with the workbook path. A trace proves approval,
not successful or completed generation.

Repeat an applied ID after lost terminal output, without `--yes`. It reports
`request_reused: true` for start, one-shot, resume, and sample. Recovery precedes current
source/recipe/sample-set lookup and mutable label resolution. It requires no approval or
provider setup, spends nothing, and never buys missing or unfinished work. Missing recorded
runs refuse replacement, including after project reset/removal. A fresh approved preview is
required for replacement work. A published run survives a crash before dispatch; if application
was recorded before run publication and publication failed, recovery refuses its missing root.

An unapplied saved preview whose normalized arguments contain a removed resume argument
(`--authorize-respend`, `--scope failed`, or `--scope all`) refuses before creating work and
directs the operator to preview again. Recovery of an already-applied preview reads its receipt and surviving run trace
before validating those old arguments; it needs no credentials, original inputs, or provider
client and never creates replacement work. Because it never looks the key up, its plan reports
`credential_checked: false` (every other plan reports `true`) with `credential_configured`
false and `credential_source` null, and the human card shows the credential as not checked.

Plans survive supported project reset/removal. If the plan file is missing, `run apply`
refuses even when a manifest trace survives. If a plan exists but its applied line was lost,
a surviving run trace can still establish consumption. There is no automatic plan pruning.
Sample replay can recover a uniquely matching existing comparison workbook through its
member manifest; multiple matches leave the path unavailable. Replay never writes a workbook.

`run.apply` JSONL envelopes keep the underlying operation's result shape: start/resume
return run results, one-shot nests the run under `data.run`, and sample returns `data.runs`
and optional comparison paths. `apply --dry-run` returns `executed=false`. Read state,
counts, uncertainty, and next action together. The saved forecast is what the user saw;
application shows the rechecked projection.

Bare `--yes` remains unbound execution for people and scripts. Repeating it can buy new
work and has no plan replay protection. Terminal approval of direct execution records
`interactive`. Internal planning, status, inspection, guided resolution, and application
preview remain local and write no recovery. Plan IDs do not authenticate human consent.
Attachment bytes remain live; preview binding covers their CSV path references.

Where attachments go differs by API format. `gemini` uploads each attached file to the
Gemini Files API before the request and refers to the upload; a synchronous run deletes its
uploads after the request on a best-effort basis (a failed deletion is logged as
`provider_file_cleanup_failed` and the file stays until the provider expires it), and batch
uploads expire after 48 hours. `openai-responses` and `openai-chat` send attachment bytes
inside the request. The provider's retention terms apply to everything it receives.

### Operating runs

`run status` exposes `summary.execution_mode` (`sync` or `batch`) and `summary.liveness`.
While a generation command holds a synchronous run's lock, status reports `run_state: running`
and `next_action: wait`. A row with a dispatch marker and no terminal report may appear as
`failed_request` with `possibly_billed: true`; treat it as in flight and read status again after
the execution ends.
The run lock records PID, acquisition time, process start identity, and holding command without
secrets. `running` is true while the lock itself is held: the OS releases it when its holder
exits, so stale metadata and an existing PID alone are insufficient. `identity_verified` adds
whether `ps` confirmed that the recorded PID is that GenMaster process; it is false where `ps`
is unavailable, as in sandboxes that deny process inspection, and liveness does not depend on it.

`run status PROJECT RUN --watch` redraws local status until Ctrl-C, including after completion.
It contacts no provider and writes no recovery. JSONL and `--no-input` refuse watch.
Headless callers run ordinary status on their own interval.

The first Ctrl-C, SIGTERM, or SIGHUP stops new synchronous requests and lets in-flight requests
finish. Queued jobs of a production run need a separately approved resume; an interrupted
sample is re-sampled (see [Sample runs](#sample-runs)). A second Ctrl-C
ends local execution promptly, including worker threads, with exit 1. Unfinished dispatch
markers project as `failed_request` with retained delivery uncertainty; this does not cancel
provider-owned work.
A process started with SIGHUP ignored, as `nohup` does, keeps ignoring it, so a closed
terminal does not drain it; SIGINT and SIGTERM still drain.

`run stop PROJECT RUN` needs neither process inspection nor permission to signal. When a
generation command holds the run lock, it writes a stop request (`.genmaster.stop` in the run)
naming that lock owner, and the execution drains exactly as on its first SIGTERM. The execution
removes the request to acknowledge it; `run stop` then waits for the lock to release and reports
`stopped: true`. A request names one owner, so one left behind never stops a later execution.
If no acknowledgement arrives within 5 seconds (a GenMaster older than 0.3.2 reads no requests),
it removes the request and errors without stopping anything. An idle run returns `stopped: false`.
Provider batch work continues processing and billing.

`run export PROJECT RUN --format xlsx|csv|jsonl` creates a run-local artifact, with XLSX as
default. Formats share selection, readiness, ownership, partial-permission, and display-name
rules. CSV encodes nested values as JSON text; JSONL emits native values and distinct display
keys. JSONL export is separate from CLI protocol envelopes. There is no source write-back.
Export refuses, before writing, a name that is both a selected source column and a generated
column, because one value would replace the other. Keep one side with `--source-column` or
`--generated-column`, or rename the schema property and create a new run. If no non-colliding selection exists,
rename the source CSV header, update the recipe field or template reference and create a new Run.

Full export requires every non-skipped required job to have an exportable selection; anything
less is a partial export and needs `--allow-partial` or interactive confirmation. XLSX exports
and sample comparison workbooks cap column widths at 60 character units and wrap body cells;
short columns keep their natural widths. This changes presentation only: cell values and
CSV/JSONL exports keep their representations.

`run resolve PROJECT [RUN]` works on one production run. It groups pending jobs, request
failures, validation failures, and alternate selections, and reloads saved state after each
resume, acceptance, or skip. Successful ordinary jobs stay in the counts. A provider-owned batch
shows its state and the owning `run resume` or `run batch-collect` command instead of offering
local job mutations, including when successful provider work failed local collection.

Progress includes `observed_at`, the UTC observation time, not a provider completion timestamp.

### API keys

A key belongs to one project; there is no shared key file above the project. Every recipe
names the environment variable that holds its key (`--api-key-env`, required at authoring);
GenMaster assumes no per-format default, so a key meant for one service is never sent to
another through an ambient variable. The conventional names — `GEMINI_API_KEY` for Gemini,
`OPENAI_API_KEY` for api.openai.com — appear only as suggestions in guided authoring.
A request reads the named variable from the project's `.env` first, then the
process environment; the first non-empty value is used. A key exported in the user's shell
therefore reaches every project, but only when the command runs with that environment.

`project configure PROJECT --section api-key` is the user's entry: a terminal prompt that saves
the key in the project's `.env` and never prints it. Every preview reports, per recipe, whether
a key was found (`credential_configured`: presence only, never the value) and where
(`credential_source`), so a project key that shadows a newer one in the environment shows at
consent time.

### Sample runs

`sample run` creates one sample run per recipe. `run status` and `run inspect` read a sample
run by its exact name; `run list` shows production runs only, and every other `run` command
refuses a sample run with an error that names this route. No `run` command changes a sample
run, so its `summary.next_action` is `wait` while it executes and null otherwise; `run_state`
still describes its jobs. Stop an executing sample with Ctrl-C in its terminal: `run stop`
acts on production runs only.

A sample with rows that did not complete is not resumed. `run inspect` names its next step, a
new preview: `sample run PROJECT --sample-set SET --recipe RECIPE --dry-run`. The new sample is
new runs, so it sends its rows again and needs its own approval. `sample compare` accepts
partial samples; a row that did not complete shows its job status in brackets, for example
`[FAILED_REQUEST]`.


## Agent skill

`genmaster skill` reads or installs the operator skill packaged with GenMaster: the protocol a
coding agent follows to run GenMaster on a user's behalf. It never contacts a provider and never
touches the workspace. The skill's `metadata.genmaster-version` equals the package version.

`genmaster skill --print` writes `SKILL.md` to standard output with each `references/…` link
rewritten to its absolute path inside the installed package. It prints the main file;
reference contents are read separately through those links, without installing the skill.
In JSON Lines it is one `result` whose `data` holds `text` (the
same rewritten text) and `package_path`. `--print` takes no other option; combining it with
`--agent`, `--force`, `--dry-run` or `--yes` is an `invalid_request` error.

The operator reads the relevant reference when entering or resuming each task step and
uses installed root/group/command help for discovery and exact syntax. The protocol is
provider- and adapter-neutral: current support comes from GenMaster's implemented contract
and the selected service's official documentation. Local admission or a preview does not
certify remote schema/model eligibility or endpoint enforcement.

Under the skill's operating protocol, the user chooses the provider/model, sees the proposed
files and design before recipe admission, and separately approves each saved spending
preview. Generation recommendations follow task needs; context and output budget overrides
require the user's request. These are agent operating rules, not additional CLI permission
flags or changes to authoring defaults.

The skill's conversation frame separates highlighted missing inputs from numbered, scoped
actions. A reply number counts only when it unambiguously selects the current option;
accepting wording does not supply missing inputs or approve sending. The saved-preview
approval requirements apply to numbered sending choices as to a written `Send` reply.

Without `--print` the command installs, with targets resolved from `HOME`:

| Invocation | Writes |
| --- | --- |
| `genmaster skill` | a copy at `~/.agents/skills/genmaster` and a symlink at `~/.claude/skills/genmaster` pointing to it |
| `genmaster skill --agent agents` | the copy at `~/.agents/skills/genmaster` only |
| `genmaster skill --agent claude` | a real copy at `~/.claude/skills/genmaster` only |

The `plan` record lists each target with `path`, `kind` (`copy` or `symlink`), `link_to` and
`state`, plus the plan's `source`, `version` and `force_required`. States compare the target
directly with the package: `create` (nothing there), `current` (identical files, or a symlink to
the right place) or `would_replace` (anything else). Then, in order:

1. `--dry-run` ends with a dry-run result; nothing is written.
2. If any target is `would_replace` and `--force` is absent, the command refuses before any
   write, exits 1, and names `--force` in `details.required_flag`; `details.would_replace`
   lists the targets.
3. If every target is `current`, the result reports each as `current` without asking.
4. Otherwise installation needs `--yes` or an interactive confirmation; a declined prompt ends
   with a cancelled result and writes nothing.

The result lists each target's `path` and `outcome` (`installed` or `current`). A copy is built
beside its target and then swapped into place, so an interrupted install does not leave a
partial skill where an agent would load it. A write failure is an error naming the target.

## Run evidence

New runs use this log layout. Directory-format runs from pre-release versions are refused
with a message naming the run. `attempt_path` names the shared
`events.jsonl` evidence file; job and
attempt IDs identify the records. GenMaster acts on an event only after its line is
synced, so a final line without its newline was never acknowledged. Reads
exclude that line, or a final line that does not parse as JSON, and report `evidence_warning` in status and inspection. The next command that
takes the run lock cuts it, keeps its bytes as `events.jsonl.torn-TIMESTAMP` beside the
log, and records a `tail_truncated` event. Damage anywhere else in the log, or in
`jobs.jsonl`, still refuses authoritative state, spending and export.
New-format preparation without a dispatch record, in a complete valid log, proves
that the call was not entered. Historical report-less attempts retain explicit
uncertainty; conversion does not manufacture a terminal report or provider history.


Historical inspection reports `parameter_contract_version`, `current_parameter_contract_version`,
`dispatch_contract_current`, and `dispatch_contract_reason`. A stale contract requires a fresh run for dispatch. Historical inspection, export, collection
and approval recovery have no compatibility guarantee; supported prompt modes are `default`
and `customized`.
Recorded attempt retry evidence stays unchanged. Legacy uncertainty without a submission ID is refused.

One-shot pre-publication failures that unwind through Python remove only the generated
project directory exclusively created by the invocation. Published runs and existing user
folders remain. Consumption evidence survives cleanup. Immediate forced termination, including
second Ctrl-C and SIGKILL, bypasses cleanup and can leave unfinished files. There is no sweep.

Runs freeze their configuration and assets. Parameter contract version 4 gates new dispatch;
a frozen run is never reinterpreted under newer parameter rules. The [workspace tree](../README.md#files-on-disk)
shows the artifact layout.

Prepared request evidence in `events.jsonl` records intent: the resolved recipe and
configured model, the execution mode (`sync` or `batch`), the rendered prompt text, its frozen job identity, the effective provider extras,
and the preparation-time attachment
hashes. Two fields carry the extras story: `extra_body` is the resolved operator extras — the
recipe's `generation.extra_body` merged with the row's options cell — while `parameters` records
the final composed parameters GenMaster handed to the SDK: the effective native parameters
(output budget, thinking level, schema and strict settings) in the format's own wire spelling,
where recognized native extras (a `reasoning` effort, a native budget spelling, cache keys,
Gemini `service_tier`) appear in their real parameter places with GenMaster's curated children
composed in. Residual unknown extras remain under `parameters.extra_body`; on Gemini normal
runs, a composed extras `generation_config` or response format also travels there so the SDK
preserves the complete fresh container. The values are read from
the same prepared object the adapter dispatched (for batch attempts, from the parameters the
submission record persisted); a file part's `resolution` records where `media_resolution`
actually applied. `parameter_contract_version` records which parameter contract prepared the
request. It is what GenMaster prepared, not proof that dispatch completed or that the provider
accepted or enforced a parameter. `response_received` records the unchanged raw response,
provider outcome, and a sanitized `provider_report`; `finished` records local validation,
any parsed output, and the structured extraction evidence defined under
[Schema delivery modes](#schema-delivery-modes). Provider outcome evidence (status or finish
reason, incomplete or refusal detail, and response id) and provider reports are recorded for
attempts written by the current version; extraction evidence exists when structured validation
ran. Attempts written by earlier versions lack the newer fields, and a missing field means
unavailable — not a problem to repair.

`provider_report` carries only facts from the standard response envelope: `served_model`;
canonical `usage.input_tokens`, `usage.output_tokens` and `usage.reasoning_tokens`; and, on the
Responses format, `applied_settings` for reported reasoning effort, text format type and strict
flag, output-token limit and temperature. It never copies instructions or schema bodies.
`response_received` is written before validation, so failed answers keep their report. A
missing counter means "not reported"; a reported zero stays zero. Reasoning tokens may already
be part of output tokens, so GenMaster never adds them together.

`run inspect --job` exposes each attempt's report and derives `provider_mismatches` at read
time: a different served model, a reported setting that differs from a value the request sent,
or reported output tokens above the sent limit, including Chat limits supplied through extras
as `max_tokens` or `max_completion_tokens`. Omitted request settings do not mismatch a
server-reported default, and a model alias or version suffix is flagged literally without being
called noncompliance. `run status` and run-level inspection expose `provider_report_summary`:
token totals across unique attempts, how many attempts supplied each counter, and the count of
rows with at least one mismatch. Failed and unselected attempts contribute their reports; token
totals are evidence, not cost estimates or proof that an attachment was used.

An attachment hash is computed while the request is prepared. Adapters read the file again when
they send it, so the hash shows what GenMaster prepared and makes two attempts over a file that
changed in between distinguishable; it does not guarantee the exact bytes the provider received.

A `dispatched` event is flushed and synced immediately before each provider call; on
macOS that sync uses `F_FULLFSYNC`, as does a batch's `submitting` record before its create
call, so the record survives power loss rather than only a process crash.
If full-device sync is available but fails, the command stops before the provider call;
it does not silently substitute ordinary `fsync`.
It records the dispatch boundary, not proof that the provider received bytes or
billed the request. Dispatch without terminal evidence projects `failed_request`, retains
`stage: dispatch`, and is marked `possibly_billed: true`.
A complete valid new-format log with allocation or preparation but no dispatch
proves the call was not entered, so recovery leaves the job pending for a new
attempt. Converted historical unmarked attempts retain explicit uncertainty.
Inspect/resolve expose `dispatch_marker_present`, `possibly_billed`, and `retry_safety` on
attempts. A dispatch marker records that the provider call began; it does not prove receipt.
Retry safety is `requires_approval` for a dispatch-stage uncertain outcome, `retryable` or
`not_retryable` when the report records that fact, and `unavailable` otherwise.
Batch collection attempts reference canonical `batch_request_prepared` evidence
and retain provider keys and collection mappings in events. Abandonment records
its timestamp and attestation without deleting paid-work evidence. Automatic
transport retries stay within one attempt and record each entry; an explicit
resume creates another immutable attempt.

Operational failures retain structured `operational_error` evidence alongside their human
messages. It records provider subtype, dispatch certainty, retry safety, known project/run/job
identity, and the explicit permission required to spend again. Inspection, failed-job progress,
batch observations, and JSONL errors expose that evidence. Human ownership and retry guidance
uses the same structure. Missing fields in older evidence remain unavailable; provider subtype
is never reconstructed from old message text. See [output protocol](#output-formats)
for field names and values. A received response does not establish successful generation or billing,
and a failed batch poll does not authorize another submission.

## Generation parameter contract

### Prompt authoring

`recipe create`, `recipe update` and `run one-shot` use `--prompt-mode {default|customized}`
and role-named file options:

| Mode | `--prompt-instructions FILE` | `--prompt-user FILE` |
|---|---|---|
| `default` | Required literal instructions | Optional literal suffix |
| `customized` | Optional instruction template | Required complete user template |

On update, omitted roles retain their saved assets. `--clear-prompt-user` removes the
optional default suffix and cannot accompany `--prompt-user`; customised user text is
required. `--clear-prompt-instructions` removes optional customised instructions and cannot
accompany `--prompt-instructions`; default instructions are required. Switching method
requires an explicit destination file arrangement; saved files are not reinterpreted. Internal saved one-shot arguments carry a nested `definition` of recipe content/settings,
including imported `extra_body` object values and `prompt_paths`, ordered as
instructions then optional suffix in default, or user template then optional instructions
in customised. Configuration and previews persist `default` or `customized`; authoring has no `simple`
alias or `--prompt-path` option. Admitted copies retain the filenames `system_prompt.txt`,
`user_suffix.txt` and `prompt.txt`.

`recipe configure` and setup use the shared role-aware form. Creation and method changes
ask for the required file, then the optional role. Existing files offer keep/replace;
optional assets also offer clear, while required assets do not. Same-mode section edits
preserve the unselected role. The guided review uses the same merged request as saving and
shows each file’s role and used fields before confirmation. Cancellation writes no recipe
or asset changes; setup may retain the project created before recipe collection.

### Prompt rendering

`default` instructions and the optional user suffix are literal text, trimmed at their ends.
Selected fields form `<FIELD>value</FIELD>` blocks (with line breaks around the value) in
selection order. The user message joins the blocks and suffix with blank lines. No selected
fields gives an empty payload; attachment-only requests use "Analyze the attached file."

`customized` renders a required complete user template and an optional instruction template
as separate request roles, with no generated payload or suffix. Both preserve leading and
trailing whitespace. Their grammar is
selected `{field_name}` placeholders and escaped literal braces `{{` / `}}`; for example,
`Return {{"code": 1}} for {title}`. Whitespace and row values are preserved literally.
Previews disclose the deduplicated union of used fields, instructions first and then user
text; authored selections remain saved separately. Escaped field-shaped text is not a sent
field. Repeated placeholders disclose a field once.
Positional fields, attribute/index access, conversions, format specifications (including
empty specifications) and malformed braces are refused before dispatch. Admission,
sent-field projection and rendering use the same grammar. All frozen recipe prompt contexts
are checked before synchronous recipe groups contact a provider; batch preparation uses
the same request renderer. Both admitted assets are copied into each run; later recipe edits
do not change either frozen role. Every supplied asset must be readable as UTF-8 before
admission. Duplicate validates both templates before copying.

Rendered instructions map to Gemini sync `system_instruction`, Gemini batch
`system_instruction.parts`, OpenAI Responses `instructions`, or compatible Chat Completions
`system` messages. User text maps to their respective input/contents/user surfaces. These
mappings do not establish identical endpoint interpretation of the roles.

Parameter contract 4 applies to both methods. Every older-contract run refuses additional
dispatch, including customised runs; create a run from the recipe, preview and approve it.

recipe.yaml is strict about the sections GenMaster owns: an unknown section or an unknown
generation key fails recipe loading, saving, and run planning instead of being silently
dropped — fix the name or move the knob under `generation.extra_body`.

GenMaster curates a small, deliberate set of request controls — and nothing else. A control
earns curation in exactly one of two ways: the function needs GenMaster's coordination to keep
its promise (rendered prompts, attachment path handling, structured output with its frozen
schema and local validation), or the control is common enough that every format must take an
explicit position on it (`max_output_tokens`, `thinking_level`, `media_resolution`,
`strict_schema`). Every other provider knob is pass-through: you set it under
`generation.extra_body` on normal runs of every format, GenMaster forwards it faithfully and guards
collisions with what it owns, but its semantics are your own research — GenMaster does not
track vendor documentation or certify that an endpoint honored an extension.

GenMaster supports three API formats: `gemini` (first-party Gemini), `openai-responses`
(the Responses wire protocol), and `openai-chat` (the Chat Completions wire protocol). Both
OpenAI formats work at OpenAI or any endpoint that documents the selected format; a protocol
name is not a vendor name. Both accept `base_url` under the same rule: an absolute HTTPS URL,
or plain HTTP on a literal loopback host. An omitted OpenAI endpoint resolves in the preview
and freezes as `https://api.openai.com/v1`; the authored recipe keeps the omission. Gemini
keeps its own default endpoint. Dispatch uses the frozen URL and ignores the SDKs' environment
overrides (`OPENAI_BASE_URL`, `GOOGLE_GEMINI_BASE_URL`, `GOOGLE_GENAI_USE_VERTEXAI`,
`GOOGLE_GENAI_USE_ENTERPRISE`). Each format declares every curated control handled or refused
when the recipe is saved, before any spend. Here, "handled" means "written to this field"; it
does not mean the provider uses or enforces it:

| Setting | gemini | openai-responses | openai-chat |
| --- | --- | --- | --- |
| `max_output_tokens` | sent natively | sent natively | mapped to `max_tokens` |
| `thinking_level` | sent natively | mapped to `reasoning.effort` | mapped to `reasoning_effort` |
| `media_resolution` | image, video and PDF parts only | refused | refused |
| `strict_schema` | refused | sent as a strict request | sent as a strict request |

On `openai-chat`, the curated budget is written to `max_tokens`. If a Chat endpoint rejects
`max_tokens` and documents `max_completion_tokens` instead, leave
`generation.max_output_tokens` unset and put `max_completion_tokens` under
`generation.extra_body`. Do not set both budget spellings.

The retired values `openai` and `openai-compatible` are refused at authoring with a remedy:
set `generation.api_format` to `openai-responses` or `openai-chat`, respectively. An unapplied
saved preview carrying one fails before creating work with a "preview again" remedy. Applied
previews and surviving approval traces still recover their recorded results without creating
work. An older-contract frozen run refuses dispatch; there is no broader historical-read
guarantee.

Recipe creation and one-shot authoring default to `gemini` / `gemini-3.8-flash`.
Other API formats require `--model MODEL`. An actual format change on `recipe update`
requires `--model` too; same-format updates preserve the saved model when omitted.
Guided authoring collects an explicit model choice when the format changes. These are
local authoring rules, not remote model validation, and do not alter frozen runs or
applied-plan recovery. Explicit model strings are preserved.

Changing a saved recipe's format also requires an explicit decision for each existing
`base_url` or `api_key_env` override. Supply `--base-url URL` or `--api-key-env ENV_VAR`
with the saved value to affirm it, or with a replacement value to change it.
`--clear-base-url` returns the endpoint to the format's default; the key variable cannot
be cleared, because a recipe always names one.
Omission is refused before recipe assets or YAML are written. An absent override
needs no extra flag; same-format edits still preserve omitted settings. Guided
editing asks keep/change/clear for a saved endpoint and keep/change for the key
variable when the format changes.
Custom endpoints remain allowed on Gemini and both OpenAI formats.

For example, switching to Gemini's default endpoint while reaffirming the key variable:

```bash
genmaster recipe update demo summary --api-format gemini --model MODEL \
  --clear-base-url --api-key-env GEMINI_API_KEY
```

Naming the variable does not configure a credential or authorize a provider request.

A refused setting fails with a remedy naming the correction; nothing is silently dropped.
`thinking_level` and `media_resolution` are open strings, not closed lists: omit one to use
the model default (nothing is sent), and the literal value `"none"` is sent as `"none"`, not
treated as omission. Guided authoring offers the levels the chosen format documents plus a
custom entry. Gemini has no strict toggle (it applies the schema without one) and no
extras route for one either; both refusals say so. `strict_schema` only means anything with
structured output on in `schema-in-request`. On both OpenAI formats, strict-subset and structural findings become
preview warnings rather than local refusals. The current OpenAI source lists `allOf`, `not`,
`dependentRequired`, `dependentSchemas`, `if`, `then` and `else` as unsupported; it scopes the
`patternProperties` warning to fine-tuned models. Root `anyOf`, missing required properties and
missing `additionalProperties: false` also warn at their schema paths. A keyword not named as
unsupported is not thereby claimed to be supported. General JSON Schema validity and the
export object-root rule remain hard errors, and local runtime validation runs either way. The
chosen endpoint and model decide actual support and enforcement.

`seed`, `cache_enabled`, and `cache_ttl_seconds` are not curated settings: they are
pass-through provider extras, so they belong under `generation.extra_body` on normal-run
formats (Gemini's seed field is `generation_config.seed`; Gemini batch refuses extras).
The native cache keys `prompt_cache_key`/`prompt_cache_options` pass through as extras on
both OpenAI formats. The installed Responses SDK has no native `seed` parameter; GenMaster
forwards `seed` as a residual extra and the endpoint decides what it means. A recipe.yaml
that carries one of the demoted curated names fails saving and new-run planning with a
remedy pointing at `generation.extra_body`.

Guided recipe creation and editing asks the API format first and offers only the curated
settings the chosen format handles — media resolution (including `ultra_high`) appears only
for Gemini. Omitting one is labeled
"Use model default" and sends nothing.

Thinking levels are per-model on Gemini 3: the endpoint rejects an unsupported level with a
400, and the provider's error is the authority. The same is true everywhere else — the
setting is an open string because vendors add levels over time (the OpenAI formats suggest
the documented reasoning efforts `none`, `minimal`, `low`, `medium`, `high`, `xhigh`,
`max`). As of 2026-09, these Gemini models accept only the listed levels:

| Model | Accepted thinking levels |
| --- | --- |
| `gemini-3.7-flash`, `gemini-3.8-flash` | `low`, `medium`, `high` |
| `gemini-3-pro-preview` | `low`, `high` |
| `gemini-3.1-pro-preview` | `low`, `medium`, `high` |
| `gemini-3.1-flash-lite-image` | `minimal`, `high` |

These dated entries do not establish support on any other model. Check the current Gemini
documentation for every model before setting `thinking_level` on a recipe.

`generation.extra_body` in recipe.yaml passes provider-specific arguments on normal runs
of all three formats. Gemini batch refuses recipe extras and the per-row options column.
`recipe create`, `recipe update` and `run one-shot` accept repeatable
`--extra-body JSON` and `--extra-body-file PATH`. The flag chooses inline JSON or a JSON file;
each input must decode to an object. Unreadable files, malformed JSON and other JSON types
refuse before authoring writes or preview creation. Inputs combine at the top level, with no
source priority or deep merge. Duplicate top-level keys across inputs refuse, including equal
values; put related nested settings together in one object. Disjoint inputs have the same effect
in either order. For example:

```bash
--extra-body '{"max_completion_tokens": 2000, "temperature": 0.2}'
# Equivalent:
--extra-body '{"max_completion_tokens": 2000}' --extra-body '{"temperature": 0.2}'
# Or import {"temperature": 0.2} from a file:
--extra-body-file provider-settings.json --extra-body '{"max_completion_tokens": 2000}'
```

On update, omission preserves saved extras. Supplied inputs replace the entire saved object;
a sole `{}` clears it. File inputs are imported object values in recipes, saved preview arguments
and frozen runs. Applying or replaying a preview never reads the authoring extras file. Existing
ownership/lifecycle admission applies to the combined object, and shortcuts require explicit
clearing when their corresponding native fields are supplied. Per-row options retain their
existing top-level replacement rule. Gemini normal runs apply the same rule; Gemini batch
refuses extras before client, upload or submission work.

The CLI validates these input shapes and format ownership; provider-specific contents remain
opaque, the same stance as attachment file types. Only top-level keys and recognized native containers are
inspected; a nested object of a vendor's own stays opaque, so a vendor's own
`{"vendor_option": {"stream": true}}` stays the endpoint's business. Every format refuses the
SDK request-option names `extra_headers`, `extra_query`, `extra_body` and `timeout`, including
after row-option merging: GenMaster has no header, query or timeout route.
Extras are frozen into the run configuration and resolved once per job; the attempt evidence
records both the resolved operator extras (`extra_body`) and the final composed parameters
(`parameters`) — see the [request evidence](#run-evidence).

Recognized native keys are composed, not forwarded blindly. An operator's partial container keeps
its siblings while GenMaster's curated children join it — `text: {verbosity: low}` survives beside
the structured-output `text.format`, and a `reasoning` object gains the recipe's effort. The
one-owner rule compares field names, not intent: GenMaster checks the named paths below and does
not infer that an unknown extra is really a budget or effort control. The same keys name the
collision rules:

- `model`, `input`/`messages`, `instructions`/`system_instruction`, and fixed `store`
  policy where the adapter sends one are always owned by GenMaster; extras cannot replace them.
- An extras effort (`reasoning.effort` on `openai-responses`, `reasoning_effort` on
  `openai-chat`, `generation_config.thinking_level` on `gemini`) is allowed only when the
  recipe sets no `thinking_level`; when both are present the recipe fails, even if the values
  are equal.
- The output budget follows the same one-owner rule: on `openai-responses`, extras
  `max_output_tokens` needs an unset curated budget; on `openai-chat`, extras may carry
  `max_tokens` or `max_completion_tokens` — exactly one spelling, and only when
  `max_output_tokens` is unset; on `gemini`, extras `generation_config.max_output_tokens`
  needs an unset curated budget.
- On Gemini normal runs, an extras `generation_config` object keeps its siblings while curated
  budget/thinking children compose into a fresh container. GenMaster sends the complete
  container through the SDK body-merge route so unknown children such as `temperature` are not
  dropped and the SDK cannot replace GenMaster's native container.
- With structured output in `schema-in-request`, `text.format` (Responses) and
  `response_format` (Chat and Gemini) belong to the frozen schema. With structured output off
  or in `schema-in-prompt`, extras may select the documented schema-free JSON-object mode:
  Chat `response_format: {type: json_object}`, Responses `text: {format: {type: json_object}}`,
  or Gemini `response_format` as one `{'type': 'text', 'mime_type': 'application/json'}`
  entry (or that entry in a one-item list). A schema through extras is refused in every mode —
  the recipe's schema setting is the only schema route, so local validation and the frozen
  run agree. Gemini's legacy `response_mime_type` route is refused.
- `seed` passes through on both OpenAI formats as a residual extra (the endpoint is the
  authority on its semantics); the installed Responses SDK has no native `seed` parameter.
  Gemini's native seed field is `generation_config.seed`.
- The native cache keys `prompt_cache_key`/`prompt_cache_options` are pass-through extras now.
  `prewarm: true` is refused (it requests no answer), and `comparison_response_id` is refused
  (it references another response — external state).
- `conversation`, `previous_response_id`, and `prompt` are refused on `openai-responses`: they
  reference external conversation or prompt state, and every GenMaster row is an independent
  request. Gemini likewise refuses `agent`, `agent_config`, `previous_interaction_id`,
  `environment`, `cached_content`, and `webhook_config`.
- Known object containers (`reasoning`, `text`, `prompt_cache_options`, `generation_config`,
  and the OpenAI `response_format`) must be JSON objects — a scalar or `null` is a shape error
  naming the key, never a silent replace. Gemini `response_format` follows the single-entry or
  one-item-list rule above. Unknown nested vendor objects stay opaque.

Response-mode settings outside the one-synchronous-text-result contract stay rejected:
`stream` (only absent or `false`), `stream_options`, `tools`/`tool_choice`/`parallel_tool_calls`
(plus `functions` and `function_call` on `openai-chat`), `background` (only absent or
`false` where the format accepts it), `n` on `openai-chat` (only absent or the integer `1`),
`modalities` and `audio` on `openai-chat`, Gemini `tools` and `generation_config.tool_choice`,
Gemini non-text `response_modalities` (only `['text']` is accepted), and Gemini non-text
generation configs (`image_config`, `speech_config`, `video_config`). There is no streaming,
asynchronous, multi-choice, tool-calling, or non-text response consumer.

Every error names each offending key and the next step. A run frozen under an older contract
refuses dispatch at the contract gate before any provider
call — correct the recipe and create a new run (see [Files on disk](../README.md#files-on-disk)). Every other extra is
forwarded without model-specific validation — the
endpoint decides what its own extensions mean.

Structured-output schemas require an explicit `"type": "object"` root independently of
strict mode. The response must also be an object. Export columns come from named root
properties; nested arrays and scalars remain supported. Invalid roots refuse recipe
authoring, one-shot/start/sample previews and frozen-Run resume dispatch. This is output
validation, not a reinterpretation of historical parameters. Historical reads and collection
of existing paid work remain available; a non-object collected answer retains its raw text
as `failed_validation`, without an exportable selection.

### Schema delivery modes

`schema.schema_mode` (also accepted under the `schema_config` alias) has two values:
`schema-in-request` (default) and `schema-in-prompt`. Recipe create/update and `run one-shot`
accept `--schema-mode`; update omission preserves the saved value. Guided create/edit offer
these same values, and duplicate preserves the saved mode. The mode is frozen with the recipe.

`schema-in-request` sends the schema in the format's schema field. It is inert with structured
output off. `schema-in-prompt` requires structured output and refuses `generation.strict_schema`.
Every format, including Gemini batch, omits its schema field in prompt mode. After rendering
any instruction template, GenMaster appends two newline characters followed by this block:

```text
Respond with only a JSON object that matches this JSON Schema:
<the frozen schema as compact JSON>
```

The JSON uses compact comma/colon separators, preserves Unicode, and has no trailing newline.
If there are no instructions, the block becomes the instructions with no leading separator.
Schema braces are literal; no row interpolation runs on the block. Default instructions retain
their existing whitespace normalization; customized instructions retain their rendered bytes.
The user role is unchanged. `prompt_roles.schema_block` names the schema file when appended
(and is null otherwise); human previews show the same fact. `schema_mode` accompanies recipe
preview facts, while `request_fields` reflects the absence of a provider schema field.
Production, sample, one-shot, resume and applied replay use the same disclosure. Frozen resume
and replay use the copied configuration and assets.

Both modes retain the frozen schema for local validation and schema-derived export columns.
Structured validation parses the raw answer directly. Only after a JSON syntax failure, it tries
the contents of exactly one complete fenced code block. If there is no unique block or its contents
have a JSON syntax failure, it tries the text from the first `{` to the last `}`. A fence is a
line-anchored run of at least three matching backticks or tildes, with an optional info string and
a matching closing line. A candidate that parses but is not an object, or that fails schema
validation, is not followed by another candidate. GenMaster does not repair JSON, balance braces
or search for arbitrary candidates, and the raw answer remains unchanged.

`finished.data.extraction` records `step` as `direct`, `fenced`, `outer-object`, or `null` when no
candidate parsed, plus `attempts`: each attempted step and its extraction error, or `null` after a
successful parse. Validation failure details remain in the terminal report. `run inspect --job`
exposes the same object on every attempt; human output summarises the selected and attempted steps.
Provider outcome checks run first, so incomplete, refused or unsupported outcomes never reach
extraction. Unstructured output keeps its existing behaviour and has no extraction evidence.

On Chat, prompt mode permits `response_format: {type: json_object}` through extras; on Responses it
permits `text: {format: {type: json_object}}`; on Gemini it permits one schema-free
`{'type': 'text', 'mime_type': 'application/json'}` response-format entry. The same admission
applies after per-row top-level merge. Structured request mode refuses these format overrides.
Unstructured JSON-object extras stay valid, without local schema validation or schema-derived
columns. Schema-through-extras is refused in every mode. Gemini batch still refuses extras
and its per-row options column.

### Per-row recipes

A project can name one source column whose cells choose each row's recipe, so different rows of
one production run get different prompts, schemas or models. A blank cell uses the run's
recipe. The project needs a default recipe while the column is set:

```bash
genmaster project update papers --default-recipe summary --recipe-field recipe
genmaster run start papers --recipe summary --dry-run
# After approving the preview, use its printed ID:
genmaster run apply --id ID --yes
```

```csv
title,abstract,recipe
"Attention","We propose...",
"A survey","We review...",review_summary
```

The preview lists how many rows each recipe gets and marks a cell that names no existing
recipe as missing. Fix the cell or create the recipe before approving. If a synchronous run
proceeds, a row with a missing recipe records `failed_request` without sending. `run resolve`
and `run inspect --job` show the row's recorded failure and recipe name. A column the CSV
lacks, or a set column without a default recipe, fails planning before any spend. Runs freeze each
row's recipe name with its row. Sample runs ignore the column, so a comparison keeps identical
rows across recipes. Provider batch execution needs one recipe and refuses a run whose rows
resolve to more than one. `project configure PROJECT --section defaults` sets the column
interactively.

### Per-row extras

A recipe can also name one CSV column whose cells each hold a JSON object of extras for that row.
Name it when you create or edit the recipe. Replace `MODEL` with your endpoint's model name:

```bash
genmaster recipe create papers summary \
  --prompt-mode default \
  --prompt-instructions prompts/system.txt \
  --field title \
  --no-structured-output \
  --api-format openai-chat \
  --model MODEL \
  --provider-options-field request_options
genmaster recipe update papers summary --provider-options-field request_options
genmaster recipe update papers summary --clear-provider-options-field
genmaster run one-shot --data papers.csv --recipe-name summary \
  --prompt-mode default --prompt-instructions prompts/system.txt \
  --field title --no-structured-output --api-format openai-chat --model MODEL \
  --api-key-env OPENAI_API_KEY \
  --provider-options-field request_options --dry-run
# After approving the preview, use its printed ID:
genmaster run apply --id ID --yes
```

`recipe configure` asks for it under Prompt and input, with a `None` entry that leaves the feature
off; cancelling that flow changes nothing. The saved value is shown by `recipe show`, by the recipe
review before a guided save, and in production, sample, and one-shot plans. Setting and clearing
the column in one `recipe update` is refused rather than guessed, and an update that does not name
the field keeps whatever value the file already holds — including one written by hand.

The flag and this hand-edited YAML are the same setting:

```yaml
input:
  selected_fields: [title, abstract]
  provider_options_field: request_options
generation:
  api_format: openai-chat
  model: example-model
  extra_body:
    temperature: 0.2
    vendor_option:
      mode: balanced
      detail: normal
```

The CSV cell holds JSON, so quote it:

```csv
title,abstract,request_options
"Attention","We propose...","{""temperature"":0.7,""vendor_option"":{""mode"":""fast""}}"
```

Each job merges its own cell over the recipe's `generation.extra_body`:

- Top-level keys only. A row key replaces the recipe's key, so `vendor_option` above becomes
  `{"mode": "fast"}` — the nested `detail` does not survive. There is no recursive merge and no
  deletion marker; a JSON `null` stays a literal value.
- A blank or whitespace-only cell means "no override on this row".
- A nonblank cell must be a JSON object. Invalid JSON, an array, string, number, boolean or
  `null`, and non-finite numbers fail just that row (`failed_request`, not retryable) and leave
  every other row alone. A non-finite number means `NaN`, `Infinity`, or any literal that
  overflows to infinity, such as `1e999` — a value that underflows to `0.0` stays finite and is
  forwarded. The error names the column and the reason, never the cell's contents.
- The merged extras are checked against the same rules as `generation.extra_body`, so a row
  cannot slip in a rejected key through the merge.
- The options column is not automatically prompt content. Select it as an ordinary field if you
  also want its text in the prompt.

Normal runs of `gemini`, `openai-responses` and `openai-chat` support the column through each
format's SDK body-merge route. Gemini batch execution refuses it before client, upload or
submission work, even when every cell is blank — a configuration error, not a row error. A
recipe that names a column the CSV lacks fails at save, when a plan is built (`--dry-run`
included), and before a new run spends.

Runs freeze the field with the rest of the recipe. Resume reads that frozen configuration and the
run's frozen rows in `jobs.jsonl`, so editing the project CSV or the recipe afterwards cannot
change a run that already exists: a malformed frozen cell fails the same way again — including
under `--scope unfinished` — and correcting it means creating a new run. Sample runs apply each
selected recipe's own column to their locked rows and still ignore the project recipe selector. When the
column is configured, the `prepared` event names it alongside the merged `extra_body` it
produced; the raw cell stays in `source_row_data`.

## Job status and dispatch ownership

A synchronous job's `status` is one of `pending`, `completed`, `failed_request`,
`failed_validation`, or `skipped`. Uncertain delivery remains attempt evidence, not a separate
job status. Gemini batch ownership is represented separately by `batch_state` and
`provider_owned`.

Every provider entry first appends and syncs a `dispatched` event in `events.jsonl`.
Automatic retries retain the attempt and append another dispatch ordinal. The outcomes are:

- A completed response, a validation failure, or an affirmative provider rejection (4xx) —
  ordinary states, recorded with their evidence.
- A connect-stage failure — DNS resolution failure, TCP connect refusal, a connect or pool
  timeout — is automatically retried, because transport semantics affirmatively
  establish that no request bytes were sent. Resend-safety is read from the transport-layer
  cause chain (httpx/httpx2 `ConnectError` vs `ReadTimeout`), never from a generic SDK wrapper
  name (`APIConnectionError` and `APITimeoutError` also wrap mid-flight failures), and any
  post-connect evidence anywhere in the chain vetoes it. When the budget is exhausted the job
  is an ordinary retryable `failed_request`.
- HTTP 429, with or without a usable `Retry-After`, and HTTP 503 with a usable header are
  automatically retried within the same attempt. They prove receipt, not an unsent request or
  zero billing. The exhausted job is a retryable `failed_request`. `retry_count` defaults to
  three additional calls (four total); connect failures and eligible replies share the budget.
  Backoff is 1, 2, 4 seconds, doubling to a 30-second cap. A usable numeric or HTTP-date
  `Retry-After` is an uncapped minimum wait: use the greater of that delay and backoff.
  An unusable 429 header uses backoff; an unusable 503 header permits no automatic retry.
  A 429 gates fresh and retry calls across all workers while in-flight calls finish, including
  after the affected row exhausts its retry budget. Waits report their reason and are
  interruptible by manual stop. Exhaustion schedules no retry or per-row wait; the shared
  429 cooldown still gates later calls.
  Each retried dispatch includes `retry` evidence: cause, status, delay and operational facts
  from the preceding failed try. Ordinals remain consecutive inside one immutable attempt.
- A Gemini attachment upload that fails before the generation request is sent is a
  `failed_request` with `provider_subtype: upload` and `dispatch_certainty: not_sent`. Upload
  bytes may have reached the Files API, so the upload is never retried automatically. A later
  generation request is an ordinary failed-row resume covered by its saved preview.
  A definite upload rejection (4xx) is not retryable.
- Anything else after the dispatch event — a read timeout, an ineligible 5xx reply, a 408/409/425 reply, a connection dropped
  mid-flight, an unrecognized exception, or a crash with durable dispatch evidence — is
  `failed_request`. A status reply proves the provider received the request; whether the
  billed work ran is the provider's secret. The report retains `stage: dispatch` and marks
  `possibly_billed: true` when delivery is uncertain.
- A complete valid new log with no dispatch event proves the provider call was not entered.
  Its incomplete attempt becomes cancelled and the job stays pending; resume allocates a new
  attempt. An older converted job state containing `dispatch_unknown` projects as
  `failed_request`; raw event history remains available for inspection. An incomplete final
  line was never acknowledged, so excluding it cannot hide a dispatch that happened; damage
  elsewhere refuses authoritative reads and writes.

Synchronous execution stops starting rows after ten consecutive finished failures of any kind,
including row-data and unknown-recipe errors. The counter spans recipe groups in completion
order; a completed row resets it. The drain stays latched after triggering, in-flight rows
finish, and unstarted rows stay `pending`. Cancellation is not a failed row. A resume starts
with a fresh counter. Start, resume, one-shot's nested run and each sample run result include
`execution_stop`: null when no failure limit fired, or an object with `kill_switch_fired: true`,
`consecutive_failures: 10` and `latest_error`. Human results carry the same facts and recovery
steps. The `execution_finished` event preserves this result; storage format and saved-plan
format remain 1. Current JSONL output uses `genmaster/v3`. Partial export requires explicit
consent.

Every failed attempt carries `possibly_billed`, derived from all its tries. It is `true` when
an answer was returned or delivery is uncertain: read timeouts, dropped connections,
408/409/425, every 5xx generation reply, unreadable responses, and dispatch without a terminal report.
It is `false` when generation was affirmatively unsent or an ordinary 4xx reply declined it,
including 429 but excluding 408/409/425. A false tag for an HTTP decline is a billing
convention, not proof the request was free; only affirmative unsent-generation evidence
supports a no-generation-charge claim. An earlier uncertain try keeps the attempt possibly
billed after a later unsent or declined try.

`run resume --scope unfinished` selects pending and every `failed_request` or
`failed_validation` job, including historical failures marked non-retryable. `--scope pending`
selects pending jobs only. `--job` narrows the selection; repeated IDs are de-duplicated before
`--limit`. Resume selection does not retry automatically: approval of the saved preview is
consent to send its selected failed rows. The preview reports `possibly_billed_count` as
distinct selected rows, derived from full attempt history, and `failure_reason_counts` for each
selected failed row's last failure. Failure reasons are `rejected`, `rate_limited`, `timed_out`,
`invalid_answer`, or `other`; pending rows are excluded. `--rerun-resolved` remains the separate
choice for completed, accepted, and skipped jobs. Batch abandonment remains separate and uses
its own attestation.

A failed-validation attempt is selectable only when it has an export payload: parsed JSON for
structured recipes, raw text for unstructured recipes. An override reason does not replace that
payload. For structured incomplete/refused responses, resume, skip, or correct the recipe and
create a new run. Unstructured text can still be accepted with a reason.

A response the provider did not finish is never reported as a completed answer. An incomplete,
truncated, or refused answer that still carries text is kept as `failed_validation` evidence: it
is not selected or exported. An outcome without usable text, or an unsupported result mode such
as a tool call, is a `failed_request` selected by `unfinished`. None of these outcomes is
retried automatically as a transient provider error.

Older runs may already have accepted a structured failed-validation attempt without a payload.
There is no migration. Resolve it with `run skip PROJECT RUN JOB --reason TEXT`, or preview
`run resume PROJECT RUN --job JOB --rerun-resolved`.

Gemini batch outcomes use candidate finish/blocking metadata. A valid JSON fragment does
not override `MAX_TOKENS` or refusal evidence. Missing/unknown finish evidence or unsupported
parts do not establish completion. An unfinished historical collection Attempt whose received
outcome was unavailable refuses a different newly extracted outcome; its recorded text and
null outcome remain immutable, and `collection_failed` retains paid-work ownership.

## Resume selection and creation identity

| Current job | Ordinary resume selection | Additional decision |
| --- | --- | --- |
| Pending | `unfinished`, `pending` | Approve execution after preview. |
| Validation or request failure | `unfinished` | Review its attempt evidence and the preview's possible-charge count and failure reasons; approval covers the selected rows. |
| Completed, accepted, or skipped | No ordinary scope | Intentional replay needs `--rerun-resolved`; review `replay_counts` before approval. |

Selection and replay flags do not grant execution permission. Preview the selected work,
obtain approval, and apply its saved ID. For example:

```bash
genmaster run resume papers RUN --scope unfinished --dry-run
# After approval, replace ID with this resume preview's plan_id:
genmaster run apply --id ID --yes
```


`unfinished` selects pending work and every failed row, including failures whose historical
`retryable` field is false. `pending` selects pending rows only. `--job` narrows the selection;
repeated IDs count once, and `--limit` applies after de-duplication. Selecting a row does not
start it automatically; when approved, its new attempt uses the current retry rules.
`--rerun-resolved` adds completed, accepted, or skipped targets, and the plan reports their
`replay_counts`. Execution checks current evidence under the run mutation lock.

When selection is empty, plan and result carry `empty_target_reason` explaining why the scope
matched no jobs or why resolved targets require `--rerun-resolved`. Under the run mutation lock,
execution rechecks the approved targets and returns a current reason if all became ineligible,
before credential preflight or logging setup. Headlessly, the command returns without an
execution prompt and still requires `--yes` to apply the approved preview.

Plan-applied creations store `plan_id` as their internal creation key. Publication and reuse
share the mutation lock; a previously matched run cannot be replaced if it disappears.
Recovery needs no provider setup. Labels remain mutable display metadata, never creation keys.
Read actual identities from terminal results; a new preview reserves no run name.

## Batch advancement and waiting

Resume plans/results add `batch_action` (`submit` or `abandon`, otherwise
null). Plans also carry `expected_batch_state` and `abandonment_attestation`.
`processed_job_ids` names synchronous jobs newly processed by this invocation; `executed` describes submission or newly processed synchronous jobs. Read `batch_action` and `run_state` to
understand a successful batch advancement rather than treating it as an empty generation result.

`run resume` on preparing/prepared uses batch submission and requires execution permission.
Collection_failed remains provider-owned: ordinary resume refuses and names `run batch-collect`.
These batch operations reject job selection, non-default scope, limits, and replay flags.
`run start --batch` likewise refuses `--limit` before saving a preview: one provider batch
carries every row of the run. Bound a trial with a synchronous `--limit` run instead.

Each new submission records a random submission ID with `submitting`, before its single
create call. Its display name is `genmaster:RUN:SUBMISSION_ID`; SDK create retries are disabled.
A lost reply is reconciled by exact display-name listing. A unique match auto-adopts only for
a submission with this recorded identity. Zero matches prove nothing; multiple matches stay
uncertain. A legacy batch without a submission ID in `submitting` or `submission_unknown`
is refused, without binding any provider candidate. The message names its run and state and
says a pre-release GenMaster submitted it. Existing
zero-match abandonment remains available after the user's console check and approved attestation.
Known provider batches still collect, including under historical parameter contracts.

`--abandon-batch` is a separate re-spend operation and requires explicit
`--yes` at execution, even interactively. It is valid for zero-match submission_unknown and for
collection_failed. Its plan/help require different operator attestations:

- Zero-match submission: confirm in the provider console that no live batch with this run's
  display name exists, then authorize another execution. Listing alone is insufficient.
- Collection failure: provider work succeeded; abandon its results and pay to execute again.

Abandonment persists `abandoned`, the attestation, and its timestamp, while retaining original
batch evidence. Only the planned unresolved batch targets enter synchronous execution. The
abandonment transition and its synchronous selection/dispatch run under one uninterrupted
mutation lock, so batch-specific consent cannot cover a competing dispatch event created in an
unlocked handoff. The abandoned state is persisted before dispatch.

Export uses the same batch-ownership predicate as sync mutation and resolution, including
collection_failed. `--allow-partial` never overrides provider ownership. Inspect/resolve add
`provider_owned`, owning `next_steps`, and attempt `dispatch_marker_present`, `possibly_billed`,
and `retry_safety`. Attempt retry safety describes resend policy (`requires_approval`,
`retryable`, `not_retryable`, or `unavailable`). Marker absence is not proof of non-delivery;
`possibly_billed` summarizes the attempt's evidence.

`run batch-collect PROJECT RUN --wait --timeout-minutes N` bounds polling with a finite positive duration. Without
the option waits remain unbounded. Polling starts inside the budget; sleep/backoff is clipped,
while an in-flight SDK call keeps its transport timeout. `wait_result.outcome: timeout` means
the wait budget expired. `unresolved` means an owning operator transition is needed. Both preserve
last-known state and existing ownership, and neither resubmits. Human mode prints each poll;
JSONL emits progress and one terminal result. Lock contention produces one clean terminal error.

In collection results, `reconciliation.reconciled=true` means at least one reconciliation pass
completed successfully during this command. The wait result's `reconciled` field carries the
same fact, including after timeout or later provider errors. This is not proof of a provider
network read or completed generation: prepared states can reconcile locally. If every pass
fails, or setup fails before any pass, the boolean is false. Local status always reports false.

An abandoned batch cannot advance through collection. A collection wait returns `unresolved`
immediately; use `run status` to inspect the local job results.

`run batch-collect PROJECT RUN` refreshes and collects existing paid work without spending.
It handles uncertain submissions and collection_failed, reusing preserved results before
fetching again. It never uploads, creates a batch, or sends generation requests. A synchronous
run is refused with exit 1 and a `run status` remedy. Batch start still returns after submission.
Status no longer accepts `--wait` or `--timeout-minutes`.

GenMaster uploads the batch input JSONL and attachment bytes to the Developer API Files
API, then submits references to those uploads. Uploaded files expire after 48 hours
([Google Files API](https://ai.google.dev/gemini-api/docs/files)). An interrupted prepared
submission or delayed provider processing can depend on those files. Inspect provider state
and the recorded error if an input is unavailable; expiry never authorizes automatic
resubmission or proves the earlier work was unpaid.


Advance batches with the owning operation:

| Persisted state | Owning operation |
| --- | --- |
| `submission_failed` | Inspect the definite preparation/create failure, then preview ordinary resume and approve its saved plan. Repeating submission does not resubmit it. |
| `preparing` or `prepared` | Preview resume and apply after approval to continue preparation/submission. It never switches to synchronous execution. |
| `submission_unknown` | Use collection for exact-identity reconciliation. Zero matches prove nothing; multiple matches remain uncertain. Legacy identity refuses. |
| `collection_failed` | Use collection to recover paid results. Abandonment requires the separate paid-results attestation. |

If all rows fail local request preparation before a batch manifest exists, the command errors
with no batch state. Individual `failed_request` evidence remains; use run list and inspection.
Adoption and abandonment are distinct choices. Abandonment rechecks zero-match evidence
under the mutation lock; newly visible matches refuse. Local stubs and SDK pagination do not
prove immediate visibility on the real Gemini service; that live fact remains unverified.

## Output formats

Global options are:

```text
--workspace PATH
--output human|jsonl
--no-input
```

Human output is the default. JSON Lines output implies `--no-input`, but it does not grant
`--yes`, `--force`, or `--allow-partial`.

Each JSON Lines record has one envelope:

```json
{"protocol":"genmaster/v3","command":"run.start","event":"plan","data":{}}
```

Allowed events are `plan`, `progress`, `result`, and `error`. A parsed command ends with exactly
one `result` or `error` record. Values retain their JSON types. A spend command emits a plan, zero
or more progress records, then one terminal record. A dry run emits a plan and a result with
`executed` set to `false`.

An `error` record's `data` carries `code` and `message`, plus optional `details` and
`next_steps`. When the message matches a known provider failure (for example an unsupported
thinking level or a retired model), `data` also carries `error_context` with `category`, `why`,
and `next_steps`. Fields are only added within one protocol version. A new version may remove or rename
fields and lists those changes. `genmaster/v2` removes plan `confirmation_token`, caller-key
`request_id` and `request_scope`, resume `adopt_batch`, and the legacy `adopt` batch action.
The creation identity is `plan_id`; resume/sample `confirmation_reused` becomes `request_reused`.
Approval traces rename `token` to `plan_id` and `invocation` to `arguments`, removing the
second command copy from those arguments. Routes become `plan`, `yes`, or `interactive`.
Only sample traces retain `run_roots`, because they need complete member backup evidence.
`execution_line` remains, but names `run apply --id ID` instead of a token-based invocation.
The plan path becomes `plans/ID.jsonl`. Missing historical full fingerprints may be null
in converted consumed traces. `export_path` remains absent from creation results because
those commands never wrote that artifact; `run export` reports its actual output path.

Current JSONL uses `genmaster/v3`. Uncertain synchronous failures project as `failed_request`
in job status and `job_counts`; attempt evidence retains `stage: dispatch` and
`possibly_billed`. Resume plans carry `possibly_billed_count` and `failure_reason_counts`.
Storage event format and saved-plan format remain 1.

Operational failures add an optional `operational_error` object to terminal errors, failed-job
progress, job/attempt inspection, and batch evidence/results. Existing `code`, `message`,
`details`, `failure_detail`, and `last_error` fields retain their roles. Batch ownership,
contract-version, and collection failures are typed; their human explanations use this object
rather than message substring classification. Provider-specific configuration hints may still
use message text.

| Field | Meaning |
| --- | --- |
| `kind` | provider_failure, batch_ownership, contract_version, or collection_failure |
| `provider_subtype` | transient, retryable_response, ambiguous, upload, permanent, response, configuration, unexpected; null when unavailable |
| `dispatch_certainty` | not_sent, unknown, response_received, or unavailable |
| `retry_safety` | resend_safe, bounded_retry, requires_approval, requires_authorization, not_retryable, or unavailable |
| `project`, `run`, `job`, `attempt`, `job_ids` | Known identity; unavailable single identities are null |
| `required_permission` | --abandon-batch --yes when batch abandonment is required; otherwise null |
| `operation`, `batch_state` | The operation/state the error describes, when known |
| `provider_error_type`, `provider_status_code`, `provider_retry_after` | SDK cause type, status and parsed reply delay when available; never credential values |

`response_received` proves a provider response exists, not that generation completed or was billed.
`resend_safe` requires affirmative no-generation-request evidence. `bounded_retry` identifies
the eligible HTTP reply policy and grants no no-charge guarantee; its receipt is
`response_received`. `requires_approval` signals uncertain synchronous delivery; the approved
resume preview supplies that approval. A failed batch status/read or local preparation does not
prove generation resend safety and reports it as unavailable. Batch-submission uncertainty
retains its separate abandonment permission even for a transient connector error.
A successful batch listing supersedes the earlier operational error; multiple matches carry
no abandonment permission; legacy uncertain submissions are refused. Collection failure retains the separate
paid-results abandonment attestation. A local collection exception has null provider subtype,
SDK cause type, and provider status; typed provider exceptions retain that evidence. These fields
report evidence and required decisions; they grant no permission and change no job selection.
The nested operational retry safety describes dispatch evidence; existing attempt `retry_safety`
and report `retryable` describe recorded terminal eligibility.
Older artifacts without the object expose it as null. Their existing marker/status/retryability
facts stay readable; GenMaster does not invent a provider subtype or SDK history from error prose.

```bash
genmaster --output jsonl project list
genmaster --output jsonl run start papers --recipe summary --dry-run
# After approving the preview, substitute its printed ID:
genmaster --output jsonl run apply --id ID --yes
```

Help, completion, version output, and Typer usage errors are outside this protocol.

## Exit status

- `0`: the requested bounded operation completed, including a failed or uncertain batch
  submission, partial export, cancellation before mutation, or a dry run. This is not proof
  that a provider accepted work or that generation completed.
- `1`: a parsed command failed.
- `2`: Typer rejected the command syntax or arguments.

A completed bounded wait can return exit 0 with `wait_result.outcome: timeout`; it does not
mean the batch finished or ownership was released.

Identify the terminal variant first. A CLI-level dry-run result contains only
`data.executed=false`; the preceding `plan` record is the forecast. An execution-cancelled
record contains `data.executed=false` and `data.cancelled=true`. Neither supplies run state
or a completeness tuple. Missing headless execution permission returns an error instead.

For full run-result records, including executed work, keyed reuse, empty resume, and batch
advancement, read the fields below together. A full run result may also have `executed=false`;
do not classify the record from that flag alone:

| Result | Fields to inspect |
| --- | --- |
| `run start` | `data.run_state`, `data.job_counts`, `data.batch_uncertain`, `data.next_action` |
| `run one-shot` | The same fields under `data.run` |
| `run status` | `data.summary.run_state`, `data.summary.job_counts`, `data.summary.next_action`, and local `data.reconciliation.manifest`; `reconciled` is false and `wait_result` is null |
| `run batch-collect` | The same summary and manifest paths, plus `data.reconciliation` and `data.wait_result` when waiting |
| `run resume` | `data.run_state`, `data.job_counts`, `data.next_action`, `data.executed`, `data.batch_action`, and `data.empty_target_reason` |

A batch preparation/upload failure after runnable requests were recorded, or a definite
batch-create rejection, is `submission_failed`: no batch was accepted,
`batch_uncertain` is false, and `batch.submitted_job_count` is zero. Pending rows remain pending;
individual request-preparation failures keep their own job status. `next_action=resolve` names
the existing resolution workflow. It does not authorize spending. Headlessly, inspect the run,
preview `run resume PROJECT RUN --dry-run`, and apply its saved ID only after approval with `--yes`.
Do not repeat creation to continue this run.

If all rows fail local request preparation before a batch manifest exists, the command errors
with no batch state. Each row's `failed_request` evidence remains in the run. Find that run with
`run list` and inspect the failures; there is no `submission_failed` result tuple for that error.

Raw batch states remain visible, including after synchronous recovery of a failed submission.
A result may therefore retain `run_state=submission_failed` while its completed job counts and
`next_action=export` show that the jobs are ready. Never infer completion from exit 0,
`batch_uncertain=false`, a processed-job list, or the raw batch state alone.
