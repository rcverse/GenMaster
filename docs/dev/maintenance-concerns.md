# Maintenance concerns memo

Date: 2026-10-11, Hong Kong

Status: maintenance reference. Initial inventory from the working tree atop
`3ec549e`, including its uncommitted correctness follow-up. Values below describe
that source snapshot with the dated approved updates below, not a fresh certification
of provider compatibility.
Read the owning code before changing a value or asserting it is current.

This memo owns the ongoing review concerns. The associated 2026-10-11 maintainability and
usability review's fixes landed; its memo is retired (`fb83c16:docs/specs/2026-10-11-maintainability-and-usability-memo.md` in the private archive).
Operational conversion instructions live in `docs/maintenance.md`; this inventory is not a converter
runbook or spending authorization.

## Recommendation

Keep stable product contracts explicit. Keep volatile provider facts in their
owning modules, with evidence and focused verification when they change. Centralize
shared defaults consumed by actual authoring paths. The inventory is not a reason
to make every constant configurable, add automatic vendor discovery, or build a
monitoring system.

Review SDK and transport assumptions when those dependencies change. Review
protocol/schema mappings when provider APIs change. Review the relevant defaults
and persisted-contract entries before a release. A quarterly check of default
model availability and dated provider-policy prose is a reasonable recommendation;
no scheduled automation is created by this memo.

Review only affected entries during ordinary maintenance. A full audit is useful
for a release or a demonstrated compatibility problem, not every small code edit.

## Volatile provider assumptions

