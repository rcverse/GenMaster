**Verdict — revise before acceptance.** I found two ways for a one-shot application to send work different from its preview, a race that records an application against somebody else's run, and several ways for imported or exported data to become misleading.

I did **not** reproduce a duplicate provider send from applying the same saved preview twice. The ordinary production-run locking and replay behaviour held up well.

I reviewed `dceade2..6c5466d` on `D-005`. I left a runnable reproduction script in the scratch copy at `review_d005.py`. No tracked file was changed.

Run the reproductions with:

```bash
env -u GEMINI_API_KEY -u OPENAI_API_KEY .venv/bin/python review_d005.py
```

Each finding below names the relevant section of that script. All requests went to local stand-ins with dummy credentials.

# Part 1 — The contract

## 1. An accepted failed response can be labelled `completed`

**High · Contract 2 · `src/genmaster/runs/export.py:254–259`**

The status calculation requires the selected attempt to be the latest attempt before it will report `accepted`.

Consider a researcher who receives a truncated answer, retries successfully, then deliberately chooses the first answer because it is more useful. The export claims that the truncated answer passed its checks.

**Reproduced — `exports()`**

```text
run accept demo RUN 0001 attempt_001 --reason usable

title,private,response_text,genmaster_status
ROW-1,secret,truncated,completed
```

The first attempt failed validation. The second succeeded. The first is the one actually exported.

**Smallest repair:** report `accepted` whenever the chosen response has an active override, except for skipped rows and the explicitly settled case of a subsequent failed attempt. Add a regression test covering selection of an earlier failed response after a successful retry.

## 2. A suggested partial export can include columns the user deliberately excluded

**High · Contract 15 · `src/genmaster/app/runs.py:3306–3310`**

The suggested command preserves `--answered-only` but loses the format, column selection, order and display names.

Someone preparing a restricted file for another person can follow GenMaster's advice and produce a file containing private source columns.

**Reproduced — `exports()`**

Requested:

```bash
genmaster --workspace W run export demo RUN --format csv \
  --column-order title --answered-only
```

Suggested after refusal:

```bash
genmaster --workspace W run export demo RUN --allow-partial --answered-only
```

The resulting file was XLSX, with headings:

```text
title, private, response_text
```

**Smallest repair:** preserve the requested export settings in the remedy, adding `--allow-partial`. Check the resulting file's format and headings in the test.

## 3. A saved status-only export breaks `--answered-only`

**High · Contracts 4–5 · `src/genmaster/runs/export.py:409–425, 624–631`**

A valid saved column order containing just `genmaster_status` leaves no columns when the next export requests answered rows alone.

**Reproduced — `exports()`**

```bash
genmaster --workspace W run export demo RUN \
  --column-order genmaster_status --save-override --allow-partial
genmaster --workspace W run export demo RUN \
  --answered-only --allow-partial
```

Observed for one answered row:

| Format | Actual result |
|---|---|
| CSV | Two blank lines |
| JSONL | `{}` |
| XLSX | `IndexError: list index out of range` |

The first two report a row written despite providing no usable values.

**Smallest repair:** refuse an empty resolved column selection before writing any format, explaining which saved selection caused it and how to choose columns.

## 4. Display names can defeat the status-column collision protection

**Medium · Contracts 5–6 · `src/genmaster/runs/export.py:172–176, 262–269`**

The name allocator checks original column names. It overlooks the headings that will actually appear in the file.

**Reproduced — `exports()`**

```bash
genmaster --workspace W run export demo RUN --format csv \
  --display-name title=genmaster_status --allow-partial
```

```text
genmaster_status,private,response_text,genmaster_status
ROW-1,secret,truncated,completed
```

JSONL refuses the same request. CSV and XLSX permit duplicate headings. A dictionary-based CSV reader can silently discard one value.

**Smallest repair:** account for resolved display names when allocating the automatic status heading, and refuse explicit duplicate final headings consistently across formats.

## 5. The screen and agent hand-back cannot reconcile every exported status

**Medium · Contracts 3 and 17 · `src/genmaster/cli/views.py:1271–1277`, `src/genmaster/skills/genmaster/references/handback.md:18–25, 41–46`**

The screen counts answered rows together and breaks down only unanswered rows. The JSON field `without_response_by_status` does the same. `job_counts` counts execution statuses, which differ from export statuses when a failed answer was accepted.

The skill tells an agent to check that counts by `genmaster_status` match the result. There is no corresponding complete export-status count in that result.

