# Late review of T12 and T13 — stopped before its reply

There is no reply. Codex (`gpt-6.2-sol`, high) read `e088414..9cf0d16` and tested it for about seven
minutes. OpenAI's service then ended the session with this message, and no findings were written:

> This content was flagged for possible cybersecurity risk. If this seems wrong, try rephrasing your request.

The request was not reworded or sent again. This file holds what the session's log shows. The three
messages are the reviewer's own words; the table lists what its test cases printed. The reading of them is
the builder's, not the reviewer's.

## The reviewer's messages

> I'll read the approved contract and earlier review first, then trace what can reach the provider and what the
> skill tells the agent to open. I'll use local stand-ins for runtime checks.

> The focused suite passed all 87 tests. I found a gap between the preview a saved ID prints at apply time and
> the exclusions it actually enforces. I'll test that at confirmation and check what the skill's filters leave
> visible on the batch and recovery paths.

> The loopback checks reproduced two consent failures. A recipe edit after the interactive recheck changed the
> column the provider received. Separately, a job inspection exposed a batch-wide error even though the command
> selected one job. I'll distinguish those from the late-file cases where the holdback worked.

## What its cases printed

| Case | What it showed | Became |
|---|---|---|
| A recipe saved after the approval check, before the run copied it | the provider received the column `private` | T15 |
| A one-shot table saved at the same moment | the provider received the row that nobody approved | T15 |
| Applying a saved preview after the late file arrived | the row was shown as going, with one file; it was held back | T15 |
| An applied resume of an expired batch, previewed again | 0 rows possibly billed; the approval said 2 | T15 |
| `unsendable_rows` replaced by `{}` in a saved preview | both rows were sent | T15 |
| `run inspect --job --source-column` on a refused batch | the batch's error, which quoted another row | T16 |
| A row's recipe, with only column `id` agreed | the recipe's name, which is that row's cell | T16 |
| A refused batch preview | the error named an unknown recipe value | T16 |
| Ten rows known to fail, then one good row | the ten-failure stop fired and the good row was not sent | waits for the owner |
| A file missing when a saved preview was applied at the prompt, back before the answer | the row stayed behind as shown; the replay later repeats the saved preview, without that row under `Will fail` | waits for the owner |
| A held row in a one-shot batch, in a batch continued at the prompt, and in an unknown submission | the row was never uploaded | works |
| A prepared batch whose local file is gone | described and sent from the upload | works |
| An ended batch, printed through the skill's fields | state and counts only | works |
| The held-back check removed; the filter of a batch's record removed | 10 tests failed; 1 test failed | the tests can fail |
| The same filter made to keep file names and the prompt | no test failed | T15 adds one that does |
