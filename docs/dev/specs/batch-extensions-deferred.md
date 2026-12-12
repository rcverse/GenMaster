# Deferred: batch operations beyond submission

Status: deferred engineering notes, moved out of the retired phase-2 web UI doc on 2026-09-25 and
annotated with same-day landscape research. Not scheduled.

- **Batch for `openai-compatible` providers.** Google's own OpenAI-compatibility endpoint has
  served the OpenAI `/batches` wire protocol since 2025-09, so a de-facto shape exists — but
  arbitrary compatible endpoints vary, and per the no-capability-matrix rule batch support would
  have to be discovered per endpoint, not assumed per protocol. OpenAI's first-party Batch API
  (24 h completion window, accepts `/v1/responses`) is a separate possible feature. Do not start
  either without an explicit product decision.
- **`retry --batch`**: resubmit a run's failed batch jobs as a new batch instead of synchronously.
- **Batch cancellation command**: provider support is documented and stable
  (`client.batches.cancel(name=...)` → `JOB_STATE_CANCELLED`); the fail-closed ownership rules in
  `genmaster.runs.batch` define what cancellation must reconcile.
- **Optional**: Gemini batch completion webhooks exist since 2026-05
  (`batch.succeeded` / `batch.failed`), but polling remains fine for a local CLI.
