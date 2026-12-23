# Caffeine review in a coding agent

Illustrative excerpts for the [website](../site/index.html). The papers are invented
and the decisions are scripted. The agent window shows selected exchanges. The complete
operating protocol lives in the [skill](../src/genmaster/skills/genmaster/SKILL.md).

## Onboarding

Use the [README instruction](../README.md#with-a-coding-agent) by itself. The agent
reads the skill before installation. Standalone setup includes provider and key choices
and a separately approved connection trial. The example task starts after setup.

## Criteria

**You**
> Help me screen abstracts.csv for my caffeine review.

**Agent · Choose what to read**
> May I read a few abstracts? Anything I open goes to my model provider.
> We can start with column names instead.

**You**
> Yes. Include controlled studies in adults with a cognitive outcome.
> Exclude single-person studies.

**Agent · Agree the request**
> I'll ask for include, exclude or maybe and a short reason. Shall we use maybe
> when the abstract leaves eligibility unclear?

The user and agent agree the full [instructions](prompts/screen-v2.txt), schema,
fields, provider and settings. The agent checks reading permission for reviewing
the answers and saves the recipe.

## Pilot

**You**
> Yes. Let's check the first four.

**Agent · Send 4 rows**
> I'll send just the title and abstract for each paper to your chosen model.
> The ID stays here. Your provider charges for requests and may charge for retries.
> Shall I send these four?

**You**
> Yes, send the four.

In a real session both send decisions follow the full
[preview and approval procedure](../src/genmaster/skills/genmaster/references/send.md).
These excerpts omit technical fields. The site's expandable pilot settings show the two fields and request limits from
the local rehearsal. The agent shows the destination, settings,
key source, retry allowance and costs from the actual preview before asking.

## Review

**Agent · Check the answers**
> Paper 4 compared caffeine with placebo in 18 adults. The model included it even
> though the result was p = 0.051. Does that match your criteria?

**You**
> Yes. Eligibility doesn't depend on statistical significance.

That judgement keeps the same instructions. Changing the design would call for a
fresh pilot. The user accepting the answers leads to a separate preview for the
eight pending items.

## Finish

**Agent · Send 8 rows**
> The first four answers are saved. Shall I send the remaining eight under the
> same terms and charges per request?

**You**
> Yes, send the remaining eight.

**Agent · Your files are ready**
> All twelve IDs match. Your workbook includes the decisions and reasons.
> Please check the uncertain cases before relying on them.

The agent checks the exported keys, hands back a copy named `screening.xlsx`,
and records the files and decisions in `GENMASTER.md`. The run evidence remains
in the local workspace.
