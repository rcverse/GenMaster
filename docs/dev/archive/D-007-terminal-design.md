# D-007 terminal-design — closed 2026-12-27
normal · opened 2026-12-27
full record: tag `archive/D-007` — the log at
`git show archive/D-007:deltas/D-007-terminal-design/D-007-status.md`, each task's evidence in its
commit, `git log archive/D-007`

**Delivered.** Every screen follows one design. The title stands on a bar with an icon, one sentence says what happened, the
facts are sorted under the same headings, and then comes what to do next. Marks stand in the margin and all words start at
one edge. A question stands apart, and its answer stays as a fact. The colours are the brand's, made to be read on a dark
see-through window and on a light one. A retry leaves no broken copy of the running view.

**How it went.** The owner approved the brief after two drawn looks, and then sent the built screens back twice at the
try-out: the questions "look like plain texts", and the alignment was "somewhat awkward". Each time the choice was made
from drawings, A1 and then G1, before it was built. The first remark had a cause that no check covered: the colours were
measured against the background and not against the theme's own text. Codex reviewed four times. The last two found eight
faults in the questions and the grid, all repaired; no outside reviewer has read the repairs of the last one.

**Where the results live.** The rules: `DESIGN.md`, "The terminal". The code: `cli/page.py`, `cli/colours.py`,
`cli/interaction.py`, `cli/help.py`. What holds screens to the rules: `tests/e2e/test_screens.py`,
`tests/cli/test_questions.py` and `scripts/doc_screens.py`, which checks every screen that the docs quote.
`scripts/check.py` runs the whole check at once. The drawings and the try-out: `*.py.txt` in the folder at the tag.

**Left out.** The early `y`, the terminal clips and what to say at the release: `docs/dev/specs/release-follow-ups.md`.
What to try after an upgrade of InquirerPy: `docs/dev/maintenance-concerns.md`. The replies of the four reviews are not in
the repository yet.
