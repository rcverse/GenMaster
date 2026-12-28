# Maintenance concerns

Status: current maintenance reference. Each entry names the source that owns its value; read
that code before changing a value or asserting it is current. The entries are not a fresh
certification of provider compatibility: where an assumption has not been checked upstream or
live, its row says so.

This file owns the ongoing review concerns; it grants no spending approval.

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
no scheduled automation exists for it.

Review only affected entries during ordinary maintenance. A full audit is useful
for a release or a demonstrated compatibility problem, not every small code edit.

## Volatile provider assumptions

| Concern | Owning source and initial value | Why revisit it | Review trigger and useful evidence |
| --- | --- | --- | --- |
| Default provider/model | `project/models.py`: `DEFAULT_API_FORMAT` / `DEFAULT_MODEL` own `gemini` / `gemini-3.8-flash`; `resolve_authoring_model` handles authoring omission and format changes | Model identifiers and availability can change; the default was listed as stable, and as the previous generation, on Google's model page on 2026-12-24. Other formats and recipe format changes require an explicit model choice. | Default-model decision or quarterly availability check. Check official model documentation and all actual authoring paths. Preserve explicit saved model values. |
| SDK retry suppression | Gemini `HttpRetryOptions(attempts=0)` plus mutation of `_api_client._http_options.retry_options.attempts`, with the client published only after the mutation because the Interactions bridge fixes its retry count on first access; OpenAI connectors use `max_retries=0` | Hidden retries can repeat paid requests. Gemini relies on private SDK structure. | Every SDK upgrade. SDK contract tests and local transport tests must show the retry configuration and actual request count. A supported equivalent may replace the private workaround only on evidence. |
| Endpoint pinning | OpenAI `default_base_url` declarations and connector defaults in `providers/{openai,openai_compatible}.py`; `providers/gemini.py` passes `vertexai=False` and `api_version="v1beta"`; planned/frozen copies resolve omitted OpenAI endpoints | An SDK that reads its endpoint from the environment (`OPENAI_BASE_URL`, `GOOGLE_GEMINI_BASE_URL`, `GOOGLE_GENAI_USE_VERTEXAI`, `GOOGLE_GENAI_USE_ENTERPRISE`, `GOOGLE_GENAI_API_VERSION`) would send data and the key somewhere the run does not record. | Every SDK upgrade. Search the SDK client constructors for environment reads that select an endpoint or backend; environment-override and frozen-endpoint tests in `tests/providers/` and `tests/cli/` must still pass. |
| Requests stay at the recipe's address | `providers/contract.py::stay_at` is a request hook on the HTTP client that each SDK is given (`gemini.py` through `client_args`, `openai.py::http_client`); `GOOGLE_HOSTS` in `gemini.py` names the family that Google's own address may use | The SDKs follow redirects and Google's upload links by themselves. An SDK that sends some call through another client would skip the hook. | Every SDK upgrade. The redirect and upload tests in `tests/e2e/test_local_address.py` must still pass; for Google, one real upload with a small file. |
| Headers from the shell | `providers/openai.py::sdk_client` builds the client for both OpenAI formats: it removes `OPENAI_CUSTOM_HEADERS` from the process and clears `organization` and `project` unless the host is OpenAI's, and its client drops the `x-stainless-read-timeout` header in `_prepare_request`; `account_settings` names the two for previews | The SDK adds headers from the environment without being asked. One can replace the key, and all of them would reach whichever company the recipe names. | Every OpenAI SDK upgrade. Search the client constructor for environment reads that become headers. The shell-account tests in `tests/e2e/test_operator_safety.py` must still pass. |
| Gemini error classification | `providers/gemini.py::_classify_gemini_error` uses transport/status evidence; unused SDK error namespace imports and arguments are removed | SDK exception shapes can change the available evidence. | SDK upgrade. Retain classification tests using actual public and private SDK exceptions; runtime classification does not depend on their namespace hierarchy. |
| Response, outcome and report mappings | `providers/gemini.py`, `openai.py`, `openai_compatible.py`: recognized statuses, response parts, refusals, finish reasons, batch states and `provider_report`; `runs/{execute,batch,inspect}.py` retain and compare it; `runs/outcomes.py` turns it into the row's result, for a live run and for a response saved just before a crash | New SDK fields or service outcomes can change completion classification or the served-model, usage and applied-setting evidence. | API/SDK change or unfamiliar recorded response. Use official docs and local fixtures for completed, partial, refused, active and unknown outcomes, plus missing and zero report counters. Unknown evidence must not become invented completion or resend permission. |
| Names of one model's releases | `runs/inspect.py::_same_model`: a served name that adds a date or a three-digit version to the name sent, or to it without `-latest`, is the same model; a shorter number is another one | Providers choose these forms. A new form shows a false mismatch, and a looser rule could hide a real one. | A reported mismatch that is none, or a provider's new naming. Add the form with its case in `tests/runs/test_provider_reports.py`. |
| Transport certainty | `providers/errors.py`: connect-stage failures can prove the generation request was not sent; 408/409/425 and uncertain post-dispatch failures remain possibly billed; 429 and 503-with-usable-`Retry-After` have explicit retry eligibility | Retry permission and possible billing are separate: ordinary 4xx declines, including 429, use the decline convention; every 5xx generation reply remains possibly billed. Retry eligibility is the owner's approved policy, not an upstream billing claim; live retry behaviour and provider billing of declined calls are unmeasured. | SDK/transport upgrades. Verify representative exception chains and status replies; post-connect evidence must still veto unsent certainty. |
| Native parameter ownership | Format contracts and compose/refuse lists in `providers/{gemini,openai,openai_compatible}.py` | SDK keyword additions can turn a previously unknown extra into an owned native parameter. | SDK/API update or a new curated control. Run SDK-contract and extra-body ownership cases; compare official signatures. Keep opaque endpoint extras distinct from GenMaster guarantees. |
| Suggested control values | Gemini thinking/media suggestions; OpenAI reasoning suggestions including `none` through `max` | Suggestions can become stale even though the accepted settings are open strings. | Provider docs change. Revise guidance without turning suggestions into an allowlist. |
| Strict output grammar | `schema.py`: sourced OpenAI strict-warning keyword set and object/required/additionalProperties findings; Draft 2020-12 local validation and the export object-root rule remain hard checks | Provider grammar and local validator behavior can change. Warning absence is not evidence of provider support. | Structured-output API or validator update. Check official docs and schema regressions on both OpenAI formats; keep strict findings as preview warnings and general validity/root failures as refusals. |
| Gemini Files input ceiling | `providers/gemini.py`: `2 * 1024**3` bytes | The local ceiling embodies a provider limit. | Files API policy change or a demonstrated limit error. Verify published units and boundary behavior. |
| Uploaded-file retention | 48-hour explanation in `runs/batch.py` and `docs/data-and-cost.md`, which the skill points to | Expiry affects interrupted preparation and delayed provider work. Google's Files page (`https://aistudio.google.com/docs/files`) gave 48 hours on 2026-12-25. Live expiry and live batch-list visibility are unverified. | Files API policy change. Update the operational explanation; expiry never proves the old batch was unpaid. |
| Model-policy prose | `cli/present.py` Gemini 2.5 access/grandfathering explanation | Provider-policy claims can outlive their evidence; the grandfathering explanation is unverified against current policy. The documentation names no accepted levels and directs readers to their provider's. The thinking-level rejection remedy is format-neutral and makes no per-model claim. | Quarterly/provider-policy review. Keep verified, dated, model-specific statements or use an evidence-limited remedy. Substring matches alone cannot prove an access-policy cause. |
| Dependency compatibility | `pyproject.toml`: Python >=3.12, Google Gen AI `3.9.0`, OpenAI >=3.19.2, Typer `0.29.3`. `uv.lock` captures the checkout environment. | A tested lockfile and a package install under broad version constraints are different compatibility claims. Google Gen AI is pinned to the version the provider checks exercise. Its 3.x line defaults to Gemini API `v1` (GenMaster pins `v1beta`, the Interactions surface its wire tests and live gate exercised), uses `httpx2` with the operating system's trust store instead of certifi for TLS (unverified behind TLS-intercepting proxies), declares `temperature` natively, gives document parts a `resolution` field (GenMaster sends it on PDF parts only; accepted live at `low` on 2026-12-13, other levels unverified), and adds the `requires_continuation` and `idle` statuses, which fail the row like any status other than completed or incomplete. `3.9.0` passed a live run on 2026-12-13 (gemini-3.8-flash, PDF part, structured output). | Dependency update or release. Run affected SDK/CLI tests against the chosen versions. Change constraints on evidence rather than assuming the newest SDK is safe or pinning everything indiscriminately. |
| Reading Excel files | `table_input.py`: openpyxl (`>=3.1.5`) reads the cells, and its private `Worksheet._cells` gives the cells that are there, and its `ExcelReader` leads to the parts where unsaved formulas and escaped texts can be told | A new openpyxl can move these parts or change how it reads a date, a number or an escaped text. The value would arrive changed and be sent. | openpyxl upgrade. Run `tests/test_table_input.py` and `tests/e2e/test_bring_in_tables.py` against it. On 2026-12-27 a file written by LibreOffice arrived correctly; none saved by Excel itself was tried. |
| Drawing the questions | `cli/interaction.py`: InquirerPy (`>=0.3.4`) asks them, and GenMaster replaces the private `_get_hover_text` and `_get_normal_text` of its lists, and sets `message`, `prompt_continuation` and `erase_when_done` on the prompt_toolkit session and application inside its prompts. Before a question that pays or deletes, it empties prompt_toolkit's store of early keys with `clear_typeahead`, through the private `_session` | A new InquirerPy or prompt_toolkit can move these parts. A question would lose its bar or its place, stay on the screen after its answer, or not start. | InquirerPy or prompt_toolkit upgrade. Run `tests/cli/test_questions.py`, `tests/e2e/test_early_keys.py` and `tests/e2e/test_setup_walk.py`, and answer `genmaster setup` once in a real terminal. |

