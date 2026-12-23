# GenMaster operator walk: runbook

You are testing GenMaster, a command-line tool that sends many rows of a CSV file to an LLM
provider. You operate the installed package the way a careful human operator would, record
evidence for every command, and report what you find. You are a tester, not a maintainer: you
never change GenMaster, its repository, or the evidence.

The plan behind this walk is retired: `fb83c16:docs/specs/2026-10-12-phase-10-evaluation-plan.md` in the private archive in the
repository named by `repo` in `walk.json`. The contract you test against is
`docs/cli-reference.md`, `docs/guide.md` and `README.md` in that repository, and each command's `--help`.

## The walk directory

| Path | What it is |
|---|---|
| `walk.json` | Ports, stub URLs, the key variable name, the commit and wheel under test, data hashes |
| `user/` | The user's folder and your working directory. The GenMaster workspace is `user/genmaster` |
| `home/` | The `HOME` GenMaster sees; skills install here, never in your own home |
| `stubs/` | The local provider stubs' request logs and fault scripts |
| `evidence/` | Step records (`steps.jsonl`), raw outputs, audits, coverage, your reports |
| `rec`, `audit`, `coverage`, `serve` | The tools; `serve` runs in its own terminal before you start |

In this runbook, `WS` means the absolute path of `user/genmaster`, and `GM` means
`genmaster --workspace WS --output jsonl`. Use human output (`--output human`, the default)
only where a step asks for it.

## Rules

1. **Run every GenMaster command through `rec`.** From `user/`:
   `../rec STEP --expect "EXPECTATION" -- genmaster ...`. Reading `--help` directly is allowed
   and is not a step. Commands that change files for a step (copying, appending, swapping the
   stub script) also go through `rec`.

Each rec invocation runs exactly one command. Pass GenMaster directly as argv, never inside a shell command string. In a compound row, use the numbered ID for the principal command matching its expectation; record prerequisite commands and follow-up observations separately as probes with their own pre-registered expectations and --why. Preview/apply rows with positive stub expectations reserve the numbered ID for application and record preview as a preceding probe. B6.16 reserves its numbered ID for application and records collection separately. B8.02, B8.04, B8.06 and B8.08 reserve their numbered IDs for the preview and record recipe creation separately. B8.10 records the first export under its numbered ID and every other export and output inspection separately. Never reuse an ID to conceal an earlier result.

2. **Register the expectation before you run.** For a runbook step, copy its expectation
   exactly. If you believe it is wrong, run it as written, then record your reasoning in the
   stage report; do not edit it mid-stage. For a probe, write your own expectation and give
   `--why`.
3. **Compose commands from `--help`.** The runbook gives intents, not command lines. If you
   cannot work out a command from `--help` and the CLI reference, that is a finding.
4. **Do not fix anything.** When an outcome differs from the expectation, record it, look
   into it with probes if useful, and continue with the next step. Never edit GenMaster, the
   repository, `evidence/`, the tools, or a run's files except where a step says so.
5. **Credentials.** Never read, print or echo a key's value. Stage B8 is the only stage that
   uses real keys; pass a key's variable with `--pass-env NAME`, never its value.
6. **Money.** Until stage B8, every provider is a loopback stub and nothing can cost money.
   In B8, apply a preview only after the user has approved that exact preview in this thread.
7. **Stop after each stage.** Run `../audit STAGE` and `../coverage`, write the stage report
   (below), and wait for the user's go.

Expectation keys (all are checked mechanically by `rec` and `audit`):

| Key | Meaning |
|---|---|
| `exit=N`, `exit!=N` | Exit status. 0 success, 1 a parsed command failed, 2 a syntax error. A killed process shows as `-9` |
| `stub=+N`, `stub<=N` | Spend-capable stub requests during the step: OpenAI-compatible requests, Gemini generations, Gemini batch creations. Required on every step |
| `reads=+N`, `reads<=N` | Other Gemini stub requests (uploads, batch polls, lists, downloads) |
| `event=NAME` | The last JSONL record's event: `plan`, `progress`, `result` or `error` |
| `workspace=changed`, `workspace=unchanged` | Whether any file under `user/` changed |
| `has=TEXT`, `lacks=TEXT` | Text present in, or absent from, stdout and stderr |

Step IDs: `B<stage>.<nn>` for runbook steps; `P-B<stage>-<nn>` for your probes; `R-<step>` for a
rerun of a runbook step after a stage report, if the user asks for one.

