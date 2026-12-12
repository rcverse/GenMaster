# Provider surface: release verification record

Date: 2026-10-19, Hong Kong. Status: **R approved by the owner on 2026-10-20; live gate
passed under the PNG amendment; final integrated gate passed; completed working documents
retired on 2026-10-20**.

Package and skill **0.3.18**; parameter contract **4**; JSONL **genmaster/v3**;
storage and saved-plan formats **1**. Implementation branch: `provider-surface`.
R review base: `8ed8db9..fb49c2f`, plus R's remedies. No dependency changed.
The owner authorised document closure, push and merge on 2026-10-20. Package publication
requires separate approval.

## R review and resolved findings

The owner designated the current agent as R's reviewer. The bounded review traced destination
certainty, schema honesty, shortcut/extras ownership, replay identity and consent before spend.
No additional material defect was identified after these two remedies:

- **R1, P2 — final 429 cooldown:** the executor published the shared cooldown only while
  a row had a retry remaining. A final 429 with `Retry-After: 120` let the next row send
  immediately, including with retry budget zero. Every 429 publishes the shared cooldown;
  exhaustion schedules no retry or per-row wait. Controlled-clock regressions cover budgets
  zero and three, retaining the existing no-final-wait checks.
- **R2, P2 — Chat completion-limit inspection:** report inspection read `max_tokens` but
  omitted the supported `max_completion_tokens` extra. Inspection compares the actual sent
  spelling with reported output; regressions cover prepared evidence, attempt findings and
  run summary for both spellings.

The test-first reproduction produced three failures and one passing control. After the
remedies, the two affected test files passed 20 checks; only the two pending version checks
failed until the bump. README, CLI reference and maintenance guidance describe the resulting
behavior. See [executor](../../../src/genmaster/runs/execute.py),
[inspection](../../../src/genmaster/runs/inspect.py),
[retry regressions](../../../tests/runs/test_failure_limits.py) and
[report regressions](../../../tests/runs/test_provider_reports.py).

## Live approvals and acceptance

The owner approved the original six previews with “send all”, a US$0.10 total ceiling,
zero retries, concurrency one and a conditional Poe PDF probe. The first round passed both
Gemini modes, encountered two expired OpenAI-key rejections, and stopped Poe after a semantic
answer failure. Its prompt-mode preview remained unapplied.

The owner then selected replacement OpenAI credentials plus DeepSeek and approved the six
replacement previews with “send all with png”. That approval explicitly substitutes a PNG
rendered from the same one-page PDF for the DeepSeek checks. OpenAI retains the PDF. This is
a bounded amendment to the plan's PDF-per-smoke condition, not evidence of DeepSeek PDF support.
The successful Gemini results are reused; no Gemini request was repeated.

Each request sends one synthetic attachment and no selected CSV text fields. The expected
code `GM-R-7Q4M-20261019` is absent from prompts and schemas. The schema requires one
`code:string` property and refuses extra properties without constraining its value to the
known answer. Acceptance requires the exact code, local schema validation, provider report,
inspection, CSV export and applied-ID recovery with no additional dispatch.

## Passing coverage

- **Gemini:** `gemini-3.5-flash-lite` at
  `https://generativelanguage.googleapis.com/`; PDF in both modes. Plans
  `3b1479b0d5b4c0d4` and `d5fffb742e60bcf7` passed, using direct and fenced extraction.
- **OpenAI:** `gpt-4o-mini` at `https://api.openai.com/v1`; Chat and Responses,
  each in both modes with the PDF. All four passed with the replacement credential.
- **DeepSeek:** `deepseek-flash` at `https://api.deepseek.com`; Responses in both modes
  with the PNG. Both passed. `reasoning.effort=none` was sent and reported; prompt mode
  selected documented JSON-object output through `text.format`, while request mode sent
  the frozen schema there. Concurrency was one, retries zero and the output cap 256.

| Replacement route | Mode | Saved plan ID | Input tokens | Output tokens | Extraction |
| --- | --- | --- | ---: | ---: | --- |
| openai-chat | schema-in-request | 0b0afb458aa63f22 | 340 | 15 | direct |
| openai-chat | schema-in-prompt | e8bdcdf4fbcedd38 | 348 | 19 | fenced |
| openai-responses | schema-in-request | 4d6116750adbdaf5 | 137 | 16 | direct |
| openai-responses | schema-in-prompt | af05393e9f877bd2 | 149 | 20 | fenced |
| deepseek-responses | schema-in-request | 506a91793a1ea6d6 | 701 | 15 | direct |
| deepseek-responses | schema-in-prompt | a25aaa77152867ac | 714 | 15 | direct |

All six replacement requests returned `{"code":"GM-R-7Q4M-20261019"}` after extraction.
Each had one dispatch in one immutable attempt. Prepared fields and schema-block placement
matched its preview. Each report survived inspection, CSV preserved the value, and local
applied-ID replay changed no run evidence and added no dispatch. The replacement round ran
approximately 13:16–13:17 Hong Kong time.