**Reproduced — `exports()` and the existing mixed-run test**

```text
6 rows written: 2 with a response, 1 failed_request,
1 failed_validation, 1 pending, 1 skipped
```

Those two answered rows comprise one `completed` and one `accepted`. The screen does not distinguish them.

**Smallest repair:** count the statuses actually written while producing the rows. Expose those counts in the result and use them for hand-back. Keep the brief's readable summary.

## 6. The model comparison accepts arbitrary four-digit numbers and impossible dates

**Medium · Contract 13 · `src/genmaster/runs/inspect.py:190–202`**

The release expression accepts every four-digit suffix and every eight-digit suffix beginning with `20`. It also removes `-latest` before trying the full original name.

**Reproduced — `advice()`**

| Requested | Served | Reported as the same |
|---|---|---|
| `m` | `m-4096` | True |
| `m` | `m-20260230` | True |
| `m-latest` | `m-latest-001` | False |

The first two suppress differences outside the owner's ruling. The third rejects a three-digit suffix on the exact name requested.

**Smallest repair:** check both permitted base names and validate calendar-shaped suffixes. Preserve the existing tested date forms such as `0613` and `2411`, with actual month and day bounds.

## 7. Some suggested commands break when pasted

**Medium · Contract 15 · `src/genmaster/app/runs.py:1081–1096, 1204`, `src/genmaster/cli/present.py:147–161`**

The batch refusal embeds its synchronous alternative directly in prose. The renderer recognises commands delimited by backticks, so it misses this one.

**Reproduced — `advice()`**, with an OpenAI Chat recipe and an 80-column terminal:

```bash
genmaster --workspace W run start demo --batch --dry-run
```

```text
'openai-chat'. Run synchronously instead: genmaster --workspace
W
run start demo --recipe summary --dry-run.
```

The command breaks across lines and ends with a full stop.

**Smallest repair:** send these remedies through the same whole-command renderer as the other next steps.

## 8. A suggested retry can select zero rows

**Medium · Contract 15 · `src/genmaster/app/runs.py:1847–1862`**

When a rerun fails but an earlier answer remains usable, the job has a failed status and is already resolved. Inspection suggests a normal unfinished resume.

**Reproduced — `advice()`**

```bash
genmaster --workspace W run resume demo RUN --job 0001 --dry-run
```

```text
Sending     0 unfinished rows
No targets  No eligible jobs for scope 'unfinished' in the selected targets.
            Resolved work needs --rerun-resolved.
```

The suggestion does not accomplish the retry it offers.

**Smallest repair:** check whether the selected answer already resolves the job. In that case explicitly explain that another send repeats paid work, and offer the corresponding `--rerun-resolved --dry-run` command.

## 9. The setup contract promises JSON that setup refuses

**Medium · Contract 10 · `deltas/D-005-every-row-any-table/D-005-spec.md:74–76`, `src/genmaster/cli/app.py:94–103`**

**Reproduced — `advice()`**

```bash
genmaster --workspace W --output jsonl setup
```

```text
needs_terminal
```

The published command reference correctly says setup is interactive. The working contract promises separator and dimensions in setup's JSON.

**Smallest repair — judgement:** change the working contract to require the screen in setup and JSON for `project create` and one-shot previews. The owner's brief does not require a headless setup workflow.

## 10. Published examples and guidance contradict the implementation

**Medium · Contract 17**

| Location | Evidence | Smallest repair |
|---|---|---|
| `docs/how-to/export.md:70–81` | I ran the example with the stated column selection against the stand-in. Its header was `id,screen_decision,reason,genmaster_status`. The recorded example ends at `reason`. | Record the example again. |
| `docs/commands/workspace.md:93–95` | `advice()` prints `genmaster --workspace W run start demo --recipe summary --limit 20 --dry-run`. The page tells the reader to add the missing workspace. | Correct the sentence. |
| `docs/commands/run.md:472–474`, `docs/how-to/export.md:133–145` | A failed rerun with an earlier usable answer exported successfully without `--allow-partial`. Both pages describe failure alone as requiring permission. | Describe the condition in terms of missing usable responses. |
| `src/genmaster/cli/guided/resolve.py:298–315` | **Judgement.** The confirmation asks whether to export the ready subset of required jobs. The ensuing export includes every row, including skipped and waiting ones. | State how many rows the file will contain and how many have answers. |
| `README.md:92–96` | **Judgement.** The example says it omits abstracts but also omits the status heading. I checked that `docs/assets/screening.xlsx` actually contains it. | Show the status or identify both omitted columns. |

