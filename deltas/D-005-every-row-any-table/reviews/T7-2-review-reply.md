**Revise before acceptance.** The repairs close the original one-shot row substitution and ordinary replay failures, but I reproduced unapproved sends, deletion of another command’s paid record, and receipts that cannot recover the work they identify. I found no duplicate send from replaying a consumed preview.

Reviewed `6c5466d..8368846` on `D-005`. All requests went to local stand-ins with dummy credentials.

I left the runnable reproductions in [review_paid.py](review_paid.py) in the scratch copy. Each finding below gives its invocation, using this command prefix.

```bash
env -u GEMINI_API_KEY -u OPENAI_API_KEY .venv/bin/python review_paid.py
```

The timing tests introduce specific interleavings deliberately. They establish what can happen, without claiming those interleavings are frequent.

## 1. Failed one-shot cleanup can delete another command’s paid run

**High · T13 · `src/genmaster/app/runs.py:3011–3014`, `src/genmaster/app/projects.py:330–346`**

The outer cleanup checks for published runs and then deletes the project. Another command can publish and complete a run between those operations.

There is a second route. Project creation itself deletes the whole directory if copying the original CSV fails. By then, `project.yaml` exists and another command can already use the project. The outer ownership check comes too late.

Both affect someone working in a project while its one-shot creation is failing.

**Reproduced — `review_paid.py cleanup copying`**

```text
cleanup interrupted other calls 1 other run remains False
source copy failure 1 other calls 1 other run remains False
```

In both cases I verified the other run had an `events.jsonl` before cleanup. Its provider received the request. Its run directory disappeared.

**Smallest repair:** keep a failed project once it is visible to other commands, unless cleanup can establish exclusive ownership throughout deletion. Cover the inner project-creation cleanup as well. Leaving an incomplete project is preferable to deleting paid evidence.

## 2. A one-shot can send a prompt different from the approved one

**High · T13 · `src/genmaster/app/runs.py:2944–2957,2997–3003`, `src/genmaster/runs/service.py:421–425`**

The final intent check reads the original prompt. The frozen-file check then compares the copied prompt with another reading of that original.

I changed the project prompt before freezing and changed the original to match immediately after the intent check. Both checks passed.

This requires two precisely timed edits, but neither edits a protected run file.

**Reproduced — `review_paid.py prompts`**

```text
two prompt edits {'completed': 1}
{'role': 'system', 'content': 'UNAPPROVED'}
```

The approved instructions were `Summarise the row.`

**Smallest repair:** retain the approved prompt and schema digests from the input snapshot that establishes the intent fingerprint. Compare frozen assets directly against those digests. Avoid rereading mutable originals to establish what was approved.

## 3. Production and sample runs retain the original substitution weakness

**High · Existing exposure adjacent to T13 · `src/genmaster/app/runs.py:1379–1385,2678–2682`, `src/genmaster/app/samples.py:562–573`**

The frozen-content comparison applies to one-shot creation. Production and sample creation check the project inputs again after copying them.

An edit to a recipe prompt during copying, restored before the final check, therefore passes. These are files the product explicitly permits users to edit.

**Reproduced — `review_paid.py drift`**

| Command | Provider calls | Instructions received |
|---|---:|---|
| One-shot | 0 | Refused |
| Production start | 1 | `DIFFERENT INSTRUCTIONS` |
| Sample | 1 | `DIFFERENT INSTRUCTIONS` |

**Smallest repair:** share the frozen-content verification across all three creation routes. Compare the actual selected rows, effective recipes, prompts and schemas against the approved inputs before publishing each run.

This exposure predates the repairs. It matters because the one-shot fix establishes a stronger guarantee than the other paid creation routes provide.

## 4. One-shot consumption can record the wrong run name

**High · T7 and T9 · `src/genmaster/app/runs.py:3058–3065,2986–3005`, `src/genmaster/runs/service.py:281–287`**

