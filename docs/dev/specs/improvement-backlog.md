# Improvement backlog: answers easier to check, files easier to bring in

Status: from the owner's backlog of 24 December 2026, agreed as the direction on 26 December. Each item needs its
own approval. Its test is in `PRODUCT.md`: research needs it, and someone sorting support tickets could use it
without learning a research term. The owner holds the original, with its comparison of other tools. The behaviour
named here was tried on 0.5.0 on 26 December 2026.

D-001 to D-003 made the process trustworthy: what is sent, what is read, what it may cost. D-005 did G1 to G3: every
row stays in the exported file, and Excel, semicolon and tab files can be brought in. D-006 did G7 and G8: a
short setup, and models on the user's own computer. The items left are mostly about checking the answers.

Three to five newcomers try D-006's way in first. G4 is due after that, then G5 and G6.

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

## Later

- **G9. Estimate tokens before a full run,** from the trial rows, always called an estimate. Start from
  [pricing-design-deferred.md](pricing-design-deferred.md).
- **G10. Write a one-page run report** a colleague can read. Waits for G5 and G6.
- **G11. Keep some rows back for a final check.** Offer to set sample rows aside, and warn when a later trial uses them.
  Waits for G5 and G6.

## Small fixes still open

- Set the website link, the description and the topics on the GitHub page. Due before promotion, on the owner's
  go-ahead.
- The home page does not follow dark mode. Due when the owner asks, or before wide promotion.
- Show one example with a real provider's answers. Due with G4.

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
