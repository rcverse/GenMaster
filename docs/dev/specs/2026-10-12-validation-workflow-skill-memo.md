# Validation-first workflow skill memo

Date: 2026-10-12

Status: direction approved by the user on 2026-10-12; not started. This memo is the input to
that skill's design discussion. It replaces phase-10 slice 4b (a research reference inside the
`genmaster` skill and a README research section); see
phase-10 spec section 6.4 (retired to git history: `git show
fb83c16:docs/specs/2026-10-09-phase-10-spec.md`).

## Decision

Build a standalone, domain-neutral agent workflow skill for applying an LLM to many records
with evidence that the results can be trusted. GenMaster runs its LLM steps. Research coding
is its prominent use, but the same discipline governs screening, extraction and industry
labelling, so the skill does not assume an academic user.

- **Home.** Outside GenMaster's package. The recommended home is the user's skills repository
  (`rcverse-custom-skills`), beside `research-investigation`, under that repository's own
  process. Method guidance changes with the methods literature; GenMaster's skill changes
  with its commands. Separate homes let each keep its own version.
- **Seam with the `genmaster` skill.** The workflow skill owns the method: gold labels,
  partitions, freezing, agreement, the review line and reporting. It hands every LLM step to
  the `genmaster` skill and speaks only in GenMaster's concepts (project, recipe, sample set,
  run, export), never in flags, so command details stay in one owner. The `genmaster` skill
  knows of the workflow skill only through one hand-back pointer (below).
- **Boundary kept.** GenMaster's own skill still treats agreement measures, statistics and
  synthesis as the user's. The workflow skill may help with them; that is why it is separate.
- **README.** A research section lands with the workflow skill, not before. Presenting research
  as GenMaster's headline use before the validation workflow exists would invite unvalidated
  use.

What stays in phase 10: one domain-neutral sentence in the `genmaster` skill's hand-back. When
outputs will be counted, compared or used for decisions, a spot-check is not validation; the
user needs agreement with human labels on rows not used for tuning. It names no skill yet; a
pointer to the workflow skill is added when that skill exists.

## Why: what the evidence shows

Researched on 2026-10-12 through a scholarly search (Consensus), full-text excerpts fetched
from open-access copies, and a broad web pass delegated to agy (Gemini). Read depth is marked
in the sources list. Scite was unavailable (monthly quota).

**The procedure converges.** Independent groups describe nearly the same steps (Pangakis et
al. 2023; McLaren et al. 2026; Fang et al. 2026; Törnberg 2024):

1. Fix the instructions (codebook) first. McLaren et al. call giving the model the same
   codebook as the human coders "the cleanest design".
2. Humans label a random sample before anything is scaled: 250–1,250 items (Pangakis), "a few
   hundred documents stratified across categories" (McLaren), "at least 20–30 samples of each
   category" (Törnberg). Usually two coders, then reconciliation.
3. Fix the target agreement in advance; it is the stopping rule against overfitting (Fang).
4. Partition the labelled rows: develop on 10–20%, compare frozen candidates on 40–60%,
   report only on the held-out 20–30% (Fang); train, validation and test (McLaren).
5. Order the decisions: model choice moves results most (spreads above 0.15 F1); few-shot
   examples next; prompt style last, with erratic effects (McLaren).
6. Run the full set with the configuration frozen.
7. Audit errors and route uncertain rows to a person.
8. Account for annotation error in downstream analysis.
9. Report model identity and version, full prompt, settings and held-out metrics.

**Trust has to be earned per task.**

- High accuracy can hide failure: 9 of 27 replicated tasks had precision or recall below 0.5
  (Pangakis et al.).
- Configuration choices flip conclusions: wrong conclusions in about 31% of hypotheses for
  state-of-the-art models, and with "a handful of prompt paraphrases, virtually anything can
  be presented as statistically significant" (Baumann et al. 2025).
- LLM labels used directly in regressions give "substantial bias and invalid confidence
  intervals, even with high surrogate accuracy of 80-90%" (Egami et al. 2023).
- Rare codes make raw agreement misleading: 93.5% agreement beside κ = 0.34 at 7.8%
  prevalence (Hill et al. 2025).
- Evidence synthesis requires human oversight, validation within the specific review, and
  reporting of the tool's name, version and date (Cochrane, Campbell, JBI and CEE position
  statement, 2025).
- Industry runs the same discipline: a golden set of 500–1,000 examples, a 50/50 validation
  and holdout split, and a threshold agreed in advance (Booking.com 2025).

**Contested; treat as options to test, not prescriptions.**

- Rationale before the code: helped (Dunivin 2025) versus erratic (McLaren 2026).
- Few-shot examples: standard advice (Törnberg; Fang) versus often ineffective and costly
  (McLaren).
