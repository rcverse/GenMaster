# How GenMaster works

GenMaster sends each row of your data to a language model on its own, with the same instructions,
and puts the responses back beside the rows. This page explains the things that [the six
steps](index.md#the-job-in-six-steps) leave on your disk, and why they are separate.

## One picture

```text
workspace                  the genmaster folder
└── project                your data, copied in, with its key and settings
    ├── recipe             the prompt, the columns to send, the model and its settings
    ├── sample set         a fixed selection of rows, for comparing recipes
    └── run                one execution of a recipe, with its own copy of both
        └── job            one row's work, such as 0004
            └── attempt    one try at it: the request and what came back
```

A project can hold many recipes and many runs. A run uses one recipe, unless a column of your data [names another for some rows](how-to/per-row.md). Steps 1 to 3 make the project and a recipe with a
key it can use. Step 4 makes a run, step 5 adds to it, and step 6 writes its responses to a file.

## The recipe

A recipe is a saved setup. It holds four things:

- **the prompt**: a file that says what to do with every row, and how each row is added to it;
- **the data to send**: the columns, and any columns that hold file paths;
- **the model**: which provider, which model, and which key;
- **how to run it**: how many requests at a time, how many automatic retries, and any model
  settings.

It can also hold a schema, which makes every response a JSON object with the parts you asked for.
Each part becomes a column in your export.

A recipe is a folder of plain files that you can open, copy and keep in version control. When you
want to try a different wording, you make a second recipe instead of a second script, and
[compare the two](how-to/compare.md) on the same rows.

## Where everything lives

The workspace is a folder called `genmaster`. GenMaster looks for one in the current folder
and then in each folder above it, and creates one when you make your first project. The command
`genmaster workspace` tells you which one it found.

A project keeps its own copy of your data, as a CSV. If you change your original afterwards, the project does
not notice, so a run can always show which rows it used. Files named in attachment columns,
including the files of a project made from a folder, are not copied. Keep them where they are and
unchanged. GenMaster records a fingerprint of each one while it prepares the request, and reads the
file again to send it.

Everything is on your own disk in files you can read. There is no account and no server.
[Files and run records](reference/files.md) lists every file.

## A run is a record

A run is one execution of a recipe over the rows of a project. When a run starts, GenMaster copies
the recipe and the rows into it. **You can edit the recipe the next minute, and the run still
holds exactly what it used.** To use an edited recipe, you start a new run.

Inside a run, each row is a job with a number such as `0004`. Each time GenMaster tries a job it
records an attempt: the request, the response and whether the response passed its checks. An
attempt is never overwritten. A repeat that GenMaster makes by itself, for example after the
provider replies 429, too many requests, stays inside the same attempt. If you resume a run to send
a failed row again, that is a second attempt beside the first.

You can leave rows for later. If you send four rows of twelve, the other eight stay pending in the
same run, and you can send them tomorrow. If your computer stops halfway, the finished rows are
still finished. [Run the rest](how-to/run.md) covers both.

GenMaster names a run after its recipe and the time, such as `v2-production-20261223-175940`. The
word `production` tells it apart from a sample run. It does not mean that the run is final.

A sample set is a fixed selection of rows, and a sample run is a run over one. It exists to
[compare recipes](how-to/compare.md), so it cannot be resumed or exported.

## Preview first, then approve

Commands that send data can work in two steps, and we recommend that they always do. The first
step, `--dry-run`, saves a preview and sends nothing. It shows how many rows would be sent, to
which service, with which columns and settings, and prints a plan ID. The second step applies that
ID.

```bash
genmaster run start <project> --recipe <recipe> --dry-run
```

```bash
genmaster run apply --id <plan-id> --yes
```

The two steps matter because the run cannot differ from the preview. If the data, the
prompt or the settings change in between, GenMaster refuses the ID and asks for a new
preview. Files named in attachment columns are the exception, because they are read when they are
sent.

You can skip the first step by adding `--yes` to the command itself. GenMaster then sends the rows
without a saved preview, and running the command twice pays twice. An ID protects you from that. It
works once, and applying it again shows the run it made and sends nothing.

This is also what makes GenMaster safe to use with a coding agent. The agent can prepare
everything and show you the preview. The approval stays with you.

## Rows are independent

Each request holds one row. The model does not see the other rows, and it does not remember them.
That is why rows can be sent in any order, several at a time, and why one failure does not affect
the rest.

It is also the main limit. A question about the whole collection, such as which themes come up
most or which rows are duplicates, cannot be answered this way. [Data, cost and
limits](data-and-cost.md) lists what GenMaster does not do.
