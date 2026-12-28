## Part 1: The contract

**Hold D-007 before merge.** The layout, colour and retry improvements work on the demonstrated routes. The preview can name a destination that will receive nothing, a slow terminal reply can interfere with a confirmation, and the interactive partial-export screen starts with a question before it identifies itself. The comparison with `main` also found two regressions in the facts shown to returning users.

I reviewed `ee7fb04..43c2cfe` and ran both versions against loopback stand-ins. The sandbox denied `git worktree add ../old main`, so I ran `main` from a temporary archive of `ee7fb04`. No tracked files changed.

### Findings

1. **The preview can give the wrong destination. Repair before merge.** I ran `genmaster run start routing --recipe first --dry-run` with two rows routed to two loopback endpoints. The second row required a missing file. D-007 opened with:

   ```text
   ⚠ 1 request would be sent to 127.0.0.1:55398 and 127.0.0.1:55399, and 1 row
     would fail without being sent. Nothing has been sent.
   ```

   Applying the saved preview produced one `dispatched` event, for row `0001` using recipe `first`. Row `0002` failed before dispatch. The detailed preview gives the operator enough information to work this out, but the opening line gives a different answer at the point where they decide whether to send. `src/genmaster/cli/views.py` builds the destination list from the recipes shown and the request count from the rows that can go. Both need to describe the same requests.

2. **A slow colour reply can consume a real answer. Repair before merge.** I ran `page.Page(...).show()` followed by `page.confirm("Continue with this display check?")` in `tests/_terminal.py`, with no provider or spend command involved. At a reply delay of 0.6 seconds, one `n` declined normally. At 1.7 seconds, the terminal reply appeared in the prompt and the first `n` was rejected:

   ```text
   confirmation prompts: 2
   terminal reply visible: True
   Error: invalid input
   ```

   A second `n` finished the check. The late-reply repair in `9b7e204` covers a bounded wait. The `settled` line covers a dropped key when the system refuses to put it back. Neither covers terminal reply text reaching the confirmation. See `src/genmaster/cli/colours.py` and `src/genmaster/cli/page.py`.

3. **The partial-export prompt opens before the page. Repair before merge.** At 50 columns, I ran `genmaster run export review RUN` on a run with one response, one failure and one pending row, then answered `n`. The first lines were:

   ```text
   ? 1 of 3 rows have a response; 1 are pending and 1
     failed. Export every row? [y/N]: n
   ❯ GenMaster.  Export
     Cancelled — nothing was executed.
   ```

   The counts and the default answer survived. The title appears after the operator has made the decision, contrary to acceptance rules 1 and 2. `tests/e2e/test_screens.py` drives this command with `--allow-partial`, which bypasses the question. See `src/genmaster/cli/commands/run.py`.

### Brief, settled decisions and demonstrations

The working contract covers the brief’s main commitments. The approved `Send exactly this` wording preserves the approval statement and its command. The other `settled` line explicitly allows a key to be dropped during the palette query when the system refuses to put it back. That preserves the question and its default, but qualifies rule 8’s promise to preserve keys. I would carry the exception into the contract. There is also a smaller wording discrepancy in rule 7 and `DESIGN.md`: the real PTY output colours the full warning sentence Sand. My judgement is to keep that readable warning and align the wording.

| Demonstration | What I verified |
|---|---|
| Whole check | `uv run python scripts/check.py` on `43c2cfe` gave **3154 passed, 8 skipped**. Ruff, Pyright and the website passed. Seven extra skips were terminal key-restoration checks that this sandbox cannot run. |
| JSON Lines, exit statuses and files | **22 of 22** independent JSONL comparisons matched after normalising clocks and checkout paths, including refusal cases. The partial CSV export matched byte for byte. This samples the compatibility promise alongside the reported 48-command comparison. |
| Colour contrast | I reproduced **4.51–4.56** on `#5e5f66`, **5.14–10.28** on white and **4.53–9.06** on cream for the semantic 24-bit colours. The corresponding 256-colour minima were **4.55**, **5.73** and **5.05**. |
| Eight main screens | I ran eight screens on each version in PTYs at 80 and 50 columns, with grey and white background replies. All eight D-007 screens showed one title in each configuration. The old dry-run preview showed two. My evidence was the terminal capture. |
| Retries and Ctrl-C | `genmaster run start review --recipe summary --yes` against a stand-in that returned six retryable 429s made 12 POSTs on each version. At both widths, `Recent activity` appeared twice in `main`’s final screen and once in D-007’s. D-007 showed `Waited after 6 tries. The log says why.` The real Ctrl-C smoke passed at both widths. |
| Screen tests | The focused suite, including `tests/e2e/test_screens.py`, gave **159 passed, 7 skipped**. The seven planted screen defects are covered. The partial-export finding shows the limit of that coverage: a tested command can have an untested screen. |
| Docs and home page | `uv run python scripts/doc_screens.py` reported `Every quoted line is one that GenMaster prints.` I regenerated `site/data/recorded.json` in the temporary archive with `site/record.py` and built the site successfully. The quote check verifies individual lines. |
| Owner try-out | `deltas/D-007-terminal-design/try.py` reached five responses after a retry in a PTY. The owner’s Ghostty check is still open. This file was added after `43c2cfe`. On the branch tip, answering `n` at `Save this setup?` prints `Nothing was saved, and nothing was sent` and then raises `FileNotFoundError`. Ruff also reports `Found 29 errors` in the file. Repair the wrapper before merging the tip that includes it. |

