# Data, cost and limits

Read this before you send anything that matters. It says what leaves your computer, what you can be
charged for, what GenMaster repeats by itself, and what it cannot do.

## What leaves your computer

GenMaster sends requests only to the provider named in the recipe. Each request carries one row:

- your instructions;
- the columns the recipe lists, and no others;
- the schema, if the recipe has one;
- the files named in that row's attachment columns;
- the model settings, and any
  [extra request fields](how-to/provider.md#pass-other-fields-with-extras) you added.

The preview lists the columns, the service and the settings. It does not print the rows
themselves, so look at your data before you choose the columns.

With the `gemini` format, attached files are uploaded to Google's Files API before the request.
GenMaster asks Google to delete them afterwards. If that fails, they stay until Google expires
them. The two OpenAI formats send files inside the request. In every case, the provider's own terms
decide what it keeps.

If your shell sets `OPENAI_ORG_ID`, `OPENAI_PROJECT_ID` or `OPENAI_CUSTOM_HEADERS`, their values go
with every request in the two OpenAI formats, whichever company's service you use, and the preview
does not show them. Unset them before you use a service other than OpenAI.

GenMaster has no server of its own. If you work with a coding agent, whatever the agent reads may
also go to the company that runs the agent's model. That is separate from what GenMaster sends.

Creating projects and recipes, previewing, checking status, inspecting and exporting work on local
files. `run batch-collect` contacts Google to fetch results.

> [!NOTE]
> Keep every definition in a schema inside the one file. A schema that refers to a web address
> makes GenMaster fetch that address while it checks answers.

## What stays on your disk

The workspace holds a copy of your CSV, the exact text of every request, every answer, and any key
you saved. Attached files stay where they are and are not copied. None of it is encrypted. Treat
the folder as you would treat the data itself.

When GenMaster creates a workspace it adds a `.gitignore` that keeps the data, the runs and the key
out of version control. If the folder already had a `.gitignore`, GenMaster leaves it alone, so
check yours. Keep the workspace on a local disk, not on a network share or in a folder that syncs to
a cloud service.

## What you can be charged for

You pay your provider directly. GenMaster charges nothing and does not estimate the cost. Check the
provider's prices, run a few rows, and look at the token counts in `run status` before a large run.

| What you do | Requests sent |
|---|---|
| Preview, inspect, export | None |
| Run | One for each row sent |
| Sample run | One for each row, for each recipe |
| Run after a sample | Every row again, including the ones in the sample |
| Resume | One for each row selected, including failed rows you may already have paid for |
| Gemini batch | Every row of a new run, including rows you tried in an earlier run |

A failed row can still cost money. If the connection drops or the provider takes too long, the model
may have done the work and only the answer was lost. GenMaster marks such a row as possibly billed,
and the preview of a resume counts them. An answer that fails your schema was also received, so
expect to pay for it.

## What is repeated automatically

GenMaster repeats a request by itself in three cases only:

- it could not connect, so nothing was sent;
- the provider replied 429, which means too many requests;
- the provider replied 503 and said when to try again.

By default it repeats a request at most three times. `--retry-count` changes that. A provider may
still charge for a request it declined with 429 or 503.

Everything else is left for you to decide: timeouts, dropped connections, other server errors, and
answers that are wrong or cut off. [Deal with failed rows](how-to/failures.md) covers them.

After ten rows in a row fail, for any reason, a run stops sending new ones.

## How repeats are prevented

Each saved preview can be applied once. Running the same `run apply` command again shows the earlier
result and sends nothing. A resume leaves completed rows alone unless you ask for them with
`--rerun-resolved`.

Adding `--yes` straight to `run start`, `run one-shot`, `run resume` or `sample run` has no such
protection. If you run the command twice, you pay twice.

## What GenMaster cannot do

- **Work across rows.** Each request holds one row. GenMaster cannot find themes across interviews,
  spot duplicates or compare one row with another.
- **Judge the answers.** It checks the shape of a structured answer. It does not score accuracy or
  compare answers with labels.
- **Hold a conversation.** There is no memory between rows, no follow-up question and no tool use.
- **Produce images or audio.** It can send them. The answer is always text.
- **Switch provider by itself.** If one fails, GenMaster does not try another.
- **Tell you the price.** It records the tokens the provider reports.
- **Keep very long text in Excel.** An Excel cell holds 32,767 characters, and an Excel export cuts the
  rest without a warning. CSV and JSON Lines keep it all.
- **Give the same answer twice.** Models vary, and a provider can change the model behind a name. A
  run records what was asked and what came back, which is not the same as being repeatable.
- **Use a provider's batch service, except Google's.** [Use Gemini batch](how-to/batch.md) covers
  that one.