- Downstream statistical correction (DSL and similar): recommended (Egami; Fang) versus a
  trade between false positives and false negatives (Baumann).
- Inductive, reflexive theme development: 419 qualitative researchers reject generative AI
  for it (Jowsey et al. 2025). It reads across rows and stays outside GenMaster in any case.

## Where GenMaster serves the procedure today

| Step | GenMaster primitive | Limit or workaround |
|---|---|---|
| Random gold sample | `sample-set create` with a row count and seed: a locked, reproducible draw | Random only: no stratification, and separate sample sets may overlap. Partition in a CSV outside GenMaster |
| Compare candidates on the same rows | A sample run with two or more recipes and its comparison workbook | — |
| Final check on held-out rows | A run over those rows | A one-recipe sample run has no reader. Put the held-out rows in their own project and use a production run |
| Consistency across repeats | The same recipe duplicated in one sample run | Not tested. Temperature cannot be set on Gemini |
| Full run | A production run: resumable, frozen, consent-gated | — |
| Second-pass critique of flagged rows | A chained second stage over the first stage's export | — |
| Reporting | Frozen prompt, schema and settings; `plan_id`; endpoint; dates | The provider's served model version is not recorded; prefer dated model names |

## Product questions for GenMaster (recorded, not scheduled)

Ordered by how directly they block the procedure:

1. A supported reader for one-recipe sample runs (already open from the phase-10 skill
   review). It blocks running the final configuration on a held-out sample set.
2. Stratified or mutually exclusive sample sets, so partitions need not live outside
   GenMaster.
3. Temperature (and seed) control on Gemini. Today sampling extras pass only through
   `generation.extra_body` on the two OpenAI formats.
4. Recording the model version the provider actually served, where the response carries it.

## Open questions for the skill's design discussion

- **Find the failure first.** Observe what a capable agent does with the `genmaster` skill
  alone on a validation-shaped task before writing anything.
- Name and leading word (for example, *validation-first*, *golden set*, *held-out*).
- How far the agent goes with statistics: computing agreement and drawing partitions with
  local scripts seems in scope; downstream correction (DSL) may be a pointer only.
- Consent and data flow for gold labels: human coders' files and the agent reading
  disagreements are inspection under the user's consent.
- Where the review line sits by default (abstentions, discordant repeats, flagged critiques).
- Whether reporting follows a named checklist. COREQ+LLM (Kempny et al. 2026) was reported by
  agy and not verified here.

## Sources

Read depth: **full** means full-text excerpts were read; **abstract** means abstract only;
**agy** means reported by the delegated web pass and not opened in this session.

- Pangakis, Wolken & Fasching (2023). Automated Annotation with Generative AI Requires
  Validation. arXiv:2306.00176. Full.
- McLaren et al. (2026). Magic Words or Methodical Work? Challenging Conventional Wisdom in
  LLM-Based Political Text Annotation. arXiv:2603.26898, section 5. Full.
- Fang, Garcia Bernardo & van Kesteren (2026). A Methodological Guide on Using Large Language
  Models for Reproducible Text Annotation in the Social Sciences and Humanities.
  arXiv:2604.09638, sections 3 and 9. Full.
- Törnberg (2024). Best Practices for Text Annotation with Large Language Models.
  Sociologica 18(2), doi:10.6092/issn.1971-8853/19461. Full.
- Baumann et al. (2025). Large Language Model Hacking. arXiv:2509.08825. Abstract and
  conclusion.
- Egami et al. (2023). Using Imperfect Surrogates for Downstream Inference (DSL). NeurIPS 36.
  Abstract.
- Hill et al. (2025). LLMs for thematic analysis in healthcare research. PLOS Digital Health.
  Abstract.
- Barrie, Palaiologou & Törnberg (2024). Prompt Stability Scoring. arXiv:2407.02039. Abstract.
- Dennstädt et al. (2024). Title and abstract screening with LLMs. Systematic Reviews.
  Abstract.
- Gartlehner et al. (2025). AI-assisted data extraction: a study within reviews. Annals of
  Internal Medicine. Abstract.
- Cochrane, Campbell, JBI and CEE (2025). Position statement on AI use in evidence synthesis.
  PMC12577299. Full.
- Chouliaras (2025). LLM Evaluation: Practical Tips at Booking.com. booking.ai. Full.
- Jowsey et al. (2025). We Reject the Use of Generative AI for Reflexive Qualitative Research.
  Qualitative Inquiry. Abstract.
- Kempny et al. (2026), BMC Medical Research Methodology 26:137; Dunivin (2025), EPJ Data
  Science 14:28; Dunivin et al. (2026), arXiv:2601.09905; Reiss (2023), arXiv:2304.11085. agy.

Not checked: CAQDAS tools' AI features beyond vendor summaries; whether research tooling of
this kind is a market gap.
