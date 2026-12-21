---
name: GenMaster
description: One set of instructions, applied to every row of a CSV, each row on its own.
colors:
  ai: "#264263"
  ai-deep: "#1c3249"
  ai-soft: "#3a5677"
  ai-wash: "#e4e9ef"
  on-ai-quiet: "#c9d3df"
  kinari: "#f7f5ee"
  kinari-deep: "#efece3"
  paper: "#fcfbf7"
  paper-back-1: "#e7e3d8"
  paper-back-2: "#d6d1c3"
  sumi: "#1c1b19"
  sumi-2: "#3a3833"
  nezumi: "#63605a"
  nezumi-mark: "#ada9a1"
  rule: "#d8d3c6"
  asagi: "#245b55"
  fuji: "#5c506b"
  seiji: "#476340"
  karashi: "#7d6528"
  suo: "#853e44"
  daidai: "#ee7800"
typography:
  display:
    fontFamily: "Archivo, -apple-system, Segoe UI, sans-serif"
    fontSize: "clamp(2.5rem, 4.6vw, 5.5rem)"
    fontWeight: 780
    lineHeight: 0.96
    letterSpacing: "-0.025em"
    fontVariation: "\"wdth\" 118"
  headline:
    fontFamily: "Archivo, -apple-system, Segoe UI, sans-serif"
    fontSize: "clamp(2rem, 3.6vw, 3.25rem)"
    fontWeight: 750
    lineHeight: 1.02
    letterSpacing: "-0.02em"
    fontVariation: "\"wdth\" 116"
  title:
    fontFamily: "Archivo, -apple-system, Segoe UI, sans-serif"
    fontSize: "1.375rem"
    fontWeight: 700
    lineHeight: 1.2
    letterSpacing: "-0.01em"
    fontVariation: "\"wdth\" 110"
  body:
    fontFamily: "Archivo, -apple-system, Segoe UI, sans-serif"
    fontSize: "1.0625rem"
    fontWeight: 400
    lineHeight: 1.55
  label:
    fontFamily: "Archivo, -apple-system, Segoe UI, sans-serif"
    fontSize: "0.9rem"
    fontWeight: 650
    fontVariation: "\"wdth\" 78"
  mono:
    fontFamily: "JetBrains Mono, ui-monospace, Menlo, monospace"
    fontSize: "0.82rem"
    fontWeight: 450
    lineHeight: 1.62
spacing:
  gutter: "clamp(20px, 4vw, 56px)"
  wrap: "1320px"
  section: "clamp(72px, 9vw, 120px)"
  field: "14px 22px"
components:
  button-primary:
    backgroundColor: "{colors.ai}"
    textColor: "{colors.kinari}"
    padding: "12px 22px"
    height: "48px"
  button-primary-hover:
    backgroundColor: "{colors.ai-deep}"
  button-sheet:
    backgroundColor: "transparent"
    textColor: "{colors.kinari}"
    padding: "10px 16px"
    height: "44px"
  button-sheet-pressed:
    backgroundColor: "{colors.kinari}"
    textColor: "{colors.ai}"
  folder-tab:
    backgroundColor: "{colors.paper-back-2}"
    textColor: "{colors.sumi}"
    padding: "10px 14px 9px"
  folder-tab-selected:
    backgroundColor: "{colors.paper}"
  sheet:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.sumi}"
  field-label:
    textColor: "{colors.nezumi}"
    typography: "{typography.label}"
  option:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.sumi}"
    padding: "6px 14px"
  option-chosen-include:
    backgroundColor: "{colors.seiji}"
    textColor: "{colors.kinari}"
  option-chosen-maybe:
    backgroundColor: "{colors.karashi}"
    textColor: "{colors.kinari}"
  option-chosen-exclude:
    backgroundColor: "{colors.suo}"
    textColor: "{colors.kinari}"
  term:
    backgroundColor: "{colors.kinari}"
    textColor: "{colors.sumi}"
    typography: "{typography.mono}"
    padding: "18px 20px"
  route-switch-pressed:
    backgroundColor: "{colors.ai}"
    textColor: "{colors.kinari}"
    padding: "14px 26px"
    height: "52px"
  step-tab-selected:
    backgroundColor: "{colors.ai}"
    textColor: "{colors.kinari}"
    padding: "16px 20px"
    height: "60px"
---

# Design System: GenMaster

## Overview

**Creative North Star: "The Coding Sheet"**

