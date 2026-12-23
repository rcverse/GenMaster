# How GenMaster works

GenMaster sends each row of your data to a language model on its own, with the same instructions,
and puts the answers back beside the rows. This page explains the parts you meet along the way
and why they are separate.

## The recipe

A recipe is a saved setup. It holds four things:

- **the prompt**: a file of instructions, and how each row is added to it;
- **the data to send**: the columns, and any columns that hold file paths;
- **the model**: which provider, which model, and which key;
- **how to run it**: how many requests at a time, how many automatic retries, and any model
  settings.

It can also hold a schema, which makes every answer a JSON object with the parts you asked for.
Each part becomes a column in your export.

A recipe is a folder of plain files that you can open, copy and keep in version control. When you
want to try a different wording, you make a second recipe instead of a second script, and
[compare the two](how-to/compare.md) on the same rows.

## Where everything lives

```text
workspace
└── project            your data, copied in, with its key and settings
    ├── recipes        the setups you can choose from
    ├── sample sets    fixed selections of rows for trying recipes
    └── runs           what was sent, and what came back
```

The **workspace** is a folder called `genmaster`. GenMaster looks for one in the current folder
and then in each folder above it, and creates one when you make your first project. The command
`genmaster workspace` tells you which one it found.

A **project** keeps its own copy of your CSV. If you change your original afterwards, the project does
not notice, so a run can always show which rows it used. Files named in attachment columns, including
the files of a folder project, are not copied. Keep them where they are and unchanged. GenMaster reads
them when it sends, and records a fingerprint of each one.

Everything is on your own disk in files you can read. There is no account and no server.
[Files and run records](reference/files.md) lists every file.

## A run is a record

A **run** is one execution of a recipe over the rows of a project. When a run starts, GenMaster
copies the recipe and the rows into it. You can edit the recipe the next minute, and the run
still holds exactly what it used.

Inside a run, each row is a **job** with a number such as `0004`. Each time GenMaster tries a job
it records an **attempt**: the request, the answer and whether the answer passed its checks. An
attempt is never overwritten. If you resume a run to send a failed row again, that is a second
attempt beside the first.

You can leave rows for later. If you send four rows of twelve, the other eight stay pending in the
same run, and you can send them tomorrow. If your computer stops halfway, the finished rows are
still finished. [Preview, run, stop and resume](how-to/run.md) covers this.

A **sample set** is a fixed selection of rows, and a **sample run** is a run over one. It exists
to compare recipes, so it cannot be resumed or exported.

## Preview first, then approve

Commands that send data can work in two steps, and we recommend that they always do. The first
step, `--dry-run`, saves a preview and sends nothing. It shows how many rows would be sent, to
which service, with which columns and settings, and prints a plan ID. The second step applies that
ID.

```bash
genmaster run start review --recipe v2 --dry-run
genmaster run apply --id ID --yes
```

The two steps matter because the run cannot differ from the preview. If the data, the
instructions or the settings change in between, GenMaster refuses the ID and asks for a new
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