| Concern | Owning source and initial value | Why revisit it | Review trigger and useful evidence |
| --- | --- | --- | --- |
| Default provider/model | `project/models.py`: `DEFAULT_API_FORMAT` / `DEFAULT_MODEL` own `gemini` / `gemini-3.8-flash`; `resolve_authoring_model` handles authoring omission and format changes | Model identifiers and availability can change. Other formats and recipe format changes require an explicit model choice. | Default-model decision or quarterly availability check. Check official model documentation and all actual authoring paths. Preserve explicit saved model values. |
| SDK retry suppression | Gemini `HttpRetryOptions(attempts=0)` plus mutation of `_api_client._http_options.retry_options.attempts`; OpenAI connectors use `max_retries=0` | Hidden retries can repeat paid requests. Gemini relies on private SDK structure. | Every SDK upgrade. SDK contract tests and local transport tests must show the retry configuration and actual request count. A supported equivalent may replace the private workaround only on evidence. |
| Endpoint pinning | OpenAI `default_base_url` declarations and connector defaults in `providers/{openai,openai_compatible}.py`; `providers/gemini.py` passes `vertexai=False`; planned/frozen copies resolve omitted OpenAI endpoints | An SDK that reads its endpoint from the environment (`OPENAI_BASE_URL`, `GOOGLE_GEMINI_BASE_URL`, `GOOGLE_GENAI_USE_VERTEXAI`, `GOOGLE_GENAI_USE_ENTERPRISE`) would send data and the key somewhere the run does not record. | Every SDK upgrade. Search the SDK client constructors for environment reads that select an endpoint or backend; environment-override and frozen-endpoint tests in `tests/providers/` and `tests/cli/` must still pass. |
| Gemini error classification | `providers/gemini.py::_classify_gemini_error` uses transport/status evidence; unused SDK error namespace imports and arguments are removed | SDK exception shapes can change the available evidence. | SDK upgrade. Retain classification tests using actual public and private SDK exceptions; runtime classification does not depend on their namespace hierarchy. |
| Response, outcome and report mappings | `providers/gemini.py`, `openai.py`, `openai_compatible.py`: recognized statuses, response parts, refusals, finish reasons, batch states and `provider_report`; `runs/{execute,batch,inspect}.py` retain and compare it | New SDK fields or service outcomes can change completion classification or the served-model, usage and applied-setting evidence. | API/SDK change or unfamiliar recorded response. Use official docs and local fixtures for completed, partial, refused, active and unknown outcomes, plus missing and zero report counters. Unknown evidence must not become invented completion or resend permission. |
| Transport certainty | `providers/errors.py`: connect-stage failures can prove the generation request was not sent; 408/409/425 and uncertain post-dispatch failures remain possibly billed; 429 and 503-with-usable-`Retry-After` have explicit retry eligibility | Retry permission and possible billing are separate: ordinary 4xx declines, including 429, use the decline convention; every 5xx generation reply remains possibly billed. | SDK/transport upgrades. Verify representative exception chains and status replies; post-connect evidence must still veto unsent certainty. |
| Native parameter ownership | Format contracts and compose/refuse lists in `providers/{gemini,openai,openai_compatible}.py` | SDK keyword additions can turn a previously unknown extra into an owned native parameter. | SDK/API update or a new curated control. Run SDK-contract and extra-body ownership cases; compare official signatures. Keep opaque endpoint extras distinct from GenMaster guarantees. |
| Suggested control values | Gemini thinking/media suggestions; OpenAI reasoning suggestions including `none` through `max` | Suggestions can become stale even though the accepted settings are open strings. | Provider docs change. Revise guidance without turning suggestions into an allowlist. |
| Strict output grammar | `schema.py`: sourced OpenAI strict-warning keyword set and object/required/additionalProperties findings; Draft 2020-12 local validation and the export object-root rule remain hard checks | Provider grammar and local validator behavior can change. Warning absence is not evidence of provider support. | Structured-output API or validator update. Check official docs and schema regressions on both OpenAI formats; keep strict findings as preview warnings and general validity/root failures as refusals. |
| Gemini Files input ceiling | `providers/gemini.py`: `2 * 1024**3` bytes | The local ceiling embodies a provider limit. | Files API policy change or a demonstrated limit error. Verify published units and boundary behavior. |
| Uploaded-file retention | 48-hour explanation in `runs/batch.py` and current documentation | Expiry affects interrupted preparation and delayed provider work. | Files API policy change. Update the operational explanation; expiry never proves the old batch was unpaid. |
| Model-policy prose | `cli/present.py` Gemini 2.5 access/grandfathering explanation; dated thinking-level table in `docs/cli-reference.md` | Provider-policy claims can outlive their evidence. The reference limits its dated table to named models and directs all models to current documentation. The thinking-level rejection remedy is format-neutral and makes no per-model claim. | Quarterly/provider-policy review. Keep verified, dated, model-specific statements or use an evidence-limited remedy. Substring matches alone cannot prove an access-policy cause. |
| Dependency compatibility | `pyproject.toml`: Python >=3.12, Google Gen AI `2.25.0`, OpenAI >=3.19.2, Typer `0.27.2`. `uv.lock` captures the checkout environment. | A tested lockfile and a package install under broad version constraints are different compatibility claims. | Dependency update or release. Run affected SDK/CLI tests against the chosen versions. Change constraints on evidence rather than assuming the newest SDK is safe or pinning everything indiscriminately. |

Source paths in this table are relative to `src/genmaster/` unless a repository
path is stated. Follow existing official-documentation links from the owning code
and CLI reference. Record the source/version used when an external claim is
rechecked; a local stub cannot establish live visibility, billing, or retention.

## Operational defaults

These defaults need operational evidence to change. Their being constant is not
itself a problem.

