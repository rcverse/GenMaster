# Review request — D-001, second look

The user's request, verbatim: "neon high to review to ensure clean? or you already reviewed? fine on my hand - i'm asleep so make review autonomous and merge as you see fit"

You are the reviewer only. The host agent decides on the merge: do not commit, push, merge, comment on GitHub, or publish anything. This is a scratch clone, so you may run and change files here.

# Subject

Branch D-001, `git diff 1d538d4..HEAD` (HEAD is db6a50a; the same change is GitHub pull request rcverse/GenMaster#3). 1d538d4 holds the released 0.3.0 program. The change gives five ideas one name each across the CLI, help, errors, the packaged agent skill, the docs and the home page: prompt, columns, response, recipe, extra settings.

Read first: `deltas/D-001-one-name/D-001-spec.md` (the owner's brief, then the working contract), `D-001-status.md` (what was settled along the way), `reviews/delta-review-reply.md` (an earlier review by another model), and `AGENTS.md` from "Product Truth" down.

Put your effort here, in this order:
1. The last commit, db6a50a, repairs what the earlier review found. No reviewer has read those repairs. Is each finding really fixed, and did a repair break anything? Look hard at `src/genmaster/cli/views.py` (`_customized_roles`, `_render_shown_request`, `_accepted_after_failing`, the counts) for every kind of plan: run start, one-shot, sample run, resume, a run whose rows choose their recipe by column, an old run with missing data.
2. Does anything machine-readable differ from 1d538d4: `--output jsonl` field names and codes, recipe.yaml, saved previews, run files, exports, exit statuses? The sentence inside an error message is allowed to change.
3. Does any card or rule in `src/genmaster/skills/genmaster/` disclose less, or permit more, than at 1d538d4?
4. Does a docs page, help text or error message say something false, quote a label the program does not print, or read as broken English because of the renaming? Is a replaced name left where a user sees it? Everyday English ("survey answers", "answer yes"), option names and saved names are meant to stay.

Never call a real model provider. Use `tests/e2e/fake_provider.py` on 127.0.0.1 with a dummy key, run genmaster as `env -u GEMINI_API_KEY -u OPENAI_API_KEY uv run genmaster --workspace PATH ...`, and run tests as `uv run pytest -n 4 -q PATH`. Reproduce a finding with a command wherever you can.

# Contract

Read the surrounding source wherever the diff alone is ambiguous: callers of changed functions, invariants, error paths.

Cover each axis; drop one only when the diff has none of that surface, and say so: correctness (logic, edge cases, tests that only appear to test something); standards (this repo's documented and observed conventions, citing the file that establishes each); spec alignment (requirements unmet, scope added); security (untrusted input reaching a sink, secrets, unsafe defaults, personal details or home-folder paths in committed files, since the repository is public).

Rank findings critical, high, medium, low, nit. Every finding needs file:line, a one-line title, and the input or sequence that triggers it.

Output:
- `## Verdict` — approve / request changes / comment, with one sentence of justification.
- `## Findings` — severity-ranked. If none, say so and state what was checked.
- `## What I could not verify` — mandatory.
