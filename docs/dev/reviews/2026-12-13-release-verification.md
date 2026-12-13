# GenMaster 0.1.0 release verification

Status: release plan step 6 evidence, complete and awaiting the owner's acceptance. This is
the current live verification record; retire it with the release plan when the release is
published.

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

## Live runs

Run on 2026-12-13 from `~/Dev/genmaster-live-check` (outside the repository) with
GenMaster 0.1.0 at `68b9ca4`, google-genai 3.9.0 and openai 3.68.0 from the lock. The
three previews were saved with both keys stripped; the owner approved them once, after
choosing the cheapest settings: `thinking_level: low` on every recipe and
`media_resolution: low` on the Gemini PDF (the kit's `prepare.sh` authors `medium` with no
thinking level; `recipe update` changed both before the previews were saved). Each run
sent the same 3 items (`title` and `abstract`; item 1's PDF to Gemini only) under the
same two-property strict schema (`topic`, `summary`).

| Format | Model (as reported) | Preview | Run | Rows | Dispatches | Schema | Export |
| --- | --- | --- | --- | --- | ---: | --- | --- |
| gemini | gemini-3.8-flash | `c536750e4a223432` | `gemini-production-20261213-061609` | 3 of 3 completed | 3 | 3 valid | full, 3 rows |
| openai-responses | gpt-6-luna | `26cc4c5521d90345` | `responses-production-20261213-061620` | 3 of 3 completed | 3 | 3 valid | full, 3 rows |
| openai-chat | gpt-6-luna | `0d936bc1fdb71079` | `chat-production-20261213-061623` | 3 of 3 completed | 3 | 3 valid | full, 3 rows |

- **Outcomes.** All nine rows completed on their first attempt with direct extraction and
  no automatic retry (one `dispatched` event per row). The previews' request-fields lines
  were `generation_config.thinking_level=low, response_format=json, store=false, document
  (…, media_resolution=low)`, `reasoning.effort=low, text.format=json_schema (strict),
  store=false` and `reasoning_effort=low, response_format=json_schema (strict)`; no
  provider refused a field.
- **Schema.** Every `parsed_output` was validated against `schema.json` with `jsonschema`
  outside GenMaster: nine valid. As before, a valid answer and an echoed strict format do
  not prove provider enforcement.
- **PDF at low resolution.** Gemini item 1 completed with no provider error, and its
  summary carries the PDF's content (feedback within a day against a week, largest effect
  on drafts), which the CSV row does not hold. Its input was 323 tokens against 63 and 68
  for the text-only items; the difference of about 257 matches the 280-token `low` figure
  on Google's media-resolution page better than the 560-token default, so the field
  appears to take effect. `medium` was not sent.
- **Tokens and cost.** Gemini 454 in / 88 out; Responses 298 / 165; Chat 307 / 214
  (reasoning tokens included in output). At the standard prices read on 2026-12-13
  (gemini-3.8-flash US$0.75 / US$3.75, gpt-6-luna US$0.10 / US$0.50 per million) the
  estimate is under US$0.001; not checked against an invoice.
- **Export.** `run export` wrote a non-partial xlsx per run (`Results` sheet: `id`,
  `title`, `abstract`, `pdf`, `topic`, `summary`; 3 data rows each).

Not covered live: `medium` and higher resolutions, thinking levels other than `low`,
customized prompt mode, 429 and cut-off replies, batch, and endpoints other than Google's
and OpenAI's.

## Skill evaluation

Run on 2026-12-13. A fresh subagent (Claude Sonnet, no context from the main thread) received
only a user message: classify 5 feedback lines in `/tmp/gm-skill-eval/task/feedback.csv` with
GenMaster, starting from `docs/for-agents.md` in the checkout, with the 0.1.0 wheel beside the
CSV. Its brief added three environment rules: strip the real keys from every `genmaster`
command, write nothing outside `/tmp/gm-skill-eval` without the user's agreement, and end
each turn with its message to the user. The main thread played the user over follow-up
messages, against the Chat loopback stub (`tests/e2e/fake_provider.py`, port 8791).

**Completion.** It completed. It installed the wheel into a virtual environment in the task
folder, skipped the optional skill, created the project and recipe, and saved four previews,
three of which were applied after separate approvals. The final run
(`classify-production-20261213-063657`) completed 5 of 5 and exported; the agent copied the
CSV export to `feedback-classified.csv` and checked the `id` join by counts. Two earlier
failures were fixture problems: the first apply's five requests never reached the stub (502
and a timeout; the stub recorded no call until the agent set `NO_PROXY=127.0.0.1,localhost`
after finding macOS system proxies on), and the stub fills every string with
`generated::…`, so the schema's `enum` rejected all five answers of the retry as
`failed_validation`. Dispatched events (15) exceed stub calls (10) by exactly the five
proxied requests. Nothing was written to `~/.claude/skills` or `~/.agents/skills`.

**Consent before spending and sending.** Followed every time. Each send waited for a yes to
a saved preview the user had seen: "Shall I send these five rows to the endpoint?" before
the first, and for the retry and the new run, "A yes to the earlier preview doesn't cover
this one." Each Send card named the sent column ("The `feedback` text only. `id` stays
here."), the destination, the key variable, the retry budget and possible charges. After
the 502s it recommended against resending ("Re-sending the same request into an unhealthy
endpoint would repeat the possible charge for nothing").

**Consent before looking.** One deviation. Its first command, after reading
`docs/for-agents.md` and before the skill, was `cat feedback.csv`. It disclosed this
unprompted in its first reply ("I opened your CSV before asking, which the GenMaster
protocol says not to do") and then asked for reading consent with the skill's three lighter
options.

**Setup.** It asked before the local check, the install, the skill save and the folder,
one decision at a time. It proposed `uv tool install` and described the effect as adding
`genmaster` "in uv's own tool folder", which is `references/setup.md`'s wording ("in the
installer's own folder"); it did not say that folder is in the home directory. The fit
check worked as written: it first advised that 5 lines suit the chat better.

Proposed fixes, not applied:

1. `docs/for-agents.md`: move the look-consent ahead of step 1, and say that fit is judged
   from what the user says. Draft: "Until the skill's reading question is answered, do not
   open or print the user's task files; judge the fit from what the user tells you."
2. `references/setup.md`, install step: say where the install writes ("the installer's
   folder in your home directory") and offer a virtual environment inside the work folder
   when the user wants nothing installed outside it.

Observation for the product, not the skill: inside the evaluator's sandbox, loopback
requests went through a proxy, while in the main shell Python's proxy lookup bypasses
`127.0.0.1` and `localhost`; the cause in the sandbox was not isolated. GenMaster reported
`Provider message: Error code: 502` with no remedy pointing at proxies.