OpenAI reported `gpt-4o-mini-2024-07-18`; inspection flagged the literal alias difference.
DeepSeek reported `deepseek-flash` with no mismatches. Server defaults for omitted settings
were not mismatches. Reported zero reasoning counters stayed zero. A valid answer and echoed
schema format do not prove provider enforcement.

## First-round failures retained

The initial OpenAI Chat plans `c9ae44cde7dae302` and `7c9e18c5f1496acf` each made one
dispatch and received HTTP 401 `expired_secret_key`. They remain `failed_request` with no
provider report. Their false possibly-billed tags use the decline convention, not proof of
zero charge. Their consumed IDs recover existing work; they were not reused to resend.

Poe Responses plan `791f8d0f4751394a` read the PDF and returned a schema-valid object whose
`code` value was a paragraph containing the expected code. Local `completed` projection was
correct for that schema; the exact-code task failed. Its CSV preserved the paragraph.
The initial walk asserted exact-code equality during that CSV check; local reconciliation
classified this as a semantic answer failure without repeating generation. Poe's second
preview `d62a91aa9a701c91` remains unapplied under the approved stop rule. The alternative
Poe user-message previews were never selected or sent. The cause of the semantic failure
was not established and no GenMaster runtime defect was inferred.

## Cost and credential handling

The first round had five dispatches: three received answers and two 401 declines. The
replacement round had six passing dispatches. **Eleven dispatches total**, no automatic
retry, nine received answers and eight exact-code passes. All eleven applied IDs recovered
locally with zero additional dispatches. No unapproved preview was sent.

The first round's received-answer token estimate is US$0.000553489. The cumulative
published-rate token estimate is **US$0.001202089**, below the owner's US$0.10 ceiling.
DeepSeek uses the conservative published peak rate (US$0.30 input / US$1.20 output per
million tokens); actual off-peak charges may be lower. Other rates were Google US$0.30 /
US$2.50, OpenAI US$0.15 / US$0.60, and Poe US$0.1364 / US$0.5455 per million input/output
tokens. These are token-price estimates, not invoices; declined-request charges, retention
and final account billing were not independently verified.