| Concern | Initial setting and owner | When to reconsider |
| --- | --- | --- |
| Generation defaults | `project/models.py`: concurrency 5, retry count 3, no token/thinking/media override, structured output and strict schema off | Quota experience or an explicit product-default decision. Keep concurrency per recipe and automatic retries limited to provably unsent requests or 429/503-with-usable-header replies; receipt does not prove zero billing. |
| Transport timeouts | Gemini 120,000 ms; OpenAI and compatible 120 seconds | Observed slow requests or SDK timeout semantics change. Preserve explicit uncertain-dispatch handling. |
| File processing waits | Gemini poll 1 second, readiness budget 120 seconds | Processing latency or rate-limit experience. Distinguish an upload wait from a generation resend. |
| Batch collection waits | `app/runs.py`: poll 30 seconds, transient backoff cap 300 seconds; unbounded waiting when no budget is supplied | Provider latency or polling limits. Test budget clipping and retained ownership after timeout. |
| Automatic retry delay | `runs/execute.py`: base 1 second, exponential backoff capped at 30 seconds; uncapped Retry-After minimum; shared 429 cooldown | Connect-stage failure experience. Delay tuning never widens retry eligibility. |
| Lock waits | `runs/locking.py`: 10 seconds and 0.05-second polling; `app/plans.py` repeats those numbers | Contention or a lock-policy change. Share the policy where useful while preserving plan inode locking and bounded errors. |
| Status watch and stop polling | `cli/watch.py`: 1-second reload, 2 refreshes/second; stop release check 0.1 seconds | Observed local read cost or responsiveness. Status remains local and stopping remains scoped to the identified execution owner. |
| Guided defaults | Default prompt, generation customization off, setup recipe name `default`, folder recursion off, optional key storage | Fresh-user evidence or workflow decisions. Keep choices explicit and credentials entered by the user. |
| Sampling | `project/sample_sets.py`: percentage floors the row count with a minimum of one; seeded random selection stored in source order | Sampling semantics change. Stored selections remain authoritative; do not reselect historical sample sets. |
| Export presentation | XLSX default, `response_text` for unstructured output; `runs/export.py::_size_and_wrap_columns` shares a 60-character-unit width cap and body wrapping with comparison | Long-text usability. Preserve short-column widths, values, and CSV/JSONL encodings when changing presentation. |

## Stable and persisted contracts

Review these when changing product behavior or preparing a release. Preserve actual
persisted data and public contracts. They do not need routine provider-policy audits.

| Concern | Current owner/contract | Maintenance obligation |
| --- | --- | --- |
| Supported protocols | `types.py`, format registry: `gemini`, `openai-responses`, `openai-chat`; Gemini-only provider batch | A new format is an explicit product change. Keep protocol-based adapters and avoid a vendor table. |
| Prompt/input rules | Two prompt modes; one CSV representation; absolute attachment references; object-root structured output for named export columns | Explain these rules in product docs. Revisit only when supported inputs or output contracts change. |
| Credential resolution | `providers/keys.py`: the recipe's explicit `api_key_env` (required at authoring; no format default — guided flows only suggest the conventional name); project .env, then process environment. Authoring format changes require a choice for existing endpoint/key-variable overrides in `project/service.py` | Keep precedence documented and same-format edits unchanged. Verify names/presence without reading or printing real secrets. |
| Paths and discovery | `project/paths.py`, workspace resolution: upward discovery, default `genmaster`, fixed project paths; `runs/storage.py` owns run layout | Correct documentation with layout changes. `--workspace` names the workspace itself. Avoid spreading path literals into workflow callers. |
| Version markers | Parameter contract 4; storage format 1; saved-plan format 1; JSONL `genmaster/v3` | Markers have different purposes. A change requires an explicit compatibility decision, docs, and appropriate reading/dispatch/replay tests. No routine bump solely because a refactor occurred. |
| Saved-plan routes and result shapes | `app/plans.py`: start, one-shot, resume, sample; underlying result shapes retained | Keep actual route declarations aligned. Verify all four routes and read state/counts/next action together. Replay must not generate replacement work. |
| Historical conversion | Retained storage tooling uses baseline `d811865`; legacy uncertainty guidance references `8038f5a` | Recovery work must establish which artifact shapes the tooling handles. Historical prompt names, readers and migrations are outside the prompt effort’s acceptance; source history is required to exercise the retained archive-based tests. |
| Resolution reads | `app/resolution.py`, `runs/inspect.py`: one projection per read operation; summaries omit full attempt detail | Keep read scopes within an operation and reload after mutations. Verify categories, actions, evidence, ordering, and export readiness at different run sizes. No cache may span a mutation. |
| Event vocabulary and recovery | `runs/models.py`, `state.py`, `storage.py`: immutable attempts, tail repair, recognized historical events, dispatch barriers | Keep event order and folded/live state equivalent. An event not currently written may still be supported historical data. New cut events keep the backup path and byte count; preserve cut bytes and supported historical metadata. |
| Batch collection materialization | `runs/batch.py`: direct binding/completion events, set membership, final request ordering | Preserve binding before allocation, immutable received evidence, terminal evidence before collected state, ownership until completion, and interrupted re-entry. Whole-manifest work may remain for bounded real transitions. |
| Ownership and permissions | Shared batch ownership; failed-row resume through approved previews; resolved replay; batch abandonment attestation; approval before execution | Keep predicates authoritative and presentation derived from them. Simplification does not authorize provider spending or change permission scope. |
| Documentation ownership | README product truth; CLI reference exact contracts; agent protocol operating consent; maintenance runbook conversion; this memo review inventory | Link detailed topics instead of replicating prose. Keep proposed plans visibly distinct from implemented behavior. |