GenMaster does one thing many times: it fills in the same form once for every record. The site is that form. Ruled paper sheets lie on a Deep Ai ground, each with labelled fields; the answer to a categorical question is a printed option box, and the chosen box is filled in its pigment. A visitor reads one record's sheet, flips through records, and turns the stack into the full table, so the product's unit of work is the page's unit of composition.

The world is printed, flat and exact. Depth comes from paper overlapping paper, never from blur. Colour is borrowed from the CLI itself: the same mineral pigments mark commands, positives, mixed results and limits in the terminal and on the page, so output transcribed from a real GenMaster run reads the same on a sheet as it did in the shell. Terminal output is printed on kinari, as a sheet among sheets; the page never stages a dark terminal screenshot.

It refuses the developer-tool landing page (centred headline, dark terminal screenshot, feature-card row) and the cream editorial broadsheet.

**Key Characteristics:**
- Deep Ai ground for the opening and closing regions; kinari and paper for every working surface.
- 1.5px sumi rules around sheets, 1px warm rules between fields.
- Square corners everywhere; no blurred shadows.
- One family, Archivo, set wide and heavy for headings and condensed for field labels.
- JetBrains Mono only where the text is literally typed or printed by a machine.
- Categorical answers in option boxes filled with seiji, karashi, suo or nezumi.

## Colors

An indigo ground and unbleached paper, with five muted mineral pigments taken from the CLI's own output colours.