Sources checked on 2026-10-19: [Google pricing](https://ai.google.dev/gemini-api/docs/pricing),
[OpenAI model](https://developers.openai.com/api/docs/models/gpt-4o-mini),
[OpenAI PDF input](https://developers.openai.com/api/docs/guides/file-inputs),
[Poe catalog](https://api.poe.com/v1/models),
[DeepSeek Responses](https://api-docs.deepseek.com/api/create-response/),
[DeepSeek vision](https://api-docs.deepseek.com/guides/vision/), and
[DeepSeek pricing](https://api-docs.deepseek.com/quick_start/pricing/).

The owner entered dedicated `GENMASTER_R_OPENAI_API_KEY` and
`GENMASTER_R_DEEPSEEK_API_KEY` entries locally through hidden `envctl` prompts. Only the
selected key was injected into each sending CLI process. No value was displayed or copied
into an artifact. Both temporary entries were removed after the approved round; a names-only
check confirms their absence and the existing `OPENAI_API_KEY` entry remains stored.
The first sandboxed removals failed; the targeted authorised sandbox overrides succeeded.
No backup, global installation or dependency change was performed.

## Commands and verification

- Initial local gate: `GENMASTER_LIVE_GEMINI=0 UV_CACHE_DIR=/tmp/genmaster-r-uv-cache
  uv run pytest`: **2374 passed, 1 skipped, 1 warning**, 336.07 seconds. This is 409
  more passes than P0's 1965 and four more than S3. Ruff passed; Pyright reported zero
  errors, warnings and informations. The skip was opt-in live Gemini; the warning was
  Google's Python-3.14 deprecation.
- No-cost subprocess walk: `uv run python /tmp/genmaster-r-walk.py` passed two dispatches,
  the final-429 cooldown, Chat completion-limit mismatch, export and zero-dispatch replay.
- Initial live: `uv run python /tmp/genmaster-r-apply-live.py
  /private/tmp/genmaster-r-live-20261019.xyBEMP`; local reconciliation:
  `uv run python /tmp/genmaster-r-postflight.py`.
- Replacement recheck: `uv run python /tmp/genmaster-r-recheck-replacement.py`; live:
  `uv run python /tmp/genmaster-r-apply-replacement.py`, exit 0, six passes. Sending used
  only `envctl run --only NAME -- genmaster ... run apply --id ID --yes`. Inspection,
  export and replay ran locally without envctl injection.
- Final integrated gate: `GENMASTER_LIVE_GEMINI=0 UV_CACHE_DIR=/tmp/genmaster-r-uv-cache
  uv run pytest`: **2374 passed, 1 skipped, 1 warning**, exit 0, **326.19 seconds**.
  `UV_CACHE_DIR=/tmp/genmaster-r-uv-cache uv run ruff check` passed; the same environment's
  `uv run pyright` reported **0 errors, 0 warnings, 0 informations**. Its version notice
  caused no upgrade. The live skip and Google SDK deprecation match the initial gate.
- Final document-consumer rerun: `uv run pytest tests/cli/test_s3_framing.py -q`,
  **12 passed**; `git diff --check` passed and **24** local document links resolve.

No live 429 or cut-off response was observed; their live behavior remains unverified.
Local fixtures and SDK contract tests retain that coverage. The live results establish only
the selected endpoint/model/date and approved attachment types. They do not establish
provider enforcement, general model compatibility, DeepSeek PDF support or billing certainty.

## Artifacts and closure

Receipts, frozen runs and CSV exports are under
`/private/tmp/genmaster-r-live-20261019.xyBEMP`. The original round uses
`postflight-results.json`; the replacement round uses
`proposed-openai-deepseek/execution-results.json`. Those receipts retain each actual project,
run and export path. Sending approvals, previews and `GENMASTER.md` retain the owner's scopes.
This durable record preserves the acceptance, counts, outcomes and limits independently of
those disposable files.

Unrelated observations are carried into
[parameter-contract-follow-ups.md](../specs/parameter-contract-follow-ups.md): missing-recipe
guided resolution, production timestamp collisions, stop/drain test timing and the stale
Chat stub docstring pointer. They were not repaired in R.

The owner approved the work and requested local commits on 2026-10-20. R's implementation
commit is `f809e6f`; its one-line approval commit is `5deb971`. P0, S0a, S0b, S1, S2, S5a,
S5b, S8, S4a, S4b, S6, S7, S3 and R all passed their owner gates.

The completed plan, parameter review brief/report, P0 review and local R review were retired
on 2026-10-20 after carrying their deferred items into the follow-up document above. They
remain available in the private archive at `5deb971`; for example:

```bash
git show 5deb971:docs/specs/2026-10-15-provider-surface-plan.md
```

The plan holds the detailed slice evidence. S3's packaged-artifact check built the 0.3.17
wheel and installed it in a disposable environment outside the checkout, with no source
`PYTHONPATH` or editable-install leakage. Package/skill version agreement, all five bundled
references, help examples, saved-preview/apply, inspection/provider report, CSV export and
zero-call replay passed on dummy-key Chat loopback. R's 0.3.18 changes passed the integrated
gate and the later code-quality checks below. No 0.3.18 wheel installation is claimed here.

Document-closure verification passed `uv run pytest tests/cli/test_s3_framing.py -q`
(12 tests), `uv run ruff check` and `git diff --check`. All 12 local Markdown links in
the three edited surviving documents resolve. Surviving mentions of the retired plan use
explicit Git-history commands; no test reads a retired document by path.

## Owner-approved code-quality follow-up — 2026-10-20

The owner approved two internal refactors after the bounded code-quality reviews:

- [Request-preview assembly](../../../src/genmaster/app/request_preview.py) builds request fields
  and schema warnings together from one loaded schema. Separate live and frozen loaders retain
  their asset boundaries. Production, sample, one-shot, resume and applied-preview replay use
  the shared builder; one-shot previews retain the authored schema filename.
- Creation, resume and sample execution use
  [the shared replay-result builder](../../../src/genmaster/app/plans.py) after their existing
  receipt lookup. Application/run locks, approval identity and zero-dispatch recovery are
  preserved.

Runtime source is **114 net lines shorter**. Package/skill 0.3.18, contract 4 and all protocol,
storage and saved-plan markers remain unchanged; these refactors preserve public behavior.
Existing tests were used without changing their assertions:

- `uv run pytest tests/cli/test_plan_request_fields.py
  tests/cli/test_s5b_strict_warnings.py tests/cli/test_s4a_schema_modes.py
  tests/cli/test_s8_recipe_parity.py -q`: **88 passed, 1 existing SDK warning**, 24.52 seconds.
- `uv run pytest tests/cli/test_phase9_saved_plans.py tests/cli/test_s0b_saved_recovery.py
  tests/cli/test_s8_recipe_parity.py -q`: **65 passed**, 10.66 seconds.
- `uv run pytest`: **2374 passed, 1 skipped, 1 warning**, exit 0, **345.83 seconds**.
  This matches R's earlier test count and exceeds P0 by 409 passes. The skip remains opt-in
  live Gemini; the warning remains Google's Python-3.14 deprecation.
- `uv run ruff check`: **passed**, after correcting import order in `app/samples.py`.
  `uv run pyright`: **0 errors, 0 warnings, 0 informations**; no tool upgrade.

All commands used `UV_CACHE_DIR=/tmp/genmaster-r-uv-cache`; pytest also used
`GENMASTER_LIVE_GEMINI=0`. No live gate was repeated. The owner approved this work and requested
local commits on 2026-10-20.
