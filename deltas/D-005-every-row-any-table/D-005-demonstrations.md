# D-005 — demonstrations

The published 0.5.0 beside this branch, on the same made-up data, against a local stand-in, on 27 December 2026. Nothing was
sent to a real provider.

`demonstrate.py` beside this file makes them: `uv run python PATH/demonstrate.py OLD NEW`, from the repository's root, with the
two versions' `genmaster` files. The same results came out again on `8add19d`, after the third review.

- **Every row in the file:** part 1. **The same requests from every form of a table:** part 2. **A dated model name:** part 3.
- **Work started in 0.5.0 goes on here:** part 4. Five previews saved by 0.5.0 are applied by this branch, one of them of a file that this
  version would read by another separator.
- **The run list and the commands to paste:** part 5. `tests/e2e/test_suggested_commands.py` pastes suggested commands
  into a shell in another folder. It does not paste those that ask a person questions (`run resolve` and
  `project configure`) or that need a value only the reader has.
- **The home page's terminal** was photographed at 1280 and 390 pixels after recording it again; no line runs over the edge.

```text
=== 1. A run with an answered, a skipped, a failed and a waiting row
0.5.0 without --allow-partial: partial_export_required
0.5.0
   csv
   ['id', 'title', 'response_text']
   ['1', 'Tides', 'summary::role']
0.5.0
   xlsx
   ['id', 'title', 'response_text']
   ['1', 'Tides', 'summary::role']
0.5.0
   jsonl
   {'id': '1', 'title': 'Tides', 'response_text': 'summary::role'}
now without --allow-partial: partial_export_required
now
   csv
   ['id', 'title', 'response_text', 'genmaster_status']
   ['1', 'Tides', 'summary::role', 'completed']
   ['2', 'Lichen', '', 'skipped']
   ['3', 'Moss', '', 'failed_request']
   ['4', 'Rain', '', 'pending']
now
   xlsx
   ['id', 'title', 'response_text', 'genmaster_status']
   ['1', 'Tides', 'summary::role', 'completed']
   ['2', 'Lichen', None, 'skipped']
   ['3', 'Moss', None, 'failed_request']
   ['4', 'Rain', None, 'pending']
now
   jsonl
   {'id': '1', 'title': 'Tides', 'response_text': 'summary::role', 'genmaster_status': 'completed'}
   {'id': '2', 'title': 'Lichen', 'response_text': None, 'genmaster_status': 'skipped'}
   {'id': '3', 'title': 'Moss', 'response_text': None, 'genmaster_status': 'failed_request'}
   {'id': '4', 'title': 'Rain', 'response_text': None, 'genmaster_status': 'pending'}
with --answered-only, the CSV is byte for byte the one 0.5.0 writes: True
  Rows     4 rows written: 1 with a response, 1 failed_request, 1 pending, 1 skipped
  Partial  yes

=== 2. One table as comma, semicolon, tab and .xlsx
0.5.0 comma.csv accepted, headings 'code,when,note'
0.5.0 semicolon.csv Source CSV ~/two/semicolon.csv row 2 has extra values (expected 1 cells).
0.5.0 tab.csv Source CSV ~/two/tab.csv row 2 has extra values (expected 1 cells).
0.5.0 excel.xlsx Project data must be an existing CSV file or directory: ~/two/excel.xlsx.
now   | comma.csv | Found 2 rows, 3 columns, separated by commas
now   | semicolon.csv | Found 2 rows, 3 columns, separated by semicolons
now   | tab.csv | Found 2 rows, 3 columns, separated by tabs
now   | excel.xlsx | Found 2 rows, 3 columns, from sheet Papers | Hidden in Excel 1 row, included
requests identical: True | rows each: {'comma': 2, 'semicolon': 2, 'tab': 2, 'excel': 2}
    <CODE> / 007 / </CODE> /  / <WHEN> / 2026-12-26 / </WHEN> /  / <NOTE> / a, b / </NOTE>

=== 3. A dated model name
0.5.0 rows with mismatches: 2 | Contract permits dispatch  yes
   [['served_model: sent gpt-4o; provider reported gpt-4o-2024-08-06'], ['served_model: sent gpt-4o; provider reported gpt-4o-mini']]
now rows with mismatches: 1 | Can be sent      yes
   [[], ['served_model: sent gpt-4o; provider reported gpt-4o-mini']]

=== 4. Previews saved by 0.5.0, applied now
run start: sent 3, again 0; name as previewed: True
resume: sent 2, again 0; name as previewed: True
sample: sent 2, again 0; name as previewed: True
one-shot: sent 3, again 0; name as previewed: True
a file 0.5.0 read as 3 comma rows, previewed there and applied here: sent 3
0.5.0 reads the run this version made: True

=== 5. The run list, and commands to paste
0.5.0 None found.
now No full runs yet. 2 sample runs.
0.5.0  Next steps
  genmaster run resume demo s-production-20261226-210205 --job 0002 --dry-run
  genmaster run skip demo s-production-20261226-210205 0002 --reason TEXT

◇ Provider refused the key
  Why it matters  The key is wrong or expired, or it may not use this model or address. A key saved
                  in the project's .env is used before one in your shell.

→ Next steps
  Set the key with `genmaster project configure demo --section api-key`.

now  Next steps
  genmaster --workspace ~/genmaster run resume demo s-production-20261226-210205 --job 0002 --dry-run
  genmaster --workspace ~/genmaster run skip demo s-production-20261226-210205 0002 --reason TEXT

◇ Provider refused the key
  Why it matters  The key is wrong or expired, or it may not use this model or address. A key saved
                  in the project's .env is used before one in your shell.

→ Next steps
  Set the key with
    genmaster --workspace ~/genmaster project configure demo --section api-key
```