### Primary
- **Deep Ai** (#264263): the ground of the masthead, hero, Get started region and footer; the fill of the primary button, the pressed route switch and the selected run step; the focus ring on paper; text selection.
- **Ai Night** (#1c3249): primary button hover and the footer ground.
- **Ai Soft** (#3a5677): inline code chips on the Ai ground and the row dividers inside the Ai column of the comparison table.
- **Ai Wash** (#e4e9ef): background of output columns and of the answers block on a sheet, marking what GenMaster wrote apart from what the user supplied.
- **Quiet Ai Text** (#c9d3df): secondary text, nav links and the outline of sheet buttons on the Ai ground.

### Secondary: the mineral pigments
- **Sabi-asagi** (#245b55): commands in transcribed terminal output.
- **Fuji-nezumi** (#5c506b): emphasised headings inside terminal output.
- **Seiji** (#476340): include, positive, success; the done portion of progress bars.
- **Karashi** (#7d6528): maybe, mixed, warning.
- **Suo** (#853e44): exclude, negative, and stated limits.

### Tertiary: the mark accent
- **Daidai** (#ee7800): the chevron and full stop of the logo mark, and nothing else. It is 3.6:1 on Deep Ai and 2.6:1 on Kinari, so it never carries text, UI or small marks on the page.

### Neutral
- **Kinari** (#f7f5ee): the page ground outside the Ai regions, the terminal sheet, the instruction field, and all text on Deep Ai.
- **Kinari Deep** (#efece3): the "Why" region ground, code chips on paper, the user's turns in a conversation, workbook headers.
- **Paper** (#fcfbf7): sheets, slips, option boxes and tables.
- **Paper Back 1 / Paper Back 2** (#e7e3d8 / #d6d1c3): the sheets visible beneath the top sheet, and unselected folder tabs.
- **Sumi** (#1c1b19): body text and the 1.5px sheet rule.
- **Sumi 2** (#3a3833): secondary paragraphs on paper.
- **Nezumi** (#63605a): field labels, row numbers, the agent and user speaker names, quiet terminal text, the neutral chosen option.
- **Nezumi Mark** (#ada9a1): the outline of the spreadsheet preview.
- **Rule** (#d8d3c6): 1px dividers between fields and rows; the empty track of a progress bar.

### Named Rules
**The CLI Pigment Rule.** A pigment means on the site what it means in the terminal: seiji for include or positive, karashi for maybe or mixed, suo for exclude, negative or a limit, asagi for a command. Never use a pigment for decoration or emphasis without that meaning.

**The Ai Wash Rule.** Ai Wash marks GenMaster's output columns and answers. User-supplied input stays on paper.

**The Mark-Only Accent Rule.** Daidai lives inside the logo files: the chevron and the full stop. It is never text, a UI colour, a highlight or a small mark on Kinari.

## Typography

**Sans:** Archivo variable (width 62–125%, weight 100–900, self-hosted woff2), falling back to -apple-system and Segoe UI. It carries every heading, label, button and paragraph; its width axis does the work other systems give to a second family.

**Mono:** JetBrains Mono, falling back to ui-monospace and Menlo, for literal commands, transcribed output, file paths and the setup prompt the visitor pastes into an agent.

**Logo letters:** Figtree ExtraBold (800), present only as outlines inside the logo SVGs. The site does not load it as a web font; it is artwork, and Archivo remains the only interface face.

### Hierarchy
- **Display** (780, clamp(2.5rem, 4.6vw, 5.5rem), line-height 0.96, -0.025em, width 118%): the hero headline only.
- **Headline** (750, clamp(2rem, 3.6vw, 3.25rem), line-height 1.02, -0.02em, width 116%): section headings. A quieter section heading drops to clamp(1.6rem, 2.4vw, 2.1rem) at the same weight and width.
- **Title** (700, 1.375rem, line-height 1.2, -0.01em, width 110%): card and sheet headings. Sheet heads sit in this wide register too (650 at 110%).
- **Body** (400, 1.0625rem, line-height 1.55): running text, measured at 32–46rem. Leads rise to 1.1–1.3rem.
- **Label** (650, 0.9rem, width 78%, Nezumi, sentence case): real form-field labels, table column heads and speaker names. Labels are never uppercased or tracked.
- **Mono** (450, 0.82rem, line-height 1.62): terminal sheets; 0.72rem in slips; inline code at 0.86em.

### Named Rules
**The Width Axis Rule.** Hierarchy is set by width as well as size: headings run wide (110–118%), labels run condensed (78%), body sits at normal width. A new element picks its register from this axis before reaching for a new size.

**The Literal Mono Rule.** Mono appears only where the characters are literally typed or printed by a machine. A heading, label or marketing phrase is never set in mono to look technical.

## Layout

A centred wrap of 1320px with a fluid gutter (clamp(20px, 4vw, 56px)). Sections breathe with fluid vertical padding of clamp(72px, 9vw, 120px). The hero splits into two equal columns, copy left and the sheet stack right; later sections use asymmetric two-column grids (5:7, 4:7, 7:5) that collapse to one column at 1080px. The run walkthrough is a single ruled sheet with a 280px step list beside its panel, which becomes a three-column grid of steps at 860px and two columns at 560px. Below 560px, sheets tighten their field padding from 14px 22px to 12px 16px and the paper backs halve their offset.

Fields inside a sheet stack vertically with 14px 22px padding and a 1px rule between them; everything on a sheet aligns to that inner edge.

## Elevation & Depth

The system is flat. Depth is shown only by sheets of paper lying on one another: the top sheet sits on two solid paper backs offset by 12px and 24px (6px and 12px on small screens), in Paper Back 1 and Paper Back 2. No blurred or translucent shadow appears anywhere.

**Shadow Vocabulary:** the only `box-shadow` is the selected folder tab's inset rule (`inset 0 1.5px 0 sumi, inset 1.5px 0 0 sumi, inset -1.5px 0 0 sumi`), which draws the tab's three ruled edges so it joins the sheet below.

**The Paper Overlap Rule.** Depth is paper overlapping paper: solid, offset, unblurred. If an element seems to need a shadow to stand out, it needs a rule or a paper tone instead.

## Shapes

Every corner is square; the system has no border radius. The one rounded form is the logo tile (radius 22 on its 100-unit grid), which belongs to the mark artwork and never transfers to interface elements. Form comes from rules: 1.5px sumi around sheets, tables, the route switch and the run sheet, and 1px Rule between fields and rows. Option boxes are 1.5px-ruled rectangles. Step numbers sit in 28px square boxes ruled in the current colour. Categorical marks in the spreadsheet preview lead with a 9px solid square of their pigment.

## Components

### Buttons
Printed and square. The **primary button** is Deep Ai with kinari text, 48px tall, 12px 22px padding, weight 600, darkening to Ai Night on hover over 0.2s. The **text button** is an underlined word ("Copy") beside inline code. The **sheet button**, used on the Ai ground for the record stepper and the table toggle, is transparent with a 1.5px Quiet Ai Text outline and kinari text; hover and the pressed state invert it to kinari with Ai text; disabled drops to 45% opacity.

### Folder tabs
Paper tabs above the stack. Unselected tabs are Paper Back 2, lightening to Paper Back 1 on hover; the selected tab turns Paper, gains its inset sumi rule on three sides and overlaps the sheet by 1.5px so tab and sheet read as one piece.

### Sheet (signature component)
A Paper panel ruled in 1.5px sumi. Its head carries the file name and a tabular record position ("Record 3 of 12") over a 1.5px rule. The instruction field sits on Kinari above a 1.5px rule; data fields follow with condensed Nezumi labels; GenMaster's answers sit together in an Ai Wash block. The same sheet can lay itself out as the full input and output table, with output columns washed in Ai Wash.

### Option boxes
Every categorical answer prints all its options as 1.5px sumi boxes on paper; the chosen box fills with its pigment (seiji, karashi, suo, or nezumi for a neutral answer) and its text turns kinari at weight 600. When a record fills in, chosen boxes stamp in over 0.5s and text answers write in left to right over 0.6s.

### Terminal sheet
Transcribed GenMaster output in mono on Kinari, framed by a 1px Rule, never a dark window. Prompts and labels are Nezumi, commands Sabi-asagi at 600, headings Deep Ai or Fuji-nezumi at 700, success Seiji, warnings Karashi. Progress bars draw their done portion in Seiji over a Rule-coloured track.

### Route switch and run steps
The route switch ("With your agent" / "In the terminal") is a pair of 52px buttons inside a 1.5px sumi frame; the pressed one fills Deep Ai. The run's step list is a column of 60px tabs with numbered square boxes; the selected step fills Deep Ai with kinari text.

### Slip
A Paper card on the Ai ground holding the setup prompt in a ruled mono block on Kinari, followed by the primary copy button.

### Logo
The mark is ">Gen." and the wordmark ">GenMaster.", set in Figtree ExtraBold (800) outlines tracked at about -0.02em. The chevron and the full stop are Daidai; the letters are Kinari on Deep Ai, or Deep Ai on light grounds. The chevron is plain, with each end cut square to its arm and a sharp mitred tip. At 29-unit type its stroke is 5 units, matching Figtree's stems; its centreline spans the cap height, with the apex on the cap-height midline; its tip sits 3.5 units (about 0.12em) from the G's glyph origin, 4.4 units from the G's bowl.

- **logo.svg:** ">Gen." in Kinari letters on a Deep Ai tile, rx 22 on a 100 grid.
- **logo-light.svg:** Deep Ai letters on a Kinari tile with a 1px Rule (#d8d3c6) hairline.
- **favicon.svg, icon-16.png, icon-32.png, icon-180.png:** ">." alone in Daidai on the Deep Ai tile.
- **wordmark.svg:** ">GenMaster." in Kinari letters, for Deep Ai grounds.
- **wordmark-dark.svg:** Deep Ai letters, for light pages.

The page carries no og:image until a social card is made from the mark.

### Navigation
A 76px masthead on Deep Ai: wordmark.svg at 26px high on the left, plain Quiet Ai Text links on the right that turn kinari and underline on hover. The footer repeats the wordmark at 20px high on Ai Night.

## Do's and Don'ts

### Do:
- **Do** set field labels, column heads and speaker names in Archivo at width 78%, weight 650, Nezumi (#63605a), in sentence case.
- **Do** print terminal output on Kinari (#f7f5ee) with a 1px Rule (#d8d3c6) frame, transcribed from real GenMaster output.
- **Do** fill a chosen option with the pigment that carries its meaning in the CLI: Seiji (#476340) include, Karashi (#7d6528) maybe, Suo (#853e44) exclude.
- **Do** rule sheets and tables in 1.5px Sumi (#1c1b19) and divide fields with 1px Rule (#d8d3c6).
- **Do** keep every corner square and show depth only by solid offset paper backs.
- **Do** turn off every animation and transition under `prefers-reduced-motion: reduce`.

### Don't:
- **Don't** use small, tracked, uppercase labels, kickers or eyebrows above headings.
- **Don't** use dot-separated chips, section numbers as decoration, or italic accent words in headings.
- **Don't** set anything in JetBrains Mono that is not a literal command, output, path or prompt.
- **Don't** show a dark terminal window or screenshot.
- **Don't** add a blurred shadow or a border radius.
- **Don't** use a pigment colour for decoration without its CLI meaning.
- **Don't** use Daidai (#ee7800) outside the logo mark: never as text, UI colour or a small mark on Kinari.
- **Don't** introduce a second sans or display family; Archivo's width axis provides the range.
