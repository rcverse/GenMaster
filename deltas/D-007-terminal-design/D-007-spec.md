# D-007 — one design for the terminal screens
D-007-terminal-design · depth: normal · 2026-12-27 · source: `docs/dev/specs/deferred-work.md`, "Deferred from D-006"

The owner, on 2026-12-27: "TUI colour platte looks awful on my ghostty", then "make a comprehensive tui polishing - refer to
envctl would be useful (alignment, structureality, layout, colours, etc)". The screens grew one command at a time and have no
written design. Newcomers meet them right after D-006's setup.

## The brief

**What you will get**
- Every screen follows one layout: a title, one sentence that says what happened or would happen, the facts, then what to do
  next. A command prints one title, where it prints up to three today.
- The facts are sorted by what they are about, under the same headings and icons on every screen, in the same order: ▤ Data,
  ◉ Recipe, ⇄ Model, ▶ Run, ▣ Files, → Next. A screen shows only the ones it needs, and a short one, such as an error, has none
  but the last. Counts of rows have marks: ✓ completed, ✗ failed, ○ waiting.
- The colours are GenMaster's own, each with the job that `DESIGN.md` gives it: Sky for headings and choices, Teal for
  commands, Leaf for success, Sand for warnings, Failure Red for failures. The title is the logo, with its orange chevron and
  full stop. The questions use the same colours.
- Every coloured word can be read on your Ghostty: at least 4.5 to 1 on the grey that its see-through background makes, where
  today's have 1.4 to 2.3. For that the brand's colours are a little lighter there, and darker on a light background.
- A long path is shown from `~` and stays in one piece, so that it can be copied. Today it is cut in the middle of a word.
- Settings that are not set take one line together, in place of up to eight lines that show only "–".
- The view of a running job has the same look. When a request is tried again, it leaves no broken copies of itself behind.
- The lists of commands in the help show whole sentences. Today most are cut off with "...".
- At 80 and at 50 columns nothing is cut off or out of line, and tests hold real screens to that.
- The rules are written down in `DESIGN.md`, so that a new command follows them.
- The docs pages and the home page show the new screens.

**What it will not do**
- What scripts and agents read with `--output jsonl` stays exactly as it is, and so do the exit statuses. A script that reads
  the screens meant for people will see other text.
- No fact, warning or approval question that a preview shows today goes away. The words for statuses, such as
  `failed_request`, stay, because the docs explain them.
- No new command, option or setting. What each command does, asks and saves stays the same.
- It does not become a full-screen program: screens stay in your scroll-back, as today.
- The short terminal clips on the docs pages are recorded again after the next release, as their own rule says.

**How you will be shown that it works**
- Each main screen before and after, on your grey background and on white, at 80 and 50 columns.
- The contrast of every colour, measured on both.
- The JSON output of the same commands before and after, compared.
- A run with retries, before and after.
- You try setup and one run in your own Ghostty, against a stand-in, at no cost.

**Your calls**
1. Which layout: A, today's sections tidied; B, the answer first; or C, section names in a side column? — I recommend B. One
   sentence answers "what happened?", and one list is quicker to scan than sections of two lines. A changes least and keeps
   the many headings. C is shortest, and has too little room in a narrow window. Shown: `look.py`. **Ruled:** "B but with some
   of A's clarity with icons and structurality (info classification)". Shown again as `look.py d`.
2. May the Chinese translation (D-004) wait until this is accepted too? — I recommend yes: this changes the recorded screens on
   15 pages. The other answer translates them twice. **Ruled:** "D004 can wait".
3. Which form of the brand's colours on a dark background: a little lighter, or exact? — I recommend lighter. Exact, they have
   2.6 to 3.8 to 1 on your grey, and the labels and failures are the weakest. Asked after the owner's "lgtm, but colour needs
   somethought - we have our accent colour and plattes?" Shown: `look.py d` and `look.py d exact`. **Ruled:** "lighter is better".

## The working contract

### Acceptance
1. One command prints one title. Beside the logo it stands on a bar of the headings' colour, with the icon of its subject; ⚙ is
   setup and ✗ an error. A plan followed by its result, or by the monitor, reads as one page; a later part has no
   second product title. An error that comes first has its own title.
