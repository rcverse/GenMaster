# D-003 — demonstrations

`demonstrate.py`, in this folder, runs the same made-up cases on the code from before this delta (`4a09a46`)
and on the finished code, against local stand-ins with dummy keys; its first lines say how. Cases 1 to 9 are
those of the brief. Case 10 is the excluded row, 11 a file that arrives late, 12 an ended batch.

- **Case 10 is the same in both blocks,** because the product did not change there. What changed is the
  skill: it tells the agent to make the prepared copy, here `study-kept`, before every later run. The first
  line shows why: a skip belongs to its own run, so the same table sent again carries the row.
- **What an agent may read** is shown by `tests/e2e/test_skill_permissions.py`. It takes the commands and the
  fields from the skill's own tables, runs them over marked cells, file names, recipe values and errors, and
  finds no marker outside the permission, a ten-failure stop and a refused batch included.
- **`run stop` on a sample run** is shown by a real child process:
  `tests/e2e/test_phase8_processes.py -k "drains and sample"` fails on the old code and passes on the new.
- **What keeps working** is shown by the whole suite, among it the refusal of a bad recipe that only later
  rows use, a preview refused after an edit, a replay that sends nothing, and a batch never sent twice.

## Before

```text
1. recipe counts, the first two of four rows
   {'basic': 3, 'alt': 1}
   really sent: 2 rows, ['TITLE-1', 'TITLE-2']
2. files, the first row only, which has none
   ['Sends columns title · files from file (1 files; first: note.txt)']
3. two recipes, one file, in a row of alt
   ['◉ Recipe · basic', 'Sends columns title · files from file (1 files; first: note.txt)', '◉ Recipe · alt', 'Sends columns title · files from file (1 files; first: note.txt)']
4. a resume of one row of basic
   ['◉ Recipe · alt', '◉ Recipe · basic']
5. a batch whose rows all use alt, a Gemini recipe; the default is not one
   Batch runs require the gemini API format, but this recipe uses 'openai-chat'. Run synchronously instead: genmaster run start demo --recipe basic --dry-run.
6. run inspect --answers after two of four rows
   cells of rows 3 and 4 printed: ['ID-3', 'ID-4', 'PRIVATE-3', 'PRIVATE-4', 'TITLE-3', 'TITLE-4']
   unsent_rows: None
7. run inspect --answers --job 0001, only column id agreed
   printed ['ID-1', 'PRIVATE-1', 'TITLE-1']
8. run inspect --job 0001, only column id agreed
   printed ['ID-1', 'PRIVATE-1', 'TITLE-1']
9. --show-row 2, only column title is sent
   printed ['ID-2', 'PRIVATE-2', 'TITLE-2']
10. a row excluded after a pilot, then the full table as a batch
   from study: uploaded ['TITLE-1', 'TITLE-2', 'TITLE-3'], exported ['ID-1', 'ID-2', 'ID-3']
   from study-kept: uploaded ['TITLE-1', 'TITLE-3'], exported ['ID-1', 'ID-3']
11. a missing file appears after the preview, then the preview is applied
   ['0002: file not found: late.txt (column file)']
   sent: ['TITLE-1', 'TITLE-2'], {'completed': 2}
12. a Gemini batch that expired
   ['2 rows have not been sent yet.']
   ['Possibly billed 0 of 2 rows may already have cost money']
   cells in the batch record of run status: ['TITLE-1', 'TITLE-2']
a. --display-name for a column named a=b
   title,a=b,response_text
b. a refused partial export
   ['⚠ Partial export detected (pending=1, failed=0). Re-run with --allow-partial.', 'genmaster run export PROJECT RUN --allow-partial']
c. a skill install that cannot write
   no next step
d. the workspace found from inside GenMaster/docs
   genmaster
```

## After

```text
1. recipe counts, the first two of four rows
   {'basic': 1, 'alt': 1}
   really sent: 2 rows, ['TITLE-1', 'TITLE-2']
2. files, the first row only, which has none
   ['Sends columns title · files from file (0 files)']
3. two recipes, one file, in a row of alt
   ['◉ Recipe · basic', 'Sends columns title · files from file (0 files)', '◉ Recipe · alt', 'Sends columns title · files from file (1 file; first: note.txt)']
4. a resume of one row of basic
   ['◉ Recipe · basic']
5. a batch whose rows all use alt, a Gemini recipe; the default is not one
   submitted
6. run inspect --answers after two of four rows
   cells of rows 3 and 4 printed: []
   unsent_rows: 2
7. run inspect --answers --job 0001, only column id agreed
   printed ['ID-1']
8. run inspect --job 0001, only column id agreed
   printed ['ID-1']
9. --show-row 2, only column title is sent
   printed ['TITLE-2']
10. a row excluded after a pilot, then the full table as a batch
   from study: uploaded ['TITLE-1', 'TITLE-2', 'TITLE-3'], exported ['ID-1', 'ID-2', 'ID-3']
   from study-kept: uploaded ['TITLE-1', 'TITLE-3'], exported ['ID-1', 'ID-3']
11. a missing file appears after the preview, then the preview is applied
   ['0002: file not found: late.txt (column file)']
   sent: ['TITLE-1'], {'completed': 1, 'failed_request': 1}
12. a Gemini batch that expired
   ['2 rows were in a Gemini batch that gave no response for them. Google may have charged for them.']
   ['Possibly billed 2 of 2 rows may already have cost money']
   cells in the batch record of run status: []
a. --display-name for a column named a=b
   title,New,response_text
b. a refused partial export
   ['⚠ Partial export detected (pending=1, failed=0). Re-run with --allow-partial.', 'genmaster --workspace …/genmaster run export demo RUN-NAME --allow-partial']
c. a skill install that cannot write
   ['genmaster skill --print']
d. the workspace found from inside GenMaster/docs
   GenMaster/docs/genmaster
```