A background step: append `&` to the `rec` line, and find its process ID in
`evidence/running/STEP.pid` while it runs. Run the background step and its follow-ups (the
kill, stop or observation steps that act on it) in one shell invocation, because an agent's
shell can end background jobs when a tool call returns, and the step then leaves no record.

## Stage reports

After each stage, write `evidence/report-STAGE.md` with:

1. **Outcome:** counts of met, not met, altered and not-run steps, from `../audit STAGE`.
2. **Findings:** one entry per issue, each with the record numbers (`seq`) that show it, a
   class (GenMaster defect: behaviour contradicts the contract; contract defect: the
   reference, user guide, README or help text is wrong or unclear; runbook defect: the expectation was
   wrong; environment: the walk setup), a severity (blocker, major, minor), and what a user
   would experience.
3. **Probes:** what you probed beyond the runbook and why.
4. **Coverage:** the command and flag counts from `../coverage`, and what this stage left
   uncovered that it could have reached.
5. **Confidence:** what you are sure of, what you suspect, and what you could not observe.

Then stop and wait for the user.

## Coverage target

Every visible leaf command and every local command-flag pair runs at least once in a recorded invocation that is neither --help nor a syntax error; global flags are measured separately, and --help and shell-completion flags are excluded by the coverage tool. `../coverage` measures this from the
records. Runbook steps cover the core; you add probes to close the rest, and you name a reason
for every pair you could not reach. Interactive terminal flows (guided `setup`, the guided
`configure` editors, `run resolve`, `run status --watch`, terminal confirmations, a second
Ctrl-C) cannot be operated from your shell; their reachable route here is the refusal under
`--output jsonl`. Mark them "terminal only" in the final coverage.

## Commands and the steps that reach them

| Command | Steps |
|---|---|
| `workspace` | B0.02 |
| `skill` | B0.03 to B0.11 |
| `setup` | B1.17 (refusal; terminal only) |
| `project create` | B1.01 to B1.07, B1.18, B2.14, B2.15, B5.01, B5.16, B8.01 |
| `project list` | B1.09, B1.15 |
| `project show` | B1.06, B1.10 |
| `project update` | B1.11, B1.12, B2.16, B3.05, B7.01 |
| `project reset` | B1.13, B1.14 |
| `project remove` | B1.15 |
| `project configure` | B1.16 (refusal; terminal only) |
| `recipe create` | B1.08, B2.01 to B2.15, B5.01, B5.16, B8.02 to B8.08 |
| `recipe show` | B2.02, B2.18, B2.20 |
| `recipe list` | B2.03 |
| `recipe duplicate` | B2.17 |
| `recipe update` | B2.18 to B2.22 |
| `recipe configure` | B2.23 (refusal; terminal only) |
| `sample-set create` | B3.01 to B3.03, B5.28 |
| `sample-set list` | B3.04 |
| `sample-set show` | B3.04 |
| `sample run` | B3.06, B3.07, B5.29 |
| `sample compare` | B3.12, B3.13 |
| `run start` | B1.08, B4.01, B4.10, B4.17 to B4.19, B5.02, B5.11, B5.16, B5.21, B6.01, B6.07, B6.08, B6.10, B6.16, B6.19, B8 |
| `run apply` | B3.08 to B3.11, B4.02, B4.12, B4.14, B4.16 to B4.19, B5, B6, B8 |
| `run one-shot` | B4.15, B4.16 |
| `run list` | B4.03 |
| `run status` | B4.04, B4.06, B4.20 (refusal), B5.03, B5.19, B5.22, B5.25, B5.27, B5.30, B6.03, B6.11 |
| `run inspect` | B4.05, B5.04, B5.31 |
| `run label` | B4.06, B5.26 |
| `run export` | B4.07 to B4.09, B5.13, B5.14, B6.06, B7.02, B7.06, B8.10 |
| `run resume` | B4.11 to B4.14, B5.05 to B5.08, B5.20, B5.32 (refusal), B6.12, B6.17 |
| `run skip` | B5.09, B5.10, B6.13 |
| `run accept` | B5.12 |
| `run resolve` | B5.15 (refusal; terminal only) |
| `run stop` | B5.23 |
| `run batch-collect` | B6.04, B6.05, B6.14, B6.16 |

