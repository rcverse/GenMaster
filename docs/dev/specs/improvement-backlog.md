# Improvement backlog: answers easier to check, files easier to bring in

Status: from the owner's backlog of 24 December 2026, agreed as the direction on 26 December. Each item needs its
own approval. Its test is in `PRODUCT.md`: research needs it, and someone sorting support tickets could use it
without learning a research term. The owner holds the original, with its comparison of other tools. The behaviour
named here was tried on 0.5.0 on 26 December 2026.

D-001 to D-003 made the process trustworthy: what is sent, what is read, what it may cost. These items are about
the answers and the files.

## In D-005

- **G1. Keep every row in the finished file.** Three rows with one skipped gave a file of two, reported as `Partial no`
  and `complete`. A status column for skipped rows was dropped on 25 December as a new feature; the owner reversed
  that on 26 December.
- **G2. Read Excel and semicolon files.** `.xlsx` is refused. A semicolon file is accepted without a warning as one
  column, or refused with "extra values".
- **G3. Remove false alarms and dead ends.** A dated version of the same model counts as a mismatch, a run is not
  named as its preview said, and some remedies print `PROJECT RUN`.

## Next

- **G4. Check that quotes are real.** An answer column can be marked as a quote. GenMaster checks that it appears in
  that row's text, ignoring spacing and quotation marks, adds a yes or no column, and lists the "no" rows. Nothing is
  sent again by itself. Text only at first. A real quote shows where an answer came from, not that it is right.
  *Done when* an invented quote is always flagged, and a real one with different spacing never is. The request with
  the best evidence: two small studies, of 6 and 10 people.
- **G5. Show what a prompt change did.** First a summary sheet: how many rows changed, between which answers, and which
  rows. Then a column of a person's answers, and "matched 10 of 12" for each prompt. *Done when* the first sheet answers
  "is the new prompt better, and on which rows?" In `runs/compare.py`.
- **G6. Save a person's check of the answers.** A command writes random rows to a spreadsheet with "right or wrong" and
  "correct answer", with the model's answers hidden on request, and reads it back. It records whether the rows were
  random and the answers visible, and never overwrites the model's answer.
- **G7. Support local models openly.** An address on the same computer works; no page says so. Test with Ollama itself,
  then one short guide. *Done when* a new user can finish the tutorial with no paid key.
- **G8. Offer a quick way in.** Show `run one-shot` in the README and first in the tutorial. In setup ask for the data,
  prompt, model and response format, and list the defaults at the end. Setup asks for the model only under
  `Customize generation settings?`.

## Later

- **G9. Estimate tokens before a full run,** from the trial rows, always called an estimate. Start from
  [pricing-design-deferred.md](pricing-design-deferred.md).
- **G10. Write a one-page run report** a colleague can read. Waits for G5 and G6.
- **G11. Keep some rows back for a final check.** Offer to set sample rows aside, and warn when a later trial uses them.
  Waits for G5 and G6.

## Small fixes still open

- Say on the public pages why not to just ask an agent, and where GenMaster came from, in the owner's words.
- "Agent-native" on the home page breaks the plain voice.
- Link the home page from the README, PyPI and GitHub's website field.
- The home page does not follow dark mode. Not checked again: a line cut off on a 390-pixel screen, and an opening
  that grows when animation is off.

## Open question

How much checking belongs in GenMaster and how much in the separate research skill
([the memo of 12 October](2026-10-12-validation-workflow-skill-memo.md)). The backlog's answer: the tool supplies the
general parts, G4, G5, G6 and G11, and the skill holds the method. Settle it before G5.

## Left out on purpose

Rewriting prompts automatically, a full annotation platform, themes across rows, and research terms in the main tool.

## Evidence

MetaMate (2026, doi 10.1145/3772363.3798755), DocWrangler (2025, doi 10.1145/3746059.3747625), a study of
researchers' views of AI support (2026, doi 10.1145/3829807.3829820), and a large test of AI labelling
(arXiv 2509.08825, summary only). The rest are single forum posts, which show that a problem is real and not how
common it is.
