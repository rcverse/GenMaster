**Yes. I reproduced unapproved sends and the loss of a paid run’s record. I found no duplicate send from applying the same preview twice. I recommend holding acceptance.**

I reviewed `8368846..d119431` on `D-005`, concentrating on T15. All requests went to the local stand-ins with dummy credentials.

The runnable reproductions are in `review_t15.py` in the scratch checkout. Each command below uses this prefix.

```bash
export PATH="$PWD/.venv/bin:$PATH"
env -u GEMINI_API_KEY -u OPENAI_API_KEY .venv/bin/python review_t15.py
```

The timing probes deliberately arrange particular interleavings. They establish that the failures are possible, without establishing their frequency.

## 1. One-shot can send different rows, instructions or a schema

**High · T15 · `src/genmaster/app/runs.py:2572–2580,2815–2819,2986–2991` and `src/genmaster/table_input.py:130–138`**

The private copy and the approval fingerprint come from separate reads of the original files. A comma CSV is also read separately to obtain its rows and its original bytes.

I changed each file during the read that supplies the private copy, then restored it immediately. Every subsequent approval check passed.

**Reproduced — `review_t15.py drift`**

| Approved | Stand-in received | Completed |
|---|---|---:|
| `ROW-approved` | `ROW-OTHER` | 1 |
| `Summarise the row.` | `UNAPPROVED` | 1 |
| Required schema property `approved` | Required property `OTHER` | 1 |

This affects one-shot users whose files change and revert during application. The timing is narrow, but the consequence is an unapproved data transfer. The new tests change the files after the vulnerable reads.

**Smallest repair.** Read each input into an immutable snapshot once. Derive the fingerprint, parsed table and private files from that snapshot. Retain the separate check for subsequent changes to the originals.

## 2. A legitimate recipe asset can escape approval entirely

**High · Existing exposure in the check T15 relies on · `src/genmaster/runs/service.py:193–201,356–359,420`**

The creation fingerprint excludes every file named `recipe.yaml`, including files below the recipe directory.

I configured a supported relative prompt path, `instructions/recipe.yaml`, saved a preview, then edited that prompt. Both production and sample application accepted it.

**Reproduced — `review_t15.py nested`**

```text
start applied ['UNAPPROVED', '<TITLE>\nROW-approved\n</TITLE>']
sample applied ['UNAPPROVED', '<TITLE>\nROW-approved\n</TITLE>']
```

The filename is unusual. No race, protected-file edit or manipulation of the approval record is required.

**Smallest repair.** Exclude the specific top-level configuration file by path. Include every asset the recipe actually uses.

## 3. A linked recipe configuration remains mutable inside the private copy

**High · T15 · `src/genmaster/runs/service.py:342–343,356–365`**

The recipe tree is copied with `symlinks=True`. An absolute link from `recipe.yaml` to another file inside the same recipe continues to point at the original project.

I changed the target after the private copy had passed its approval check. The run froze the changed model.

**Reproduced — `review_t15.py links`**

```text
start approved stub applied ['OTHER']
sample approved stub applied ['OTHER']
```

This affects people maintaining recipes through symbolic links. It requires a changing configuration during application, but only one edit.

**Smallest repair.** Resolve and validate recipe files against the original project boundary, then materialise the permitted contents as regular files in the private copy. Check and freeze those files.

## 4. A replacement run can receive requests under another run’s approval

**High · Existing exposure adjacent to T15 · `src/genmaster/app/runs.py:2671–2708,1363–1379` and `src/genmaster/app/projects.py:467–477`**

Production creation releases the project lock before execution acquires the run lock. Execution subsequently trusts the directory name.

I paused the first command after publication, reset the project through the CLI, and created a replacement run with the same name. The replacement contained different rows and had approval to send only its first row. I then let the original command continue.

**Reproduced — `review_t15.py replace_run`**

