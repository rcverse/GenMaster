# Run the rest

Step 5 of 6. At the end every row you chose to send has a usable response, or is marked as failed
so that you can [deal with it](failures.md). You need a run that you have [tried on a few
rows](try.md) and whose responses you have read.

## Send the waiting rows

Preview the rows that were never sent. `screening` is the label you gave the run. This sends
nothing.

```console
$ genmaster run resume review screening --scope pending --dry-run
❯ GenMaster.  ▶ Resume preview

  8 rows would be sent to 127.0.0.1:8797. Nothing new has been sent.

▤ Data
  Rows             8 pending rows
                   jobs 0005–0012
[...]
▶ Run
  Name             v2-production-20261223-175940
  Possibly billed  0 of 8 rows may already have cost money
  Run so far       ✓ completed 4   ○ pending 8
→ Send exactly this
  Spending requires the user's approval of this plan.
    genmaster --workspace ~/caffeine-review/genmaster run apply --id 3f2937f06bb57b5f
```

Check `Rows`, then the `Sends` and `To` lines, as you did
[for the first rows](try.md#preview).

> [!IMPORTANT]
> The next command sends the rows to your provider, which may charge you for them.

```bash
genmaster run apply --id 3f2937f06bb57b5f --yes
```

The screen counts the rows while they are sent. The result ends the step:

```console
$ genmaster run apply --id 3f2937f06bb57b5f --yes
[...]
✓ All 12 rows have a response.

▶ Run
  Rows        ✓ completed 12
  State       complete
  Name        v2-production-20261223-175940
[...]
```

When the state is `complete`, [export the responses](export.md).

## Send a few at a time

Add `--limit <n>` to send the next `<n>` waiting rows. The others stay pending in the same run.

```bash
genmaster run resume review screening --scope pending --limit 4 --dry-run
```

`--scope pending` selects only rows whose status is `pending`. Those are the rows not sent yet and, after
a [Gemini batch](batch.md) that ended without results, its rows, which Google may already have charged
for. Without the option, a resume also selects failed rows, which can cost money again. See
[Deal with failed rows](failures.md).

A resume uses the recipe as it was copied into the run. To use an edited recipe, start a new run.

## Watch a run

`run status` reads local files. It shows the run's state, the count of rows by status, the tokens
your provider reported and the next action.

```bash
genmaster run status review screening
```

To follow a run from a second terminal, add `--watch`. It redraws every second until you press
Ctrl-C, which leaves the run working. It is for a person at a terminal, so a script should call
`run status` without it.

```bash
genmaster run status review screening --watch
```

While a run is sending, a row that is waiting for its response is counted as `sending`. Give a run
its label when it is not sending.

## Stop safely

Press **Ctrl-C once**. GenMaster sends nothing new, waits for the requests already sent and saves
their responses. The rest stay pending.

```console
⚠ Stopped: finishing 2 requests already sent; unsent rows stay pending. Ctrl-C now quits
  without their responses.
```

From another terminal, `run stop` does the same and returns when the run has finished stopping.

```bash
genmaster run stop review screening
```

Closing the terminal or sending `SIGTERM` also stops this way. A run started with `nohup` keeps
going when its terminal closes.

Press **Ctrl-C twice** to quit at once. GenMaster does not wait, and you lose the responses that
were on their way. The provider may still do the work and charge for it. Those rows become failed
rows marked as possibly billed. If the run is already stopping, the next Ctrl-C quits at once.

`run stop` stops a sample run too, but a sample run cannot be resumed. A [Gemini batch](batch.md) keeps
running at Google whatever you do locally.

## After a crash or a power cut

If the computer lost power, or the process was killed, the run stays on disk and you can
continue it. No command has to repair it first.

| Rows at the moment of the crash | What they are afterwards |
|---|---|
| Response already saved | `completed`, or failed if the response does not pass its checks. It is not sent again unless it failed. |
| On their way to the provider | `failed_request`, possibly billed. No more rows than are sent at the same time. |
| Not yet sent | `pending`. |

The `.genmaster.lock` files stay behind and block nothing, because the system releases a lock when
its process ends. Do not delete them. A half-written last line in the run's records is
[handled for you](../reference/files.md#eventsjsonl).

### See what is left

The examples here come from a run of twelve rows that was killed while two rows were on their way.
If you had not labelled your run, `genmaster run list review` shows its name.

```console
$ genmaster run status review v2-production-20261223-183446
❯ GenMaster.  ▶ Run status

⚠ 6 rows have a response, 2 failed, and 4 have not been sent.
[...]
▶ Run
  Rows                  ✓ completed 6   ✗ failed_request 2   ○ pending 4
  State                 needs_resolution
[...]
  Local execution       no
[...]
```

`no` beside `Local execution` means that nothing is sending the run. The state is `needs_resolution` if
any failed row has no chosen response, and `incomplete` if rows are only pending. To see what
happened to one interrupted row, and whether it may have cost money, inspect it by its job ID:

```bash
genmaster run inspect <project> <run> --job <job>
```

The preview you applied before the crash is used up, so its ID sends nothing more. Make a new preview.

### Send only the rows that never left

```console
$ genmaster run resume review v2-production-20261223-183446 --scope pending --dry-run
[...]
  Rows             4 pending rows
                   jobs 0009–0012
[...]
  Possibly billed  0 of 4 rows may already have cost money
[...]
```

This leaves out the two rows that were on their way, because they are failed rows now.

### Send those and the interrupted rows

The default scope takes the pending rows and every failed row with no chosen response, including
rows that had failed before the crash.

```console
$ genmaster run resume review v2-production-20261223-183446 --dry-run
[...]
  Rows             6 unfinished rows
                   jobs 0007–0012
[...]
  Possibly billed  2 of 6 rows may already have cost money
[...]
    genmaster --workspace ~/caffeine-review/genmaster run apply --id cbf4a659ec6c6c9e
```

> [!IMPORTANT]
> A row that was interrupted on its way may already have been charged. Sending it again can charge
> you a second time. Read the `Possibly billed` line before you apply.

Apply the ID from the preview you want:

```bash
genmaster run apply --id <plan-id> --yes
```

A sample run cannot be continued, so preview a new one. For a Gemini batch, see
[what an interruption leaves](batch.md#closing-the-terminal-or-pressing-ctrl-c).

## When ten rows fail in a row

A run stops sending after ten consecutive failed rows, which usually means a wrong key, model or
setting. Requests already sent finish, and the other rows stay pending.

The result then shows `Kill switch fired  yes` and the `Latest error`. Read that error. If the
recipe is wrong, correct it and start a new run. If the cause was outside the recipe, such as an
account limit, fix it and resume. The limit of ten is fixed. The command still exits with status 0,
so a script must read the row counts.

## When it goes wrong

- **Some rows failed.** See [Deal with failed rows](failures.md).
- **The run stopped early.** See [When ten rows fail in a row](#when-ten-rows-fail-in-a-row).
- **The apply is refused.** The data, the recipe or its files changed after the preview. Preview
  again.
- **The message says `was frozen under parameter contract`.** The run cannot send. Start a new run
  from the recipe. See [`run resume`](../commands/run.md#genmaster-run-resume).
- **`Local mutation lock is already in use`.** Another command is working on the run. Wait for
  it, or stop it with `run stop`.

Every option is under [`run resume`](../commands/run.md#genmaster-run-resume),
[`run apply`](../commands/run.md#genmaster-run-apply),
[`run status`](../commands/run.md#genmaster-run-status) and
[`run stop`](../commands/run.md#genmaster-run-stop).
