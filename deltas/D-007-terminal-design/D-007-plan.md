# D-007 — tasks

## Tasks

- [x] T1 One script runs the whole check with its parts at once — serves the first deferral settled here · boundary:
  `scripts/check.py`, `AGENTS.md` (Commands), `docs/dev/specs/deferred-work.md` · check: `uv run python scripts/check.py` —
  red on a planted failing test
- [x] T2 The brand's colours, for a dark and a light background, and the question that finds out which — serves 7, 8, 9 ·
  respects Decisions 2, 3, 5 · boundary: `src/genmaster/cli/colours.py`, its tests · check: `tests/cli/test_colours.py`, with
  contrast worked out from the WCAG formula and a real pseudo-terminal that answers, stays silent, or has keys waiting — red
  on 256-colour neighbours under 4.5 to 1, on a key that is lost, and on a stopped background job
- [x] T3 One page object: title once, sentence, headings in order, one label column, wrapping, whole paths and commands, one
  line for what is not set — serves 1–6, 15 · respects Decision 1 · boundary: `src/genmaster/cli/page.py`, its tests ·
  check: `tests/cli/test_page.py` — red on a second title, a path broken at 50 columns, a second label column
- [x] T4 Every plan, result, list and error stands on the page — serves 1–6, 13, 14, 15 · respects Decision 1 · boundary:
  `cli/views.py`, `cli/present.py`, `cli/watch.py`, `cli/commands/`, their tests · check: `tests/cli`, plus the JSON
  output of 48 commands compared with the output before the change — red on a fact or an approval sentence that is gone
- [x] T5 The view of a running job — serves 11, 14 · boundary: `cli/progress.py`, its tests,
  `tests/e2e/pty_execution_smoke.py` · check: `tests/cli/test_progress.py`, which plays the terminal's own cursor moves, and
  the pseudo-terminal walk — red on a retry that leaves a second frame
- [x] T6 The questions and the guided flows — serves 1, 2, 10, 13 · boundary: `cli/interaction.py`, `cli/guided/`, their
  tests · check: `tests/cli/test_interaction.py`, `tests/cli/test_guided_*`, `tests/e2e/test_setup_walk.py`,
  `tests/e2e/test_guided_prompts.py` — red on a second title and on a prompt colour outside the palette
- [x] T7 The help's lists of commands show whole sentences — serves 12 · boundary: `cli/app.py`, `cli/commands/` (the group
  class) · check: `tests/cli/test_cli_tree_v020.py` — red on a sentence that ends in "..."
- [x] T8 Real screens of every command are held to the rules at 80 and 50 columns — serves 1–6, 11, 13 · boundary:
  `tests/e2e/test_screens.py`, what it finds in `cli/page.py` and `cli/views.py`, and the error that `run resolve` cut at its
  first colon (`app/resolution.py`, since 0.1.0) · check: itself — red on a planted broken path, a second title, an extra
  blank line, and on a command that has no screen there

  review T8: Codex, as someone who would be charged by mistake — can any screen ask for approval with a fact missing or
  untrue, can a key typed early answer the wrong question, or can row data pass for GenMaster's own words?
- [x] T9 The rules in `DESIGN.md`, and recorded output of the new screens on the pages — serves 16 · boundary: `DESIGN.md`,
  `README.md`, `docs/`, `llms.txt`, the packaged skill where it quotes a screen · check: `scripts/doc_screens.py`, which looks up every quoted line in
  real output, `tests/docs`, the website build — red on a line that GenMaster does not print
- [x] T10 The home page's recordings — serves 16 · boundary: `site/` · check: `site/record.py`, `site/build.py`, the page
  photographed at a desktop's and a phone's width

- [x] T11 The title on its bar, with its icon and air under it, on every screen — serves 1, 4, 7, 9 · respects Decision 1 · boundary:
  `cli/colours.py`, `cli/page.py`, `cli/progress.py`, their tests, `tests/e2e/test_screens.py` · check: `tests/cli/test_page.py`,
  `tests/cli/test_colours.py`, `tests/e2e/test_screens.py` — red on a title without an icon and on a bar in piped output
- [x] T12 A question stands apart, and its answer becomes a fact, in every guided flow — serves 4, 8, 10, 13 · boundary:
  `cli/interaction.py`, `cli/page.py`, `cli/guided/`, their tests · check: `tests/cli/test_questions.py` on a pseudo-terminal, the
  walks of setup and of the guided commands — red on answers in two columns, on a bar with a hole, and on a question that stays
- [x] T13 `DESIGN.md`, the pages, the README and the home page show it — serves 16 · boundary: `DESIGN.md`, `README.md`, `docs/`,
  `site/` · check: `scripts/doc_screens.py`, `tests/docs`, both website builds — red on a line that GenMaster does not print

  review T13: Codex, as someone who answers a guided flow in a hurry — can an answer that was refused or cancelled look accepted,
  can a fact, a warning or a cost be missed because the question went, or does a screen differ from what is saved or sent?

- [x] T14 One edge: marks in the margin, all words at one column, values in one place, a bar as wide as its list — serves 3, 10, 16 ·
  boundary: `cli/page.py`, `cli/interaction.py`, `cli/progress.py`, their tests, `DESIGN.md`, `docs/`, `README.md`, `site/` · check:
  `tests/e2e/test_screens.py` over every command, `tests/cli/test_questions.py`, `scripts/doc_screens.py` — red on words that
  start at another column, and on a bar wider than its list

  review T14: Codex, as someone who answers a guided flow in a hurry — with every mark in the margin, can text from outside pass
  for GenMaster's own, or can a heading, a question, an answer and a warning be taken for one another?

  poke: setup and one run in the owner's own Ghostty, against a stand-in — do the colours and the layout read well?

Not in tasks: the terminal clips under `demo/` wait for the release, by `demo/README.md`'s rule.
