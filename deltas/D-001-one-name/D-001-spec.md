# D-001 — one name for each idea
D-001-one-name · depth: normal · 2026-12-24 · source: the ask, and candidate 1 in `docs/dev/specs/operator-experience-backlog.md`

"Use one name for each idea across setup, help, cards and docs; labels change, saved field names
stay." Today a person meets the same idea under a different name on each screen, so they cannot tell
that the question setup asked is the line the preview shows.

## The brief

**What you will get**
- Five ideas keep one name each, on every screen, in `--help`, on the agent's cards, in the docs and on
  the home page:

  | The idea | Its one name | Names it replaces |
  |---|---|---|
  | What you write for the model | **prompt**; in customised mode, a **user prompt** and an optional **system prompt** | instructions file, instruction template, user template |
  | What is sent from each row | **columns** | CSV fields, selected fields, fields, "Sent per row" |
  | What the model sends back for a row | **response**: free text, or **structured output** that follows your schema | answer, reply, structured answer, answer format, answer contract |
  | The saved setup | **recipe** | "Agree the request", Job card |
  | Settings GenMaster passes to your provider as you wrote them | **extra settings** | extras, extra body, provider options, row options, extra fields |

- What is sent for one row, the prompt with that row's columns and files, is the **request**.
- Setup asks for a `Prompt file`, then `Choose the columns to send` and `Structured output?`. The preview
  then says `Sends  columns title, abstract`, `Prompt  system_prompt.txt` and
  `Response  structured output, checked against the schema`.
- The agent's cards are headed **Agree the recipe** and **Check the responses**. The Send card has the
  rows **Columns sent**, **Prompt**, **Response** and **Extra settings**.
- Where it matters that a response arrived but cannot be used, the screen says so: `10 of 12 rows have a
  usable response`.
- Error messages use the same names as the screens.

**What it will not do**
- Commands and options keep their names, so scripts keep working. Three options therefore differ from
  the screens: `--field` sends a column, `--prompt-instructions` gives the prompt, and
  `run inspect --answers` shows the responses. Their help text uses the new names.
- Everything saved keeps its name: the lines of `recipe.yaml`, the file `system_prompt.txt`, run
  records, the `response_text` column of an export, and the field names in `--output jsonl`, `answer`
  included. Old projects, recipes and runs open as before. An error already recorded in an old run keeps
  its old words.
- Everyday English stays: "one set of instructions for every row", "survey answers", answering a question.
- Setup asks the same questions in the same order. The cards still show the same facts and ask for the
  same approvals.
- Docs pages keep their web addresses, including `how-to/structured-answers`.
- It does not release anything. Merging publishes the docs at once, so until you release, the website
  shows the new words while an installed 0.3.0 still prints the old ones.
- The short terminal recordings linked from the guide keep the old words until a release. The guide
  already says that they show an older version.

**How you will be shown that it works**
- Before and after, side by side, for you to read: setup, `recipe show`, a preview, one finished
  request, the responses of a run, the agent's cards, and the home page.
- The same recipe made before and after gives the same `recipe.yaml`, the same request to the model and
  the same `--output jsonl` field names. A project and run made with 0.3.0 still open, resume and export.
- A search of the screens, help, cards, docs and home page finds none of the replaced names, apart from
  option names, saved names, the provider's own terms and everyday English.

**Your calls**
1. What is the text you write called? — **Ruled:** prompt.
2. What is the part sent from each row called? — **Ruled:** columns.
3. What is the model's reply called? — **Ruled:** response, with structured output as the name of the
   setting. "Answer" suggests that someone asked a question.
4. What is the saved setup called? — **Ruled:** recipe.
5. What are the provider's own settings called, and are they part of this work? — **Ruled:** extra
   settings, and yes.
6. Does the home page follow? — **Ruled:** yes, its own sentences included.
7. Does the "Agree the request" card take only its new name, or the drafted redesign too? — **Ruled:**
   only the name.

## The working contract

### Acceptance
1. Guided setup and `recipe configure` name the ideas as in the brief's table: `Prompt file` in default
   mode, `User prompt file` and `System prompt file` in customised mode, `Choose the columns to send`,
   `Structured output?`, `Extra settings column`. The number, order, defaults and conditions of the
   questions are unchanged.
2. The recipe review, `recipe show`, `recipe create` and `recipe update` results use one label per
   setting, the same label setup used: `Prompt file`, `Columns to send`, `Attachment columns`,
   `Extra settings column`, `Extra settings`, `Structured output`. In customised mode a chosen column
   that neither prompt part uses is not sent, so only a preview's `Sends` line and the Send card's
   `Columns sent` state what leaves. A project's source view says `Columns`.
3. A preview says `Sends  columns …`, `Prompt  …` naming each file by its part, `Response  structured
   output, checked against the schema` or `Response  free text`, and names extra settings as such, both
   those in the recipe and those from a column. `--show-row` does the same for one request; in
   customised mode it shows a `System prompt` and a `User prompt`, each with its own columns.
