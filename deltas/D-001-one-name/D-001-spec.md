# D-001 — one name for each idea
D-001-one-name · depth: normal · 2026-12-24 · source: the ask, and candidate 1 in `docs/dev/specs/operator-experience-backlog.md`

"Use one name for each idea across setup, help, cards and docs; labels change, saved field names
stay." Today a person meets the same idea under a different name on each screen, so they cannot tell
that the question setup asked is the line the preview shows. The docs glossary already picks most of
the names; the program and the agent's cards do not follow it.

## The brief

**What you will get**
- Five ideas keep one name each, on every screen, in `--help`, on the agent's cards and in the docs:

  | The idea | Its one name | Names it replaces |
  |---|---|---|
  | What you tell the model to do | **instructions** | instruction template, system prompt |
  | What is sent from each row | **columns** | CSV fields, selected fields, fields, "Sent per row" |
  | What comes back | **answer**: a **structured answer** or **free text** | structured JSON output, structured output, answer format, answer contract |
  | The saved setup | **recipe** | "Agree the request", Job card |
  | Your provider's own settings | **extras** | extra body, provider options, row options, extra fields |

- Setup asks `Choose the columns to send` and `Structured answers?`. The preview then says
  `Sends  columns title, abstract` and `Answer  structured, checked against the schema`.
- The agent's card for settling the setup is headed **Agree the recipe**. Its Send card has the rows
  **Columns sent**, **Instructions**, **Answer** and **Extras**.
- Error messages use the same names as the screens.

**What it will not do**
- Commands and options keep their names, so `--field title` still sends a column, and scripts keep
  working. Its help text says "column".
- Everything saved keeps its name: the lines of `recipe.yaml`, the file `system_prompt.txt`, run
  records, and the field names in `--output jsonl`. Old projects, recipes and runs open as before. An
  error already recorded in an old run keeps its old words.
- Setup asks the same questions in the same order. The cards still show the same facts and ask for the
  same approvals.
- It does not release anything. Merging publishes the docs at once, so until you release, the website
  shows the new words while an installed 0.3.0 still prints the old ones.
- The short terminal recordings linked from the guide keep the old words until a release. The guide
  already says that they show an older version.

**How you will be shown that it works**
- Before and after, side by side, for you to read: setup, `recipe show`, a preview, one finished
  request, and the two cards.
- The same recipe made before and after gives the same `recipe.yaml`, the same request to the model and
  the same `--output jsonl` field names. A project and run made with 0.3.0 still open, resume and export.
- A search of the screens, help, cards and docs finds none of the replaced names, apart from option
  names, saved names and the provider's own terms.

**Your calls**
1. Is what comes back a "structured answer" or "structured output"? The docs say the first; the home
   page, the options and most of the program say the second. — I recommend **structured answer**, because
   GenMaster says "answer" everywhere else. "Structured output" would match `--structured-output` and the
   providers' own term, but leaves two words, answer and output, for one thing.
2. Does the home page follow? It must change where it shows setup's questions and the agent's card. —
   I recommend that its own sentences also change "structured output" (five places), and keep "prompt",
   the word a newcomer arrives with. Leaving its sentences alone means the first page people read uses a
   name they will not meet again.
3. Extras were not in the backlog's list; I found them while checking. Include them? — I recommend
   **yes**: they sit on the same screens. Leaving them out means changing those screens twice.
4. The backlog holds a drafted redesign of the "Agree the request" card, with a table. Take only its new
   name, or the whole redesign? — I recommend **only the name**. The redesign changes what the user reads
   before agreeing, so it should be tried with a real agent first, and that uses quota.

## The working contract

### Acceptance
1. Guided setup and `recipe configure` name the five ideas as in the brief's table: `Instructions file`
   in both prompt modes, `Choose the columns to send`, `Structured answers?`, `Extras column`. The number,
   order, defaults and conditions of the questions are unchanged.
2. The recipe review, `recipe show`, `recipe create` and `recipe update` results use one label per
   setting, the same label setup used: `Columns sent`, `Attachment columns`, `Extras column`, `Extras`,
   `Structured answers`, `Instructions file`. The source view of a project says `Columns`.