2. Under the title stands one sentence that is true for the state shown. A failure has ✗ and a warning has ⚠, in words too.
3. Facts stand under the brief's headings, in its order, and each icon has one meaning everywhere. All facts of one screen
   share one label column, across its headings. A screen with up to four facts needs no heading over them. A value wraps
   under itself. Lists of records, answers, comparisons and tables
   follow the same grid.
4. One blank line stands under the title and opens each section, and the question that waits for its answer has one around it and
   one over its choices. None stands elsewhere, except in quoted content.
5. A path under the home folder starts with `~`. A path or a command never gets a line break or indentation inside it from
   GenMaster. Commands to run keep the workspace path as they have it today.
6. Unset values stand in one line that names them. A value that matters when unset, such as a missing key, keeps its row.
7. Colours: a palette for dark and one for light backgrounds, both made from the brand's hues by lightness alone. Dark: headings
   and choices `#bedefe`, commands `#ace5db`, success `#bbe5b3`, warnings `#f4d797`, failures `#ffcecf`, labels `#d9dad3`. Light:
   `#264263`, `#40776e`, `#51764a`, `#846a2b`, `#853e44`, `#536b87`. Values and plain sentences keep the terminal's own text colour; a sentence with a mark takes the mark's colour.
   Daidai `#ee7800` stands only in the title's chevron and full stop, which carry no meaning. On dark, each text colour has at least 4.5 to 1 on `#5e5f66`
   and on anything darker; on light, on `#ffffff` and `#fbf1c7`. This holds for 24-bit and for 256 colours. No text is `dim`.
8. The background is asked of the terminal once, before the first colour, and only when a person is at it: both ends are
   terminals, colour is on, and no input is waiting. No answer within a short time gives the terminal's basic colours. Keys
   typed ahead reach the question they were typed for, except one pressed in the instant of asking where the system refuses to
   put it back; that key is dropped, and never answers anything. The question's bytes never show, and never enter piped output.
9. `NO_COLOR`, `TERM=dumb`, a pipe and `--output jsonl` behave as today. No meaning rests on colour or a mark alone.
10. Marks stand in the margin, column 0: icons, `?`, `›`, ✓, ⚠, ✗ and the bar of a quotation. All words start at column 2, and only
    a command to copy stands at column 4. Labels take at least ten columns, so values start in one place on most screens. The
    questions use the palette and the same grid. Every question has the same parts in one order: the question, its step, the keys, then the choices
    or the place to type; a yes or no stays on one line. In setup and in a new recipe it stands under the heading of the fact it
    asks for. An answered question goes, and its answer stays as a fact, ✓ with a short label, in one column. A bar as wide
    as the list marks the choice that Enter takes.
11. The monitor has the title, the sentence, the bar and counts, what needs attention, recent rows and the log. Retry notices and
    a stop with Ctrl-C leave one whole frame. What Ctrl-C does stays.
12. Command lists in help show the whole first sentence, wrapped. Help stays plain text otherwise.
13. Every fact, warning, approval sentence and remedy on today's screens is on the new ones, word for word where a test or a
    page quotes it for consent.
14. JSON Lines output, exit statuses and saved files are byte for byte the same, apart from times and IDs.
15. Row data and responses still cannot send escape codes or pass for GenMaster's own text.
16. The docs pages, README and home page show recorded output of the new screens.

### Decisions
1. One page object owns the title, blank lines, columns, wrapping and paths; commands hand it parts in reading order. A new
   command then follows the rules by using it.
2. The dark palette is made for the worst case, a dark theme seen through transparency, because a terminal reports its theme's
   colour and not what the eye sees.
3. Basic colours are the fallback, because they are the user's own theme.
4. The brand's rule of one job for each colour holds in the terminal: orange is the logo and nothing else.
5. No new dependency: Rich and InquirerPy do this.

### Touched seams
- The CLI's presentation, prompts, views, progress monitor and guided flows; command help text.
- Truth files: `DESIGN.md` (the terminal), `README.md`, the pages under `docs/` with recorded output,
  `docs/reference/output.md`, `docs/commands/`, the home page's recordings, `PRODUCT.md` if it names a screen.
- Overlap: D-004 has translated pages with recorded screens. Call 2.

### Deferrals
- The terminal clips — after the next release, by `demo/README.md`'s rule.
- The security advisory's repairs, and the release — right after this delta.
Ledger: the terminal's design and the script that runs the suite in parts (first task) settled here; the terminal clips
postponed to the release; "fewer empty lines in `recipe.yaml`" is a file and not a screen, not due.
