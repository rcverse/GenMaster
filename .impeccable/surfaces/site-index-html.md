---
version: 1
slug: "site-index-html"
primary_target: "site/index.html"
related_targets: ["site/style.css","site/site.js"]
---

# Surface brief: GenMaster public site

Scope: `site/index.html`, `site/style.css`, `site/site.js` (static, no build step).
Mode: Persuade.
Audience: script writers who want reusable infrastructure, and people who do not write scripts and work through a coding agent. Both are first-class.
Job: a cold visitor sees within one viewport what GenMaster does (one instruction, every row on its own, answers back as columns), then watches one real run in the route that suits them, then starts.
Proof: the twelve invented caffeine abstracts, the v2 instructions and schema, scripted answers from `demo/answers.jsonl`, and CLI output transcribed from GenMaster 0.2.0 against the local demo server (21 December 2026). No testimonials, counts, benchmarks or prices.
Constraints: owner-approved palette (Deep Ai #264263, kinari #F7F5EE, sabi-asagi #245B55, fuji-nezumi #5C506B, seiji #476340, karashi #7D6528, suo #853E44, sumi #1C1B19, nezumi #63605A / #ADA9A1). No dot-separated chips, eyebrows, section numbers, mono status labels or italic accent words. Pilot is a clause, never a headline. The onboarding prompt stays install-only, verbatim from the README.
Open decisions: final logo mark (owner generating concepts); whether to remove the unused Inter, backdrop and social files from `site/`.

## Direction contract

THESIS: The page is a coding sheet: the same form, filled in once for every record. It refuses the developer-tool landing page (centred headline, dark terminal screenshot, feature-card row) and the cream editorial broadsheet of the previous drafts.

OWN-WORLD: Deep Ai is the ground of the opening and closing regions; kinari sheets lie on it as the working surfaces, stacked by flat overlap with no shadows. Sheets are ruled in 1.5px sumi with labelled fields; categorical answers sit in printed option boxes, the chosen one filled in its pigment (seiji include, suo exclude, karashi maybe). Archivo carries everything: wide and heavy for headlines, condensed and in sentence case for real form-field labels. JetBrains Mono appears only for literal commands and output.

STORY: The visitor reads one record's sheet and sees the answer filled in, flips through records and tasks, and turns the stack into the full table. They then follow the same twelve-row screening run on either "With your agent" or "In the terminal", step by step, see what GenMaster keeps on disk, and copy either the agent setup prompt or the install command.

FIRST VIEWPORT: Deep Ai ground, 12-column grid. Columns 1–5: headline in Archivo bold ~5.5rem, one-sentence description, primary action "Copy the setup prompt" (copies the README onboarding prompt) with the install command as the second action. Columns 6–12: the sheet stack with folder tabs for four example tasks, opening on the survey-responses sheet, with a record stepper and a "Show all rows" control that lays the stack out as the input/output table. Survey responses lead because the owner positions GenMaster as general-purpose; the caffeine abstracts carry the walkthrough and stay one tab of four in the hero.

FORM: Coding sheet, position 1 of my grounded list (chosen by the owner as Impeccable's pick over the rolled direction); seed:74d7d843e23ad6f1.

FINISH: "unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance"
