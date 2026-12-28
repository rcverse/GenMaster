# Wrong preview values are corrected in place, in the same JSON protocol

Preview records in `genmaster/v3` described the whole table where they were read as the rows about to be
sent. The existing fields were corrected, and `run inspect --answers` returns only the rows that were sent,
without a new protocol version. A right field beside each wrong one would have kept old scripts running on
numbers that misled the person approving a send.

## Consequences

- A script that relied on the whole-table values has to change. `row_count` still gives the whole table, and
  the release notes name what changed.