### Does the working contract deliver the brief?

Mostly. Two qualifications deserve an explicit decision.

- **The owner's “every export” ruling has an exception.** `D-005-spec.md:39–40,63–64` permits an exact `--column-order` to omit the status. Preserving exact column selection is sensible, but it is an exception to the approved wording and is absent from the settled decisions. I recommend keeping exact selection and recording that qualification.
- **Separator detection cannot guarantee correct interpretation of every table.** The comma-precedence rule is clear for genuinely ambiguous files. The implementation also accepts syntactically invalid interpretations as candidates, which makes the problem materially worse. See Part 2.

The decisions about skipping an existing answer, retaining an earlier answer after failure, accepting `.tsv`, removing completely empty columns, retaining interior empty rows, merged cells, long CSV fields and job-level remedies are reasonable extensions of the brief. The Excel conversion and hidden-sheet decisions have implementation gaps below.

### Do the demonstrations prove their claims?

| Demonstration | Assessment |
|---|---|
| 1. Every row, three formats | **Supported** for the illustrated states. The byte-for-byte claim at line 47 needs to identify the format compared. It should not imply general byte identity for regenerated XLSX files. |
| 2. Equivalent tables | **Supported** for the illustrated inputs. The existing test compares provider message bodies across all four forms. It does not cover ambiguous quoting or the Excel cases below. |
| 3. Dated model | **Supported for the example.** The demonstration itself contains a second, mismatching model. I independently ran a wholly clean dated-model case and observed `Rows with mismatches 0`, with the served name visible in job inspection. |
| 4. Old previews | **Supported for ordinary inputs.** I generated fresh previews using the `v0.5.0` tag and applied them here. The broader compatibility promise fails for some one-shot files. |
| 5. Suggested commands | **Overclaimed.** `tests/e2e/test_suggested_commands.py:22–24,40–56,72–78` extracts only standalone commands, explicitly skips execution of resume and resolve, skips several placeholders and uses `run=False` for the refused-key case. It invokes argument lists directly. It does not paste every suggestion into a shell. |
| Home-page photographs | **Unverified.** I found the corrected setup wording and updated recording code. The photographs referenced at `D-005-demonstrations.md:10` were not supplied with this delta. |

# Part 2 — The critic

## 11. A one-shot can send different rows after approval

**High · `src/genmaster/app/runs.py:2557–2566, 2878–2916`, `src/genmaster/runs/service.py:325, 378–416`**

This is the most consequential finding.

A one-shot checks the original file against the saved approval. It then creates the project's CSV and freezes jobs from that copy. Its final approval check reads the original file again.

If another process edits the project copy between import and freezing, the approved original can remain identical while the requests change.

**Reproduced — `copy_change()`**

I injected an edit immediately after actual project creation, before recipe and run creation. The original workbook remained untouched.

```text
Preview     ROW-approved
Result      {'completed': 2}
Sent        ROW-other
            ROW-extra
```

This requires an intervening write during creation. I demonstrated the interleaving deterministically, without claiming it occurs routinely.

**Smallest repair:** bind the approved interpretation of the table to the rows being frozen. Compare the actual frozen headers and rows with the approved table before publication or dispatch. Refuse any difference before the first provider call.

## 12. A 0.5.0 one-shot preview can change its row count under the same approval

**High · `src/genmaster/app/runs.py:2557–2566, 2721–2735`, `src/genmaster/app/plans.py:303–324`**

The one-shot fingerprint covers source bytes and invocation arguments. It does not identify the table interpretation. Version 0.5.0 used the comma reader. This branch redetects the separator when applying an old preview.

**Reproduced — `legacy()`**, using code extracted from the actual `v0.5.0` tag.

Input:

```text
id;title
1;"a
b"
2;end
```

A recipe with fixed instructions and no selected fields produced:

```text
old rows 3
new {'completed': 2}
sent 2
```

The unchanged file passed the approval check, despite changing the number of requests.

I also tested a previously valid one-column file whose heading was `question;answer`, with that exact field selected. Application failed:

```text
Columns to send are missing from the source CSV: question;answer.
Available headers: question, answer.
```

**Smallest repair:** retain the legacy comma interpretation for old one-shot forecasts that lack table metadata. For new forecasts, bind the chosen sheet, delimiter and interpreted table to the approval. Refuse any unintended difference before consuming it.

## 13. One-shot naming is settled before the lock and recorded before reservation

