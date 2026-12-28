**Yes. I would hold D-007 before recording the screens in T9 and T10.** An approval screen can say rows would be sent when the run cannot start. A `yes` queued before the preview appears can approve a send, and the colour probe can lose an answer typed while it is running. An attachment filename can appear as GenMaster’s own status text beside the approval question.

### What can mislead someone before they say yes

1. **The opening sentence can contradict the key check. Repair before T9.** With a valid key for the first row and a missing key for a recipe used further down the table, `genmaster run start demo --limit 1` showed these three lines. I answered `y` in the pseudo-terminal. The command exited 1 and made zero stand-in calls.

   ```text
   1 of 3 rows would be sent to 127.0.0.1:57524. Nothing has been sent.
   Will not start  D007_ABSENT missing, which recipe second needs for other rows
   ? Run 1 jobs? [y/N]:
   ```

   After interrupting a Gemini batch just before submission, `genmaster run resume demo RUN --dry-run` likewise said `The batch would be submitted` above `Key  ✗ TEST_KEY missing`. The first case overlooks keys for recipes outside the selected rows. The batch case returns its sentence before checking keys. Both should lead with the blocker. `src/genmaster/cli/views.py:493`, `src/genmaster/cli/commands/run.py`

2. **The colour probe can lose an answer, leave the terminal settings changed, or leak its reply into the question. Repair before T9.** I ran `genmaster run start demo` in a pseudo-terminal and typed `n` during the colour query. The command exited 1 with `Unexpected error: [Errno 1] Operation not permitted`, made zero stand-in calls, and left canonical input mode off. The attempt to put the key back failed before terminal settings were restored. In a separate `page.confirm("Send the preview?")` probe, I delayed the terminal’s reply until `[y/N]` appeared. The reply bytes appeared beside `n`, the question printed `Error: invalid input`, and I had to answer again. `src/genmaster/cli/colours.py:120`, `src/genmaster/cli/page.py:579`

   I also queued `y` before any output from `genmaster run start demo`. Both `main` and D-007 exited 0 and made one stand-in call. Answering `n` after seeing the question made zero calls. That proves approval before the preview was visible. I did not observe an answer moving between two displayed questions. **Judgement:** the inherited behaviour needs an explicit decision about whether a queued answer counts as approval.

3. **Attachment data can look like a status line or carry an escape byte to the terminal. Repair before T9.** With a line break in a filename supplied by a CSV cell, `genmaster run start files --show-row 1 --dry-run` displayed:

   ```text
   Files · note
   ✓ Local review complete.txt (text/plain)
   ```

   The second line had the same indentation as GenMaster’s own status sentences and no quote bar. In a two-recipe `genmaster run start demo --dry-run` with `NO_COLOR=1`, a filename containing a single ESC byte produced **two raw ESC bytes** in stdout, in `Sends` and `Request`. Both defects also reproduced on `main`. The rendering boundary needs to cover filenames and passage notes as well as row values and answer bodies. `src/genmaster/cli/views.py:719`, `src/genmaster/cli/views.py:1029`, `src/genmaster/cli/page.py:459`, `src/genmaster/cli/page.py:539`

### Other findings

- **A recovered batch run can look like a failure even when every row has a response. Repair before recording result screens.** After the Gemini stand-in refused a batch, I resumed its two rows as separate requests. Both `genmaster run status demo RUN` and `genmaster run inspect demo RUN` said `✗ No batch was accepted, so nothing was generated. All 2 rows have a response.` Inspection showed `Export ready  2/2`. The sentence needs to distinguish the earlier batch submission from the current result. `src/genmaster/cli/views.py:163`, `src/genmaster/cli/views.py:179`
- **The saved-preview footer changes wording protected by acceptance item 13. Resolve before T9.** On `genmaster run start demo --dry-run`, `main` printed `Spending requires the user's approval of this plan. To run exactly this:`. D-007 prints `→ Send exactly this` above `Spending requires the user's approval of this plan.` The test that quoted the original wording was changed with the renderer. The approval requirement and apply command are present. `src/genmaster/cli/commands/_shared.py:141`, `tests/cli/test_phase8_confirmation.py`
- **A filename with spaces still breaks across lines. Fix before accepting the layout.** At 50 columns, `genmaster run one-shot --data FILE … --dry-run` split `many words in the name of a single source data file.csv` after `of`. `main` split the same filename too. A person copying it from the preview gets a line break inside the name. `src/genmaster/cli/views.py:570`, `src/genmaster/cli/page.py:196`
- **The screen walk can pass with a consent fact removed. Strengthen it alongside the approval fixes.** I patched `views._shared` in memory to omit every `Key` fact, then ran `pytest -q tests/e2e/test_screens.py -k 'every_command or a_batch_and'`. All four cases passed. The walk checks layout and selected sentences. It needs an assertion on the key and destination facts for the approval cases it covers. The existing page test exercises a quoted body and a plain fact, which explains why it missed the attachment cases. `tests/e2e/test_screens.py`, `tests/cli/test_page.py`

### Verification

The requested screen, page, colour, question and progress tests, plus the batch outcome tests, returned **136 passed, 2 failed** through `uv run python scripts/check.py` with those six test paths. Both failures were the tests that type during colour detection. Ruff and Pyright passed. The focused preview, terminal-result and next-action tests added **55 passes**.

`uv run python tests/e2e/pty_execution_smoke.py` passed first- and second-interrupt checks at 50 and 80 columns. **Judgement:** the second-interrupt handler can wait for Rich’s drawing lock and then write even if the lock is still held. The successful smoke runs establish the ordinary cancellation path. They leave that contention case unverified. `src/genmaster/cli/progress.py:139`, `tests/cli/test_progress.py:340`

I compared start, one-shot, resume and sample previews, plus status and answer inspection, against `main`. The six JSONL comparisons matched after normalising times and IDs. The abandonment preview kept its explicit warning about paying again, and replaying an applied preview made zero extra calls. All provider traffic went to loopback stand-ins. The review made no tracked changes.

