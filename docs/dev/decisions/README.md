# Decisions — what earns an entry here
<!-- installed by harness-init -->

**The test — all three must hold:**

1. **Hard to reverse.**
2. **Surprising to a reader with none of your current context** — not whether it felt surprising to
   you when you chose it.
3. **The result of a real trade-off.**

Any one missing, skip it: a folder that records everything records nothing.

**What tends to qualify:** architectural shape · integration patterns between components · technology
choices that carry lock-in · boundary and scope decisions (the explicit no's are as valuable as the
yes's) · deliberate departures from the obvious path · constraints not visible in the code.

**The entry.** One file per decision, `docs/dev/decisions/YYYY-MM-DD-<slug>.md`. A title, then one to
three sentences: the context, the decision, the why. That is the whole entry for most. Add a
Considered options or Consequences section only when a rejected alternative or a non-obvious
downstream effect is itself worth a future reader's time.