## Recording a review

For an affected entry, record the change that triggered review, the source/version
checked, whether behavior changed, and the focused verification result. If upstream
verification was not performed, say so. Update the owning code and canonical
documentation together when their contract changes.

Keep the record proportional to the decision. A short dated entry is enough; no
numeric score, full-system checklist, or recurring re-verification loop is needed.

### 2026-10-11 initial entry

The inventory was checked against local source and existing project decisions.
No provider calls, real credential access, test execution, or current upstream
compatibility verification occurred in this memo-writing turn. Model availability,
retention, grandfathering claims, and live batch-list visibility remain unverified.
The execution memo (retired: `fb83c16:docs/specs/2026-10-11-maintainability-and-usability-memo.md` in the private archive) proposed bounded fixes and separately staged performance
work; it did not mark them implemented.

### 2026-10-11 authoring default resolution

Step 1 centralizes the existing Gemini format/model pair and requires a model choice
for other formats and actual recipe format changes. Same-format edits retain the saved
model. Atomic, guided, and one-shot authoring use the shared owner through the app layer.
Frozen runs and applied-plan recovery retain their existing settings and behavior.
The default model identifier did not change. This is a local authoring correction;
upstream model availability was not rechecked and no provider calls were made.
Local verification passed 742 affected app/CLI/project/snapshot tests, Ruff, Pyright,
and the existing headless and PTY smokes. The tests cover authoring rejection before
writes, explicit model preservation, same-format edits, frozen settings, and saved-plan
recovery. Command help and local documentation links also passed.

### 2026-10-11 bounded cleanup and workbook presentation

Step 3 removes the unused Gemini error namespace plumbing and its forwarding wrapper.
Classification still uses the same transport/status evidence; the private SDK retry-control
workaround remains. Actual public/private SDK exception tests and local transport/wire tests
retain classification and retry-suppression coverage. Namespace inheritance assertions were
removed because the adapter does not use them. SDK dependencies were not upgraded and
upstream provider assumptions were not re-certified.

New `tail_truncated` events omit the unused digest. The durable byte backup, repair order,
warnings, and historical digest-bearing events remain covered. XLSX export and comparison
share bounded sizing and body wrapping without changing values or CSV/JSONL representations.
Local verification passed 272 focused tests, 72 Gemini wire tests, the headless CLI smoke,
Ruff, and Pyright. Tests used temporary workspaces, dummy credentials, and local stubs;
no provider funds or real workspaces were used.


### 2026-10-11 resolution reads and batch collection

Steps 4 and 5 remove repeated projection and ledger work without changing user
permissions, provider requests, event vocabulary, or historical readers. Resolution
uses the existing read scope only within each operation; individual-job history and
post-mutation reloads remain intact. Collection records known binding/completion
facts directly, preserves durable ordering and immutable response checks, and uses
sets instead of repeated list scans. Request order is restored once; invalid
identities remain available as failure evidence.

