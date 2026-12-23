# Screen twelve abstracts for a caffeine review

Does caffeine improve cognitive performance in adults? Our first job is to decide
which papers to read in full. We'll try the criteria on four papers, check the
decisions, then screen the remaining eight and export the results.

**To follow along for free**, open the [input CSV](assets/abstracts.csv) and the
[finished workbook](assets/screening.xlsx). All twelve abstracts are invented.
The [scripted answers](https://github.com/rcverse/GenMaster/blob/main/demo/answers.jsonl) illustrate the workflow and include
judgements worth challenging. The recordings use GenMaster with a local replay server.
They tell us nothing about a model's accuracy or speed.

**To run it yourself**, follow the [installation instructions](https://github.com/rcverse/GenMaster/blob/main/README.md#getting-started).
The terminal commands below use your own Gemini account. Creating a project and
previewing requests are local. Applying a preview sends data and can cost money.
Check your provider's pricing and model access first. If you prefer local replay,
the [demo instructions](https://github.com/rcverse/GenMaster/blob/main/demo/README.md) cover it from a checkout.

## Prepare the files

Save these files together in a fresh local folder outside the source checkout.
Open your terminal there. On GitHub use **Download raw file** to get the file contents.

| File | Role |
|---|---|
| [abstracts.csv](assets/abstracts.csv) | Keep `id` for joining results. Send only `title` and `abstract`. |
| [screen-v2.txt](assets/screen-v2.txt) | Apply the same eligibility criteria to every paper. |
| [schema.json](assets/schema.json) | Require a decision of include, exclude or maybe, plus a reason. |
| [screen-v1.txt](assets/screen-v1.txt) | Optional first draft for the comparison below. |

The second record shows why the instructions matter.

> **Coffee and a PhD: a seven-year self-study (n = 1)**
>
> The author recorded daily coffee intake and pages written from first year to submission (n = 1). Productivity peaked at cup five and collapsed at cup six.

The first draft asks whether to include each study. The second spells out the criteria.

> Screen each study for a systematic review of caffeine and cognitive performance in adults.
> Decide include, exclude or maybe, and give a reason of at most eight words.
> Include only primary studies of human adults that compare caffeine with a control and measure a cognitive outcome.
> Exclude animal studies, reviews, corrections, studies of one person, and studies whose outcome is not cognition.
> Answer maybe when the abstract alone cannot settle it.

The schema checks the categories and the presence of a text reason. You judge whether
the model applied the criteria correctly and kept the reason short.

## Work with an agent

After [onboarding](https://github.com/rcverse/GenMaster/blob/main/README.md#with-a-coding-agent), give your agent the task.

> Help me screen abstracts.csv using screen-v2.txt and schema.json. Keep the IDs in the
> workbook. Let's try the first four papers together before deciding whether to continue.

The agent asks what it may read, agrees the task and provider with you, then shows
a preview. Check the fields and potential charges before approving. Use the review
questions below to judge the pilot. Approve the remaining requests separately.
If your agent is running the example, you can skip the terminal commands.

## Set up from the terminal

Create one project and one recipe. This example uses two concurrent requests.
Choose a model available to your account that supports the requested schema.

```bash
genmaster project create review --data abstracts.csv
genmaster recipe create review v2 --prompt-mode default \
  --prompt-instructions screen-v2.txt --field title --field abstract \
  --structured-output --schema schema.json --api-format gemini \
  --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY --concurrency 2
```

If you already supply `GEMINI_API_KEY` through your environment, skip this step.
Otherwise enter the key privately at the terminal prompt.

```bash
genmaster project configure review --section api-key
```

[Watch guided setup instead](assets/setup.gif). The clip shows the same input choices
using `genmaster setup`, with the instructions named `screen.txt` and the recipe named
`default`. Use the names above to follow the rest of this walkthrough.

## Try four papers

```bash
genmaster run start review --recipe v2 --limit 4 --dry-run
```

Check that four of twelve items are selected, the destination and model are yours,
the key is available, and the outgoing fields are `title` and `abstract`. Check the
schema and retry allowance too. [See a preview](assets/preview.png) for comparison.
That recording selects all twelve and uses a local endpoint.

When you approve the four requests and possible retry charges, replace `ID` with
the saved plan ID and apply it once.

```bash
genmaster run apply --id ID --yes
```

Copy the run name from the result. Use it in place of `RUN` throughout.
After four successes the run is incomplete by design. Eight items remain pending.

```bash
genmaster run status review RUN
genmaster run inspect review RUN --job 0004
```

## Check the decisions

Read the answers against the abstracts. Here are the scripted pilot results.

| ID | Study | Decision | Reason |
|---|---|---|---|
| 1 | Caffeine and working memory | include | Adult RCT with placebo. |
| 2 | Coffee and a PhD | exclude | A study of one person. |
| 3 | Espresso and maze performance in rats | exclude | Animal study. |
| 4 | Caffeine and reaction time (p = 0.051) | include | Adult trial with placebo. |

Should paper 4 advance? It compares caffeine with placebo in adults and measures
reaction time. The criteria say nothing about statistical significance. If the model
excluded it because of the p-value, what would you clarify in the instructions?

If you change the prompt, schema or model, save a separate recipe and pilot it in a
fresh run. The first four answers belong to the original design. If a request failed,
check the [recovery options](guide.md#the-job-step-by-step) before proceeding.

## Continue and export

If you're happy with the pilot, preview the pending items in the **same run**.

```bash
genmaster run resume review RUN --scope pending --dry-run
```

Look for eight pending items. Use the **new** preview ID in place of `ID` below
if you approve the remaining requests and charges.

```bash
genmaster run apply --id ID --yes
genmaster run status review RUN
genmaster run export review RUN
```

Open the XLSX file at the printed path. Check that every source ID appears once
and that the original columns sit alongside `decision` and `reason`. Compare with
[screening.xlsx](assets/screening.xlsx). Your model's answers may differ.

Look at paper 11. The scripted decision is “maybe”, yet everyone drank decaf.
The answer passes validation. Under a strict requirement for a caffeine group,
would you exclude it? Record your judgement before relying on the screen.

## Optional experiments

### Compare two prompts

This is a separate experiment. Each recipe processes the same eight sampled papers,
so applying this preview adds **16 initial requests** plus any eligible retries.

```bash
genmaster recipe create review v1 --prompt-mode default \
  --prompt-instructions screen-v1.txt --field title --field abstract \
  --structured-output --schema schema.json --api-format gemini \
  --model gemini-3.1-flash-lite --api-key-env GEMINI_API_KEY --concurrency 2
genmaster sample-set create review pilot --rows 8 --seed 20
genmaster sample run review --sample-set pilot --recipe v1 --recipe v2 --dry-run
```

Use the same model for both recipes. Review the sample preview and apply its own ID
with `genmaster run apply --id ID --yes` only if you want those extra requests.
Open the comparison workbook. Which decisions changed, and which criteria explain
the differences? The demonstration seed was chosen to show disagreements.

[Watch the comparison](assets/compare.gif) · [See the comparison result](assets/compare.png)

### Recover from an interruption

During a synchronous run, press Ctrl-C once to let active requests finish.
Check status and preview the pending items as above. The number left depends
on what finished before the stop. Failed items need separate attention.
A Gemini provider batch behaves differently and includes the entire source again.

[Watch a stop and resume](assets/recovery.gif) · [Inspect the resume preview](assets/recovery.png) ·
[Read the user guide](guide.md)