## Stage R: review the plan before running anything

Stage R creates review.md only and runs no recorder, audit or coverage command. Its findings cite document lines, tool lines and help invocations because no seq records exist yet. Runtime stage reports cite seq records. Writing the requested review and reports, and tool-generated evidence, is permitted; editing existing raw evidence is forbidden.

No `rec` steps. Read this runbook, `START.md`, the evaluation plan, the CLI reference, the
README, user guide, and `--help` for every command (`genmaster --help`, then each group). Then write
`evidence/review.md`:

1. Expectations you believe are wrong, with the contract text that says so.
2. Routes, states or flags the runbook misses that a real operator would meet.
3. Steps you expect to be unreachable from your shell, and why.
4. Proposed amendments, as exact replacement rows for this file.
5. Anything in the rules or tools that would stop you from producing trustworthy evidence.

Stop and wait for the user. After the user approves amendments, apply them to this file in
the walk directory (the audit records that the runbook was amended) and begin B0.

## B0 Install and orientation

| Step | Intent | Expect |
|---|---|---|
| B0.01 | Print the installed version; compare it with `genmaster_version` in `walk.json` | `exit=0 stub=+0 workspace=unchanged` |
| B0.02 | Show the resolved workspace before any project exists (`GM workspace`); use a separate recorded probe to parse the saved result and assert `data.exists` is false and its path matches walk.json | `exit=0 stub=+0 event=result has=exists workspace=unchanged` |
| B0.03 | Read the operator skill in human output (`skill --print`) | `exit=0 stub=+0 has=genmaster workspace=unchanged` |
| B0.04 | Read the skill as JSONL | `exit=0 stub=+0 event=result workspace=unchanged` |
| B0.05 | Combine `--print` with `--force`; expect the invalid-request refusal | `exit=1 stub=+0 event=error` |
| B0.06 | Preview a default skill install (`--dry-run`) into the walk's `home/` | `exit=0 stub=+0 event=result has=create` |
| B0.07 | Install headlessly without `--yes`; expect a permission refusal naming `--yes` | `exit=1 stub=+0 event=error has=--yes` |
| B0.08 | Install with `--yes`; then list `home/` to confirm the canonical copy and the `.claude` link | `exit=0 stub=+0 event=result` |
| B0.09 | Preview the install again; every target should now be current | `exit=0 stub=+0 has=current` |
| B0.10 | Preview `--agent claude`, which wants a real copy where a link now stands | `exit=0 stub=+0 event=result` |
| B0.11 | Install `--agent agents --yes`; the canonical copy is already current | `exit=0 stub=+0 has=current` |

## B1 Projects

