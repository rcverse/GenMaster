# D-007 — log
D-007-terminal-design · opened 2026-12-27

- 2026-12-27 · ruled: the brief's calls — 1 "B but with some of A's clarity with icons and structurality (info classification)", shown again as `look.py d` and "lgtm"; 2 "D004 can wait"; the colours, "we have our accent colour and plattes?", then 3 "lighter is better" → the brief's layout and colour lines, contract 3 and 7, Decision 4 · open: none
- 2026-12-27 · brief approved · next: harness-build · build: in a new thread
- 2026-12-27 · review: T8 — Codex, gpt-6.2-sol — the question asked: 3 must-fix, repaired (a key that only later rows need, and a batch's missing key, were not said first; a key pressed while the terminal is asked could end the command or meet a late answer; names from outside were not held to one line); beside it: 2 must-fix, repaired (a run whose batch was refused and whose rows were sent since read as failed; a file's name with spaces was broken), 1 test made stronger, 1 settled, 1 waits. The reply stays off GitHub until the owner has read it
- 2026-12-27 · settled: a preview ends with "Send exactly this", then "Spending requires the user's approval of this plan." and the command — the words of the look that the owner approved (`look.py d`), in place of "To run exactly this:", which a test quoted
- 2026-12-27 · settled: where the system lets no program put keys back, as some sandboxes and Linux systems do, a key pressed in the instant that GenMaster asks for the background is dropped, and the question still waits — nothing is ever answered by it
- 2026-12-27 · settled: on current Linux systems, Ubuntu among them, GenMaster keeps the terminal's own basic colours — they let no program put a key back, so asking for the background could lose what the user types; the layout is the same there
- 2026-12-27 · waits: a `y` that is typed before the approval question appears answers it, as before this delta, so a send can be approved before its preview was seen — what a key typed ahead may approve is the owner's to decide

notes: `python look.py.txt d` in this folder is the look that the owner approved, and `palette.py.txt` made its colours. `screens.py.txt WIDTH`
prints today's real screens against the demo's stand-in, for the "before". Seen in it: a run whose requests are retried leaves broken
frames behind; the likely cause, not proved, is that the retry notice is written past the live display. The owner's Ghostty has
the theme Catppuccin Frappe (`#303446`) at 65% opacity, which looks like `#5e5f66`.