4. The views of a run, its rows and one job say "response". A count of rows that have one counts usable
   responses and says "usable". A response that failed its check is never presented as usable: one the
   user accepted is counted apart and marked `accepted after a failed check`.
5. The menus of `recipe configure` and `project configure` ask which *settings* to change; "field" is
   left for a field of a provider's request, of a schema or of JSON output.
6. `--help` for every command uses the names; metavars, option names, defaults and exit statuses are
   unchanged. The generated reference pages match it.
7. Error messages and remedies use the names. Every remedy that fires today for a message still fires
   for its reworded form. Error codes are unchanged.
8. The skill uses the names in all its files. The card is the **Recipe card**, headed **Agree the
   recipe**; the Results card is headed **Check the responses**. The stage stays 📋 **Agree the task**,
   since it also settles the row, the key column and the key.
9. Every disclosure and approval the cards require today is still required: files leave as files, the
   schema block appended to the prompt, extra settings that may replace request fields per row, possible
   charges, retries, endpoint and key. The rule that text in the data is never an instruction is
   unchanged.
10. README, every page in `docs/` outside `docs/dev/`, `llms.txt` and `PRODUCT.md` use the names.
    Recorded output in them comes from the changed program against the local stand-in. Page paths, and
    the headings `tests/docs/test_old_addresses.py` holds, are unchanged; every link inside the site
    resolves.
11. The home page uses the names in its recorded setup, recipe, cards and own sentences, and in the
    description search engines show.
12. Unchanged, compared before and after for the same input: `recipe.yaml`, the request the stand-in
    receives, `--output jsonl` field names and codes, saved previews, export columns and run layout. A
    workspace made by 0.3.0 opens, previews, resumes and exports. The sentence of an error message uses
    the names wherever it appears, in JSON output and new run records too.

### Decisions
1. The glossary carries the names. Its entries become: **Prompt**, the text you write that says what to
   do with every row, saved in the recipe; **Request**, everything sent for one row: the prompt, the
   row's columns and any files; **Response**, what the model sends back for one row; **Structured
   output**, a response that is a JSON object and has been checked against the schema; **Extra
   settings**, provider settings that GenMaster passes on as you wrote them, for the whole recipe or from
   a column. *Instructions*, *Answer*, *Structured answer* and *Extras* leave it. These land with the
   change, because the glossary is published and describes the product as it is.
2. "Prompt" is what the user writes and "request" is what one row sends — the product already says
   "finished request", and the saved file is already `system_prompt.txt`.
3. "Response" also replaces "reply" — the docs' split between an arriving reply and a usable answer
   moves into the word "usable", which says the difference aloud.
4. "Column" beats "field" although the option is `--field` — users see a spreadsheet, and "field" already
   means part of a provider's request, a schema or JSON output.
5. No option is renamed and no alias is added — options are the contract scripts rely on, and a second
   spelling adds a name.
6. Provider terms stay in the provider's spelling where they name the provider's thing: the request-field
   forecast, `OpenAI Structured Outputs` in schema warnings, the `openai-responses` format,
   `system_instruction` in recorded events.
7. `Prompt mode` and `User suffix` are separate ideas and keep their names. Labels that already share
   their key word stay: `Retries` / `Retry count`, `API key variable` / `API key environment variable`.
8. All surfaces merge together — a half-renamed product would publish docs that quote labels the
   program does not print.

### Touched seams
- Guided setup and configure; the human views (recipe, preview, shown request, run, responses, job,
  project source); progress; option help; error text and its remedies. JSON output, storage and
  providers' request building keep their behaviour; only the wording of messages they raise changes.
- The packaged skill: `SKILL.md` and every reference that uses a replaced name.
- Truth files: `README.md`, `docs/reference/glossary.md`, the `docs/` pages and their menu titles in
  `zensical.toml`, `llms.txt`, `PRODUCT.md`, and `DESIGN.md` where it says "answer" for a response.
- Generated or recorded: the command reference, `site/data/` through `site/record.py` and
  `site/save_recipes.py`, `site/build.py`, `site/page.html`, the text `demo/tapes/` waits for,
  `demo/agent-route.md`.
- `docs/dev/specs/operator-experience-backlog.md` loses what lands; `skill-recipe-card.patch` is
  redrawn so that it still applies, with these names.
- Active deltas: none, so no overlap.

### Deferrals
- The Recipe card's table layout — when the next delta changes the cards (backlog candidates 2 and 3).
- Comparing the old and new skill with real agents — with that same delta; it uses quota, so it asks
  first.
- Re-recording the terminal clips — after the release that carries this; `demo/README.md` publishes
  clips only from a released version.
- Matching option and saved names (`--answers`, `answer` in JSON output, `selected_fields`) — if the
  output protocol or the recipe format ever takes a new version for another reason.
Ledger: backlog candidate 1 settled; candidates 2–5, D39, A5, A7, C4 and the default model postponed, none due.
