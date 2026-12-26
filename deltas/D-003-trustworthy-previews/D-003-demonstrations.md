# D-003 — demonstrations

One script ran the same made-up cases on the code from before this delta (`4a09a46`) and on the finished code,
against local stand-ins with dummy keys. Cases 1 to 9 are those of the brief. 10 is the ended batch, and 11 is
an approval the first review questioned. An excluded row (the brief's case 10) is skill text: the row never
enters the table that is sent. `run stop` on a sample run is shown by a real child process:
`tests/e2e/test_phase8_processes.py -k "drains and sample"` fails on the old code and passes on the new.

What keeps working is shown by the whole suite, among it the refusal of a bad recipe that only later rows
use, a preview refused after an edit, a replay that sends nothing, and a batch that is never sent twice.

## Before

```text
1. recipe counts, two of four rows
   basic: 3 rows (0 named) / alt: 1 rows (1 named) | really sent: {'alt': 1, 'basic': 1}
2. files, first row only, which has none
   Sends columns title · files from file (1 files; first: note.txt)
3. two recipes, one file, in a row of alt
   ◉ Recipe · basic / Sends columns title · files from file (1 files; first: note.txt) / ◉ Recipe · alt / Sends columns title · files from file (1 files; first: note.txt)
4. resume of one basic row
   ◉ Recipe · alt / ◉ Recipe · basic
5. batch whose rows all use alt
   Batch runs require the gemini API format, but this recipe uses 'openai-chat'. Run synchronously instead: genmaster run start demo --recipe basic --dry-run.
6. run inspect --answers after 2 of 4 rows: text of rows 3 and 4 printed
   ['ID-3', 'ID-4', 'PRIVATE-3', 'PRIVATE-4', 'TITLE-3', 'TITLE-4']
7. run inspect --answers --job 0001, only column id agreed
   printed ['ID-1', 'PRIVATE-1', 'TITLE-1']
8. run inspect --job 0001, only column id agreed
   printed ['ID-1', 'PRIVATE-1', 'TITLE-1']
9. --show-row 2, column title sent
   Not sent id = ID-2, private = PRIVATE-2
10a. an expired batch, run inspect --answers
   2 rows have not been sent yet.
10b. an expired batch, resume preview
   Possibly billed 0 of 2 rows may already have cost money
11. a missing file appears after the preview, then apply
   accepted | sent: {'basic': 2}
--- small faults
a. --display-name on column 'a=b'
   headings: title,a=b,response_text
b. refused partial export
   Next steps Run: genmaster run export PROJECT RUN --allow-partial
c. skill install that cannot write
   (no such line)
d. workspace found from inside GenMaster/docs
   …/genmaster
```

## After

```text
1. recipe counts, two of four rows
   basic: 1 row (0 named) / alt: 1 row (1 named) | really sent: {'alt': 1, 'basic': 1}
2. files, first row only, which has none
   Sends columns title · files from file (0 files)
3. two recipes, one file, in a row of alt
   ◉ Recipe · basic / Sends columns title · files from file (0 files) / ◉ Recipe · alt / Sends columns title · files from file (1 file; first: note.txt)
4. resume of one basic row
   ◉ Recipe · basic
5. batch whose rows all use alt
   batch submitted, model model-alt
6. run inspect --answers after 2 of 4 rows: text of rows 3 and 4 printed
   []
7. run inspect --answers --job 0001, only column id agreed
   printed ['ID-1']
8. run inspect --job 0001, only column id agreed
   printed ['ID-1']
9. --show-row 2, column title sent
   Not sent id, private
10a. an expired batch, run inspect --answers
   2 rows were in a Gemini batch that gave no response for them. Google may have charged for them.
10b. an expired batch, resume preview
   Possibly billed 2 of 2 rows may already have cost money
11. a missing file appears after the preview, then apply
   Row 0002 could not be sent when this was previewed, and now a missing file is there; preview again with --dry-run. | sent: {}
--- small faults
a. --display-name on column 'a=b'
   headings: title,New,response_text
b. refused partial export
   Next steps Run: genmaster --workspace WORKSPACE run export demo RUN-NAME --allow-partial
c. skill install that cannot write
   genmaster skill --print
d. workspace found from inside GenMaster/docs
   …/GenMaster/docs/genmaster
```
