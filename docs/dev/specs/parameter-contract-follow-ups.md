# Parameter contract: deferred follow-ups

Status: deferred, not scheduled. This direction was explicitly parked when the parameter
contract shipped (contract v2, 2026-10-03). The full design record is
`4a2f5ea:docs/archive/specs/adapter-parameter-contract-plan.md` in the private archive.

- **Temperature as a curated control.** The designated next curation candidate. Curating it
  means a per-format disposition and wire tests on all three formats. Until then it is
  pass-through via `generation.extra_body` on the OpenAI formats and
  `generation.extra_body.generation_config.temperature` on Gemini normal runs; Gemini batch
  refuses extras.

The follow-up is triggered by a concrete need plus verified SDK support, not by completeness.

## Recorded observations from the provider-surface work

These observations are deferred, not release requirements. They were recorded during
the provider-surface slices and left outside those slices' fixes:

- Starting the same production recipe twice within one timestamp second can collide on
  its generated run name. The existing refusal preserves the first run.
- The process stop/drain test family is timing-sensitive.
  `tests/e2e/test_phase8_processes.py::test_run_stop_drains_the_lock_owner_and_waits_for_release`
  failed four or five of its five cases in every full `pytest -n auto` run on 2026-12-12, on
  both locked and fresh dependency versions, and failed two of five once when run alone; its
  other runs alone passed. Locking/stop timing is not certified stable; the first-release plan's
  step 3 diagnoses whether the cause is test timing or a race in `run stop`.

The release verification record is
[2026-10-19-provider-surface-live-gate.md](../reviews/2026-10-19-provider-surface-live-gate.md).
Review each observation on its own evidence if that area is changed; none authorises an
automatic repair or another live provider call.

## Deferred provider-surface scope

Consider these only when a concrete task demonstrates the need: custom request headers,
configurable transport timeouts, Chat `input_audio` parts, per-part `detail` on the OpenAI
formats, JSON repair, Gemini batch extras, native Anthropic support and OpenAI provider batch.
None was selected for the completed provider-surface release.

The release design excludes a vendor capability table, thinking-value normalization,
ignored-field detection, silently dropped settings, raw request/content overrides,
user-defined adapters and multi-provider libraries. Reopening one needs a product decision.
