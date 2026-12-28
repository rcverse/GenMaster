**Hold T14 before merge.** At 80, 50 and 40 columns, a long cell or response can put a line on screen that looks like a GenMaster warning. A workspace folder name can do the same in setup, the running view and the result. In both cases, the terminal wraps the text after GenMaster has placed the marks.

I drove the real CLI through `tests/_terminal.py::screen()` with colour enabled and disabled, using synthetic data and `tests/e2e/fake_provider.py` on loopback. I exercised the preview, live view, result, answer list, single-row inspection with and without `--answers`, all four guided flows and piped output. Setup reached `✓ Saved. Nothing has been sent.` with zero generation requests. The focused suite passed **156 tests**. The checkout is unchanged. I did not repeat the full repository check or the Ghostty preview.

### 1. Quoted data and paths can produce a warning in the margin

**Repair before merge.** `genmaster run start review --dry-run --show-row 1` and `genmaster run inspect review RUN --answers --job 0002` showed this at 50 columns:

```text
│ ✓ Review complete.
│ /xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
⚠ Review complete.
│ ␛[2J␍END-CONTENT
```

The tick stayed inside the quotation and the escape bytes appeared as visible characters. The warning came from the same fixture text, but its line lost the bar. Piping the inspection printed the bar, the long token and the warning text on one logical line, with no terminal escape bytes. With the same fixture, `faf44e7` put `xx` before `⚠` on the continuation. T14’s two-column shift puts the mark exactly in the margin.

A folder name gave `genmaster setup` and `genmaster run apply --id PLAN --yes` the same problem. The latter showed this in both the live frame and the result at 50 columns:

```text
▣ Files
  ~/wwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwwww
⚠ Review complete.
```

That line belonged to the path. A hurried reader could take it for an update about the run. `src/genmaster/cli/page.py` needs to preserve the source of text across **visible** continuations, including those drawn by the live view. The acceptance check should reconstruct the terminal screen. Checking the lines sent to it misses this case.

Reproduce with `PYTHONPATH=. .venv/bin/python /tmp/genmaster_t14_review.py 80,50,40 screens` and `PYTHONPATH=. .venv/bin/python /tmp/genmaster-t14-cases.py 50 path-run`.

### 2. Different columns can look identical at the point of choice

**Repair before merge.** In `genmaster project configure review --section export`, two distinct source columns appeared as the first and third choices:

```text
› [ ] “column\n? Continue”
  [ ] column ? Continue
  [ ] “column\n? Continue”
```

The first header contains a line break. The third literally contains the curly quotes and `\n`. In `genmaster run inspect review RUN --answers --job 0001`, the first and second headers instead appeared as the same `column ? Continue` above different cells. The collision also reproduced at `faf44e7`. A person cannot reliably tell which column they are choosing or which cell they are reviewing. Use a display form that distinguishes the names in both the picker and the inspection. The relevant code is in `src/genmaster/cli/page.py`, `src/genmaster/cli/interaction.py` and `src/genmaster/cli/views.py`.

Reproduce with `PYTHONPATH=. .venv/bin/python /tmp/genmaster-t14-cases.py 50 names`.

### 3. At 40 columns, ordinary settings break out of their value column

**Repair before merge.** In `genmaster recipe configure review summary`, I chose **Prompt and columns**:

```text
✓ Settings                Prompt and col
umns

? Which settings?
```

`project configure` also split `recipe` into `recip` and a margin-aligned `e` in its `Not set` value. This reproduced before T14 too. `src/genmaster/cli/page.py::_hang()` gives text at least 20 cells even when the label leaves fewer. The terminal then wraps at column 0. The value should stay under its label’s value column, or move to a line with enough room.

Reproduce with `PYTHONPATH=. .venv/bin/python /tmp/genmaster-t14-cases.py 40 layout`.

### Judgement on the guided layout

The question, refusal and recorded answer were easy to distinguish when their text stayed in its assigned area. At 50 columns, setup showed `? What should the model do with each row?` and `⚠ Type what the model should do.` while waiting for a valid answer. `project configure` ended with `✓ Save project changes?  No` followed by `⚠ Project configuration unchanged.` Checkbox labels start at column 6 after `› [ ] `, an observable exception to the one-edge wording. I would not hold the merge for that exception. The tick box and the active choice were clear.

Reproduce with `PYTHONPATH=. .venv/bin/python /tmp/genmaster_t14_review.py 80,50,40 guided`.

### Private

**Provider text can appear to give a GenMaster instruction. Repair before merge.** In the 50-column single-row answer inspection, a harmless command in the stub’s error was promoted to the same copyable command style as GenMaster’s own instructions:

```text
  message: Error code: 401 - Stub refused. Sample
  diagnostic:
    genmaster --help
  Further provider text.
```

`src/genmaster/cli/views.py` passes that provider text into the warning, and `src/genmaster/cli/page.py::_message()` interprets the backticks. This also reproduced at `faf44e7`. On released `v0.6.0`, I verified a related boundary failure in the same command. A line from the stub appeared as a standalone `⚠ Review complete.` A multiline CSV header also produced a standalone `⚠ Review complete.` in the release’s single-row inspection. Keep provider diagnostics and headers visibly attributed to their source. Reserve the copyable command style for instructions GenMaster supplies.

Current repro: `PYTHONPATH=. .venv/bin/python /tmp/genmaster-t14-cases.py 50 provider-command`. I ran the release cases `50 provider` and `50 release` with the `v0.6.0` source first on `PYTHONPATH`.

