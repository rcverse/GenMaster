---
name: GenMaster
description: Batch LLM jobs, set up as a recipe and kept as plain files.
colors:
  ink: "#264263"
  deep: "#1c3249"
  mid: "#4d6a8c"
  quiet: "#536b87"
  soft: "#8fa6be"
  edge: "#c4cfdb"
  tint: "#dbe3ec"
  wash: "#edf1f5"
  paper: "#fdfdfc"
  sheet: "#ffffff"
  mark: "#dbe9f7"
  added: "#e4eefa"
  sky: "#a9cdf2"
  pen: "#c04a00"
  pen-on-dark: "#ffb765"
  daidai: "#ee7800"
  include: "#b7c5b3"
  on-include: "#22351e"
  maybe: "#d3c6a2"
  on-maybe: "#40330f"
  exclude: "#d2b7b9"
  on-exclude: "#53232a"
  failure: "#853e44"
  night: "#16191d"
  night-bar: "#23282e"
  night-line: "#3a4149"
  night-text: "#ece8de"
  night-dim: "#a5a69f"
  leaf: "#a3cc9b"
  sand: "#dfc283"
  teal: "#8fc7bd"
typography:
  display:
    fontFamily: "Archivo, -apple-system, Segoe UI, sans-serif"
    fontSize: "clamp(2.9rem, 8.7vw, 10.2rem)"
    fontWeight: 620
    lineHeight: 0.86
    letterSpacing: "-0.04em"
  headline:
    fontFamily: "Archivo, -apple-system, Segoe UI, sans-serif"
    fontSize: "clamp(2.2rem, 6.1vw, 6.6rem)"
    fontWeight: 620
    lineHeight: 0.92
    letterSpacing: "-0.04em"
  headline-held:
    fontFamily: "Archivo, -apple-system, Segoe UI, sans-serif"
    fontSize: "40px"
    fontWeight: 620
    lineHeight: 0.92
    letterSpacing: "-0.035em"
  title:
    fontFamily: "Archivo, -apple-system, Segoe UI, sans-serif"
    fontSize: "clamp(1.4rem, 2vw, 2rem)"
    fontWeight: 680
    lineHeight: 1.08
    letterSpacing: "-0.025em"
  body:
    fontFamily: "STIX Two Text, Times New Roman, serif"
    fontSize: "1.16rem"
    fontWeight: 400
    lineHeight: 1.42
  intro:
    fontFamily: "STIX Two Text, Times New Roman, serif"
    fontSize: "clamp(1.2rem, 1.55vw, 1.55rem)"
    fontWeight: 400
    lineHeight: 1.3
  label:
    fontFamily: "Archivo, -apple-system, Segoe UI, sans-serif"
    fontSize: "1rem"
    fontWeight: 600
  mono:
    fontFamily: "JetBrains Mono, ui-monospace, Menlo, monospace"
    fontSize: "0.82rem"
    fontWeight: 450
    lineHeight: 1.55
  hand:
    fontFamily: "Nanum Pen Script, Segoe Print, cursive"
    fontSize: "1.75rem"
    fontWeight: 400
    lineHeight: 1
spacing:
  pad: "clamp(18px, 2.6vw, 44px)"
  gap: "clamp(16px, 1.8vw, 28px)"
  room: "clamp(64px, 6vw, 108px)"
  under: "clamp(36px, 4.2vw, 68px)"
components:
  copy-button:
    backgroundColor: "{colors.ink}"
    textColor: "{colors.sheet}"
    width: "78px"
  copy-button-hover:
    backgroundColor: "{colors.deep}"
  send-button:
    backgroundColor: "{colors.sky}"
    textColor: "{colors.deep}"
    padding: "0 16px"
    height: "40px"
  send-button-hover:
    backgroundColor: "{colors.sheet}"
  section-tab:
    textColor: "{colors.quiet}"
    height: "46px"
  section-tab-selected:
    textColor: "{colors.ink}"
  window:
    backgroundColor: "{colors.night}"
    textColor: "{colors.night-text}"
    typography: "{typography.mono}"
  window-bar:
    backgroundColor: "{colors.night-bar}"
    textColor: "{colors.night-dim}"
  file:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.deep}"
  spreadsheet:
    backgroundColor: "{colors.sheet}"
  spreadsheet-added:
    backgroundColor: "{colors.added}"
  answer-include:
    backgroundColor: "{colors.include}"
    textColor: "{colors.on-include}"
  answer-maybe:
    backgroundColor: "{colors.maybe}"
    textColor: "{colors.on-maybe}"
  answer-exclude:
    backgroundColor: "{colors.exclude}"
    textColor: "{colors.on-exclude}"