Source paths in this table are relative to `src/genmaster/` unless a repository
path is stated. Follow existing official-documentation links from the owning code
and reference pages. Record the source/version used when an external claim is
rechecked. SDK-contract, transport and loopback checks establish GenMaster's own request
bodies and guards, not upstream acceptance, enforcement, visibility, billing or retention;
the last live verification is the 0.1.0 record, `docs/dev/reviews/2026-12-13-release-verification.md`
in git history, and what it left uncovered is in `docs/dev/specs/release-follow-ups.md`.

## Operational defaults

These defaults need operational evidence to change. Their being constant is not
itself a problem.

| Concern | Initial setting and owner | When to reconsider |
| --- | --- | --- |
| Generation defaults | `project/models.py`: concurrency 5, retry count 3, no token/thinking/media override, structured output and strict schema off | Quota experience or an explicit product-default decision. Keep concurrency per recipe and automatic retries limited to provably unsent requests or 429/503-with-usable-header replies; receipt does not prove zero billing. |
| Transport timeouts | `project/models.py`: 120 seconds for each answer, set by `generation.timeout_seconds` or one resume's `--timeout-seconds`; Gemini uploads and batch calls 120,000 ms | Observed slow requests or SDK timeout semantics change. Preserve explicit uncertain-dispatch handling. |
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
| Prompt/input rules | Two prompt modes; one comma CSV in each project, made from the user's Excel, CSV or folder source; absolute attachment references; object-root structured output for named export columns | Explain these rules in product docs. Revisit only when supported inputs or output contracts change. |
| Credential resolution | `providers/keys.py`: the recipe's explicit `api_key_env` (required at authoring; no format default — guided flows only suggest the conventional name); project .env, then process environment. Authoring format changes require a choice for existing endpoint/key-variable overrides in `project/service.py` | Keep precedence documented and same-format edits unchanged. Verify names/presence without reading or printing real secrets. |
| Paths and discovery | `project/paths.py`, workspace resolution: upward discovery, default `genmaster`, fixed project paths; `runs/storage.py` owns run layout | Correct documentation with layout changes. `--workspace` names the workspace itself. Avoid spreading path literals into workflow callers. |
| Version markers | Parameter contract 4; storage format 1; saved-plan format 1; JSONL `genmaster/v3` | Markers have different purposes. A change requires an explicit compatibility decision, docs, and appropriate reading/dispatch/replay tests. No routine bump solely because a refactor occurred. |
| Saved-plan routes and result shapes | `app/plans.py`: start, one-shot, resume, sample; underlying result shapes retained | Keep actual route declarations aligned. Verify all four routes and read state/counts/next action together. Replay must not generate replacement work. |
| Pre-release storage | `runs/storage.py` and `runs/batch.py` refuse directory runs and legacy uncertain batch states (no submission ID) written by pre-release GenMaster versions; the conversion tooling and its tests live only in the private archive repository | Refusals name what they found and stop. Historical prompt names, readers and migrations have no compatibility guarantee. |
| Resolution reads | `app/resolution.py`, `runs/inspect.py`: one projection per read operation; summaries omit full attempt detail | Keep read scopes within an operation and reload after mutations. Verify categories, actions, evidence, ordering, and export readiness at different run sizes. No cache may span a mutation. |
| Event vocabulary and recovery | `runs/models.py`, `state.py`, `storage.py`: immutable attempts, tail repair, recognized historical events, dispatch barriers | Keep event order and folded/live state equivalent. An event not currently written may still be supported historical data. New cut events keep the backup path and byte count; preserve cut bytes and supported historical metadata. |
| Batch collection materialization | `runs/batch.py`: direct binding/completion events, set membership, final request ordering | Preserve binding before allocation, immutable received evidence, terminal evidence before collected state, ownership until completion, and interrupted re-entry. Whole-manifest work may remain for bounded real transitions. |
| Ownership and permissions | Shared batch ownership; failed-row resume through approved previews; resolved replay; batch abandonment attestation; approval before execution | Keep predicates authoritative and presentation derived from them. Simplification does not authorize provider spending or change permission scope. |
| Documentation ownership | README and the behaviour pages in `docs/` product truth; `docs/commands/` and `docs/reference/` exact contracts; agent protocol operating consent; this memo review inventory | Link detailed topics instead of replicating prose. Keep proposed plans visibly distinct from implemented behavior. |

## Recording a review

For an affected entry, record the change that triggered review, the source/version
checked, whether behavior changed, and the focused verification result. If upstream
verification was not performed, say so. Update the owning code and canonical
documentation together when their contract changes, and change the entry's row when its
value or an unverified assumption changes.

Keep the record proportional to the decision. A short record in the commit that changes the
entry is enough; a release review records its results in that release's verification record
under `docs/dev/reviews/`. No numeric score, full-system checklist, or recurring
re-verification loop is needed.