**High · Contract 14 · `src/genmaster/app/runs.py:2751–2759, 2852–2876, 2945–2970, 3684–3698`**

Production starts settle the final name inside the project lock. One-shot applications choose the project during planning. The subsequent replanning verifies intent, but discards the recalculated free project name. The application records its proposed run before exclusively creating the project directory.

**Reproduced — `races()`**

Two different saved one-shots with the same generated timestamp were loaded before either published.

```text
same roots True
sync calls 2
```

One succeeded. The other returned:

```text
The generated project directory already exists; preview again with --dry-run.
```

Both application records named the same run. The losing approval sent nothing.

I also created the proposed directory after loading a single application. Its replay reported:

```text
Applied plan has missing run artifacts; replay cannot create replacements.
```

The latter reproduction requires no timestamp collision.

**Smallest repair:** inside the workspace lock, settle and exclusively reserve the actual project root before recording consumption. Use that root consistently for the manifest, log path, receipt and result. Preserve the existing refusal to take ownership of an existing directory.

## 14. A crashed sample can inherit another sample's results

**High consequence, narrow trigger · `src/genmaster/app/samples.py:547–576`, `src/genmaster/app/plans.py:409–423`**

A multi-recipe sample records all planned roots before creating its runs. Replay checks that each root exists. The ownership check covers production and one-shot creation, leaving samples unchecked.

**Reproduced — `races()`**

I held the sample timestamp constant, recorded a two-recipe sample, and interrupted it immediately before the first run was created. A second preview subsequently created runs at those names.

```text
sample interruption    interrupted
next sample            summary-sample-20261227-030000-010101
first replay           summary-sample-20261227-030000-010101
owners match first     [False, False]
```

The first approval appeared to recover successfully using two runs belonging to the second approval. No additional requests were sent during replay.

**Smallest repair:** verify each sample manifest's `approval.plan_id` and the ordered member roots against the application receipt. Refuse missing or foreign members. Keep the refusal to resubmit automatically.

## 15. Recovery can give a false explanation for a production collision

**Medium · `src/genmaster/app/plans.py:415–422`**

**Reproduced — `races()`**

I interrupted a production application after its record was written and before publication. Another preview then used the free name. Replaying the interrupted ID reported:

```text
Two runs started in the same second, and an earlier GenMaster
recorded this one against ... which belongs to the other.
```

Both records were created by this branch. The ownership check correctly prevented reuse. Its explanation asserts a historical cause that the evidence cannot establish.

**Smallest repair:** report the observed conflict between the receipt and the manifest. Avoid asserting the software version or send history unless independent evidence establishes it.

## 16. Valid quoted semicolon and tab files can be split into the wrong columns

**High · Contracts 10–11 · `src/genmaster/table_input.py:81–113`**

The separator candidate reader uses permissive CSV parsing. A wrong separator can survive the equal-width test by accepting invalid characters following a closing quote.

This affects quoted tables with punctuation in headings and values, including forms produced by spreadsheet exports and statistical software.

**Reproduced — `tables()`**

```text
"id";"last, first"
"1";"Doe, Jane"
```

Detected as comma separated:

```text
headers  ['id;"last', ' first"']
values   ['1;"Doe', ' Jane"']
```

For a tab-separated file:

```text
"id"    "first;last"
"1"     "Jane;Doe"
```

Detected as semicolon separated:

```text
headers  ['id\t"first', 'last"']
values   ['1\t"Jane', 'Doe"']
```

Both files retain plausible row and column counts. Checking those counts alone will miss the corruption.

**Smallest repair:** use strict quote parsing when determining which separators are valid. Apply comma precedence only among valid candidates. Add tests with quoted headings, quoted punctuation and quoted multiline values.

## 17. An unmatched quote can absorb a later row into a paid request

**High · `src/genmaster/table_input.py:104–113`, `src/genmaster/csv_input.py:43–75`**

**Reproduced — `tables()`**, and separately through one-shot application.

```text
id;text
1;"only
2;lost
```

The importer reports one row. The stand-in received:

```text
<TEXT>
only
2;lost

</TEXT>
```

The same behaviour occurs with malformed comma files. A later row becomes part of another row's prompt. This matters especially when rows represent different people.

**Smallest repair:** reject unterminated quoted fields and invalid closing-quote syntax in the selected reader. Make sure delimiter fallback cannot turn a malformed quoted table into an apparently valid single column.

## 18. Excel times and durations can change substantially

**Medium · Contract 8 · `src/genmaster/table_input.py:258–273`**

**Reproduced — `tables()`**