---

# Design System: GenMaster

## Overview

**Creative North Star: "One Ink"**

The page looks printed in a single ink. Headings, text, rules and icons are shades of the brand indigo on near-white paper, and very large headings do most of the work. Because the page itself is so restrained, the things on it can look like what they are: a spreadsheet is a sheet of white paper, a recipe is a pair of plain files, and software is a dark window.

A person has been over the page with a pen. Orange handwriting points at the line that matters, and a pale blue highlighter marks the words to catch when skimming. These explain; they are never there to fill a space.

Demonstrations are real. What a window shows was recorded from GenMaster, and it plays out in the order it happens: a prompt is sent, a request is assembled from the reader's own files, a response comes back and lands in their spreadsheet.

**Key Characteristics:**
- One indigo in many shades; every other colour has a single job.
- Very large, tight Archivo headings over quiet serif text.
- Three materials that never mix: white paper for the reader's data, ruled files for the recipe, dark windows for software.
- Orange handwriting explains, and light blue marks what was added.
- Square corners throughout, with a soft shadow only under things that lie on the page.

## Colors

One indigo and its tints on near-white, with a few colours that each mean one thing.

### Primary
- **Deep Ai** (#264263): headings, icons, solid buttons, the opening demo's ground and the closing section. It is the ink the page is printed in.
- **Ai Night** (#1c3249): body text, and the hover of a solid button.
- **Mid Ai** (#4d6a8c): secondary text in the recipe's files, and a paper that was sent again.
- **Quiet Ai** (#536b87): unselected section tabs, notes and other quiet text. It is the lightest shade that may carry text.
- **Soft Ai** (#8fa6be): dashed outlines, table head rules and disabled icons. It does not carry text the reader needs.

### Secondary: what was added
- **Highlighter** (pale blue, drawn as an uneven pen stroke): the words to catch in a paragraph, and the lines a step adds to a recipe.
- **Added Blue** (#e4eefa): the columns GenMaster adds to a spreadsheet.
- **Sky** (#a9cdf2): in dark windows, values that came from the reader, and the Send button. [The terminal](#the-terminal) has its own use.

### Tertiary: pen, responses and failure
- **Pen Orange** (#c04a00 on paper, #ffb765 in dark windows): handwriting only.
- **Daidai** (#ee7800): the chevron and full stop of the logo, and nothing else. It is 2.8:1 on Paper, so it cannot carry text.
- **Include, Maybe and Exclude** (#b7c5b3, #d3c6a2, #d2b7b9): muted green, mustard and red behind a response, each with its own dark text.
- **Failure Red** (#853e44): a paper that failed.

### Neutral
- **Paper** (#fdfdfc): the page and the recipe's files.
- **Wash** (#edf1f5): alternate sections, and the ground behind a command to copy.
- **Sheet White** (#ffffff): the reader's spreadsheet.
- **Edge** (#c4cfdb): 1px rules around files and between their parts.
- **Night** (#16191d), **Night Bar** (#23282e) and **Night Line** (#3a4149): a window, its title bar and its rules, with warm text (#ece8de) and dim text (#a5a69f).
- **Leaf** (#a3cc9b), **Sand** (#dfc283) and **Teal** (#8fc7bd): inside windows only. Leaf is success and the model's response, Sand is waiting or a question, Teal is a key or a command.

### Named Rules
**The One Job Rule.** A colour that is not a shade of the ink means one thing everywhere. If a new element needs a colour to stand out, use size, weight or space instead.

**The Orange Is Handwriting Rule.** Orange appears in handwriting and in the logo. It is never a button, link, border or background.

**The Added Is Blue Rule.** Light blue marks what was added: words worth noticing, lines new to a recipe, columns GenMaster wrote. What the reader brought stays white.

## Typography

**Display Font:** Archivo variable, self-hosted, falling back to the system sans.
**Body Font:** STIX Two Text, falling back to Times New Roman.
**Mono Font:** JetBrains Mono, for text a person types or a machine prints.
**Handwriting:** Nanum Pen Script, for notes.

Archivo is set large and tight, so a heading reads as a shape. STIX Two Text keeps the explanation calm beneath it, and its italic marks the words of a prompt wherever a prompt is quoted.

### Hierarchy
- **Display** (620, clamp(2.9rem, 8.7vw, 10.2rem), 0.86, -0.04em): the opening headline.
- **Headline** (620, clamp(2.2rem, 6.1vw, 6.6rem), 0.92, -0.04em): every section heading, usually over two lines.
- **Held headline** (620, 40px, one line): the same heading once it has shrunk beneath the menu bar.
- **Title** (680, clamp(1.4rem, 2vw, 2rem), 1.08, -0.025em): headings inside a section.
- **Intro** (400, clamp(1.2rem, 1.55vw, 1.55rem), 1.3): the paragraph beside a section heading, four columns wide.
- **Body** (400, 1.16rem, 1.42): running text, kept under about 61rem even on wide screens.
- **Label** (600, about 1rem, Archivo): menu, tabs, buttons and window titles.
- **Mono** (450, 0.78 to 0.84rem, 1.42 to 1.6): commands, output, YAML and requests, with ligatures off.
- **Handwriting** (400, 1.3 to 1.8rem, 1): notes of a few words.

### Named Rules
**The Same Heading Rule.** Every section heading is the same size and weight. A section that needs room takes it from its spacing or its demonstration, never from its heading.

**The Literal Mono Rule.** Mono is for characters that are typed or printed by a machine. It is never used to make a label look technical.

## Layout

Content runs the full width of the window inside a side margin of clamp(18px, 2.6vw, 44px), on twelve columns with a gap of clamp(16px, 1.8vw, 28px). A section heading takes columns 1 to 8 and its introduction columns 9 to 12, aligned to the heading's last line. Every section has the same space above its heading (clamp(64px, 6vw, 108px)). Paper and Wash alternate as section grounds.

Demonstrations are sized to fit one screen with their heading. From 1161px wide, the headings of the first three sections shrink to one line under the 56px menu bar as their demonstration arrives, and the two arrows in the right margin step through the page's views. The walkthrough of a recipe is the one place where the page briefly holds still.

Below 1160px the menu moves to its own row, which stays on screen, and headings stay as they are. At 1000px the twelve columns become one. A demonstration is then taller than the screen, so it rests in its finished state and has no playback buttons; its notes and highlights are still drawn as they come into view. The opening demonstration fits a phone held upright, and plays at every size. At 640px tables drop the columns they can spare, and the menu uses one word for each section so that all five fit.

In one column nothing scrolls inside the page except the opening demonstration, and everything a person taps on its own is at least 44px high.

**The Steady Frame Rule.** A window keeps one size from its first frame to its last, and nothing below it moves. Content appears, scrolls or is replaced inside the frame.

## Elevation & Depth

Most of the page is flat ink on paper. Only things that lie on the page cast a shadow: a window, a sheet of paper, or a value travelling between them.

**Shadow Vocabulary**
- **Window** (`box-shadow: 0 1px 2px rgb(20 35 55 / .3), 0 12px 22px rgb(20 35 55 / .16)`): dark windows.
- **Sheet** (`filter: drop-shadow(0 0 1px rgb(20 35 55 / .45)) drop-shadow(0 6px 12px rgb(20 35 55 / .12))`): the spreadsheet, following its uneven edge.
- **Travelling value** (`box-shadow: 0 6px 14px rgb(16 30 48 / .28)`): a value on its way from a file to a request.

Selection is an ink line 3px thick beneath the word, not a raised or filled tab.

## Shapes

Corners are square. The recipe's files have a 1px Edge rule. The spreadsheet has no rule: its outline is slightly uneven, as if cut by hand, with faint creases running through paper and print alike. A place that is waiting for something has a dashed Soft Ai outline.

Icons are drawn as 1.5 to 2.2px strokes with square ends. Handwriting has its own arrows, drawn as loose pen strokes with round ends.

## Components

### Buttons
Square and plain. **Copy** is a solid Deep Ai block (78px wide) joined to the text it copies, turning Ai Night on hover. **Send** is Sky with Ai Night text (40px high), and is the only element that glows, because the opening demonstration waits for it. **Playback** buttons are bare icons (44 by 40px) with a faint ground on hover: pause or play, then replay, which is always present. Keyboard focus is a 2px ink outline, offset by 3px, and white or Sky on dark grounds.

### Tabs
Words in a row, with no boxes. The selected one is ink with a 3px line beneath it, and the others are Quiet Ai. In windows and on Deep Ai, the same tabs use white.

### Navigation
A 56px bar on Paper that stays in place: the wordmark at 23px high, five section names, Docs, GitHub. The section being read has the 3px line.

### Software window (signature component)
A Night panel with a Night Bar title bar that says what the window is, and what it belongs to on the right. It holds conversations, terminals, requests and run records. Lines arrive in the order they really happen.

### Recipe files (signature component)
The recipe is shown as the files GenMaster saves: a title bar with the file name in mono, then the prompt in serif italic or the YAML with line numbers. Files sit on Paper with a 1px rule. A step's new lines are highlighted.

### Spreadsheet (signature component)
Sheet White with an uneven edge and light creases, set in Archivo. The reader's columns stay white, and GenMaster's arrive in Added Blue. The row being followed is bold.

### Responses
A word on a flat block of its colour, at least 4.9rem wide so that a column of responses lines up. The word is always there; colour is never the only signal.

### Handwritten note
A few words in Pen Orange, usually with an arrow to the exact thing they explain. Notes are written on from left to right when they come into view.

### Logo
The wordmark is a chevron, "GenMaster" and a full stop, in Figtree ExtraBold outlines. The chevron and full stop are Daidai; the letters are Deep Ai on light grounds (`wordmark-dark.svg`) and near-white on Deep Ai (`wordmark.svg`). `logo.svg` and `logo-light.svg` hold the short ">Gen." mark. The favicon and icons in `site/static/` hold ">." alone. `site/static/social.png` is the preview image for shared links.

## Documentation

The documentation uses the same ink, fonts and materials, set smaller and quieter, because people come to it to read and to look things up. Its styles are in `site/docs/theme/assets/docs.css`, and `site/docs/pages.py` makes its windows, forms and step strip from plain Markdown when the site is built.

### Type and layout
- **Page heading:** Archivo 620, clamp(2.1rem, 5.4vw, 3.7rem), 0.94, -0.04em. The paragraph under it is one size larger than the text.
- **Section heading:** Archivo 640, clamp(1.45rem, 2.4vw, 1.8rem). The Same Heading Rule belongs to the home page. Here headings have levels.
- **Text:** STIX Two Text at 0.94rem, at most 35rem wide. Windows, files and tables use the full width of the column.
- **Commands as headings:** a command, option or status is set in mono wherever it is named, in headings, the menu and tables too.
- The home page's 56px bar and side margin stay. The menu is on the left, the page's own contents on the right.

### Materials
- **Terminal window:** everything to type. The command is on a Night Bar strip after a `$` that cannot be selected, with the solid Copy button joined to it. Teal is the program, white the command, Sand the options, and Sky with a dashed line the words the reader replaces. What GenMaster printed is beneath on Night, coloured with the dark terminal palette from [The terminal](#the-terminal): Sky title bar and section headings, Pen Orange chevron and full stop on the Sky title bar, Teal commands, Leaf success, Sand warnings, Failure Red errors, light-grey labels and warm values. Non-GenMaster output stays plain.
- **File:** a prompt, YAML or JSON, on Paper with an Edge rule and its name on top. A named text file is in serif italic, as a prompt is on the home page.
- **Form of a command:** two Edge rules with no ground and no Copy button, because it is not something to paste.
- **Table:** Archivo, with a 2px ink line under the head. On a phone each row becomes a short list, with the column's name before each value.

### Finding your place
- **Step strip:** the six steps of a job across the top of a step page, each under a 3px line. The current one is ink and the others are Tint. The steps are numbered, here and in the menu, because their order is the point. Nothing else is numbered.
- **Menu:** the selected page has the 3px ink line at its left.

### Emphasis
- The highlighter marks bold words in a paragraph, once or twice a page. In a list, bold only names the item.
- There is no handwriting. A page of instructions has nothing for it to point at.

### Dark mode
The same ink with the lamp off: #111c28, darker than Ai Night, as the paper and tints of the indigo as the print. Windows keep their colours and gain a Night Line outline.

## The terminal

What the CLI shows a person. `src/genmaster/cli/page.py` holds these rules, and a command follows them by handing it parts.
`tests/e2e/test_screens.py` holds real screens of every command to them, at 80 and at 50 columns, and fails for a command that
has none there. `--output jsonl` is a contract of its own and has no design.

**One command is one page.** It has one title, one sentence that says what happened or would happen, the facts, then what to do
next. A preview, the view of the running job and the result are parts of the same page: each later part starts with its own
sentence, and the title stands once, at the top.

The title stands on a bar beside the logo, with the icon of its subject: the icons of the headings below, ⚙ for setup and ✗ for an
error. Without colour there is no bar, and the icon and the words stay.

```text
❯ GenMaster.  ▶ Run result

⚠ 2 rows have a response, 2 failed, and 8 have not been sent.

▶ Run
  Rows        ✓ completed 2   ✗ failed_request 2   ○ pending 8
  State       needs_resolution
  Name        v2-production-20261227-103044

→ Next
  Review the failed rows
    genmaster run resolve review v2-production-20261227-103044
```

### The sentence
It is true for the state shown, and gives the numbers. What stops a send comes first. A mark says how it went: ✓ done,
⚠ to look at, ✗ failed. A preview says that nothing has been sent.

### Headings
Facts are sorted by what they are about, always in this order. A page has only the ones it needs, and up to four facts need none.

| Heading | Holds |
|---|---|
| ▤ Data | Rows, columns and files that go in, and responses |
| ◉ Recipe | Prompt, response and schema |
| ⇄ Model | Service, model, key and what each request adds |
| ▶ Run | Name, state, counts, pace and possible charges |
| ▣ Files | Where things were saved |
| → Next | Commands to run, each with its reason |

An icon means its heading everywhere. A list, such as the rows that need attention, has a heading of its own with the icon of what it
is about.

### Grid
- Marks stand in the margin, column 0: the title's chevron, icons, `?`, `›`, ✓, ⚠, ✗, bullets and the bar of a quotation.
- All words start at one edge, column 2: sentences, headings, labels, questions, keys, choices and typed text. Only a command to copy
  is one step further in, at column 4.
- All facts of one part share one label column. It is at least ten wide, so values start at column 14 on most screens. A command
  that asks says how long its labels can be, and its whole page keeps that column. A value wraps under itself, and stands under its
  label when there is no room beside it.
- One blank line stands under the title, and opens a section or a later part. Quoted data keeps its own.
- Settings that are not set share one line, `Not set`. A value that matters when it is missing, such as a key, keeps its row.
- Paths start at `~`. Paths, commands, names and addresses are never broken by GenMaster, so that they copy whole. Only a path or
  a name that holds one of our own marks is wrapped like other words, because marks in the margin are ours alone.

### Questions
A question asks for a fact, so in setup and in a new recipe it stands under the heading of that fact. While it waits, it stands apart:

```text
⇄ Model

? Which model should answer?   5 of 6
  ↑↓ to move, Enter to choose.

› Google Gemini              needs a key
  OpenAI                     needs a key
  A model on this computer   such as one in Ollama; no key
  Another service            that takes OpenAI's format
```

- Every question has the same parts in the same order: the question in bold, its step where the steps are counted, the keys, one
  blank line, then the choices or the place to type. A yes or no stays on one line.
- Choices stand in two columns: the name, and what it means in the colour of labels. The bar marks the one that Enter takes. It is
  as wide as the list, and no wider.
- Why an answer is refused stands under the keys.
- An answered question goes, and its answer stays as a fact: ✓, a short label and the answer in bold. The answers of one command
  share a column. A question that is a whole sentence keeps its words. An answer that is refused gets no ✓. A key is never shown.
- An approval to send or to delete is typed, and stays on the screen as it was asked and answered. A key pressed before the question
  stood there does not answer it.
- The list shortens a long name, so the whole name stands above the question under its number. In a low window the list shrinks, and
  a warning above the question stays in view.

### Colours
The brand's hues, each with its one job. Lightness alone is changed, until a word has at least 4.5 to 1.

| Job | On dark | On light | 256 colours |
|---|---|---|---|
| Headings and choices (Sky, Deep Ai) | #bedefe | #264263 | 189 · 24 |
| Commands (Teal) | #ace5db | #40776e | 158 · 23 |
| Success (Leaf) | #bbe5b3 | #51764a | 193 · 22 |
| Warnings (Sand) | #f4d797 | #846a2b | 222 · 94 |
| Failures (Failure Red) | #ffcecf | #853e44 | 224 · 88 |
| Labels | #d9dad3 | #536b87 | 253 · 60 |

The bar is filled with the colour of choices, with Deep Ai words on dark and white words on light. It means "you are here": the title
of the screen, and the choice that Enter takes.

A colour that is far enough from the background can still be close to the theme's own text. So bold, position and marks tell the
parts apart, and colour helps.

Values and plain sentences keep the terminal's own text colour. A sentence with a mark takes the mark's colour. Daidai is the chevron and the full stop of the title, and nothing else.
No text is dim. A colour or a mark never says something alone: the words are always there.

The dark colours are made for #5e5f66, a dark theme behind a see-through window, because a terminal reports its theme and not what
the eye sees. GenMaster asks the terminal for its background once, just before the first colour. Without an answer, with fewer than
256 colours, or on a system that lets no program put back a key typed meanwhile, as many Linux systems, it uses the terminal's own
basic colours. `NO_COLOR`, a pipe and `TERM=dumb` get none.

### The running job
One region is redrawn: the sentence, the bar and counts, what needs attention, recent rows and the log. Only one thread draws, so a
notice changes what there is to draw and never writes past it. At the end one last frame stays.

### Text from outside
Two different names never look the same: a name with spaces that a reader could miss stands in “quotes”, and a character that cannot be
seen is written out. Every line of a quotation has the bar, a long word included. Only our own words give a command to copy. Row data, responses and long prompts stand behind a bar, `│`. Names and messages from outside stay on one line of ours. Every control
code is taken out before a line is shown.

## Do's and Don'ts

### Do:
- **Do** print the page in shades of Deep Ai (#264263), and let size and space make the hierarchy.
- **Do** show software in dark windows, the recipe as its real files, and the reader's data on white paper.
- **Do** mark what was added in light blue, and leave what the reader brought white.
- **Do** record commands, requests and output from GenMaster, and say that the papers, responses and model name are made up.
- **Do** keep each frame the same size while its contents change.
- **Do** start a demonstration once the reader has stopped to look, and keep replay in view.
- **Do** show the finished state without movement under `prefers-reduced-motion: reduce`. The opening demonstration keeps its frame there, and scrolls inside it.
- **Do** test with the separate clicks of a mouse wheel as well as a trackpad.

### Don't:
- **Don't** use orange for anything except handwriting and the logo.
- **Don't** put a small label above a heading, number sections, or string words together with dots.
- **Don't** make one section's heading smaller than the others to gain space.
- **Don't** round corners or add gradients.
- **Don't** make paper look crumpled: the creases should be noticed second.
- **Don't** let hovering interrupt an animation.
- **Don't** set anything in JetBrains Mono that is not typed or printed by a machine.
- **Don't** explain how LLM calls work; show what the reader gives and what comes back.