3. A preview says `Sends  columns …`, `Answer  structured, checked against the schema` or
   `Answer  free text`, and names extras as extras, both those in the recipe and those from a column.
   `--show-row` names a row's extras as extras.
4. The menus of `recipe configure` and `project configure` ask which *settings* to change; "field" is
   left for a field of a provider's request, of a schema or of JSON output.
5. `--help` for every command uses the names; metavars, option names, defaults and exit statuses are
   unchanged. The generated reference pages match it.
6. Error messages and remedies use the names. Every remedy that fires today for a message still fires
   for its reworded form. Error codes are unchanged.
7. The skill uses the names in all its files. The card is the **Recipe card**, headed **Agree the
   recipe**; the stage stays 📋 **Agree the task**, since it also settles the row, the key column and the
   key. The Send card's rows read `Columns sent`, `Instructions`, `Answer`, `Extras`.
8. Every disclosure and approval the cards require today is still required: files leave as files, the
   schema block appended to the instructions, extras that may replace request fields per row, possible
   charges, retries, endpoint and key.
9. README, every page in `docs/` outside `docs/dev/`, and `llms.txt` use the names. Recorded output in
   them comes from the changed program against the local stand-in. Existing headings that
   released versions link to keep their addresses.
10. The home page's recorded setup, recipe and card show the changed program. Its own sentences follow
    call 2.
11. Unchanged, compared before and after for the same input: `recipe.yaml`, the request the stand-in
    receives, `--output jsonl` field names and codes, saved previews and run layout. A workspace made by
    0.3.0 opens, previews, resumes and exports.

### Decisions
1. The glossary's word wins where the glossary has one — it is the approved vocabulary users can look
   up. The home page's conflict with it is the owner's (call 1).
2. "Prompt" keeps its glossary meaning, all the text sent for one row; "instructions" is the file inside
   it. `Prompt mode`, `User suffix` and `User template` are separate ideas and keep their names.
3. "Column" beats "field" although the option is `--field` — users see a spreadsheet, and "field" already
   means part of a provider's request, a schema or JSON output.
4. No option is renamed and no alias is added — options are the contract scripts rely on, and a second
   spelling adds a name.
5. Provider terms stay in the provider's spelling where they name the provider's thing: the request-field
   forecast, `OpenAI Structured Outputs` in schema warnings, `system_instruction` in recorded events.
6. Labels that already share their key word stay: `Retries` / `Retry count`, `Wait for each answer` /
   `Seconds to wait for each answer`, `API key variable` / `API key environment variable`.
7. All surfaces merge together — a half-renamed product would publish docs that quote labels the
   program does not print.

### Touched seams
- Guided setup and configure; the human views (recipe, preview, shown request, project source); option
  help; error text and its remedies. JSON output, storage and providers' request building are read, not
  changed, apart from the wording of messages they raise.
- The packaged skill: `SKILL.md`, `conversation.md`, `intake.md`, `request-design.md`, `send.md`,
  `stages.md`, and any other reference that uses a replaced name.
- Truth files: `README.md`, `docs/reference/glossary.md` (Extras also covers a column's; Answer names its
  two kinds), the `docs/` pages, `llms.txt`, `PRODUCT.md` where it says "structured output".
- Generated or recorded: the command reference, `site/data/` through `site/record.py` and
  `site/save_recipes.py`, `site/build.py`, `site/page.html`, the text `demo/tapes/` waits for,
  `demo/agent-route.md`.
- `docs/dev/specs/operator-experience-backlog.md` loses what lands; `skill-recipe-card.patch` is
  redrawn so that it still applies.
- Active deltas: none, so no overlap.

### Deferrals
- The Recipe card's table layout — when the next delta changes the cards (backlog candidates 2 and 3).
- Comparing the old and new skill with real agents — with that same delta; it uses quota, so it asks
  first.
- Re-recording the terminal clips — after the release that carries this; `demo/README.md` publishes
  clips only from a released version.
- Friendlier saved names (`system_prompt.txt`, `selected_fields`) — if the recipe format ever takes a
  new version for another reason.
Ledger: backlog candidate 1 settled; candidates 2–5, D39, A5, A7, C4 and the default model postponed, none due.
