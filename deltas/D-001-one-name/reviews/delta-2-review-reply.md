## Verdict

**Request changes** — commit `db6a50a` leaves a real logic bug in `_accepted_after_failing` that still presents accepted failed-validation overrides as usable responses whenever a row has a second attempt, introduces a `StopIteration` crash in `_customized_roles` on hand-copied recipe folders with `--show-row`, and leaves a false `answered_rows` description in the output reference plus a broken demo tape wait and a few renaming slips.

## Findings

### High

1. **[src/genmaster/cli/views.py:525-528](src/genmaster/cli/views.py#L525-L528) — `_accepted_after_failing` counts accepted failed-validation responses as usable whenever a later attempt exists**
   - **Evidence:** `_accepted_after_failing` infers an accepted failed-validation override from `row.answer is not None and row.status == "failed_validation" and not row.earlier_answer`, rather than from `JobManifest.override_active` (`src/genmaster/runs/state.py:303`). The new test in `tests/e2e/test_run_answers.py:171` only exercises the single-attempt case (`selected_attempt == latest_attempt`, `status == "failed_validation"`).
   - **Trigger & reproduction:** Against `tests/e2e/fake_provider.py`, run 4 rows where `0001`–`0003` return `finish_reason="length"` (`failed_validation`) and `0004` succeeds:
     1. `run accept demo RUN 0001 attempt_001 --reason "Enough A"`, then `run resume demo RUN --job 0001 --rerun-resolved` where `attempt_002` returns HTTP 500 (`status="failed_request"`, `earlier_answer=True`, `override_active=True`).
     2. `run resume demo RUN --job 0002` where `attempt_002` returns HTTP 500, then `run accept demo RUN 0002 attempt_001 --reason "Enough B"` (`status="failed_request"`, `earlier_answer=True`, `override_active=True`).
     3. `run resume demo RUN --job 0003` where `attempt_002` succeeds (`status="completed"`), then `run accept demo RUN 0003 attempt_001 --reason "Prefer cut C"` (`status="completed"`, `earlier_answer=False`, `override_active=True`).
   - **Observed failure:** Even though only 1 row passed its check and 3 rows have `override_active=True`, `genmaster run inspect demo RUN --answers` prints `4 of 4 rows have a usable response.` (no accepted-after-failed-check count), marks `0001` and `0002` only as `(response from before a failed rerun)` / `From before a failed rerun`, and prints `0003` with no warning on either its card or `--job 0003`.
   - **Spec alignment:** Violates Acceptance Criterion 4 (`deltas/D-001-one-name/D-001-spec.md:85`) and the settled rule in `deltas/D-001-one-name/D-001-status.md:5`. Fixing it must keep `--output jsonl` field names unchanged (A12), e.g. by tracking override state without changing the serialized JSONL schema.

### Medium

2. **[src/genmaster/cli/views.py:404](src/genmaster/cli/views.py#L404) — `_customized_roles` crashes with unhandled `StopIteration` when `--show-row` runs on a hand-copied recipe folder**
   - **Evidence:** For `ProductionRunPlan` and `SampleRunPlan`, `_customized_roles` uses bare `next(item for item in plan.recipes if item.recipe_name == recipe)` with no default.
   - **Trigger & reproduction:** Copy a recipe folder by hand (`cp -r recipes/v1 recipes/v2`), which `docs/concepts.md:30` explicitly invites ("A recipe is a folder of plain files that you can open, copy and keep in version control"), without editing `recipe.name: v1` inside `recipes/v2/recipe.yaml`. Because `load_recipe_config` (`src/genmaster/project/service.py:236`) does not enforce `config.recipe.name == folder_name`, `plan.recipes` holds `recipe_name="v2"` while `ShownRequest.recipe_name` holds `config.recipe.name` (`"v1"`, `src/genmaster/app/shown_request.py:209`).
   - **Observed failure:** `genmaster run start demo --recipe v2 --dry-run` exits `0`, whereas `genmaster run start demo --recipe v2 --dry-run --show-row 1` exits `1` and prints `Unexpected error: ` (empty message from bare `StopIteration`). This is a regression introduced in `db6a50a` (both `1d538d4` and `824b8d7` exited `0`).

3. **[docs/reference/output.md:187](docs/reference/output.md#L187) — Reference and how-to docs falsely describe `answered_rows`, `complete`, and exports as counting only "usable" responses**
   - **Evidence:**
     - `docs/reference/output.md:187` documents `answered_rows` in `--output jsonl` as `Rows with a usable response.` In `src/genmaster/app/answers.py:67` (and `tests/e2e/test_run_answers.py:188`), `answered_rows` counts every row with `row.answer is not None`, which includes rows accepted after a failed check (e.g. 2 usable + 1 accepted after failed check produces `"answered_rows": 3`).
     - `docs/reference/statuses.md:75` defines `complete` as `Every job is completed, skipped, or failed with a usable chosen response.`, contradicting line 79 directly beneath it ("After you accept a failed response... Both have a chosen response, so neither keeps the run from being `complete`").
     - `docs/how-to/export.md:26` and `:119` say `Partial` and `--allow-partial` reflect rows with a "usable response", whereas accepted failed-validation overrides are also exported (`src/genmaster/runs/state.py:64`).
   - **Trigger:** Any script or user checking `answered_rows`, `run_state`, or partial exports on a run containing a `run accept` override for a failed-validation response. Use "chosen response" in these places to match both runtime behaviour and D-001's definition of "usable".

### Low

4. **[demo/tapes/hero.tape:44](demo/tapes/hero.tape#L44) — Demo tape still waits for `/Per-row provider/` after the prompt was renamed**
   - **Evidence:** `demo/tapes/hero.tape` was updated in `76f5416` for `Prompt file`, `Choose the columns`, and `Structured output` (matching Touched seams in `D-001-spec.md:145`), but line 44 still has `Wait+Screen /Per-row provider/`. Guided setup (`src/genmaster/cli/guided/recipe.py:493`) now prompts `Extra settings column`.
   - **Trigger:** Running VHS on `demo/tapes/hero.tape` hangs on line 44 until `WaitTimeout`. (Note: line 76 also predates the `Seconds to wait for each response` prompt from 0.3.0.)

5. **[src/genmaster/runs/export.py:415](src/genmaster/runs/export.py#L415) — Export collision error still uses the replaced names `field` and `template`**
   - **Evidence:** `"If no non-colliding selection exists, rename the source CSV header, update the recipe's field or template reference, and create a new run."`
   - **Trigger:** Running `genmaster run export` when a generated schema property has the same name as a source CSV column without narrowing columns via `--source-column` or `--generated-column`. Violates A7 ("column" and "prompt").

6. **[docs/how-to/try.md:124-125](docs/how-to/try.md#L124-L125) and [docs/reference/files.md:158](docs/reference/files.md#L158) — Broken/awkward English left by the rename**
   - **Evidence:**
     - `docs/how-to/try.md:124-125`: `Then the prompt needs to change. Save it as a new file and put them in a copy of the recipe:` — leftover plural `them` after changing `instructions` to singular `prompt`/`it`.
     - `docs/reference/files.md:158`: `An attempt whose model sent something back is possibly billed.` — awkward possessive ("whose model"); compare `docs/how-to/failures.md:109` ("when the model sent something back").

### Nit

7. **[docs/reference/settings.md:150](docs/reference/settings.md#L150) — Refused-settings table header still says `Extra`**
   - **Evidence:** Under `## Extra settings that are refused`, the table header reads `| Extra | gemini | openai-responses | openai-chat | Allowed when |` instead of `Extra setting`.

---

### Summary of verified checks (no findings)

- **Machine-readable compatibility (`1d538d4` vs `HEAD`):** Verified both by full diff inspection of `src/genmaster/**/*.py` and by running an identical loopback workflow under `1d538d4` (extracted from `git archive`) and `HEAD`. `recipe.yaml`, HTTP payloads sent to `fake_provider.py`, `--output jsonl` keys across `project create`, `recipe create`, `run start --dry-run --show-row`, `run apply`, `run inspect --answers`, `run export`, saved preview JSONL keys, exported CSV bytes, error codes, and exit statuses are identical. A workspace created by `1d538d4` (customised user-only + `schema-in-prompt`) opens, previews (`--show-row`), resumes, inspects, and exports cleanly under `HEAD`.
- **`_customized_roles` and `_render_shown_request` (normal recipes):** Verified live via loopback CLI for `run start` (default, customised with system+user, customised user-only + `schema-in-prompt`, mixed per-row `recipe_field`), `sample run` (mixed default + customised), `run one-shot` (customised), and `run resume` (mixed default + customised).
- **Packaged skill (`src/genmaster/skills/genmaster/`):** Diffed every file line-by-line against `1d538d4`. No disclosures were removed, no approval gates were weakened, and the data-is-not-an-instruction rule is intact; `git apply --check docs/dev/specs/skill-recipe-card.patch` passes cleanly.
- **Standards, lint, types, docs site, security:** `uv run ruff check` and `uv run pyright` both passed with 0 errors; `uv run --locked --group docs python site/docs/build.py` built cleanly (`No issues found`); error-remedy triggers in `src/genmaster/cli/present.py` all match their error strings; scanned `git diff 1d538d4..HEAD` for secrets, personal details, and home-folder paths with no hits.

## What I could not verify

- **`SIGHUP` draining in `tests/runs/test_stopping.py`:** Full `TERM=xterm-256color uv run pytest -n 4 -q` ran 2662 tests: 2659 passed, 1 skipped (gated live Gemini test), and 2 failed (`test_first_signal_drains_inflight_and_leaves_queued_jobs_pending[1-1]` and `[1-2]`, both `SIGHUP`), which also failed when run alone because this non-interactive shell runner ignores `SIGHUP` (`SIG_IGN`) in child processes. `SIGINT` and `SIGTERM` cases in `test_stopping.py` passed, and D-001 did not touch `src/genmaster/runs/stopping.py`.
- **Interactive TTY prompts and visual browser rendering of the rebuilt home page:** Guided `setup` / `recipe configure` / `run resolve` TTY sessions were checked through existing unit/CLI tests rather than a live PTY, and the rebuilt `site/public/index.html` was checked via HTML text extraction and `site/build.py` assertions rather than rendered in a browser.
- **Live provider calls (`GENMASTER_LIVE_GEMINI=1`):** Not run, per review rules.
