# GenMaster 0.1.0 release verification

Status: open until the owner's live runs and skill evaluation are recorded below (release plan
step 6). Replaces `2026-10-19-provider-surface-live-gate.md` once complete; retire both with
the release plan when the release is published.

Tree: `main` at `41f4838`, version 0.1.0.

## Suites

- Local full parallel suite (`uv run pytest -n auto -q`, real keys stripped): 2387 passed,
  1 skipped on Python 3.14.0 (macOS); 2386 passed, 1 skipped on 3.12 and 3.15 with the
  committed lock before the PDF-resolution test was added.
- GitHub Actions run 49003586795 on `41f4838`: lint (ruff, pyright), the suite on Python
  3.12, 3.13, 3.14 and 3.15 with the lock, and the fresh-resolution job, all green.
- The first CI run failed one test on Linux Python 3.14 only: the dry-run card rendered at 80
  columns despite `COLUMNS=200`, wrapping the request-fields row. The test now supplies its own
  200-column console (`41f4838`); at 80 columns it fails as CI did.

## Release review (maintenance-concerns.md)

Every value in "Defaults and tunable behaviour" and "Stable and persisted contracts" was read
against its owning code on 2026-12-13 and matches: default `gemini` / `gemini-3.8-flash`;
concurrency 5 and retry count 3; Gemini SDK timeout 120,000 ms and OpenAI 120 s; Gemini file
poll 1 s within 120 s; batch poll 30 s with a 300 s backoff cap; retry base 1 s capped at
30 s; lock wait 10 s polling 0.05 s; watch refresh 2 per second with 1 s reloads; stop
release check 0.1 s; parameter contract 4, storage format 1, saved-plan format 1, JSONL
`genmaster/v3`. The "Documentation ownership" row named the removed conversion runbook and
is corrected.

Volatile provider facts, from Google's models page (aistudio.google.com/docs/models, read
2026-12-13): `gemini-3.8-flash` is listed as stable. `gemini-2.5-flash` is deprecated and
its API requests are routed to `gemini-3.5-flash-lite`, so a recipe naming it is served by a
different model rather than refused; `run inspect --job` shows the served model. The Gemini
2.5 access explanation in `cli/present.py` still matches the page's "access is limited to
users who used 2.5 models in the past". OpenAI's models page lists `gpt-6-luna` with
Responses, Chat Completions and structured outputs.

## Distributions

`uv build` produces `genmaster-0.1.0-py3-none-any.whl` and `genmaster-0.1.0.tar.gz`; the
sdist holds `src/`, `README.md`, `LICENSE` and metadata only. `twine check` passes both. A
scan of both and of every tracked file for home paths, the owner's email and key-shaped
strings found nothing. The wheel installs into a clean Python 3.12 environment with fresh
dependencies (google-genai 3.9.0, openai 3.68.0); `genmaster --version` and the printed
skill's `genmaster-version` read 0.1.0.

## Live runs (owner)

Pending. Kit outside the repository at `~/Dev/genmaster-live-check` (`LIVE-RUN.md`): one
3-item run per API format, with a PDF attachment at `media_resolution: medium` on Gemini.
`prepare.sh` was checked without keys: it authors the recipes and saves three previews.

## Skill evaluation (owner)

Pending.