Local verification passed 87 resolution/inspection/consumer tests and 158 batch,
recovery, historical-collection, and ownership tests. Deterministic measurements at
2/12 jobs showed resolution reconstruction counts of 1/1 and batch manifest dumps
of 8/8 with zero full copies or repeated prefix sorts. These are operation counts,
not elapsed-time or live-provider claims. The
implementation closure (retired: `fb83c16:docs/specs/2026-10-11-maintainability-and-usability-memo.md` in the private archive, section "Implementation
closure, 2026-10-11")
records the consolidated scope, retained routing, deferred decomposition, and
integrated verification.


### 2026-10-11 integrated closure

The six-step follow-up is complete atop `9153342`. The user subsequently authorized
committing and pushing it for independent review.
The full suite passed 1,694 cases with one live-gated skip and the existing SDK
warning; two process-owner tests were blocked by sandbox denial of `/bin/ps`.
Both passed in a targeted outside-sandbox recheck. Ruff, Pyright, whitespace,
headless/PTY smokes, command-help, documentation regressions, and local links passed.
The retired implementation closure records the exact scope and environment limitation.
F10 explicit routing is retained; F11 decomposition remains deferred. Skill delivery,
live canary work, and current provider-policy certification were not part of this work.


### 2026-10-11 external-review authoring follow-up

The external review identified a pre-existing endpoint/key-variable inheritance
gap when changing recipe API format. The approved fix requires explicit keep,
replace, or clear choices for existing overrides before saving, including guided
editing. Custom Gemini endpoints and frozen runs retain their existing contracts;
credential lookup precedence and SDK dependencies did not change. Local client
construction is verified with dummy credentials and a stubbed client, not live
provider requests. The
adjudication (retired: `fb83c16:docs/reviews/2026-10-11-maintainability-usability-adjudication.md` in the private archive)
records the finding, bounded change, and verification.

Verification for this follow-up passed 1,709 tests with one live-gated skip and the
existing SDK warning, Ruff, Pyright, headless/PTY smokes, both recipe command helps,
11 documentation/walkthrough regressions, and 28 local links/anchors. The full suite
used the outside-sandbox route for process inspection with no exclusions. Upstream
provider assumptions were not re-certified.

### 2026-10-15 prompt rendering contract

S1 uses parameter contract 3 for restricted customised interpolation and labelled field
payloads. Admission, sent-field projection and rendering share the parser in `prompts.py`;
`runs/requests.py` owns the rendered request and `runs/execute.py` validates frozen contexts
before any synchronous recipe group contacts its provider. Literal instruction/suffix text,
field order, customised whitespace and the attachment-only fallback remain part of the
contract. Storage/plan/JSONL markers and SDK mappings are unchanged. The owner excluded
historical compatibility from this effort's acceptance requirements; old-contract dispatch
refuses through the existing gate. The prompt effort's plan owns verification evidence.
No SDK upgrade or external provider assumption changed; upstream and live-provider checks
were not performed.


### 2026-10-15 — prompt authoring names (S2)

`PromptMode` admits `default/customized`. Recipe create/update and one-shot use
`--prompt-instructions` and `--prompt-user`; same-mode updates retain omitted roles and
`--clear-prompt-user` removes a default suffix. Guided method changes collect an explicit
file arrangement. Saved one-shot arguments retain canonical `prompt_paths` and current
applied-preview recovery. Package 0.3.5 and parameter contract 3 belong to this unreleased
prompt effort; S2 changes names without changing S1 request text. Historical prompt aliases,
readers and conversions are excluded by the owner's Scope decision. The retained storage
conversion tests use synthetic customised recipes, a spelling shared with the archive;
they do not establish compatibility for historical `simple` artifacts. No upstream SDK or
provider assumption changed.


### 2026-10-15 — customised instruction template (S3)

Customised authoring admits a required user template and optional instruction template.
`prompts.py` owns their shared grammar and deduplicated sent-field union. Recipe create,
update and duplicate validate before saving/copying; planning reads admitted assets and
frozen dispatch revalidates both templates. Each template preserves its whitespace.
The existing asset keys and filenames freeze both roles; one-shot arguments retain user
then optional instructions in `prompt_paths`. Independent instruction replacement/clearing
preserves the user asset. Package 0.3.5 and contract 3 remain the unreleased effort’s markers.
The prompt plan owns runtime and fake-provider evidence; no upstream API/SDK assumption
changed. Role-specific previews and the fuller guided form remain S4, operating guidance
and its comparison remain S5, and independent local Review remains S6.


### 2026-10-15 — prompt role previews and guided authoring (S4)

`prompts.py::analyze_prompt_roles` owns filenames, per-role fields and their union under
the rendering grammar. Production/sample, one-shot and frozen-resume plans expose
`prompt_roles`; applied-ID recovery reads frozen assets. Human previews and guided review
label each role. Guided creation/method changes select required and optional files;
existing role edits keep/replace/clear optional assets and preserve unselected roles.
`app/recipes.py::preview_recipe_update` supplies the same merged request to review and save.
Package 0.3.5 and contract 3 remain the unreleased effort’s markers. Additive presentation
requires no JSONL/storage/plan marker bump. The prompt plan owns local verification;
provider mappings, real credentials and upstream SDK assumptions are unchanged. The S5
operating-guidance comparison and S6 independent Review remain separate gates.

### 2026-10-15 — operating judgement and reading path (S5 draft)

The packaged skill owns the shared protocol and command-discovery route; intake owns
task-driven design, schema eligibility checks and decision ownership; stages owns pilot
diagnosis and revision. Operator prose is provider- and adapter-neutral. Exact mappings
remain with the CLI reference and provider code owners; when necessary, the operator can
read the installed mapping before selecting official API/SDK documentation. The frame
separates missing inputs and numbered decisions. Pricing design is deferred in
`docs/dev/specs/pricing-design-deferred.md`. Package 0.3.5 and contract 3 remain the unreleased
effort's markers. This slice changes operating guidance and its tests, not runtime dispatch
or provider defaults. The prompt plan owns the checks, comparison evidence and its held
revision; no upstream eligibility claim is frozen into the skill.


### 2026-10-16 — S0a retry and drain contract

The approved provider-surface plan sets a shared budget of three additional calls for connect
failures, 429 and 503 with usable `Retry-After`. Header minimum waits are uncapped and
interruptible; 429 gates calls across workers. A reply records receipt, never unsent certainty.
Ten consecutive finished failures latch the synchronous drain across recipe groups, keeping
unstarted rows pending. Parameter contract 4 refuses contract-3 dispatch; existing submitted
batch ownership/retrieval stays intact. Package and skill version are 0.3.6. SDKs and dependency
constraints are unchanged. Local dummy-key tests cover request counts, wait timing, stop and
contract gates; the plan records the gate results. Provider billing and live retry behavior
remain unverified; eligibility is the owner's approved D9 policy, not an upstream billing claim.

### 2026-10-16 — S0b failed-state, billing, and resume contract

Synchronous delivery failures project as `failed_request`; `stage: dispatch` remains attempt
evidence. `possibly_billed` is derived from the full attempt history: uncertain delivery or a
returned answer is possibly billed, while affirmative unsent evidence and ordinary 4xx declines
including 429 use the false convention. A false decline tag does not establish that the provider
did not bill. `unfinished` selects pending and all failed rows, including older failures marked
non-retryable; its saved preview reports distinct selected rows that may already have cost money
and counts by each failed row's latest reason. Approval of that preview covers the selected
resend. `pending` remains pending-only; resolved replay and batch abandonment remain separate.
Current JSONL is `genmaster/v3`; storage event and saved-plan formats remain 1. The approved
provider-surface plan defines the local acceptance checks; live provider billing was not
measured.

### 2026-10-16 — S5a Responses endpoints and public format names

The public values are now `openai-responses` and `openai-chat`. Responses accepts custom
endpoints under the existing HTTPS-or-literal-loopback rule. Both OpenAI formats resolve an
omitted endpoint to `https://api.openai.com/v1` in planned/frozen copies without saving an
authored override; dispatch ignores environment endpoint overrides. Responses `seed` is now a
residual extra even though the installed SDK declares no native Responses parameter: this is
an approved pass-through decision, not a claim about provider support. The existing Responses
strict-subset refusal remains in force until S5b. Applied-preview and approval-trace recovery
reads retired names only through its explicit read-only alias; authoring and dispatch do not
alias them. Package and skill version are 0.3.10; parameter contract 4, JSONL v3, storage 1
and saved-plan 1 are unchanged. SDK and dependency constraints are unchanged. Local SDK
introspection and loopback evidence cover the new surface; no upstream or live-provider
compatibility check was performed.

### 2026-10-16 — S5b OpenAI strict-schema warnings

The official [OpenAI Structured Outputs guide](https://developers.openai.com/api/docs/guides/structured-outputs)
was refreshed on 2026-10-16. Its explicitly unsupported keywords are `allOf`, `not`,
`dependentRequired`, `dependentSchemas`, `if`, `then` and `else`; `patternProperties` has a
fine-tuned-model limitation. `oneOf`, `minProperties`, `maxProperties`, `uniqueItems`, `contains`
and `unevaluatedProperties` are no longer labelled unsupported by GenMaster, which is not a claim
that they are supported. Root `anyOf`, required-property and `additionalProperties: false`
findings use the same sourced-warning treatment on both OpenAI formats. Keyword-aware traversal
does not inspect property names or literal `const`/`enum` data. General JSON Schema validity and
the export object-root rule remain hard errors; the endpoint and model decide actual support.
Package and skill version are 0.3.11; parameter contract 4, JSONL v3, storage 1 and saved-plan 1
are unchanged. Local schema, CLI-route/replay and real-SDK loopback checks passed, including the
full suite's 2132 passes with one live-gated skip, Ruff and Pyright. No live/paid provider call,
real credential access or dependency change occurred.

### 2026-10-16 — S4a schema delivery

Schema mode is explicit schema configuration carried through authoring, pure admission,
request preparation and frozen previews. Prompt mode appends compact frozen JSON after prompt
rendering, omits provider schema fields on sync and Gemini batch, and retains local validation
and export semantics. Strict schema requires request mode; JSON-object extras remain admitted
for unstructured OpenAI recipes and structured prompt-mode recipes. Gemini extras remain S6.
Parameter contract 4 and the storage/plan/JSONL markers are unchanged. Installed-SDK captures
and dummy-key loopback checks establish local request shapes; no upstream support, enforcement
or live provider behavior is certified. Extraction remains S4b.

### 2026-10-17 — S4b deterministic JSON extraction

Structured validation parses the raw answer directly, then tries exactly one complete fenced code
block and the first-`{`/last-`}` candidate only after JSON syntax failure. A candidate that parses
stops fallback even when it is a non-object or fails schema validation. Raw responses and provider
outcome precedence are unchanged; incomplete, refused and unsupported outcomes do not reach
extraction. Additive `finished.data.extraction` evidence records the selected step and attempted
steps/errors, survives event folding and inspection, and uses the shared synchronous/Gemini-batch
finalizer on collection re-entry. Unstructured output has no extraction evidence. Package and skill
version are 0.3.14; parameter contract 4, JSONL v3, storage 1 and saved-plan 1 are unchanged. Local
validator, sync/batch, inspection and real-CLI loopback checks cover the behaviour; the plan owns
the full gate evidence. No live/paid provider call, real credential access or dependency change
occurred.

### 2026-10-18 — S6 Gemini extras and SDK body merge

Normal-run Gemini extras now use the same compose-or-refuse seam as both OpenAI formats. Gemini
batch refuses recipe extras and the per-row options column before client, upload or submission
work. Package and skill version are 0.3.15; parameter contract 4, JSONL v3, storage 1 and saved-plan
1 are unchanged.

Installed google-genai 2.25.0 is the compatibility pin. Contract tests cover
`CreateModelInteraction`, `CreateAgentInteraction`, `GenerationConfig` and `TextResponseFormat`,
as well as the runtime wrapper's `**body` boundary. They pin GenMaster's owned identity/content/store
fields; refused agent, previous-interaction, environment, cache and webhook lifecycle/state fields;
and the synchronous text-only limits on tools, streaming, background work and response modalities.
`TextResponseFormat.schema_` aliases `schema`; extras admit only its schema-free text JSON shape.

`GenerationConfig` permits extra keys but does not declare `temperature` in this SDK version. Local
in-memory transport shows that native serialisation drops that undeclared child, while a whole
`extra_body.generation_config` replacement can discard native children. S6 therefore composes a
fresh container and sends it through the SDK body-merge route, preserving extras and curated
children without mutating recipe or frozen objects. SDK contract, transport and dummy-key loopback
CLI checks establish local request bodies and guards, not upstream acceptance, enforcement, billing
or retention. No live/paid call, real credential access or dependency change occurred; the plan owns
the full gate evidence.

### 2026-10-19 — S3 final framing and evidence review

The final provider-surface pass aligns the README, CLI reference, authoring help and neutral
operator guidance on the fields GenMaster writes, the provider's authority over their meaning,
and pilot review of attachments, failures and provider reports. The dated thinking-level table is
limited to its named models; the response/outcome maintenance row now includes `provider_report`.
The mock walk uses current saved-preview routes, both OpenAI stubs and `events.jsonl` evidence.
Package and skill version are 0.3.17; parameter contract 4, JSONL v3, storage 1 and saved-plan 1
are unchanged. No SDK, dependency constraint or upstream provider assumption changed, and no live
call or real credential access occurred. The provider-surface plan records the local document,
help, full-gate and packaged-wheel loopback results.

### 2026-10-19 — R local review

The owner appointed the current agent as release reviewer; the
[release verification record](reviews/2026-10-19-provider-surface-live-gate.md) preserves the
results and two
resolved contract gaps: every 429 publishes the execution-wide cooldown even when that row's
retry budget is exhausted, and Chat report inspection compares both supported sent budget
spellings (`max_tokens` and `max_completion_tokens`). Exhaustion schedules no retry or per-row
wait; later calls still observe a shared throttle. Package and skill version are 0.3.18;
parameter contract 4, JSONL v3, storage 1 and saved-plan 1 are unchanged. No SDK, dependency
constraint or external provider assumption changed. The release record owns local
verification evidence. Gemini PDF, OpenAI Chat/Responses PDF and DeepSeek Responses PNG
passed both live schema modes; the owner explicitly approved the DeepSeek PNG substitution.
Initial expired-key rejections and the Poe semantic answer failure remain in the record.
Temporary key entries were removed. The final integrated gate passed; the owner approved R
and its two internal code-quality refactors on 2026-10-20. The completed provider-surface
working documents were retired after approval. Earlier entries' references to the plan are
historical; recover its slice evidence with
`5deb971:docs/specs/2026-10-15-provider-surface-plan.md` in the private archive.

### 2026-11-07 — Gemini package dependency

The package pins `google-genai==2.25.0`, the SDK version exercised by the locked
environment and all 219 focused provider checks. `2.34.0` passed the wire tests but
changed the SDK contract for native temperature serialization and interaction statuses.
`3.0.0` defaults to Gemini API `v1` and `httpx2`; its 80 Gemini wire tests passed with
`GOOGLE_GENAI_API_VERSION=v1beta`. A 3.x upgrade needs an explicit API version and
verification of transport errors, retry counts and request bodies. The checks used
local fixtures and synthetic data. See Google's [2.34.0 release notes](https://github.com/googleapis/python-genai/releases/tag/v2.34.0)
and [3.0.0 release notes](https://github.com/googleapis/python-genai/releases/tag/v3.0.0).
