# Observations

One line per first occurrence: a mistake, a surprise, or an improvement to the harness. The same kind
appearing twice gets a real fix. This file is public.

- 2026-12-24 · `tests/e2e/test_gemini_wire.py::test_batch_lifecycle_over_the_wire[False]` failed in one
  of two full parallel runs (the stand-in answered `batches/2` where the test expects `batches/1`), and
  passed alone. Possibly flaky; cause not found.