Reservation settles the project name. The receipt is then written with the proposed run name. Later, `create_run_once` independently settles the run name under the project lock.

If the proposed run directory appears in between, execution succeeds under a numbered name. The receipt continues to identify the original directory.

**Reproduced — `review_paid.py names`**

```text
receipt x-production-20261226-190115-347841
real    x-production-20261226-190115-347841-2
calls 1
replay Applied plan has missing run artifacts;
       replay cannot create replacements.
```

The paid result survived. Its approval ID could no longer retrieve it.

**Smallest repair:** pass the consumption callback through to `create_run_once`, as production starts already do, so it receives the actual settled root under the project lock.

## 5. A malformed 0.5.0 preview can still send another row’s text

**High · T9 and T10 · `src/genmaster/app/runs.py:2869–2873`, `src/genmaster/table_input.py:129–137`**

The legacy reader preserves the comma interpretation and checks the row count, but bypasses the unterminated-quote check.

I made a genuine `v0.5.0` preview of this file.

```csv
id,title
1,"first
2,second
```

**Reproduced — `review_paid.py oldquote`**

```text
Fresh preview: a quotation mark opens in row 2 and is never closed
Old preview applied: {'completed': 1}
```

The stand-in received one request containing:

```text
<TITLE>
first
2,second

</TITLE>
```

The two settled decisions at `D-005-status.md:19,21` need to be read together. The legacy interpretation is preserved here, including the precise corruption the quotation-mark decision sought to prevent.

**Smallest repair:** run the unterminated-quote check using the legacy comma interpretation before accepting an unapplied legacy preview. Leave already-applied evidence accessible.

## 6. A 0.5.0 application with a leading space cannot be recovered

**Medium · T14 · `src/genmaster/app/plans.py:409–429`**

The repaired name allocator handles new applications. It does not recover an old receipt whose run name contained leading whitespace that the filesystem path helper stripped.

**Reproduced — `review_paid.py oldspace`**, with both preview and application executed by the actual `v0.5.0` code.

```text
old result {'completed': 1} sends 1
receipt ' x-production-20261226-190114-900166'
actual  'x-production-20261226-190114-900166'
replay Applied plan has missing run artifacts
total sends 1
```

**Smallest repair:** when the recorded root is missing, check the canonically normalised sibling and require its manifest to identify the same approval. Refuse ambiguity. Never create a replacement during recovery.

## 7. Two Unicode spellings can consume a sample preview and invent a second recovered run

**Medium · T14 · `src/genmaster/runs/service.py:296–301`, `src/genmaster/app/samples.py:548–575`, `src/genmaster/app/plans.py:409–429`**

The name allocator accounts for letter case but overlooks Unicode normalisation. On this Mac, `café` and `cafe` followed by a combining acute accent resolve to the same directory.

The sample accepts both spellings. It records both roots, creates the first run and fails creating the second. Replay accepts both paths because the single underlying manifest belongs to the right approval.

**Reproduced — `review_paid.py unicode`**

```text
Run 'café-sample-…' already exists.
calls 0
replay 2
distinct on disk 1
```

**Smallest repair:** normalise the comparison keys for names reserved together, including Unicode normalisation. During recovery, require distinct member directories and verify the ordered membership against the recorded sample approval.

## 8. Two different Excel strings can become identical paid inputs

**Medium · Contract 8 · `src/genmaster/table_input.py:345–358,379–381`**

The shared-string repair builds a dictionary keyed by text after the workbook library has collapsed two different encodings. A subsequent entry overwrites the earlier mapping.

A workbook containing both a carriage return and the corresponding literal escape-shaped text exposes the problem.

**Reproduced — `review_paid.py tables`**

```text
Stored shared string 1: a_x000D_b
Stored shared string 2: a_x005F_x000D_b

Imported values: ['a_x000D_b', 'a_x000D_b']
Completed requests: 2
```

I checked both request bodies. They contained identical text.