```text
Replacement sent ROW-pilot
Original command sent ROW-PRIVATE
Original result {'completed': 2}
Replay: that run belongs to another preview
```

The replay check correctly identified the wrong owner, after the request had already gone out.

This requires competing commands, an explicit reset and a name collision. It is unlikely in ordinary interactive use. I controlled the timestamp to reproduce the collision.

**Smallest repair.** Check the published run’s approval identity under the run lock before preparing or dispatching requests. Coordinate reset and removal with creation and execution so they cannot replace a run during that transition.

## 5. Failed project creation can delete another command’s paid evidence

**High · `src/genmaster/app/projects.py:330–345` and `src/genmaster/project/service.py:112–129`**

T15 protects one-shot creation by making its project privately. Ordinary `project create` remains exposed.

The scaffold publishes `project.yaml` before the original comma bytes are written. Another command can use that project. If the final write fails, cleanup recursively deletes the entire project.

I allowed another command to create a recipe and complete a run during that interval. I verified its `events.jsonl` existed, then injected an ordinary write failure.

**Reproduced — `review_t15.py cleanup`**

```text
create exit 1 calls 1 paid run left False
```

The trigger is uncommon because it needs both concurrent use and a write failure. The consequence is permanent loss of paid evidence.

**Smallest repair.** Write the original comma bytes during scaffolding, before publishing `project.yaml`. Ensure failure cleanup cannot remove a project that another command has begun using.

## 6. Resume recovery can say nothing was sent while the request is about to go out

**Medium · T15 · `src/genmaster/app/plans.py:423–431` and `src/genmaster/app/runs.py:3864–3866`**

The application receipt is written before the resume approval enters the run’s history. A concurrent lookup in that interval sees the receipt and the existing run, but no matching history entry.

It concludes that nothing was sent and recommends another preview.

**Reproduced — `review_t15.py concurrent_resume`**

```text
Second command: that run has no record of it, so nothing was
sent there for it. Preview again with --dry-run.
First command: {'completed': 2}
Total sends: 2
```

Those two sends were the original pilot and its intended resume. The second command sent nothing itself. Its incorrect advice could prompt another approval.

This is a narrow race for scripts or agents checking an application whose output appears lost.

**Smallest repair.** When the matching history entry is absent, wait for the active mutation to finish and reread the evidence. If ownership remains unconfirmed, report incomplete evidence without asserting that nothing was sent.

## 7. Some unchanged projects consume their approval and fail before sending

**Medium · T15 · `src/genmaster/runs/service.py:334–343`**

The private copy requires write access inside `inputs/`. It also preserves absolute links to prompt files, which the subsequent containment check rejects even when they originally pointed inside their own recipe.

Both projects passed preview.

**Reproduced — `review_t15.py refuse`**

```text
start same internal link Paths must stay inside recipe assets.
sample same internal link Paths must stay inside recipe assets.
read-only inputs 1 [Errno 13] Permission denied
```

All three receipts contained `previewed` and `applied`. All three sent zero requests.

This affects deliberately read-only source folders and linked recipe assets. It needs no concurrent changes.

**Smallest repair.** Use an appropriate private staging location that does not require modifying the source directory. Materialise validated internal links as described in finding 3. Establish that the snapshot is usable before consuming the approval.

## 8. Two distinct Excel strings can still become identical requests

**Medium · Contract 8 · `src/genmaster/table_input.py:192–195,350–364,385–387`**

The coordinate-based repair works for the previous review’s carriage-return example. Its activation still depends on finding `_x` in the text returned by the workbook library.

The installed library removes `x005F_` from shared strings. It can therefore remove the very marker that would trigger the repair.

I constructed a workbook holding the typed literal `a_x005F_b` and the separate text `a_b`.

**Reproduced — `review_t15.py excel`**

```text
Expected: a_x005F_b, a_b
Imported: a_b, a_b
Sent:     a_b, a_b
```

Escape-shaped text is unusual in ordinary prose, but plausible in identifiers, technical documents and source code.

