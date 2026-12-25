# D-002 — log
D-002-review-corrections · opened 2026-12-25

- 2026-12-25 · brief approved · next: harness-build
- 2026-12-25 · settled: a Gemini batch run that no longer holds its rows (refused, failed, expired, cancelled, abandoned) follows the same rule, so it says `resume` when rows are unsent and none has failed — the brief says GenMaster stops saying `resolve` when no failed row is waiting, and the batch guide already sends people to `run resume`; the contract had left batch runs out
- 2026-12-25 · settled: `run resolve` offers no export for a run with no response to export — with every row skipped it had offered one, and that file would hold no rows
- 2026-12-25 · settled: the message that says where a sample run's responses are appears for every command that refuses a sample run, and names the comparison workbook for those who compared recipes — a sample run of one recipe makes no workbook, and one message cannot drift from another