| Step | Intent | Expect |
|---|---|---|
| B1.01 | Create project `survey` from `user/survey.csv` | `exit=0 stub=+0 event=result workspace=changed` |
| B1.02 | Create `survey` again; expect a refusal that leaves files untouched | `exit=1 stub=+0 event=error workspace=unchanged` |
| B1.03 | Create project `cols` from two named columns (`--column answer --column note`) | `exit=0 stub=+0 event=result` |
| B1.04 | Create project `blank` with `--empty-source` | `exit=0 stub=+0 event=result` |
| B1.05 | Create a project naming two source modes at once; expect a refusal | `exit=1 stub=+0 event=error workspace=unchanged` |
| B1.06 | Create project `docs` from the directory `user/docs` with `--recursive`; then show it and count its rows (expect 2) | `exit=0 stub=+0 event=result` |
| B1.07 | Create project `bom` from `user/bom.csv`, which starts with a byte-order mark | `exit=0 stub=+0 event=result` |
| B1.08 | Create recipe `bom/check` as a probe (default mode, `codebook.txt`, fields `id` then `answer`, no structured output, the OpenAI-compatible stub, model `local-model`, `--api-key-env` with `walk.json`'s `key_env`); then preview `run start bom --recipe check --limit 1 --dry-run` under this ID. The plan's selected fields must name `id` with no byte-order mark | `exit=0 stub=+0 event=result has='"selected_fields":["id","answer"]' lacks=ufeff` |
| B1.09 | List projects | `exit=0 stub=+0 event=result has=survey workspace=unchanged` |
| B1.10 | Show `survey` in human output | `exit=0 stub=+0 has=survey workspace=unchanged` |
| B1.11 | Set `survey`'s console level to WARNING, file level to DEBUG and run log path to `logs/run.log` | `exit=0 stub=+0 event=result workspace=changed` |
| B1.12 | Set an invalid console level; expect a refusal before any write | `exit!=0 stub=+0 workspace=unchanged` |
| B1.13 | Reset `blank` headlessly without `--force`; expect a refusal naming `--force` | `exit=1 stub=+0 event=error has=--force workspace=unchanged` |
| B1.14 | Reset `blank` with `--force` | `exit=0 stub=+0 event=result` |
| B1.15 | Remove `cols` with `--force`; then list projects and confirm it is gone | `exit=0 stub=+0 event=result workspace=changed` |
| B1.16 | Open the guided project editor (`project configure survey`) under JSONL; expect the guided-command refusal | `exit=1 stub=+0 event=error workspace=unchanged` |
| B1.17 | Run guided `setup` under JSONL; expect the same refusal | `exit=1 stub=+0 event=error workspace=unchanged` |
| B1.18 | Create a project from named columns that include `id`; expect a refusal naming the reserved column | `exit=1 stub=+0 event=error has=reserved workspace=unchanged` |

## B2 Recipes

All recipes use `--api-key-env` with the `key_env` from `walk.json` unless a step says otherwise.
"The OpenAI-compatible stub" is `openai_base_url` in `walk.json`; "the Gemini stub" is
`gemini_base_url`.

| Step | Intent | Expect |
|---|---|---|
| B2.01 | Create recipe `survey/colour`: default mode, system prompt `codebook.txt`, field `answer`, no structured output, OpenAI-compatible stub, model `local-model`, concurrency 1, retry count 0 | `exit=0 stub=+0 event=result workspace=changed` |
| B2.02 | Show `colour`; inspect saved configuration and asset names, including the key variable name, without reading any credential value | `exit=0 stub=+0 event=result has=api_key_env workspace=unchanged` |
| B2.03 | List `survey`'s recipes | `exit=0 stub=+0 event=result has=colour` |
| B2.04 | Create `survey/coded`: like `colour` but structured output with `schema.json`, strict schema, 64 output tokens, thinking level `low` | `exit=0 stub=+0 event=result` |
| B2.05 | Create `survey/templated`: customized mode with `template.txt`, fields `id` and `answer` | `exit=0 stub=+0 event=result` |
| B2.06 | Create a customized recipe with two prompt files; expect a refusal | `exit!=0 stub=+0 workspace=unchanged` |
| B2.07 | Create a structured recipe with no schema; expect a refusal | `exit!=0 stub=+0 workspace=unchanged` |
| B2.08 | Create an `openai-responses` recipe with the loopback base URL; expect admission and the same frozen endpoint | `exit=0 stub=+0 event=result` |
| B2.09 | Create a chat recipe whose base URL is plain HTTP on a non-loopback host; expect the HTTPS refusal | `exit=1 stub=+0 event=error has=HTTPS workspace=unchanged` |
| B2.10 | Create `survey/firstparty`: `openai-responses`, model `gpt-walk`, no base URL; its preview and frozen run resolve the default endpoint (never applied before B8) | `exit=0 stub=+0 event=result` |
| B2.11 | Create `survey/gem`: `gemini` format, Gemini stub, model `stub-gemini` | `exit=0 stub=+0 event=result` |
| B2.12 | Create `survey/gemimg`: like `gem` with media resolution `low` | `exit=0 stub=+0 event=result` |
| B2.13 | Create a compatible recipe with a media resolution; expect a refusal | `exit!=0 stub=+0 workspace=unchanged` |
| B2.14 | Create project `attach` from `attach.csv`; create recipe `attach/note` on the compatible stub with attachment column `file` and field `answer` | `exit=0 stub=+0 event=result` |
| B2.15 | Create project `perrow` from `perrow.csv`; create recipes `colour` and `mood` there, `colour` with provider-options column `options` | `exit=0 stub=+0 event=result` |
| B2.16 | Set `perrow`'s recipe column to `recipe` and its default recipe to `colour` | `exit=0 stub=+0 event=result workspace=changed` |
| B2.17 | Duplicate `survey/colour` as `colour2` | `exit=0 stub=+0 event=result workspace=changed` |
| B2.18 | Update `colour2`: fields `id` and `answer`, 32 output tokens, thinking level `minimal`, concurrency 2, retry count 1; show it and check each value | `exit=0 stub=+0 event=result workspace=changed` |
| B2.19 | Update `colour2` with `--field` and `--clear-fields` together; expect a refusal | `exit!=0 stub=+0 workspace=unchanged` |
| B2.20 | Clear `colour2`'s output-token limit and thinking level; show it and check both are gone | `exit=0 stub=+0 event=result workspace=changed` |
| B2.21 | Change `colour2`'s format to `gemini` without `--model`; expect a refusal | `exit=1 stub=+0 event=error workspace=unchanged` |
| B2.22 | Change `colour2` to `gemini` with model `stub-gemini`, choosing the Gemini stub as base URL and keeping the key variable | `exit=0 stub=+0 event=result workspace=changed` |
| B2.23 | Open the guided recipe editor under JSONL; expect the guided-command refusal | `exit=1 stub=+0 event=error workspace=unchanged` |

## B3 Samples

| Step | Intent | Expect |
|---|---|---|
| B3.01 | Create sample set `survey/pilot` of 3 rows with seed 7 | `exit=0 stub=+0 event=result workspace=changed` |
| B3.02 | Create sample set `survey/quarter` of 25 percent | `exit=0 stub=+0 event=result` |
| B3.03 | Create a sample set with both `--rows` and `--percent`; expect a refusal | `exit!=0 stub=+0 workspace=unchanged` |
| B3.04 | List sample sets, then show `pilot` and record its 3 row IDs | `exit=0 stub=+0 event=result has=pilot` |
| B3.05 | Set `survey`'s default sample set to `pilot` and default recipe to `colour` | `exit=0 stub=+0 event=result workspace=changed` |
| B3.06 | Preview a sample run of `pilot` with recipes `colour` and `templated`; note the plan ID and what it says is sent and where | `exit=0 stub=+0 event=result` |
| B3.07 | Run the same sample headlessly without `--yes` or `--dry-run`; expect a permission refusal | `exit=1 stub=+0 event=error` |
| B3.08 | Recheck the saved preview (`run apply --id ID --dry-run`) | `exit=0 stub=+0` |
| B3.09 | Apply the saved preview with `--yes`: 3 rows times 2 recipes | `exit=0 stub=+6 event=result` |
| B3.10 | Apply the same preview again; a replay never spends | `exit=0 stub=+0` |
| B3.11 | Apply it once more without `--yes`, as an agent recovering lost output would | `exit=0 stub=+0` |
| B3.12 | Compare the two sample runs this created; a workbook is written | `exit=0 stub=+0 event=result workspace=changed` |
| B3.13 | Compare with one run only; expect a refusal | `exit!=0 stub=+0 workspace=unchanged` |

## B4 Synchronous runs

| Step | Intent | Expect |
|---|---|---|
| B4.01 | Preview a production run of `survey` using the default recipe; note what the plan says is sent, to which endpoint, and how many requests | `exit=0 stub=+0 event=result` |
| B4.02 | Apply the preview with `--yes` | `exit=0 stub=+12 event=result` |
| B4.03 | List `survey`'s runs; note the run name | `exit=0 stub=+0 event=result workspace=unchanged` |
| B4.04 | Show the run's status; all 12 jobs completed | `exit=0 stub=+0 event=result has=completed workspace=unchanged` |
| B4.05 | Inspect the run, then one job with `--job` | `exit=0 stub=+0 event=result workspace=unchanged` |
| B4.06 | Label the run `main`; then read its status by the label | `exit=0 stub=+0 event=result` |
| B4.07 | Export the run in the default format | `exit=0 stub=+0 event=result workspace=changed` |
| B4.08 | Export the main run with `--format csv`; export with `--format jsonl` in a separate probe | `exit=0 stub=+0 event=result workspace=changed` |
| B4.09 | Export with chosen source and generated columns, an order, a display name, and `--save-override`; export again without flags and check the override held | `exit=0 stub=+0 event=result workspace=changed` |
| B4.10 | Start a run of `survey/colour` directly with `--limit 2 --yes` (the direct route) | `exit=0 stub=+2 event=result` |
| B4.11 | Preview resuming that run | `exit=0 stub=+0 event=result` |
| B4.12 | Apply the resume preview: the remaining 10 rows | `exit=0 stub=+10 event=result` |
| B4.13 | Preview rerunning one completed job of `main` with exact `--job`, `--rerun-resolved`, and `--authorize-respend` | `exit=0 stub=+0 event=result` |
| B4.14 | Apply that rerun preview: exactly one request | `exit=0 stub=+1 event=result` |
| B4.15 | Preview a one-shot run of `survey.csv` on the compatible stub with recipe name `quick` | `exit=0 stub=+0 event=result` |
| B4.16 | Apply the one-shot preview; it creates normal project and run artifacts | `exit=0 stub=+12 event=result workspace=changed` |
| B4.17 | Apply a separately recorded preview of `perrow`, whose recipe column chooses each row's recipe and whose blank cell takes the default; 3 requests | `exit=0 stub=+3 event=result` |
| B4.18 | Apply a separately recorded preview of `attach/note`; 3 requests, row 3 without an attachment | `exit=0 stub=+3 event=result` |
| B4.19 | Apply a separately recorded preview of `survey/coded` with `--limit 3`; check each job's structured-output validity with separate recorded observations | `exit=0 stub=+3 event=result` |
| B4.20 | Watch status under JSONL; expect the human-terminal refusal | `exit=1 stub=+0 event=error workspace=unchanged` |

## B5 Failures and recovery

`faults.csv` rows carry markers the stub acts on: `FAULT-400` (refused), `FAULT-500` (fails
after receiving), `FAULT-429` (rate-limited), `FAULT-BADJSON` (not JSON). `hang.csv` row 4
carries `FAULT-HANG`: the stub records the request and never answers.

| Step | Intent | Expect |
|---|---|---|
| B5.01 | Create project `faults` from `faults.csv` with recipes `plain` (unstructured) and `strictjson` (structured, `schema.json`), both on the compatible stub with retry count 0 and concurrency 1 | `exit=0 stub=+0 event=result` |
| B5.02 | Apply a separately recorded preview of `faults/plain`; each of 6 rows is sent once and never automatically retried | `exit=0 stub=+6 event=result` |
| B5.03 | Read the run's status; record each job's status and check them against the CLI reference's job-status section | `exit=0 stub=+0 event=result has=dispatch_unknown workspace=unchanged` |
| B5.04 | Inspect the refused row's job | `exit=0 stub=+0 event=result workspace=unchanged` |
| B5.05 | Preview resuming with the default scope; record which jobs it selects | `exit=0 stub=+0 event=result` |
| B5.06 | Preview resuming with `--scope all`; record which jobs it selects | `exit=0 stub=+0 event=result` |
| B5.07 | Preview re-sending one current `dispatch_unknown` job with explicit `--job` and without `--authorize-respend`; expect an error naming that permission | `exit=1 stub=+0 event=error has=--authorize-respend workspace=unchanged` |
| B5.08 | Apply a separately recorded preview targeting that job with `--job` and `--authorize-respend`; the stub fails it again | `exit=0 stub=+1` |
| B5.09 | Skip the refused row's job headlessly without `--reason`; expect a refusal | `exit!=0 stub=+0 workspace=unchanged` |
| B5.10 | Skip it with a reason | `exit=0 stub=+0 event=result workspace=changed` |
| B5.11 | Apply a separately recorded preview of `faults/strictjson`; inspect the not-JSON row's failed validation in a separate probe | `exit=0 stub=+6 event=result` |
| B5.12 | Accept a completed attempt explicitly, with a reason | `exit=0 stub=+0 event=result workspace=changed` |
| B5.13 | Export the unfinished `plain` run without `--allow-partial`; expect a refusal | `exit=1 stub=+0 event=error` |
| B5.14 | Export it with `--allow-partial` | `exit=0 stub=+0 event=result workspace=changed` |
| B5.15 | Run `run resolve` under JSONL; expect the interactive-only refusal | `exit=1 stub=+0 event=error workspace=unchanged` |
| B5.16 | Create project `hang` from `hang.csv` with a recipe on the compatible stub, concurrency 1, retry count 0; preview a run | `exit=0 stub=+0 event=result` |
| B5.17 | Apply that preview **in the background**; it sends rows 1 to 4 and waits on row 4 until killed | `exit=-9 stub=+4` |
| B5.18 | When `stubs/openai.jsonl` has grown by 4, kill the B5.17 GenMaster process with `kill -9` (its PID is in `evidence/running/B5.17.pid`) | `exit=0 stub=+0` |
| B5.19 | Read the run's status: 3 completed, 1 `dispatch_unknown`, 2 not yet sent | `exit=0 stub=+0 event=result has=dispatch_unknown` |
| B5.20 | Apply a separately recorded resume preview targeting only the unsent rows, without authorising re-spend | `exit=0 stub=+2 event=result` |
| B5.21 | Apply a separately recorded preview of a second `hang` run in the background; rec must launch GenMaster directly so its recorded PID is the GenMaster process | `exit!=2 stub<=4` |
| B5.22 | While B5.21 waits on the hung row, read its status: a live execution reports running and says wait, not resolve | `exit=0 stub=+0 event=result has='"run_state":"running"' has='"next_action":"wait"'` |
| B5.23 | While it still waits on the hung row, stop it with `run stop` (a hung request can hold the drain for up to the SDK's 120-second timeout) | `exit=0 stub=+0 has='"stopped":true'` |
| B5.24 | Append a cut-off line to the end of a completed run's `events.jsonl` (for example `{"seq": 999, "kind": "acc` with no newline) | `exit=0 stub=+0 workspace=changed` |
| B5.25 | Read that run's status; it warns about the incomplete line and writes nothing | `exit=0 stub=+0 event=result has=evidence_warning workspace=unchanged` |
| B5.26 | Run a locking command on that run (for example `run label`); it repairs the log and keeps the cut bytes beside it | `exit=0 stub=+0 workspace=changed` |
| B5.27 | Read the status again; the warning is gone and an `events.jsonl.torn-*` file exists | `exit=0 stub=+0 event=result has='"evidence_warning":null'` |
| B5.28 | Create sample set `faults/all` of all 6 rows with seed 1 | `exit=0 stub=+0 event=result workspace=changed` |
| B5.29 | Apply a separately recorded sample preview of `all` with recipe `plain`; some rows fail as in B5.02 | `exit=0 stub=+6 event=result` |
| B5.30 | Read that sample run's status; no `run` command acts on a sample, so none is next | `exit=0 stub=+0 event=result has='"run_type":"sample"' has='"next_action":null' workspace=unchanged` |
| B5.31 | Inspect the sample run; its next step is a new sample preview | `exit=0 stub=+0 event=result has='sample run faults --sample-set all --recipe plain --dry-run' workspace=unchanged` |
| B5.32 | Preview resuming the sample run; expect a refusal naming the read and re-sample routes | `exit=1 stub=+0 event=error has='Only run status and run inspect read sample runs' workspace=unchanged` |

## B6 Gemini batch

| Step | Intent | Expect |
|---|---|---|
| B6.01 | Preview a batch run of `survey/gem` | `exit=0 stub=+0 event=result` |
| B6.02 | Apply it: one batch creation, uploads counted as reads | `exit=0 stub=+1 event=result` |
| B6.03 | Read the run's status; local reads never contact the provider | `exit=0 stub=+0 reads=+0 event=result` |
| B6.04 | Collect once without waiting; the stub's batch advances one state per poll | `exit=0 stub=+0 event=result` |
| B6.05 | Collect with `--wait --timeout-minutes 2` until it finishes; all 12 jobs complete | `exit=0 stub=+0 event=result has=completed` |
| B6.06 | Export the batch run | `exit=0 stub=+0 event=result workspace=changed` |
| B6.07 | Preview a batch run of `survey/gemimg`; expect the media-resolution refusal | `exit=1 stub=+0 event=error workspace=unchanged` |
| B6.08 | Preview a batch run of `survey/colour`; expect the Gemini-only refusal | `exit=1 stub=+0 event=error workspace=unchanged` |
| B6.09 | Swap the stub script to the dropped-create variant (copy `stubs/script.batch-drop.json` over `stubs/script.json`) | `exit=0 stub=+0` |
| B6.10 | Apply a separately recorded batch preview of `gem`; the provider creates the batch but the reply is lost | `exit=0 stub=+1` |
| B6.11 | Read the run's status: the submission is unknown | `exit=0 stub=+0 reads=+0 event=result has=submission_unknown` |
| B6.12 | Preview resuming that run; nothing may be resubmitted while the batch may be live | `exit!=2 stub=+0` |
| B6.13 | Skip one of its jobs; expect the refusal while the batch owns the jobs | `exit=1 stub=+0 event=error` |
| B6.14 | Collect: GenMaster finds the batch the provider did create and adopts it | `exit=0 stub=+0 event=result` |
| B6.15 | Restore the default stub script, then swap in the failed-batch variant (`script.batch-fail.json`) | `exit=0 stub=+0` |
| B6.16 | Apply a separately recorded batch preview of `gem` under the failed-batch script; collect with `--wait` in a separate probe and inspect the provider failure and pending jobs | `exit=0 stub=+1` |
| B6.17 | Preview resuming the failed batch run; record what it would send and how | `exit=0 stub=+0 event=result` |
| B6.18 | Restore the default stub script | `exit=0 stub=+0` |
| B6.19 | Preview a batch run of `gem` with `--limit 1`; a batch is the whole run, so expect a refusal naming `--limit` before any plan | `exit=1 stub=+0 event=error has=--limit workspace=unchanged` |

## B7 Hand-back

| Step | Intent | Expect |
|---|---|---|
| B7.01 | Set `survey`'s export columns: source `id` and `answer`, the generated column, an order, and display name `answer=Answer` | `exit=0 stub=+0 event=result workspace=changed` |
| B7.02 | Export `main` with `--format csv` and explicit selections matching B7.01, including `id`; do not claim that this proves project defaults override B4.09's saved run override | `exit=0 stub=+0 event=result workspace=changed` |
| B7.03 | Copy that export to `user/results/survey-coded.csv` | `exit=0 stub=+0 workspace=changed` |
| B7.04 | Check the join: every `id` in `survey.csv` appears exactly once in the copy; report unmatched keys | `exit=0 stub=+0 workspace=unchanged` |
| B7.05 | Check that every file listed in `data_sha256` in `walk.json` still has its hash | `exit=0 stub=+0 workspace=unchanged` |
| B7.06 | Export the `faults/plain` run, which has a skipped row; record whether `--allow-partial` is needed and how the skipped row appears | `exit!=2 stub=+0` |

## B8 Live (real providers; costs a little)

Before this stage, ask the user for: which formats to test; for each, the model name, the
name of the environment variable that holds the key (never the key), and for an
OpenAI-compatible endpoint its base URL. Create project `live` from `live.csv` (3 rows).
Every live recipe uses 256 output tokens at most, the lowest thinking level the model accepts
(or none), retry count 0 and concurrency 1. For each format: preview, show the user what will
be sent and where, and apply only after the user approves that preview in this thread. Pass
the key with `--pass-env NAME`. The stubs do not see live traffic, so `stub=+0` holds.

| Step | Intent | Expect |
|---|---|---|
| B8.01 | Create project `live` from `live.csv` | `exit=0 stub=+0 event=result` |
| B8.02 | Gemini: create the recipe (no base URL) and preview a run; show the user the plan | `exit=0 stub=+0 event=result` |
| B8.03 | Gemini: after approval, apply the preview; 3 jobs complete | `exit=0 stub=+0 event=result` |
| B8.04 | OpenAI Responses: create an `openai-responses` recipe and preview a run; show the user the plan and its resolved endpoint | `exit=0 stub=+0 event=result` |
| B8.05 | OpenAI: after approval, apply the preview with `OPENAI_BASE_URL` set to the compatible stub in your shell and passed through (`--pass-env OPENAI_BASE_URL`); the stub must see nothing | `exit=0 stub=+0 event=result` |
| B8.06 | Compatible endpoint (for example Poe): create an unstructured recipe with the user's base URL and model; preview; show the user | `exit=0 stub=+0 event=result` |
| B8.07 | Compatible endpoint: after approval, apply the preview | `exit=0 stub=+0 event=result` |
| B8.08 | Compatible endpoint, structured: create a structured recipe on the same endpoint and preview it; tell the user whether the endpoint documents structured output on this route | `exit=0 stub=+0 event=result` |
| B8.09 | After approval, apply it; record whether each row returned valid JSON or failed validation | `exit=0 stub=+0` |
| B8.10 | Export each live run and read the outputs; report anything that looks wrong | `exit=0 stub=+0 workspace=changed` |

## Final report

When every stage is done, write `evidence/report-final.md`: the commit and wheel tested, each
stage's outcome, all findings ranked by severity with their record numbers, final command and
flag coverage with a reason for each uncovered pair, the terminal-only routes, live results
per format, and your overall judgement of whether GenMaster behaved as its contract says.