**Smallest repair.** Determine whether decoding is needed from the original shared-string XML. Avoid relying on the library’s already transformed values to decide whether to inspect it.

## 9. Recovery still invents a second member of an old sample

**Medium · T15 and contract 14 · `src/genmaster/app/plans.py:414–440`**

The repaired allocator correctly creates distinct directories for equivalent Unicode spellings. Recovery continues to accept two recorded paths that identify the same physical directory, provided its approval ID matches.

I used the actual `v0.5.0` source to make the affected sample receipt on this Mac.

**Reproduced — `review_t15.py legacy`**

```text
Old preview applied here: roots 2, distinct 2
Old application replayed here: roots 2, distinct 1
Additional replay calls: 0
```

This affects existing interrupted samples with aliasing names. The trigger is rare, and the consequence is inaccurate recovery rather than additional spending.

**Smallest repair.** Require distinct directory identities for the members of a recovered sample and check their ordered membership against the approval. Report incomplete evidence when either check fails.

## 10. A hard exit can leave complete row data visible to Git

**Medium · `src/genmaster/runs/service.py:400–402,454–457`, `src/genmaster/app/runs.py:2940–2946` and `src/genmaster/project/service.py:722–731`**

The private input copy is covered by the workspace’s ignore rules. The staging directory containing the finished run is created beside `inputs/` and `runs/`, outside those rules. One-shot also leaves raw prompt copies in its temporary workspace after an abrupt exit.

**Reproduced — `review_t15.py crashes`**

```text
shot 455  applied 0 replay+ 0  temp 3 unignored jobs 1
start 455 applied 0 replay+ 0  temp 2 unignored jobs 1
```

`git status --short --untracked-files=all` listed both abandoned `jobs.jsonl` files. They contained the source rows.

This needs a hard exit during staging. Accidental publication would additionally require someone to commit the leftovers. It contradicts the documented protection for workspace data.

**Smallest repair.** Stage beneath an already ignored directory on the same filesystem, or provide local ignore protection for temporary work before writing sensitive content. Account for existing workspaces whose `.gitignore` GenMaster preserves.

## What held

I ran the focused checks in the supplied environment.

```bash
env -u GEMINI_API_KEY -u OPENAI_API_KEY -u GENMASTER_LIVE_GEMINI \
  PATH="$PWD/.venv/bin:$PATH" \
  .venv/bin/pytest -n 4 -q \
  tests/e2e/test_{approved_rows,previewed_names,two_applies,bring_in_tables,batch_outcomes}.py \
  tests/test_table_input.py tests/runs/test_provider_reports.py
```

**179 passed.**

I also ran `review_t15.py concurrency crashes legacy`.

| Check | Observed |
|---|---|
| Two simultaneous applications of one approval, across one-shot, production, sample and resume | One execution and one reuse on each route |
| 35 hard exits across creation, publication, execution, resume and batch submission | No additional request on replay |
| Exit after the synchronous provider returned, before saving its response | One request, recovered as `failed_request` |
| Exit immediately after Gemini batch submission | One provider batch, local state `submitting`, no resubmission |
| Ordinary 0.5.0 previews and applied receipts across all four routes | Applied or recovered successfully |
| 0.5.0 leading-space receipt | Recovered without another send |
| 0.5.0 open-quotation preview | Preserved its original interpretation, consistent with the settled decision |

The original one-shot cleanup race is closed for the interleavings I checked. The ordinary production and sample copy tests also hold for regular files.

I did not rerun the full suite, lint, type checking or website build. No real provider was called. No tracked files changed. The reproduction script and `.review/` directory, including the extracted legacy source and disposable evidence, remain in the scratch checkout.

**My recommendation is to repair findings 1–5 before acceptance.** Findings 6–10 also warrant correction. The central issue is that making a private copy protects a run only when the approval identifies that exact copy and execution keeps hold of the run it created.