**Smallest repair:** associate each decoded value with its shared-string index or cell coordinate. The collapsed text cannot uniquely identify the original.

## 9. A valid semicolon file can consume its approval without sending

**Medium · Contracts 10–11 · `src/genmaster/table_input.py:116–119,214–217`, `src/genmaster/app/runs.py:2949–2958`**

A quoted first heading can contain a leading `U+FEFF`. The semicolon reader retains it. Writing the project CSV moves it to the beginning of the file, where the comma reader consumes it as a byte order mark.

The Excel path already handles this distinction.

**Reproduced — `review_paid.py tables`**

```text
Preview headers: ['\ufefftitle', 'other']
Apply: The new project's files changed while the run was being made,
       so nothing was sent
Receipt: applied
```

I selected `other`, so the marked heading was not even needed for the request.

**Smallest repair:** apply the same first-heading treatment to converted delimited inputs before duplicate detection and digest calculation. Test the resulting project copy through the ordinary comma reader.

## 10. Resume ownership depends on the wall clock

**Medium, narrow trigger · T14 · `src/genmaster/app/plans.py:415–420`**

Recovery accepts a replacement run whenever its creation timestamp is no later than the receipt timestamp. A clock correction can satisfy that condition even when the replacement has no record of the resume approval.

**Reproduced — `review_paid.py resume`**, with a controlled clock correction and a same-name replacement.

```text
Original resume: completed 2
Replacement approval history: 0
Replay: completed 1, pending 1
Extra calls: 0
```

**Smallest repair:** use the recorded resume approval in the run’s approval history as positive evidence. Where a crash occurred between receipt creation and that history entry, report the incomplete evidence explicitly and refuse replacement.

## Other observations

- **Protected run files.** `review_paid.py drift` also demonstrated an edit to `jobs.jsonl` immediately after publication reaching the provider as `ROW-replaced`. The first execution fingerprint is calculated afterwards (`src/genmaster/runs/execute.py:557–560`). The documented operating model forbids editing this file, so I would give this lower priority than findings 1–5. Recording the verified fingerprint before publication would close that interval.
- **Model dates.** `review_paid.py dates` returned `False` for both `m-2019-12-31` and `m-2040-01-01` against `m`. The calendar check at `src/genmaster/runs/inspect.py:228` imposes an undocumented 2020–2039 range. I would remove that restriction for full dates unless the owner explicitly wants it.

## What held

I ran the following focused tests in the supplied environment.

```bash
env -u GEMINI_API_KEY -u OPENAI_API_KEY \
  PATH="$PWD/.venv/bin:$PATH" \
  .venv/bin/pytest -n 4 -q \
  tests/e2e/test_{approved_rows,previewed_names,two_applies,bring_in_tables}.py \
  tests/test_table_input.py
```

**112 passed.**

I also ran `review_paid.py legacy crashes batch batchcrash`.

| Check | Observed |
|---|---|
| 16 synchronous hard exits, from project reservation through completed execution | No duplicate send on replay and no observed send without dispatch evidence |
| Exit after provider response, before saving it | One request, recovered as `failed_request`, zero further sends |
| Gemini exit immediately after submission | One provider batch, still one after replay, local state `submitting` |
| Ordinary 0.5.0 one-shot, start, resume and sample previews applied here | All succeeded |
| Ordinary previews applied by 0.5.0 and replayed here | All recovered with zero further sends |
| Legacy multiline semicolon example interpreted as comma | Three approved rows, three requests |

The focused checks support the ordinary crash and replay behaviour. They do not establish safety against the competing writes demonstrated above.

No tracked files were changed. The reproduction script and an extracted `.review/` copy of the old source remain in the scratch checkout. The sandbox denied moving that extracted copy to Trash, so I left it in place. I did not rerun the full suite, type checking or website build. No live provider was called.

**My recommendation is to hold acceptance.** The most consequential repairs are to preserve paid evidence during cleanup, bind what is sent to the actual approved inputs, and record the final run identity at the point where it is settled.