| Workbook value | Imported value |
|---|---|
| `2026-12-31 23:59:59.750` | `2027-01-01` |
| Negative thirty-minute duration | `-1:30:00` |
| `1904-01-01` using the workbook's 1904 date system | `00:00:00` |

The first case silently advances the date. The second formats floor-divided negative minutes incorrectly. The third loses the date altogether.

**Smallest repair:** retain meaningful fractional seconds, format durations from their absolute magnitude with a separate sign, and distinguish a date-formatted epoch-zero cell from a time-only cell using its workbook epoch and number format.

## 19. A missing formula result can pass as an empty value

**Medium · Contract 8 · `src/genmaster/table_input.py:224–245`**

The second formula check considers blank numeric cells only. A formula marked as returning a string, with no cached value element, is treated as ordinary empty text.

**Reproduced — `tables()`**, using a workbook cell containing:

```xml
<c r="C2" t="str"><f>1+2</f></c>
```

```text
imported ... 'formula': ''
```

This differs from an explicitly cached empty string, which the existing test correctly permits.

**Smallest repair:** distinguish absence of a cached result from a present, empty string result. Cover both XML forms.

## 20. Literal Excel text can become a carriage return

**Medium · Contract 8 · `src/genmaster/table_input.py:248–255`**

The unconditional replacement of `_x000D_` cannot distinguish an encoded carriage return from a literal sequence that the workbook writer escaped.

**Reproduced — `tables()`**, with a shared-string workbook containing escaped literal text:

```text
Workbook reader   'literal _x000D_ text'
Imported          'literal \r text'
```

**Smallest repair:** decode spreadsheet escapes once, while their original escaping remains distinguishable. Test both actual carriage returns and literal escape-shaped text.

## 21. A hidden sheet can be selected without disclosure

**Medium · `src/genmaster/table_input.py:197–215`, `src/genmaster/cli/views.py:859–875`**

The settled decision says hidden sheets are offered and nothing hidden is used silently. The reader ignores sheet visibility when deciding whether there is a single populated sheet.

**Reproduced — `tables()`**

A workbook containing one hidden populated sheet and one visible empty sheet returned:

```text
sheet: Sheet
hidden_rows: 0
hidden_columns: 0
```

The project creation screen identifies the sheet by name and gives no indication that Excel hides it.

**Smallest repair:** carry sheet visibility into the table result and disclose it on the screen and in the chooser. The owner's existing inclusion decision can remain intact.

### What held up under attack

The following checks passed against the local stand-ins.

| Scenario | Observed |
|---|---|
| Two production previews in the same second, applied concurrently | Distinct run roots, one numbered, four sends for two two-row approvals |
| Two simultaneous applications of the same production ID | One root, two sends for two rows, no further sends on replay |
| Two concurrent two-recipe samples with colliding names | Distinct roots for all four runs, four sends, no additional sends on replay |
| Two same-second Gemini batch previews | Two distinct provider batches, still two after both replays |
| Interrupted production creation before publication | No send, replay refused replacement |
| Ordinary 0.5.0 start, resume, sample and one-shot previews | Original names retained, zero additional sends on replay |

`free_run_name` itself behaved correctly in the ordinary production path. The consequential differences arise from when callers settle and record names, and whether recovery verifies who owns the resulting run.

# Other observations and verification limits

**Test evidence.** I ran these two groups in the foreground using the supplied environment, with provider credentials removed:

```bash
.venv/bin/pytest -n 4 -q \
  tests/e2e/test_{previewed_names,export_every_row,bring_in_tables,suggested_commands}.py \
  tests/test_table_input.py tests/runs/test_provider_reports.py
```

**110 passed.**

```bash
.venv/bin/pytest -n 4 -q \
  tests/e2e/test_two_applies.py tests/e2e/test_batch_outcomes.py \
  tests/runs/test_export.py tests/cli/test_guided_setup.py \
  tests/test_skill_content.py
```

**136 passed.**

The separate `review_d005.py` reproduction run completed successfully and exhibited the failures above. I did not rerun the full suite, lint, type checking or site build. I used generated workbook fixtures, controlled spreadsheet XML and representative delimited files. I did not independently export files from every named spreadsheet application. No live provider was called.

**My recommendation:** hold acceptance until the approved rows are bound to the actual frozen rows, legacy previews retain their interpretation, application receipts identify their own runs, and the silent import and export failures are repaired. Those are the conditions under which I would trust the central promise of D-005 that the user can account for every row from approval through hand-back.