## Part 2: The critic

### I could replay or discard a row that still has a usable response

**Repair before merge.** I started a two-row run with one success and one failure. The stand-in then refused a replay of the successful row. I ran:

```bash
genmaster run resume replay RUN --job 0001 --rerun-resolved --yes
genmaster run status replay RUN
genmaster run export replay RUN --allow-partial --format csv
```

D-007’s resume result and status both led with `✗ All 2 rows failed.` The status later showed `Export ready 1/2` and explained that row `0001` kept its earlier response. Export confirmed `2 rows written, 1 of them with a response.` In `main`, status showed `failed_request 2` alongside the export readiness and earlier-response evidence, without the new headline.

As a returning operator, I read that headline as saying both rows still need a response. That can send me back into resolution or into another billable replay. The opening line should distinguish the latest attempt from the chosen response, using the same evidence the export already shows. See `src/genmaster/cli/views.py`.

### I lost facts I used to identify a recipe and a run

- **Recipe model omitted. Repair before merge.** I ran `genmaster recipe duplicate review summary stub` and `genmaster recipe list review`. In `main`, the `◉ stub` entry included `Model  stub`. In D-007 it showed `Prompt mode  default` and `Structured output  no`, with no model row. The renderer drops any fact whose *value* equals the record name. Model-named recipes are a natural way to organise a comparison. Hide the repeated name field by its label so the other facts survive. See `src/genmaster/cli/views.py`.
- **Label resolution receipt omitted. Restore with the fact-preservation fixes.** `genmaster run inspect review 'pilot check' --job 0002` printed `Using production run label 'pilot check'.` in `main`. D-007 opened with `✗ Row 0002 failed.` and showed the stable run name later. JSONL still carried the resolution message. I can identify the run from the name, but I lost the explicit confirmation that my mutable label was the selector that matched. See `src/genmaster/cli/views.py`.

### What I would have to adapt

- **A script scraping the apply command can stop finding it. No merge blocker.** After `genmaster run start review --recipe summary --limit 2 --dry-run > preview.txt`, `grep -c '^genmaster .*run apply --id ' preview.txt` returned `1` on `main` and `0` on D-007. Allowing indentation returned `1` on both. This is within the brief’s stated change to human output. A script can read `data.execution_line` from the JSONL `plan` event.
- **Retry reasons move out of scrollback. No merge blocker.** In the six-wait run, `main` left the `429 - Stand-in busy` detail on screen amid the broken frames. D-007 retained the wait count and the log path. `run.log` recorded all six `attempt_retry` entries with the 429 reason. That costs a log lookup when diagnosing a run, and the final screen tells me where to look.
- **At 40 columns, identifiers can be awkward to read. No merge blocker.** In `genmaster run status review RUN`, I saw the `1` from `✗ failed_request 1` wrap to the far left. The export and comparison paths also wrapped at the terminal edge. The paths remained whole in redirected output. This matters in a narrow split pane, outside the brief’s 50- and 80-column acceptance widths.

I drove setup, previews, partial failure, resolution, batch submission and collection, export, comparison and watch on both versions, including `NO_COLOR`, redirected output and 40 columns. `NO_COLOR=1` and file output emitted no colour sequences in the recorded cases. `genmaster run status review RUN --watch` exited 0 on Ctrl-C on both versions. Redirecting it to a file returned exit 1 on both and advised headless callers to run `status` on their own interval.

## Private

`D-007-status.md` records that a `y` typed before the approval question appears can answer it before the preview has been seen. This is the existing behaviour recorded under `waits`, not a newly reproduced D-007 regression. My judgement is to keep it as an explicit owner decision before release.

