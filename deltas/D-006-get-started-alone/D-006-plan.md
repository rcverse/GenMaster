# D-006 — tasks

## Tasks

- [x] T1 A recipe whose address is on this computer needs no key, and the message about a missing key reads as a
  sentence — serves 7, 11 · respects Decision 3 · boundary: `providers/` keys, registry, preflight and connectors; key
  facts in plans, previews and their screens; `--api-key-env` help; the reference pages that state the key rule; their
  tests · check: `uv run pytest -n auto -q tests/providers tests/cli tests/app tests/runs tests/e2e/test_local_address.py
  tests/docs` — red on a shell's `OPENAI_API_KEY` reaching a local address that names no key, and on a remote address
  accepted without one
  - review T1: a security auditor — can a key from the shell or the project reach an address whose recipe does not name
    it, or can a request leave for another computer without the key it needs?
- [x] T2 "One answer from a list" becomes a schema — serves 4 · respects Decision 2 · boundary: `schema.py`, its test ·
  check: `uv run pytest -q tests/schema/test_answer_list.py` — red on a list that accepts an empty, blank or repeated word, and
  on an answer outside the list that passes
- [x] T3 `genmaster setup` asks six things, shows what it chose, and ends with the saved preview of five rows — serves 1,
  2, 3, 4, 5, 6, 8, 9, 10 · respects Decision 1 · boundary: `cli/guided/setup.py`, `app/setup.py`, the prompts it needs
  in `cli/interaction.py`, setup's reference entry, its tests · check: `uv run pytest -q tests/e2e/test_setup_walk.py
  tests/e2e/test_guided_prompts.py` — red on a request sent by setup, a preview that `run
  apply` refuses, a taken name overwritten, and a stop that reports work which was not saved
- [x] T10 Repairs from the review of T1: a keyless Gemini recipe sends no key header, and the key that is checked is the
  key that is used — serves 7 · boundary: `providers/gemini.py`, `providers/registry.py`,
  `tests/e2e/test_local_address.py` · check: `uv run pytest -q tests/e2e/test_local_address.py tests/providers` — red on
  a stand-in key in a request's headers
- [x] T4 The result of a run names the command that shows its answers — serves 8 · boundary: the run result's next steps
  in `cli/views.py`, the recorded pages that show it, tests · check: `uv run pytest -n auto -q tests/cli tests/docs` — red
  on a result with answers that does not name `run inspect … --answers`
- [x] T5 A page on local models, written from a trial with Ollama itself — serves 12, 18 · boundary: `docs/how-to/`, the
  page list, `docs/tutorial.md` where it names a model · check: the page's own commands run against Ollama with
  `qwen3.5:2b`, and the tutorial's rows finish with no key set; website build — red on an address, setting or model name
  that Ollama refuses
- [x] T6 The README, the tutorial and the reference pages start with the quick way — serves 13, 15 (README), 18 ·
  boundary: `README.md`, `docs/` outside `docs/dev/`, `scripts/cli_reference.toml`, `llms.txt`, `PRODUCT.md` · check:
  `uv run pytest -n auto -q tests/docs tests/cli/test_cli_tree_v020.py`, the website build, and each new command run
  against the stand-in — red on a shown command that fails
- [x] T7 The home page: the text under the headline, the agent question, the setup recording, the opening's height and
  the phone — serves 14, 15, 16 · boundary: `site/`, `DESIGN.md`, `pyproject.toml` links · check: `site/build.py`, and
  measurements in Chrome at 1280 and 390 pixels with and without animation — red on an opening more than a third taller
  without animation, and on text wider than a 390-pixel screen
- [x] T8 The agent's short way in — serves 17 · boundary: `src/genmaster/skills/`, `docs/for-agents.md`,
  `docs/how-to/agent.md`, the skill's tests · check: `uv run pytest -q tests/test_skill_content.py` and the skill read
  against contract 17 line by line — red on a permission that the short way skips
- [x] T9 The proof the brief names — serves the brief's "How you will be shown" · boundary: evidence in the delta's
  folder · check: the timed walk with 0.6.0 and with this branch; the walk with Ollama; setup stopped at each question;
  one conversation with a coding agent before and one after; Ollama and its model removed
- [x] T11 Repairs from the final review — serves 1, 4, 6, 8, 9, 12, 14, 17 · boundary: setup and its walks, the pages and skill
  text the review names, the home page's demonstration · check: `uv run pytest -q tests/e2e/test_setup_walk.py
  tests/test_skill_content.py tests/docs`, then the whole suite — red on the seven walks that repeat what the reviewer met
- [x] T12 Setup offers two kinds of answer, free text or structured output from a schema file, and nothing makes a schema
  from typed words — serves 4, 5, 14, 17 · respects Decision 2 · boundary: `schema.py`, `app/setup.py`,
  `cli/guided/setup.py`, their tests; setup's reference entry, the tutorial, the skill's `first-task.md` and its test; the
  home page's recording; `D-006-demonstrations.md` · check: `uv run pytest -q tests/e2e/test_setup_walk.py
  tests/test_skill_content.py tests/docs`, the site build, then the whole suite — red on a setup that still offers a list
- [x] T13 The text under the home page's headline says that GenMaster is a Python CLI — serves 14 · boundary:
  `site/page.html` · check: `site/build.py`, and the opening measured at 1280 and 390 pixels — red on a longer opening or
  on text cut off

poke: the opening of the home page, on a computer and a phone; setup, in your own terminal
